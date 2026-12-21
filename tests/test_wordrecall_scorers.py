# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = [
#     "linecaster",
#     # the scorer package whose catalog entries the test loads, with jiwer at its pin
#     "linecaster-wordrecall",
#     "pytest>=8",
# ]
#
# [tool.uv.sources]
# linecaster = { path = "..", editable = true }
# linecaster-wordrecall = { path = "../scorers/wordrecall", editable = true }
# ///
"""The scorer package ``linecaster-wordrecall`` in the catalog: every scorer entry that names the package names one
of its scorers, which fills the entry's slot and is built from the entry's settings; and, with the network (the
scoring code is fetched at the entries' commit, once, into linecaster's cache), the export of texts a scoring
writes is scored in this environment as ``linecaster scorers run`` does it. Skipped in the core environment; with
the package: ``uv run tests/test_wordrecall_scorers.py``, which runs the package's own tests
(``scorers/wordrecall/tests``) too, or the tests it is given."""
import gzip
import json
from pathlib import Path

import pytest

pytest.importorskip("linecaster_wordrecall")

from linecaster.catalog.registry import catalog  # noqa: E402
from linecaster.evaluation.outside import environment_of, installed  # noqa: E402

PACKAGE = "linecaster-wordrecall"
SCORERS = {"bhl-ocr-eval-recall": "wordrecall.recall", "bhl-ocr-eval-over-extraction": "wordrecall.over-extraction"}


def entries() -> dict[str, dict]:
    found = {sid: catalog().scorer(sid).content for sid in catalog().scorers}
    return {sid: c for sid, c in found.items() if c["implementation"].get("package") == PACKAGE}


def test_the_entries_name_the_packages_scorers():
    assert {sid: c["implementation"]["scorer"] for sid, c in entries().items()} == SCORERS
    assert set(SCORERS.values()) == {name for name, ep in installed().items()
                                     if ep.value.startswith("linecaster_wordrecall:")}


def test_the_entries_pin_one_commit_and_name_it_as_their_reference():
    pins = {(c["settings"]["repository"], c["settings"]["commit"]) for c in entries().values()}
    assert len(pins) == 1                                            # one process loads one checkout of the code
    (repository, commit), = pins
    assert len(commit) == 40 and set(commit) <= set("0123456789abcdef")
    for sid, content in entries().items():
        assert content["implementation"]["reference"].startswith(f"{repository} at {commit} "), sid
        assert set(content["settings"]) == {"export", "repository", "commit"}, sid
        assert content["settings"]["export"] == "texts", sid


@pytest.mark.parametrize("sid", sorted(SCORERS))
def test_a_scorer_is_built_from_its_entry(sid):
    """What ``linecaster.testing.scorers.check_scorer`` checks of a scorer, as far as it applies without a sample
    comparison of the page slot: the class fills the entry's slot, is built from the entry's settings alone, and
    keeps exactly the values the entry's rates name plus the page's own rate."""
    content = entries()[sid]
    scorer = installed()[content["implementation"]["scorer"]].load()(**content["settings"])
    assert scorer.slot == content["slot"] == "page"
    (rate, how), = content["rates"].items()
    assert scorer.values == (*how["numerator"], *how["denominator"], rate)


def test_the_package_has_its_environment():
    from linecaster.execution.environments import script_of

    assert environment_of(PACKAGE) == "wordrecall"
    assert script_of("wordrecall") == Path(__file__).resolve().parents[1] / "environments/linecaster-wordrecall.py"


def _transcription(blocks: list[tuple[str, list[str]]]):
    from linecaster.data import Annotator, Source, Transcription

    t = Transcription(source=Source(image_width=1000, image_height=1400))
    a = t.add_annotator(Annotator(step="layout", name="test"))
    lines = []
    for k, (role, texts) in enumerate(blocks):
        t.add_region(a, f"r{k}", [0, 100 * k, 1000, 90], role=role)
        for j, s in enumerate(texts):
            lines.append(t.add_line(a, f"r{k}_l{j}", region=f"r{k}", text=s).id)
    t.add_order(a, [r.id for r in t.regions], lines)
    return t


def _row(pid: str, name: str, t) -> dict:
    from linecaster.data import Page

    page = Page(page_id=pid, item_id="item", transcriptions={name: t})
    return {"schema": "linecaster.page/6", "id": pid, "text": t.text, "page": page.record()}


@pytest.mark.network
def test_a_scorings_export_of_texts_is_scored_in_this_environment(tmp_path):
    """``export_texts`` writes three hand-built pages (one the run read with an error and an extra word, one it
    failed on, one it lacks), and ``run_here`` scores them with both scorers: a row per page and scorer, the values
    the checks of ``check_scorer`` ask for (numbers for every value a rate names, a denominator above zero), and
    the same rows on a second run."""
    from linecaster.evaluation.outside import export_texts, run_here

    body = ["The quick brown fox", "jumps over the lazy dog, 1850."]
    truth_pages = {pid: _transcription([("header", ["ON THE HILLS"]), ("paragraph", body), ("page_number", ["12"])])
                   for pid in ("p0", "p1", "p2")}
    truth = {pid: _row(pid, "ground_truth", t) for pid, t in truth_pages.items()}
    read = _transcription([("header", ["ON THE HILLS"]),
                           ("paragraph", ["The quiek brown fox", "jumps over the lazy dog, 1850. Finis"])])
    run = {"p0": _row("p0", "ocr_new", read), "p1": _row("p1", "ocr_new", read)}     # p2: the run lacks it
    run["p1"]["errors"] = [{"error": "timeout"}]                                     # p1: failed, an empty output
    folder = tmp_path / "prepared" / "texts"
    assert export_texts(folder, truth, run) == {"pages": 3, "missing": 1, "failed": 1}
    (folder / "pages.json").write_text(json.dumps([{"page_id": pid, "item_id": "item"} for pid in truth]))

    def rows_of(out: Path) -> list[dict]:
        assert run_here(sorted(SCORERS), tmp_path / "prepared", out) == 6
        with gzip.open(out, "rt", encoding="utf-8") as fh:
            return [json.loads(line) for line in fh]

    rows = rows_of(tmp_path / "outside" / "wordrecall.jsonl.gz")
    assert rows == rows_of(tmp_path / "outside" / "again.jsonl.gz")
    assert [(r["scorer"], r["page_id"], r["level"], r["slot"], r["item_id"]) for r in rows] == [
        (sid, pid, "page", "page", "item") for sid in sorted(SCORERS) for pid in ("p0", "p1", "p2")]
    over, recall = rows[:3], rows[3:]
    # p0: "quiek" and "finis" are not in the full text; the header is, so it is not extra; "quick" is not found
    assert [(r["over_extraction_extra"], r["over_extraction_output"], r["over_extraction"]) for r in over] == [
        (2, 14, 0.1429), (0, 0, 0.0), (0, 0, 0.0)]
    assert [(r["recall_matched"], r["recall_reference"], r["recall"]) for r in recall] == [
        (9, 10, 0.9), (0, 10, 0.0), (0, 10, 0.0)]
    for sid, scored in (("bhl-ocr-eval-over-extraction", over), ("bhl-ocr-eval-recall", recall)):
        for how in entries()[sid]["rates"].values():
            names = [*how["numerator"], *how["denominator"]]
            assert all(isinstance(r[n], int) and not isinstance(r[n], bool) for r in scored for n in names)
            assert sum(r[n] for r in scored for n in how["denominator"]) > 0
    record = json.loads((tmp_path / "outside" / "bhl-ocr-eval-recall.work" / "run.json").read_text(encoding="utf-8"))
    assert record["commit"] == entries()["bhl-ocr-eval-recall"]["settings"]["commit"] and record["pages"] == 3


if __name__ == "__main__":     # with arguments: those tests instead
    import sys

    own = [__file__, str(Path(__file__).resolve().parents[1] / "scorers/wordrecall/tests")]
    raise SystemExit(pytest.main([*(sys.argv[1:] or own), "-q", "-p", "no:cacheprovider"]))
