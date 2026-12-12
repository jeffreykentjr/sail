#!/usr/bin/env python3
"""Tests for ci/test-portfolio.py, the e2e portfolio check, with a fake ``sail``. Offline.

The fake daemon binds its socket; the fake ``sail verify`` answers with the
report a healthy portfolio run produces (cold: solved; warm: served), and
each case breaks one part of it.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = "ci/test-portfolio.py"
COMMAND = [sys.executable]

FAKE_SAIL = """#!{python}
import json, os, socket, sys, time
from pathlib import Path
args = sys.argv[1:]
behaviour = json.loads(os.environ.get("PORTFOLIO_TEST_BEHAVIOUR", "{{}}"))
with open(os.environ["PORTFOLIO_TEST_LOG"], "a") as log:
    log.write(json.dumps({{"args": args, "cwd": os.getcwd(), "cache": os.environ.get("SAIL_CACHE_DIR"),
        "socket": os.environ.get("SAIL_DAEMON_SOCKET"), "z3": os.environ.get("VERUS_Z3_PATH")}}) + "\\n")
if args[0] == "serve":
    print("daemon starting", file=sys.stderr, flush=True)
    if behaviour.get("daemon_dies"):
        sys.exit(3)
    server = socket.socket(socket.AF_UNIX)
    server.bind(args[args.index("--socket") + 1])
    time.sleep(120)
    sys.exit(0)
assert args[0] == "verify", args
state = Path(os.environ["SAIL_CACHE_DIR"]) / "fake-rounds"
state.parent.mkdir(parents=True, exist_ok=True)
warm = state.exists()
state.write_text("seen")
z3 = __import__("hashlib").sha256(Path(os.environ["SAIL_TEST_Z3"]).read_bytes()).hexdigest()
report = lambda: {{"solver": {{"sha256": z3}}}}
baseline = report() | {{"summary": {{"unknown": 1}}, "crates": [{{"functions": [{{"provenance": {{"checks_solved": 2}}}}]}}]}}
attempts = [
    {{"configuration": {{"seed": 0}}, "verified": False, "exit_code": 1, "error": None, "report": baseline}},
    {{"configuration": {{"seed": 4}}, "verified": True, "exit_code": 0, "error": None, "report": report()}},
]
provenance = {{"mode": "accept-first-proof", "configuration": {{"seed": 4}},
               "checks_served": 3 if warm else 0, "checks_solved": 0 if warm else 3}}
result = {{"exit_code": 0, "error": None, "mode": "accept-first-proof", "solver": {{"sha256": z3}},
    "portfolio": {{"seeds": [0, 4], "winner_seed": behaviour.get("winner", 4), "attempts": attempts}},
    "crates": [{{"verus": {{"errors": 0}}, "functions": [{{"function": "input::square", "verdict": "verified",
        "establishment": "confirmed", "evidence_tier": "smt_verified", "provenance": provenance}}]}}],
    "summary": {{"functions": 1, "verified": 1, "failed": 0, "unknown": 0, "provisional": 0}}}}
if behaviour.get("cold_served") and not warm:
    provenance["checks_solved"] = 0
print(json.dumps(result))
sys.exit(behaviour.get("verify_exit", 0))
"""


class PortfolioTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="sail-portfolio-")
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.checkout = self.base / "checkout"
        (self.checkout / "ci").mkdir(parents=True)
        (self.checkout / "target/release").mkdir(parents=True)
        for name in (SCRIPT, "ci/wait-daemon.py"):
            shutil.copy2(ROOT / name, self.checkout / name)
        sail = self.checkout / "target/release/sail"
        sail.write_text(FAKE_SAIL.format(python=sys.executable))
        sail.chmod(0o755)
        self.z3 = self.base / "z3"
        self.z3.write_bytes(b"pinned solver")
        self.log = self.base / "log.jsonl"
        self.env = dict(os.environ, SAIL_TEST_Z3=str(self.z3), PORTFOLIO_TEST_LOG=str(self.log))
        for name in ("SAIL_CACHE_DIR", "SAIL_DAEMON_SOCKET", "VERUS_Z3_PATH"):
            self.env.pop(name, None)

    def portfolio(self, **behaviour: object) -> subprocess.CompletedProcess[str]:
        env = dict(self.env, PORTFOLIO_TEST_BEHAVIOUR=json.dumps(behaviour))
        return subprocess.run([*COMMAND, str(self.checkout / SCRIPT)], cwd=self.base, env=env,
                              capture_output=True, text=True, check=False, timeout=60)

    def calls(self) -> list[dict]:
        return [json.loads(line) for line in self.log.read_text().splitlines()]

    def test_cold_then_warm(self) -> None:
        result = self.portfolio()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "portfolio cold: baseline refused; one complete proof from seed 4\n"
                                        "portfolio warm: baseline refused; one complete proof from seed 4\n")
        serve, cold, warm = self.calls()
        work = Path(serve["cache"]).parent
        self.assertEqual(serve["args"], ["serve", "--socket", f"{work}/daemon.sock", "--cache", f"{work}/cache",
                                         "--idle-timeout", "0"])
        for call in (cold, warm):
            self.assertEqual(call["args"], [
                "verify", "--portfolio", "accept-first-proof", "--portfolio-seeds", "4",
                "--portfolio-timeout-secs", "60", "--output", "json", "--verus-source",
                f"{self.checkout}/corpus/repros/z3-nla-seed-portfolio/input.rs", "--",
                "--crate-type", "lib", "--rlimit", "0.01", "--no-report-long-running"])
            self.assertEqual((call["cache"], call["socket"], call["z3"]),
                             (f"{work}/cache", f"{work}/daemon.sock", str(self.z3)))
            self.assertEqual(Path(call["cwd"]).resolve(), self.checkout.resolve())
        self.assertFalse(work.exists(), "the work directory is removed")

    def test_wrong_reports_fail(self) -> None:
        for behaviour in ({"winner": 0}, {"cold_served": True}, {"verify_exit": 1}):
            self.log.write_text("")
            result = self.portfolio(**behaviour)
            self.assertNotEqual(result.returncode, 0, behaviour)
            work = Path(self.calls()[0]["cache"]).parent
            self.assertFalse(work.exists(), "the work directory is removed")

    def test_daemon_failure_shows_its_log(self) -> None:
        result = self.portfolio(daemon_dies=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn("daemon exited before its socket became ready", result.stderr)
        self.assertIn("daemon starting", result.stderr)

    def test_requires_the_pinned_solver(self) -> None:
        self.env.pop("SAIL_TEST_Z3")
        result = self.portfolio()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("SAIL_TEST_Z3 must name the pinned solver", result.stderr)
        self.assertFalse(self.log.exists())


if __name__ == "__main__":
    unittest.main()
