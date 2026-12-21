"""Runs a server's command for a task and ends it with the task: ``python -m linecaster.guard [--tail FILE] -- CMD``.

The task holds the guard's standard input open. When that pipe closes (the task asked the server to stop, or the
task's process is gone, however it ended) the guard ends the command and everything it started: SIGTERM to its
process group, SIGKILL after ``GRACE`` seconds. The guard is started as the leader of a new session, so the group
is the command's whole tree. When the command ends by itself the guard ends with its exit code.

With ``--tail FILE`` the command's output still goes to standard error, and its last lines are written to ``FILE``
when the command ends, for the error a task raises when its server does not start.

It imports nothing of linecaster: it starts in a moment, in any environment that has the package.
"""
from __future__ import annotations

import collections
import json
import os
import signal
import subprocess
import sys
import threading

#: seconds a command gets to end after SIGTERM
GRACE = 30
#: the lines of output kept for ``--tail``
TAIL_LINES = 40


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    tail = cleanup = None
    while args[:1] in (["--tail"], ["--cleanup"]) and len(args) >= 2:
        if args[0] == "--tail":
            tail = args[1]
        else:
            cleanup = json.loads(args[1])
        args = args[2:]
    if args[:1] != ["--"] or len(args) < 2:
        sys.exit("usage: python -m linecaster.guard [--tail FILE] [--cleanup JSON-COMMAND] -- COMMAND ...")
    stopping = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stopping.set())     # the group's SIGTERM reaches the guard too
    signal.signal(signal.SIGINT, signal.SIG_IGN)                 # a Ctrl-C is the task's to handle
    # close_fds=False: a socket the task bound for the server goes on to the command
    proc = subprocess.Popen(args[1:], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE if tail else None,
                            stderr=subprocess.STDOUT if tail else None, close_fds=False)
    lines: collections.deque[bytes] = collections.deque(maxlen=TAIL_LINES)

    def relay() -> None:
        out = sys.stderr.buffer
        for line in proc.stdout:
            lines.append(line)
            out.write(line)
            out.flush()

    def watch() -> None:                       # the task closed the pipe, or is gone
        # the descriptor itself, not sys.stdin: a thread inside sys.stdin's buffered read holds its lock, and the
        # interpreter aborts at exit when it cannot take it (the command's exit code was then lost)
        try:
            while os.read(0, 4096):
                pass
        except OSError:
            pass
        stopping.set()

    reader = threading.Thread(target=relay, daemon=True) if tail else None
    if reader:
        reader.start()
    threading.Thread(target=watch, daemon=True).start()
    while proc.poll() is None and not stopping.wait(0.2):
        pass
    if proc.poll() is None:
        _signal_group(signal.SIGTERM)
        _clean(cleanup)                        # a container does not wait for the grace period
        try:
            proc.wait(GRACE)
        except subprocess.TimeoutExpired:
            pass
    code = proc.poll()
    if reader:
        reader.join(2)
    if tail:
        try:
            with open(tail, "wb") as f:
                f.writelines(lines)
        except OSError:
            pass
    _clean(cleanup)
    if code is None:
        _signal_group(signal.SIGKILL)          # ends the guard as well: nothing is left to do
        return 137
    _signal_group(signal.SIGTERM)              # what the command left behind in the group
    return code if code >= 0 else 128 - code


def _clean(cleanup: list[str] | None) -> None:
    """Run the cleanup command: it removes what the command started outside the group (a container)."""
    if not cleanup:
        return
    try:
        subprocess.run(cleanup, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=12, check=False, start_new_session=True)
    except (OSError, subprocess.TimeoutExpired):
        pass


def _signal_group(sig: int) -> None:
    try:
        os.killpg(os.getpgrp(), sig)
    except OSError:
        pass


if __name__ == "__main__":
    sys.exit(main())
