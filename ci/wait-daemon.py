#!/usr/bin/env python3
"""Wait, bounded, for a cache daemon's socket to become ready.

    ci/wait-daemon.py SOCKET PID [--timeout SECONDS]

Polls every 0.1 s, including under slow local amd64 emulation. Exit status:
0 once SOCKET is a socket, 1 if PID exits first or the timeout (60 s) passes.
A parent that started the daemon itself imports ``wait`` and passes
``Popen.poll``-based liveness, since its unreaped child still answers signal 0.
"""

from __future__ import annotations

import argparse
import os
import stat
import sys
import time
from collections.abc import Callable
from pathlib import Path


def alive(pid: int) -> bool:
    """True while ``pid`` exists (signal 0, as ``kill -0``)."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def is_socket(path: Path) -> bool:
    try:
        return stat.S_ISSOCK(path.stat().st_mode)
    except OSError:
        return False


def wait(sock: Path, running: Callable[[], bool], timeout: float = 60) -> str | None:
    """None once ``sock`` is ready; otherwise the failure message."""
    deadline = time.monotonic() + timeout
    while True:
        if not running():
            return "daemon exited before its socket became ready"
        if is_socket(sock):
            return None
        if time.monotonic() >= deadline:
            return f"daemon socket did not become ready within {timeout:g} seconds"
        time.sleep(0.1)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("socket", type=Path)
    parser.add_argument("pid", type=int, help="the daemon's process id")
    parser.add_argument("--timeout", type=float, default=60, help="seconds (default 60)")
    args = parser.parse_args(argv)
    message = wait(args.socket, lambda: alive(args.pid), args.timeout)
    if message is not None:
        print(message, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
