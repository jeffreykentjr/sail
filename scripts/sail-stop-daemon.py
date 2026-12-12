#!/usr/bin/env python3
"""Stop the Sail daemon that serves the current environment's cache.

    scripts/sail-stop-daemon.py

Uses the `sail` on PATH with the caller's SAIL_CACHE_DIR and
SAIL_DAEMON_SOCKET, one of which must be set (exit 2 otherwise).
`sail status --json` reports the daemon's actual socket, which is not always
under SAIL_CACHE_DIR (a cache path too long for a Unix socket gets a short
socket under the temporary directory instead), and the daemon's pid. The
script signals that pid, then any `sail serve` or `sail _serve-jobs` process
still bound to that exact socket or to any socket inside SAIL_CACHE_DIR (a
daemon of another protocol version, such as a baseline binary's, names its
socket differently), found with `pgrep -f`, and waits for them to exit,
killing them after five seconds. It is a no-op when no daemon is running.
Benchmark scripts use it so a daemon never outlives the cache it served.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import signal
import subprocess
import sys
import time


def status() -> tuple[str, int | None]:
    """The socket and daemon pid `sail status --json` reports (either may be missing)."""
    try:
        result = subprocess.run(["sail", "status", "--json"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                text=True, check=False)
        document = json.loads(result.stdout)
    except (OSError, ValueError):
        return "", None
    if not isinstance(document, dict):
        return "", None
    socket = document.get("socket") if isinstance(document.get("socket"), str) else ""
    info = document.get("info")
    pid = info.get("pid") if isinstance(info, dict) else None
    return socket, pid if isinstance(pid, int) and pid > 0 else None


def escape(text: str) -> str:
    """TEXT as a literal POSIX extended regular expression, for pgrep."""
    return re.sub(r"([][\\.^$*+?(){}|])", r"\\\1", text)


def matching(pattern: str) -> list[int]:
    result = subprocess.run(["pgrep", "-f", "--", pattern], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            text=True, check=False)
    return [int(line) for line in result.stdout.split() if line.isdigit()]


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def signal_all(pids: list[int], number: int) -> None:
    for pid in pids:
        try:
            os.kill(pid, number)
        except OSError:
            pass


def main(argv: list[str] | None = None) -> int:
    argparse.ArgumentParser(description=__doc__.splitlines()[0]).parse_args(argv)
    cache = os.environ.get("SAIL_CACHE_DIR", "")
    # Never fall back to the default cache's daemon, which may serve other work.
    if not cache and not os.environ.get("SAIL_DAEMON_SOCKET"):
        print("sail-stop-daemon: set SAIL_CACHE_DIR or SAIL_DAEMON_SOCKET", file=sys.stderr)
        return 2
    socket, pid = status()
    pids = [pid] if pid else []
    patterns = []
    # Job servers started beside a running cache daemon carry the same socket.
    if socket:
        patterns.append(f"--socket {escape(socket)}( |$)")
    # Daemons with a socket under the cache itself, whatever its version.
    if cache:
        patterns.append(f"--socket {escape(cache.rstrip('/'))}/[^ /]+\\.sock( |$)")
    for pattern in patterns:
        pids += matching(pattern)
    pids = [p for p in dict.fromkeys(pids) if p != os.getpid()]
    if not pids:
        return 0
    signal_all(pids, signal.SIGTERM)
    for _ in range(100):
        if not any(alive(p) for p in pids):
            return 0
        time.sleep(0.05)
    signal_all(pids, signal.SIGKILL)
    return 0


if __name__ == "__main__":
    sys.exit(main())
