"""linecaster-omnidocbench: reading the suite's result files back per page (on files written for the test), and,
when asked for (``LINECASTER_TEST_OMNIDOCBENCH=1``; the network, git and uv), the suite itself at the catalog's
pinned commit on a small export. Run in an environment with the package (README: the test command)."""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

import linecaster_omnidocbench as odb
from linecaster.evaluation.api import PageExport, Scorer
from linecaster_omnidocbench import OmniDocBenchEnd2End, read_results

SAVE = "predictions_quick_match"
#: the scorer's id in linecaster's catalog: its settings build the scorer, its rates are checked
SCORER = "omnidocbench"


def _entry() -> dict:
    """The catalog's entry of the scorer, as a scoring reads it (``linecaster.evaluation.outside.run_here``)."""
    from linecaster.catalog.registry import catalog

    return catalog().scorer(SCORER).content


def _rate(rows: list[dict], spec: dict) -> float | None:
    """A rate as ``linecaster.evaluation.aggregate.rates`` computes it: summed numerators over summed
    denominators, a value that is ``None`` adding nothing."""
    from linecaster.evaluation.aggregate import rates

    denominator = spec["denominator"]
    return rates([{"level": "page", **r} for r in rows],
                 (tuple(spec["numerator"]), 1 if denominator == 1 else tuple(denominator)), resamples=0)["value"]


# ------------------------------------------------------------------------------------- reading the results back

def _edit(img_id: str, edits: int, length: int, **more) -> dict:
    """A sample as the suite's ``Edit_dist`` leaves it."""
    return {"img_id": img_id, "upper_len": length, "Edit_num": edits, "metric": {"Edit_dist": edits / length}, **more}


def _results(folder: Path) -> list[dict]:
    """Result files as the suite writes them, for three pages: ``a`` (text, two formulas, two tables of which one
    timed out), ``b`` (text; a table in the ground truth the suite has no sample of) and ``c`` (nothing scored)."""
    table_1 = _edit("a.png", 10, 100)
    table_1["metric"].update(TEDS=0.8, TEDS_structure_only=0.9)
    table_2 = _edit("a.png", 50, 50)
    table_2["metric"].update(TEDS=0.0, TEDS_structure_only=0.0)
    files = {
        "text_block_result": [_edit("a.png", 1, 10), _edit("a.png", 3, 30), _edit("b.png", 5, 10),
                              {"img_id": "c.png", "upper_len": 0}],            # both sides empty: not scored
        "text_block_per_page_edit": {"a.png": 4 / 40, "b.png": 5 / 10, "c.png": float("nan")},
        "display_formula_result": [_edit("a.png_0", 2, 8), _edit("a.png_1", 0, 4)],
        "display_formula_per_page_edit": {"a.png": 2 / 12},
        "table_result": [table_1, table_2],
        "table_per_page_edit": {"a.png": 60 / 150},
        "reading_order_result": [_edit("a.png", 2, 4), _edit("b.png", 0, 1)],
        "reading_order_per_page_edit": {"a.png": 0.5, "b.png": 0.0},
        "metric_result": {
            "table": {"metric_debug": {"TEDS": {"timeout_cases": [{"img_id": "a.png", "gt_idx": [5]}],
                                                "error_cases": []}}},
            "match_debug": {"text_match_fallback_pages": {"page_timeout": ["b.png"], "quick_match_timeout": []}},
        },
    }
    folder.mkdir(parents=True)
    for name, content in files.items():
        (folder / f"{SAVE}_{name}.json").write_text(json.dumps(content), encoding="utf-8")
    return [{"page_info": {"image_path": f"{p}.png"}, "layout_dets": dets}
            for p, dets in (("a", [{"category_type": "table"}, {"category_type": "equation_isolated"}]),
                            ("b", [{"category_type": "table"}, {"category_type": "table", "ignore": True}]),
                            ("c", [{"category_type": "table", "ignore": True}]))]


def test_results_are_read_back_per_page(tmp_path):
    truth = _results(tmp_path / "result")
    pages = {p: f"{p}.png" for p in ("a", "b", "c")}
    a, b, c = read_results(tmp_path / "result", SAVE, pages, truth)
    assert (a["page_id"], b["page_id"], c["page_id"]) == ("a", "b", "c")
    assert (a["text_n"], a["text_edits"], a["text_length"], a["text_pages"]) == (2, 4, 40, 1)
    assert a["text_edit_sum"] == pytest.approx(0.2) and a["text_edit_page"] == pytest.approx(0.1)
    # a formula sample's img_id is the page's image name and its number: the suite's own rule finds the page
    assert (a["formula_n"], a["formula_edits"], a["formula_length"]) == (2, 2, 12)
    assert a["formula_edit_sum"] == pytest.approx(0.25) and a["formula_edit_page"] == pytest.approx(2 / 12)
    assert (a["formula_metric"], a["formula_cdm_n"], a["formula_cdm_page"], a["formula_cdm_pages"]) == \
        ("edit", None, None, None)
    assert (a["table_teds_n"], a["table_teds_sum"], a["table_teds_structure_sum"]) == (2, 0.8, 0.9)
    assert (a["table_teds_page"], a["table_teds_structure_page"], a["table_teds_pages"]) == (0.4, 0.45, 1)
    assert (a["table_n"], a["table_edits"], a["table_length"], a["table_pages"]) == (2, 60, 150, 1)
    assert (a["teds_timeouts"], a["teds_errors"], a["match_fallback"]) == (1, 0, None)
    assert (a["order_edit_page"], a["order_edits"], a["order_length"], a["order_pages"]) == (0.5, 2, 4, 1)
    assert "order_n" not in a
    # b: a table of the ground truth the suite has no sample of counts as a page of 0, as in the suite's page mean
    assert (b["table_teds_n"], b["table_teds_sum"], b["table_teds_page"], b["table_teds_pages"]) == (None, None, 0.0, 1)
    assert (b["table_n"], b["table_edit_page"], b["table_pages"], b["teds_timeouts"]) == (None, None, None, None)
    assert (b["formula_n"], b["formula_edit_page"], b["formula_pages"]) == (None, None, None)
    assert b["match_fallback"] == "page_timeout"
    # c: nothing scored (the per-page file's NaN is no value), and its only table is ignored
    assert {k: v for k, v in c.items() if v is not None} == {"page_id": "c", "formula_metric": "edit"}


def test_the_entrys_rates_are_the_suites_averages(tmp_path):
    truth = _results(tmp_path / "result")
    rows = read_results(tmp_path / "result", SAVE, {p: f"{p}.png" for p in ("a", "b", "c")}, truth)
    rates = _entry()["rates"]
    assert all(name.startswith("omnidocbench_") for name in rates)
    values = {name.removeprefix("omnidocbench_"): _rate(rows, spec) for name, spec in rates.items()}
    names = set(rows[0])
    assert all(set(spec["numerator"]) | set(spec["denominator"]) <= names for spec in rates.values())
    assert values["text_edit"] == pytest.approx((0.1 + 0.5) / 2)                    # the mean of the pages
    assert values["text_edit_whole"] == pytest.approx(9 / 50)                       # edits over lengths
    assert values["text_edit_sample"] == pytest.approx((0.1 + 0.1 + 0.5) / 3)       # the mean of the samples
    assert values["table_teds"] == pytest.approx((0.4 + 0.0) / 2)                   # b's missed table counts
    assert values["table_teds_sample"] == pytest.approx(0.4)
    assert values["table_teds_structure"] == pytest.approx(0.45 / 2)
    assert values["order_edit"] == pytest.approx(0.25) and values["order_edit_whole"] == pytest.approx(2 / 5)
    assert values["formula_cdm"] is None and values["formula_cdm_sample"] is None    # CDM did not run


def test_cdm_scores_are_read_where_it_ran(tmp_path):
    truth = _results(tmp_path / "result")
    path = tmp_path / "result" / f"{SAVE}_display_formula_result.json"
    samples = json.loads(path.read_text())
    for sample, score in zip(samples, (0.5, 1.0)):
        sample["metric"]["CDM"] = score
    path.write_text(json.dumps(samples))
    truth[1]["layout_dets"].append({"category_type": "equation_isolated"})
    a, b, c = read_results(tmp_path / "result", SAVE, {p: f"{p}.png" for p in ("a", "b", "c")}, truth, cdm=True)
    assert (a["formula_metric"], a["formula_cdm_n"], a["formula_cdm_sum"]) == ("cdm", 2, 1.5)
    assert a["formula_cdm_page"] == 0.75
    assert (b["formula_cdm_n"], b["formula_cdm_page"], b["formula_cdm_pages"]) == (None, 0.0, 1)
    assert (c["formula_cdm_page"], c["formula_cdm_pages"]) == (None, None)


def test_a_missing_result_file_is_an_error(tmp_path):
    _results(tmp_path / "result")
    (tmp_path / "result" / f"{SAVE}_table_result.json").unlink()
    with pytest.raises(FileNotFoundError, match="table_result.json"):
        read_results(tmp_path / "result", SAVE, {"a": "a.png"})


def test_a_sample_names_its_page_by_the_suites_rule():
    assert odb.page_name("item_0001.png") == "item_0001.png"
    assert odb.page_name("item_0001.png_12") == "item_0001.png"
    assert odb.page_name("scan.jpg") == "scan.jpg"


def test_the_config_the_command_and_the_environment(tmp_path, monkeypatch):
    cfg = odb.config("/x/truth.json", "/x/predictions", 120, cdm=False)["end2end_eval"]
    assert cfg["metrics"]["display_formula"]["metric"] == ["Edit_dist"]
    assert cfg["metrics"]["table"] == {"metric": ["TEDS", "Edit_dist"], "teds_timeout_sec": 120}
    assert cfg["dataset"]["ground_truth"] == {"data_path": "/x/truth.json"}
    assert cfg["dataset"]["match_method"] == "quick_match"
    assert odb.config("t", "p", 120, cdm=True)["end2end_eval"]["metrics"]["display_formula"]["metric"] == \
        ["Edit_dist", "CDM"]
    assert odb.save_name("/x/predictions") == SAVE
    assert odb.command("/suite", "/work/config.yaml", "3.10", "2026-01-01") == [
        "uv", "run", "--project", "/suite", "--python", "3.10", "--exclude-newer", "2026-01-01",
        "python", "/suite/pdf_validation.py", "--config", "/work/config.yaml"]
    changing = {"OMNIDOCBENCH_TEDS_TIMEOUT_SEC", "FORMULA_CROSS_NORM", "CDM_COLOR_TOL", "VIRTUAL_ENV"}
    for name in changing | {"OMNIDOCBENCH_TEDS_WORKERS", "CDM_TEXLIVE_ROOT"}:
        monkeypatch.setenv(name, "1")
    env = odb.environment()
    assert {"OMNIDOCBENCH_TEDS_WORKERS", "CDM_TEXLIVE_ROOT", "PATH"} <= set(env) and not changing & set(env)


def test_the_suite_is_pinned_by_a_commit_and_cached(tmp_path, monkeypatch):
    monkeypatch.setenv("LINECASTER_CACHE", str(tmp_path))
    assert odb.cache_dir() == tmp_path
    with pytest.raises(ValueError, match="full commit hash"):
        odb.checkout("https://example.org/suite", "main")
    monkeypatch.delenv("LINECASTER_CACHE")
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    assert odb.cache_dir() == tmp_path / "linecaster"


def test_the_scorer_fills_the_page_slot_and_refuses_an_export_without_its_pages(tmp_path):
    settings = _entry()["settings"]
    scorer = OmniDocBenchEnd2End(**settings)
    assert isinstance(scorer, Scorer) and scorer.slot == _entry()["slot"] == "page"
    assert _entry()["implementation"]["reference"] == f"{settings['repository']} at {settings['commit']}"
    (tmp_path / "export" / "predictions").mkdir(parents=True)
    (tmp_path / "export" / "truth.json").write_text("[]")
    with pytest.raises(ValueError, match="lacks the ground truth"):
        scorer.score(PageExport(str(tmp_path / "export"), ("p1",), str(tmp_path / "work")))
    with pytest.raises(ValueError, match="auto, true or false"):
        OmniDocBenchEnd2End(**{**settings, "cdm": "yes"})


# ------------------------------------------------------------------------------------------ the suite itself

suite = pytest.mark.skipif(os.environ.get("LINECASTER_TEST_OMNIDOCBENCH") != "1",
                           reason="runs the suite itself (the network, git, uv): LINECASTER_TEST_OMNIDOCBENCH=1")


def _transcription(blocks: list[tuple[str, object]]):
    """A page of blocks in reading order: ``(role, lines)``, ``("table", rows of cells)`` or ``("formula", LaTeX)``."""
    from linecaster.data import Annotator, Source, Transcription
    from linecaster.data.transcription import Cell, Formula, Table

    t = Transcription(source=Source(image_width=1000, image_height=1400))
    a = t.add_annotator(Annotator(step="layout", name="test"))
    lines = []
    for k, (role, content) in enumerate(blocks):
        t.add_region(a, f"r{k}", [0, 100 * k, 1000, 90], role=role)
        if role == "table":
            cells = [Cell(start_row=i, end_row=i + 1, start_col=j, end_col=j + 1, text=s, column_header=i == 0)
                     for i, cells_of_row in enumerate(content) for j, s in enumerate(cells_of_row)]
            t.tables.append(Table(annotator=a, target=f"r{k}", num_rows=len(content), num_cols=len(content[0]),
                                  cells=cells))
        elif role == "formula":
            t.formulas.append(Formula(annotator=a, target=f"r{k}", latex=content))
        else:
            for j, s in enumerate(content):
                lines.append(t.add_line(a, f"r{k}_l{j}", region=f"r{k}", text=s).id)
    t.add_order(a, [r.id for r in t.regions], lines)
    return t


FIRST = ("paragraph", ["The committee met on the first Monday of the month", "and heard the report of its treasurer."])
SECOND = ("paragraph", ["A second paragraph follows the first one here", "and it speaks of the harvest of that year."])
THIRD = ("paragraph", ["The third and last paragraph closes the page", "with the names of those who were present."])
TABLE = [["Officer", "Office", "Ward"], ["Sarah C. Mink", "President", "North"],
         ["Emma R. Wallace", "Secretary", "South"], ["Harriet L. Reed", "Treasurer", "East"]]
MISREAD_TABLE = [TABLE[0], ["Sarah G. Mink", "President", "North"], TABLE[2], ["Harriet L. Reed", "Treasurer", "Fast"]]
CROPS = [["Crop", "Field", "Yield"], ["Wheat", "Upper meadow", "Good"], ["Barley", "River field", "Poor"],
         ["Oats", "Hill field", "Fair"]]
ENERGY, MISREAD_ENERGY = r"E = \frac{1}{2} m v^{2} + m g h", r"E = \frac{1}{2} m v^{2} + m g k"
MOMENTUM, AREA = r"p = m v + \int_{0}^{t} F d\tau", r"A = \pi r^{2} - \frac{a b}{2}"
#: page id -> (the ground truth, the output; ``None``: the run lacks the page)
PAGES = {
    "book_0001": ([("heading", ["Minutes of the meeting"]), FIRST, ("table", TABLE), SECOND, ("table", CROPS)],
                  [("heading", ["Minutes of the meeting"]),
                   ("paragraph", ["The committee met on the first Monday of the month",
                                  "and heard the rep0rt of its treasnrer."]), ("table", MISREAD_TABLE), SECOND,
                   ("table", CROPS)]),
    "book_0002": ([SECOND, ("formula", ENERGY), THIRD], [SECOND, ("formula", MISREAD_ENERGY), THIRD]),
    "book_0003": ([FIRST, SECOND, THIRD], [SECOND, FIRST, THIRD]),                # read in another order
    "book_0004": ([THIRD, ("formula", MOMENTUM), FIRST, ("formula", AREA), SECOND],
                  [THIRD, ("formula", MOMENTUM), FIRST, ("formula", AREA), SECOND]),              # read as it is
    "book_0005": ([FIRST, ("table", TABLE)], None),
}


def _export(folder: Path) -> tuple[str, ...]:
    from linecaster.data import Page
    from linecaster.evaluation.omnidocbench import export

    def row(pid, name, blocks):
        t = _transcription(blocks)
        page = Page(page_id=pid, item_id="book", transcriptions={name: t})
        return {"schema": "linecaster.page/6", "id": pid, "text": t.text, "page": page.record()}

    truth = {pid: row(pid, "ground_truth", gt) for pid, (gt, _) in PAGES.items()}
    run = {pid: row(pid, "ocr_new", out) for pid, (_, out) in PAGES.items() if out is not None}
    assert export(folder, truth, run) == {"pages": 5, "missing": 1, "failed": 0}
    listing = [{"page_id": pid, "item_id": "book"} for pid in PAGES]         # as outside.write_export lists them
    (folder / "pages.json").write_text(json.dumps(listing), encoding="utf-8")
    return tuple(PAGES)


@suite
@pytest.mark.network
@pytest.mark.slow
def test_the_suite_scores_an_export_and_the_rates_are_its_own_aggregates(tmp_path):
    import gzip

    from linecaster.evaluation.outside import run_here

    entry = _entry()
    pages = _export(tmp_path / "prepared" / entry["settings"]["export"])
    # as a scoring runs it: the entry's settings build the installed scorer, which is given the export and a folder
    assert run_here([SCORER], tmp_path / "prepared", tmp_path / "outside" / "omnidocbench.jsonl.gz") == len(pages)
    with gzip.open(tmp_path / "outside" / "omnidocbench.jsonl.gz", "rt", encoding="utf-8") as fh:
        rows = [json.loads(line) for line in fh]
    work = tmp_path / "outside" / f"{SCORER}.work"
    assert all((r["level"], r["slot"], r["scorer"], r["item_id"]) == ("page", "page", SCORER, "book") for r in rows)
    by_page = {r["page_id"]: r for r in rows}
    assert tuple(by_page) == pages and all(r["formula_metric"] in ("edit", "cdm") for r in rows)
    print(json.dumps(rows, indent=1))

    one, two, three, four, five = (by_page[p] for p in pages)
    # 1: a heading and a paragraph read right, a paragraph with two letters misread; a table with two cells
    # misread and a table read right
    assert one["text_n"] == 3 and one["text_edits"] == 2 and 0 < one["text_edit_page"] < 0.05
    assert one["table_teds_n"] == 2 and 0.9 < one["table_teds_page"] < 1 and one["table_teds_structure_page"] == 1
    assert one["table_teds_sum"] == pytest.approx(2 * one["table_teds_page"]) and one["table_edits"] == 2
    assert (one["teds_timeouts"], one["teds_errors"], one["formula_n"]) == (0, 0, None)
    # 2: a display formula with one letter misread, the text right
    assert two["text_edits"] == 0 and two["formula_n"] == 1 and two["formula_edits"] == 1
    assert (two["table_teds_n"], two["table_teds_page"], two["teds_timeouts"]) == (None, None, None)
    # 3 and 4: the same paragraphs, read in another order and in the ground truth's
    assert three["text_edits"] == 0 and three["order_edit_page"] > 0 and three["order_length"] == 3
    assert (four["text_edits"], four["order_edit_page"], four["order_edits"]) == (0, 0, 0)
    assert (four["formula_n"], four["formula_edits"], four["formula_edit_page"]) == (2, 0, 0)
    # 5: the run lacks the page: all of its text and its table are missed
    assert five["text_edit_page"] == 1 and five["table_teds_n"] == 1 and five["table_teds_page"] == 0
    assert five["teds_timeouts"] == 0

    # the entry's rates are the suite's own aggregates of the same pages
    own = json.loads((work / "result" / f"{SAVE}_metric_result.json").read_text(encoding="utf-8"))
    rate = {name.removeprefix("omnidocbench_"): _rate(rows, spec) for name, spec in entry["rates"].items()}
    print(json.dumps(rate, indent=1))
    for element, prefix in (("text_block", "text"), ("display_formula", "formula"), ("table", "table")):
        edit = own[element]["all"]["Edit_dist"]
        assert rate[f"{prefix}_edit"] == pytest.approx(edit["ALL_page_avg"], abs=1e-12)
        assert rate[f"{prefix}_edit"] == pytest.approx(own[element]["page"]["Edit_dist"]["ALL"], abs=1e-12)
        assert rate[f"{prefix}_edit_whole"] == pytest.approx(edit["edit_whole"], abs=1e-12)
        assert rate[f"{prefix}_edit_sample"] == pytest.approx(edit["edit_sample_avg"], abs=1e-12)
    order = own["reading_order"]["all"]["Edit_dist"]
    assert rate["order_edit"] == pytest.approx(order["ALL_page_avg"], abs=1e-12)
    assert rate["order_edit_whole"] == pytest.approx(order["edit_whole"], abs=1e-12)
    table = own["table"]
    assert rate["table_teds"] == pytest.approx(table["page"]["TEDS"]["ALL"], abs=1e-12)
    assert rate["table_teds_sample"] == pytest.approx(table["all"]["TEDS"]["all"], abs=1e-12)
    assert rate["table_teds_structure"] == pytest.approx(table["page"]["TEDS_structure_only"]["ALL"], abs=1e-12)
    assert rate["table_teds_structure_sample"] == pytest.approx(table["all"]["TEDS_structure_only"]["all"], abs=1e-12)
    # the fixture tells the suite's two ways of averaging apart: by page and by sample
    assert rate["table_teds"] < rate["table_teds_sample"] and rate["formula_edit"] > rate["formula_edit_sample"]
    assert rate["text_edit"] > rate["text_edit_whole"] > rate["text_edit_sample"]
    if rows[0]["formula_metric"] == "cdm":
        formula = own["display_formula"]
        assert rate["formula_cdm"] == pytest.approx(formula["page"]["CDM"]["ALL"], abs=1e-12)
        assert rate["formula_cdm_sample"] == pytest.approx(formula["all"]["CDM"]["all"], abs=1e-12)
    else:
        assert rate["formula_cdm"] is None and rate["formula_cdm_sample"] is None

    # what a run keeps beside the suite's own files: the command, the pin, the resolved environment
    record = json.loads((work / "run.json").read_text(encoding="utf-8"))
    assert record["commit"] == entry["settings"]["commit"] and record["command"][:2] == ["uv", "run"]
    print(json.dumps(record, indent=1))
    assert "apted==1.0.3" in (work / "environment.txt").read_text(encoding="utf-8").lower()
    assert (work / "suite.log").stat().st_size > 0


@suite
@pytest.mark.network
@pytest.mark.slow
def test_a_teds_timeout_is_counted_on_its_page_and_scored_zero(tmp_path):
    settings = {**_entry()["settings"], "teds_timeout_sec": 0.000001}
    pages = _export(tmp_path / "omnidocbench")
    work = tmp_path / "omnidocbench.work"
    rows = OmniDocBenchEnd2End(**settings).score(PageExport(str(tmp_path / "omnidocbench"), pages, str(work)))
    by_page = {r["page_id"]: r for r in rows}
    assert [by_page[p]["teds_timeouts"] for p in pages] == [2, None, None, None, 1]
    assert by_page["book_0001"]["table_teds_page"] == 0 and by_page["book_0001"]["table_teds_structure_page"] == 0
    assert by_page["book_0001"]["table_edit_page"] > 0                  # the table's edit distance has no timeout
    assert list((work / "logs" / "timeout_inputs").glob("teds_timeout_*.json"))
