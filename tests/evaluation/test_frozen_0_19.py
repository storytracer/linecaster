"""What this release computes equals what 0.19.2 computed on the same pages, and the files 0.19.2 wrote are still read
and stay comparable: the frozen files of ``tests/evaluation/frozen/0.19.2/`` (``make_frozen_0_19.py``, their
README)."""
from __future__ import annotations

import shutil
import warnings
from pathlib import Path

import pytest

pytest.importorskip("rapidfuzz")

from linecaster import cli  # noqa: E402
from linecaster.catalog import yamlio  # noqa: E402

FROZEN = Path(__file__).parent / "frozen" / "0.19.2"
#: what a row names besides its values that a release may change: the linecaster that scored and the benchmark's
#: hash (compared on its own: ``test_the_benchmark_s_hash_is_the_frozen_release_s``)
VERSIONED = ("linecaster", "benchmark_sha256")


def _rows(path: Path) -> list[dict]:
    import pyarrow.parquet as pq

    return pq.read_table(path).to_pylist()


@pytest.fixture(scope="module")
def scored(tmp_path_factory) -> Path:
    tmp = tmp_path_factory.mktemp("frozen-0.19")
    run = tmp / "run"
    shutil.copytree(FROZEN / "run", run)
    out = tmp / "scores"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")                              # the benchmark/4 file, upgraded
        cli.main(["score", str(run), str(FROZEN / "gt"), "--benchmark", str(FROZEN / "benchmark.yaml"),
                  "--out", str(out)])
    shutil.copytree(FROZEN / "scores" / "prepared", out / "prepared", dirs_exist_ok=True)   # the texts export
    return out


def _same(new: list[dict], old: list[dict]) -> None:
    assert len(new) == len(old)
    for a, b in zip(new, old):
        assert {k: v for k, v in a.items() if k not in VERSIONED} == {k: v for k, v in b.items() if k not in VERSIONED}


def test_every_row_is_the_frozen_release_s(scored):
    _same(_rows(scored / "scores.parquet"), _rows(FROZEN / "scores" / "scores.parquet"))
    _same(_rows(scored / "elements.parquet"), _rows(FROZEN / "scores" / "elements.parquet"))


def test_every_rate_interval_slice_and_stratum_is_the_frozen_release_s(scored):
    new, old = yamlio.read(scored / "evidence.yaml"), yamlio.read(FROZEN / "scores" / "evidence.yaml")
    assert new["metrics"] == old["metrics"]
    assert new["slices"] == old["slices"]
    assert new["strata"] == old["strata"] and set(old["strata"]) >= {"role", "kind", "layer", "pages:profile.formulas"}
    assert new["counts"] == old["counts"]
    assert all("lo" in m and "hi" in m for k, m in old["metrics"].items()               # intervals were drawn
               if m.get("value") is not None and not k.startswith("role_"))


def test_every_scorer_and_lane_hash_is_the_frozen_release_s():
    from linecaster.catalog.registry import catalog

    old = yamlio.read(FROZEN / "catalog.index")
    c = catalog()
    # the one scorer whose hash 0.20.1 changed: its toolchain pins micromamba as its conda package, the same program
    moved = {"omnidocbench-cdm-suite"}
    assert {sid: c.scorer(sid).sha256 for sid in old["scorers"] if sid not in moved} == \
        {sid: h for sid, h in old["scorers"].items() if sid not in moved}
    assert all(c.scorer(sid).sha256 != old["scorers"][sid] for sid in moved)
    lanes = {s: h for s, h in old["strategies"].items() if c.strategies[s][1].use == "comparison"}
    assert {s: c.strategy(s, use="comparison").sha256 for s in lanes} == lanes
    assert {n: h for n, h in yamlio.read(c.dirs[0].root / "catalog.index")["normalizations"].items()
            if n in old["normalizations"]} == old["normalizations"]


def test_the_benchmark_s_hash_is_the_frozen_release_s():
    """The benchmark/4 file is read as benchmark/5, naming what 0.19 scored with: its hash is another in the new
    format, and its ``benchmark/4`` hash (``sha256_4``) is the one 0.19.2 recorded."""
    from linecaster.evaluation.benchmark import BenchmarkWarning, read_benchmark

    with pytest.warns(BenchmarkWarning, match="read as benchmark/5: its measures pooled micro"):
        bench = read_benchmark(yamlio.read(FROZEN / "benchmark.yaml"))
    recorded = yamlio.read(FROZEN / "scores" / "evidence.yaml")["benchmark"]["sha256"]
    assert (bench.texts, bench.elements.matching, bench.bootstrap.over) == (["full", "body"], "ngram-containment",
                                                                            "items")
    assert {bench.pooling(m) for m in bench.measures} == {"micro"}
    assert bench.sha256_4 == recorded and bench.sha256 != recorded


def _columns(rows: list[dict]) -> dict[str, list]:
    return {k: [r[k] for r in rows] for k in rows[0]}


def test_every_page_measure_is_the_frozen_release_s(scored):
    """The columns of the frozen page measures (``page-measures/2``) read as this release names them: the
    furniture-neutral comparison as the scored text ``furniture-neutral`` (``cer_neutral_alnum`` is
    ``cer_furniture-neutral_alnum``)."""
    from linecaster.evaluation.report import page_measures, read_measures

    new = page_measures(scored, "frozen", lanes=("alnum", "diplomatic"))["columns"]
    rows, meta = read_measures(FROZEN / "page-measures.parquet")
    assert meta["upgraded_from"] == "linecaster.page-measures/2"
    assert new == _columns(rows)
    assert "cer_furniture-neutral_alnum.numerator" in new and not any("_neutral_" in k for k in new)


def test_the_frozen_release_s_evidence_is_read_and_comparable(scored):
    from linecaster.evaluation.evidence_format import read_evidence

    old = read_evidence(yamlio.read(FROZEN / "scores" / "evidence.yaml"))
    new = read_evidence(yamlio.read(scored / "evidence.yaml"))
    assert (old.schema_, old.upgraded_from, new.schema_) == ("linecaster.evidence/5", "linecaster.evidence/4",
                                                             "linecaster.evidence/5")
    assert [t.id for t in old.scoring.texts] == ["full", "body"] == [t.id for t in new.scoring.texts]
    assert old.scoring.elements.matching == new.scoring.elements.matching
    assert old.scoring.aggregation == new.scoring.aggregation
    assert old.comparable(new) and new.comparable(old)
    # what the 0.20 record names beyond 0.19's is compared: another pooling is scored otherwise
    other = yamlio.read(scored / "evidence.yaml")
    other["scoring"]["measures"][0]["pooling"] = "macro"
    assert not old.comparable(read_evidence(other))
    assert {k: m.model_dump() for k, m in old.metrics.items()} == {k: m.model_dump() for k, m in new.metrics.items()}


def test_page_measures_of_0_19_made_with_other_furniture_settings_are_refused(tmp_path):
    """A page-measures/2 table whose furniture-neutral comparison was made with other settings than the entry's
    (4 lines, 2/3) is no table of the scored text furniture-neutral: refused, naming its settings."""
    import json

    import pyarrow.parquet as pq

    from linecaster.evaluation.report import read_measures

    table = pq.read_table(FROZEN / "page-measures.parquet")
    meta = json.loads(table.schema.metadata[b"linecaster.page-measures"])
    assert (meta["furniture"]["lines"], meta["furniture"]["share"]) == (4, "2/3")
    for lines, share in ((3, "2/3"), (4, "1/2")):
        other = {**meta, "furniture": {**meta["furniture"], "lines": lines, "share": share}}
        path = tmp_path / f"{lines}-{share.replace('/', '-')}.parquet"
        pq.write_table(table.replace_schema_metadata({b"linecaster.page-measures": json.dumps(other)}), path)
        with pytest.raises(ValueError, match=f"made with lines {lines} and share '{share}'.*no entry names"):
            read_measures(path)
    assert any("furniture-neutral" in k for k in read_measures(FROZEN / "page-measures.parquet")[0][0])
