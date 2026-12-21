"""A page slot's export in shards, by the tasks that scored the pages (``linecaster.evaluation.outside``): a suite run
once per shard gives the rows it gives once on the whole export, in the pages' order."""
from __future__ import annotations

import json
import threading
import warnings
from pathlib import Path

import pytest

from linecaster.evaluation import outside
from linecaster.evaluation.api import PageExport

FROZEN = Path(__file__).parent / "frozen" / "0.19.2"


class _Lengths:
    """A fake scorer of the page slot, reading the export ``texts``: per page the lengths of its texts, and the
    export's page count (what a suite that depended on its other pages would show)."""

    slot = "page"

    def __init__(self, timeouts: dict[str, int] | None = None):
        self.calls, self.lock, self.running, self.most = [], threading.Lock(), 0, 0
        self.timeouts = timeouts or {}

    def score(self, export: PageExport) -> list[dict]:
        import time

        import pyarrow.parquet as pq

        with self.lock:
            self.calls.append(Path(export.folder).name)
            self.running += 1
            self.most = max(self.most, self.running)
        time.sleep(0.02)
        rows = pq.read_table(Path(export.folder) / "texts.parquet").to_pylist()
        assert [r["page_id"] for r in rows] == list(export.pages)
        with self.lock:
            self.running -= 1
        first = self.timeouts.get(Path(export.folder).name, 0)
        return [{"page_id": r["page_id"], "full": len(r["full"]), "output": len(r["output"]),
                 "page_timeouts": first if k == 0 else 0}
                for k, r in enumerate(reversed(rows))]   # in any order: the rows are put in the pages' order


def _export(tmp_path: Path, shards=None) -> Path:
    import warnings

    from linecaster.catalog import yamlio
    from linecaster.data.policy import DEFAULT_POLICY
    from linecaster.evaluation.benchmark import read_benchmark
    from linecaster.evaluation.run import read_records

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        bench = read_benchmark(yamlio.read(FROZEN / "benchmark.yaml"))
    truths = {r["id"]: r for r in read_records(FROZEN / "gt")}
    run = {r["id"]: r for r in read_records(FROZEN / "run" / "pages")}
    return outside.write_export("texts", tmp_path / "prepared", truths, {p: run.get(p) for p in truths}, bench,
                                "ocr_new", DEFAULT_POLICY, shards)


def test_pages_are_sharded_by_the_task_that_scored_them():
    pages = [{"page_id": "a", "task": 1}, {"page_id": "b", "task": 0}, {"page_id": "c", "task": 1},
             {"page_id": "d"}]
    assert outside.shards_of(pages, ["a", "b", "c", "d"]) == {"task-00000": ["b"], "task-00001": ["a", "c"],
                                                              "lacking": ["d"]}
    assert outside.shards_of([{"page_id": "a"}, {"page_id": "b"}], ["b", "a"]) == {"lacking": ["b", "a"]}


def test_a_suite_run_once_per_shard_gives_the_rows_of_one_run(tmp_path):
    from linecaster.evaluation.run import read_records

    ids = [r["id"] for r in read_records(FROZEN / "gt")]
    whole = _export(tmp_path / "whole")
    one = _Lengths()
    rows = outside._page_rows(one, "lengths", whole, tmp_path / "whole.work")
    assert one.calls == ["texts"] and [r["page_id"] for r in rows] == ids
    shards = {"task-00000": ids[::2], "task-00001": ids[1::2]}
    sharded = _export(tmp_path / "sharded", shards)
    assert json.loads((sharded / "shards.json").read_text()) == [{"folder": k, "pages": v} for k, v in shards.items()]
    assert all((sharded / k / "texts.parquet").exists() and (sharded / k / "pages.json").exists() for k in shards)
    several = _Lengths()
    got = outside._page_rows(several, "lengths", sharded, tmp_path / "sharded.work")
    assert several.calls == list(shards) and several.most == 1 and got == rows     # one shard at a time
    record = json.loads((tmp_path / "sharded.work" / "shards.json").read_text())
    assert [(r["folder"], r["pages"], r["rows"], r["timeouts"]) for r in record] == [
        (k, len(v), len(v), {"page_timeouts": 0}) for k, v in shards.items()]


def test_an_export_written_again_with_fewer_tasks_keeps_nothing_of_the_earlier_one(tmp_path):
    from linecaster.evaluation.run import read_records

    ids = [r["id"] for r in read_records(FROZEN / "gt")]
    folder = _export(tmp_path, {"task-00000": ids[::2], "task-00001": ids[1::2]})
    assert (folder / "shards.json").exists()
    again = _export(tmp_path)                                    # the same scores folder, scored by one task
    assert again == folder and not (folder / "shards.json").exists()
    assert sorted(p.name for p in folder.iterdir()) == ["pages.json", "texts.parquet"]
    rows = outside._page_rows(_Lengths(), "lengths", folder, tmp_path / "work")
    assert [r["page_id"] for r in rows] == ids


def test_a_timeout_is_warned_of_naming_its_shard_and_count(tmp_path):
    """A suite's timeout (a TEDS that took too long scores its table 0) changes its numbers: every one is warned
    of, by shard; none, no warning."""
    from linecaster.evaluation.run import read_records

    ids = [r["id"] for r in read_records(FROZEN / "gt")]
    sharded = _export(tmp_path, {"task-00000": ids[::2], "task-00001": ids[1::2]})
    outside._page_rows(_Lengths(), "lengths", sharded, tmp_path / "quiet.work")
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert outside.timeouts_warned("lengths", tmp_path / "quiet.work") == 0
    outside._page_rows(_Lengths({"task-00001": 3}), "lengths", sharded, tmp_path / "work")
    with pytest.warns(outside.ScorerTimeoutWarning, match=r"scorer lengths: 3 PAGE timeouts \(page_timeouts\) in "
                                                          r"shard task-00001 \(\d+ pages\)"):
        assert outside.timeouts_warned("lengths", tmp_path / "work") == 3
    whole = _export(tmp_path / "whole")
    outside._page_rows(_Lengths({"texts": 1}), "lengths", whole, tmp_path / "whole.work")
    with pytest.warns(outside.ScorerTimeoutWarning, match="1 PAGE timeouts .* in the export"):
        outside.timeouts_warned("lengths", tmp_path / "whole.work")
