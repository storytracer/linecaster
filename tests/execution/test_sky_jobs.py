"""SkyPilot managed jobs (``--on sky-jobs``, ``linecaster.execution.sky``) without SkyPilot: the task a job is, the
window of machines, restarts, the ledger and the cap, the stop, all against a fake of ``sky.client``."""
import json

import pytest

from linecaster.execution import sky
from linecaster.execution.jobs import Dependencies


class FakeSky:
    """SkyPilot's API server as ``sky.client`` sees it: jobs launched, their statuses moved by ``script``."""

    def __init__(self, script=None, fail_queue=0):
        self.jobs: dict[int, dict] = {}
        self.launched: list[dict] = []
        self.cancelled: list[int] = []
        self.script = script or {}        # job index -> list of statuses, one per poll
        self.fail_queue = fail_queue
        self.secrets: list[dict] = []

    def __call__(self, command, args=None, secrets=None, timeout=900):
        args = args or {}
        if command == "health":
            return {"ok": True}
        if command == "launch":
            job_id = len(self.jobs) + 1
            index = int(args["task"]["envs"][sky.ARRAY_INDEX_ENV_VAR])
            attempt = sum(1 for j in self.jobs.values() if j["index"] == index)
            statuses = list(self.script.get((index, attempt), self.script.get(index, ["RUNNING", "SUCCEEDED"])))
            self.jobs[job_id] = {"job_id": job_id, "job_name": args["name"], "index": index, "statuses": statuses,
                                 "submitted_at": 1000.0, "status": "PENDING"}
            self.launched.append(args["task"])
            self.secrets.append(dict(secrets or {}))
            return {"job_ids": [job_id]}
        if command == "queue":
            if self.fail_queue:
                self.fail_queue -= 1
                raise sky.SkyError("the API server is restarting")
            out = []
            for job in self.jobs.values():
                if args.get("job_ids") and job["job_id"] not in args["job_ids"]:
                    continue
                if args.get("name_match") and not job["job_name"].startswith(args["name_match"]):
                    continue
                if job["job_id"] in self.cancelled:
                    job["status"] = "CANCELLED"
                elif job["statuses"]:
                    job["status"] = job["statuses"].pop(0)
                rec = {k: job[k] for k in ("job_id", "job_name", "status", "submitted_at")}
                if job["status"] in sky.TERMINAL:
                    rec["end_at"] = 1000.0 + 1800          # half an hour each
                out.append(rec)
            return {"jobs": out}
        if command == "cancel":
            self.cancelled += args["job_ids"]
            return {"cancelled": args["job_ids"]}
        raise AssertionError(command)


@pytest.fixture
def fake(monkeypatch):
    def make(**kw):
        f = FakeSky(**kw)
        monkeypatch.setattr(sky, "client", f)
        monkeypatch.setattr(sky.time, "sleep", lambda s: None)
        monkeypatch.setattr(sky.time, "time", lambda: 1000.0 + 1800)
        return f
    return make


def executor(tmp_path, tasks=4, per_job=1, **kw):
    import fsspec

    from datatrove.io import DataFolder

    fs = fsspec.filesystem("memory")
    logs = DataFolder(f"/sky-tests/{tmp_path.name}", fs=fs)
    o = dict(infra="vast", accelerators=["A100-80GB", "A100"], machines=2, disk_gb=150, max_hourly=2.0,
             max_dollars=100.0, out=f"s3://bucket.test/runs/{tmp_path.name}", poll_interval=0)
    o.update(kw)
    ex = sky.SkyJobsExecutor.__new__(sky.SkyJobsExecutor)
    # the Jobs executor refuses a local logging folder: build it on memory:// as object storage stands in
    from datatrove.executor.jobs import JobsPipelineExecutor

    JobsPipelineExecutor.__init__(ex, [lambda data, rank, world: data], tasks=tasks, workers=o["machines"],
                                  logging_dir=("memory://" + logs.path), tasks_per_job=per_job,
                                  dependencies=["datatrove[io]"], timeout="2h", max_retries=1, poll_interval=0)
    ex.pinned = None
    ex.infra, ex.accelerators, ex.machines, ex.disk_gb = o["infra"], o["accelerators"], o["machines"], o["disk_gb"]
    ex.max_hourly, ex.max_dollars, ex.max_restarts_on_errors = o["max_hourly"], o["max_dollars"], 1
    ex.sky_config, ex.out = {"vast": {"datacenter_only": True}}, o["out"]
    ex.prefix = sky.run_prefix(o["out"])
    ex._jobs = {}
    return ex


def test_a_job_is_one_task_range_on_one_gpu_in_the_runs_image_with_a_time_limit(tmp_path):
    ex = executor(tmp_path)
    ex.image = "vllm/vllm-openai:v0.0.0"
    ex.env = {"LINECASTER_RUN": "r1"}
    task = ex.task_config(3, "s3://bucket.test/runs/r1/logs/executor.pik")
    r = task["resources"]
    assert task["name"] == f"{ex.prefix}-00003" and task["envs"][sky.ARRAY_INDEX_ENV_VAR] == "3"
    assert r["infra"] == "vast" and r["use_spot"] is False and r["disk_size"] == 150
    assert r["image_id"] == "docker:vllm/vllm-openai:v0.0.0"
    assert r["ordered"] == [{"accelerators": "A100-80GB:1"}, {"accelerators": "A100:1"}]
    assert r["job_recovery"] == {"strategy": "EAGER_NEXT_REGION", "max_restarts_on_errors": 1}
    assert task["config"] == {"vast": {"datacenter_only": True}}
    run = task["run"]
    assert "timeout --signal=TERM --kill-after=120 7200" in run and "launch_pickled_pipeline.py" in run
    assert "s3://bucket.test/runs/r1/logs/executor.pik" in run and '"datatrove[io]"' in run
    assert "HF_TOKEN" not in json.dumps(task)                   # the token goes as a secret, never in the task
    one = executor(tmp_path, accelerators=["L40S"])
    one.image, one.env = None, {}
    assert one.task_config(0, "x")["resources"]["accelerators"] == "L40S:1"
    assert one.task_config(0, "x")["resources"]["image_id"] == f"docker:{sky.DEFAULT_IMAGE}"


def test_the_window_restarts_a_failed_job_once_and_keeps_a_ledger(tmp_path, fake):
    f = fake(script={(1, 0): ["RUNNING", "FAILED"], (1, 1): ["RUNNING", "SUCCEEDED"],
                     (2, 0): ["FAILED"], (2, 1): ["FAILED_SETUP"]})
    ex = executor(tmp_path, tasks=4)
    failed = ex._launch_and_wait(4, "memory://x/executor.pik", 2, "hf_token")
    assert failed == [2]                                         # failed twice: not started a third time
    assert all(s == {"HF_TOKEN": "hf_token"} for s in f.secrets)
    assert sorted(int(t["envs"][sky.ARRAY_INDEX_ENV_VAR]) for t in f.launched) == [0, 1, 1, 2, 2, 3]
    rows = [json.loads(x) for x in ex.logging_dir.open(sky.LEDGER).read().splitlines()]
    assert len(rows) == 6 and {r["status"] for r in rows} == {"SUCCEEDED", "FAILED", "FAILED_SETUP"}
    assert all(r["cost_bound"] == 1.0 for r in rows)             # half an hour at 2 dollars an hour each
    assert json.loads(ex.logging_dir.open(sky.JOBS_FILE).read())["prefix"] == ex.prefix


def test_no_job_starts_that_could_pass_the_cap(tmp_path, fake):
    f = fake()
    ex = executor(tmp_path, tasks=4, max_dollars=5.0, machines=1)   # a job may take 2 h at 2 dollars: 4 dollars
    failed = ex._launch_and_wait(4, "memory://x/executor.pik", 1, "t")
    # the first job's half hour (1 dollar) leaves room for one more (1 + 4); after two (2 dollars) none is left
    assert len(f.launched) == 2 and failed == [2, 3]


def test_the_cap_reached_cancels_every_running_job(tmp_path, fake, monkeypatch):
    f = fake(script={0: ["RUNNING"] * 50, 1: ["RUNNING"] * 50})
    ex = executor(tmp_path, tasks=3, max_dollars=8.0, max_hourly=2.0)
    ex.timeout = "1h"                                            # two jobs of at most 2 dollars each fit
    monkeypatch.setattr(sky.time, "time", lambda: 1000.0 + 3 * 3600)    # ... then run three hours: 12 dollars
    failed = ex._launch_and_wait(3, "memory://x/executor.pik", 2, "t")
    assert set(f.cancelled) == {1, 2} and sorted(failed) == [0, 1, 2] and len(f.launched) == 2


def test_a_poll_that_fails_is_tried_again(tmp_path, fake):
    f = fake(fail_queue=2)
    ex = executor(tmp_path, tasks=2)
    assert ex._launch_and_wait(2, "memory://x/executor.pik", 2, "t") == []
    assert len(f.launched) == 2


def test_stop_cancels_the_runs_jobs_and_waits_until_none_is_active(tmp_path, fake):
    f = fake(script={0: ["RUNNING"] * 50, 1: ["RUNNING"] * 50})
    out = f"s3://bucket.test/runs/{tmp_path.name}"
    prefix = sky.run_prefix(out)
    for i in range(2):
        f("launch", {"task": {"envs": {sky.ARRAY_INDEX_ENV_VAR: str(i)}}, "name": f"{prefix}-{i:05d}"})
    f("launch", {"task": {"envs": {sky.ARRAY_INDEX_ENV_VAR: "0"}}, "name": "lc-other-00000"})
    assert sky.stop(out, wait_s=60) == 0
    assert sorted(f.cancelled) == [1, 2]                         # not the other run's job


def test_the_plan_counts_jobs_hours_and_dollars():
    p = sky.plan(tasks=10, tasks_per_job=4, machines=2, pages_per_task=[100] * 10, seconds_per_page=0.36,
                 start_s=120, max_hourly=1.5, machine_start_s=0)
    assert p["jobs"] == 3 and p["task_ranges"] == [[0, 3], [4, 7], [8, 9]] and p["machines_at_once"] == 2
    assert p["pages"] == 1000 and p["machine_hours"] == pytest.approx((1000 * 0.36 + 10 * 120) / 3600, abs=0.01)
    assert p["dollars_at_most"] == pytest.approx(p["machine_hours"] * 1.5, abs=0.02)


def test_job_command_runs_the_launcher_with_the_pins():
    deps = Dependencies(["linecaster @ https://example.org/linecaster.tar.gz"], ["pillow==1.0"], [])
    cmd = sky.job_command("hf://buckets/example/run/logs/executor.pik", deps, "3.12", 3600)
    assert 'requires-python = "==3.12.*"' in cmd and "constraint-dependencies" in cmd and '"pillow==1.0"' in cmd
    assert cmd.rstrip().endswith("launch_pickled_pipeline.py hf://buckets/example/run/logs/executor.pik")
    assert sky.seconds("3h") == 10800 and sky.seconds("90m") == 5400 and sky.seconds(45) == 45


def test_a_cancelled_job_is_not_started_again_and_stops_the_run(tmp_path, fake):
    f = fake(script={0: ["RUNNING", "CANCELLED"], 1: ["RUNNING"] * 3 + ["CANCELLED"]})
    ex = executor(tmp_path, tasks=4, machines=2)
    failed = ex._launch_and_wait(4, "memory://x/executor.pik", 2, "t")
    assert len(f.launched) == 2                                  # neither the cancelled ones nor the pending ones
    assert sorted(failed) == [0, 1, 2, 3]


def test_status_counts_each_ledger_once(tmp_path, fake):
    fake()
    out = tmp_path / "run"
    (out / "logs" / "stage-2").mkdir(parents=True)
    row = {"job_id": "1", "index": 0, "status": "SUCCEEDED", "cost_bound": 0.5}
    (out / "logs" / sky.LEDGER).write_text(json.dumps(row) + "\n")
    (out / "logs" / "stage-2" / sky.LEDGER).write_text(json.dumps(row | {"job_id": "2"}) + "\n")
    shown = sky.status(str(out))
    assert shown["jobs"] == 2 and shown["dollars_at_most"] == 1.0 and shown["active"] == []


def test_a_remote_run_refuses_a_local_paths_file(tmp_path):
    from linecaster.execution import run

    ap = run.parser(None)
    argv = ["s3://bucket.test/images", "s3://bucket.test/runs/r1", "--paths-file", str(tmp_path / "pages.txt"),
            "--on", "sky-jobs", "--gpu", "A100", "--max-hourly", "1", "--max-dollars", "5"]
    with pytest.raises(SystemExit):
        run.check(ap, ap.parse_args(argv))
    run.check(ap, ap.parse_args(argv + ["--dry-run"]))           # a dry run counts its pages here
