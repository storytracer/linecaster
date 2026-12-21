"""Scorers: the catalog's entries and linecaster's own scorers against the scorer API (``check_scorer``), a benchmark
names its measures (``linecaster.benchmark/5``) and older definitions are read as one, score records of
``linecaster.score/1`` read as rows of the native scorers, OCR-D's word error rate, the bag-of-words error, how scorers behave on a ground
truth (``behavior``), and ``linecaster scorers`` on the command line."""
from __future__ import annotations

import json
import warnings
from pathlib import Path

import pytest

pytest.importorskip("rapidfuzz")

from linecaster import cli  # noqa: E402
from linecaster.catalog import yamlio  # noqa: E402
from linecaster.catalog.registry import catalog  # noqa: E402
from linecaster.data import Annotator, Page, Source, Transcription  # noqa: E402
from linecaster.data.sample import listing_sha256  # noqa: E402
from linecaster.evaluation.aggregate import rates, spec  # noqa: E402
from linecaster.evaluation.api import SLOTS, ElementGroup, FormulaPair, TextPair  # noqa: E402
from linecaster.evaluation.benchmark import (METRIC_SCORERS, SCORERS_0_18, Benchmark,  # noqa: E402
                                             BenchmarkWarning, read_benchmark)
from linecaster.evaluation.scorers import native  # noqa: E402
from linecaster.testing.scorers import (FORMULA_FORMS, TABLE_FORMS, behavior, check_scorer, formula_form,  # noqa: E402
                                        render_behavior, sample_comparison, table_form)

IDS = ["library.test_item1_0001", "library.test_item1_0002"]
#: each scorer under the measure that keeps the names its rates had in 0.18
NAMED = {sid: name for sid, name in SCORERS_0_18.values()}


def named(ids) -> dict[str, str]:
    return {NAMED[sid]: sid for sid in ids}


def new(old: list[str]) -> list[str]:
    """Scorers of 0.18 by their ids now."""
    return [SCORERS_0_18[sid][0] for sid in old]


def _kind(sid: str) -> str:
    return catalog().scorers[sid][1].implementation.kind


ALL = sorted(catalog().scorers)
HERE = [s for s in ALL if _kind(s) != "reference"]                  # native and library code: built in this process
REFERENCE = [s for s in ALL if _kind(s) == "reference"]


# ------------------------------------------------------------------------------------------- the entries

def test_the_catalog_has_linecaster_s_own_scorers_in_their_slots():
    slots = {s: catalog().scorers[s][1].slot for s in HERE}
    assert slots == {"ocrd-cer": "text", "ocrd-cer-codepoint": "text", "ocrd-bag-of-words": "text", "ocrd-wer": "text",
                     "ocrd-wer-uax29": "text", "omnidocbench-edit-text": "text",
                     "omnidocbench-edit-element": "element",
                     "ocrd-cer-element": "element", "pubtabnet-teds": "table", "pubtabnet-teds-structure": "table",
                     "ocrd-cer-formula": "formula", "omnidocbench-edit-formula": "formula", "omnidocbench-edit-order": "order",
                     "kendall-tau-order": "order"}
    assert {catalog().scorers[s][1].slot for s in ALL} <= set(SLOTS)


@pytest.mark.parametrize("sid", HERE)
def test_every_scorer_built_here_follows_the_scorer_api(sid):
    values = check_scorer(sid)
    assert values == native(sid).score(sample_comparison(catalog().scorers[sid][1].slot))
    assert native(sid) is native(sid)                                # built once with the entry's settings


def test_check_scorer_refuses_a_scorer_that_does_not_follow_its_entry():
    class Elsewhere:
        slot = "table"

        def score(self, pair):
            return {"s": 0, "d": 0, "i": 0, "h": 0, "n": 0}

    class Unsteady:
        slot = "text"

        def __init__(self):
            self.calls = 0

        def score(self, pair):
            self.calls += 1
            return {"s": self.calls, "d": 0, "i": 0, "h": 0, "n": 4}

    class Lacking:
        slot = "text"

        def score(self, pair):
            return {"s": 1, "d": 0, "i": 0}

    for scorer, said in ((Elsewhere(), "fills"), (Unsteady(), "two calls"), (Lacking(), "needs the value n")):
        with pytest.raises(AssertionError, match=said):
            check_scorer("ocrd-cer", scorer)


@pytest.mark.parametrize("sid", ALL)
def test_every_scorer_entry_has_prose_a_definition_with_its_source_and_named_values(sid):
    directory, doc = catalog().scorers[sid]
    prose = directory.paths["scorer"][sid].with_suffix(".md")
    assert prose.is_file() and prose.read_text(encoding="utf-8").strip(), f"{sid}: no prose ({prose.name})"
    assert doc.metric.definition.strip() and doc.metric.sources
    imp = doc.implementation
    assert imp.equal_to or imp.differs or imp.kind == "reference"    # equal to a reference, or says why none
    for name, rate in doc.rates.items():
        assert rate.numerator and rate.better in ("lower", "higher"), name
    assert catalog().scorer(sid).sha256.startswith("sha256:")


def test_a_rate_s_column_is_named_by_its_measure_and_a_scorer_of_0_18_keeps_its_columns():
    """A rate's name is its entry's own; its column is the measure's name (the main rate) or the measure's name and
    the rate's. Each scorer of 0.18, under the measure ``SCORERS_0_18`` names, gives the columns it gave then."""
    from linecaster.evaluation.aggregate import stem

    old = yamlio.read(Path(__file__).parent / "frozen" / "0.18.3" / "scorers.index")["scorers"]
    assert set(old) == set(SCORERS_0_18) and set(ALL) == {sid for sid, _ in SCORERS_0_18.values()} | {"ocrd-wer", "ocrd-wer-uax29",
                                                                                          "omnidocbench-edit-text"}
    columns = {sid: [stem(name, sid, r) for r in catalog().scorers[sid][1].rates] for sid, name in SCORERS_0_18.values()}
    assert columns["ocrd-cer"] == ["cer", "cer_normalized"] and columns["pubtabnet-teds-structure"] == ["teds_s"]
    assert columns["bhl-ocr-eval-recall"] == ["recall"] and "omnidocbench_formula_cdm" in columns["omnidocbench-cdm-suite"]
    assert "omnidocbench_text_edit" in columns["omnidocbench-suite"]
    assert [stem("wer", "ocrd-wer", r) for r in catalog().scorers["ocrd-wer"][1].rates] == ["wer", "wer_normalized"]
    # several rates: one is the main one, or each is named with its measure
    for sid in ALL:
        doc = catalog().scorers[sid][1]
        assert len(doc.rates) == 1 or doc.main in doc.rates or doc.main is None, sid
    # the tables' recall and precision have no published counterpart; the word recall's rate is `recall`
    assert not {"token_recall", "table_recall", "table_precision"} & {c for cs in columns.values() for c in cs}


def test_reference_code_is_not_built_in_this_process():
    if not REFERENCE:
        pytest.skip("the catalog has no scorer that is reference code")
    for sid in REFERENCE:
        with pytest.raises(ValueError, match="reference code"):
            native(sid)
    with pytest.raises(Exception, match="unknown scorer"):
        native("no-such-scorer")


# ------------------------------------------------------------------------------------------- benchmarks

def _definition(scorers=None, **fields) -> dict:
    """A ``benchmark/5`` definition: ``scorers`` (or ``measures``, a scorer id each) as measures pooled micro, the
    texts full and body, the matching ngram-containment, the bootstrap over items (unless ``fields`` say other)."""
    if scorers is not None:
        fields["measures"] = named(scorers)
    if isinstance(fields.get("measures"), dict):
        fields["measures"] = {m: {"scorer": v, "pooling": "micro"} if isinstance(v, str) else v
                              for m, v in fields["measures"].items()}
    return {"schema": "linecaster.benchmark/5", "id": "b", "dataset": {"repo": "example.org/gt@1", "importer": "alto"},
            "pages": {"ids": IDS, "sha256": listing_sha256(IDS)},
            **({} if fields.get("scoring") else {"texts": ["full", "body"], "lanes": ["diplomatic"]}),
            "elements": {"matching": "ngram-containment"}, "bootstrap": {"over": "items"}, **fields}


def test_a_benchmark_names_its_measures_or_a_scoring_recipe_and_nothing_is_a_default():
    b = Benchmark.model_validate(_definition(scorers=["ocrd-cer", "omnidocbench-edit-element"]))
    assert b.bound == {"cer": "ocrd-cer", "element_ned": "omnidocbench-edit-element"}
    assert b.scorers == ["ocrd-cer", "omnidocbench-edit-element"] and b.measure_of("ocrd-cer") == "cer"
    standard = Benchmark.model_validate(_definition(scoring="ocrd-pubtabnet-omnidocbench"))
    assert standard.bound == {"cer": "ocrd-cer", "wer": "ocrd-wer", "bag_of_words": "ocrd-bag-of-words",
                                 "teds": "pubtabnet-teds", "teds_s": "pubtabnet-teds-structure",
                                 "formula_ned": "omnidocbench-edit-formula"}
    assert standard.texts == ["full", "body"] and standard.lanes == ["diplomatic", "reading"]
    with pytest.raises(ValueError, match="linecaster prescribes no metric") as refused:
        Benchmark.model_validate(_definition())
    assert all(sid in str(refused.value) for sid in ALL)             # the message names what there is
    with pytest.raises(ValueError, match="one of the two"):
        Benchmark.model_validate(_definition(measures={}))
    with pytest.raises(ValueError, match="one of the two"):
        Benchmark.model_validate(_definition(scorers=["ocrd-cer"], scoring="some-scoring"))
    with pytest.raises(ValueError):
        Benchmark.model_validate(_definition(scoring="no-such-recipe"))
    with pytest.raises(ValueError, match="unknown scorer 'wer'"):
        Benchmark.model_validate(_definition(measures={"cer": "ocrd-cer", "wer": "wer"}))
    with pytest.raises(ValueError, match="unknown scorer 'cer'"):
        Benchmark.model_validate(_definition(measures={"cer": "cer"}))          # an id of 0.18: no alias
    with pytest.raises(ValueError, match="a scorer named by two measures"):
        Benchmark.model_validate(_definition(measures={"cer": "ocrd-cer", "char": "ocrd-cer"}))
    for name in ("CER", "cer-full", "1cer", ""):
        with pytest.raises(ValueError, match="measure"):
            Benchmark.model_validate(_definition(measures={name: "ocrd-cer"}))
    with pytest.raises(ValueError, match="two rates named cer_normalized"):        # two measures, one column
        Benchmark.model_validate(_definition(measures={"cer": "ocrd-cer", "cer_normalized": "ocrd-cer-codepoint"}))
    with pytest.raises(ValueError):
        Benchmark.model_validate(_definition(scorers=["ocrd-cer"], schema="linecaster.benchmark/3"))


@pytest.mark.parametrize("sid", ["omnidocbench-edit-order", "kendall-tau-order"])
def test_a_scorer_of_the_order_needs_a_ground_truth_that_orders_its_blocks(sid):
    with pytest.raises(ValueError, match=rf"{NAMED[sid]} \({sid}\) need.*supports.reading_order"):
        Benchmark.model_validate(_definition(scorers=["ocrd-cer", sid]))
    b = Benchmark.model_validate(_definition(scorers=["ocrd-cer", sid], supports={"reading_order": True}))
    assert b.in_slot("order") == [NAMED[sid]] and b.element_metrics


def test_a_benchmark_s_hash_changes_with_a_scorer_s_and_a_measure_s_name():
    """The hash covers each measure's name and its scorer's hash: a scorer changed in a release is another
    benchmark."""
    b = Benchmark.model_validate(_definition(scorers=["ocrd-cer", "omnidocbench-edit-element"]))
    before = b.sha256
    assert before == Benchmark.model_validate(_definition(scorers=["ocrd-cer", "omnidocbench-edit-element"])).sha256
    assert before == Benchmark.model_validate(_definition(scorers=["omnidocbench-edit-element", "ocrd-cer"])).sha256
    assert before != Benchmark.model_validate(_definition(measures={"char": "ocrd-cer",
                                                                    "element_ned": "omnidocbench-edit-element"})).sha256
    import dataclasses

    other = dataclasses.replace(catalog().scorer("ocrd-cer"), sha256="sha256:" + "0" * 64)
    real = type(catalog()).scorer
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(type(catalog()), "scorer", lambda self, sid: other if sid == "ocrd-cer" else real(self, sid))
        assert b.sha256 != before
    assert b.sha256 == before


def _old(schema: str = "linecaster.benchmark/2", **fields) -> dict:
    return {"id": "b", "dataset": {"repo": "example.org/gt@1", "importer": "alto"},
            "pages": {"ids": IDS, "sha256": listing_sha256(IDS)}, **fields, "schema": schema}


def _read(data: dict) -> tuple[Benchmark, list[str]]:
    """The definition read, and the ``BenchmarkWarning``s of reading it but the one every older file gives (its
    scorers of 0.18 read as measures)."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        bench = read_benchmark(data)
    said = [str(w.message) for w in caught if issubclass(w.category, BenchmarkWarning)
            and "read as benchmark/5" not in str(w.message)]                 # what every file before 0.20 gives
    assert sum(UPGRADED in m for m in said) == 1, said
    return bench, [m for m in said if UPGRADED not in m]


UPGRADED = "read as benchmark/4"


WORDS_SAID, TABLES_SAID, UNIT_SAID, TOKENIZER_SAID = (
    "token_recall and over_extraction are no rates any more", "table_recall and table_precision are no rates any more",
    "unit codepoint", "bag-of-words cuts words by UAX #29")


def _said(messages: list[str]) -> set[str]:
    known = (WORDS_SAID, TABLES_SAID, UNIT_SAID, TOKENIZER_SAID)
    found = {k for k in known for m in messages if k in m}
    assert len(found) == len(messages), messages                     # each warning once, and none unknown
    assert all(m.startswith("benchmark b: ") for m in messages)
    return found


def test_a_benchmark_2_without_metrics_names_the_scorers_of_its_default_metrics():
    order = [s for m in ("cer", "token_recall", "over_extraction", "elements", "tables", "formulas")
             for s in METRIC_SCORERS[m]]
    order = list(dict.fromkeys(order))
    assert order == ["cer", "bag-of-words", "element-cer", "ned", "teds", "teds-structure", "formula-cer",
                     "formula-ned"]                                          # the ids of 0.18
    bench, said = _read(_old())
    assert (bench.schema_, bench.scorers, bench.summaries) == ("linecaster.benchmark/5", new(order), [])
    assert list(bench.measures) == ["cer", "bag_of_words", "element_cer", "element_ned", "teds", "teds_s",
                                    "formula_cer", "formula_ned"]
    assert _said(said) == {WORDS_SAID, TABLES_SAID}
    assert bench.element_metrics
    # the reading order was a default metric where the ground truth orders its blocks
    ordered, said = _read(_old(supports={"reading_order": True}))
    assert ordered.scorers == new([*order, *METRIC_SCORERS["reading_order"]]) == [*new(order), "kendall-tau-order",
                                                                                   "omnidocbench-edit-order"]
    assert _said(said) == {WORDS_SAID, TABLES_SAID}
    with pytest.raises(ValueError, match="reading_order"):
        read_benchmark(_old(metrics=["reading_order"]))


def test_a_benchmark_2_s_unit_codepoint_is_the_scorer_cer_codepoint():
    bench, said = _read(_old(metrics=["cer"], unit="codepoint"))
    assert bench.scorers == ["ocrd-cer-codepoint"] and said == []         # nothing else counts characters
    bench, said = _read(_old(metrics=["cer", "token_recall"], unit="codepoint"))
    assert bench.scorers == ["ocrd-cer-codepoint", "ocrd-bag-of-words"] and _said(said) == {WORDS_SAID}
    bench, said = _read(_old(metrics=["cer", "elements"], unit="codepoint"))
    assert bench.scorers == ["ocrd-cer-codepoint", "ocrd-cer-element", "omnidocbench-edit-element"]
    assert _said(said) == {UNIT_SAID}
    bench, said = _read(_old(metrics=["cer", "elements"], unit="grapheme"))
    assert bench.scorers == ["ocrd-cer", "ocrd-cer-element", "omnidocbench-edit-element"] and said == []
    bench, said = _read(_old(unit="codepoint"))
    assert bench.scorers[0] == "ocrd-cer-codepoint" and _said(said) == {WORDS_SAID, TABLES_SAID, UNIT_SAID}


def test_a_benchmark_2_s_role_words_and_confusion_are_summaries():
    bench, said = _read(_old(metrics=["cer", "role_words"], supports={"roles": ["header"]}))
    assert (bench.scorers, bench.summaries, said) == (["ocrd-cer"], ["role_words"], [])
    bench, said = _read(_old(metrics=["confusion", "cer", "tables"], supports={"boxes": True}))
    assert (bench.scorers, bench.summaries) == (["ocrd-cer", "pubtabnet-teds", "pubtabnet-teds-structure"], ["confusion"])
    assert _said(said) == {TABLES_SAID}
    with pytest.raises(ValueError, match="supports.roles"):
        read_benchmark(_old(metrics=["cer", "role_words"]))
    with pytest.raises(ValueError, match="one of the two"):
        read_benchmark(_old(metrics=["role_words"], supports={"roles": ["header"]}))     # no scorer is left


@pytest.mark.parametrize("metrics, words, want", [
    (["cer", "token_recall"], "uax29", {WORDS_SAID}),
    (["cer", "over_extraction"], None, {WORDS_SAID}),
    (["cer", "token_recall", "over_extraction"], "whitespace", {WORDS_SAID, TOKENIZER_SAID}),
    (["cer", "over_extraction"], "characters", {WORDS_SAID, TOKENIZER_SAID}),
    (["cer"], "whitespace", set()),                                  # no word scorer: its tokenizer says nothing
    (["cer", "elements", "formulas"], "uax29", set()),
])
def test_a_benchmark_2_s_word_metrics_are_the_bag_of_words_scorer_with_a_warning(metrics, words, want):
    bench, said = _read(_old(metrics=metrics, **({"words": words} if words else {})))
    assert ("ocrd-bag-of-words" in bench.scorers) == bool(want) and bench.scorers.count("ocrd-bag-of-words") <= 1
    assert _said(said) == want
    if TOKENIZER_SAID in want:
        assert any(f"words {words}: " in m for m in said)


def test_a_benchmark_1_still_reads_with_its_lanes_and_its_code_point_unit():
    bench, said = _read(_old("linecaster.benchmark/1", metrics=["cer"], lanes=["alnum@2", "alnum@1"]))
    assert (bench.schema_, bench.scorers, bench.lanes) == ("linecaster.benchmark/5", ["ocrd-cer-codepoint"],
                                                          ["alnum", "alnum-nonmark"])
    assert said == []
    data = {k: v for k, v in _old(metrics=["cer", "token_recall"]).items() if k != "schema"}    # /1 named no schema
    bench, said = _read(data)
    assert bench.scorers == ["ocrd-cer-codepoint", "ocrd-bag-of-words"] and _said(said) == {WORDS_SAID}
    assert bench.sha256 == read_benchmark(_definition(scorers=["ocrd-cer-codepoint", "ocrd-bag-of-words"])).sha256
    with pytest.raises(ValueError, match="unknown benchmark format"):
        read_benchmark(_old("linecaster.benchmark/9", scorers=["ocrd-cer"]))
    # a benchmark/3: its scorers or scoring recipe of 0.18, as measures; an id that was none then is refused
    bench, said = _read(_old("linecaster.benchmark/3", scorers=["cer", "teds"]))
    assert bench.bound == {"cer": "ocrd-cer", "teds": "pubtabnet-teds"} and said == []
    bench, said = _read(_old("linecaster.benchmark/3", scoring="cer-wer-bow-teds-order",
                             supports={"reading_order": True}))
    assert (bench.scoring, bench.texts, bench.lanes) == (None, ["full", "body"], ["diplomatic", "reading"])
    assert bench.bound == {"cer": "ocrd-cer", "dinglehopper_wer": "ocrd-wer-dinglehopper",
                              "bag_of_words": "ocrd-bag-of-words", "teds": "pubtabnet-teds",
                              "teds_s": "pubtabnet-teds-structure", "order_edit": "omnidocbench-edit-order"}
    with pytest.raises(ValueError, match="no scorers of linecaster 0.18"):
        read_benchmark(_old("linecaster.benchmark/3", scorers=["ocrd-cer"]))
    with pytest.raises(ValueError, match="one of the two"):                 # as 0.18 refused it
        read_benchmark(_old("linecaster.benchmark/3", scorers=["cer-codepoint"], scoring="omnidocbench-suite"))


@pytest.mark.parametrize("measures,refusal", [
    ({"cer": "ocrd-cer", "cer_full_diplomatic": "omnidocbench-edit-formula"}, "both name the column cer_full_diplomatic"),
    ({"role_recall_header": "omnidocbench-edit-formula"}, "columns a scoring writes besides"),
    ({"furniture_written_alnum": "omnidocbench-edit-formula"}, "columns a scoring writes besides"),
    ({"cer_neutral_alnum": "omnidocbench-edit-formula"}, "columns a scoring writes besides"),
])
def test_a_benchmark_refuses_measures_whose_columns_collide(measures, refusal):
    with pytest.raises(ValueError, match=refusal):
        Benchmark.model_validate(_definition(measures=measures, texts=["full"], lanes=["diplomatic"]))


# ------------------------------------------------------------------------------------------- bag of words

def test_the_bag_of_words_error_counts_the_words_in_one_text_only():
    bag = native("ocrd-bag-of-words")
    got = bag.score(TextPair("a b b c", "a b d"))
    # the multisets {a, b, b, c} and {a, b, d} share a and one b: b and c are the reference's only, d the output's
    assert got == {"words_true": 4, "words_output": 3, "words_both": 2, "words_differing": 3}
    row = {"page_id": "p1", **got}
    assert rates([row], spec("ocrd-bag-of-words", "bag_of_words"), resamples=0, pooling="micro")["value"] == pytest.approx(3 / 7)
    assert bag.score(TextPair("a b", "a b"))["words_differing"] == 0
    assert bag.score(TextPair("", "")) == {"words_true": 0, "words_output": 0, "words_both": 0, "words_differing": 0}
    assert rates([{"page_id": "p1", **bag.score(TextPair("", ""))}], spec("ocrd-bag-of-words", "bag_of_words"),
                 resamples=0, pooling="micro")["value"] is None                       # no words: no rate
    assert rates([{"page_id": "p1", **bag.score(TextPair("a b", "c"))}], spec("ocrd-bag-of-words", "bag_of_words"),
                 resamples=0, pooling="micro")["value"] == 1.0                        # nothing in common


def test_a_word_with_an_illegible_character_is_left_out_on_both_sides():
    bag = native("ocrd-bag-of-words")
    # sh�p is no word of the reference, and the output's sh�p none of its own: the ship read there is extra
    assert bag.score(TextPair("the sh�p sailed", "the ship sailed")) == {
        "words_true": 2, "words_output": 3, "words_both": 2, "words_differing": 1}
    assert bag.score(TextPair("the ship", "the sh�p")) == {
        "words_true": 2, "words_output": 1, "words_both": 1, "words_differing": 1}
    assert bag.score(TextPair("a� b", "�z b")) == {
        "words_true": 1, "words_output": 1, "words_both": 1, "words_differing": 0}


# ------------------------------------------------------------------------------------------- score/1

FLAGS = {"missing": False, "error": None, "finish_reason": None, "run_id": None, "benchmark": "b@1",
         "benchmark_sha256": "sha256:" + "0" * 64, "policy": "page-layers", "output": "literal"}
OLD = "linecaster 0.15.0"


def _page_1(pid: str, s: int, d: int, i: int, h: int, words: tuple[int, int, int], unit: str = "grapheme") -> dict:
    return {"schema": "linecaster.score/1", "page_id": pid, "item_id": "library.test_item1", "text": "full",
            "lane": "diplomatic", "unit": unit, "words": "uax29", "s": s, "d": d, "i": i, "h": h, "n": s + d + h,
            "words_true": words[0], "words_output": words[1], "words_both": words[2], "conventions": [], **FLAGS,
            "scorer": OLD}


def _element_1(pid: str, index: int, kind: str, counts: tuple[int, int, int, int], **more) -> dict:
    s, d, i, h = counts
    row = {"schema": "linecaster.score/1", "page_id": pid, "item_id": "library.test_item1", "level": "element",
           "text": "full", "lane": "diplomatic", "unit": "grapheme", "side": "truth", "element": f"r{index}",
           "index": index, "kind": kind, "role": {"text": "paragraph"}.get(kind, kind), "layer": "body",
           "group": index, "match": "one", "s": s, "d": d, "i": i, "h": h, "n": s + d + h,
           "m": max(s + d + h, h + s + i), "teds": None, "teds_s": None, "table_kind": None, "as_table": None,
           **{f"latex_{k}": None for k in "sdihnm"}, "attributes": [], **FLAGS, "scorer": OLD}
    row.update(more)
    return row


def _score_1() -> list[dict]:
    latex = {"latex_s": 1, "latex_d": 0, "latex_i": 1, "latex_h": 7, "latex_n": 8, "latex_m": 9}
    return [
        _page_1(IDS[0], 1, 0, 0, 39, (8, 8, 7)),
        _page_1(IDS[1], 2, 1, 3, 57, (12, 13, 10)),
        _element_1(IDS[0], 0, "text", (1, 0, 0, 19)),
        _element_1(IDS[0], 1, "table", (0, 0, 0, 20), teds=0.75, teds_s=1.0, as_table=True, table_kind="data"),
        _element_1(IDS[1], 0, "text", (2, 1, 3, 37)),
        _element_1(IDS[1], 1, "table", (0, 12, 0, 0), teds=0.0, teds_s=0.0, as_table=False, table_kind="data",
                   match="missed"),
        _element_1(IDS[1], 2, "formula", (0, 0, 0, 8), **latex),
    ]


def test_score_1_records_are_read_as_rows_of_the_native_scorers():
    from linecaster.evaluation.run import upgrade_scores

    old = _score_1()
    with pytest.warns(UserWarning, match="7 score records of linecaster.score/1"):
        new = upgrade_scores(old)
    ned = "omnidocbench-edit-element"
    assert [(r["page_id"], r["level"], r["slot"], r["scorer"]) for r in new] == [
        (IDS[0], "page", "text", "ocrd-cer"), (IDS[0], "page", "text", "ocrd-bag-of-words"),
        (IDS[1], "page", "text", "ocrd-cer"), (IDS[1], "page", "text", "ocrd-bag-of-words"),
        (IDS[0], "element", "element", "ocrd-cer-element"), (IDS[0], "element", "element", ned),
        (IDS[0], "element", "element", "ocrd-cer-element"), (IDS[0], "element", "element", ned),
        (IDS[0], "element", "table", "pubtabnet-teds"), (IDS[0], "element", "table", "pubtabnet-teds-structure"),
        (IDS[1], "element", "element", "ocrd-cer-element"), (IDS[1], "element", "element", ned),
        (IDS[1], "element", "element", "ocrd-cer-element"), (IDS[1], "element", "element", ned),
        (IDS[1], "element", "table", "pubtabnet-teds"), (IDS[1], "element", "table", "pubtabnet-teds-structure"),
        (IDS[1], "element", "element", "ocrd-cer-element"), (IDS[1], "element", "element", ned),
        (IDS[1], "element", "formula", "ocrd-cer-formula"), (IDS[1], "element", "formula", "omnidocbench-edit-formula")]
    for r in new:
        assert r["schema"] == "linecaster.score/3" and r["linecaster"] == OLD           # the release that scored
        assert r["measure"] == NAMED[r["scorer"]]                       # the measure that keeps the old names
        assert r["scorer_sha256"] == catalog().scorer(r["scorer"]).sha256
        assert not {"unit", "words"} & set(r) and not {k for k in r if k.startswith("latex_")}
        lane = None if r["slot"] == "formula" else "diplomatic"       # no lane writes LaTeX
        assert (r["text"], r["lane"], r["benchmark"], r["missing"]) == ("full", lane, "b@1", False)
    cer, bag = new[2], new[3]
    assert {k: cer[k] for k in "sdihn"} == {"s": 2, "d": 1, "i": 3, "h": 57, "n": 60} and "words_true" not in cer
    # 12 words of the reference and 13 of the output, 10 in both: 12 + 13 - 2 x 10 = 5 in one only
    assert {k: v for k, v in bag.items() if k.startswith("words_")} == {
        "words_true": 12, "words_output": 13, "words_both": 10, "words_differing": 5}
    assert "s" not in bag
    table = {r["measure"]: r for r in new if r["slot"] == "table" and r["page_id"] == IDS[0]}
    assert (table["teds"]["teds"], table["teds"]["as_table"], "teds_s" in table["teds"]) == (0.75, True, False)
    assert (table["teds_s"]["teds_s"], "teds" in table["teds_s"]) == (1.0, False)
    assert table["teds"]["kind"] == "table" and table["teds"]["element"] == "r1" and "s" not in table["teds"]
    formula = [r for r in new if r["slot"] == "formula"]
    assert all({k: r[k] for k in "sdihnm"} == {"s": 1, "d": 0, "i": 1, "h": 7, "n": 8, "m": 9} for r in formula)
    element = [r for r in new if r["scorer"] == "ocrd-cer-element"]
    assert [(r["s"], r["d"], r["i"], r["n"], r["m"]) for r in element] == [
        (r["s"], r["d"], r["i"], r["n"], r["m"]) for r in old[2:]]
    # a code-point row is ocrd-cer-codepoint's; score/3 rows pass as they are, without a warning
    with pytest.warns(UserWarning, match="score/1"):
        (codepoint, _bag) = upgrade_scores([_page_1(IDS[0], 1, 0, 0, 39, (8, 8, 7), unit="codepoint")])
    assert codepoint["scorer"] == "ocrd-cer-codepoint"
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert upgrade_scores(new) == new and upgrade_scores([]) == []


def test_the_rates_of_upgraded_score_1_records_are_the_same_arithmetic_on_the_old_values():
    from linecaster.evaluation.run import summarize, upgrade_scores

    with pytest.warns(UserWarning, match="score/1"):
        records = upgrade_scores(_score_1())
    bench = Benchmark.model_validate(_definition(
        scorers=["ocrd-cer", "ocrd-bag-of-words", "ocrd-cer-element", "omnidocbench-edit-element", "pubtabnet-teds", "pubtabnet-teds-structure", "ocrd-cer-formula", "omnidocbench-edit-formula"],
        texts=["full"], lanes=["diplomatic"], bootstrap={"over": "items", "resamples": 0}))
    pages = [{"page_id": pid, "item_id": "library.test_item1", "roles": {}, "missing": False, "failed": False}
             for pid in IDS]
    got = {k: v["value"] for k, v in summarize(records, pages, bench, warn=False)["rates"].items()}
    assert got == {
        "cer_full_diplomatic": pytest.approx((1 + 2 + 1 + 3) / (40 + 60)),        # (s + d + i) / n, pooled
        "cer_normalized_full_diplomatic": pytest.approx(7 / (7 + 39 + 57)),       # (s + d + i) / (s + d + i + h)
        # from the counts of token_recall (17 / 20) and over_extraction (4 / 21): the words in one text only,
        # (8 + 8 - 2 x 7) + (12 + 13 - 2 x 10) = 7, over the words of both texts, 20 + 21
        "bag_of_words_full_diplomatic": pytest.approx(7 / 41),
        "element_cer_full_diplomatic": pytest.approx((1 + 0 + 6 + 12 + 0) / (20 + 20 + 40 + 12 + 8)),
        "element_ned_full_diplomatic": pytest.approx((1 + 0 + 6 + 12 + 0) / (20 + 20 + 42 + 12 + 8)),
        "teds_full_diplomatic": pytest.approx((0.75 + 0.0) / 2),                  # a table output as text: 0
        "teds_s_full_diplomatic": pytest.approx((1.0 + 0.0) / 2),
        "formula_cer": pytest.approx(2 / 8),
        "formula_ned": pytest.approx(2 / 9),
    }
    tables = [r for r in records if r["scorer"] == "pubtabnet-teds"]
    assert [r["as_table"] for r in tables] == [True, False]         # what table_recall (1 / 2) was counted from


# ------------------------------------------------------------------------------------------- behavior

def _table_page(k: int) -> Transcription:
    """A ground-truth page: a heading, a paragraph with a year, and a table of ships and years."""
    from linecaster.data.transcription import Cell, Table

    grid = [["Ship", "Built", "Tons"], [f"Heron {k}", f"18{40 + k}", f"{300 + 17 * k}"],
            [f"Swift {k}", f"18{50 + k}", f"{410 + 13 * k}"]]
    blocks = [("heading", [f"Chapter {k + 1}"]),
              ("paragraph", [f"In 18{60 + k} the harbor counted {20 + k} ships,", "and the crews sang at dawn."]),
              ("table", [" ".join(row) for row in grid])]
    t = Transcription(source=Source(kind="ground_truth", image_width=1000, image_height=1000,
                                    dataset="example.org/gt@0123abc"))
    a = t.add_annotator(Annotator(step="transcription", name="test", kind="human"))
    n = 0
    for r, (role, lines) in enumerate(blocks):
        t.add_region(a, f"r{r}", [0, 100 * r, 1000, 90], role=role)
        for s in lines:
            t.add_line(a, f"l{n}", region=f"r{r}", text=s)
            n += 1
    t.add_order(a, [r.id for r in t.regions], [ln.id for ln in t.lines])
    t.tables.append(Table(annotator=a, target="r2", num_rows=3, num_cols=3, cells=[
        Cell(start_row=i, end_row=i + 1, start_col=j, end_col=j + 1, text=s)
        for i, row in enumerate(grid) for j, s in enumerate(row)]))
    return t


CHECKED = ["ocrd-cer", "ocrd-bag-of-words", "omnidocbench-edit-element", "pubtabnet-teds"]


def _ground_truth(tmp_path: Path) -> tuple[str, str, list[str]]:
    """Four ground-truth pages as page records, and a benchmark of them: the folder, the file, the page ids."""
    ids = [f"library.test_item{k // 2 + 1}_{k % 2 + 1:04d}" for k in range(4)]
    folder = tmp_path / "gt"
    folder.mkdir()
    with open(folder / "00000.jsonl", "w", encoding="utf-8") as f:
        for k, pid in enumerate(ids):
            t = _table_page(k)
            page = Page(page_id=pid, item_id=pid.rsplit("_", 1)[0], transcriptions={"ground_truth": t})
            f.write(json.dumps({"schema": "linecaster.page/3", "id": pid, "text": t.text, "page": page.record()})
                    + "\n")
    bench = {"schema": "linecaster.benchmark/4", "id": "test-gt",
             "dataset": {"repo": "example.org/gt@0123abc", "importer": "docling"},
             "pages": {"ids": ids, "sha256": listing_sha256(ids)}, "measures": named(CHECKED),
             "texts": ["full"], "lanes": ["diplomatic"], "bootstrap": {"resamples": 0}}
    (tmp_path / "bench.yaml").write_text(yamlio.dump(bench), encoding="utf-8")
    return str(folder), str(tmp_path / "bench.yaml"), ids


def test_scorers_behave_as_expected_on_outputs_made_from_the_ground_truth(tmp_path):
    truth, bench, ids = _ground_truth(tmp_path)
    report = behavior(CHECKED, truth, bench, share=1.0)              # every digit changed: nothing left to chance
    assert report["schema"] == "linecaster.scorer-check/1" and report["pages"] == 4 and report["benchmark"] == "test-gt@1"
    assert report["scorers"] == [{"id": s, "sha256": catalog().scorer(s).sha256} for s in CHECKED]
    assert report["problems"] == []
    cases = report["cases"]
    assert set(cases) == {"identical", "digits", "rewritten", "page_left_out", "dots", "as_text",
                          *(f"table_{f}" for f in TABLE_FORMS), *(f"formula_{f}" for f in FORMULA_FORMS)}
    assert cases["identical"]["rates"] == {"cer_full_diplomatic": 0.0, "cer_normalized_full_diplomatic": 0.0,
                                           "bag_of_words_full_diplomatic": 0.0,
                                           "element_ned_full_diplomatic": 0.0, "teds_full_diplomatic": 1.0}
    assert cases["rewritten"]["rates"] == cases["identical"]["rates"]      # the same table written another way
    assert cases["identical"]["eligible"] and cases["digits"]["eligible"]
    digits = cases["digits"]["rates"]
    assert digits["cer_full_diplomatic"] > 0 and digits["bag_of_words_full_diplomatic"] > 0
    assert digits["element_ned_full_diplomatic"] > 0 and digits["teds_full_diplomatic"] < 1
    moved = report["moved_by_digits"]
    assert moved["cer_full_diplomatic"] == pytest.approx(digits["cer_full_diplomatic"])
    assert moved["teds_full_diplomatic"] == pytest.approx(digits["teds_full_diplomatic"] - 1) and moved[
        "teds_full_diplomatic"] < 0
    # the ground truth written as text: its tables score 1 in every form they are written in
    for case in ("as_text", *(f"table_{f}" for f in TABLE_FORMS)):
        assert cases[case]["rates"]["teds_full_diplomatic"] == 1.0, case
    # a run of dots is seen where characters are counted as written, and by no table score
    assert report["dots"] == 2000 and "cer_full_diplomatic" in report["dots_seen_by"]
    assert "teds_full_diplomatic" not in report["dots_seen_by"]
    assert report["moved_by_dots"]["cer_full_diplomatic"] == cases["dots"]["rates"]["cer_full_diplomatic"] > 0
    left = cases["page_left_out"]
    assert (left["missing"], left["eligible"]) == (1, False)
    assert left["rates"]["cer_full_diplomatic"] > 0 and left["rates"]["teds_full_diplomatic"] < 1
    # the same seed, the same report; fewer pages where asked
    assert behavior(CHECKED, truth, bench, share=0.5, seed=3) == behavior(CHECKED, truth, bench, share=0.5, seed=3)
    assert behavior(["ocrd-cer"], truth, bench, pages=2)["pages"] == 2
    text = render_behavior(report)
    assert f"scorers {', '.join(CHECKED)} on 4 pages of {truth}" in text and "every expectation held" in text
    assert "page left out: missing 1, not eligible" in text
    assert all(k in text for k in cases["identical"]["rates"])


def test_the_scorers_checked_replace_the_benchmark_s_own(tmp_path):
    truth, bench, _ = _ground_truth(tmp_path)
    report = behavior(["ocrd-cer-codepoint", "pubtabnet-teds"], truth, bench)   # a scorer it names keeps its measure
    assert set(report["cases"]["identical"]["rates"]) == {"ocrd_cer_codepoint_full_diplomatic", "teds_full_diplomatic"}
    assert yamlio.read(bench)["measures"] == named(CHECKED)          # the file is read, not written
    with pytest.raises(ValueError, match="reading_order"):
        behavior(["omnidocbench-edit-order"], truth, bench)                       # the benchmark's supports hold


def test_linecaster_scorers_check_prints_the_report_and_writes_json(tmp_path, capsys):
    truth, bench, _ = _ground_truth(tmp_path)
    argv = ["scorers", "check", "--ground-truth", truth, "--benchmark", bench]
    cli.main([*argv, *(x for s in CHECKED for x in ("--scorer", s)), "--pages", "3", "--seed", "1", "--json",
              str(tmp_path / "check.json")])
    printed = capsys.readouterr().out
    assert f"scorers {', '.join(CHECKED)} on 3 pages" in printed and "every expectation held" in printed
    assert "cer_full_diplomatic" in printed and "teds_full_diplomatic" in printed and "identical" in printed
    assert "page left out: missing 1, not eligible" in printed
    report = json.loads((tmp_path / "check.json").read_text(encoding="utf-8"))
    assert report["schema"] == "linecaster.scorer-check/1" and (report["pages"], report["seed"]) == (3, 1)
    assert report["problems"] == []
    with pytest.raises(SystemExit):
        cli.main(argv)                                               # no scorer named


# ------------------------------------------------------------------------------------------- the command line

def test_linecaster_scorers_list_names_every_scorer_with_its_slot(capsys, monkeypatch):
    monkeypatch.setenv("COLUMNS", "200")
    cli.main(["scorers", "list"])
    printed = capsys.readouterr().out
    lines = {line.split()[0]: line for line in printed.splitlines() if line.split()}
    for sid in ALL:
        doc = catalog().scorers[sid][1]
        assert sid in lines, sid
        assert lines[sid].split()[1] == doc.slot and all(rate in lines[sid] for rate in doc.rates)
        assert ("; reference (" in lines[sid]) == (doc.implementation.kind == "reference")
    assert "scoring recipe" in printed


def test_linecaster_scorers_show_prints_an_entry_with_its_hash(capsys):
    cli.main(["scorers", "show", "--scorer", "ocrd-cer", "--scorer", "pubtabnet-teds"])
    printed = capsys.readouterr().out
    assert f"sha256: {catalog().scorer('ocrd-cer').sha256}" in printed and catalog().scorer("pubtabnet-teds").sha256 in printed
    cli.main(["scorers", "show", "--scorer", "ocrd-cer"])
    shown = yamlio.load(capsys.readouterr().out)
    assert (shown["id"], shown["slot"], shown["settings"]) == ("ocrd-cer", "text", {"unit": "grapheme"})
    assert shown["main"] == "cer" and shown["rates"]["normalized"]["denominator"] == ["s", "d", "i", "h"]
    assert shown["rates"]["cer"] == {"numerator": ["s", "d", "i"], "denominator": ["n"], "better": "lower"}
    assert shown["implementation"]["class"] == "linecaster.evaluation.scorers:Cer" and shown["metric"]["sources"]
    for argv in (["scorers", "show"], ["scorers", "show", "--scorer", "no-such-scorer"]):
        with pytest.raises(SystemExit):
            cli.main(argv)


# ----------------------------------------------------------------------------------------------- toolchains

def test_a_scorer_that_requires_a_toolchain_does_not_run_without_it(tmp_path, monkeypatch):
    """The scorer of formulas by CDM requires a toolchain: where it is not installed, a scoring stops before any
    environment starts and before anything is computed, and says how to install it."""
    from linecaster.catalog.toolchains import ToolchainError
    from linecaster.evaluation import outside

    toolchain = "texlive-imagemagick-ghostscript"
    assert outside.required(["omnidocbench-cdm-suite", "omnidocbench-suite", "ocrd-cer"]) == [toolchain]
    assert outside.required(["omnidocbench-suite", "ocrd-cer"]) == []
    monkeypatch.setenv("LINECASTER_CACHE", str(tmp_path / "cache"))                  # nothing is installed there
    started = []
    monkeypatch.setattr(outside.subprocess, "run", lambda *a, **k: started.append(a))
    for run in (lambda: outside.run_outside({"linecaster-omnidocbench": ["omnidocbench-cdm-suite"]}, tmp_path / "scores"),
                lambda: outside.run_here(["omnidocbench-cdm-suite"], tmp_path / "prepared", tmp_path / "rows.jsonl.gz")):
        with pytest.raises(ToolchainError) as raised:
            run()
        assert f"install with: linecaster toolchains install {toolchain}" in str(raised.value)
        assert "it is not installed here" in str(raised.value)
    assert not started and not (tmp_path / "scores").exists() and not (tmp_path / "rows.jsonl.gz").exists()
    assert not (tmp_path / "cache").exists()                                         # and nothing was installed


# ------------------------------------------------------------------- the rule: scoring is outsourced
def test_the_bag_of_words_error_gives_its_specification_s_worked_example():
    """The specification's example: "der Mann steht an der Ampel" read as "cer Mann fteht an der Ampel": four
    differences among twelve words, 0.33."""
    values = native("ocrd-bag-of-words").score(TextPair("der Mann steht an der Ampel", "cer Mann fteht an der Ampel"))
    assert (values["words_true"], values["words_output"], values["words_differing"]) == (6, 6, 4)
    assert values["words_differing"] / (values["words_true"] + values["words_output"]) == pytest.approx(4 / 12)


@pytest.mark.parametrize("reference,output", [("The quick brown fox", "The quiek brown fox"), ("été", "ete"),
                                              ("日本語のテキスト", "日本語テキスト"), ("sh�p ahoy", "ship ahoy"),
                                              ("abc", ""), ("same", "same")])
def test_the_cer_of_an_element_and_of_a_formula_are_the_counts_of_cer(reference, output):
    cer = native("ocrd-cer").score(TextPair(reference, output))
    (element,) = native("ocrd-cer-element").score(ElementGroup((reference,), output))
    formula = native("ocrd-cer-formula").score(FormulaPair(reference, output))
    for name in "sdihn":
        assert element[name] == formula[name] == cer[name], name


def test_every_scorer_says_where_its_number_comes_from():
    """An optimization names what it equals and the test that shows it, and its chain ends at outside code or at a
    definition; a definition states its formula and whether code is known; a test an entry names is in the repository."""
    c = catalog()
    root = Path(__file__).resolve().parents[2]
    for sid, (_, doc) in c.scorers.items():
        imp = doc.implementation
        assert doc.metric.sources, sid
        if imp.kind == "optimization":
            assert imp.equal_to and imp.test and imp.differs, sid
            at = imp.equal_to
            while at in c.scorers and c.scorers[at][1].implementation.kind == "optimization":
                at = c.scorers[at][1].implementation.equal_to
            assert at not in c.scorers or c.scorers[at][1].implementation.kind in ("reference", "library", "definition"), sid
        elif imp.kind == "definition":
            assert imp.formula and imp.test and "code" in imp.differs, sid
        else:
            assert imp.kind in ("reference", "library") and imp.reference, sid
        if imp.test:
            assert (root / imp.test).is_file(), (sid, imp.test)
    assert c.scorers["ocrd-cer-element"][1].implementation.equal_to == "ocrd-cer"   # a chain of two
    for sid in ("ocrd-cer", "ocrd-wer", "ocrd-wer-uax29", "ocrd-bag-of-words"):
        assert c.scorers[sid][1].implementation.kind == "definition", sid    # the specification, not a tool


def test_a_scorer_s_hash_covers_what_computes_and_not_how_the_entry_is_labelled():
    doc = catalog().scorers["ocrd-cer"][1]
    content = doc.functional()
    assert content["implementation"] == {"class": "linecaster.evaluation.scorers:Cer"}
    relabelled = doc.model_copy(update={"implementation": doc.implementation.model_copy(
        update={"differs": "another sentence", "test": "tests/elsewhere.py"})})
    assert relabelled.functional() == content
    other = doc.model_copy(update={"settings": {"unit": "codepoint"}})
    assert other.functional() != content


# ------------------------------------------------------------------------------------------- word error rate

BOTH = ("ocrd-wer", "ocrd-wer-uax29")


@pytest.mark.parametrize("sid", BOTH)
@pytest.mark.parametrize("reference,output,counts", [
    ("der Mann steht an der Ampel", "cer Mann fteht an der Ampel", (2, 0, 0, 4)),    # the bag-of-words example's
    ("a b c", "a b x c", (0, 0, 1, 3)),
    ("a b c", "", (0, 3, 0, 0)),
    ("", "a", (0, 0, 1, 0)),
    ("sh�p ahoy", "ship ahoy", (0, 0, 0, 1)),            # an illegible word: aligned, neither error nor word
    ("sh�p ahoy", "ahoy", (0, 0, 0, 1)),
    ("Hello, world!", "Hello world", (0, 0, 0, 2)),          # words, not punctuation
    ("« Hello — world »", "Hello world", (0, 0, 0, 2)),  # a run of punctuation is no word
])
def test_the_word_error_rate_counts_words_by_the_specification_s_formula(sid, reference, output, counts):
    values = native(sid).score(TextPair(reference, output))
    assert (values["s"], values["d"], values["i"], values["h"]) == counts
    s, d, i, h = counts
    assert values["n"] == s + d + h
    rates_ = catalog().scorers[sid][1].rates
    assert (rates_["wer"].numerator, rates_["wer"].denominator) == (["s", "d", "i"], ["n"])
    assert (rates_["normalized"].numerator, rates_["normalized"].denominator) == (["s", "d", "i"], ["s", "d", "i", "h"])
    row = {"page_id": "p", "item_id": "i", **values}
    if s + d + h:
        assert rates([row], spec(sid, "wer"), resamples=0, pooling="micro")["value"] == pytest.approx((s + d + i) / (s + d + h))
    if s + d + i + h:
        assert rates([row], spec(sid, "normalized"), resamples=0, pooling="micro")["value"] == pytest.approx(
            (s + d + i) / (s + d + i + h))                       # OCR-D's WER, between 0 and 1


@pytest.mark.parametrize("reference,output,ocrd,uax29", [
    ("e-mail", "email", (1, 0, 0, 0), (1, 1, 0, 0)),          # one word between whitespace; two of Unicode's
    ("a/b c", "a b c", (1, 0, 1, 1), (0, 0, 0, 3)),
    ("3.5% up", "3.5 up", (0, 0, 0, 2), (0, 0, 0, 2)),       # punctuation at a word's end removed
    ("$5 up", "5 up", (1, 0, 0, 1), (0, 0, 0, 2)),           # a symbol is part of the word
])
def test_ocrd_wer_cuts_words_as_the_specification_does_and_ocrd_wer_uax29_as_unicode(reference, output, ocrd, uax29):
    for sid, counts in (("ocrd-wer", ocrd), ("ocrd-wer-uax29", uax29)):
        values = native(sid).score(TextPair(reference, output))
        assert (values["s"], values["d"], values["i"], values["h"]) == counts, sid
    assert catalog().scorers["ocrd-wer"][1].settings == {"words": "ocrd"}
    assert catalog().scorers["ocrd-wer-uax29"][1].settings == {"words": "uax29"}


def test_the_main_rate_of_cer_and_wer_is_the_conventional_one_and_normalized_the_specification_s():
    for sid, main in (("ocrd-cer", "cer"), ("ocrd-wer", "wer"), ("ocrd-wer-uax29", "wer")):
        doc = catalog().scorers[sid][1]
        assert (doc.main, doc.main_rate, list(doc.rates)) == (main, main, [main, "normalized"])
    values = native("ocrd-cer").score(TextPair("abc", "abxc"))                     # one insertion
    row = {"page_id": "p", "item_id": "i", **values}
    assert rates([row], spec("ocrd-cer", "cer"), resamples=0, pooling="micro")["value"] == pytest.approx(1 / 3)
    assert rates([row], spec("ocrd-cer", "normalized"), resamples=0, pooling="micro")["value"] == pytest.approx(1 / 4)


def test_the_text_edit_distance_is_over_the_longer_text_in_code_points():
    sc = native("omnidocbench-edit-text")
    got = sc.score(TextPair("été", "ete"))                 # combining marks are code points of their own
    assert (got["d"], got["n"], got["m"]) == (2, 5, 5)
    got = sc.score(TextPair("abc", "abcdef"))
    assert (got["i"], got["m"]) == (3, 6)                               # the longer text: the output
    assert sc.score(TextPair("", ""))["m"] == 0
    assert spec("omnidocbench-edit-text", "ned") == (("s", "d", "i"), ("m",))
