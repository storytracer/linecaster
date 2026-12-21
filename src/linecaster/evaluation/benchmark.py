"""The benchmark format (``linecaster.benchmark/4``): how runs are scored against one ground truth. A benchmark
definition is a YAML file in the evaluation's repository; linecaster reads and checks it, and ships none.

A benchmark names its measures (``measures``: measure -> scorer id, a catalog entry) or a scoring recipe
(``scoring``, which names them): linecaster prescribes none, and a benchmark without either is refused. A measure is
the name the benchmark gives one scorer; the scoring's rates and columns are named after it (``cer: ocrd-cer`` gives
``cer_full_diplomatic``), and every record names the scorer with its hash. Its hash (``sha256``) covers its
functional content: everything but ``description``, with each measure's scorer's, each lane's and the output
strategy's hash; evidence records name it with the benchmark's ``id@edition``, so two records with the same
benchmark hash were scored the same way.
"""
from __future__ import annotations

import hashlib
import json
import warnings
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from linecaster.data.sample import DEFAULT_SEED, listing_sha256
from linecaster.evaluation.lanes import DEFAULT_LANE, LEGACY, lane, resolve

SCHEMA = "linecaster.benchmark/4"
#: the page's summaries a benchmark may ask for besides its scorers' rows (``linecaster.evaluation.metrics``)
SUMMARIES = ("role_words", "confusion")
#: the slots whose scorers need the page's elements cut and matched
ELEMENT_SLOTS = ("element", "table", "formula", "order")


class BenchmarkWarning(UserWarning):
    """An older benchmark format names a measure that has another name now, or a setting no scorer has."""


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Dataset(_Model):
    """The ground truth: where it is and how it is read."""

    repo: str = Field(description="the dataset, repo@revision (a revision always)")
    transcription: str = Field("ground_truth", description="the name of its transcription in the page records")
    importer: str = Field(description="what made the page records from the dataset: a linecaster reader "
                                      "(alto, page, hocr, docling, text, markdown) or the evaluation's own (module:function)")

    @model_validator(mode="after")
    def _revision(self):
        if "@" not in self.repo or not self.repo.split("@", 1)[1]:
            raise ValueError(f"dataset {self.repo!r}: name its revision (repo@revision)")
        return self


class PageSet(_Model):
    """The pages scored: a sample rule (``linecaster.data.sample``) or an explicit list, with its hash."""

    rule: dict | None = Field(None, description="a sample rule: seed, items, per_item, pages")
    ids: list[str] | None = Field(None, description="the page ids, when the set is a list")
    sha256: str = Field(description="sha256:<hex> of the page ids, sorted, one per line (data.sample.listing_sha256)")
    profile_language: str | None = Field(None, description="the language (BCP 47) page profiles are computed with "
                                         "where a page records none (linecaster.evaluation.profile)")
    stratum_counts: list[dict] | None = Field(None, description="with strata rules, per stratum: name, listed (its "
                                              "pages in the ground truth), selected (in the page set)")
    no_stratum: int | None = Field(None, description="with strata rules: the ground truth's pages in no stratum")

    @model_validator(mode="after")
    def _listed(self):
        if self.ids is not None and listing_sha256(self.ids) != self.sha256:
            raise ValueError("pages: sha256 is not the hash of the listed ids")
        return self


class Supports(_Model):
    """What the ground truth has: a scorer or a summary that needs what it lacks is refused."""

    roles: list[str] = Field(default_factory=list, description="the content roles it marks")
    boxes: bool = Field(False, description="its regions have boxes")
    reading_order: bool = Field(False, description="it orders its blocks")
    notes: bool = Field(False, description="it marks notes")
    continuations: bool = Field(False, description="it marks paragraphs continued across pages")


class ElementSettings(_Model):
    """How elements are cut and matched (``linecaster.evaluation.elements``, ``linecaster.evaluation.matching``):
    the matching (a catalog entry) and the numbers it is run with."""

    matching: str = Field("ngram-containment", description="the matching (a catalog entry, matchings/<id>.yaml)")
    lane: str = Field("alnum", description="the lane elements are matched by: alnum (letters, marks and digits of "
                                           "any script) by default, whatever the scored lanes")
    tables: Literal["data", "all"] = Field("data", description="which tables are tables: data (printed as tables; "
                                                               "linecaster.evaluation.tables) or all; the rest is text")
    containment: float = Field(0.5, gt=0, le=1, description="the least share of an element that must lie in its match")
    short: int = Field(4, ge=1, description="an element shorter than this many units needs that similarity instead")
    ngram: int = Field(3, ge=1, description="the n-grams of units candidates share")
    candidates: int = Field(8, ge=1, description="candidates per element")
    stop: int = Field(64, ge=1, description="an n-gram in more elements than this counts for none")
    max_cells: int = Field(500_000_000, ge=1, description="past this many aligned units a page is one group")

    def settings(self):
        """The numbers the matching is run with (``linecaster.evaluation.matching.Settings``)."""
        from linecaster.evaluation.matching import Settings

        return Settings(self.containment, self.short, self.ngram, self.candidates, self.stop, self.max_cells)


class Bootstrap(_Model):
    """The percentile bootstrap of every rate's interval: what is resampled (``over``: ``items``, each with all its
    pages; ``clusters``, each the pages that share the page value ``cluster``, ``metadata.title`` for one, an item
    never split over two), the seed, the number of resamples and the level."""

    seed: int = DEFAULT_SEED
    resamples: int = Field(1000, ge=0)
    level: float = Field(0.95, gt=0, lt=1)
    over: Literal["items", "clusters"] = "items"
    cluster: str | None = Field(None, description="with over: clusters, the page value that names a page's cluster "
                                                  "(linecaster.evaluation.truth.page_values: metadata.<key>, "
                                                  "source.<field>, a recorded scheme)")

    @model_validator(mode="after")
    def _cluster(self):
        if (self.over == "clusters") != (self.cluster is not None):
            raise ValueError("bootstrap: over clusters names the page value of a cluster (cluster: metadata.title), "
                             "over items none")
        return self


class Measure(_Model):
    """A measure of a benchmark: its scorer (a catalog entry, by id) and how its rows are pooled into a rate
    (``linecaster.evaluation.aggregate.POOLINGS``: ``micro``, the summed numerators over the summed denominators;
    ``macro``, the mean of the pages' rates)."""

    scorer: str = Field(description="the scorer, by id")
    pooling: Literal["micro", "macro"] = Field(description="micro: the rows' values pooled; macro: the mean of the "
                                                           "pages' rates, each page with a nonzero denominator once")


class Benchmark(_Model):
    """A benchmark definition (``linecaster.benchmark/4``). ``read_benchmark`` reads the older formats as one: their
    scorers and metrics by this release's scorers that give the same numbers, each under the measure that keeps its
    rates' names."""

    schema_: Literal["linecaster.benchmark/4"] = Field(SCHEMA, alias="schema")
    id: str
    edition: int = Field(1, ge=1)
    description: str = ""
    dataset: Dataset
    pages: PageSet
    supports: Supports = Field(default_factory=Supports)
    policy: str = Field("page-layers", description="the rendering policy both sides are rendered with")
    scoring: str | None = Field(None, description="a scoring recipe (a recipe of the pipeline score.v1): its "
                                                  "measures, and its texts and lanes where this file names none")
    measures: dict[str, Measure] = Field(default_factory=dict, description="measure -> its scorer (a catalog "
                                         "entry) and pooling: the rates and columns are named after the measure; in "
                                         "place of scoring")
    summaries: list[Literal[SUMMARIES]] = Field(default_factory=list, description="the page's summaries besides the "
                                                "scorers' rows: role_words (the words per content role), confusion "
                                                "(the role confusion of regions matched by their boxes)")
    texts: list[str] = Field(default_factory=lambda: ["full", "body"], description="the scored texts (catalog "
                             "entries, scored-texts/<id>.yaml)")
    output: str = Field("literal", description="the output strategy both texts are written with (literal: as read)")
    lanes: list[str] = Field(default_factory=lambda: [DEFAULT_LANE], description="the lanes: comparison strategies")
    elements: ElementSettings = Field(default_factory=ElementSettings,
                                      description="how elements are cut and matched (for scorers of the element, "
                                                  "table, formula and order slots)")
    bootstrap: Bootstrap = Field(default_factory=Bootstrap)
    strata: list[str] = Field(default_factory=list, description="page or item fields to report rates by")

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @model_validator(mode="before")
    @classmethod
    def _plain_measures(cls, data):
        if isinstance(data, dict) and isinstance(data.get("measures"), dict):
            data = {**data, "measures": {m: {"scorer": v, "pooling": "micro"} if isinstance(v, str) else v
                                         for m, v in data["measures"].items()}}
        return data

    @model_validator(mode="after")
    def _known(self):
        from linecaster.catalog.registry import catalog
        from linecaster.errors import CatalogError

        c = catalog()
        if bool(self.scoring) == bool(self.measures):
            recipes = ", ".join(sorted(k for k, (_, r) in c.recipes.items() if r.measures)) or "none"
            raise ValueError("a benchmark names its measures (measures: {name: scorer id}) or a scoring recipe "
                             "(scoring: ID), one of the two: linecaster prescribes no metric. Scoring recipes: "
                             f"{recipes}; scorers: {', '.join(sorted(c.scorers))}")
        try:
            if self.scoring:
                recipe = c.scoring(self.scoring)
                self.measures = {m: Measure(scorer=sid, pooling=recipe.options.get("pooling", "micro"))
                                 for m, sid in recipe.measures.items()}
                for name in ("texts", "lanes"):
                    if name not in self.model_fields_set and name in recipe.options:
                        setattr(self, name, list(recipe.options[name]))
            from linecaster.catalog.schema import check_measures

            check_measures(self.bound)
            for sid in self.bound.values():
                c.scorer(sid)
        except CatalogError as e:
            raise ValueError(e.args[0]) from None
        from linecaster.evaluation.aggregate import rate_keys

        stems = [s for _, _, _, s, _ in rate_keys(self.bound)]
        twice = sorted({s for s in stems if stems.count(s) > 1})
        if twice:
            raise ValueError(f"measures: two rates named {', '.join(twice)} (a measure's rates are named "
                             f"<measure> and <measure>_<rate>)")
        unknown = sorted(set(self.texts) - set(c.scored_texts))
        if unknown:
            raise ValueError(f"texts: unknown {unknown}; known: {sorted(c.scored_texts)}")
        self._texts_compared()
        try:
            self.lanes = [lane(x) for x in self.lanes]
        except KeyError as e:
            raise ValueError(f"lanes: {e.args[0]}") from None
        try:
            written = c.strategy(self.output, use="output")      # known, and meant for writing texts
        except CatalogError as e:
            raise ValueError(f"output: {e.args[0]}") from None
        structural = [n.id for n in written.normalizations if not n.text_rule]
        if structural:
            raise ValueError(f"output: {self.output} holds normalizations of a document's structure "
                             f"({', '.join(structural)}), which scoring cannot apply to a page's text")
        from linecaster.evaluation.profile import PROFILE

        unknown = [s for s in self.strata if s.startswith("profile.") and s.removeprefix("profile.") not in PROFILE]
        if unknown:
            raise ValueError(f"strata: {', '.join(unknown)}: the page profile's dimensions are {', '.join(PROFILE)}")
        ordered = self.in_slot("order")
        if ordered and not self.supports.reading_order:
            raise ValueError(f"{', '.join(f'{m} ({self.bound[m]})' for m in ordered)} need a ground truth that "
                             f"orders its blocks "
                             f"(supports.reading_order)")
        try:
            self.elements.lane = lane(self.elements.lane)
        except KeyError as e:
            raise ValueError(f"elements.lane: {e.args[0]}") from None
        if self.elements.matching not in c.matchings:
            raise ValueError(f"elements.matching: unknown {self.elements.matching!r}; known: "
                             f"{', '.join(sorted(c.matchings))}")
        self._columns_apart()
        if "role_words" in self.summaries and not self.supports.roles:
            raise ValueError("role_words needs roles the ground truth marks (supports.roles)")
        if "confusion" in self.summaries and not self.supports.boxes:
            raise ValueError("confusion needs a ground truth with boxes (supports.boxes)")
        return self

    def _texts_compared(self) -> None:
        """Refuse a scored text that a measure's slot does not compare (its entry's ``slots``): each text of the
        slots of texts, elements and tables, the first text for formulas."""
        from linecaster.evaluation.render import scored_text

        for m in self.measures:
            slot = self.slot_of(m)
            texts = self.texts if slot in ("text", "element", "table") else self.texts[:1] if slot == "formula" else []
            refused = [t for t in texts if slot not in scored_text(t).slots]
            if refused:
                raise ValueError(f"texts: {', '.join(refused)} is compared by no scorer of the {slot} slot "
                                 f"({m}: {self.bound[m]})")

    def _columns_apart(self) -> None:
        """Refuse measures whose rates' columns collide (``cer`` and ``cer_full_diplomatic``) or take a name of the
        columns a scoring writes besides them (``role_precision_<role>``, ``role_recall_<role>``,
        ``<column>_neutral_<lane>``, ``furniture_written_<lane>``)."""
        from linecaster.evaluation.aggregate import PER_TEXT, column, rate_keys

        columns: dict[str, str] = {}
        for measure, _, slot, name, _ in rate_keys(self.bound):
            if measure.startswith(("role_precision_", "role_recall_", "furniture_written_")) or "_neutral_" in name:
                raise ValueError(f"measures: {measure}: role_precision_, role_recall_, furniture_written_ and "
                                 f"_neutral_ name columns a scoring writes besides the measures")
            for text in (self.texts if slot in PER_TEXT else [None]):
                for ln in (self.lanes if slot in PER_TEXT else [None]):
                    col = column(name, slot, text, ln)
                    if col in columns and columns[col] != measure:
                        raise ValueError(f"measures: {columns[col]} and {measure} both name the column {col}")
                    columns[col] = measure

    @property
    def bound(self) -> dict[str, str]:
        """Measure -> its scorer's id, in the measures' order."""
        return {m: spec.scorer for m, spec in self.measures.items()}

    @property
    def scorers(self) -> list[str]:
        """The measures' scorer ids, in the measures' order."""
        return list(self.bound.values())

    def measure_of(self, scorer_id: str) -> str:
        """The measure that names the scorer ``scorer_id``."""
        return next(m for m, sid in self.bound.items() if sid == scorer_id)

    def pooling(self, measure: str) -> str:
        """How the measure's rows are pooled into its rates."""
        return self.measures[measure].pooling

    def slot_of(self, measure: str) -> str:
        from linecaster.catalog.registry import catalog

        return catalog().scorer(self.measures[measure].scorer).content["slot"]

    def in_slot(self, *slots: str) -> list[str]:
        """The benchmark's measures whose scorers fill ``slots``, in its order."""
        return [m for m in self.measures if self.slot_of(m) in slots]

    @property
    def element_metrics(self) -> bool:
        """Whether any measure's scorer needs the page's elements cut and matched."""
        return bool(self.in_slot(*ELEMENT_SLOTS))

    @property
    def ref(self) -> str:
        return f"{self.id}@{self.edition}"

    @property
    def sha256(self) -> str:
        """The hash of what it does: everything but ``description``, with each scorer's, each lane's and the output
        strategy's hash (a change of one of them in a release changes it)."""
        from linecaster.catalog.registry import catalog

        c = catalog()
        content = self.model_dump(mode="json", by_alias=True, exclude={"description"})
        if content["pages"].get("profile_language") is None:                 # unset: benchmarks without one keep
            content["pages"].pop("profile_language", None)                   # their hash
        content["pages"].pop("stratum_counts", None)                         # counts describe, they decide nothing
        content["pages"].pop("no_stratum", None)
        if not self.element_metrics:
            del content["elements"]                            # settings of what is not scored
        else:
            content["elements"].pop("matching")                # benchmark/4 had one matching: hashed as before
        content["measures"] = {m: {"id": spec.scorer, "sha256": c.scorer(spec.scorer).sha256,
                                   **({"pooling": spec.pooling} if spec.pooling != "micro" else {})}
                               for m, spec in self.measures.items()}
        if content["bootstrap"].get("cluster") is None:      # over items: hashed as before
            content["bootstrap"].pop("cluster", None)
        content["lanes"] = [{"id": x, "sha256": resolve(x).sha256} for x in self.lanes]
        content["output"] = {"id": self.output, "sha256": c.strategy(self.output, use="output").sha256}
        return "sha256:" + hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()


#: a benchmark/2 metric -> the scorers that give the same numbers (and the summaries that were metrics)
METRIC_SCORERS = {
    "cer": ("cer",), "token_recall": ("bag-of-words",), "over_extraction": ("bag-of-words",),
    "elements": ("element-cer", "ned"), "tables": ("teds", "teds-structure"),
    "formulas": ("formula-cer", "formula-ned"), "reading_order": ("order-kendall", "order-edit"),
}
#: the metrics of a benchmark/2 that named none
_DEFAULT_METRICS_2 = ("cer", "token_recall", "over_extraction", "elements", "tables", "formulas", "reading_order")


def upgrade_benchmark_2(data: dict) -> dict:
    """A ``benchmark/2`` definition as ``benchmark/3``: its metrics by the scorers of 0.18 that gave the same numbers
    (``METRIC_SCORERS``), ``role_words`` and ``confusion`` as summaries. Warned of (``BenchmarkWarning``): the word
    recall and the share of extra words, which are the bag-of-words error's counts now; the tables' recall and
    precision, which are no rates any more; a unit or a tokenizer no scorer has."""
    out = {k: v for k, v in data.items() if k not in ("metrics", "unit", "words", "schema")}
    out["schema"] = "linecaster.benchmark/3"
    supports = data.get("supports") or {}
    metrics = list(data["metrics"]) if "metrics" in data else [
        m for m in _DEFAULT_METRICS_2 if m != "reading_order" or supports.get("reading_order")]
    unit, words = data.get("unit", "grapheme"), data.get("words", "uax29")
    scorers: list[str] = []
    for m in metrics:
        for sid in METRIC_SCORERS.get(m, ()):
            sid = "cer-codepoint" if sid == "cer" and unit == "codepoint" else sid
            if sid not in scorers:
                scorers.append(sid)
    out["scorers"] = scorers
    out["summaries"] = [m for m in metrics if m in SUMMARIES]
    said = []
    if {"token_recall", "over_extraction"} & set(metrics):
        said.append("token_recall and over_extraction are no rates any more: the scorer bag-of-words reports the "
                    "bag-of-words error (bag_of_words) from the same word counts, which stay in the rows")
    if "tables" in metrics:
        said.append("table_recall and table_precision are no rates any more: a table's row says whether it was "
                    "output as a table (as_table), and a missed table scores 0")
    if unit == "codepoint" and set(scorers) - {"cer-codepoint", "bag-of-words"}:
        said.append("unit codepoint: cer-codepoint counts code points; the scorers of elements, tables and formulas "
                    "count grapheme clusters")
    if words != "uax29" and "bag-of-words" in scorers:
        said.append(f"words {words}: bag-of-words cuts words by UAX #29")
    for message in said:
        warnings.warn(f"benchmark {data.get('id')}: {message}", BenchmarkWarning, stacklevel=3)
    return out


#: the scorer ids of linecaster 0.18 (benchmark/3, score/2, evidence/3, page-measures/1) -> this release's scorer
#: that computes the same numbers, and the measure that keeps the old rates' names. Read only by the readers of those
#: formats: an old id in a file of the current format, or on the command line, is refused.
SCORERS_0_18 = {
    "cer": ("ocrd-cer", "cer"), "cer-codepoint": ("ocrd-cer-codepoint", "cer_codepoint"),
    "bag-of-words": ("ocrd-bag-of-words", "bag_of_words"), "element-cer": ("ocrd-cer-element", "element_cer"),
    "formula-cer": ("ocrd-cer-formula", "formula_cer"), "ned": ("omnidocbench-edit-element", "element_ned"),
    "formula-ned": ("omnidocbench-edit-formula", "formula_ned"), "order-edit": ("omnidocbench-edit-order", "order_edit"),
    "order-kendall": ("kendall-tau-order", "order_kendall"), "teds": ("pubtabnet-teds", "teds"),
    "teds-structure": ("pubtabnet-teds-structure", "teds_s"),
    "dinglehopper-cer": ("ocrd-cer-dinglehopper", "dinglehopper_cer"),
    "dinglehopper-wer": ("ocrd-wer-dinglehopper", "dinglehopper_wer"),
    "omnidocbench": ("omnidocbench-suite", "omnidocbench"),
    "omnidocbench-cdm": ("omnidocbench-cdm-suite", "omnidocbench_formula"),
    "recall": ("bhl-ocr-eval-recall", "recall"), "over-extraction": ("bhl-ocr-eval-over-extraction", "over_extraction"),
}
#: the scoring recipes of linecaster 0.18: their scorers and options, which a benchmark/3 naming one is read with
RECIPES_0_18 = {
    "cer-wer-bow-teds-order": (("cer", "dinglehopper-wer", "bag-of-words", "teds", "teds-structure", "order-edit"),
                               {"texts": ["full", "body"], "lanes": ["diplomatic", "reading"]}),
    "omnidocbench-suite": (("omnidocbench",), {"texts": ["full"], "lanes": ["diplomatic"]}),
    "omnidocbench-suite-cdm": (("omnidocbench", "omnidocbench-cdm"), {"texts": ["full"], "lanes": ["diplomatic"]}),
}


def upgrade_benchmark_3(data: dict) -> dict:
    """A ``benchmark/3`` definition as ``benchmark/4``: its scorers (0.18's ids, or those of the 0.18 scoring recipe
    it names, with the recipe's texts and lanes where it named none: ``RECIPES_0_18``) as measures, each by the scorer
    of this release that computes the same numbers, named so that its rates keep their names (``SCORERS_0_18``)."""
    out = {k: v for k, v in data.items() if k not in ("scorers", "scoring", "schema")}
    out["schema"] = SCHEMA
    scorers = list(data.get("scorers") or ())
    if bool(scorers) == bool(data.get("scoring")):
        raise ValueError("benchmark/3: a benchmark names its scorers or a scoring recipe (scoring: ID), one of the two")
    if data.get("scoring"):
        from linecaster.catalog.registry import entry_id

        rid = entry_id(data["scoring"])
        if rid not in RECIPES_0_18:
            raise ValueError(f"benchmark/3: {data['scoring']} was no scoring recipe of linecaster 0.18")
        scorers, options = RECIPES_0_18[rid]
        out.update({k: v for k, v in options.items() if k not in data})
    unknown = [sid for sid in scorers if sid not in SCORERS_0_18]
    if unknown:
        raise ValueError(f"benchmark/3: scorers {unknown} were no scorers of linecaster 0.18")
    out["measures"] = {SCORERS_0_18[sid][1]: SCORERS_0_18[sid][0] for sid in scorers}
    warnings.warn(f"benchmark {data.get('id')}: read as benchmark/4: its scorers of linecaster 0.18 as measures of "
                  f"this release's scorers that compute the same numbers", BenchmarkWarning, stacklevel=3)
    return out


def read_benchmark(data: dict) -> Benchmark:
    """A benchmark definition: ``benchmark/4`` as it is; ``benchmark/3`` upgraded (``upgrade_benchmark_3``);
    ``benchmark/2`` upgraded to that first (``upgrade_benchmark_2``); ``benchmark/1`` to that before (its lanes by
    the strategy that does the same, ``linecaster.evaluation.lanes.LEGACY``; the unit ``codepoint``, as it
    counted)."""
    sid = data.get("schema", "linecaster.benchmark/1")
    if sid == "linecaster.benchmark/1":
        data = {**data, "schema": "linecaster.benchmark/2", "unit": "codepoint",
                "lanes": [LEGACY.get(x, x) for x in data.get("lanes", [DEFAULT_LANE])]}
        sid = "linecaster.benchmark/2"
    if sid == "linecaster.benchmark/2":
        data = upgrade_benchmark_2(data)
        sid = "linecaster.benchmark/3"
    if sid == "linecaster.benchmark/3":
        data = upgrade_benchmark_3(data)
    elif sid != SCHEMA:
        raise ValueError(f"unknown benchmark format {sid!r}; this linecaster reads benchmark/1 to /4")
    return Benchmark.model_validate(data)
