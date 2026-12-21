"""What this release computes equals what an earlier release computed on the same pages, and the files that release
wrote are still read: the frozen files of ``tests/evaluation/frozen/<release>/`` (their README)."""
from __future__ import annotations

import shutil
import warnings
from pathlib import Path

import pytest

pytest.importorskip("rapidfuzz")

from linecaster import cli  # noqa: E402
from linecaster.catalog import yamlio  # noqa: E402
from linecaster.evaluation.benchmark import SCORERS_0_18  # noqa: E402

FROZEN = Path(__file__).parent / "frozen" / "0.18.3"
#: what a row names besides its values that a release may change: the linecaster that scored, the scorer's hash
#: (compared on its own: ``test_the_scorers_hashes_are_the_frozen_release_s``) and the benchmark's (a benchmark/3
#: read as benchmark/5 hashes its measures, texts and matching)
VERSIONED = ("linecaster", "scorer_sha256", "benchmark_sha256")
#: the scorers of 0.18.3 whose entries changed since, and why (their numbers did not)
CHANGED = {"cer": "ocrd-cer has a second rate, OCR-D's normalized CER",
           "omnidocbench": "the suite's rates are named without its prefix",
           "omnidocbench-cdm": "the suite's rates are named without its prefix",
           "recall": "pinned to the code's later tag, board-2026-12-15 (the same scoring code)",
           "over-extraction": "pinned to the code's later tag, board-2026-12-15 (the same scoring code)"}
#: the rates this release adds to the frozen benchmark's: ocrd-cer's normalized CER, and the furniture-neutral
#: comparison of every measure of texts (0.18.3 computed it for the CER alone)
ADDED = ("cer_normalized_", "cer_codepoint_furniture-neutral_", "bag_of_words_furniture-neutral_")


def _rows(path: Path) -> list[dict]:
    import pyarrow.parquet as pq

    return pq.read_table(path).to_pylist()


def _scored(tmp_path: Path) -> Path:
    run = tmp_path / "run"
    shutil.copytree(FROZEN / "run", run)
    out = tmp_path / "scores"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")                              # the benchmark/3 file, upgraded
        cli.main(["score", str(run), str(FROZEN / "gt"), "--benchmark", str(FROZEN / "benchmark.yaml"),
                  "--out", str(out)])
    return out


def _old(path: Path) -> list[dict]:
    """A frozen file's score records, read as this release reads them."""
    from linecaster.evaluation.run import upgrade_scores

    with pytest.warns(UserWarning, match="score/2 read as score/3"):
        return upgrade_scores(_rows(path))


def _same(new: list[dict], old: list[dict]) -> None:
    assert len(new) == len(old)
    for a, b in zip(new, old):
        a = {k: v for k, v in a.items() if k not in VERSIONED}
        b = {k: v for k, v in b.items() if k not in VERSIONED}
        assert a == b


def test_every_value_and_rate_is_the_frozen_release_s(tmp_path):
    out = _scored(tmp_path)
    _same(_rows(out / "scores.parquet"), _old(FROZEN / "scores" / "scores.parquet"))
    _same(_rows(out / "elements.parquet"), _old(FROZEN / "scores" / "elements.parquet"))
    new, old = yamlio.read(out / "evidence.yaml"), yamlio.read(FROZEN / "scores" / "evidence.yaml")
    assert {k: v for k, v in new["metrics"].items() if k in old["metrics"]} == old["metrics"]
    assert all(k.startswith(ADDED) for k in set(new["metrics"]) - set(old["metrics"]))
    assert new["strata"] == old["strata"]
    for name, sl in old["slices"].items():
        got = new["slices"][name]
        assert {k: v for k, v in got["metrics"].items() if k in sl["metrics"]} == sl["metrics"]
        assert all(k.startswith(ADDED) for k in set(got["metrics"]) - set(sl["metrics"]))


def test_the_scorers_hashes_are_the_frozen_release_s():
    """Every scorer of 0.18.3 is a scorer of this release by another id, with the same hash unless its entry changed
    (``CHANGED``)."""
    from linecaster.catalog.registry import catalog

    old = yamlio.read(FROZEN / "scorers.index")["scorers"]
    assert set(old) == set(SCORERS_0_18)
    same = {sid: catalog().scorer(SCORERS_0_18[sid][0]).sha256 for sid in old if sid not in CHANGED}
    assert same == {sid: h for sid, h in old.items() if sid not in CHANGED}
    assert all(catalog().scorer(SCORERS_0_18[sid][0]).sha256 != old[sid] for sid in CHANGED)


def test_every_page_measure_is_the_frozen_release_s(tmp_path):
    import pyarrow.parquet as pq

    from linecaster.evaluation.report import page_measures

    out = _scored(tmp_path)
    if not (out / "prepared" / "texts" / "texts.parquet").exists():   # written by a scorer of the page slot then
        shutil.copytree(FROZEN / "scores" / "prepared", out / "prepared", dirs_exist_ok=True)
    from linecaster.evaluation.report import read_measures

    new = page_measures(out, "frozen", lanes=("alnum", "diplomatic"))["columns"]
    rows, _ = read_measures(FROZEN / "page-measures.parquet")         # its furniture-neutral columns by today's names
    old = {k: [r[k] for r in rows] for k in rows[0]}
    assert {k: v for k, v in new.items() if k in old} == old
    assert all(k.startswith(ADDED) for k in set(new) - set(old))


def test_the_frozen_release_s_files_are_read(tmp_path):
    """Its benchmark, score records, evidence and page measures, each read as this release's format: the scorers by
    their ids now, each under the measure that keeps its rates' names, the hashes as recorded."""
    from linecaster.evaluation.aggregate import rates
    from linecaster.evaluation.benchmark import BenchmarkWarning, read_benchmark
    from linecaster.evaluation.evidence_format import read_evidence
    from linecaster.evaluation.report import read_measures

    with pytest.warns(BenchmarkWarning, match="read as benchmark/4"):
        bench = read_benchmark(yamlio.read(FROZEN / "benchmark.yaml"))
    old = yamlio.read(FROZEN / "benchmark.yaml")["scorers"]
    assert bench.bound == {SCORERS_0_18[s][1]: SCORERS_0_18[s][0] for s in old}
    ev = read_evidence(yamlio.read(FROZEN / "scores" / "evidence.yaml"))
    assert ev.schema_ == "linecaster.evidence/5" and ev.upgraded_from == "linecaster.evidence/3"
    recorded = {s["id"]: s["sha256"] for s in yamlio.read(FROZEN / "scores" / "evidence.yaml")["scoring"]["scorers"]}
    assert [(m.name, m.id, m.sha256) for m in ev.scoring.measures] == [
        (SCORERS_0_18[s][1], SCORERS_0_18[s][0], recorded[s]) for s in old]
    assert ev.scoring.illegible is None and not ev.comparable(read_evidence(
        {**yamlio.read(FROZEN / "scores" / "evidence.yaml"), "scoring": None, "source": "card-claim"}))
    # the rates recomputed from the upgraded records are the evidence's
    rows = _old(FROZEN / "scores" / "scores.parquet")
    from linecaster.evaluation.aggregate import spec

    sel = [r for r in rows if r["measure"] == "cer" and r["text"] == "full" and r["lane"] == "diplomatic"]
    b = bench.bootstrap
    got = rates(sel, spec("ocrd-cer", "cer"), b.seed, b.resamples, b.level, pooling="micro")
    assert {k: got[k] for k in ("value", "lo", "hi", "n")} == ev.metrics["cer_full_diplomatic"].model_dump()
    _, meta = read_measures(FROZEN / "page-measures.parquet")
    assert meta["schema"] == "linecaster.page-measures/3" and meta["upgraded_from"] == "linecaster.page-measures/1"
    named = {m["name"]: m for m in meta["measures"]}
    assert (named["cer_furniture-neutral_alnum"]["scorer"], named["cer_furniture-neutral_alnum"]["measure"]) == (
        "ocrd-cer", "cer")
    assert named["furniture_written_alnum"]["scorer"] is None
    assert named["teds_full_alnum"]["sha256"] == recorded["teds"]


def test_an_old_id_in_a_current_file_is_refused():
    from linecaster.evaluation.benchmark import read_benchmark

    data = yamlio.read(FROZEN / "benchmark.yaml")
    data = {k: v for k, v in data.items() if k != "scorers"} | {"schema": "linecaster.benchmark/5",
                                                                 "texts": ["full"], "bootstrap": {"over": "items"}}
    with pytest.raises(ValueError, match="unknown scorer 'cer'"):
        read_benchmark({**data, "measures": {"cer": {"scorer": "cer", "pooling": "micro"}}})
    with pytest.raises(ValueError, match="scorers"):
        read_benchmark({**data, "scorers": ["ocrd-cer"]})
    with pytest.raises(ValueError, match="unknown benchmark format"):
        read_benchmark({**data, "schema": "linecaster.benchmark/9"})
