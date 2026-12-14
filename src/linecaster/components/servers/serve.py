"""Components that host models for a task's served components: ``EngineServer`` starts ``linecaster serve``,
``VLMServer`` starts vLLM or SGLang for the ``Chat`` backend of a ``PageRecognizer`` or ``RegionRecognizer`` when
the task starts, and stops it when all its pages are through. Each task has its own servers, on ports of its own:
a server listens on a free loopback port the task reserves (``reserve()``; ``linecaster.execution.servers`` then
points the task's served components to it), so tasks and runs on one machine never meet on a port. A server runs
under ``linecaster.guard`` and ends with its task, however the task ends.

Put it **last** in the pipeline (after the writer): datatrove chains generators, so the last component's
generator is the one that lives until every page has passed every component. Placed before the served
components, it would stop the server as soon as the reader ran dry, with requests still in flight."""
from __future__ import annotations

from datatrove.pipeline.base import PipelineStep
from loguru import logger

from linecaster.errors import CatalogError, PipelineConfigError, ServerError
from linecaster.core.contract import Contracted

#: vLLM's switch for its FlashInfer sampler. linecaster turns it off on every machine: it draws tokens differently
#: from vLLM's own sampler, and it compiles its kernels when it is first used, so which of the two ran (or whether
#: the server started at all) would depend on the machine's CUDA toolkit
FLASHINFER_SAMPLER = "VLLM_USE_FLASHINFER_SAMPLER"
#: the variable FlashInfer (and torch's builds) read for the number of compilers run at once
COMPILE_JOBS = "MAX_JOBS"


class EngineServer(Contracted, PipelineStep):
    """Starts ``linecaster serve`` inside the task for its served model components.

    The server starts in ``warm_up()`` and is ready when every model is loaded; it stops when the task's pages are
    through. Its environment carries what the observers ask for (the task's trace file). A server that does not
    start fails the task (``ServerError``). Its kind is ``server`` and its unit ``any``: it touches no part. It goes
    **last** in the pipeline (after the writer): datatrove chains generators, and only the last one lives until every
    page is written.

    Args:
        models: the models to host, one dict each: ``{"name", "preset"}`` (a catalog preset, optional
            ``"overrides"`` over its options) or ``{"name", "spec", "kwargs"}`` (an engine class ``module:Class``).
            A served model component asks for its model by ``name``.
        port: the loopback port the server listens on; default ``None``: a free one, reserved when the task starts.
        python: the Python that runs ``linecaster serve -m linecaster.cli``; default this interpreter. Ignored with
            ``script``.
        boot_timeout: seconds the server may take until every model is loaded.
        max_queue: requests a model accepts before answering 429.
        script: a pipeline script whose ``serve`` command starts the server in the script's own environment
            (``uv run --script <script> serve``); default: ``python``.
    """

    type = "🔠 - LINECASTER"
    name = "🖥️ engine server"
    unit, kind = "any", "server"
    docs_args = {"models": []}

    def __init__(self, models: list[dict], port: int | None = None, python: str | None = None,
                 boot_timeout: int = 1800, max_queue: int = 16, script: str | None = None):
        super().__init__()
        self.models, self.port, self.python, self.boot_timeout, self.max_queue = models, port, python, boot_timeout, max_queue
        self.script = script
        self._asked = port
        self._server = self._sock = None

    def reserve(self) -> str:
        """Bind the server's socket for this task (the port asked for, else a free one) and return its endpoint,
        ``http://127.0.0.1:PORT/v1``; ``warm_up()`` hands the socket to the server."""
        from linecaster.serving.process import bound_socket, endpoint

        if self._sock is not None:
            self._sock.close()
        self._sock = bound_socket(self._asked or 0)
        self.port = self._sock.getsockname()[1]
        return endpoint(self.port)

    @property
    def endpoint(self) -> str | None:
        """The server's ``.../v1`` URL, once its port is reserved."""
        from linecaster.serving.process import endpoint

        return endpoint(self.port) if self.port else None

    def warm_up(self) -> None:
        """Start the server and wait until it answers (idempotent; stopped when the task's pages are through)."""
        if self._server is not None:
            return
        from linecaster.serving import start

        if self._sock is None:
            self.reserve()
        sock, self._sock = self._sock, None
        env = self._observers.environment() if self._observers is not None else {}
        try:
            self._server, _ = start(self.models, None, self.python, self.boot_timeout, self.max_queue, self.script,
                                    env, sock=sock)
        except OSError as e:
            raise ServerError(f"linecaster serve did not start: {type(e).__name__}: {e}") from e

    def run(self, data, rank: int = 0, world_size: int = 1):
        self.warm_up()
        try:
            yield from data
        finally:
            _stop(self)

    def __getstate__(self):           # never pickle a running server, or the socket of one task
        return {**self.__dict__, "_server": None, "_sock": None, "port": self._asked}


class VLMServer(Contracted, PipelineStep):
    """Starts a chat VLM server (vLLM or SGLang) inside the task for its ``Chat`` backends, through saturate's ``Engine``.

    The command comes from the chat preset's ``serve`` block (server, flags, environment, packages), whose ``server``
    picks it:

    * ``"vllm"``: ``vllm serve <spec.model> --host HOST --port PORT <spec.vllm_args(...)>`` (behind ``bash -c`` when
      the preset has a setup script);
    * ``"sglang"``: ``PYTHON -m sglang.launch_server --model-path <spec.model> --host HOST --port PORT
      --enable-metrics <spec.sglang_args(...)>`` (metrics on: saturate reads SGLang's queue gauges).

    The server starts in ``warm_up()`` and is ready when it answers a trial chat request (saturate's alive-only
    gate); it stops when the task's pages are through. Before it starts, the preset's ``server_packages`` are
    installed into the server's Python (``uv pip install --python <that Python> ...``), and for a preset with
    ``revision_flag: false`` (the server cannot be given ``--revision`` and loads the default branch) the component
    refuses to start unless the default branch's files equal the pinned revision's (``check_default_branch``); the
    preset's ``server_env`` goes into the server's environment. With OTLP configured, vLLM traces too
    (``tracing_args``). vLLM starts with ``VLLM_USE_FLASHINFER_SAMPLER=0`` on every machine (``flashinfer_env``),
    unless that variable is set already: a preset's tokens are then drawn by the same sampler wherever it runs. A
    server may compile kernels as it starts (FlashInfer's, for some models), one compiler per core unless told
    otherwise; it gets ``MAX_JOBS`` sized to the machine's free memory (``compile_env``). A server that does not
    start fails the task (``ServerError``).

    The server listens on a free loopback port its task reserves (``reserve``), so two runs on one machine do not
    collide; they still need a GPU each (``CUDA_VISIBLE_DEVICES``): a second vLLM on a GPU that one already uses
    does not get its memory share.

    Its kind is ``server`` and its unit ``any``: it touches no part. Like ``EngineServer``, it goes **last** in the
    pipeline (after the writer): datatrove chains generators, and only the last one lives until every page is
    written.

    Args:
        spec: the chat preset's adapter (``linecaster.engines.chat.chat_model``) or the preset's ref (``id``).
        port: the port the server listens on; default a free one the task reserves.
        host: the address the server binds to; default loopback only.
        gpu_memory_utilization: the share of GPU memory the server may take (for SGLang ``--mem-fraction-static``);
            default the preset's flags alone. The deployment's choice.
        extra_args: more server flags, after the preset's.
        vllm: the vLLM command (default ``vllm`` on ``PATH``, e.g. from the job image or a ``uv run --with
            vllm==...`` environment).
        boot_timeout: seconds the server may take to answer.
        outside_venv: start the server without this interpreter's virtual environment (``VIRTUAL_ENV`` unset, its
            ``bin`` taken off ``PATH``), for a job image whose own Python has the server while the pipeline runs in a
            uv environment on top (HF Jobs); the server's helpers (``ninja``, ``python``) then come from the image.
        python: the Python that has SGLang (default ``python3``, looked up on the server's ``PATH``, then in the
            usual image locations).
        server_env: where the server comes from: ``"path"`` (the command on ``PATH``, or the image's Python, as
            above), ``"uv"`` (its release, ``spec.server_version``, with the preset's ``server_packages``, in an
            environment uv builds once per machine: ``linecaster.components.servers.provision``; the server then runs
            outside this interpreter's environment, its environment's ``bin`` first on ``PATH``), or ``"auto"``:
            ``"docker"`` (the preset's image, ``serve.image``, in a container of this task's:
            ``linecaster.components.servers.container``), or ``"auto"``: the one on ``PATH`` when it is the
            preset's release (a Job that runs in the image), else the image where the machine has Docker with the
            NVIDIA runtime and the preset installs nothing into its server, else uv's.
    """

    type = "🔠 - LINECASTER"
    name = "🖥️ VLM server"
    unit, kind = "any", "server"
    docs_args = {"spec": "lightonocr-2-1b"}

    def __init__(self, spec, port: int | None = None, host: str = "127.0.0.1",
                 gpu_memory_utilization: float | None = None,
                 extra_args: list[str] | None = None, vllm: str = "vllm", boot_timeout: int = 1800,
                 outside_venv: bool = False, python: str = "python3", server_env: str = "path"):
        super().__init__()
        if server_env not in ("path", "uv", "docker", "auto"):
            raise PipelineConfigError(f"VLMServer: server_env {server_env!r} (path, uv, docker or auto)")
        if isinstance(spec, str):
            from linecaster.engines.chat import chat_model

            spec = chat_model(spec)
        self.spec, self.port, self.host = spec, port, host
        self.gpu_memory_utilization, self.extra_args = gpu_memory_utilization, list(extra_args or [])
        self.vllm, self.boot_timeout, self.outside_venv, self.python = vllm, boot_timeout, outside_venv, python
        self.server_env = server_env
        if server_env == "uv":
            self.outside_venv = True
        self._env_dir: str | None = None
        self._asked = port
        self._server = self._lock = None
        #: the variables of the toolchains the preset requires that apply here, and whether each was applied
        #: (``prepare`` decides, before the server starts)
        self._toolchain_env: dict[str, str] = {}
        self.toolchains: list[dict] = []

    def reserve(self) -> str:
        """Reserve the server's port for this task (the port asked for, else a free one that no other linecaster
        task on the machine holds) and return its endpoint, ``http://127.0.0.1:PORT/v1``."""
        from linecaster.serving.process import endpoint, reserve_port

        self._release()
        self.port, self._lock = reserve_port(self._asked)
        return endpoint(self.port)

    def _release(self) -> None:
        lock, self._lock = self._lock, None
        if lock is not None:
            from linecaster.serving.process import release_port

            release_port(lock)

    @property
    def endpoint(self) -> str | None:
        """The server's ``.../v1`` URL, once its port is reserved."""
        from linecaster.serving.process import endpoint

        return endpoint(self.port) if self.port else None

    @property
    def server(self) -> str:
        return getattr(self.spec, "server", "vllm")

    def command(self, python: str | None = None) -> list[str]:
        """The server command. For vLLM behind ``bash -c '<setup>; exec vllm serve ...'`` when the spec has a
        ``serve_setup`` script (run with ``VLLM`` set to the server command, ``set -euo pipefail``)."""
        if self.server == "vllm":
            cmd = [self.vllm, "serve", self.spec.model, "--host", self.host, "--port", str(self.port or "PORT"),
                   *self.spec.vllm_args(self.gpu_memory_utilization, self.extra_args)]
            setup = getattr(self.spec, "serve_setup", lambda: None)()
            if not setup:
                return cmd
            import shlex

            return ["bash", "-c", f"set -euo pipefail\nVLLM={shlex.quote(self.vllm)}\n{setup}\nexec {shlex.join(cmd)}"]
        if self.server == "sglang":
            return [python or self.python, "-m", "sglang.launch_server", "--model-path", self.spec.model,
                    "--host", self.host, "--port", str(self.port or "PORT"), "--enable-metrics",
                    *self.spec.sglang_args(self.gpu_memory_utilization, self.extra_args)]
        raise PipelineConfigError(f"unknown server {self.server!r} for {self.spec.model} (vllm or sglang)")

    def server_path(self) -> str:
        """``PATH`` for the server: this one, without this interpreter's ``bin`` with ``outside_venv``."""
        import os
        import sys

        path = os.environ.get("PATH", "")
        if not self.outside_venv:
            return path
        # only this interpreter's own environment: an image may set VIRTUAL_ENV to the environment that has
        # the server (the SGLang image: /opt/sglang), which must stay on the PATH
        own = os.path.realpath(os.path.join(sys.prefix, "bin"))
        path = os.pathsep.join(p for p in path.split(os.pathsep) if os.path.realpath(p) != own)
        if self._env_dir:                                    # the server's own environment first (ninja, python)
            path = os.pathsep.join([os.path.join(self._env_dir, "bin"), path])
        return path

    def tracing_args(self) -> tuple[list[str], dict[str, str]]:
        """vLLM's own tracing when the ``OTEL_*`` variables ask for an OTLP export: ``--otlp-traces-endpoint`` (the
        traces URL) with the protocol linecaster uses (``OTEL_EXPORTER_OTLP_TRACES_PROTOCOL=http/protobuf``, vLLM's
        default is gRPC). vLLM continues a ``traceparent`` it gets in a request's headers, which saturate cannot set
        per request: its spans are traces of their own. Nothing for SGLang, or without OTLP."""
        from linecaster.tracing import otlp_traces_endpoint

        endpoint = otlp_traces_endpoint()
        if self.server != "vllm" or endpoint is None:
            return [], {}
        import os

        protocol = os.environ.get("OTEL_EXPORTER_OTLP_TRACES_PROTOCOL") or "http/protobuf"
        return ["--otlp-traces-endpoint", endpoint], {"OTEL_EXPORTER_OTLP_TRACES_PROTOCOL": protocol}

    def flashinfer_env(self) -> dict[str, str]:
        """``{"VLLM_USE_FLASHINFER_SAMPLER": "0"}`` for vLLM, on every machine, unless the variable is set already
        (in this environment or the preset's ``server_env``); else nothing."""
        import os

        if self.server != "vllm" or FLASHINFER_SAMPLER in os.environ:
            return {}
        if FLASHINFER_SAMPLER in (getattr(self.spec, "server_env", None) or {}):
            return {}
        return {FLASHINFER_SAMPLER: "0"}

    def compile_env(self) -> dict[str, str]:
        """``{"MAX_JOBS": n}``: how many compilers a server may run at once when it builds kernels as it starts,
        by the machine's free memory (``provision.compile_jobs``); nothing when the variable is set already or
        the memory is not known."""
        import os

        from linecaster.components.servers.provision import compile_jobs

        if COMPILE_JOBS in os.environ or COMPILE_JOBS in (getattr(self.spec, "server_env", None) or {}):
            return {}
        jobs = compile_jobs()
        return {COMPILE_JOBS: str(jobs)} if jobs else {}

    def launch_command(self, python: str | None = None) -> list[str]:
        """``command()``, behind ``env [-u VIRTUAL_ENV PATH=...] [spec.server_env...]`` when either applies; with
        vLLM's tracing arguments (``tracing_args``) when OTLP is configured, ``flashinfer_env()`` and
        ``compile_env()``. A server environment built by uv gets its own CUDA toolkit and libraries, and none of
        the machine's cuDNN (``provision.ld_library_path``)."""
        if self.server_env == "docker":
            return self.container_command()
        cmd = self.command(python)
        args, trace_env = self.tracing_args()
        if args:
            import shlex

            cmd = cmd + args if cmd[0] != "bash" else [*cmd[:-1], cmd[-1] + " " + shlex.join(args)]
        import os

        from linecaster.components.servers.provision import with_toolchains

        tools = self._toolchain_env                          # the required toolchains that apply here: first
        current = with_toolchains(tools, "LD_LIBRARY_PATH", os.environ.get("LD_LIBRARY_PATH"))
        toolkit = {"LD_LIBRARY_PATH": current} if tools.get("LD_LIBRARY_PATH") else {}
        if self._env_dir:                                    # a server environment's own CUDA toolkit and libraries
            from linecaster.components.servers.provision import cuda_home, ld_library_path

            home = cuda_home(self._env_dir)
            libs = ld_library_path(self._env_dir, current)
            toolkit = {**({"CUDA_HOME": home} if home else {}), **({"LD_LIBRARY_PATH": libs} if libs else {})}
        env = [f"{k}={v}" for k, v in {**toolkit, **(getattr(self.spec, "server_env", None) or {}), **trace_env,
                                       **self.flashinfer_env(), **self.compile_env()}.items()]
        if self.outside_venv:
            env = ["-u", "VIRTUAL_ENV", f"PATH={with_toolchains(tools, 'PATH', self.server_path())}", *env]
        elif tools.get("PATH"):
            env = [f"PATH={with_toolchains(tools, 'PATH', os.environ.get('PATH'))}", *env]
        return ["env", *env, *cmd] if env else cmd

    def container_command(self) -> list[str]:
        """``docker run`` for the preset's server in its image (``container.run_command``): the same server
        command, flags and environment as outside a container."""
        from linecaster.components.servers import container

        args, trace_env = self.tracing_args()
        env = {**(getattr(self.spec, "server_env", None) or {}), **trace_env, **self.flashinfer_env(),
               **self.compile_env()}
        if self.server == "vllm":
            entrypoint, rest = "vllm", self.command()[1:]
        else:
            entrypoint, rest = "python3", self.command("python3")[1:]
        return container.run_command(self.spec.job_image, entrypoint, [*rest, *args], self.port, env)

    #: where server images usually keep their Python, tried after every python on the server's PATH
    SERVER_PYTHONS = ("/opt/sglang/bin/python3", "/usr/local/bin/python3", "/usr/bin/python3")

    def server_python(self) -> str:
        """The first Python that imports the server (SGLang): every ``python`` on the server's ``PATH`` in
        order, then ``SERVER_PYTHONS``. The import check runs without this interpreter's environment
        variables (``VIRTUAL_ENV``, ``PYTHONPATH``, ``PYTHONHOME``). The error lists every candidate."""
        import os
        import subprocess

        path = self.server_path()
        found = []
        for d in path.split(os.pathsep):
            c = os.path.join(d, self.python)
            if os.path.isfile(c) and os.access(c, os.X_OK) and c not in found:
                found.append(c)
        found += [c for c in self.SERVER_PYTHONS if os.path.isfile(c) and c not in found]
        env = {k: v for k, v in os.environ.items() if k not in ("VIRTUAL_ENV", "PYTHONPATH", "PYTHONHOME")}
        env["PATH"] = path
        tried = []
        for py in found:
            r = subprocess.run([py, "-c", "import sglang"], capture_output=True, text=True, check=False, env=env)
            if r.returncode == 0:
                return py
            tried.append(f"{py}: {(r.stderr.strip().splitlines() or ['?'])[-1][:200]}")
        raise ServerError(f"no {self.python} with sglang (outside_venv={self.outside_venv}); PATH={path}; "
                           f"tried: {tried or 'none found'}")

    def in_a_container(self) -> bool:
        """Whether the preset's server can run from its image as it is: the preset names an image and installs
        nothing into the server (no ``server_packages``, no setup script)."""
        spec = self.spec
        return bool(getattr(spec, "job_image", None)) and not spec.server_packages() \
            and not getattr(spec, "serve_setup", lambda: None)()

    def found_here(self) -> str:
        """Where ``auto`` takes the server from: ``"path"`` when the server on this machine's ``PATH`` (vLLM's
        ``vllm``, SGLang in an image's Python) has the preset's release; else ``"docker"`` when the machine runs
        GPU containers and the preset's server needs nothing but its image; else ``"uv"``."""
        from linecaster.components.servers import container
        from linecaster.components.servers.provision import found_release, release_of

        want = getattr(self.spec, "server_version", None)
        python = None
        if self.server == "sglang":
            try:
                python = self.server_python()
            except ServerError:
                python = None
        here = found_release(self.server, self.server_path(), python)
        if want and here == release_of(want):
            mode, how = "path", f"the one here ({here})"
        elif self.in_a_container() and container.usable():
            mode, how = "docker", f"its image {self.spec.job_image}"
        else:
            mode, how = "uv", f"built by uv (here: {here or 'none'})"
        logger.info("{server} {want}: {how}", server=self.server, want=want, how=how)
        return mode

    def install_commands(self, python: str, uv: str = "uv") -> list[list[str]]:
        """One ``uv pip install`` per entry of the spec's ``server_packages``, into ``python``."""
        return [[uv, "pip", "install", "-q", "--python", python, *args] for args in self.spec.server_packages()]

    def prepare(self) -> str | None:
        """Everything before the server starts: the pin check, the server's packages. Returns the server's
        Python for SGLang (``None`` for vLLM)."""
        import os
        import subprocess

        spec = self.spec
        if spec.revision and not getattr(spec, "revision_flag", True):
            check_default_branch(spec.model, spec.revision, getattr(spec, "pin_ignore", ()))
        if self.server_env == "auto":                       # the server here if it is the preset's release
            self.server_env = self.found_here()
        from linecaster.components.servers.provision import use_toolchains

        # before anything is built or started: a toolchain that applies here and is not installed stops the run
        self._toolchain_env, self.toolchains = use_toolchains(
            getattr(spec, "requires", ()), f"{self.server} for {spec.model}", container=self.server_env == "docker")
        if self.server_env == "docker":
            if not self.in_a_container():
                raise PipelineConfigError(f"{spec.model}: its server cannot run from an image as it is (the preset "
                                          "names no image, or installs packages into the server); use "
                                          "--server-env uv")
            return None
        if self.server_env == "uv":                         # the server's packages are part of its environment
            from linecaster.components.servers.provision import server_env

            self.outside_venv = True

            setup = getattr(spec, "serve_setup", lambda: None)() if self.server == "vllm" else None
            folder = server_env(self.server, getattr(spec, "server_version", None), spec.server_packages(),
                                setup=setup)
            self._env_dir = str(folder)
            if self.server == "vllm":
                self.vllm = str(folder / "bin" / "vllm")
                return None
            return str(folder / "bin" / "python")
        python = self.server_python() if self.server == "sglang" else None
        installs = self.install_commands(python or self.python)
        if installs:
            env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
            for cmd in installs:
                subprocess.run(cmd, check=True, env=env)
        return python

    def warm_up(self) -> None:
        """Prepare and start the server, and wait until it answers (idempotent; stopped when the task's pages are
        through)."""
        if self._server is not None:
            return
        from linecaster.serving.process import Launched, endpoint

        python = self.prepare()
        if self._lock is None:
            self.reserve()
        cleanup = None
        if self.server_env == "docker":
            from linecaster.components.servers.container import cleanup_command

            cleanup = cleanup_command(self.port)
        server = Launched(self.launch_command(python), f"{self.server} for {self.spec.model}", cleanup=cleanup)
        try:
            server.start()
        except OSError as e:
            self._release()
            raise ServerError(f"{self.server} for {self.spec.model} did not start: {type(e).__name__}: {e}") from e
        try:
            server.wait_ready(endpoint(self.port), self.boot_timeout)
        except ServerError:
            self._release()
            raise
        self._server = server

    def run(self, data, rank: int = 0, world_size: int = 1):
        self.warm_up()
        try:
            yield from data
        finally:
            _stop(self)

    def __getstate__(self):           # never pickle a running server, or the port of one task
        return {**self.__dict__, "_server": None, "_lock": None, "port": self._asked}


def _stop(component) -> None:
    """Stop a server component's server, if it runs."""
    server, component._server = component._server, None
    if server is not None:
        server.stop()
    release = getattr(component, "_release", None)
    if release is not None:
        release()


def check_default_branch(model: str, revision: str, ignore=()) -> None:
    """Refuse (``CatalogError``) unless every file on ``model``'s default branch, other than those matching
    an ``ignore`` glob, has the same git blob as at ``revision`` (and no file is missing on either side):
    for a server that loads the default branch, the weights, config and tokenizer are then the pinned ones."""
    from fnmatch import fnmatch

    from huggingface_hub import HfApi

    api = HfApi()

    def blobs(rev: str) -> dict[str, str]:
        info = api.model_info(model, revision=rev, files_metadata=True)
        return {f.rfilename: f.blob_id for f in info.siblings or []
                if not any(fnmatch(f.rfilename, g) for g in ignore)}

    pinned, head = blobs(revision), blobs("main")
    differ = sorted(k for k in set(pinned) | set(head) if pinned.get(k) != head.get(k))
    if differ:
        raise CatalogError(f"{model}: the default branch differs from the pinned {revision} in {differ[:10]}; "
                           "the server loads the default branch, so re-pin deliberately")
