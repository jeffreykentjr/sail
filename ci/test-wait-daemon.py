#!/usr/bin/env python3
"""Tests for ci/wait-daemon.py: bounded wait for a cache daemon's socket. Offline."""

from __future__ import annotations

import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COMMAND = [sys.executable, str(ROOT / "ci/wait-daemon.py")]


def wait(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([*COMMAND, *args], capture_output=True, text=True, check=False, timeout=90)


class WaitDaemonTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="sail-wait-")
        self.addCleanup(temporary.cleanup)
        self.sock = Path(temporary.name) / "d.sock"
        self.daemon = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        self.addCleanup(self.daemon.wait)
        self.addCleanup(self.daemon.kill)

    def test_ready_socket(self) -> None:
        def listen() -> None:
            time.sleep(0.5)
            server = socket.socket(socket.AF_UNIX)
            server.bind(str(self.sock))
            self.addCleanup(server.close)

        thread = threading.Thread(target=listen)
        thread.start()
        result = wait(str(self.sock), str(self.daemon.pid))
        thread.join()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_regular_file_is_not_a_socket(self) -> None:
        self.sock.write_text("")
        # Killed and reaped, as the shell that started it reaps it.
        killer = threading.Timer(0.5, lambda: (self.daemon.kill(), self.daemon.wait()))
        killer.start()
        result = wait(str(self.sock), str(self.daemon.pid))
        killer.join()
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stderr, "daemon exited before its socket became ready\n")

    def test_exited_daemon(self) -> None:
        self.daemon.kill()
        self.daemon.wait()
        result = wait(str(self.sock), str(self.daemon.pid))
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stderr, "daemon exited before its socket became ready\n")

    def test_timeout(self) -> None:
        result = wait(str(self.sock), str(self.daemon.pid), "--timeout", "0.3")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stderr, "daemon socket did not become ready within 0.3 seconds\n")

    def test_missing_arguments(self) -> None:
        self.assertNotEqual(wait().returncode, 0)
        self.assertNotEqual(wait(str(self.sock)).returncode, 0)


if __name__ == "__main__":
    unittest.main()
