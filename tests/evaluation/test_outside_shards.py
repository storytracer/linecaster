"""A page slot's export in shards, by the tasks that scored the pages (``linecaster.evaluation.outside``): a suite run
once per shard gives the rows it gives once on the whole export, in the pages' order."""
from __future__ import annotations

import json
import threading
from pathlib import Path

from linecaster.evaluation import outside
from linecaster.evaluation.api import PageExport

FROZEN = Path(__file__).parent / "frozen" / "0.19.2"


class _Lengths:
    """A fake scorer of the page slot, reading the export ``texts``: per page the lengths of its texts, and the
    export's page count (what a suite that depended on its other pages would show)."""

    slot = "page"

    def __init__(self):
        self.calls, self.lock = [], threading.Lock()

    def score(self, export: PageExport) -> list[dict]:
        import pyarrow.parquet as pq

        with self.lock:
            self.calls.append(Path(export.folder).name)
        rows = pq.read_table(Path(export.folder) / "texts.parquet").to_pylist()
        assert [r["page_id"] for r in rows] == list(export.pages)
        return [{"page_id": r["page_id"], "full": len(r["full"]), "output": len(r["output"]), "page_timeouts": 0}
                for r in reversed(rows)]                  # in any order: the rows are put in the pages' order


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
    got = outside._page_rows(several, "lengths", sharded, tmp_path / "sharded.work", workers=2)
    assert sorted(several.calls) == sorted(shards) and got == rows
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
