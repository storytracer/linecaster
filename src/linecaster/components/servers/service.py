"""``VendorServer``: starts the service a page engine's preset names (its ``serve`` block) inside the task: vLLM for
an engine package that attaches to it (surya-ocr), or a vendor's own image entrypoint (Falcon-OCR's, OXR's). Like
the other server components it goes **last** in the pipeline, after the writer."""
from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request

from datatrove.pipeline.base import PipelineStep
from loguru import logger

from linecaster.errors import PipelineConfigError, ServerError
from linecaster.core.contract import Contracted

#: variables of the pipeline's environment a service never inherits: it runs in its image's own environments
PIPELINE_ENV = ("VIRTUAL_ENV", "PYTHONPATH", "PYTHONHOME", "UV_PROJECT_ENVIRONMENT")
#: seconds between two looks at a health URL that has not answered 200 yet
HEALTH_POLL = 2.0
#: the port the engines that attach to vLLM look at when nothing tells them another (the default of their
#: ``endpoint`` option): where vLLM listens for a task none of whose engine servers hosts the preset
DEFAULT_PORT = 8000


class VendorServer(Contracted, PipelineStep):
    """Starts the service a page engine's preset names inside the task, and stops it when the task's pages are through.

    The preset's ``serve`` block says what runs:

    * ``server: vllm`` (an engine package that attaches to vLLM, e.g. surya-ocr): the model pin is fetched (every
      pinned file checked) and served from that folder, ``vllm serve <folder> --host HOST --port PORT <flags>
      --served-model-name <the model's Hugging Face id>``, ready once ``/health`` and ``/v1/models`` answer 200;
    * ``server: vendor`` (a vendor's page pipeline in its own image, e.g. Falcon-OCR, OXR): with ``weights_dir`` the
      model pin is downloaded there first (every pinned file checked); then ``command``, the image's entrypoint,
      starts the service, ready once every ``health`` URL has answered 200, in order.

    The service runs under ``linecaster.guard``, in its own process group (it ends when the task's process is gone,
    however the task ended), with the preset's ``env`` (vLLM also with
    ``VLLM_USE_FLASHINFER_SAMPLER=0``, unless it is set: ``flashinfer_env``), without the pipeline's environment
    (``PIPELINE_ENV``, and this interpreter's ``bin`` off ``PATH``), so the image's own Pythons and servers run as
    the image has them. A service that exits or is not ready within ``boot_timeout`` fails the task
    (``ServerError``). Its kind is ``server`` and its unit ``any``: it touches no part. It goes **last** in the
    pipeline (after the writer): datatrove chains generators, and only the last one lives until every page is
    written.

    vLLM listens on a free loopback port the task reserves (``reserve()``), and the task's engine server is told
    where (``linecaster.execution.servers.point_to_servers``), so several tasks on one machine each have their own.
    A vendor's entrypoint listens on the ports the image sets (one service per machine).

    Args:
        preset: the page preset whose ``serve`` block names the service (``id``); a chat preset
            (``VLMServer`` starts its server), or a preset without such a component, is refused
            (``PipelineConfigError``).
        port: the port vLLM listens on (``server: vllm``); default ``None``: a free one, reserved when the task
            starts, or ``DEFAULT_PORT`` where no engine server of the task can be told the port (the engine in the
            pipeline's process, or behind a server that runs already). A vendor's entrypoint uses the image's own
            ports.
        host: the address vLLM binds to; default loopback only.
        vllm: the vLLM command (default ``vllm`` on the service's ``PATH``: the job image's).
        boot_timeout: seconds the service may take until it is ready.
        server_env: for ``server: vllm``, where vLLM comes from: ``"path"`` (``vllm`` above) or ``"uv"`` (the
            preset's vLLM release, linecaster's ``VLLM_VERSION`` unless it names another, in an environment uv builds
            once per machine: ``linecaster.components.servers.provision``), its ``bin`` first on the service's ``PATH``,
            or ``"auto"``: the ``vllm`` on ``PATH`` when it is that release, else uv's.
    """

    type = "🔠 - LINECASTER"
    name = "🖥️ vendor server"
    unit, kind = "any", "server"
    docs_args = {"preset": "falcon-ocr"}

    def __init__(self, preset: str, port: int | None = None, host: str = "127.0.0.1", vllm: str = "vllm",
                 boot_timeout: int = 1800, server_env: str = "path"):
        super().__init__()
        if server_env not in ("path", "uv", "auto"):
            raise PipelineConfigError(f"VendorServer: server_env {server_env!r} (path, uv or auto)")
        from linecaster.catalog.registry import catalog

        r = catalog().resolve(preset)
        serve = dict(r.content.get("serve") or {})
        if r.engine == "chat.v1":
            raise PipelineConfigError(f"VendorServer: {r.ref} is a chat preset; VLMServer starts its server")
        if serve.get("server") not in ("vllm", "vendor"):
            raise PipelineConfigError(f"VendorServer: preset {r.ref} names no service (serve.server vllm or vendor)")
        if serve["server"] == "vendor" and not (serve.get("command") and serve.get("health")):
            raise PipelineConfigError(f"VendorServer: preset {r.ref} names no command or health URLs")
        self.preset, self.ref = preset, r.ref
        self.serve = serve
        #: the toolchains the preset requires (ids); the variables of those that apply here and whether each was
        #: applied (``prepare`` decides, before the service starts)
        self.requires = tuple(t["id"] for t in r.content.get("requires") or ())
        self._toolchain_env: dict[str, str] = {}
        self.toolchains: list[dict] = []
        pin = r.content.get("model")
        model = catalog().model(pin["id"]) if pin else None
        self.weights = ({"model": model.id, "source": model.source.model_dump(), "revision": pin["revision"],
                         "files": pin["files"]} if pin else None)
        self.port, self.host, self.vllm, self.boot_timeout = port, host, vllm, boot_timeout
        self.server_env, self._env_dir = server_env, None
        self._asked = port
        self._proc = self._lock = None

    @property
    def server(self) -> str:
        """``vllm`` or ``vendor``."""
        return self.serve["server"]

    def reserve(self, told: bool = True) -> str | None:
        """Reserve vLLM's port for this task and return its endpoint, ``http://127.0.0.1:PORT/v1``: the port asked
        for, else a free one that no other linecaster task on the machine holds, else (``told=False``: nothing
        of the task can be told the port) ``DEFAULT_PORT``. ``None`` for a vendor's entrypoint, whose ports are the
        image's."""
        if self.server != "vllm":
            return None
        from linecaster.serving.process import endpoint, reserve_port

        self._release()
        self.port, self._lock = reserve_port(self._asked or (None if told else DEFAULT_PORT))
        return endpoint(self.port)

    def _release(self) -> None:
        lock, self._lock = self._lock, None
        if lock is not None:
            from linecaster.serving.process import release_port

            release_port(lock)

    @property
    def endpoint(self) -> str | None:
        """vLLM's ``.../v1`` URL, once its port is reserved; ``None`` for a vendor's entrypoint."""
        from linecaster.serving.process import endpoint

        return endpoint(self.port) if self.server == "vllm" and self.port else None

    def command(self, model_dir: str | None = None) -> list[str]:
        """The command that starts the service; for vLLM ``model_dir`` is the fetched pin (a placeholder without)."""
        if self.server == "vendor":
            return list(self.serve["command"])
        if self.weights is None:
            raise PipelineConfigError(f"VendorServer: preset {self.ref} serves vLLM but pins no model")
        repo = self.weights["source"]["ref"]
        folder = model_dir or f"<{repo}@{self.weights['revision']}>"
        return [self.vllm, "serve", folder, "--host", self.host, "--port", str(self.port or "PORT"),
                *self.serve.get("flags", []), "--served-model-name", repo]

    def health(self) -> list[str]:
        """The URLs that must each answer 200, in order, before the service is ready."""
        if self.server == "vendor":
            return list(self.serve["health"])
        base = f"http://{'127.0.0.1' if self.host in ('0.0.0.0', '::') else self.host}:{self.port or 'PORT'}"
        return [f"{base}/health", f"{base}/v1/models"]

    def environment(self) -> dict[str, str]:
        """The service's environment: this one without the pipeline's (``PIPELINE_ENV``, this interpreter's ``bin`` on
        ``PATH``), with the preset's ``env``."""
        env = {k: v for k, v in os.environ.items() if k not in PIPELINE_ENV}
        own = os.path.realpath(os.path.join(sys.prefix, "bin"))
        env["PATH"] = os.pathsep.join(([os.path.join(self._env_dir, "bin")] if self._env_dir else [])
                                      + [p for p in env.get("PATH", "").split(os.pathsep)
                                         if p and os.path.realpath(p) != own])
        from linecaster.components.servers.provision import with_toolchains

        for variable in ("PATH", "LD_LIBRARY_PATH"):       # the required toolchains that apply here: first
            value = with_toolchains(self._toolchain_env, variable, env.get(variable))
            if value:
                env[variable] = value
        if self._env_dir:                                   # the server environment's CUDA libraries
            from linecaster.components.servers.provision import ld_library_path

            libs = ld_library_path(self._env_dir, env.get("LD_LIBRARY_PATH"))
            if libs:
                env["LD_LIBRARY_PATH"] = libs
        env.update(self.serve.get("env") or {})
        env.update(self.flashinfer_env(env))
        return env

    def flashinfer_env(self, env: dict[str, str]) -> dict[str, str]:
        """``{"VLLM_USE_FLASHINFER_SAMPLER": "0"}`` for vLLM, on every machine, unless the variable is set already (in
        ``env``, the service's environment with the preset's ``env``), as ``VLMServer`` starts vLLM: its warm-up would
        otherwise compile FlashInfer's sampler, which needs a CUDA compiler that a server's image may not have.
        Nothing for a vendor's service."""
        from linecaster.components.servers.serve import FLASHINFER_SAMPLER

        if self.server != "vllm" or FLASHINFER_SAMPLER in env:
            return {}
        return {FLASHINFER_SAMPLER: "0"}

    def launch_command(self, python: str | None = None) -> list[str]:
        """``command()`` as ``--dry-run`` shows it (vLLM's model folder as a placeholder), behind ``env`` with the
        variables linecaster sets for the service (``flashinfer_env``)."""
        extra = self.flashinfer_env({**os.environ, **(self.serve.get("env") or {})})
        return ["env", *(f"{k}={v}" for k, v in extra.items()), *self.command()] if extra else self.command()

    def prepare(self) -> str | None:
        """Fetch the weights the service reads: vLLM's model folder (returned), or a vendor's ``weights_dir``."""
        from linecaster.catalog.fetch import check, hf_snapshot
        from linecaster.components.servers.provision import use_toolchains

        # before anything is fetched or started: a toolchain that applies here and is not installed stops the run
        self._toolchain_env, self.toolchains = use_toolchains(self.requires, f"service of {self.ref}")
        if self.server == "vllm":
            from linecaster.catalog.schema import Serve

            version = Serve.model_validate(self.serve).version
            if self.server_env == "auto":                   # vLLM here if it is the preset's release
                from linecaster.components.servers.provision import found_release, release_of

                here = found_release("vllm", self.environment()["PATH"])
                self.server_env = "path" if here == release_of(version) else "uv"
                logger.info("vllm {want}: {how}", want=version, how=f"the one here ({here})"
                            if self.server_env == "path" else f"built by uv (here: {here or 'none'})")
            if self.server_env == "uv":
                from linecaster.components.servers.provision import server_env

                folder = server_env("vllm", version)
                self._env_dir, self.vllm = str(folder), str(folder / "bin" / "vllm")
            return str(hf_snapshot(self.weights))
        folder = self.serve.get("weights_dir")
        if folder and self.weights is not None:
            from huggingface_hub import snapshot_download

            repo, revision = self.weights["source"]["ref"], self.weights["revision"]
            logger.info("{repo}@{revision} -> {folder}", repo=repo, revision=revision[:12], folder=folder)
            snapshot_download(repo, revision=revision, local_dir=folder)
            for name, sha in self.weights["files"].items():
                check(os.path.join(folder, name), sha, f"{self.weights['model']}@{revision[:12]}")
        return None

    def warm_up(self) -> None:
        """Fetch the weights, start the service and wait until it is ready (idempotent; stopped when the task's pages
        are through)."""
        if self._proc is not None:
            return
        try:
            model_dir = self.prepare()
        except Exception as e:
            raise ServerError(f"service of {self.ref}: its weights could not be fetched: {type(e).__name__}: {e}") from e
        if self.server == "vllm" and self._lock is None:    # no task reserved it: the port the engines look at
            self.reserve(told=False)
        cmd = self.command(model_dir)
        logger.info("service of {preset}: {command}", preset=self.ref, command=" ".join(cmd))
        # under the guard, as every server a task starts: its own process group (stopped as a whole), ended when
        # this process ends however it ends (the pipe closes); its output on stderr, like saturate's servers
        try:
            proc = subprocess.Popen([sys.executable, "-m", "linecaster.guard", "--", *cmd], env=self.environment(),
                                    stdin=subprocess.PIPE, start_new_session=True, stdout=2)
        except OSError:
            self._release()
            raise
        self._proc = proc
        try:
            self.wait_ready(proc)
        except BaseException:
            _stop(self)
            raise

    def wait_ready(self, proc) -> None:
        """Wait until every health URL has answered 200, in order; ``ServerError`` when the service exits first or
        ``boot_timeout`` passes."""
        deadline = time.monotonic() + self.boot_timeout
        for url in self.health():
            last = None
            while True:
                if proc.poll() is not None:
                    raise ServerError(f"service of {self.ref} exited with code {proc.returncode} before {url} was up")
                try:
                    with urllib.request.urlopen(url, timeout=5) as r:
                        if r.status == 200:
                            break
                except (OSError, urllib.error.HTTPError) as e:
                    last = e
                if time.monotonic() > deadline:
                    raise ServerError(f"service of {self.ref}: {url} not ready after {self.boot_timeout} s: {last}")
                try:
                    proc.wait(timeout=HEALTH_POLL)   # returns at once when the service exits
                except subprocess.TimeoutExpired:
                    pass
        logger.info("service of {preset} ready", preset=self.ref)

    def run(self, data, rank: int = 0, world_size: int = 1):
        self.warm_up()
        try:
            yield from data
        finally:
            _stop(self)

    def __getstate__(self):           # never pickle a running service, or the port of one task
        return {**self.__dict__, "_proc": None, "_lock": None, "port": self._asked}


def _stop(component, grace: float = 30.0) -> None:
    """Stop the service's process group: SIGTERM, then SIGKILL after ``grace`` seconds; the leader is reaped."""
    proc, component._proc = component._proc, None
    if proc is None:
        component._release()
        return
    pgid = proc.pid                   # start_new_session: the service leads its own group
    for sig, wait in ((signal.SIGTERM, grace), (signal.SIGKILL, 10.0)):
        try:
            os.killpg(pgid, sig)
        except ProcessLookupError:
            break
        try:
            proc.wait(timeout=wait)
        except subprocess.TimeoutExpired:
            continue
        try:                          # the leader is gone; its children may not be
            os.killpg(pgid, 0)
        except ProcessLookupError:
            break
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        pass
    component._release()              # the port is free again once the service is gone
