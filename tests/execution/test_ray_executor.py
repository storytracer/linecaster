"""RayExecutor and RayGPUExecutor: a run stops at an error that is not the pages' and fails with unfinished tasks;
each GPU task finds its GPU and moves its servers to their own port; a launch checks that a node can run a task, and
a task sizes its thread pools to its CPUs."""
import os
from pathlib import Path

import pytest

from linecaster.backends import Served
from linecaster.components.layout.layout_detector import LayoutDetector
from linecaster.components.servers.serve import EngineServer
from linecaster.errors import PipelineConfigError
from linecaster.execution.ray import GIB, RayExecutor, RayGPUExecutor, assigned_gpu, task_resources, tasks_on_node


@pytest.fixture(autouse=True)
def threads(monkeypatch):
    """The thread limits each task sets, recorded instead of set in this process's environment."""
    seen = []
    monkeypatch.setattr("linecaster.execution.ray.limit_threads", seen.append)
    monkeypatch.setattr("linecaster.execution.ray.available_cpus", lambda: 12)
    return seen


def node(cpus, mem_gib, gpus=0, alive=True):
    """A node as ``ray.nodes()`` lists it."""
    resources = {"CPU": cpus, "memory": mem_gib * GIB, **({"GPU": gpus} if gpus else {})}
    return {"Alive": alive, "Resources": resources}


def test_tasks_on_node():
    need = task_resources(12, 4, 1)                                   # 12 CPUs, 48 GiB, 1 GPU
    assert need == {"CPU": 12, "memory": 48 * GIB, "GPU": 1}
    assert tasks_on_node(node(96, 576, 8)["Resources"], need) == 8
    assert tasks_on_node(node(4, 60, 1)["Resources"], need) == 0     # the CPUs limit
    assert tasks_on_node(node(96, 576)["Resources"], need) == 0      # no GPU
    assert tasks_on_node(node(24, 200)["Resources"], task_resources(12, 4, 0)) == 2   # a CPU task: no GPU needed


def test_a_launch_fails_when_no_node_can_run_a_task(tmp_path):
    """Workers started with 4 CPUs each and the default reservation of 12: Ray would keep every task waiting."""
    ex = RayGPUExecutor([], tasks=64, cpus_per_task=12, mem_per_cpu_gb=4, logging_dir=str(tmp_path))
    nodes = [node(0, 16)] + [node(4, 60, 1) for _ in range(64)] + [node(96, 576, 8, alive=False)]
    with pytest.raises(PipelineConfigError, match=r"a task reserves 12 CPUs, 48 GiB, 1 GPU .* the 65 live nodes "
                                                   r"have at most 4 CPUs, 60 GiB, 1 GPU each"):
        ex.check_cluster(nodes)


def test_a_launch_counts_the_tasks_that_fit_at_once(tmp_path):
    ex = RayGPUExecutor([], tasks=64, cpus_per_task=12, mem_per_cpu_gb=4, logging_dir=str(tmp_path))
    assert ex.check_cluster([node(0, 16)] + [node(12, 72, 1) for _ in range(64)]) == 64
    assert ex.check_cluster([node(96, 576, 8), node(12, 72, 1)]) == 9   # fewer than the run's 64: a warning


def test_the_check_runs_before_the_tasks(tmp_path, monkeypatch):
    import ray

    ex = RayGPUExecutor([], tasks=1, cpus_per_task=12, logging_dir=str(tmp_path))
    monkeypatch.setattr(ray, "is_initialized", lambda: True)
    monkeypatch.setattr(ray, "nodes", lambda: [node(4, 60, 1)])
    launched = []
    monkeypatch.setattr("datatrove.executor.ray.RayPipelineExecutor.run", lambda self: launched.append(self))
    with pytest.raises(PipelineConfigError, match="no Ray node can run a task"):
        ex.run()
    assert launched == []
    unchecked = RayGPUExecutor([], tasks=1, cpus_per_task=12, check_fit=False, logging_dir=str(tmp_path))
    unchecked.mark_rank_as_completed(0)                               # the launch then succeeds
    unchecked.run()
    assert len(launched) == 1                                         # --no-fit-check: launched as before


def test_mem_per_task_gb_reserves_memory_whatever_the_cpus(tmp_path):
    ex = RayExecutor([], tasks=1, cpus_per_task=8, mem_per_task_gb=48, logging_dir=str(tmp_path))
    assert task_resources(ex.cpus_per_task, ex.mem_per_cpu_gb, ex.gpus_per_task)["memory"] == 48 * GIB
    assert RayExecutor([], tasks=1, cpus_per_task=8, mem_per_cpu_gb=4, logging_dir=str(tmp_path)).mem_per_cpu_gb == 4
    with pytest.raises(PipelineConfigError):
        RayExecutor([], tasks=1, mem_per_task_gb=0, logging_dir=str(tmp_path))


def test_the_command_line_passes_the_reservation_on(tmp_path):
    from linecaster.execution import run

    ap = run.parser(None)
    a = ap.parse_args(["in/", str(tmp_path / "out"), "--on", "ray", "--cpus-per-task", "8", "--mem-per-task-gb",
                       "48", "--no-fit-check"])
    assert (a.cpus_per_task, a.mem_per_task_gb, a.fit_check) == (8, 48, False)
    assert ap.parse_args(["in/", "out/"]).fit_check is True


def test_a_task_sizes_its_threads_to_its_cpus(tmp_path, monkeypatch, threads):
    monkeypatch.setattr("datatrove.executor.ray.RayPipelineExecutor._run_for_rank",
                        lambda self, rank, local_rank=0, node_rank=-1: None)
    RayExecutor([], tasks=1, logging_dir=str(tmp_path / "logs"))._run_for_rank(0)
    assert threads == [12]


def test_assigned_gpu(monkeypatch):
    monkeypatch.setenv("CUDA_VISIBLE_DEVICES", "5")
    assert assigned_gpu() == 5
    monkeypatch.setenv("CUDA_VISIBLE_DEVICES", "")
    with pytest.raises(PipelineConfigError):
        assigned_gpu()


def test_a_ray_task_points_its_components_to_its_own_server(monkeypatch, tmp_path):
    pipeline = [LayoutDetector(Served(None, model="layout")), EngineServer([{"name": "layout", "spec": "x:Y"}])]
    ex = RayGPUExecutor(pipeline, tasks=2, logging_dir=str(tmp_path / "logs"))
    seen = {}
    monkeypatch.setattr("datatrove.executor.ray.RayPipelineExecutor._run_for_rank",
                        lambda self, rank, local_rank=0, node_rank=-1: seen.update(
                            endpoint=self.pipeline[0].backend.endpoint, port=self.pipeline[1].port))
    ex._run_for_rank(0)
    assert seen["endpoint"] == f"http://127.0.0.1:{seen['port']}/v1" and seen["port"]
    assert ex.gpus_per_task == 1
    pipeline[1]._sock.close()


def test_one_gpu_per_task(tmp_path):
    with pytest.raises(PipelineConfigError):
        RayGPUExecutor([], tasks=1, gpus_per_task=2, logging_dir=str(tmp_path))


def test_connect_ray_joins_the_given_cluster_once(monkeypatch):
    import ray

    from linecaster.execution import run

    calls = []
    monkeypatch.setattr(ray, "is_initialized", lambda: bool(calls))
    monkeypatch.setattr(ray, "init", lambda address, runtime_env=None: calls.append((address, runtime_env)))
    run.connect_ray("ray-head:6379")
    run.connect_ray("ray-head:6379")
    assert calls == [("ray-head:6379", None)]


def test_ray_starts_on_this_machine_when_no_cluster_runs(monkeypatch):
    """``--address auto`` without a cluster: Ray is started here for the run, without a dashboard; a cluster that
    was named and does not answer is an error that says what to do."""
    import ray

    from linecaster.errors import PipelineConfigError
    from linecaster.execution import run

    calls = []

    def init(address=None, runtime_env=None, **kwargs):
        calls.append((address, kwargs))
        if address is not None:
            raise ConnectionError("Could not find any running Ray instance")

    monkeypatch.setattr(ray, "is_initialized", lambda: False)
    monkeypatch.setattr(ray, "init", init)
    monkeypatch.setattr(run, "_STARTED", [False])
    monkeypatch.delenv("RAY_ADDRESS", raising=False)
    run.connect_ray("auto")
    assert calls == [("auto", {}), (None, {"include_dashboard": False})] and run.started_here()
    monkeypatch.setattr(run, "_STARTED", [False])
    monkeypatch.delenv("RAY_AUTH_MODE", raising=False)
    with pytest.raises(PipelineConfigError, match="no Ray cluster answers at ray-head:6379.*RAY_AUTH_MODE=token"):
        run.connect_ray("ray-head:6379")
    monkeypatch.setenv("RAY_AUTH_MODE", "token")                 # the token was sent: the hint would mislead
    with pytest.raises(PipelineConfigError, match="no Ray cluster answers at ray-head:6379") as e:
        run.connect_ray("ray-head:6379")
    assert "RAY_AUTH_MODE" not in str(e.value)
    monkeypatch.delenv("RAY_AUTH_MODE")
    monkeypatch.setenv("RAY_ADDRESS", "other:6379")
    with pytest.raises(PipelineConfigError, match="other:6379.*RAY_ADDRESS"):
        run.connect_ray("auto")
    assert not run.started_here()


def test_a_task_s_share_of_a_machine():
    """On a Ray this run started, a task reserves an equal share of the machine, never more than the default."""
    from linecaster.execution.run import own_share

    gib = 2**30
    assert own_share(1, {"CPU": 20, "memory": 80 * gib, "GPU": 1}) == (12, 48)       # the default, where it fits
    assert own_share(1, {"CPU": 16, "memory": 40 * gib, "GPU": 1}) == (12, 40)       # less memory than the default
    assert own_share(4, {"CPU": 32, "memory": 200 * gib, "GPU": 4}) == (8, 32)       # four GPUs: a quarter each
    assert own_share(64, {"CPU": 8, "memory": 16 * gib}) == (1, 0.25)                # more tasks than CPUs
    assert own_share(1, {"CPU": 4}) == (4, 16)
    cpus, memory = own_share(1, {"CPU": 20, "memory": 40.607 * gib, "GPU": 1})       # less than 4 GiB per CPU:
    assert (cpus, memory) == (12, 40.6) and memory * gib <= 40.607 * gib             # never more than there is


def test_a_job_s_workers_run_the_script_s_own_environment(monkeypatch, tmp_path):
    """A script's job uploads its checkout and starts each worker as ``uv run --locked <script> python``; ``node``
    leaves the workers in the node's Python."""
    import ray

    from linecaster.execution import run

    root = Path(__file__).resolve().parents[2]
    script = root / "environments" / "linecaster-pipeline.py"
    env = run.worker_env(str(script))
    assert env["working_dir"] == str(root)
    assert env["py_executable"] == "uv run --quiet --locked environments/linecaster-pipeline.py python"
    assert env["env_vars"] == {run.CODE_ROOT_ENV: str(root), run.LAUNCH_DIR_ENV: str(Path.cwd())}
    assert run.worker_env(str(script), "node") == {} == run.worker_env(None)
    # installed without the repository, the command line's module is the script: the generated environment, alone
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    env = run.worker_env(run.__file__)
    assert env["py_executable"] == "uv run --quiet --script linecaster-environment.py python"
    assert [p.name for p in Path(env["working_dir"]).iterdir()] == ["linecaster-environment.py"]
    assert "linecaster[ray," in (Path(env["working_dir"]) / "linecaster-environment.py").read_text()
    calls = []
    monkeypatch.setattr(ray, "is_initialized", lambda: bool(calls))
    monkeypatch.setattr(ray, "init", lambda address, runtime_env=None: calls.append(runtime_env))
    run.connect_ray("auto", str(script))
    assert calls[0]["py_executable"] == "uv run --quiet --locked environments/linecaster-pipeline.py python"


def test_the_python_pass_through_runs_the_script_s_interpreter(tmp_path):
    """``<script> python ARGS`` runs this environment's Python with ARGS (a Ray worker's command)."""
    import subprocess
    import sys

    script = tmp_path / "s.py"
    script.write_text("from linecaster.execution import run\n"
                      "run.main(__file__, None, lambda ap: None, lambda a: [], lambda a, s: [], 'x', {})\n")
    out = subprocess.run([sys.executable, str(script), "python", "-c", "import sys; print(sys.executable)"],
                         capture_output=True, text=True, check=True).stdout.strip()
    assert out == sys.executable
    # in the folder the job was launched in, where this machine has it; else where Ray put the worker
    launch = tmp_path / "launch"
    launch.mkdir()
    for folder, where in ((launch, launch), (tmp_path / "gone", tmp_path)):
        out = subprocess.run([sys.executable, str(script), "python", "-c", "import os; print(os.getcwd())"], cwd=tmp_path,
                             capture_output=True, text=True, check=True, env={**os.environ, "LINECASTER_LAUNCH_DIR": str(folder)})
        assert out.stdout.strip() == str(where)


def _stop_executor(tmp_path, monkeypatch, outcome):
    """A RayExecutor whose pipeline run is ``outcome`` (a value to return or an exception to raise)."""
    from linecaster.execution.ray import RayExecutor

    calls = []

    def run_for_rank(self, rank, local_rank=0, node_rank=-1):
        calls.append(rank)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome

    monkeypatch.setattr("datatrove.executor.ray.RayPipelineExecutor._run_for_rank", run_for_rank)
    return RayExecutor([], tasks=3, logging_dir=str(tmp_path / "logs")), calls


def test_an_error_that_is_not_the_pages_stops_every_later_task(tmp_path, monkeypatch):
    """A host's stop_on (StopRequests, a ServerError) in one task: the stop marker, and the next task ends before its
    pipeline starts, so no request of it reaches the host."""
    from linecaster.errors import LinecasterError, ServerError

    ex, calls = _stop_executor(tmp_path, monkeypatch,
                               ServerError("HTTP 403 from www.library.test: its policy stops the run"))
    with pytest.raises(ServerError):
        ex._run_for_rank(0)
    assert ex.stopped()["rank"] == 0 and ex.stopped()["type"] == "ServerError" and "403" in ex.stopped()["error"]
    with pytest.raises(LinecasterError, match="task 2 not started: the run stopped at task 1"):
        ex._run_for_rank(1)
    assert calls == [0]                                   # the second task's pipeline never ran


def test_a_page_error_does_not_stop_the_run(tmp_path, monkeypatch):
    from linecaster.errors import PageError

    ex, _ = _stop_executor(tmp_path, monkeypatch, PageError("p1", message="too many failed pages"))
    with pytest.raises(PageError):
        ex._run_for_rank(0)
    assert ex.stopped() is None


def test_a_launch_fails_when_the_run_stopped_or_tasks_did_not_finish(tmp_path, monkeypatch):
    from linecaster.errors import LinecasterError, ServerError

    ex, _ = _stop_executor(tmp_path, monkeypatch, ServerError("HTTP 403 from www.library.test"))

    def launch(self):                                     # one task stops the run, as on the cluster
        with pytest.raises(ServerError):
            self._run_for_rank(1)

    monkeypatch.setattr("datatrove.executor.ray.RayPipelineExecutor.run", launch)
    with pytest.raises(LinecasterError, match=r"the run stopped: task 2/3 had ServerError: HTTP 403"):
        ex.run()
    monkeypatch.setattr("datatrove.executor.ray.RayPipelineExecutor.run", lambda self: None)
    with pytest.raises(LinecasterError, match="3 of 3 tasks did not finish"):
        ex.run()                                          # the marker is gone (a new launch), the tasks are not done
    assert ex.stopped() is None
    for rank in range(3):
        ex.mark_rank_as_completed(rank)
    ex.run()                                              # every task finished: the launch succeeds


def test_a_resumed_launch_counts_the_tasks_other_processes_finished(tmp_path, monkeypatch):
    """A remote file system keeps a folder's listing once read. A resume lists the completion markers when it
    starts; its tasks then write theirs from other processes, and the launch must list anew before it counts."""
    from linecaster.errors import ServerError

    ex, _ = _stop_executor(tmp_path, monkeypatch, ServerError("unused"))
    ex.mark_rank_as_completed(0)                          # an earlier launch finished one task
    cache = {}
    folder = type(ex.logging_dir)
    real = folder.list_files

    def cached(self, subdirectory="", **kwargs):          # a file system with a listings cache
        if subdirectory not in cache:
            cache[subdirectory] = real(self, subdirectory, **kwargs)
        return cache[subdirectory]

    monkeypatch.setattr(folder, "list_files", cached)
    monkeypatch.setattr(type(ex.logging_dir.fs), "invalidate_cache", lambda self, path=None: cache.clear())

    def launch(self):
        assert self.get_incomplete_ranks(range(3)) == [1, 2]     # the listing at the start
        for rank in (1, 2):
            self.mark_rank_as_completed(rank)                    # as the tasks do

    monkeypatch.setattr("datatrove.executor.ray.RayPipelineExecutor.run", launch)
    ex.run()                                              # every task finished: the launch succeeds


def test_a_worker_finds_the_driver_s_script_in_its_copy_of_the_code(tmp_path, monkeypatch):
    """A Ray worker runs in Ray's copy of the job's code: a path under the code's folder on the driver is the same
    file there (the served backend's ``linecaster serve`` script); other paths, and paths that exist, stay."""
    from linecaster.execution import run
    from linecaster.serving import serve_command

    copy = tmp_path / "ray-copy"
    (copy / "recipes").mkdir(parents=True)
    (copy / "recipes" / "some-recipe.py").write_text("")
    monkeypatch.chdir(copy)
    monkeypatch.setenv(run.CODE_ROOT_ENV, "/work/code/abc")
    assert run.here("/work/code/abc/recipes/some-recipe.py") == str(copy / "recipes" / "some-recipe.py")
    assert run.here("/elsewhere/x.py") == "/elsewhere/x.py"
    assert run.here(str(copy / "recipes" / "some-recipe.py")) == str(copy / "recipes" / "some-recipe.py")
    cmd = serve_command([], script="/work/code/abc/recipes/some-recipe.py")
    assert cmd[:5] == ["uv", "run", "--quiet", "--script", str(copy / "recipes" / "some-recipe.py")]
    monkeypatch.chdir(tmp_path)                       # a worker that moved to the launch folder (worker_python)
    monkeypatch.setenv(run.WORKING_DIR_ENV, str(copy))
    assert run.here("/work/code/abc/recipes/some-recipe.py") == str(copy / "recipes" / "some-recipe.py")
    monkeypatch.delenv(run.CODE_ROOT_ENV)
    assert run.here("/work/code/abc/recipes/some-recipe.py") == "/work/code/abc/recipes/some-recipe.py"
