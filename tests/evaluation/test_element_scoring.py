"""The element scorer: a page's elements (``linecaster.evaluation.elements``), its counts attributed to them
(``edit_counts_by``), the reading order (``linecaster.evaluation.order``), ``score_elements``' rows (one per scorer
and element, table, formula or page) and their accounting, the benchmark's scorers of elements and its hash,
``elements.parquet``, strata and evidence."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip("rapidfuzz")

from linecaster.data import Annotator, Page, Source, Transcription  # noqa: E402
from linecaster.data.sample import listing_sha256  # noqa: E402
from linecaster.evaluation.benchmark import SCORERS_0_18  # noqa: E402
from linecaster.evaluation.counts import edit_counts, edit_counts_by  # noqa: E402
from linecaster.evaluation.order import index_edits, kendall  # noqa: E402

IDS = ["library.test_item1_0001", "library.test_item1_0002"]
#: each scorer under the measure that keeps its rates' names
NAMED = {sid: name for sid, name in SCORERS_0_18.values()}


def named(ids) -> dict[str, str]:
    return {NAMED[sid]: sid for sid in ids}


def _page(blocks, language: str | None = None) -> Transcription:
    """A page of regions (role, lines), in the order given."""
    t = Transcription(source=Source(image_width=1000, image_height=1000))
    a = t.add_annotator(Annotator(step="layout", name="test"))
    k = 0
    for r, (role, lines) in enumerate(blocks):
        t.add_region(a, f"r{r}", [0, 100 * r, 1000, 90], role=role)
        for s in lines:
            t.add_line(a, f"l{k}", region=f"r{r}", text=s)
            k += 1
    t.add_order(a, [r.id for r in t.regions], [ln.id for ln in t.lines])
    if language:
        t.classify(a, "", "language", language)
    return t


def _lines(lines) -> Transcription:
    """A page of lines without regions, as a model writing Markdown gives it."""
    t = Transcription(source=Source(image_width=1000, image_height=1000))
    a = t.add_annotator(Annotator(step="recognition", name="test"))
    for k, s in enumerate(lines):
        t.add_line(a, f"l{k}", text=s)
    t.add_order(a, [], [ln.id for ln in t.lines])
    return t


# ------------------------------------------------------------------------------------------- attribution

@pytest.mark.parametrize("segments, output", [
    (["the ship", "sailed far"], "the shop sailed fur away"),
    (["東京は", "晴れです"], "東京晴れでず。"),
    (["one", "two", "three"], ""),
    (["", "x"], "xyz"),
    (["prefix"], "an inserted prefix"),
])
def test_counts_attributed_to_segments_sum_to_the_joined_counts(segments, output):
    parts = edit_counts_by(segments, output)
    whole = edit_counts(" ".join(segments), output)
    for field in ("s", "d", "i", "h", "n"):
        assert sum(getattr(p, field) for p in parts) == getattr(whole, field)


def test_an_edit_counts_for_the_segment_it_falls_in():
    a, b = edit_counts_by(["the ship", "sailed far"], "the ship sailed fur")
    assert (a.s, a.d, a.i) == (0, 0, 0) and (b.s, b.d, b.i) == (1, 0, 0)


# ------------------------------------------------------------------------------------------- reading order

def test_kendall_counts_pairs_the_other_way_round_and_ignores_ties():
    assert kendall([0, 1, 2]) == (0, 3) and kendall([2, 1, 0]) == (3, 3) and kendall([0, 0, 1]) == (0, 2)


def test_the_index_edit_distance_is_omnidocbench_s_order_measure():
    assert index_edits([0, 1, 2]) == (0, 3) and index_edits([1, 0, 2]) == (2, 3)


# ------------------------------------------------------------------------------------------- elements

def test_elements_are_region_runs_tables_and_formulas_in_reading_order():
    from linecaster.evaluation.elements import elements

    t = _page([("heading", ["Chapter One"]), ("paragraph", ["The ship sailed", "far away."])], language="en")
    es = elements(t)
    assert [(e.kind, e.role, e.content) for e in es] == [("text", "heading", "Chapter One"),
                                                          ("text", "paragraph", "The ship sailed\nfar away.")]
    assert ("language", "en") in es[0].attributes


def test_lines_without_regions_split_into_markdown_blocks():
    from linecaster.evaluation.elements import elements

    es = elements(_lines(["# Chapter One", "Some text", "| Name | Year |", "|---|---|", "| Ship | 1850 |",
                          "$$", "E = mc^2", "$$"]))
    kinds = [(e.kind, e.role) for e in es]
    assert kinds[0] == ("text", "heading") and es[0].content == "Chapter One"
    assert ("formula", "formula") in kinds and next(e for e in es if e.kind == "formula").latex == "E = mc^2"
    tables = [e for e in es if e.table is not None or e.table_kind]
    assert tables and tables[0].table_kind is not None


def test_no_transcription_has_no_elements():
    from linecaster.evaluation.elements import elements

    assert elements(None) == []


# ------------------------------------------------------------------------------------------- score_elements

def _truth():
    return _page([("heading", ["Chapter One"]), ("paragraph", ["The ship sailed from the harbor at dawn."]),
                  ("paragraph", ["The crew sang as the wind rose over the sea."])])


def test_an_output_in_another_order_scores_zero_element_cer_but_not_zero_page_cer():
    from linecaster.evaluation import score_page
    from linecaster.evaluation.metrics import score_elements

    truth = _truth()
    swapped = _page([("paragraph", ["The crew sang as the wind rose over the sea."]),
                     ("heading", ["Chapter One"]), ("paragraph", ["The ship sailed from the harbor at dawn."])])
    el = score_elements(truth, swapped, texts=("full",), lanes=("diplomatic",),
                        scorers=("ocrd-cer-element", "kendall-tau-order", "omnidocbench-edit-order"), matching="ngram-containment")
    rows = [r for r in el["rows"] if r["slot"] == "element"]
    assert len(rows) == 3 and sum(r["s"] + r["d"] + r["i"] for r in rows) == 0
    # the reading order: one row per order scorer for the page, not in the page's summary
    order = {r["scorer"]: r for r in el["rows"] if r["slot"] == "order"}
    assert set(order) == {"kendall-tau-order", "omnidocbench-edit-order"} and {r["level"] for r in order.values()} == {"page"}
    # the output's positions of the three elements are 1, 2, 0: two of three pairs the other way round
    assert (order["kendall-tau-order"]["order_discordant"], order["kendall-tau-order"]["order_pairs"]) == (2, 3)
    assert order["omnidocbench-edit-order"]["order_edits"] > 0 and order["omnidocbench-edit-order"]["order_len"] == 3
    assert not {k for k in el["page"] if k.startswith("order")}
    page = score_page(truth, swapped, texts=("full",), lanes=("diplomatic",), scorers=("ocrd-cer",))["rows"][0]
    assert page["s"] + page["d"] + page["i"] > 0


def test_element_rows_account_for_every_edit():
    from linecaster.evaluation.metrics import ELEMENT_FIELDS, score_elements

    truth = _truth()
    output = _page([("heading", ["Chapter One"]), ("paragraph", ["The ship sailed from the harbr at dawn."]),
                    ("paragraph", ["A line nobody wrote on the page at all."])])
    both = score_elements(truth, output, texts=("full",), lanes=("diplomatic",), scorers=("ocrd-cer-element", "omnidocbench-edit-element"), matching="ngram-containment")
    el = score_elements(truth, output, texts=("full",), lanes=("diplomatic",), scorers=("ocrd-cer-element",), matching="ngram-containment")
    rows = el["rows"]
    # every row: the element's fields and its scorer's values
    assert all(set(r) == {*ELEMENT_FIELDS, "s", "d", "i", "h", "n", "m"} for r in rows)
    assert {(r["level"], r["slot"], r["scorer"]) for r in rows} == {("element", "element", "ocrd-cer-element")}
    # the same elements once per scorer: ned's rows hold the counts element-cer's hold
    ned = "omnidocbench-edit-element"
    assert [{**r, "measure": ned, "scorer": ned} for r in rows] == [r for r in both["rows"] if r["scorer"] == ned]
    assert len(both["rows"]) == 2 * len(rows)
    assert score_elements(truth, output, texts=("full",), lanes=("diplomatic",), matching="ngram-containment")["rows"] == []    # no scorer, no rows
    truth_rows = [r for r in rows if r["side"] == "truth"]
    extra = [r for r in rows if r["side"] == "output"]
    assert [r["match"] for r in truth_rows] == ["one", "one", "missed"]
    assert truth_rows[1]["d"] == 1 and truth_rows[2]["d"] == truth_rows[2]["n"] and truth_rows[2]["h"] == 0
    assert len(extra) == 1 and extra[0]["i"] > 0 and extra[0]["n"] == 0
    assert sum(r["n"] for r in truth_rows) == sum(len(x) for x in ("Chapter One",
                                                                    "The ship sailed from the harbor at dawn.",
                                                                    "The crew sang as the wind rose over the sea."))
    assert all(r["m"] >= max(r["n"], r["h"] + r["s"] + r["i"]) for r in rows)


def test_a_missing_output_is_all_deletions():
    from linecaster.evaluation.metrics import score_elements

    rows = score_elements(_truth(), None, texts=("full",), lanes=("diplomatic",), scorers=("ocrd-cer-element",), matching="ngram-containment")["rows"]
    assert len(rows) == 3 and all(r["match"] == "missed" and r["d"] == r["n"] for r in rows)


def _table(rows) -> "Table":
    from linecaster.data.transcription import Cell, Table

    cells = [Cell(start_row=i, end_row=i + 1, start_col=j, end_col=j + 1, text=s)
             for i, row in enumerate(rows) for j, s in enumerate(row)]
    return Table(annotator=0, target="r1", num_rows=len(rows), num_cols=len(rows[0]), cells=cells)


GRID = [["Name", "Year"], ["Ship", "1850"], ["Boat", "1851"]]


def _with_table(grid=GRID, as_table: bool = True) -> Transcription:
    t = _page([("paragraph", ["The ships of the harbor, by year."]),
               ("table", [" ".join(row) for row in grid])])
    if as_table:
        t.tables.append(_table(grid))
    return t


def test_a_table_row_says_whether_the_table_was_output_as_a_table():
    """What ``table_recall`` counted: a ground-truth table's row holds ``as_table``; a table output as text scores 0."""
    from linecaster.evaluation.metrics import score_elements

    def tables(output, scorers=("pubtabnet-teds", "pubtabnet-teds-structure")):
        got = score_elements(_with_table(), output, texts=("full",), lanes=("diplomatic",), scorers=scorers, matching="ngram-containment")
        return {r["scorer"]: r for r in got["rows"] if r["slot"] == "table"}, got

    same, got = tables(_with_table())
    assert set(same) == {"pubtabnet-teds", "pubtabnet-teds-structure"} and all(r["kind"] == "table" for r in same.values())
    assert (same["pubtabnet-teds"]["teds"], same["pubtabnet-teds"]["as_table"]) == (1.0, True)
    assert (same["pubtabnet-teds-structure"]["teds_s"], same["pubtabnet-teds-structure"]["as_table"]) == (1.0, True)
    assert "teds_s" not in same["pubtabnet-teds"] and "teds" not in same["pubtabnet-teds-structure"]     # each row its scorer's value
    assert (got["page"]["tables_output"], got["page"]["tables_output_matched"]) == (1, 1)
    misread, _ = tables(_with_table([["Name", "Year"], ["Shop", "1850"], ["Boat", "1851"]]))
    assert 0 < misread["pubtabnet-teds"]["teds"] < 1 and misread["pubtabnet-teds-structure"]["teds_s"] == 1.0
    as_text, got = tables(_with_table(as_table=False))
    assert (as_text["pubtabnet-teds"]["teds"], as_text["pubtabnet-teds"]["as_table"]) == (0.0, False)
    assert (as_text["pubtabnet-teds-structure"]["teds_s"], as_text["pubtabnet-teds-structure"]["as_table"]) == (0.0, False)
    assert (got["page"]["tables_output"], got["page"]["tables_output_matched"]) == (0, 0)
    missing, _ = tables(None)
    assert (missing["pubtabnet-teds"]["teds"], missing["pubtabnet-teds"]["as_table"]) == (0.0, False)
    # the table is an element too: a scorer of the element slot counts its text
    _, got = tables(_with_table(), scorers=("pubtabnet-teds", "ocrd-cer-element"))
    assert [r["kind"] for r in got["rows"] if r["slot"] == "element"] == ["text", "table"]


def test_an_output_table_is_a_partner_whatever_its_kind():
    """Only the ground truth's kind decides which tables are scored: an output table is a table whatever ``table_kind``
    makes of it, so a list of entries written with leaders (a contents list by its words) still pairs with the ground
    truth's data table."""
    from linecaster.evaluation.metrics import score_elements
    from linecaster.evaluation.tables import table_kind

    grid = [["Karl", "207"], ["Thine", "213"], ["April", "219"], ["Peace", "223"]]
    led = [[f"{a} . . . . .", b] for a, b in grid]
    assert (table_kind(_table(grid)), table_kind(_table(led))) == ("data", "contents")
    truth = _with_table(grid)
    output = _lines([f"| {led[0][0]} | {led[0][1]} |", "|---|---|"] + [f"| {a} | {b} |" for a, b in led[1:]])
    got = score_elements(truth, output, texts=("full",), lanes=("alnum",), scorers=("pubtabnet-teds",),
                         matching="ngram-containment")
    row = next(r for r in got["rows"] if r["slot"] == "table")
    assert row["as_table"] and row["teds"] > 0.9
    assert (got["page"]["tables_output"], got["page"]["tables_output_matched"]) == (1, 1)


def test_a_formula_row_holds_the_counts_of_its_latex_once_for_the_first_text():
    from linecaster.data.transcription import Formula
    from linecaster.evaluation.metrics import score_elements

    def page(latex: str | None) -> Transcription:
        t = _page([("paragraph", ["The energy of a body at rest."]), ("formula", ["E = mc2"])])
        if latex is not None:
            t.formulas.append(Formula(annotator=0, target="r1", latex=latex))
        return t

    got = score_elements(page("E = mc^{2}"), page("E=mc^{3}"), lanes=("diplomatic", "alnum"),
                         scorers=("ocrd-cer-formula", "omnidocbench-edit-formula"), matching="ngram-containment")
    rows = got["rows"]
    assert [(r["scorer"], r["slot"], r["text"], r["lane"], r["kind"]) for r in rows] == [
        ("ocrd-cer-formula", "formula", "full", None, "formula"), ("omnidocbench-edit-formula", "formula", "full", None, "formula")]
    # E=mc^{2} against E=mc^{3}, spaces removed: one of eight characters substituted
    assert all((r["s"], r["d"], r["i"], r["h"], r["n"], r["m"]) == (1, 0, 0, 7, 8, 8) for r in rows)
    assert not {k for r in rows for k in r if k.startswith("latex_")}
    (gone,) = score_elements(page("E = mc^{2}"), None, scorers=("ocrd-cer-formula",), matching="ngram-containment")["rows"]
    assert (gone["d"], gone["n"]) == (8, 8)                               # no output formula: all deletions


@pytest.mark.parametrize("sample", ["latin", "arabic", "devanagari", "japanese", "mongolian"])
def test_script_samples_in_every_direction_score_zero_against_themselves_and_split_by_their_writing(sample):
    from linecaster.evaluation.metrics import score_elements
    from linecaster.testing.scripts import SCRIPT_SAMPLES, script_page

    page = script_page(sample)
    el = score_elements(page, page, texts=("full",), lanes=("diplomatic",), scorers=("ocrd-cer-element", "kendall-tau-order"), matching="ngram-containment")
    rows = [r for r in el["rows"] if r["slot"] == "element"]
    (order,) = [r for r in el["rows"] if r["slot"] == "order"]
    assert rows and sum(r["s"] + r["d"] + r["i"] for r in rows) == 0
    assert {r["match"] for r in rows} == {"one"} and order["order_discordant"] == 0
    assert ["script", SCRIPT_SAMPLES[sample].script] in rows[0]["attributes"]


# ------------------------------------------------------------------------------------------- benchmarks and runs

def _bench(scorers=("ocrd-cer", "ocrd-bag-of-words", "ocrd-cer-element", "omnidocbench-edit-element"), **fields):
    from linecaster.evaluation.benchmark import Benchmark

    return Benchmark.model_validate({"schema": "linecaster.benchmark/5", "id": "b",
                                     "dataset": {"repo": "x@1", "importer": "alto"},
                                     "pages": {"ids": IDS, "sha256": listing_sha256(IDS)},
                                     "measures": {m: {"scorer": sid, "pooling": "micro"}
                                                  for m, sid in named(scorers).items()},
                                     "texts": ["full", "body"], "lanes": ["diplomatic"], "bootstrap": {"over": "items"},
                                     **fields, "elements": {"matching": "ngram-containment",
                                                            **fields.get("elements", {})}})


def test_a_benchmark_cuts_elements_when_it_names_a_scorer_of_elements_tables_formulas_or_the_order():
    from linecaster.evaluation.benchmark import ELEMENT_SLOTS

    assert ELEMENT_SLOTS == ("element", "table", "formula", "order")
    assert not _bench(scorers=["ocrd-cer", "ocrd-bag-of-words", "ocrd-cer-codepoint"]).element_metrics        # the text slot alone
    for sid in ("omnidocbench-edit-element", "ocrd-cer-element", "pubtabnet-teds", "pubtabnet-teds-structure", "ocrd-cer-formula", "omnidocbench-edit-formula"):
        assert _bench(scorers=["ocrd-cer", sid]).element_metrics
    b = _bench(scorers=["ocrd-cer", "omnidocbench-edit-element", "pubtabnet-teds", "omnidocbench-edit-order"], supports={"reading_order": True})
    assert b.element_metrics and b.in_slot("element", "table") == ["element_ned", "teds"] and b.in_slot("order") == ["order_edit"]
    for sid in ("kendall-tau-order", "omnidocbench-edit-order"):
        assert _bench(scorers=[sid], supports={"reading_order": True}).element_metrics
        with pytest.raises(ValueError, match="reading_order"):
            _bench(scorers=[sid])                                             # supports no reading order


def test_element_settings_are_in_the_hash_only_with_scorers_that_need_elements():
    page = ["ocrd-cer", "ocrd-bag-of-words"]
    assert _bench(scorers=page).sha256 == _bench(scorers=page, elements={"containment": 0.7}).sha256
    assert _bench().sha256 != _bench(elements={"containment": 0.7}).sha256
    assert _bench().sha256 == _bench(elements={"containment": 0.5}).sha256


def _records(folder: Path, name: str, transcriptions: dict) -> None:
    folder.mkdir(parents=True)
    with open(folder / "00000.jsonl", "w") as f:
        for pid, t in transcriptions.items():
            page = Page(page_id=pid, item_id="library.test_item1", transcriptions={name: t})
            f.write(json.dumps({"schema": "linecaster.page/3", "id": pid, "text": t.text, "page": page.record()})
                    + "\n")


SCORERS = ["ocrd-cer", "ocrd-bag-of-words", "ocrd-cer-element", "omnidocbench-edit-element", "pubtabnet-teds", "pubtabnet-teds-structure", "ocrd-cer-formula", "omnidocbench-edit-formula",
           "kendall-tau-order", "omnidocbench-edit-order"]


def _run(tmp_path: Path):
    from linecaster.catalog import yamlio

    truth = {pid: _truth() for pid in IDS}
    for t in truth.values():
        t.source.kind, t.annotators[0].kind = "ground_truth", "human"
    swapped = _page([("paragraph", ["The crew sang as the wind rose over the sea."]),
                     ("heading", ["Chapter One"]), ("paragraph", ["The ship sailed from the harbr at dawn."])])
    _records(tmp_path / "gt", "ground_truth", truth)
    _records(tmp_path / "run" / "pages", "ocr_new", {IDS[0]: _truth(), IDS[1]: swapped})
    (tmp_path / "run" / "run.yaml").write_text(yamlio.dump({"run_id": "0" * 32, "recipe": {"ref": "kraken-ppocrv6-medium-doclayoutv3"}}))
    bench = {"schema": "linecaster.benchmark/4", "id": "test-gt", "dataset": {"repo": "example.org/gt@0123abc",
                                                                              "importer": "docling"},
             "pages": {"ids": IDS, "sha256": listing_sha256(IDS)}, "supports": {"reading_order": True},
             "measures": named(SCORERS), "lanes": ["diplomatic"], "strata": ["match"],
             "bootstrap": {"seed": 0, "resamples": 20}}
    (tmp_path / "bench.yaml").write_text(yamlio.dump(bench))


def test_a_run_s_element_rates_strata_parquet_and_evidence(tmp_path):
    import pyarrow.parquet as pq

    from linecaster import cli
    from linecaster.catalog import yamlio

    _run(tmp_path)
    cli.main(["score", str(tmp_path / "run"), str(tmp_path / "gt"), "--benchmark", str(tmp_path / "bench.yaml")])
    scores = tmp_path / "run" / "scores"
    ev = yamlio.read(scores / "evidence.yaml")
    m = ev["metrics"]
    assert 0 < m["element_cer_full_diplomatic"]["value"] < m["cer_full_diplomatic"]["value"]
    assert m["order_kendall"]["value"] > 0 and m["order_kendall"]["n"] == 2
    assert ev["scoring"]["elements"]["version"] >= 1 and ev["scoring"]["elements"]["lane"]["id"] == "alnum"
    assert set(ev["strata"]) >= {"role", "kind", "match"}
    assert ev["strata"]["role"]["heading"]["pages"] == 2
    assert ev["strata"]["role"]["heading"]["metrics"]["element_cer"]["value"] == 0
    assert m["order_edit"]["value"] > 0 and 0 < m["element_ned_full_diplomatic"]["value"] < 1
    assert not {k for k in m if k.startswith(("teds", "formula", "table_"))}      # the pages have neither
    assert [(x["name"], x["id"]) for x in ev["scoring"]["measures"]] == list(named(SCORERS).items())
    elements = pq.read_table(scores / "elements.parquet").to_pylist()
    assert elements and {r["level"] for r in elements} == {"element"}
    # one row per scorer, page, text (full, body) and element
    assert {r["scorer"] for r in elements} == {"ocrd-cer-element", "omnidocbench-edit-element"} and len(elements) == 2 * 2 * 2 * 3
    pages = pq.read_table(scores / "scores.parquet").to_pylist()
    assert all(r.get("level") != "element" for r in pages)
    # the page's rows: its texts by the scorers of texts, its reading order by the scorers of the order
    assert {(r["scorer"], r["slot"]) for r in pages} == {("ocrd-cer", "text"), ("ocrd-bag-of-words", "text"),
                                                         ("kendall-tau-order", "order"), ("omnidocbench-edit-order", "order")}
    assert {r["schema"] for r in pages + elements} == {"linecaster.score/3"}


def test_the_score_pipeline_gives_score_run_s_element_rates(tmp_path):
    from linecaster.catalog import yamlio
    from linecaster.data.policy import DEFAULT_POLICY
    from linecaster.evaluation.benchmark import read_benchmark
    from linecaster.evaluation.run import score_pair, score_run, summarize

    _run(tmp_path)
    bench = read_benchmark(yamlio.read(tmp_path / "bench.yaml"))
    whole = score_run(tmp_path / "run" / "pages", tmp_path / "gt", bench)
    from linecaster.evaluation.run import read_records

    truths = {r["id"]: r for r in read_records(tmp_path / "gt")}
    outs = {r["id"]: r for r in read_records(tmp_path / "run" / "pages")}
    records, pages = [], []
    for pid in reversed(IDS):                                                # page by page, in any order
        recs, summary = score_pair(pid, truths[pid], outs[pid], bench, "ocr_new", DEFAULT_POLICY)
        records += recs
        pages.append(summary)
    parts = summarize(records, pages, bench, warn=False)
    for k in ("element_cer_full_diplomatic", "order_kendall", "order_edit"):
        assert parts["rates"][k]["value"] == pytest.approx(whole["rates"][k]["value"])


def test_evidence_compares_the_element_metrics():
    from linecaster.evaluation.evidence_format import Evidence3

    def ev(elements=None):
        named = {"id": "x", "sha256": "sha256:" + "1" * 64}
        scoring = {"policy": named, "output": named, "lanes": [named], "unit": "grapheme", "scorer": "linecaster x"}
        if elements is not None:
            scoring["elements"] = elements
        return Evidence3.model_validate({"schema": "linecaster.evidence/3", "recipe": "r", "source": "own-run",
                                         "benchmark": {"ref": "b@1", "sha256": "sha256:" + "0" * 64},
                                         "scoring": scoring, "metrics": {}, "date": "2026-11-16"})

    lane = {"id": "x", "sha256": "sha256:" + "1" * 64}
    now = {"version": 1, "lane": lane}
    assert ev(now).comparable(ev(now))
    assert not ev(now).comparable(ev())
    assert not ev(now).comparable(ev({"version": 2, "lane": lane}))
    assert not ev(now).comparable(ev({"version": 1, "lane": {"id": "y", "sha256": "sha256:" + "2" * 64}}))
