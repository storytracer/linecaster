"""A task's server process: it ends with the task however the task ends, a start that fails says what the server
wrote, and ``linecaster serve`` listens on the socket its task bound."""
import os
import signal
import subprocess
import sys
import time
import urllib.request

import pytest

from linecaster.errors import ServerError
from linecaster.serving.process import Launched, bound_socket, endpoint, release_port, reserve_port


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    with open(f"/proc/{pid}/stat") as f:               # a zombie is gone for our purposes
        return f.read().rsplit(")", 1)[1].split()[0] != "Z"


def _children(pid: int) -> list[int]:
    out = subprocess.run(["pgrep", "-P", str(pid)], capture_output=True, text=True).stdout.split()
    return [int(p) for p in out]


def _gone(pids, seconds: float = 10) -> bool:
    end = time.time() + seconds
    while time.time() < end:
        if not any(_alive(p) for p in pids):
            return True
        time.sleep(0.1)
    return False


def test_stop_ends_the_server_and_what_it_started():
    server = Launched(["sh", "-c", "sleep 300 & sleep 300"]).start()
    time.sleep(0.5)
    guard = server.proc.pid
    tree = [guard, *_children(guard), *[g for c in _children(guard) for g in _children(c)]]
    assert len(tree) >= 3
    server.stop()
    assert _gone(tree)
    server.stop()                                       # again: nothing to do


def test_a_server_ends_when_its_task_is_killed():
    """The task is another process here; SIGKILL gives it no chance to stop anything itself."""
    task = subprocess.Popen(
        [sys.executable, "-c",
         "import time\nfrom linecaster.serving.process import Launched\n"
         "s = Launched(['sleep', '300']).start()\nprint(s.proc.pid, flush=True)\ntime.sleep(300)"],
        stdout=subprocess.PIPE, text=True)
    guard = int(task.stdout.readline())
    time.sleep(0.5)
    tree = [guard, *_children(guard)]
    assert len(tree) == 2 and all(_alive(p) for p in tree)
    task.send_signal(signal.SIGKILL)
    task.wait()
    assert _gone(tree)


def test_the_guard_ends_with_its_command_s_exit_code():
    """A command that ends by itself: the guard's exit code is the command's, with nothing on standard error (the
    thread that watches the task's pipe must not hold ``sys.stdin`` when the interpreter exits)."""
    for code in (0, 3):
        guard = subprocess.Popen([sys.executable, "-m", "linecaster.guard", "--", sys.executable, "-c",
                                  f"raise SystemExit({code})"], stdin=subprocess.PIPE, stderr=subprocess.PIPE,
                                 start_new_session=True)
        assert guard.wait(20) == code and guard.stderr.read() == b""


def test_a_server_that_does_not_start_says_what_it_wrote():
    port, lock = reserve_port()
    server = Launched(["sh", "-c", "echo the model file is missing >&2; exit 3"], "the test server").start()
    with pytest.raises(ServerError, match="the test server did not start(.|\n)*the model file is missing"):
        server.wait_ready(endpoint(port), timeout=20)
    release_port(lock)
    assert not os.path.exists(lock.name)


def test_a_reserved_port_is_not_given_twice():
    a, lock_a = reserve_port()
    b, lock_b = reserve_port()
    assert a != b
    with pytest.raises(ServerError, match="in use by another linecaster task"):
        reserve_port(a)
    release_port(lock_a)
    again, lock = reserve_port(a)                       # released: free to ask for
    assert again == a
    release_port(lock)
    release_port(lock_b)


def test_linecaster_serve_listens_on_the_socket_its_task_bound():
    from linecaster.serving import start

    sock = bound_socket()
    port = sock.getsockname()[1]
    server, url = start([{"name": "layout", "spec": "linecaster.testing:FakeLayoutEngine"}], sock=sock, boot_timeout=60)
    try:
        assert url == endpoint(port)
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=5) as r:
            assert r.status == 200
    finally:
        guard = server.proc.pid
        server.stop()
    assert _gone([guard])
