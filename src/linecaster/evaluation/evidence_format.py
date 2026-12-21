"""The evidence record's formats (``linecaster.evidence/1`` to ``/3``) as pydantic models: one measurement of a preset
or recipe with its source, the run, the benchmark and the scoring it was measured with. Evidence records are kept by
evaluations in their own repositories; linecaster holds the format, reads every version (``read_evidence``) and
writes the current one (``linecaster.evaluation.evidence``)."""
from __future__ import annotations

import datetime as dt
from typing import Any, Literal

from pydantic import ConfigDict, Field, field_validator, model_validator

from linecaster.catalog.schema import EVIDENCE_SOURCES, _Doc

class Evidence(_Doc):
    """One measurement of a preset or recipe edition, with its source. linecaster's catalog holds no evidence
    records (it is not a data repository): the format is for evaluations kept elsewhere, in a downstream project's or an
    evaluation's own repository, which name what they measured by edition and hash."""

    schema_: Literal["linecaster.evidence/1"] = Field(alias="schema")
    preset: str | None = Field(None, description="the preset edition measured: id@edition")
    recipe: str | None = Field(None, description="or the recipe edition measured (a whole pipeline): id@edition")
    context: str | None = Field(None, description="for a preset measured inside a pipeline: the rest of it")
    source: Literal["own-run", "card-claim", "vendor-benchmark"]
    dataset: str = Field(description="repo@revision, or a description for claims")
    metrics: dict[str, float]
    date: dt.date
    hardware: str | None = None
    software: dict[str, str] = Field(default_factory=dict)
    run: str | None = None
    notes: str | None = None

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @field_validator("preset", "recipe")
    @classmethod
    def _ref(cls, v):
        return v                  # an id; records from before 0.10 name id@edition (kept as written)

    @model_validator(mode="after")
    def _one(self):
        if (self.preset is None) == (self.recipe is None):
            raise ValueError("evidence measures one preset or one recipe edition")
        return self

    @property
    def subject(self) -> str:
        return self.preset or self.recipe


class EvidenceRun(_Doc):
    """The run an evidence record measured: where its run folder is, and the hashes that name what ran."""

    uri: str | None = Field(None, description="the run folder (OUT)")
    run_id: str | None = Field(None, description="the run record's run_id, stamped on every annotator it added")
    pipeline_sha256: str | None = Field(None, description="the run record's pipeline_sha256")
    record_sha256: str | None = Field(None, description="sha256 of the run record file (run.yaml)")


class EvidenceBenchmark(_Doc):
    ref: str = Field(description="the benchmark edition: id@edition")
    sha256: str = Field(description="the benchmark's hash (linecaster.evaluation.benchmark.Benchmark.sha256)")


class EvidenceScoring(_Doc):
    """How the run was scored: two records are comparable when these and the benchmark are the same."""

    policy: str = Field(description="the rendering policy edition both sides were rendered with")
    lanes: list[str] = Field(description="the lane editions")
    scorer: str = Field(description="linecaster's scorer (linecaster-scorer@1 before 0.10)")
    linecaster: str | None = Field(None, description="the linecaster version and commit that scored")


class Metric(_Doc):
    value: float | None = Field(None, description="none (absent in the file): no rate, nothing to divide by")
    lo: float | None = None
    hi: float | None = None
    n: int | None = Field(None, description="the pages it was computed over")


class EvidenceHardware(_Doc):
    gpu: list[str] = Field(default_factory=list)
    gpu_count: int | None = None
    driver: str | None = None
    cuda: str | None = None
    cpu: str | None = None
    machine: str | None = None


class Evidence2(_Doc):
    """One measurement of a preset or recipe edition (``linecaster.evidence/2``): ``evidence/1`` with the run, the
    benchmark and the scoring named structurally, metrics with their intervals, the hardware as fields. Kept by an
    evaluation, never in linecaster's catalog."""

    schema_: Literal["linecaster.evidence/2"] = Field(alias="schema")
    preset: str | None = Field(None, description="the preset edition measured: id@edition")
    recipe: str | None = Field(None, description="or the recipe edition measured: id@edition")
    context: str | None = Field(None, description="for a preset measured inside a pipeline: the rest of it")
    source: Literal["own-run", "card-claim", "vendor-benchmark"]
    run: EvidenceRun | None = None
    benchmark: EvidenceBenchmark | None = Field(None, description="the benchmark it was scored by (own runs)")
    dataset: str | None = Field(None, description="for claims without a benchmark: repo@revision or a description")
    scoring: EvidenceScoring | None = None
    metrics: dict[str, Metric]
    counts: dict[str, int] = Field(default_factory=dict, description="pages scored, missing, failed, ...")
    date: dt.date
    hardware: EvidenceHardware | None = None
    software: dict[str, str] = Field(default_factory=dict)
    notes: str | None = None

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    _ref = field_validator("preset", "recipe")(Evidence._ref.__func__)

    @model_validator(mode="after")
    def _one(self):
        if (self.preset is None) == (self.recipe is None):
            raise ValueError("evidence measures one preset or one recipe edition")
        if self.source == "own-run" and (self.benchmark is None or self.scoring is None):
            raise ValueError("an own run's evidence names its benchmark and its scoring")
        return self

    @property
    def subject(self) -> str:
        return self.preset or self.recipe

    def comparable(self, other: "Evidence2") -> bool:
        """Scored the same way: the same benchmark (hash), policy, lanes and scorer."""
        return (self.benchmark is not None and other.benchmark is not None
                and self.benchmark.sha256 == other.benchmark.sha256 and self.scoring is not None
                and other.scoring is not None and (self.scoring.policy, self.scoring.lanes, self.scoring.scorer)
                == (other.scoring.policy, other.scoring.lanes, other.scoring.scorer))


class Named(_Doc):
    """A catalog entry as a score names it: its id and the hash of its functional content (``None`` in a record
    upgraded from before 0.10, which named an edition)."""

    id: str
    sha256: str | None = None


class Words(_Doc):
    """How the word metrics (recall, over-extraction, role words) cut a text into words."""

    tokenizer: Literal["whitespace", "uax29", "characters", "ocrd"] = Field("whitespace", description="linecaster.evaluation."
                                                                                               "tokens")
    version: int = Field(1, description="the version of the word metrics' rules (linecaster.evaluation.WORDS_VERSION): "
                                        "1 dropped combining marks, 2 keeps them in their words")


class EvidenceScoring3(_Doc):
    """How the run was scored: two records are comparable when these (every hash known) and the benchmark agree."""

    policy: Named = Field(description="the rendering policy both sides were rendered with")
    output: Named = Field(description="the output strategy both texts were written with (literal: as read)")
    lanes: list[Named] = Field(description="the lanes (comparison strategies)")
    scorers: list[Named] | None = Field(None, description="the scorers (catalog entries), each with its hash; absent "
                                                          "in records from before 0.16, whose measures were "
                                                          "linecaster's own, named by its release (scorer)")
    unit: Literal["grapheme", "codepoint"] = Field(description="what a character error counts (since 0.16 a "
                                                               "setting of the scorers: codepoint where "
                                                               "cer-codepoint is among them)")
    words: Words | None = Field(None, description="the word metrics' tokenizer and the version of their rules; absent "
                                                  "(records from before 0.11): whitespace, version 1")
    elements: EvidenceElements | None = Field(None, description="how elements were matched, when the element "
                                                               "metrics were scored")
    scorer: str = Field(description="the linecaster that scored (linecaster.evaluation.scorer())")


class EvidenceElements(_Doc):
    """How the element metrics matched elements (``linecaster.evaluation.matching``)."""

    version: int = Field(description="the version of the rules that cut elements (linecaster.evaluation.ELEMENTS_VERSION; "
                                     "before 0.20 also of the matching)")
    lane: Named = Field(description="the lane elements were matched by")


class EvidenceStratum(_Doc):
    """The rates of a run on one stratum (``linecaster.evaluation.strata``): elements or pages with one value."""

    pages: int = Field(description="the pages with elements in it (page strata: its pages)")
    elements: int = Field(0, description="the ground truth's and output's elements in it (page strata: 0)")
    metrics: dict[str, Metric]

    model_config = ConfigDict(extra="forbid")


class EvidenceSlice(_Doc):
    """The rates of a run on one slice of a benchmark's pages (``linecaster.evaluation.slices``)."""

    definition: str = Field(description="what puts a page in the slice")
    pages: int = Field(description="the benchmark's pages in it")
    metrics: dict[str, Metric]

    model_config = ConfigDict(extra="forbid")


class Evidence3(_Doc):
    """One measurement of a preset or recipe (``linecaster.evidence/3``): ``evidence/2`` with entries named by id and
    hash (the release versions the catalog), the scoring's output strategy, lanes and unit. Kept by an evaluation,
    never in linecaster's catalog. An ``evidence/2`` record is read as one (``read_evidence``), its lanes by name and
    its unit ``codepoint``, without the hashes that make it comparable to records written since."""

    schema_: Literal["linecaster.evidence/3"] = Field(alias="schema")
    preset: str | None = Field(None, description="the preset measured, by id (id@edition before 0.10)")
    recipe: str | None = Field(None, description="or the recipe measured, by id")
    sha256: str | None = Field(None, description="its hash in the release that ran it (the run record's)")
    context: str | None = Field(None, description="for a preset measured inside a pipeline: the rest of it")
    source: Literal["own-run", "card-claim", "vendor-benchmark"]
    run: EvidenceRun | None = None
    benchmark: EvidenceBenchmark | None = Field(None, description="the benchmark it was scored by (own runs)")
    dataset: str | None = Field(None, description="for claims without a benchmark: repo@revision or a description")
    scoring: EvidenceScoring3 | None = None
    metrics: dict[str, Metric]
    slices: dict[str, EvidenceSlice] = Field(default_factory=dict, description="the rates on slices of the pages: "
                                             "those with tables, formulas, neither (linecaster.evaluation.slices)")
    strata: dict[str, dict[str, EvidenceStratum]] = Field(default_factory=dict, description="the rates by stratum: "
                                                          "dimension (pages:<dimension> for page rates) -> value -> "
                                                          "rates (linecaster.evaluation.strata)")
    counts: dict[str, int] = Field(default_factory=dict, description="pages scored, missing, failed, ...")
    date: dt.date
    hardware: EvidenceHardware | None = None
    software: dict[str, str] = Field(default_factory=dict)
    notes: str | None = None
    upgraded_from: str | None = Field(None, description="the format it was read from (an older record, upgraded)")

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @model_validator(mode="after")
    def _one(self):
        if (self.preset is None) == (self.recipe is None):
            raise ValueError("evidence measures one preset or one recipe")
        if self.source == "own-run" and (self.benchmark is None or self.scoring is None):
            raise ValueError("an own run's evidence names its benchmark and its scoring")
        return self

    @property
    def subject(self) -> str:
        return self.preset or self.recipe

    def comparable(self, other: "Evidence3") -> bool:
        """Scored the same way: the same benchmark (hash), policy, output strategy, lanes and scorers (by hash),
        unit, word rules and element matching (rules and lane); a record with a hash missing (upgraded from
        evidence/2) is comparable to none, and a record from before 0.16, which names no scorers, only to such."""
        def key(e):
            sc = e.scoring
            named = [sc.policy, sc.output, *sc.lanes] if sc else []
            if e.benchmark is None or sc is None or any(n.sha256 is None for n in named):
                return None
            words = sc.words or Words()
            el = (sc.elements.version, sc.elements.lane.id, sc.elements.lane.sha256) if sc.elements else None
            scorers = tuple((n.id, n.sha256) for n in sc.scorers) if sc.scorers is not None else None
            return (e.benchmark.sha256, *((n.id, n.sha256) for n in named), sc.unit, words.tokenizer, words.version,
                    el, scorers)
        a, b = key(self), key(other)
        return a is not None and a == b


class NamedMeasure(_Doc):
    """A measure as a scoring names it: its name, its scorer's id, the hash of the scorer's functional content and
    its main rate (the rate whose column is the measure's name alone; not part of the hash)."""

    name: str
    id: str
    sha256: str | None = None
    main: str | None = Field(None, description="the scorer's main rate, whose column is the measure's name alone")

    @field_validator("id")
    @classmethod
    def _current(cls, v):
        from linecaster.evaluation.benchmark import SCORERS_0_18

        if v in SCORERS_0_18:
            raise ValueError(f"{v!r} is a scorer id of linecaster 0.18: this format names {SCORERS_0_18[v][0]!r}")
        return v


class Aggregation(_Doc):
    """How a scoring combined its rows into rates (``linecaster.evaluation.aggregate.rates``)."""

    pooling: Literal["micro"] = Field("micro", description="a rate is the summed numerators over the summed "
                                                           "denominators of all rows (not a mean of the pages' rates)")
    interval: Literal["percentile-bootstrap"] = "percentile-bootstrap"
    over: Literal["items"] = Field("items", description="what is resampled: items, each with all its pages")


class EvidenceScoring4(_Doc):
    """How the run was scored: two records are comparable when these (every hash known) and the benchmark agree.
    What a release decides for every scoring is stated here (``illegible``, ``aggregation``, the element matching,
    ``software``), so that a record says what it was scored with and not only by what."""

    policy: Named = Field(description="the rendering policy both sides were rendered with")
    output: Named = Field(description="the output strategy both texts were written with (literal: as read)")
    lanes: list[Named] = Field(description="the lanes (comparison strategies)")
    measures: list[NamedMeasure] = Field(description="the measures, each with its scorer (a catalog entry) and the "
                                                     "scorer's hash; their rates are named after them")
    words: Words | None = Field(None, description="the tokenizer of the page's words per content role "
                                                  "(summaries: role_words), when the benchmark asked for them")
    elements: EvidenceElements | None = Field(None, description="how elements were matched, when a measure of "
                                                               "elements, tables, formulas or the reading order was "
                                                               "scored")
    illegible: str | None = Field(None, description="the rule for an illegible character of the ground truth "
                                                    "(U+FFFD; linecaster.evaluation.illegible.STATEMENT); absent in a "
                                                    "record upgraded from evidence/3, which did not state it")
    aggregation: Aggregation | None = Field(None, description="how rows were combined into rates; absent in a "
                                                              "record upgraded from evidence/3")
    software: dict[str, str] = Field(default_factory=dict, description="the versions of the libraries the scoring's "
                                     "numbers depend on (the grapheme clusters, the edit distances, the word "
                                     "boundaries)")
    scorer: str = Field(description="the linecaster that scored (linecaster.evaluation.scorer())")


class Evidence4(_Doc):
    """One measurement of a preset or recipe (``linecaster.evidence/4``): ``evidence/3`` with measures (each with
    its scorer and hash) in place of scorers, without the scoring's unit (a setting of each scorer, in its hash),
    and with what the release decides for every scoring stated. Read as ``evidence/5`` (``read_evidence``)."""

    schema_: Literal["linecaster.evidence/4"] = Field(alias="schema")
    preset: str | None = Field(None, description="the preset measured, by id (id@edition before 0.10)")
    recipe: str | None = Field(None, description="or the recipe measured, by id")
    sha256: str | None = Field(None, description="its hash in the release that ran it (the run record's)")
    context: str | None = Field(None, description="for a preset measured inside a pipeline: the rest of it")
    source: Literal["own-run", "card-claim", "vendor-benchmark"]
    run: EvidenceRun | None = None
    benchmark: EvidenceBenchmark | None = Field(None, description="the benchmark it was scored by (own runs)")
    dataset: str | None = Field(None, description="for claims without a benchmark: repo@revision or a description")
    scoring: EvidenceScoring4 | None = None
    metrics: dict[str, Metric]
    slices: dict[str, EvidenceSlice] = Field(default_factory=dict, description="the rates on slices of the pages: "
                                             "those with tables, formulas, neither (linecaster.evaluation.slices)")
    strata: dict[str, dict[str, EvidenceStratum]] = Field(default_factory=dict, description="the rates by stratum: "
                                                          "dimension (pages:<dimension> for page rates) -> value -> "
                                                          "rates (linecaster.evaluation.strata)")
    counts: dict[str, int] = Field(default_factory=dict, description="pages scored, missing, failed, ...")
    date: dt.date
    hardware: EvidenceHardware | None = None
    software: dict[str, str] = Field(default_factory=dict, description="the run's engine software")
    notes: str | None = None
    upgraded_from: str | None = Field(None, description="the format it was read from (an older record, upgraded)")

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @model_validator(mode="after")
    def _one(self):
        if (self.preset is None) == (self.recipe is None):
            raise ValueError("evidence measures one preset or one recipe")
        if self.source == "own-run" and (self.benchmark is None or self.scoring is None):
            raise ValueError("an own run's evidence names its benchmark and its scoring")
        return self

    @property
    def subject(self) -> str:
        return self.preset or self.recipe


# ------------------------------------------------------------------------------------------------ evidence/5

class EvidenceBenchmark5(EvidenceBenchmark):
    sha256_4: str | None = Field(None, description="the hash the benchmark had as a benchmark/4 (linecaster 0.19; "
                                 "Benchmark.sha256_4), where that format could say it: records of both releases "
                                 "that scored alike compare by it")


class NamedMeasure5(NamedMeasure):
    """A measure as a scoring names it: its name, its scorer's id and hash, its main rate, its pooling, and the
    texts and lanes it compares where they are its own."""

    pooling: Literal["micro", "macro"] = Field(description="how its rows were pooled into its rates: micro, the "
                                               "summed numerators over the summed denominators; macro, the mean of "
                                               "the pages' rates")
    texts: list[Named] | None = Field(None, description="its own scored texts (absent: the scoring's)")
    lanes: list[Named] | None = Field(None, description="its own lanes (absent: the scoring's)")


class Aggregation5(_Doc):
    """How a scoring combined its rows into rates (``linecaster.evaluation.aggregate.rates``): each measure names
    its pooling; the intervals' bootstrap resampled ``over`` items or clusters of a page value."""

    interval: Literal["percentile-bootstrap"] = "percentile-bootstrap"
    over: Literal["items", "clusters"] = Field(description="what is resampled: items, each with all its pages; "
                                               "clusters, the pages sharing a value of cluster")
    cluster: str | None = Field(None, description="with over: clusters, the page value that names a cluster")


class EvidenceElements5(EvidenceElements):
    """How the element measures cut and matched elements: the rules that cut them, the matching (a catalog
    entry) and the lane it matched in."""

    matching: Named = Field(description="the matching (a catalog entry, matchings/<id>.yaml) with its hash")


class EvidenceScoring5(_Doc):
    """How the run was scored: two records are comparable when these (every hash known) and the benchmark agree.
    What linecaster decides for a scoring is named (``texts``, the element ``matching``, each measure's ``pooling``,
    ``aggregation``, ``illegible``), with the versions of what decides the numbers (``software``)."""

    policy: Named = Field(description="the rendering policy both sides were rendered with")
    output: Named = Field(description="the output strategy both texts were written with (literal: as read)")
    texts: list[Named] = Field(description="the scored texts (catalog entries), each with its hash")
    lanes: list[Named] = Field(description="the lanes (comparison strategies)")
    measures: list[NamedMeasure5] = Field(description="the measures, each with its scorer (a catalog entry), the "
                                                      "scorer's hash and its pooling; their rates are named after "
                                                      "them")
    words: Words | None = Field(None, description="the tokenizer of the page's words per content role "
                                                  "(summaries: role_words), when the benchmark asked for them")
    elements: EvidenceElements5 | None = Field(None, description="how elements were cut and matched, when a "
                                                                "measure of elements, tables, formulas or the "
                                                                "reading order was scored")
    illegible: str | None = Field(None, description="the rule for an illegible character of the ground truth "
                                                    "(U+FFFD; linecaster.evaluation.illegible.STATEMENT); absent in a "
                                                    "record upgraded from evidence/3, which did not state it")
    aggregation: Aggregation5 = Field(description="how rows were combined into rates")
    software: dict[str, str] = Field(default_factory=dict, description="the versions of the libraries the scoring's "
                                     "numbers depend on (the grapheme clusters, the edit distances, the word "
                                     "boundaries)")
    scorer: str = Field(description="the linecaster that scored (linecaster.evaluation.scorer())")


class Evidence5(Evidence4):
    """One measurement of a preset or recipe (``linecaster.evidence/5``): ``evidence/4`` with the scored texts,
    the matching, each measure's pooling and what the bootstrap resampled named, and the benchmark's 0.19 hash
    beside its own. An ``evidence/4``, ``/3`` or ``/2`` record is read as one (``read_evidence``)."""

    schema_: Literal["linecaster.evidence/5"] = Field(alias="schema")
    benchmark: EvidenceBenchmark5 | None = Field(None, description="the benchmark it was scored by (own runs)")
    scoring: EvidenceScoring5 | None = None

    def comparable(self, other: "Evidence5") -> bool:
        """Scored the same way: the same benchmark (its hash; its ``benchmark/4`` hash where both records have one:
        a record of 0.19 and one of 0.20 that scored alike), policy, output strategy, texts, lanes and measures (each
        scorer by hash, with its main rate and pooling; in any order), word rules, element cutting and matching
        (rules, matching and lane), how rows were combined, the illegible character's rule and the versions of the
        libraries that decide the numbers (``scoring.software``); a record with a hash missing (upgraded from
        evidence/2) is comparable to none, and one upgraded from evidence/3 only to such (it states less)."""
        via4 = bool(self.benchmark and other.benchmark and self.benchmark.sha256_4 and other.benchmark.sha256_4)

        def key(e):
            sc = e.scoring
            named = [sc.policy, sc.output, *sc.lanes] if sc else []
            if e.benchmark is None or sc is None or any(n.sha256 is None for n in named + list(sc.measures)):
                return None
            words = (sc.words.tokenizer, sc.words.version) if sc.words else None
            el = (sc.elements.version, sc.elements.lane.id, sc.elements.lane.sha256, sc.elements.matching.id,
                  sc.elements.matching.sha256) if sc.elements else None

            def own(ns):
                return tuple((n.id, n.sha256) for n in ns) if ns is not None else None

            # by the benchmark/4 hash, which covers the texts' ids (their hashes are 0.19's): not the texts again
            texts = None if via4 else tuple((n.id, n.sha256) for n in sc.texts)
            return (e.benchmark.sha256_4 if via4 else e.benchmark.sha256, texts,
                    *((n.id, n.sha256) for n in named), words, el,
                    tuple(sorted((m.name, m.id, m.sha256, m.main or "", m.pooling, own(m.texts), own(m.lanes))
                                 for m in sc.measures)),
                    sc.illegible, sc.aggregation.model_dump(), tuple(sorted((sc.software or {}).items())))
        a, b = key(self), key(other)
        return a is not None and a == b


def upgrade_evidence_3(data: dict) -> dict:
    """An ``evidence/3`` record as ``evidence/4``: its scorers (0.18's ids) as measures of this release's scorers that
    compute the same numbers, named so that its rates keep their names, with the hashes it recorded
    (``linecaster.evaluation.benchmark.SCORERS_0_18``); its unit dropped (a setting of the scorers); what it did not
    state left out. A record from before 0.16, which named no scorers, names no measures."""
    from linecaster.evaluation.benchmark import SCORERS_0_18

    out = {k: v for k, v in data.items() if k != "schema"}
    out["schema"] = "linecaster.evidence/4"
    out["upgraded_from"] = data.get("upgraded_from") or "linecaster.evidence/3"
    sc = data.get("scoring")
    if sc:
        sc = {k: v for k, v in sc.items() if k not in ("unit", "scorers")}
        measures = []
        for n in (data["scoring"].get("scorers") or ()):
            if n["id"] not in SCORERS_0_18:
                raise ValueError(f"an evidence/3 record names {n['id']!r}, no scorer of linecaster 0.18")
            new, name = SCORERS_0_18[n["id"]]
            measures.append({"name": name, "id": new, "sha256": n.get("sha256")})
        sc["measures"] = measures
        out["scoring"] = sc
    return out


def upgrade_evidence_2(data: dict) -> dict:
    """An ``evidence/2`` record as ``evidence/3``: lanes by their strategy (``linecaster.evaluation.lanes.LEGACY``),
    the unit ``codepoint``, the output ``literal``, no hashes (it is comparable to no record written since)."""
    from linecaster.evaluation.lanes import LEGACY

    out = {k: v for k, v in data.items() if k != "schema"}
    out["schema"] = "linecaster.evidence/3"
    out["upgraded_from"] = "linecaster.evidence/2"
    sc = data.get("scoring")
    if sc:
        out["scoring"] = {"policy": {"id": sc["policy"].split("@", 1)[0]}, "output": {"id": "literal"},
                          "lanes": [{"id": LEGACY.get(x, x.split("@", 1)[0])} for x in sc.get("lanes", [])],
                          "unit": "codepoint", "scorer": sc.get("scorer", "")}
    return out


#: the measures of 0.19's scoring recipes that named their texts (``omnidocbench-suite``, ``omnidocbench-suite-cdm``:
#: ``full``); an evidence/4 record names no scoring recipe, so a record of exactly these measures is read as one of
#: them
RECIPE_TEXTS_0_19 = [({("omnidocbench", "omnidocbench-suite")}, ["full"]),
                     ({("omnidocbench", "omnidocbench-suite"), ("omnidocbench_formula", "omnidocbench-cdm-suite")},
                      ["full"])]


def texts_0_19(metrics, lanes: list[str], measures=()) -> list[str]:
    """The scored texts a record of linecaster 0.19 or before compared, from its rates' names (``<rate>_<text>_
    <lane>``, the texts ``full`` and ``body``); where no rate names one, the texts of the 0.19 scoring recipe whose
    measures (``measures``: (name, scorer id) pairs) the record has (``RECIPE_TEXTS_0_19``), else ``full`` and
    ``body`` (the benchmark's default then)."""
    found = set()
    for name in metrics:
        for ln in lanes:
            for t in ("full", "body"):
                if name.endswith(f"_{t}_{ln}"):
                    found.add(t)
    if found:
        return [t for t in ("full", "body") if t in found]
    named = {(m, sid) for m, sid in measures}
    return next((list(texts) for recipe, texts in RECIPE_TEXTS_0_19 if named == recipe), ["full", "body"])


def upgrade_evidence_4(data: dict) -> dict:
    """An ``evidence/4`` record as ``evidence/5``, naming what linecaster 0.19 scored with: the texts its rates
    name (``texts_0_19``, by 0.19's hashes), each measure pooled ``micro``, the matching ``ngram-containment``, the
    bootstrap over items; its benchmark's hash is also its ``sha256_4``."""
    from linecaster.evaluation.benchmark import MATCHING_0_19, TEXTS_0_19

    out = {k: v for k, v in data.items() if k != "schema"}
    out["schema"] = "linecaster.evidence/5"
    out["upgraded_from"] = data.get("upgraded_from") or "linecaster.evidence/4"
    if data.get("benchmark"):
        out["benchmark"] = {**data["benchmark"], "sha256_4": data["benchmark"].get("sha256")}
    sc = data.get("scoring")
    if sc:
        sc = dict(sc)
        names = [*data.get("metrics", {}), *(k for s in (data.get("slices") or {}).values() for k in s["metrics"])]
        measures = [(m.get("name"), m.get("id")) for m in sc.get("measures") or ()]
        sc["texts"] = [{"id": t, "sha256": TEXTS_0_19[t]}
                       for t in texts_0_19(names, [x["id"] for x in sc["lanes"]], measures)]
        sc["measures"] = [{**m, "pooling": "micro"} for m in sc.get("measures") or ()]
        if sc.get("elements"):
            sc["elements"] = {**sc["elements"], "matching": {"id": MATCHING_0_19[0], "sha256": MATCHING_0_19[1]}}
        sc["aggregation"] = {"interval": "percentile-bootstrap", "over": "items"}
        out["scoring"] = sc
    return out


def read_evidence(data: dict) -> Evidence | Evidence5:
    """An evidence record, by its ``schema``: ``evidence/5`` as it is, ``evidence/4`` upgraded to it
    (``upgrade_evidence_4``), ``evidence/3`` to that first (``upgrade_evidence_3``), ``evidence/2`` before that;
    ``evidence/1`` (claims, no scoring) as it is."""
    sid = data.get("schema")
    if sid == "linecaster.evidence/5":
        return Evidence5.model_validate(data)
    if sid == "linecaster.evidence/4":
        Evidence4.model_validate(data)                       # a valid evidence/4, or the error says why not
        return Evidence5.model_validate(upgrade_evidence_4(data))
    if sid == "linecaster.evidence/3":
        Evidence3.model_validate(data)
        return Evidence5.model_validate(upgrade_evidence_4(upgrade_evidence_3(data)))
    if sid == "linecaster.evidence/2":
        Evidence2.model_validate(data)
        return Evidence5.model_validate(upgrade_evidence_4(upgrade_evidence_3(upgrade_evidence_2(data))))
    if sid == "linecaster.evidence/1":
        return Evidence.model_validate(data)
    raise ValueError(f"unknown evidence format {sid!r}; this linecaster reads evidence/1 to /5")


