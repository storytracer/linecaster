"""``linecaster serve``: an OpenAI-style HTTP server for linecaster's engines."""
from __future__ import annotations

import json
import sys

from linecaster.serving.app import Hosted, build_app, serve

__all__ = ["Hosted", "build_app", "serve", "start", "serve_command"]


def serve_command(models: list[dict], port: int | None = None, python: str | None = None, max_queue: int = 16,
                  script: str | None = None, env: dict[str, str] | None = None,
                  socket_fd: int | None = None) -> list[str]:
    """The command line that starts ``linecaster serve`` for ``models`` (dicts with name, spec, kwargs): with
    ``script``, the ``serve`` command of an environment's script, run by uv in that environment
    (``uv run --script environments/linecaster-kraken.py serve``; ``script`` may be the script's text, which is
    written to the user's cache first: ``linecaster.execution.environments.written``); otherwise ``python`` (default this interpreter) with
    ``-m linecaster.cli serve``. The server listens on ``port``, or on the socket it inherits as file descriptor
    ``socket_fd`` (bound by the task that starts it); with neither, on a port the task picks when it starts it.
    ``env``: variables for the server (``env K=V ...`` before the command), e.g. the task's trace file
    (``linecaster.tracing.TRACES_ENV``)."""
    if script and "\n" in script:                                # a generated script's text (a Job has no checkout)
        from linecaster.execution.environments import written

        cmd = ["env", "-u", "VIRTUAL_ENV", "uv", "run", "--quiet", "--script", str(written(script)), "serve"]
    elif script:
        from linecaster.execution.run import here               # a Ray worker's copy of the job's code

        cmd = ["uv", "run", "--quiet", "--script", here(str(script)), "serve"]
    else:
        cmd = [python or sys.executable, "-m", "linecaster.cli", "serve"]
    where = ["--socket-fd", str(socket_fd)] if socket_fd is not None else ["--port", str(port)] if port else []
    cmd = cmd + where + ["--max-queue", str(max_queue)] + model_args(models)
    return ["env", *(f"{k}={v}" for k, v in env.items()), *cmd] if env else cmd


def model_args(models: list[dict]) -> list[str]:
    """``linecaster serve`` arguments for ``models``: ``--preset NAME=REF`` for a catalog preset (the server
    resolves it and stamps it on every page; ``overrides`` go along as ``--kwargs`` and are merged
    over the preset's options), otherwise ``--model NAME=module:Class --kwargs NAME=JSON``."""
    out = []
    for m in models:
        if m.get("preset"):
            out += ["--preset", f"{m['name']}={m['preset']}"]
            if m.get("overrides"):
                out += ["--kwargs", f"{m['name']}={json.dumps(m['overrides'])}"]
        else:
            out += ["--model", f"{m['name']}={m['spec']}", "--kwargs", f"{m['name']}={json.dumps(m.get('kwargs', {}))}"]
    return out


def start(models: list[dict], port: int | None = None, python: str | None = None, boot_timeout: int = 1800,
          max_queue: int = 16, script: str | None = None, env: dict[str, str] | None = None, sock=None):
    """Starts ``linecaster serve`` for ``models`` (from a server ``script``, or with ``python``; default this
    interpreter; ``env`` for its environment) and waits until every model is loaded.

    The server listens on ``sock`` (a socket bound on loopback, ``linecaster.serving.process.bound_socket``; closed
    here once the server has it), else on a socket bound to ``port``, else to a free port. Returns the running
    server (``Launched``; ``stop()`` ends it, and it ends with this process) and its endpoint,
    ``http://127.0.0.1:PORT/v1``."""
    from linecaster.serving.process import Launched, bound_socket, endpoint

    sock = sock if sock is not None else bound_socket(port or 0)
    url = endpoint(sock.getsockname()[1])
    cmd = serve_command(models, None, python, max_queue, script, env, socket_fd=sock.fileno())
    server = Launched(cmd, "linecaster serve", pass_fds=(sock.fileno(),))
    try:
        server.start()
    finally:
        sock.close()
    # the trial request goes to the step route itself: 503 until every model is loaded, then 404 from
    # linecaster's handler, since no model serves the step "ready"
    server.wait_ready(url, boot_timeout, route="/linecaster/ready", payload={}, accept=lambda r: r.status_code == 404)
    return server, url
