"""A server process a task starts for itself: a free port nobody else takes, a start that waits until the server
answers, and an end that comes with the task's.

* ``bound_socket()``: a socket bound to a free loopback port, handed to ``linecaster serve`` (``--socket-fd``): the
  port is the server's from the moment it is chosen.
* ``reserve_port()``: a free loopback port for a server that takes a port number only (vLLM, SGLang), with a lock
  file that keeps other linecaster tasks on the machine off it. A program that is not linecaster can still take the
  port before the server binds it; the server then fails to start and the task says so.
* ``Launched``: the process, started under ``linecaster.guard``.
"""
from __future__ import annotations

import fcntl
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

from linecaster.errors import ServerError

HOST = "127.0.0.1"
#: the lock files of reserved ports: one per port, locked while a task's server uses it
PORTS = Path(tempfile.gettempdir()) / "linecaster-ports"
#: seconds a server's guard gets to end it before the group is killed
STOP_TIMEOUT = 45


def bound_socket(port: int = 0) -> socket.socket:
    """A TCP socket bound to ``port`` on loopback (0: a free one the system picks), not listening yet, that a child
    process inherits."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        s.bind((HOST, port))
    except OSError as e:
        s.close()
        raise ServerError(f"port {port} on {HOST} cannot be bound: {e}") from e
    s.set_inheritable(True)
    return s


def reserve_port(port: int | None = None):
    """A loopback port and its lock (an open file, to close when the server is gone): ``port`` itself, or a free
    one. A port another linecaster task holds is passed over, or refused (``ServerError``) when it was asked for."""
    PORTS.mkdir(parents=True, exist_ok=True)
    for _ in range(64):
        if port is None:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.bind((HOST, 0))
                candidate = s.getsockname()[1]
        else:
            candidate = port
        lock = open(PORTS / f"{candidate}.lock", "w")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            lock.close()
            if port is not None:
                raise ServerError(f"port {port} is in use by another linecaster task's server on this machine") from None
            continue
        return candidate, lock
    raise ServerError("no free port found for a server")


def release_port(lock) -> None:
    """Give a reserved port back: its lock file is removed and closed."""
    try:
        os.unlink(lock.name)
    except OSError:
        pass
    lock.close()


def endpoint(port: int) -> str:
    return f"http://{HOST}:{port}/v1"


class Launched:
    """A server's process under ``linecaster.guard``: it ends when ``stop()`` is called and when this process ends.

    Args:
        cmd: the server's command line.
        what: what it is, for messages (``linecaster serve``, ``vllm for <model>``).
        pass_fds: file descriptors the server inherits (a bound socket).
        cleanup: a command the guard runs once the server has ended, for what the server started outside its
            process group (a container).
    """

    def __init__(self, cmd: list[str], what: str = "server", pass_fds: tuple[int, ...] = (),
                 cleanup: list[str] | None = None):
        self.cmd, self.what, self.pass_fds = list(cmd), what, tuple(pass_fds)
        self.cleanup = list(cleanup) if cleanup else None
        self.proc: subprocess.Popen | None = None
        self._tail: str | None = None
        self._said = ""

    def start(self) -> "Launched":
        fd, self._tail = tempfile.mkstemp(prefix="linecaster-server-", suffix=".log")
        os.close(fd)
        guard = [sys.executable, "-m", "linecaster.guard", "--tail", self._tail,
                 *(["--cleanup", json.dumps(self.cleanup)] if self.cleanup else []), "--", *self.cmd]
        self.proc = subprocess.Popen(guard, stdin=subprocess.PIPE, stdout=2, start_new_session=True,
                                     pass_fds=self.pass_fds)
        return self

    def wait_ready(self, url: str, timeout: int = 1800, route: str = "/chat/completions", payload: dict | None = None,
                   accept=None) -> None:
        """Wait until the server at ``url`` answers (saturate's readiness: its health route three times, then one
        request to ``route``). A server that ends or does not answer in ``timeout`` seconds is stopped and is a
        ``ServerError`` with the last lines it wrote."""
        from saturate.engine import wait_for_health

        try:
            wait_for_health(url, timeout_s=timeout, proc=self.proc, route=route, payload=payload, accept=accept)
        except Exception as e:
            self.stop()
            said = self.tail()
            raise ServerError(f"{self.what} did not start: {type(e).__name__}: {e}"
                              + (f"\nits last output:\n{said}" if said else "")) from e

    def tail(self) -> str:
        """The last lines the server wrote, once it has ended."""
        if self._tail:
            try:
                self._said = Path(self._tail).read_text(errors="replace").rstrip() or self._said
            except OSError:
                pass
        return self._said

    def stop(self) -> None:
        """End the server and everything it started (idempotent)."""
        proc, self.proc = self.proc, None
        if proc is None:
            return
        try:
            if proc.stdin is not None:
                proc.stdin.close()               # the guard ends the server: SIGTERM, then SIGKILL
            proc.wait(STOP_TIMEOUT)
        except (subprocess.TimeoutExpired, OSError):
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except OSError:
                pass
            proc.wait()
        finally:
            self.tail()
            if self._tail:
                try:
                    os.unlink(self._tail)
                except OSError:
                    pass
                self._tail = None
