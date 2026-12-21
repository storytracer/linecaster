"""The catalog's entries as Pydantic models (``docs/reference/catalog.md``): model, preset, recipe, evidence, the
lock.

Each is a YAML file, validated strictly (unknown keys are errors); the prose is in a Markdown file next to it,
which tools never read. These models are the only definition of the formats: the JSON Schemas in ``schemas/``
(``<kind>-<n>.json``, named in each file's first line for editors) are generated from them (``json_schemas``,
``linecaster catalog schemas``).
"""
from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_serializer, model_validator

from linecaster.data.policy import RenderingPolicy
from linecaster.conventions.model import ConventionsDoc
from linecaster.catalog.vocabulary import VocabularyDoc
from linecaster.errors import CatalogError

#: what a step does; a VLM that reads whole pages is ``recognition`` with ``unit: page``. The first five run models,
#: the others rules (their engines are built in, ``linecaster.engines``, or come with an engine package); ``import``
#: reads a source document (a transcription file, a source's markup) into a transcription; ``tagging`` classifies
#: zones in property schemes (``linecaster.engines.tagging``: rules, and a panel of models behind chat servers)
STEPS = ("layout", "lines", "recognition", "tables", "formulas", "image", "hierarchy", "paragraphs", "document",
         "import", "tagging")
#: the steps whose engines are rules (strategies), in the pipeline's process only
RULE_STEPS = ("image", "hierarchy", "paragraphs", "document", "import")
#: OCR-D functional-model steps, for METS agents (``ocrd-tool.json`` ``steps``); steps without one are
#: post-processing (``linecaster.execution.provenance.OCRD_FALLBACK_STEP``)
OCRD_STEPS = {
    "layout": "layout/segmentation/region",
    "lines": "layout/segmentation/line",
    "assignment": "layout/segmentation/line",          # the line assigner: detected lines into the layout's regions
    "recognition": "recognition/text-recognition",
    "tables": "layout/segmentation/region",
    "formulas": "recognition/text-recognition",
    "image": "preprocessing/optimization",
    "hierarchy": "layout/segmentation/classification",
    "document": "layout/analysis",
    "tagging": "layout/segmentation/classification",
}
#: what a preset can put into a transcription
PRODUCES = ("regions", "reading_order", "lines", "baselines", "text", "words", "word_confidences",
            "line_confidences", "tables", "formulas", "markdown", "html", "doctags", "layout_json", "latex")
#: the parts of a page record (or item record) that contracts name: the page image and record, a library's own
#: transcription file delivered with the page, what presets produce, and what the components without a model add
#: (``docs/reference/pipelines.md``)
PARTS = ("image", "metadata", "transcription_file", *PRODUCES, "line_regions", "hierarchy", "paragraphs", "document",
         "tags")
#: what an engine's work is done on, per call (``capabilities.unit``)
UNITS = ("line", "region", "page", "item")
SUPPORT = ("core", "experimental", "legacy")
EVIDENCE_SOURCES = ("own-run", "card-claim", "vendor-benchmark")
RELATIONS = ("mirror", "converted", "quantized", "finetuned")

SLUG = re.compile(r"^[a-z0-9][a-z0-9.\-]*$")
#: engines and pipelines are named by a versioned id: kraken.recognition.v1, chat.v1, transcribe.v1
CODE_ID = re.compile(r"^[a-z][a-z0-9_-]*(\.[a-z0-9_-]+)*\.v[0-9]+$")
SHA256 = re.compile(r"^sha256:[0-9a-f]{64}$")
#: an ISO 15924 script code (``linecaster.engines.scripts`` checks that Unicode knows it)
SCRIPT_CODE = re.compile(r"^[A-Z][a-z]{3}$")


class _Doc(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ------------------------------------------------------------------------------------------------- models

class Source(_Doc):
    """Where the files come from. ``kind`` hf: ``ref`` is the repo id; zenodo: the concept DOI; git: the
    repository URL; url: a download URL."""

    kind: Literal["hf", "zenodo", "git", "url"]
    ref: str


class Pin(_Doc):
    """One exact upstream revision of the model, with its files and its card as published then."""

    revision: str = Field(description="the exact identity: commit, version DOI, or the file's sha256")
    tag: str | None = Field(None, description="a tag or branch that pointed at it when pinned; information only")
    doi: str | None = Field(None, description="the version DOI of the same files, where there is one")
    pinned: dt.date
    files: dict[str, str] = Field(default_factory=dict, description="file name -> sha256:<hex>")
    card: str = Field(description="the upstream card, verbatim, relative to the model folder")
    card_sha256: str
    license_file: str | None = Field(None, description="an upstream license file copied next to the card")

    @field_validator("card_sha256")
    @classmethod
    def _sha(cls, v):
        if not SHA256.match(v):
            raise ValueError("card_sha256 must be sha256:<64 hex>")
        return v

    @field_validator("files")
    @classmethod
    def _files(cls, v):
        bad = [k for k, h in v.items() if not SHA256.match(h)]
        if bad:
            raise ValueError(f"file hashes must be sha256:<64 hex>: {bad}")
        return v


class DerivedFrom(_Doc):
    ref: str = Field(description="what it derives from: a model id, hub repo@revision or DOI")
    relation: Literal["mirror", "converted", "quantized", "finetuned"]


class ModelDoc(_Doc):
    schema_: Literal["linecaster.model"] = Field(alias="schema")
    id: str
    version: str | None = Field(None, description="what upstream calls it, verbatim")
    source: Source
    pins: list[Pin] = Field(min_length=1)
    license: str = Field(description="SPDX id where there is one, else the license's own name")
    languages: list[str] = Field(default_factory=list, description="ISO 639-3")
    scripts: list[str] = Field(default_factory=list, description="ISO 15924")
    params: str | None = None
    derived_from: list[DerivedFrom] = Field(default_factory=list)

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @field_validator("id")
    @classmethod
    def _id(cls, v):
        if not SLUG.match(v):
            raise ValueError(f"model ids are lowercase slugs: {v!r}")
        return v

    def pin(self, revision: str) -> Pin:
        for p in self.pins:
            if p.revision == revision:
                return p
        raise CatalogError(f"{self.id}: no pin {revision!r} (pinned: {[p.revision for p in self.pins]})")


# ------------------------------------------------------------------------------------------------ presets

class ModelRef(_Doc):
    id: str
    revision: str


#: the vLLM release linecaster runs its presets on: a vLLM preset that names no ``serve.version`` gets it (a preset
#: names another version only where this one fails it)
VLLM_VERSION = "0.30.0"
#: a vLLM release's image, for a preset that names no ``serve.image``
VLLM_IMAGE = "vllm/vllm-openai:v{version}"


class Serve(_Doc):
    """The server a served preset runs on: a chat server, ``linecaster serve``, or the service a page engine talks to
    (vLLM for an engine package that attaches to it, a vendor's own image entrypoint). vLLM's version defaults to
    linecaster's (``VLLM_VERSION``), its image to that release's ``vllm/vllm-openai`` image."""

    server: Literal["vllm", "linecaster", "vendor"]
    version: str | None = Field(None, description=f"the server's release; vLLM: linecaster's ({VLLM_VERSION}) "
                                                  "unless the preset names another")
    image: str | None = Field(None, description="container image, for HF Jobs; vLLM: the release's "
                                                "vllm/vllm-openai image unless the preset names another")
    flags: list[str] = Field(default_factory=list)
    env: dict[str, str] = Field(default_factory=dict)
    server_packages: list[list[str]] = Field(default_factory=list,
                                             description="uv pip install argument lists run in the server's Python "
                                                         "first; {repo} and {revision} are the model's")
    draft: dict[str, Any] | None = Field(None, description="speculative decoding: {model: <model id>, revision, "
                                                         "speculative: {...}}")
    command: list[str] = Field(default_factory=list, description="vendor: the image's entrypoint, the command that "
                                                                  "starts the service")
    health: list[str] = Field(default_factory=list, description="vendor: loopback URLs that each answer 200 once the "
                                                                "service is ready, in order")
    weights_dir: str | None = Field(None, description="vendor: the folder the entrypoint reads the weights from; the "
                                                      "model pin is downloaded there first")

    @model_validator(mode="after")
    def _vllm_default(self):
        if self.server == "vllm":
            self.version = self.version or VLLM_VERSION
            if self.image is None and re.fullmatch(r"\d+\.\d+\.\d+", self.version):
                self.image = VLLM_IMAGE.format(version=self.version)
        return self


class Capabilities(_Doc):
    unit: Literal["line", "region", "page", "item"] | None = None
    produces: list[str] = Field(default_factory=list, description="parts it adds (PARTS): what a model produces, "
                                                                  "or what a rule-based step adds")

    @field_validator("produces")
    @classmethod
    def _produces(cls, v):
        bad = [x for x in v if x not in PARTS]
        if bad:
            raise ValueError(f"unknown capabilities {bad}; known: {PARTS}")
        return v


class Provenance(_Doc):
    derived_from: list[str] = Field(default_factory=list,
                                    description="sources of the settings, each at a commit or revision")
    authored_by: list[str] = Field(default_factory=list)
    created: dt.date | None = None


class PresetDoc(_Doc):
    schema_: Literal["linecaster.preset"] = Field(alias="schema")
    id: str
    step: Literal[STEPS]
    model: ModelRef | None = Field(None, description="None for engines without weights (rules)")
    submodels: dict[str, ModelRef] = Field(default_factory=dict,
                                           description="further models of a multi-model engine, by role")
    engine: str = Field(description="the code that runs it, by its versioned id, e.g. kraken.recognition.v1")
    options: dict[str, Any] = Field(default_factory=dict, description="the engine's options")
    settings: dict[str, Any] = Field(default_factory=dict)
    labels: dict[str, str] = Field(default_factory=dict, description="native label -> region label")
    by_script: dict[str, str] = Field(default_factory=dict,
                                      description="a by-script engine's strategies: ISO 15924 script code, or * for "
                                                  "every other script (required) -> the preset (its id) of the "
                                                  "same step")
    serve: Serve | None = None
    requires: list[str] = Field(default_factory=list, description=(
        "the toolchains its server needs (ids): installed by linecaster toolchains install, in the server's "
        "environment where each one applies; the preset's hash covers each one's"))
    capabilities: Capabilities = Field(default_factory=Capabilities)
    provenance: Provenance = Field(default_factory=Provenance)
    support: Literal["core", "experimental", "legacy"] = "experimental"
    superseded_by: str | None = None

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @field_validator("id")
    @classmethod
    def _id(cls, v):
        if not SLUG.match(v):
            raise ValueError(f"preset ids are lowercase slugs: {v!r}")
        return v

    @field_validator("engine")
    @classmethod
    def _engine(cls, v):
        if not CODE_ID.match(v):
            raise ValueError(f"engine ids are versioned, e.g. kraken.recognition.v1: {v!r}")
        return v

    @field_validator("by_script")
    @classmethod
    def _by_script(cls, v):
        if not v:
            return v
        bad = [k for k in v if k != "*" and not SCRIPT_CODE.match(k)]
        if bad:
            raise ValueError(f"by_script keys are ISO 15924 script codes (Latn, Hebr) or '*': {bad}")
        if "*" not in v:
            raise ValueError("by_script needs a default strategy: '*'")
        pinned = [f"{k}: {r}" for k, r in v.items() if "@" in r]
        if pinned:
            raise ValueError(f"by_script names presets by id (catalog entries carry no edition): {pinned}")
        return v

    @property
    def ref(self) -> str:
        return self.id

    @property
    def page_preset(self) -> bool:
        """Whether one model reads the whole page (``recognition`` with ``unit: page``)."""
        return self.step == "recognition" and self.capabilities.unit == "page"


# ------------------------------------------------------------------------------------------------ policies

class PolicyDoc(RenderingPolicy):
    """A rendering policy as a catalog entry (``policies/<id>.yaml``): which annotations go into which layer of a
    rendering, and whose count where several annotators gave one (``linecaster.data.policy.RenderingPolicy``).
    Its functional content is everything but ``description``."""

    schema_: Literal["linecaster.policy"] = Field(alias="schema")
    description: str = Field("", description="what the policy is for (not part of its functional content)")
    sources: list[str] = Field(default_factory=list, description="the papers, specifications or code it follows, each "
                                                                 "as a citation or URL; none: linecaster's own rule "
                                                                 "(not part of its functional content)")

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    def policy(self) -> RenderingPolicy:
        return RenderingPolicy(**self.model_dump(exclude={"schema_", "description", "sources"}))


# ------------------------------------------------------------------------------------------------ recipes

#: what a measure is called: its rates and result columns are named after it
MEASURE = re.compile(r"[a-z][a-z0-9_]*")


def check_measures(measures: dict[str, str]) -> None:
    """A mapping of measures to scorer ids as a scoring recipe or a benchmark names it: each measure a lowercase
    name with underscores, each scorer id once and with no edition."""
    bad = [m for m in measures if not MEASURE.fullmatch(m)]
    if bad:
        raise ValueError(f"measures are lowercase names with underscores (they name the result's columns): {bad}")
    ids = list(measures.values())
    twice = sorted({i for i in ids if ids.count(i) > 1})
    if twice:
        raise ValueError(f"measures: a scorer named by two measures: {twice}")
    edition = [i for i in ids if "@" in i]
    if edition:
        raise ValueError(f"measures name scorers by id (catalog entries carry no edition): {edition}")


class RecipeDoc(_Doc):
    """A named, opinionated combination: one pipeline, a preset for each of its slots, its options."""

    schema_: Literal["linecaster.recipe"] = Field(alias="schema")
    id: str
    pipeline: str = Field(description="the pipeline it fills, by its versioned id, e.g. transcribe.v1 "
                                      "(linecaster transcribe)")
    presets: dict[str, str] = Field(default_factory=dict, description="slot -> preset id")
    measures: dict[str, str] = Field(default_factory=dict, description="a scoring recipe's measures: measure -> "
                                     "scorer id (a recipe of the pipeline score.v1 names measures and no presets)")
    options: dict[str, Any] = Field(default_factory=dict, description="the pipeline's options, by name")
    provenance: Provenance = Field(default_factory=Provenance)
    support: Literal["core", "experimental", "legacy"] = "experimental"
    superseded_by: str | None = None

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @field_validator("id")
    @classmethod
    def _id(cls, v):
        if not SLUG.match(v):
            raise ValueError(f"recipe ids are lowercase slugs: {v!r}")
        return v

    @field_validator("pipeline")
    @classmethod
    def _pipeline(cls, v):
        if not CODE_ID.match(v):
            raise ValueError(f"pipeline ids are versioned, e.g. transcribe.v1: {v!r}")
        return v

    @field_validator("presets")
    @classmethod
    def _ids(cls, v):
        bad = [f"{k}: {r}" for k, r in v.items() if "@" in r]
        if bad:
            raise ValueError(f"a recipe names its presets by id (catalog entries carry no edition): {bad}")
        return v

    @model_validator(mode="after")
    def _filled(self):
        scoring = self.pipeline.startswith("score.")
        if scoring and (self.presets or not self.measures):
            raise ValueError("a scoring recipe (pipeline score.vN) names measures and no presets")
        if not scoring and (self.measures or not self.presets):
            raise ValueError("a recipe names a preset for each slot of its pipeline; only a scoring recipe names measures")
        check_measures(self.measures)
        return self

    @property
    def scorers(self) -> list[str]:
        """A scoring recipe's scorer ids, in the order of its measures."""
        return list(self.measures.values())

    @property
    def ref(self) -> str:
        return self.id


# ------------------------------------------------------------------------------------------------ scorers

#: what a scorer compares, which is what linecaster prepares for it (linecaster.evaluation.api)
SCORER_SLOTS = ("text", "element", "table", "formula", "order", "page")
#: the kinds of implementation of a scorer, in the order of preference: scoring is outsourced
IMPLEMENTATIONS = ("reference", "library", "optimization", "definition")


class Metric(_Doc):
    """The measure a scorer computes: its name, its definition in a sentence, and where it is published."""

    name: str = Field(min_length=1)
    definition: str = Field(min_length=1)
    sources: list[str] = Field(min_length=1, description="the paper, specification or code that defines it, each as "
                                                         "a citation or URL (a definition: with the section)")


class Implementation(_Doc):
    """The code that computes the measure. linecaster ties every number to an outside reference as closely as it
    can, in this order of preference:

    1. ``reference``: the outside code run as it is (its authors' or a maintained tool's, at a pinned version), by a
       scorer package in its own environment;
    2. ``library``: the part of the outside code that computes the measure, imported (``class`` wraps it,
       ``reference`` names the function and the pinned package), where the whole cannot take what linecaster
       prepares or gives no value per page;
    3. ``optimization``: linecaster's own faster version of 1 or 2: ``equal_to`` names what it equals (a scorer, or
       outside code at a version; a scorer that is itself an optimization, as long as the chain ends at outside
       code or at a definition), ``test`` where that is shown, ``differs`` every difference;
    4. ``definition``: the definition of a paper or a specification implemented, where no code exists or where the
       measure is tied to its specification and not to a tool: ``formula`` states it, the sources cite the section,
       ``differs`` says whether code is known and what the source leaves open; its tests use the source's worked
       examples where it gives any."""

    kind: Literal[IMPLEMENTATIONS]
    class_: str | None = Field(None, alias="class", description="code that runs in linecaster's process: "
                                                               "module:Class")
    package: str | None = Field(None, description="reference code: the scorer package that hosts it")
    scorer: str | None = Field(None, description="reference code: the package's name for it (its entry point in "
                                                 "the group linecaster.scorers)")
    reference: str | None = Field(None, description="reference and library code: what is run or imported, at its "
                                                    "exact version (a distribution==version, or a repository at "
                                                    "a commit; a library: with the function)")
    equal_to: str | None = Field(None, description="an optimization: what it is tested equal to: a scorer id, or "
                                                   "outside code at a version")
    test: str | None = Field(None, description="an optimization: the test that shows it equal (a file of the "
                                               "repository); a definition: the test of its worked examples")
    formula: str | None = Field(None, description="a definition: the formula as its source states it")
    differs: str | None = Field(None, description="an optimization: where it departs from what it equals, and why; "
                                                  "a definition: that no code is known, and what the source "
                                                  "leaves open")

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @model_validator(mode="after")
    def _kind(self):
        if self.kind == "reference":
            if not (self.package and self.scorer and self.reference) or self.class_:
                raise ValueError("reference code names its scorer package, the package's scorer and what is run")
            return self
        if not self.class_ or self.package or self.scorer:
            raise ValueError(f"{self.kind} code names its class (module:Class)")
        if self.kind == "library" and not self.reference:
            raise ValueError("library code names the function it imports and the package's version (reference)")
        if self.kind == "optimization" and not (self.equal_to and self.test):
            raise ValueError("an optimization names what it is tested equal to (equal_to) and the test that shows "
                             "it (test)")
        if self.kind == "definition" and not (self.formula and self.differs and self.test):
            raise ValueError("a definition states its formula, says that no code is known (differs) and names the "
                             "test of its worked examples (test)")
        return self

    def functional(self) -> dict:
        """What decides the number: the class that runs here, or the outside code a package runs. How the entry
        is labelled (its kind, what it equals, its test, its formula) describes and is no part of the hash."""
        if self.kind == "reference":
            return {"package": self.package, "scorer": self.scorer, "reference": self.reference}
        return {"class": self.class_, **({"reference": self.reference} if self.reference else {})}


class Rate(_Doc):
    """A rate over a scorer's rows: the sum of the ``numerator`` values over the sum of the ``denominator`` values;
    a denominator of 1 is a mean of the rows."""

    numerator: list[str] = Field(min_length=1, description="the values of a row that are summed")
    denominator: list[str] | Literal[1] = Field(description="the values summed below the line, or 1: a mean")
    better: Literal["lower", "higher"] = Field(description="which way is better")


# ------------------------------------------------------------------------------------------------ toolchains

#: the platforms a toolchain may be pinned for (``linecaster.catalog.toolchains.platform``)
PLATFORMS = ("linux-aarch64", "linux-x86_64")
_HEX = {"sha256": re.compile(r"^[0-9a-f]{64}$"), "sha512": re.compile(r"^[0-9a-f]{128}$")}


def _https(url: str) -> str:
    if not url.startswith("https://"):
        raise ValueError(f"a toolchain is fetched over https only: {url!r}")
    return url


def _hex(kind: str, value: str) -> str:
    if not _HEX[kind].match(value):
        raise ValueError(f"not a {kind} in lowercase hexadecimal: {value!r}")
    return value


class Download(_Doc):
    """One pinned file: its URL and the SHA-256 its content must have."""

    url: str
    sha256: str

    @model_validator(mode="after")
    def _pinned(self):
        _https(self.url)
        _hex("sha256", self.sha256)
        return self


class CondaPart(_Doc):
    """Packages of a conda channel, unpacked into one prefix by a pinned micromamba (a single program): for each
    platform the program and the explicit list of packages, every file with its SHA-256. Nothing is solved when it
    is installed: the list is the solver's result, made when the toolchain was pinned."""

    kind: Literal["conda"]
    micromamba: dict[Literal[PLATFORMS], Download] = Field(description="platform -> micromamba's conda package (`.tar.bz2`), whose `bin/micromamba` is run")
    packages: dict[Literal[PLATFORMS], list[Download]] = Field(
        description="platform -> the packages, in the order they are linked")

    @model_validator(mode="after")
    def _packages(self):
        for platform, packages in self.packages.items():
            names = [p.url.rsplit("/", 1)[-1] for p in packages]
            if not packages or len(set(names)) != len(names):
                raise ValueError(f"conda packages of {platform}: none, or a file name twice")
            if any(not n.endswith((".conda", ".tar.bz2")) for n in names):
                raise ValueError(f"conda packages of {platform}: a file that is neither .conda nor .tar.bz2")
        return self


class TexlivePart(_Doc):
    """A TeX Live installation from the frozen repository of a finished year (``historic/systems/texlive/<year>/
    tlnet-final``), by TeX Live's own installer: the scheme and the packages named, with what they depend on. The
    installer's archive and the repository's package database are pinned by their published SHA-512; the database
    holds the SHA-512 of every package."""

    kind: Literal["texlive"]
    year: int = Field(ge=2020, description="the TeX Live release, whose repository no longer changes")
    repositories: list[str] = Field(min_length=1, description="the frozen repository (tlnet-final) on several "
                                                              "mirrors, tried in order")
    installer: str = Field("install-tl-unx.tar.gz", description="the installer's archive, in the repository")
    installer_sha512: str
    database: str = Field("tlpkg/texlive.tlpdb", description="the package database, in the repository (fetched "
                                                             "compressed, as <database>.xz)")
    database_sha512: str = Field(description="of the database uncompressed, as the repository publishes it")
    scheme: str = Field("scheme-infraonly", description="the scheme the installer installs")
    packages: list[str] = Field(min_length=1, description="the packages installed after it")

    @model_validator(mode="after")
    def _pinned(self):
        for url in self.repositories:
            _https(url)
        _hex("sha512", self.installer_sha512)
        _hex("sha512", self.database_sha512)
        bad = [x for x in (self.scheme, self.installer, self.database, *self.packages)
               if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/\-]*", x) or ".." in x]
        if bad:
            raise ValueError(f"not a TeX Live package or file name: {bad}")
        return self


class DebPart(_Doc):
    """The files of a Debian package (``.deb``) of its publisher's repository, unpacked into the part's folder as
    the package lays them out (``usr/...``): for each platform the package's URL and SHA-256, as the repository's
    index states it. Nothing of the package is run: no maintainer script, no ``dpkg``."""

    kind: Literal["deb"]
    packages: dict[Literal[PLATFORMS], Download] = Field(description="platform -> the package")

    @model_validator(mode="after")
    def _packages(self):
        if any(not p.url.endswith(".deb") for p in self.packages.values()):
            raise ValueError("deb packages: a file that is no .deb")
        return self


class Library(_Doc):
    """A shared library a toolchain puts on its ``lib`` path."""

    name: str = Field(pattern=r"^lib[A-Za-z0-9._+-]*\.so(\.[0-9]+)*$", description="its file name (libcuda.so.1)")
    load: bool = Field(False, description="whether check also loads it (dlopen), with the toolchain's environment")


class Applies(_Doc):
    """Where a toolchain is applied. Without one it is applied wherever something requires it. With one, only on
    a machine the condition holds on; elsewhere it is neither applied nor needed, and whoever requires it records
    which it was and why (``linecaster.catalog.toolchains.applies``)."""

    cuda_driver_below: str = Field(pattern=r"^[0-9]+\.[0-9]+$", description=(
        "applied where the machine's NVIDIA driver supports a CUDA version below this one (13.2), and CUDA "
        "initializes with the toolchain's library and then supports at least this one"))
    library: str = Field("libcuda.so.1", pattern=r"^lib[A-Za-z0-9._+-]*\.so(\.[0-9]+)*$",
                         description="the CUDA driver library asked, the machine's and the toolchain's")


class Program(_Doc):
    """A program a toolchain puts on its ``bin`` path, and what its version output must match."""

    name: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._+-]*$")
    version: str | None = Field(None, description="a regular expression the output of ``<name> <version_args>`` "
                                                  "must match somewhere")
    version_args: list[str] = Field(default_factory=lambda: ["--version"])

    @field_validator("version")
    @classmethod
    def _compiles(cls, v):
        if v is not None:
            try:
                re.compile(v)
            except re.error as e:
                raise ValueError(f"version pattern {v!r}: {e}") from None
        return v


class Probe(_Doc):
    """What a complete toolchain answers, checked without any code of the entry's."""

    kpsewhich: list[str] = Field(default_factory=list, description="files its kpsewhich must find (classes, "
                                                                   "packages, font definitions)")


class ToolchainDoc(_Doc):
    """A toolchain (``toolchains/<id>.yaml``): programs linecaster itself does not hold and a machine may lack,
    pinned so that every machine installs the same ones (``linecaster.catalog.toolchains``, ``linecaster toolchains
    install``). An entry is data only: its parts name installers linecaster implements (``kind``), and nothing an
    entry says is run as a command."""

    schema_: Literal["linecaster.toolchain"] = Field(alias="schema")
    id: str
    description: str = Field(min_length=1)
    platforms: list[Literal[PLATFORMS]] = Field(min_length=1, description="the platforms it is pinned for")
    parts: dict[str, CondaPart | TexlivePart | DebPart] = Field(
        min_length=1, description="part name -> what is installed into the folder of that name, in this order; a "
                                  "later part's installer may use the programs of an earlier one")
    bin: list[str] = Field(default_factory=list, description=(
        "its folders of programs, relative to the toolchain's folder, first on the path first; {texlive_platform} "
        "is TeX Live's name of the platform (aarch64-linux)"))
    lib: list[str] = Field(default_factory=list, description=(
        "its folders of shared libraries, relative to the toolchain's folder, first on the library path "
        "(LD_LIBRARY_PATH) first"))
    provides: list[Program] = Field(default_factory=list, description="the programs it must hold on its bin path")
    libraries: list[Library] = Field(default_factory=list, description="the libraries it must hold on its lib path")
    probe: Probe = Field(default_factory=Probe)
    applies: Applies | None = Field(None, description="where it is applied; without: wherever it is required")
    terms: str | None = Field(None, description="the license terms of what it installs, which whoever installs it "
                                                "accepts: said before anything is downloaded")
    download_mb: int = Field(gt=0, description="about how much is downloaded, in megabytes (the largest platform)")
    installed_mb: int = Field(gt=0, description="about how much it takes installed, in megabytes")
    provenance: Provenance = Field(default_factory=Provenance)
    support: Literal["core", "experimental", "legacy"] = "experimental"

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @model_validator(mode="after")
    def _whole(self):
        if not SLUG.match(self.id):
            raise ValueError(f"toolchain ids are lowercase slugs: {self.id!r}")
        if len(set(self.platforms)) != len(self.platforms):
            raise ValueError(f"platforms: one twice in {self.platforms}")
        for name, part in self.parts.items():
            if not re.fullmatch(r"[a-z][a-z0-9_-]*", name):
                raise ValueError(f"a part's name is its folder's, lowercase: {name!r}")
            tables = ((part.micromamba, part.packages) if isinstance(part, CondaPart)
                      else (part.packages,) if isinstance(part, DebPart) else ())
            for table in tables:
                if set(table) != set(self.platforms):
                    raise ValueError(f"part {name}: pinned for {sorted(table)}, not for the toolchain's "
                                     f"platforms {sorted(self.platforms)}")
        for field_name, folders in (("bin", self.bin), ("lib", self.lib)):
            for folder in folders:
                if folder.startswith("/") or ".." in folder or folder.split("/")[0] not in self.parts:
                    raise ValueError(f"{field_name}: {folder!r} is not a folder of one of the parts "
                                     f"{sorted(self.parts)}")
        if not self.bin and not self.lib:
            raise ValueError("a toolchain names its folders of programs (bin) or of libraries (lib)")
        if not self.provides and not self.libraries:
            raise ValueError("a toolchain names the programs (provides) or the libraries (libraries) it must hold")
        if (self.provides and not self.bin) or (self.libraries and not self.lib):
            raise ValueError("programs need a bin folder, libraries a lib folder")
        for what, names in (("provides", [p.name for p in self.provides]),
                            ("libraries", [x.name for x in self.libraries])):
            if len(set(names)) != len(names):
                raise ValueError(f"{what}: {'a program' if what == 'provides' else 'a library'} twice in {names}")
        if self.applies and not self.lib:
            raise ValueError("applies: a condition on the CUDA driver needs a lib folder that holds the library")
        return self

    def functional(self) -> dict:
        """What the hash covers: everything that decides what is installed and what counts as complete (the
        platforms, the parts with every pin, the bin and lib folders, the programs, the libraries, the probe, where
        it is applied), not the prose. What an entry does not state is not in it, so that a field added to the
        schema leaves the hashes of the entries without it as they are."""
        data = self.model_dump(mode="json", by_alias=True, include={"platforms", "parts", "bin", "provides", "probe"})
        more = self.model_dump(mode="json", by_alias=True, include={"lib", "libraries", "applies"})
        return {**data, **{key: value for key, value in more.items() if value}}


# ------------------------------------------------------------------------------------------- the scorer entry

class ScorerDoc(_Doc):
    """A scorer (``scorers/<id>.yaml``): one published measure computed by one implementation with fixed settings,
    in one slot. A different setting is a different scorer."""

    schema_: Literal["linecaster.scorer"] = Field(alias="schema")
    id: str
    slot: Literal[SCORER_SLOTS] = Field(description="what it compares (linecaster.evaluation.api)")
    metric: Metric
    implementation: Implementation
    settings: dict[str, Any] = Field(default_factory=dict, description="the implementation's settings")
    requires: list[str] = Field(default_factory=list, description="the toolchains it needs installed (ids); its "
                                                                  "hash covers each one's")
    rates: dict[str, Rate] = Field(min_length=1, description="rate name -> how it is computed from the rows; the "
                                                             "names are the entry's own")
    main: str | None = Field(None, description="the rate named by the measure alone (its other rates: <measure>_"
                                               "<rate>); unset, an entry's only rate; not part of the hash: it names "
                                               "columns and decides no number")
    provenance: Provenance = Field(default_factory=Provenance)
    support: Literal["core", "experimental", "legacy"] = "experimental"

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @field_validator("id")
    @classmethod
    def _id(cls, v):
        if not SLUG.match(v):
            raise ValueError(f"scorer ids are lowercase slugs: {v!r}")
        return v

    @field_validator("rates")
    @classmethod
    def _rates(cls, v):
        bad = [k for k in v if not re.fullmatch(r"[a-z][a-z0-9_]*", k)]
        if bad:
            raise ValueError(f"rate names are lowercase with underscores: {bad}")
        return v

    @model_validator(mode="after")
    def _main(self):
        if self.main is not None and self.main not in self.rates:
            raise ValueError(f"main: {self.main!r} is none of its rates ({', '.join(self.rates)})")
        return self

    @property
    def main_rate(self) -> str | None:
        """The rate the measure names alone: ``main``, else the only rate, else none."""
        return self.main or (next(iter(self.rates)) if len(self.rates) == 1 else None)

    def functional(self) -> dict:
        """What the hash covers: the slot, the code that runs, the settings and the rates (not the prose, and not
        how the implementation is labelled); and
        the toolchains it requires, which ``Catalog.scorer`` names with their hashes."""
        data = self.model_dump(mode="json", by_alias=True, include={"slot", "settings", "rates"})
        if self.requires:
            data["requires"] = list(self.requires)
        data["implementation"] = self.implementation.functional()
        return data


# ------------------------------------------------------------------------------- normalizations, strategies

#: what a normalization is for: writing a text, comparing two (casefolding, dropping punctuation), or both
USES = ("output", "comparison")
#: the rules a normalization may hold, exactly one each: on characters (``text``), or on a document's structure
#: (the source's edits, divided words, division marks, flow)
TEXT_RULES = ("unicode", "map", "patterns", "case", "keep", "whitespace", "latex", "entities")
STRUCTURE_RULES = ("edits", "divided_words", "division_marks", "flow")


class Pattern(_Doc):
    match: str = Field(description="a regular expression (Python's re, or the regex package's with engine regex)")
    flags: list[Literal["I", "M", "S"]] = Field(default_factory=list, description="re flags: I, M, S")
    replace: str = Field(" ", description="what a match becomes")
    engine: Literal["re", "regex"] = Field("re", description="the engine: Python's re, or the regex package (Unicode "
                                                            "properties such as \\p{Ll}, variable-width lookbehind)")

    @model_validator(mode="after")
    def _compiles(self):
        if self.engine == "regex":
            import regex as engine
        else:
            engine = re
        try:
            engine.compile(self.match)
        except engine.error as e:
            raise ValueError(f"pattern {self.match!r}: {e}") from None
        return self

    @model_serializer(mode="wrap")
    def _default_engine_left_out(self, handler):
        # Note: the default engine is left out, so that a pattern written before the field existed keeps its hash.
        data = handler(self)
        if data.get("engine") == "re":
            del data["engine"]
        return data


class Keep(_Doc):
    """The characters kept; every run of others becomes one space."""

    categories: list[Literal["L", "M", "N", "P", "S", "Z", "C"]] = Field(
        default_factory=list, description="Unicode general categories (by their first letter)")
    ranges: list[str] = Field(default_factory=list, description="character ranges, e.g. a-z, 0-9")
    also: str = Field("", description="further characters kept, e.g. U+FFFD (an illegible character)")


class Rule(_Doc):
    """A normalization's rule: exactly one field set."""

    unicode: Literal["NFC", "NFKC"] | None = Field(None, description="a Unicode normalization form")
    map: dict[str, str] | None = Field(None, description="a table: each key (a character or a sequence; the longest "
                                                         "first) becomes its value ('' removes it)")
    patterns: list[Pattern] | None = Field(None, description="regular expressions, applied in order")
    case: Literal["fold", "lower"] | None = Field(None, description="Unicode case folding, or lowercasing")
    keep: Keep | None = Field(None, description="only these characters; every run of others one space")
    whitespace: Literal["collapse"] | None = Field(None, description="every run of whitespace one space, trimmed")
    latex: Literal["text"] | None = Field(None, description="each LaTeX formula as the characters it prints "
                                                       "(linecaster.normalization.latex), for comparison")
    entities: Literal["decode"] | None = Field(None, description="each HTML character reference that ends in a "
                                                                 "semicolon as the character it stands for")
    edits: list[Literal["corrected", "expanded", "regularized"]] | None = Field(
        None, description="the source's own edits of these kinds, applied (a document's edit spans)")
    divided_words: Literal["source"] | None = Field(
        None, description="a word divided across lines or pages, joined where the source marks it (joined edits)")
    division_marks: Literal["unicode-marks"] | None = Field(
        None, description="a named method resolving the division marks no source marked")
    flow: bool | None = Field(None, description="a block's rows joined into running text")

    @model_validator(mode="after")
    def _one(self):
        set_ = [k for k in (*TEXT_RULES, *STRUCTURE_RULES) if getattr(self, k) is not None]
        if len(set_) != 1:
            raise ValueError(f"a normalization holds exactly one rule ({', '.join((*TEXT_RULES, *STRUCTURE_RULES))}); "
                             f"this one: {set_ or 'none'}")
        return self

    @property
    def kind(self) -> str:
        return next(k for k in (*TEXT_RULES, *STRUCTURE_RULES) if getattr(self, k) is not None)


class NormalizationDoc(_Doc):
    """One named normalization (``normalizations/<id>.yaml``): one concern, one rule, applied when a text is written
    or two are compared, never stored in a record."""

    schema_: Literal["linecaster.normalization"] = Field(alias="schema")
    id: str
    description: str = Field(min_length=1)
    scripts: list[str] = Field(default_factory=lambda: ["*"], description="ISO 15924 codes it is meant for, * any")
    languages: list[str] = Field(default_factory=list, description="BCP 47 tags it is meant for (empty: none in "
                                                                   "particular); a language-specific one is never "
                                                                   "applied unless named")
    use: list[Literal[USES]] = Field(description="output, comparison, or both")
    subsumes: list[str] = Field(default_factory=list, description="normalizations whose effect this one includes "
                                                                  "(nfkc: ligatures, long-s), for the ground truth's "
                                                                  "conventions check")
    sources: list[str] = Field(default_factory=list, description="the papers, specifications or code it follows, each "
                                                                 "as a citation or URL; none: linecaster's own rule "
                                                                 "(not part of its functional content)")
    rule: Rule

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @field_validator("id")
    @classmethod
    def _id(cls, v):
        if not SLUG.match(v) or v == "literal":
            raise ValueError(f"normalization ids are lowercase slugs, not 'literal': {v!r}")
        return v


class StrategyDoc(_Doc):
    """A transcription strategy (``strategies/<id>.yaml``): an ordered list of normalizations, for writing texts or
    comparing them (a lane). ``literal`` is the built-in strategy without any."""

    schema_: Literal["linecaster.strategy"] = Field(alias="schema")
    id: str
    description: str = Field(min_length=1)
    use: Literal[USES] = Field(description="output (a text written) or comparison (a lane)")
    normalizations: list[str] = Field(description="the normalizations by id, in the order they apply")
    sources: list[str] = Field(default_factory=list, description="the papers, specifications or code it follows, each "
                                                                 "as a citation or URL; none: linecaster's own rule "
                                                                 "(not part of its functional content)")
    differs: str | None = Field(None, description="where it departs from the sources it follows, and why (not part "
                                                  "of its functional content)")

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @field_validator("id")
    @classmethod
    def _id(cls, v):
        if not SLUG.match(v) or v == "literal":
            raise ValueError(f"strategy ids are lowercase slugs, not 'literal' (built in): {v!r}")
        return v


# ------------------------------------------------------------------------------------------- scored texts

class ScoredTextDoc(_Doc):
    """A scored text (``scored-texts/<id>.yaml``): what of a page a scoring compares, both sides rendered under the
    benchmark's rendering policy in their layers (``truth``, ``output``; ``linecaster.evaluation.render``) and
    written by its output strategy. With a ``class``, that class makes the two strings each lane compares from
    them (``linecaster.evaluation.render.ScoredText``), with its ``settings``. ``slots``: the slots whose scorers
    may compare it (default: every slot that compares texts). Its functional content is everything but the
    description and the sources."""

    schema_: Literal["linecaster.scored-text"] = Field(alias="schema")
    id: str
    description: str = Field(min_length=1)
    truth: list[str] = Field(min_length=1, description="the layers of the ground truth rendered")
    output: list[str] = Field(min_length=1, description="the layers of the output rendered")
    class_: str | None = Field(None, alias="class", description="code that makes the two strings of a lane from "
                                                               "both sides' texts: module:Class")
    settings: dict[str, Any] = Field(default_factory=dict, description="the class's settings")
    slots: list[Literal[SCORER_SLOTS]] | None = Field(None, description="the slots whose scorers may compare it "
                                                                         "(unset: text, element and table)")
    sources: list[str] = Field(default_factory=list, description="the papers, specifications or code it follows, each "
                                                                 "as a citation or URL; none: linecaster's own rule "
                                                                 "(not part of its functional content)")

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @field_validator("id")
    @classmethod
    def _id(cls, v):
        if not SLUG.match(v):
            raise ValueError(f"scored text ids are lowercase slugs: {v!r}")
        return v

    @field_validator("truth", "output")
    @classmethod
    def _layers(cls, v):
        from linecaster.data.policy import LAYERS

        unknown = [x for x in v if x not in LAYERS]
        if unknown:
            raise ValueError(f"unknown layers {unknown}; known: {', '.join(LAYERS)}")
        return v

    @model_validator(mode="after")
    def _settings(self):
        if self.settings and not self.class_:
            raise ValueError("settings are a class's: a scored text without a class has none")
        return self

    def functional(self) -> dict:
        """What decides the texts compared: every field but the schema, the id, the description and the sources."""
        return self.model_dump(mode="json", by_alias=True, exclude_none=True,
                               exclude={"schema_", "id", "description", "sources"})


# ------------------------------------------------------------------------------------------------ matchings

class MatchingDoc(_Doc):
    """A matching (``matchings/<id>.yaml``): how a page's elements of the ground truth are matched to the output's
    before the scorers of elements, tables, formulas and the reading order compare them
    (``linecaster.evaluation.matching``): the class that matches, with its settings. The numbers a benchmark tunes
    (containment, n-grams, candidates, ...) are the benchmark's ``elements``. Its functional content is the class
    and the settings."""

    schema_: Literal["linecaster.matching"] = Field(alias="schema")
    id: str
    description: str = Field(min_length=1)
    class_: str = Field(alias="class", description="the code that matches: module:Class")
    settings: dict[str, Any] = Field(default_factory=dict, description="the class's settings")
    sources: list[str] = Field(default_factory=list, description="the papers, specifications or code it follows, each "
                                                                 "as a citation or URL; none: linecaster's own rule "
                                                                 "(not part of its functional content)")
    differs: str | None = Field(None, description="where it departs from the sources it follows, and why (not part "
                                                  "of its functional content)")

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @field_validator("id")
    @classmethod
    def _id(cls, v):
        if not SLUG.match(v):
            raise ValueError(f"matching ids are lowercase slugs: {v!r}")
        return v

    def functional(self) -> dict:
        """What decides the groups: the class and its settings."""
        return {"class": self.class_, "settings": dict(self.settings)}


# ------------------------------------------------------------------------------------- comparison policies

class EditionTest(_Doc):
    """When two transcriptions are of the same edition: at least ``aligned`` of the first's words are aligned as
    equal, and of the second's page breaks at least ``breaks_tested`` can be tested (the word after the break is
    aligned) and at least ``breaks_land`` of those land within ``tolerance`` words of a page start of the first."""

    aligned: float = Field(0.8, ge=0, le=1, description="the share of the first text's words aligned as equal")
    breaks_tested: int = Field(5, ge=1, description="the page breaks of the second text that must be testable")
    breaks_land: float = Field(0.7, ge=0, le=1, description="the share of the tested breaks that must land on a "
                                                            "page start of the first text")
    tolerance: int = Field(2, ge=0, description="how many words from a page start a break may land")


class ComparisonDoc(_Doc):
    """A comparison policy (``comparisons/<id>.yaml``): how two transcriptions of one edition are compared word by
    word (``linecaster.evaluation.comparison``): what of each page is compared (a rendering policy and its layers),
    the comparison strategy both go through, the alignment anchors' length, the size up to which a difference is small,
    and the edition test. Its functional content is everything but ``description``."""

    schema_: Literal["linecaster.comparison"] = Field(alias="schema")
    id: str
    description: str = Field(min_length=1)
    rendering: str = Field(description="the rendering policy whose layers are compared (a policy entry's id)")
    layers: list[str] = Field(default_factory=lambda: ["body"], description="the layers of each page compared")
    strategy: str = Field("reading", description="the comparison strategy both texts go through: a strategy's id "
                                                 "or normalizations joined by +")
    ngram: int = Field(6, ge=2, description="the length of the word n-grams that anchor the alignment (each "
                                            "unique on both sides)")
    small: int = Field(3, ge=1, description="the most words a side a small difference has (it is classified); a "
                                            "larger one is a large difference")
    edition: EditionTest = Field(default_factory=EditionTest, description="the edition test")
    sources: list[str] = Field(default_factory=list, description="the papers, specifications or code it follows, each "
                                                                 "as a citation or URL; none: linecaster's own rule "
                                                                 "(not part of its functional content)")

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @field_validator("id")
    @classmethod
    def _id(cls, v):
        if not SLUG.match(v):
            raise ValueError(f"comparison policy ids are lowercase slugs: {v!r}")
        return v

    def functional(self) -> dict:
        """What decides the comparison: every field but the schema, the id, the description and the sources."""
        return self.model_dump(mode="json", exclude={"schema_", "id", "description", "sources"})


# ---------------------------------------------------------------------------------------------- schemas

#: the JSON Schemas' folder, shipped with the package
SCHEMA_DIR = Path(__file__).resolve().parent / "schemas"


def schema_file(schema_id: str) -> str:
    """``linecaster.preset`` -> ``preset.json`` (a catalog file, versioned by the release);
    ``linecaster.evidence/2`` -> ``evidence-2.json`` (a data format, with its own version)."""
    kind, _, n = schema_id.removeprefix("linecaster.").partition("/")
    return f"{kind}-{n}.json" if n else f"{kind}.json"
