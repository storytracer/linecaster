"""A task range of a run (``--local-tasks N --local-rank-offset K``, datatrove's ``local_tasks`` and
``local_rank_offset``): several machines each run some of a run's tasks into the same OUT. Each task range counts only its
own tasks on the console, keeps its own ``stats-<tag>.json``, ``executor-<tag>.json`` and run record
(``run-<created>-<tag>.yaml``), and the run's ``stats.json`` is written once every task is done."""
import argparse
import json

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from linecaster.execution import options, run
from linecaster.testing import sample_png


def page_table(tmp_path, n):
    (tmp_path / "data").mkdir()
    png = sample_png()
    pq.write_table(pa.table({"book": ["b"] * n, "page": list(range(1, n + 1)), "image": [png] * n}),
                   tmp_path / "data" / "part-0.parquet", row_group_size=2)
    return str(tmp_path / "data")


def executor(tmp_path, reader, out, offset, local):
    from linecaster.components.writers.records import PageJsonlWriter
    from linecaster.execution.builder import build
    from linecaster.execution.console import Progress
    from linecaster.execution.local import LocalExecutor

    plan = build([reader, PageJsonlWriter(str(out / "pages"), output_filename="${rank}.jsonl.gz")],
                 tasks=4, run_folder=str(out), observers=[Progress()])
    return LocalExecutor(plan.stages[0].pipeline, tasks=4, workers=1, local_tasks=local, local_rank_offset=offset,
                         logging_dir=str(out / "logs"), out=str(out), reader=reader, title="harvest")


def test_two_task_ranges_run_their_own_tasks_and_keep_their_own_files(tmp_path, capsys):
    from linecaster.components.readers.images import ImageParquetReader

    out = tmp_path / "out"
    reader = ImageParquetReader(page_table(tmp_path, 8), item_key="book", sequence_key="page")
    executor(tmp_path, reader, out, 0, 2).run()
    err = capsys.readouterr().err
    assert "4 pages in 2 tasks, 1 worker (tasks 1 to 2 of 4)" in err and "2/2 tasks" in err
    logs = out / "logs"
    assert sorted(p.name for p in (logs / "completions").iterdir()) == ["00000", "00001"]
    assert (logs / "stats-tasks-00000-00001.json").exists() and (logs / "executor-tasks-00000-00001.json").exists()
    assert not (logs / "stats.json").exists()                  # half the run: no stats of the whole yet

    executor(tmp_path, reader, out, 2, 2).run()
    err = capsys.readouterr().err
    assert "4 pages in 2 tasks, 1 worker (tasks 3 to 4 of 4)" in err
    assert "every task of the run is done" in err
    assert (logs / "stats-tasks-00002-00003.json").exists()
    whole = json.loads((logs / "stats.json").read_text())
    assert next(s for s in whole if "pages" in (s.get("stats") or {}))["stats"]["pages"]["total"] == 8
    pages = sorted(p.name for p in (out / "pages").iterdir())
    assert pages == ["00000.jsonl.gz", "00001.jsonl.gz", "00002.jsonl.gz", "00003.jsonl.gz"]

    executor(tmp_path, reader, out, 2, 2).run()               # again: nothing left to do in this task range
    assert "2 done before (4 pages)" in capsys.readouterr().err


def test_a_task_range_counts_its_tasks_from_one():
    from linecaster.execution.console import Console

    c = Console("transcribe", tasks=2, total=28, live=False, offset=2)
    c.start_task(2)
    assert "task 1/2" in c.status()


def test_a_task_range_folder_survives_pickling(tmp_path):
    import pickle

    import dill
    from datatrove.io import get_datafolder

    from linecaster.execution.local import TaskRangeFolder

    f = get_datafolder(str(tmp_path))
    s = TaskRangeFolder(f.path, fs=f.fs, tag="tasks-00004-00007")
    for copy in (pickle.loads(pickle.dumps(s)), dill.loads(dill.dumps(s))):
        with copy.open("stats.json", "w") as x:
            x.write("{}")
        assert copy.tag == "tasks-00004-00007"
    assert [p.name for p in tmp_path.iterdir()] == ["stats-tasks-00004-00007.json"]


def ns(**kw):
    base = dict(on="local", tasks=8, local_tasks=None, local_rank_offset=0)
    return argparse.Namespace(**{**base, **kw})


@pytest.mark.parametrize("kw, problem", [
    (dict(local_tasks=4), None),
    (dict(local_tasks=4, local_rank_offset=4), None),
    (dict(local_tasks=4, local_rank_offset=5), "goes beyond the run"),
    (dict(local_tasks=4, tasks=None), "needs --tasks"),
    (dict(local_rank_offset=2), "needs --local-tasks"),
    (dict(local_tasks=2, on="ray"), "for --on local"),
    (dict(local_tasks=0), "at least 1"),
])
def test_task_range_problems(kw, problem):
    found = options.task_range_problem(ns(**kw))
    assert (found is None) if problem is None else (problem in found)


def test_range_tags_and_records(tmp_path):
    from linecaster.execution import provenance

    assert options.range_tag(ns(local_tasks=4, local_rank_offset=4)) == "tasks-00004-00007"
    assert options.range_tag(ns(local_tasks=8)) is None and options.range_tag(ns()) is None
    rec = provenance.run_record({"on": "local", "tasks": 8}, None, created=__import__("datetime").datetime(
        2026, 11, 3, 12, 0, tzinfo=__import__("datetime").timezone.utc))
    out = str(tmp_path / "out")
    assert run.previous_record(out) is None
    # two task ranges started at once: each its own record, and neither is run.yaml
    assert run.write_record(out, rec, "tasks-00000-00003") == "run-20261103T120000Z-tasks-00000-00003.yaml"
    assert run.write_record(out, rec, "tasks-00004-00007") == "run-20261103T120000Z-tasks-00004-00007.yaml"
    assert run.previous_record(out)["tasks"] == 8                # a resume compares with a task range's record
    assert run.resume_problems(out, {**rec, "tasks": 4}) and not run.resume_problems(out, rec)
