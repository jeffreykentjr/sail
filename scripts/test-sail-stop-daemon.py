#!/usr/bin/env python3
"""Tests for scripts/sail-stop-daemon.py with a fake ``sail`` and real stand-in processes.

The stand-ins are sleeping Python processes whose command lines name a
socket, as `sail serve --socket ...` does; the real ``pgrep`` finds them.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("sail-stop-daemon.py")
COMMAND = [sys.executable]

FAKE_SAIL = """#!{python}
import os, sys
assert sys.argv[1:] == ["status", "--json"], sys.argv
sys.stdout.write(open(os.environ["STOP_TEST_STATUS"]).read())
sys.exit(int(os.environ.get("STOP_TEST_STATUS_CODE", "0")))
"""


class StopDaemonTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="sail-stop-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.cache = self.root / "cache"
        self.cache.mkdir()
        tools = self.root / "bin"
        tools.mkdir()
        (tools / "sail").write_text(FAKE_SAIL.format(python=sys.executable))
        (tools / "sail").chmod(0o755)
        self.status = self.root / "status.json"
        self.status.write_text("")
        self.env = {key: value for key, value in os.environ.items()
                    if key not in ("SAIL_CACHE_DIR", "SAIL_DAEMON_SOCKET")}
        self.env.update(PATH=f"{tools}:{os.environ['PATH']}", STOP_TEST_STATUS=str(self.status))

    def stand_in(self, *words: str) -> subprocess.Popen[bytes]:
        process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", *words])
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        return process

    def stop(self, **env: str) -> subprocess.CompletedProcess[str]:
        time.sleep(0.2)  # let the stand-ins exec
        return subprocess.run([*COMMAND, str(SCRIPT)], env={**self.env, **env}, capture_output=True, text=True,
                              check=False, timeout=30)

    @staticmethod
    def exited(process: subprocess.Popen[bytes]) -> bool:
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            return False
        return True

    def write_status(self, document: dict) -> None:
        self.status.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n")

    def test_requires_a_cache_or_socket(self) -> None:
        result = self.stop()
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stderr, "sail-stop-daemon: set SAIL_CACHE_DIR or SAIL_DAEMON_SOCKET\n")

    def test_nothing_running_is_a_no_op(self) -> None:
        self.write_status({"running": False, "socket": str(self.cache / "none.sock")})
        result = self.stop(SAIL_CACHE_DIR=str(self.cache), STOP_TEST_STATUS_CODE="3")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_stops_the_reported_daemon_and_every_server_on_its_sockets(self) -> None:
        short = self.root / "short.sock"
        daemon = self.stand_in("serve", "--socket", str(short))
        jobs = self.stand_in("_serve-jobs", "--socket", str(short), "--idle-timeout", "0")
        old = self.stand_in("serve", "--socket", f"{self.cache}/sail-v1.sock")
        unrelated = self.stand_in("serve", "--socket", f"{self.root}/elsewhere/sail.sock")
        nested = self.stand_in("serve", "--socket", f"{self.cache}/deeper/sail.sock")
        self.write_status({"running": True, "socket": str(short), "info": {"pid": daemon.pid}})
        result = self.stop(SAIL_CACHE_DIR=str(self.cache) + "/")
        self.assertEqual(result.returncode, 0, result.stderr)
        for process in (daemon, jobs, old):
            self.assertTrue(self.exited(process), process.args)
        for process in (unrelated, nested):
            self.assertIsNone(process.poll(), process.args)

    def test_socket_only_matches_that_exact_socket(self) -> None:
        sock = self.root / "d.sock"
        exact = self.stand_in("serve", "--socket", str(sock))
        longer = self.stand_in("serve", "--socket", f"{sock}x")
        self.write_status({"running": False, "socket": str(sock)})
        result = self.stop(SAIL_DAEMON_SOCKET=str(sock), STOP_TEST_STATUS_CODE="3")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.exited(exact))
        self.assertIsNone(longer.poll())


if __name__ == "__main__":
    unittest.main()
