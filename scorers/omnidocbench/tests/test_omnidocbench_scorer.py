"""linecaster-omnidocbench: reading the suite's result files back per page (on files written for the test), and,
when asked for (``LINECASTER_TEST_OMNIDOCBENCH=1``; the network, git and uv), the suite itself at the catalog's
pinned commit on a small export: its scores without CDM, and its CDM where the toolchain its entry requires is
installed (``linecaster toolchains install``). Run in an environment with the package (README: the test command)."""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

import linecaster_omnidocbench as odb
from linecaster.evaluation.api import PageExport, Scorer, Toolchain
from linecaster_omnidocbench import OmniDocBenchEnd2End, ToolchainError, read_cdm_results, read_results

SAVE = "predictions_quick_match"
#: the scorers' ids in linecaster's catalog: their settings build the scorer, their rates are checked
SCORER, CDM_SCORER = "omnidocbench-suite", "omnidocbench-cdm-suite"
#: the toolchain the scorer with CDM requires
TOOLCHAIN = "texlive-imagemagick-ghostscript"


def _entry(scorer: str = SCORER) -> dict:
    """The catalog's entry of a scorer, as a scoring reads it (``linecaster.evaluation.outside.run_here``)."""
    from linecaster.catalog.registry import catalog

    return catalog().scorer(scorer).content


def _rate(rows: list[dict], spec: dict) -> float | None:
    """A rate as ``linecaster.evaluation.aggregate.rates`` computes it: summed numerators over summed
    denominators, a value that is ``None`` adding nothing."""
    from linecaster.evaluation.aggregate import rates

    denominator = spec["denominator"]
    return rates([{"level": "page", **r} for r in rows],
                 (tuple(spec["numerator"]), 1 if denominator == 1 else tuple(denominator)), resamples=0, pooling="micro")["value"]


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
    assert not any(key.startswith("formula_cdm") or key == "formula_metric" for key in a)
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
    assert {k: v for k, v in c.items() if v is not None} == {"page_id": "c"}


def test_the_entrys_rates_are_the_suites_averages(tmp_path):
    truth = _results(tmp_path / "result")
    rows = read_results(tmp_path / "result", SAVE, {p: f"{p}.png" for p in ("a", "b", "c")}, truth)
    rates = _entry()["rates"]
    assert not any(name.startswith("omnidocbench_") for name in rates)    # the measure's name gives the prefix
    values = {name: _rate(rows, spec) for name, spec in rates.items()}
    names = set(rows[0])
    assert all(set(spec["numerator"]) | set(spec["denominator"]) <= names for spec in rates.values())
    assert values["text_edit"] == pytest.approx((0.1 + 0.5) / 2)                    # the mean of the pages
    assert values["text_edit_whole"] == pytest.approx(9 / 50)                       # edits over lengths
    assert values["text_edit_sample"] == pytest.approx((0.1 + 0.1 + 0.5) / 3)       # the mean of the samples
    assert values["table_teds"] == pytest.approx((0.4 + 0.0) / 2)                   # b's missed table counts
    assert values["table_teds_sample"] == pytest.approx(0.4)
    assert values["table_teds_structure"] == pytest.approx(0.45 / 2)
    assert values["order_edit"] == pytest.approx(0.25) and values["order_edit_whole"] == pytest.approx(2 / 5)
    assert not any("cdm" in name for name in rates)                       # CDM is another scorer's


def _cdm_results(folder: Path) -> list[dict]:
    """Result files as the suite writes them for CDM alone, for four pages: ``a`` (three formulas, one scored 0
    and one CDM failed on), ``b`` (a formula in the ground truth the suite has no sample of), ``c`` (no formula)
    and ``d`` (one formula)."""
    files = {
        "display_formula_result": [{"img_id": img_id, "metric": {"CDM": score}} for img_id, score in
                                   (("a.png", 0.5), ("a.png_1", 1.0), ("a.png", 0.0), ("d.png", 0.9))],
        "metric_result": {
            "display_formula": {"metric_debug": {"CDM": {"exception_cases": [{"img_id": "a.png", "gt_idx": [2]}],
                                                         "timeout_cases": []}}},
            "match_debug": {"text_match_fallback_pages": {"page_timeout": ["d.png"]}},
        },
    }
    folder.mkdir(parents=True)
    for name, content in files.items():
        (folder / f"{SAVE}_{name}.json").write_text(json.dumps(content), encoding="utf-8")
    return [{"page_info": {"image_path": f"{p}.png"}, "layout_dets": dets}
            for p, dets in (("a", [{"category_type": "equation_isolated"}] * 3),
                            ("b", [{"category_type": "equation_isolated"}, {"category_type": "table"}]),
                            ("c", [{"category_type": "table"}, {"category_type": "equation_isolated", "ignore": True}]),
                            ("d", [{"category_type": "equation_isolated"}]))]


def test_cdm_results_are_read_back_per_page_and_its_rates_are_the_suites_averages(tmp_path):
    truth = _cdm_results(tmp_path / "result")
    rows = read_cdm_results(tmp_path / "result", SAVE, {p: f"{p}.png" for p in "abcd"}, truth)
    a, b, c, d = rows
    assert a == {"page_id": "a", "formula_cdm_n": 3, "formula_cdm_sum": 1.5, "formula_cdm_page": 0.5,
                 "formula_cdm_pages": 1, "formula_cdm_zeros": 1, "formula_cdm_errors": 1, "match_fallback": None}
    # b: a formula of the ground truth the suite has no sample of counts as a page of 0, as in the suite's page mean
    assert b == {"page_id": "b", "formula_cdm_n": None, "formula_cdm_sum": None, "formula_cdm_page": 0.0,
                 "formula_cdm_pages": 1, "formula_cdm_zeros": None, "formula_cdm_errors": None, "match_fallback": None}
    assert {k: v for k, v in c.items() if v is not None} == {"page_id": "c"}
    assert (d["formula_cdm_page"], d["formula_cdm_zeros"], d["match_fallback"]) == (0.9, 0, "page_timeout")
    rates = _entry(CDM_SCORER)["rates"]
    assert set(rates) == {"cdm", "cdm_sample"}
    assert all(set(spec["numerator"]) | set(spec["denominator"]) <= set(a) for spec in rates.values())
    assert _rate(rows, rates["cdm"]) == pytest.approx((0.5 + 0.0 + 0.9) / 3)
    assert _rate(rows, rates["cdm_sample"]) == pytest.approx(2.4 / 4)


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
    # with CDM the suite computes the display formulas' CDM and nothing else
    assert odb.config("t", "p", 120, cdm=True)["end2end_eval"]["metrics"] == {"display_formula": {"metric": ["CDM"]}}
    assert odb.save_name("/x/predictions") == SAVE
    assert odb.command("/suite", "/work/config.yaml", "3.10", "2026-01-01") == [
        "uv", "run", "--project", "/suite", "--python", "3.10", "--exclude-newer", "2026-01-01",
        "python", "/suite/pdf_validation.py", "--config", "/work/config.yaml"]
    changing = {"OMNIDOCBENCH_TEDS_TIMEOUT_SEC", "FORMULA_CROSS_NORM", "CDM_COLOR_TOL", "CDM_CJK_FONT", "VIRTUAL_ENV",
                "CDM_TEXLIVE_ROOT", "OMNIDOCBENCH_PDFLATEX"}           # a TeX of the machine's is not the scorer's
    kept = {"OMNIDOCBENCH_TEDS_WORKERS", "CDM_SAVE_VIS"}
    for name in changing | kept:
        monkeypatch.setenv(name, "1")
    env = odb.environment()
    assert kept | {"PATH"} <= set(env) and not changing & set(env)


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


def test_cdm_is_one_scorer_and_everything_else_another():
    plain, cdm = _entry(), _entry(CDM_SCORER)
    assert (plain["settings"]["cdm"], cdm["settings"]["cdm"]) == (False, True)
    assert cdm["slot"] == "page" and cdm["implementation"] == plain["implementation"]
    pin = ("repository", "commit", "python", "exclude_newer", "export")
    assert {k: plain["settings"][k] for k in pin} == {k: cdm["settings"][k] for k in pin}
    assert not set(plain["rates"]) & set(cdm["rates"])
    # CDM's programs are a toolchain the entry requires, with its hash in the scorer's; the other needs none
    assert [t["id"] for t in cdm["requires"]] == [TOOLCHAIN] and cdm["requires"][0]["sha256"].startswith("sha256:")
    assert "requires" not in plain
    assert OmniDocBenchEnd2End(**cdm["settings"]).cdm is True and OmniDocBenchEnd2End(**plain["settings"]).cdm is False
    # the selection is explicit: no value that lets the machine decide, and no default
    for value in ("auto", "true", None, 1):
        with pytest.raises(ValueError, match="cdm is true or false"):
            OmniDocBenchEnd2End(**{**plain["settings"], "cdm": value})
    with pytest.raises(TypeError, match="cdm"):
        OmniDocBenchEnd2End(**{k: v for k, v in plain["settings"].items() if k != "cdm"})


def _one_page_export(folder: Path) -> PageExport:
    (folder / "predictions").mkdir(parents=True)
    (folder / "predictions" / "p1.md").write_text("", encoding="utf-8")
    (folder / "truth.json").write_text(json.dumps([{"page_info": {"image_path": "p1.png"}, "layout_dets": []}]))
    return PageExport(str(folder), ("p1",), str(folder.parent / "work"))


def _fake_toolchain(folder: Path, programs: tuple[str, ...]) -> dict[str, Toolchain]:
    (folder / "bin").mkdir(parents=True)
    for program in programs:
        (folder / "bin" / program).write_text("#!/bin/sh\n")
        (folder / "bin" / program).chmod(0o755)
    return {TOOLCHAIN: Toolchain(TOOLCHAIN, "sha256:" + "0" * 64, str(folder), (str(folder / "bin"),))}


def test_cdm_takes_its_programs_from_its_toolchain_and_from_nowhere_else(tmp_path, monkeypatch):
    monkeypatch.setenv("LINECASTER_CACHE", str(tmp_path / "cache"))
    scorer = OmniDocBenchEnd2End(**_entry(CDM_SCORER)["settings"])
    # given no toolchain it does not look on PATH: it fails before anything is fetched, naming the command
    with pytest.raises(ToolchainError, match="was given no toolchain.*linecaster toolchains install"):
        scorer.score(_one_page_export(tmp_path / "export"))
    assert not (tmp_path / "cache").exists() and not (tmp_path / "work").exists()

    # a toolchain that lacks programs is refused, naming them, though the machine's PATH may hold them
    for program in odb.CDM_PROGRAMS:
        (tmp_path / "machine").mkdir(exist_ok=True)
        (tmp_path / "machine" / program).write_text("#!/bin/sh\n")
        (tmp_path / "machine" / program).chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path / 'machine'}{os.pathsep}{os.environ['PATH']}")
    scorer.toolchains = _fake_toolchain(tmp_path / "partial", ("pdflatex", "kpsewhich"))
    with pytest.raises(ToolchainError) as raised:
        scorer.score(_one_page_export(tmp_path / "export2"))
    assert "magick is in none of the toolchains" in str(raised.value) and "gs is in none" in str(raised.value)
    assert "computes nothing else" in str(raised.value) and "pdflatex is in none" not in str(raised.value)

    # the suite is told the toolchain's TeX by its own variables, and finds magick and gs in the toolchain first
    given = _fake_toolchain(tmp_path / "whole", odb.CDM_PROGRAMS)
    programs = odb.cdm_programs(given)
    assert all(where == str(tmp_path / "whole" / "bin" / name) for name, where in programs.items())
    monkeypatch.setenv("CDM_PDFLATEX", "/elsewhere/pdflatex")
    env = odb.cdm_environment(programs, given)
    assert env["PATH"].split(os.pathsep)[0] == str(tmp_path / "whole" / "bin")
    assert (env["CDM_PDFLATEX"], env["CDM_KPSEWHICH"]) == (programs["pdflatex"], programs["kpsewhich"])
    assert env["CDM_TEXLIVE_BIN"] == str(tmp_path / "whole" / "bin")


def test_without_cdm_no_toolchain_is_looked_for(tmp_path, monkeypatch):
    def looked(*args, **kwargs):
        raise AssertionError("the scorer without CDM looked for CDM's toolchain")

    monkeypatch.setattr(odb, "cdm_programs", looked)
    monkeypatch.setattr(odb, "check_toolchain", looked)
    monkeypatch.setattr(odb, "checkout", lambda repository, commit: (_ for _ in ()).throw(LookupError("fetch")))
    with pytest.raises(LookupError, match="fetch"):                     # it goes on to fetch the suite
        OmniDocBenchEnd2End(**_entry()["settings"]).score(_one_page_export(tmp_path / "export"))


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
#: a formula and the same written another way, which prints alike: the subscript and the superscript in the other order
SCRIPTS, SCRIPTS_REWRITTEN = r"y = x_{1}^{2} + \frac{a b}{2}", r"y = x^{2}_{1} + \frac{a b}{2}"
#: ``AREA`` with ``\over`` for ``\frac``: it prints alike too, but the fraction's bar is another token to the suite's CDM
AREA_OVER = r"A = \pi r^{2} - {a b \over 2}"
SPEED = r"v = \frac{s}{t} \text{速度}"
#: page id -> (the ground truth, the output; ``None``: the run lacks the page)
PAGES = {
    "book_0001": ([("heading", ["Minutes of the meeting"]), FIRST, ("table", TABLE), SECOND, ("table", CROPS)],
                  [("heading", ["Minutes of the meeting"]),
                   ("paragraph", ["The committee met on the first Monday of the month",
                                  "and heard the rep0rt of its treasnrer."]), ("table", MISREAD_TABLE), SECOND,
                   ("table", CROPS)]),
    "book_0002": ([SECOND, ("formula", ENERGY), THIRD], [SECOND, ("formula", MISREAD_ENERGY), THIRD]),
    "book_0003": ([FIRST, SECOND, THIRD], [SECOND, FIRST, THIRD]),                # read in another order
    "book_0004": ([THIRD, ("formula", MOMENTUM), FIRST, ("formula", SCRIPTS), SECOND],
                  [THIRD, ("formula", MOMENTUM), FIRST, ("formula", SCRIPTS_REWRITTEN), SECOND]),  # read as it is
    "book_0005": ([FIRST, ("table", TABLE), ("formula", MOMENTUM)], None),
    "book_0006": ([FIRST, ("formula", SPEED), SECOND, ("formula", AREA)],         # a formula with CJK text
                  [FIRST, ("formula", SPEED), SECOND, ("formula", AREA_OVER)]),
}


def _export(folder: Path, ids: list[str] | None = None) -> tuple[str, ...]:
    """The export of the test's pages (``ids``: only those) into ``folder``, as ``outside.write_export`` writes it."""
    from linecaster.data import Page
    from linecaster.evaluation.omnidocbench import export

    def row(pid, name, blocks):
        t = _transcription(blocks)
        page = Page(page_id=pid, item_id="book", transcriptions={name: t})
        return {"schema": "linecaster.page/6", "id": pid, "text": t.text, "page": page.record()}

    ids = list(PAGES) if ids is None else ids
    truth = {pid: row(pid, "ground_truth", PAGES[pid][0]) for pid in ids}
    run = {pid: row(pid, "ocr_new", PAGES[pid][1]) for pid in ids if PAGES[pid][1] is not None}
    got = export(folder, truth, run)
    if len(ids) == len(PAGES):
        assert got == {"pages": 6, "missing": 1, "failed": 0}
    listing = [{"page_id": pid, "item_id": "book"} for pid in ids]           # as outside.write_export lists them
    (folder / "pages.json").write_text(json.dumps(listing), encoding="utf-8")
    return tuple(ids)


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
    assert tuple(by_page) == pages and not any("cdm" in key or key == "formula_metric" for r in rows for key in r)
    print(json.dumps(rows, indent=1))

    one, two, three, four, five, six = (by_page[p] for p in pages)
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
    # 4 also: a formula written another way than the ground truth's is edits to the edit distance
    assert four["formula_n"] == 2 and four["formula_edits"] > 0 and four["formula_edit_page"] > 0.1
    # 5: the run lacks the page: all of its text, its table and its formula are missed
    assert five["text_edit_page"] == 1 and five["table_teds_n"] == 1 and five["table_teds_page"] == 0
    assert (five["teds_timeouts"], five["formula_n"], five["formula_edit_page"]) == (0, 1, 1)
    assert six["formula_n"] == 2 and six["formula_edits"] > 0

    # the entry's rates are the suite's own aggregates of the same pages
    own = json.loads((work / "result" / f"{SAVE}_metric_result.json").read_text(encoding="utf-8"))
    rate = {name: _rate(rows, spec) for name, spec in entry["rates"].items()}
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
    # what a run keeps beside the suite's own files: the command, the pin, the resolved environment
    record = json.loads((work / "run.json").read_text(encoding="utf-8"))
    assert record["commit"] == entry["settings"]["commit"] and record["command"][:2] == ["uv", "run"]
    assert record["cdm"] is False and "toolchain" not in record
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
    assert [by_page[p]["teds_timeouts"] for p in pages] == [2, None, None, None, 1, None]
    assert by_page["book_0001"]["table_teds_page"] == 0 and by_page["book_0001"]["table_teds_structure_page"] == 0
    assert by_page["book_0001"]["table_edit_page"] > 0                  # the table's edit distance has no timeout
    assert list((work / "logs" / "timeout_inputs").glob("teds_timeout_*.json"))


def _cdm_toolchain():
    """Skips a test of CDM where the toolchain its scorer requires is not installed, saying how to install it."""
    from linecaster.catalog import toolchains

    problems = toolchains.check(TOOLCHAIN)
    if problems:
        pytest.skip(f"the toolchain {TOOLCHAIN} is not complete here: " + "; ".join(problems))


@suite
@pytest.mark.network
@pytest.mark.slow
def test_the_suite_scores_formulas_by_cdm_and_the_rates_are_its_own_aggregates(tmp_path):
    import gzip

    from linecaster.evaluation.outside import run_here

    _cdm_toolchain()
    entry = _entry(CDM_SCORER)
    pages = _export(tmp_path / "prepared" / entry["settings"]["export"])
    assert run_here([CDM_SCORER], tmp_path / "prepared", tmp_path / "outside" / "omnidocbench.jsonl.gz") == len(pages)
    with gzip.open(tmp_path / "outside" / "omnidocbench.jsonl.gz", "rt", encoding="utf-8") as fh:
        rows = [json.loads(line) for line in fh]
    work = tmp_path / "outside" / f"{CDM_SCORER}.work"
    print(json.dumps(rows, indent=1))
    values = ("formula_cdm_n", "formula_cdm_sum", "formula_cdm_page", "formula_cdm_pages", "formula_cdm_zeros",
              "formula_cdm_errors", "match_fallback")
    assert all(set(r) == {"level", "slot", "scorer", "item_id", "page_id", *values} for r in rows)
    one, two, three, four, five, six = rows
    assert [r["formula_cdm_n"] for r in rows] == [None, 1, None, 2, 1, 2]
    assert all(r["formula_cdm_page"] is None and r["formula_cdm_pages"] is None for r in (one, three))
    # 2: one letter of the formula misread
    assert 0.8 < two["formula_cdm_page"] < 1 and two["formula_cdm_zeros"] == 0
    # 4: a formula as the ground truth writes it, and one written another way that prints the same (its edit
    # distance is above 0, test above): both (near) 1
    assert four["formula_cdm_sum"] >= 1.98 and four["formula_cdm_page"] >= 0.99
    # 5: the run lacks the page: its formula has no counterpart
    assert (five["formula_cdm_page"], five["formula_cdm_zeros"], five["formula_cdm_errors"]) == (0, 1, 0)
    # 6: a formula with CJK text, set with the CJK package: 1. And one with \over for \frac: every glyph is
    # matched but the fraction's bar, a token of another name to the suite's CDM
    assert 1.85 <= six["formula_cdm_sum"] < 2 and six["formula_cdm_zeros"] == 0
    assert all(r["formula_cdm_errors"] in (0, None) for r in rows)

    own = json.loads((work / "result" / f"{SAVE}_metric_result.json").read_text(encoding="utf-8"))
    assert set(own) - {"match_debug"} == {"display_formula"}             # the suite computed nothing else
    rate = {f"formula_{name}": _rate(rows, spec) for name, spec in entry["rates"].items()}
    print(json.dumps(rate, indent=1))
    formula = own["display_formula"]
    assert rate["formula_cdm"] == pytest.approx(formula["page"]["CDM"]["ALL"], abs=1e-12)
    assert rate["formula_cdm_sample"] == pytest.approx(formula["all"]["CDM"]["all"], abs=1e-12)
    assert rate["formula_cdm"] != pytest.approx(rate["formula_cdm_sample"], abs=1e-3)     # by page, by sample

    record = json.loads((work / "run.json").read_text(encoding="utf-8"))
    print(json.dumps(record, indent=1))
    from linecaster.catalog import toolchains
    from linecaster.catalog.registry import catalog

    # the run used the installed toolchain and no other program of the machine, and says which
    folder = str(toolchains.path(TOOLCHAIN))
    assert [(t["id"], t["sha256"], t["folder"]) for t in record["toolchains"]] == \
        [(TOOLCHAIN, catalog().toolchain(TOOLCHAIN).sha256, folder)]
    assert all(record["programs"][program].startswith(folder + os.sep) for program in odb.CDM_PROGRAMS)
    assert record["cdm"] is True and "ImageMagick 7." in record["programs"]["magick_version"]
    assert record["programs"]["pdflatex_version"].startswith("pdfTeX")
    assert {"imagemagick", "ghostscript", "pdftex"} <= set(record["toolchains"][0]["versions"])
    assert (work / "toolchain" / "check.png").stat().st_size > 0


#: texts of several scripts and the forms the suite's clean_string handles (circled characters, \textcircled, escaped
#: and real tabs and newlines), none with an inline formula; and one with an inline formula, which the strategy leaves
#: as LaTeX where the suite writes it as Unicode first (the stated difference)
NORMALIZED = ["Hello, World!", "Ⓐ ⓑ ⑳ and \\textcircled{ 3 }, \\textcircled{x y} \\textcircled{ }", "a\tb\nc \\t d \\n e",
              "/tn//nn", "Café naïve é ſ ﬁ", "中文，测试。日本語のテキスト", "  under_score  ", "١٢٣ ٤ Ελληνικά",
              "x² ½ Ⅻ", "Въ началѣ бѣ Слово", "בְּרֵאשִׁית בָּרָא", "ภาษาไทย", ""]
INLINE = "the area $\\pi r^{2}$ of a circle"


@suite
@pytest.mark.network
@pytest.mark.slow
def test_the_lane_omnidocbench_text_is_the_suite_s_normalized_text(tmp_path):
    """The suite's own ``normalized_text`` (``src/core/preprocess/data_preprocess.py``), run in the suite's
    environment at the catalog's commit, against the lane ``omnidocbench-text`` in linecaster's: equal on every text
    without an inline formula, and different on one with (the strategy's ``differs``)."""
    import subprocess

    from linecaster.evaluation.lanes import normalize

    settings = _entry()["settings"]
    checkout = odb.checkout(settings["repository"], settings["commit"])
    (tmp_path / "texts.json").write_text(json.dumps([*NORMALIZED, INLINE]), encoding="utf-8")
    script = ("import json, sys; sys.path.insert(0, sys.argv[1]); "
              "from src.core.preprocess.data_preprocess import normalized_text; "
              "texts = json.load(open(sys.argv[2], encoding='utf-8')); "
              "json.dump([normalized_text(t) for t in texts], open(sys.argv[3], 'w', encoding='utf-8'))")
    cmd = [*odb._in_suite(checkout, settings.get("python", "3.10"), settings.get("exclude_newer")), "python", "-c",
           script, str(checkout), str(tmp_path / "texts.json"), str(tmp_path / "normalized.json")]
    done = subprocess.run(cmd, cwd=tmp_path, env=odb.environment(), capture_output=True, text=True, timeout=900)
    assert done.returncode == 0, done.stderr[-2000:]
    theirs = json.loads((tmp_path / "normalized.json").read_text(encoding="utf-8"))
    for text, suite_s in zip(NORMALIZED, theirs):
        assert normalize(text, "omnidocbench-text") == suite_s, text
    assert normalize(INLINE, "omnidocbench-text") != theirs[-1]


@suite
@pytest.mark.network
@pytest.mark.slow
def test_the_suite_run_once_per_shard_gives_the_rows_of_one_run(tmp_path):
    """The export in shards (as the tasks of a scoring write it), the suite run once per shard, one at a time: the
    same rows as one run on the whole export, page for page, and no table's TEDS timed out in either (a timeout
    would score a table 0 in one and not the other, and is warned of)."""
    import warnings

    from linecaster.evaluation.outside import _page_rows, timeouts_warned

    pages = _export(tmp_path / "whole")
    scorer = OmniDocBenchEnd2End(**_entry()["settings"])
    whole = _page_rows(scorer, SCORER, tmp_path / "whole", tmp_path / "whole.work")
    shards = {"task-00000": list(pages[:3]), "task-00001": list(pages[3:])}
    for name, ids in shards.items():                    # each shard's export as write_export writes it
        _export(tmp_path / "sharded" / name, ids)
    (tmp_path / "sharded" / "pages.json").write_text((tmp_path / "whole" / "pages.json").read_text(encoding="utf-8"),
                                                     encoding="utf-8")
    (tmp_path / "sharded" / "shards.json").write_text(json.dumps([{"folder": k, "pages": v} for k, v in shards.items()]),
                                                      encoding="utf-8")
    sharded = _page_rows(scorer, SCORER, tmp_path / "sharded", tmp_path / "sharded.work")
    assert [r["page_id"] for r in sharded] == [r["page_id"] for r in whole] == list(pages)
    assert not any(r.get("teds_timeouts") for r in whole + sharded)
    assert sharded == whole
    record = json.loads((tmp_path / "sharded.work" / "shards.json").read_text(encoding="utf-8"))
    assert [(r["folder"], r["pages"]) for r in record] == [("task-00000", 3), ("task-00001", 3)]
    assert all(r["timeouts"] == {"teds_timeouts": 0} for r in record)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert timeouts_warned(SCORER, tmp_path / "sharded.work") == timeouts_warned(SCORER, tmp_path / "whole.work") \
            == 0


def test_threads_that_fetch_the_suite_at_once_each_fetch_into_a_folder_of_their_own(tmp_path, monkeypatch):
    """Several threads of one process fetching the pinned commit at once: each fetches into its own temporary
    folder, one of them becomes the cache's, and none is left behind."""
    import subprocess
    import threading

    repo = tmp_path / "repo"
    repo.mkdir()
    for args in (["init", "--quiet"], ["-c", "user.name=t", "-c", "user.email=t@example.org", "commit", "--quiet",
                                       "--allow-empty", "-m", "x"]):
        subprocess.run(["git", *args], cwd=repo, check=True)
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True,
                            text=True).stdout.strip()
    monkeypatch.setenv("LINECASTER_CACHE", str(tmp_path / "cache"))
    start, got, errors = threading.Barrier(4), [], []

    def fetch():
        start.wait()
        try:
            got.append(odb.checkout(repo.as_uri(), commit))
        except Exception as e:  # noqa: BLE001
            errors.append(e)

    threads = [threading.Thread(target=fetch) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == [] and len(set(got)) == 1 and got[0].name == commit
    assert sorted(p.name for p in got[0].parent.iterdir()) == [commit]
