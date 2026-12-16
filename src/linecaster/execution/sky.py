"""SkyPilot managed jobs for linecaster pipelines (``--on sky-jobs``), on datatrove's Jobs executor.

``SkyJobsExecutor`` has the shape of ``linecaster.execution.jobs.JobsExecutor`` (datatrove's
``JobsPipelineExecutor``): the launch pickles the executor into the logging folder (which has to be object storage,
``hf://`` or ``s3://``), writes ``ranks_to_run.json`` and starts one job per ``tasks_per_job`` tasks (a task range); each
job runs datatrove's ``launch_pickled_pipeline`` with its array index, which runs its tasks one after the other, each
task starting its own servers. The jobs are SkyPilot *managed jobs*: each one rents a single-GPU machine on
``infra`` (a SkyPilot infrastructure: ``vast``, ``runpod``, ``aws``, ``k8s``, ...) in the run's image, runs the
task range and gives the machine back. SkyPilot's jobs controller replaces a machine that disappears (its recovery);
datatrove's completion markers make the replacement skip the task range's finished tasks.

The process that launches stays and keeps the window: at most ``machines`` jobs at once, a job that ends failed
started again at most ``max_retries`` times (SkyPilot itself restarts a job that failed for a reason of its own at
most ``max_restarts_on_errors`` times; a machine that disappears is no such reason). It keeps a ledger
(``logs/sky-ledger.jsonl``: every job's status, machine, start and end, and its cost bound) and a cap:
``max_hourly`` is the most a machine may cost an hour (the offers' limit, which the infrastructure's own settings
enforce, ``sky_config``), so a job's cost is at most its time since it was submitted times ``max_hourly``. No job
starts when the bounds of the jobs so far, the time limits of the running ones and the new one's time limit would
pass ``max_dollars``; when the bounds of the time already spent reach it, every job of the run is cancelled.

A job's command runs the task range under ``timeout`` (the job's time limit), so a hung task ends the job and SkyPilot
gives its machine back. ``stop(out)`` (``linecaster sky-jobs stop OUT``) cancels every job of the run and waits until
SkyPilot reports none of them running. Jobs are named after the run folder (``lc-<hash of OUT>-<index>``), so a
second launch into the same OUT while jobs of the first are active is refused.

SkyPilot is not one of linecaster's dependencies: it is installed as a tool of its own on the launching machine
(``uv tool install "skypilot[vast]"``), whose API server runs the jobs controller, and linecaster calls it through
``linecaster.execution.sky_client``, run by SkyPilot's Python (its pins would move packages the pipelines need,
huggingface-hub and fsspec among them). The jobs' machines install what ``linecaster.execution.jobs.dependencies``
lists, as Hugging Face Jobs do, and SkyPilot's own runtime.
"""
from __future__ import annotations

import hashlib
import json
import math
import shlex
import time
from collections import deque
from datetime import datetime, timezone

from loguru import logger

from linecaster.execution.jobs import LAUNCHER, Dependencies, JobsExecutor

#: SkyPilot's managed-job statuses that end a job, and the one that ends it well
TERMINAL = frozenset({"SUCCEEDED", "FAILED", "FAILED_SETUP", "FAILED_PRECHECKS", "FAILED_NO_RESOURCE",
                      "FAILED_CONTROLLER", "CANCELLED"})
SUCCESS = "SUCCEEDED"
#: the ledger, in the logging folder
LEDGER = "sky-ledger.jsonl"
#: the jobs of the run (index -> job id), in the logging folder, for ``stop``
JOBS_FILE = "sky-jobs.json"
ARRAY_INDEX_ENV_VAR = "DATATROVE_JOB_ARRAY_INDEX"


def run_prefix(out: str) -> str:
    """The name every job of the run folder ``out`` starts with."""
    return "lc-" + hashlib.sha256(out.rstrip("/").encode()).hexdigest()[:10]


def seconds(timeout) -> int:
    """A time limit (``3h``, ``90m``, ``45s``, a number of seconds) in seconds."""
    if isinstance(timeout, (int, float)):
        return int(timeout)
    text = str(timeout).strip().lower()
    unit = {"h": 3600, "m": 60, "s": 1, "d": 86400}.get(text[-1:])
    return int(float(text[:-1]) * unit) if unit else int(float(text))


def _status(value) -> str:
    """A managed job's status as its name (the SDK gives an enum or a string)."""
    return str(getattr(value, "value", value) or "UNKNOWN").upper()


def job_command(pik_path: str, dependencies: Dependencies, python: str, limit_s: int) -> str:
    """The shell command a job runs on its machine: the image's environment (Vast and other container clouds keep it
    in ``/etc/environment`` for login shells), uv (the image's, else SkyPilot's), the launcher as a uv script with
    the dependencies, run under ``timeout``."""
    script = dependencies.script(LAUNCHER, python=f"=={python}.*")
    return "\n".join([
        "set -o pipefail",
        'if [ -r /etc/environment ]; then while IFS= read -r l; do l="${l#export }"; case "$l" in '
        '[A-Za-z_]*=*) export "$l" 2>/dev/null;; esac; done < /etc/environment; fi',          # KEY=VALUE or export KEY=VALUE
        'UV="$(command -v uv || echo "$HOME/.local/bin/uv")"',
        'mkdir -p "$HOME/linecaster-job" && cd "$HOME/linecaster-job"',
        "cat > launch_pickled_pipeline.py <<'LINECASTER_LAUNCHER'",
        script.rstrip("\n"),
        "LINECASTER_LAUNCHER",
        f'exec timeout --signal=TERM --kill-after=120 {limit_s} "$UV" run --python {python} '
        f"launch_pickled_pipeline.py {shlex.quote(pik_path)}",
    ])


class SkyJobsExecutor(JobsExecutor):
    """``JobsExecutor`` whose jobs are SkyPilot managed jobs (see the module docstring).

    Args (besides datatrove's ``JobsPipelineExecutor``'s ``pipeline``, ``tasks``, ``logging_dir``, ``image``,
    ``dependencies``, ``timeout``, ``tasks_per_job``, ``env``, ``job_name``, ``python``):
        infra: SkyPilot's infrastructure (``vast``, ``aws``, ``k8s``, ...).
        accelerators: GPU types in order of preference (SkyPilot's names: ``A100-80GB``, ``A100``, ``L40S``), one GPU
            each; the first one that has a machine is taken.
        machines: jobs (machines) at once.
        disk_gb: the machine's disk.
        max_hourly: the most dollars an hour a machine may cost (the bound of the ledger; ``sky_config`` makes the
            infrastructure keep to it).
        max_dollars: the cap of the run (see the module docstring).
        max_restarts_on_errors: SkyPilot's restarts of a job that failed for a reason of its own.
        max_retries: this process's new starts of a job that ended failed.
        sky_config: SkyPilot config overrides for the jobs (the task's ``config:``, e.g. ``vast.datacenter_only``).
        out: the run folder (the jobs' names).
    """

    def __init__(self, *args, infra: str = "vast", accelerators: list[str] | None = None, machines: int = 1,
                 disk_gb: int = 200, max_hourly: float | None = None, max_dollars: float | None = None,
                 max_restarts_on_errors: int = 1, max_retries: int = 1, sky_config: dict | None = None,
                 out: str = "", poll_interval: int = 30, **kwargs):
        super().__init__(*args, workers=machines, max_retries=max_retries, poll_interval=poll_interval, **kwargs)
        if not accelerators:
            raise ValueError("SkyJobsExecutor needs at least one GPU type (accelerators)")
        if max_hourly is None or max_dollars is None:
            raise ValueError("SkyJobsExecutor needs max_hourly and max_dollars: the ledger's bound and its cap")
        self.infra, self.accelerators, self.machines, self.disk_gb = infra, list(accelerators), machines, disk_gb
        self.max_hourly, self.max_dollars = float(max_hourly), float(max_dollars)
        self.max_restarts_on_errors, self.sky_config, self.out = max_restarts_on_errors, sky_config or {}, out
        self.prefix = run_prefix(out or str(self.logging_dir.path))

    # ---------------------------------------------------------------- what a job is

    def task_config(self, array_index: int, pik_path: str) -> dict:
        """The SkyPilot task (YAML as a dict) of the job for ``array_index``; no secret in it (the Hub token goes
        as a secret, ``launch``)."""
        deps = self.pinned or (self.dependencies if isinstance(self.dependencies, Dependencies)
                               else Dependencies(list(self.dependencies or [])))
        envs = {"HF_HUB_DISABLE_PROGRESS_BARS": "1", "PYTHONUNBUFFERED": "1", **(self.env or {}),
                ARRAY_INDEX_ENV_VAR: str(array_index)}
        resources = {"infra": self.infra, "use_spot": False, "disk_size": self.disk_gb,
                     "job_recovery": {"strategy": "EAGER_NEXT_REGION",
                                      "max_restarts_on_errors": self.max_restarts_on_errors}}
        # no image of the run's own: the one HF Jobs runs it in (uv on Python 3.12), not the infrastructure's default
        resources["image_id"] = f"docker:{self.image or DEFAULT_IMAGE}"
        if len(self.accelerators) == 1:
            resources["accelerators"] = f"{self.accelerators[0]}:1"
        else:                                       # in order of preference: SkyPilot's `ordered`
            resources["ordered"] = [{"accelerators": f"{gpu}:1"} for gpu in self.accelerators]
        config = {"name": f"{self.prefix}-{array_index:05d}", "resources": resources, "envs": envs,
                  "run": job_command(pik_path, deps, self.python, seconds(self.timeout or "3h"))}
        if self.sky_config:
            config["config"] = self.sky_config
        return config

    def _submit_array_index(self, array_index: int, pik_path: str, token: str) -> str:
        config = self.task_config(array_index, pik_path)
        answer = client("launch", {"task": config, "name": config["name"]}, secrets={"HF_TOKEN": token})
        job_id = str(answer["job_ids"][0])
        self._jobs[str(array_index)] = job_id
        self._write_jobs()
        logger.info("job {name} ({index}) is SkyPilot managed job {id}", name=config["name"], index=array_index,
                    id=job_id)
        return job_id

    # ---------------------------------------------------------------- the window, the ledger, the cap

    def launch_job(self):
        self._jobs: dict[str, str] = {}
        if not client("health")["ok"]:
            raise SkyError("SkyPilot's API server does not answer: start it first (sky api start)")
        active = active_jobs(self.prefix)
        if active:
            raise RuntimeError(f"{len(active)} jobs of this run folder are still active (SkyPilot jobs "
                               f"{', '.join(str(j['job_id']) for j in active)}): wait for them, or stop them with "
                               f"linecaster sky-jobs stop {self.out}")
        return super().launch_job()

    def _write_jobs(self) -> None:
        with self.logging_dir.open(JOBS_FILE, "w") as f:
            json.dump({"prefix": self.prefix, "jobs": self._jobs}, f, indent=1)

    def _ledger(self, rows: list[dict]) -> None:
        with self.logging_dir.open(LEDGER, "w") as f:
            for row in rows:
                f.write(json.dumps(row) + "\n")

    def _launch_and_wait(self, nb_jobs: int, pik_path: str, max_concurrent: int, token: str) -> list[int]:
        """The window of datatrove's Jobs executor with SkyPilot's statuses, the ledger and the cap. A poll that
        fails (the API server restarting, a status it does not know) is logged and the next one tries again."""
        pending: deque[int] = deque(range(nb_jobs))
        running: dict[str, int] = {}
        retries: dict[int, int] = {}
        failed: list[int] = []
        seen: dict[str, dict] = {}                  # job id -> its last record, for the ledger
        limit_h = seconds(self.timeout or "3h") / 3600
        stopped = False

        def bounds(now: float) -> tuple[float, float]:
            """(spent so far, spent plus the rest of the running jobs' time limits), as bounds in dollars."""
            spent = reserved = 0.0
            for rec in seen.values():
                start = rec.get("submitted_at") or now
                end = rec.get("end_at") if rec.get("status") in TERMINAL and rec.get("end_at") else now
                hours = max(0.0, end - start) / 3600
                spent += hours * self.max_hourly
                if rec.get("status") not in TERMINAL:
                    reserved += max(0.0, limit_h - hours) * self.max_hourly
            return spent, spent + reserved

        def fill() -> None:
            nonlocal stopped
            while pending and len(running) < max_concurrent and not stopped:
                spent, committed = bounds(time.time())
                if committed + limit_h * self.max_hourly > self.max_dollars:
                    if not running:
                        logger.error("the cap of {cap} dollars leaves no room for another job (bound so far "
                                     "{spent:.2f}); {n} jobs not started", cap=self.max_dollars, spent=spent,
                                     n=len(pending))
                        failed.extend(pending)
                        pending.clear()
                    return
                idx = pending.popleft()
                job_id = self._submit_array_index(idx, pik_path, token)
                running[job_id] = idx
                seen[job_id] = {"job_id": job_id, "index": idx, "status": "PENDING", "submitted_at": time.time()}

        fill()
        while running:
            time.sleep(self.poll_interval)
            try:
                records = {str(r["job_id"]): r for r in queue(list(running))}
            except Exception as e:  # noqa: BLE001 - the next poll tries again
                logger.warning("SkyPilot's job queue could not be read: {error}", error=str(e))
                continue
            now = time.time()
            for job_id in list(running):
                rec = records.get(job_id)
                if rec is None:
                    continue
                status = _status(rec.get("status"))
                seen[job_id].update({k: rec.get(k) for k in ("job_name", "resources", "cluster_resources", "region",
                                                            "recovery_count", "job_duration", "end_at")
                                     if rec.get(k) is not None})
                seen[job_id]["status"] = status
                if rec.get("submitted_at"):
                    seen[job_id]["submitted_at"] = rec["submitted_at"]
                if status not in TERMINAL:
                    continue
                if not seen[job_id].get("end_at"):
                    seen[job_id]["end_at"] = now     # a job cancelled before it ran has no end of its own
                idx = running.pop(job_id)
                if status == SUCCESS:
                    logger.info("job {id} (index {idx}) succeeded", id=job_id, idx=idx)
                elif status == "CANCELLED":                   # by `linecaster sky-jobs stop` or by hand: the run stops
                    if not stopped:
                        logger.error("job {id} (index {idx}) was cancelled: no job of the run is started again or "
                                     "anew", id=job_id, idx=idx)
                    stopped = True
                    failed.append(idx)
                    failed.extend(pending)
                    pending.clear()
                elif retries.get(idx, 0) < self.max_retries and not stopped:
                    retries[idx] = retries.get(idx, 0) + 1
                    logger.warning("job {id} (index {idx}) ended {status}; started again ({n}/{m})", id=job_id,
                                   idx=idx, status=status, n=retries[idx], m=self.max_retries)
                    pending.append(idx)
                else:
                    logger.error("job {id} (index {idx}) ended {status}", id=job_id, idx=idx, status=status)
                    failed.append(idx)
            spent, _ = bounds(now)
            for rec in seen.values():
                end = rec.get("end_at") if rec.get("status") in TERMINAL else now
                rec["cost_bound"] = round(max(0.0, (end or now) - (rec.get("submitted_at") or now)) / 3600
                                          * self.max_hourly, 4)
            self._ledger(sorted(seen.values(), key=lambda r: (r["index"], r["submitted_at"])))
            if spent >= self.max_dollars and not stopped:
                stopped = True
                logger.error("the cap of {cap} dollars is reached (bound {spent:.2f}): every job of the run is "
                             "cancelled", cap=self.max_dollars, spent=spent)
                cancel(list(running))
                failed.extend(pending)
                pending.clear()
            fill()
        spent, _ = bounds(time.time())
        logger.info("{n} jobs, at most {spent:.2f} dollars (ledger: {ledger})", n=len(seen), spent=spent,
                    ledger=self.logging_dir.resolve_paths(LEDGER))
        return failed


# -------------------------------------------------------------------- SkyPilot calls, kept in one place

#: the Python that runs ``sky_client.py``: SkyPilot's own (default: the interpreter of the ``sky`` command)
#: a job's image when the run names none: huggingface_hub's uv image, which HF Jobs runs such a pipeline in
DEFAULT_IMAGE = "ghcr.io/astral-sh/uv:python3.12-bookworm"
SKY_PYTHON_ENV = "LINECASTER_SKY_PYTHON"


class SkyError(RuntimeError):
    """SkyPilot answered with an error, or did not answer."""


def sky_python() -> str:
    """SkyPilot's Python: ``LINECASTER_SKY_PYTHON``, else the interpreter of the ``sky`` command on PATH."""
    import os
    import shutil

    if os.environ.get(SKY_PYTHON_ENV):
        return os.environ[SKY_PYTHON_ENV]
    sky = shutil.which("sky")
    if sky is None:
        raise SkyError("no sky command: install SkyPilot as a tool (uv tool install \"skypilot[vast]\") or set "
                       f"{SKY_PYTHON_ENV} to its Python")
    with open(sky, "rb") as f:
        first = f.readline().decode(errors="replace").strip()
    if first.startswith("#!") and "python" in first:
        return first[2:].strip().split()[0]
    raise SkyError(f"{sky} does not name its Python: set {SKY_PYTHON_ENV}")


def client(command: str, args: dict | None = None, secrets: dict | None = None, timeout: int = 900) -> dict:
    """Runs ``sky_client.py COMMAND`` with SkyPilot's Python and returns its answer (``SkyError`` on an error)."""
    import os
    import subprocess
    from pathlib import Path

    from linecaster.execution.sky_client import MARK, SECRET_PREFIX

    env = {**os.environ, **{SECRET_PREFIX + k: v for k, v in (secrets or {}).items()}}
    env.pop("VIRTUAL_ENV", None)
    r = subprocess.run([sky_python(), "-I", str(Path(__file__).with_name("sky_client.py")), command],
                       input=json.dumps(args or {}), capture_output=True, text=True, env=env, timeout=timeout)
    lines = [line[len(MARK):] for line in r.stdout.splitlines() if line.startswith(MARK)]
    if not lines:
        raise SkyError(f"SkyPilot gave no answer to {command} (exit {r.returncode}): "
                       f"{(r.stderr or r.stdout).strip()[-500:]}")
    answer = json.loads(lines[-1])
    if "error" in answer:
        raise SkyError(f"SkyPilot, {command}: {answer['error']}")
    return answer


def queue(job_ids: list[str] | None = None, name_match: str | None = None) -> list[dict]:
    """SkyPilot's managed-job records, of ``job_ids`` or of names matching ``name_match``."""
    return client("queue", {"job_ids": [int(j) for j in job_ids] if job_ids else None,
                            "name_match": name_match})["jobs"]


def cancel(job_ids: list[str]) -> None:
    if job_ids:
        client("cancel", {"job_ids": [int(j) for j in job_ids]})


def active_jobs(prefix: str) -> list[dict]:
    """The jobs named ``prefix...`` that have not ended (``SkyError`` when SkyPilot does not answer: then nothing
    can be said about them)."""
    records = queue(name_match=prefix)
    return [r for r in records if str(r.get("job_name", "")).startswith(prefix)
            and _status(r.get("status")) not in TERMINAL]


def stop(out: str, wait_s: int = 600) -> int:
    """Cancels every job of the run folder ``out`` and waits until none is active (at most ``wait_s``). Returns the
    number still active (0: none)."""
    prefix = run_prefix(out)
    active = active_jobs(prefix)
    if active:
        logger.info("cancelling {n} jobs of {out}: {ids}", n=len(active), out=out,
                    ids=", ".join(str(r["job_id"]) for r in active))
        cancel([str(r["job_id"]) for r in active])
    deadline = time.time() + wait_s
    while active and time.time() < deadline:
        time.sleep(10)
        active = active_jobs(prefix)
    if active:
        logger.error("{n} jobs of {out} are still active after {s}s: {ids}", n=len(active), out=out, s=wait_s,
                     ids=", ".join(f"{r['job_id']} ({_status(r.get('status'))})" for r in active))
    else:
        logger.info("no job of {out} is active", out=out)
    return len(active)


def status(out: str) -> dict:
    """The run folder ``out``'s jobs: the ledger's sums by status and the bound in dollars (``logs/sky-ledger.jsonl``,
    or ``logs/<stage>/...``), and the jobs SkyPilot still has active."""
    from datatrove.io import get_datafolder

    folder = get_datafolder(out)
    rows = []
    names = set(folder.glob("logs/**/" + LEDGER)) | ({"logs/" + LEDGER} if folder.exists("logs/" + LEDGER) else set())
    for name in sorted(names):                   # fsspec's ** matches no folder on some filesystems, all on others
        with folder.open(name, "r") as f:
            rows += [json.loads(x) for x in f.read().splitlines() if x.strip()]
    by_status: dict[str, int] = {}
    for r in rows:
        by_status[r.get("status", "UNKNOWN")] = by_status.get(r.get("status", "UNKNOWN"), 0) + 1
    try:
        active, problem = active_jobs(run_prefix(out)), None
    except SkyError as e:
        active, problem = [], str(e)
    return {"out": out, **({"skypilot_not_answering": problem} if problem else {}), "jobs": len(rows), "by_status": by_status,
            "dollars_at_most": round(sum(r.get("cost_bound") or 0 for r in rows), 2),
            "active": [{"job_id": r.get("job_id"), "name": r.get("job_name"), "status": _status(r.get("status"))}
                       for r in active]}


def plan(tasks: int, tasks_per_job: int, machines: int, pages_per_task: list[int] | None, seconds_per_page: float | None,
         start_s: float, max_hourly: float, machine_start_s: float = 600) -> dict:
    """The dry run's numbers: jobs, task ranges, and with a speed the hours and the bound in dollars: each job's pages at
    ``seconds_per_page``, ``start_s`` for each task's start-up (its servers) and ``machine_start_s`` for the machine's
    (renting, the image, SkyPilot's runtime)."""
    jobs = math.ceil(tasks / tasks_per_job)
    task_ranges = [[i * tasks_per_job, min(tasks, (i + 1) * tasks_per_job) - 1] for i in range(jobs)]
    out = {"jobs": jobs, "machines_at_once": min(machines, jobs), "tasks_per_job": tasks_per_job, "task_ranges": task_ranges}
    if pages_per_task is not None:
        out["pages"] = sum(pages_per_task)
    if pages_per_task is not None and seconds_per_page:
        hours = [(sum(pages_per_task[a:b + 1]) * seconds_per_page + (b - a + 1) * start_s + machine_start_s) / 3600
                 for a, b in task_ranges]
        out.update({"machine_hours": round(sum(hours), 2), "longest_job_hours": round(max(hours), 2),
                    "wall_hours": round(sum(hours) / min(machines, jobs), 2),
                    "dollars_at_most": round(sum(hours) * max_hourly, 2)})
    return out


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
