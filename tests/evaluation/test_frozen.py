"""What this release computes equals what an earlier release computed on the same pages, and the files that release
wrote are still read: the frozen files of ``tests/evaluation/frozen/<release>/`` (their README)."""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest

pytest.importorskip("rapidfuzz")

from linecaster import cli  # noqa: E402
from linecaster.catalog import yamlio  # noqa: E402

FROZEN = Path(__file__).parent / "frozen" / "0.18.3"
#: what a row names besides its values that a release may change: the linecaster that scored
VERSIONED = ("linecaster",)


def _rows(path: Path) -> list[dict]:
    import pyarrow.parquet as pq

    return pq.read_table(path).to_pylist()


def _scored(tmp_path: Path) -> Path:
    run = tmp_path / "run"
    shutil.copytree(FROZEN / "run", run)
    out = tmp_path / "scores"
    cli.main(["score", str(run), str(FROZEN / "gt"), "--benchmark", str(FROZEN / "benchmark.yaml"),
              "--out", str(out)])
    return out


def _same(new: list[dict], old: list[dict]) -> None:
    assert len(new) == len(old)
    for a, b in zip(new, old):
        a = {k: v for k, v in a.items() if k not in VERSIONED}
        b = {k: v for k, v in b.items() if k not in VERSIONED}
        assert a == b


def test_every_value_and_rate_is_the_frozen_release_s(tmp_path):
    out = _scored(tmp_path)
    _same(_rows(out / "scores.parquet"), _rows(FROZEN / "scores" / "scores.parquet"))
    _same(_rows(out / "elements.parquet"), _rows(FROZEN / "scores" / "elements.parquet"))
    new, old = yamlio.read(out / "evidence.yaml"), yamlio.read(FROZEN / "scores" / "evidence.yaml")
    assert new["metrics"] == old["metrics"] and new["slices"] == old["slices"] and new["strata"] == old["strata"]


def test_the_scorers_hashes_are_the_frozen_release_s():
    from linecaster.catalog.registry import catalog

    old = yamlio.read(FROZEN / "scorers.index")["scorers"]
    assert {sid: catalog().scorer(sid).sha256 for sid in old} == old


def test_every_page_measure_is_the_frozen_release_s(tmp_path):
    import pyarrow.parquet as pq

    from linecaster.evaluation.report import page_measures

    out = _scored(tmp_path)
    if not (out / "prepared" / "texts" / "texts.parquet").exists():   # written by a scorer of the page slot then
        shutil.copytree(FROZEN / "scores" / "prepared", out / "prepared", dirs_exist_ok=True)
    new = page_measures(out, "frozen", lanes=("alnum", "diplomatic"))["columns"]
    old = pq.read_table(FROZEN / "page-measures.parquet").to_pydict()
    assert new == old
