#!/usr/bin/env python3
"""Tests for ci/qualify-expansion.py with fake ``cargo``, ``python3`` and ``verus``. Offline."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = "ci/qualify-expansion.py"
COMMAND = [sys.executable]

# Logs its argv; the lane tests leave a cache with logs and raw output behind.
FAKE = """#!{python}
import json, os, sys
from pathlib import Path
name, args = Path(sys.argv[0]).name, sys.argv[1:]
with open(os.environ["EXPANSION_TEST_LOG"], "a") as log:
    log.write(json.dumps([name, *args]) + "\\n")
if name == "python3":
    out = Path(args[args.index("--out") + 1])
    lane = out.name
    (out / "cache/projects/jobs/preparation").mkdir(parents=True)
    (out / "cache/daemon.log").write_text(f"{{lane}} daemon")
    (out / "cache/projects/jobs/preparation/stderr").write_text(f"{{lane}} worker")
    (out / "report.json").write_text(lane)
    sys.exit(int(os.environ.get("EXPANSION_TEST_FAIL", "") == lane))
"""


class QualifyExpansionTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="sail-expansion-")
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        (self.base / "ci").mkdir()
        shutil.copy2(ROOT / SCRIPT, self.base / SCRIPT)
        tools = self.base / "tools"
        tools.mkdir()
        for name in ("cargo", "python3", "verus"):
            (tools / name).write_text(FAKE.format(python=sys.executable))
            (tools / name).chmod(0o755)
        self.log = self.base / "log.jsonl"
        self.env = dict(os.environ, PATH=os.pathsep.join([str(tools), os.environ["PATH"]]),
                        EXPANSION_TEST_LOG=str(self.log), SAIL_ENGINE_BUILD="/engine")

    def qualify(self, *args: str, **env: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([*COMMAND, str(self.base / SCRIPT), *args], cwd=self.base, env={**self.env, **env},
                              capture_output=True, text=True, check=False)

    def calls(self) -> list[list[str]]:
        return [json.loads(line) for line in self.log.read_text().splitlines()]

    def test_three_lanes_and_their_evidence(self) -> None:
        result = self.qualify("evidence")
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = self.calls()
        self.assertEqual(calls[0], ["cargo", "build", "--release", "--locked", "-p", "sail-solve", "-p", "sail-shim"])
        sail = f"{self.base}/target/release/sail"
        work = Path(calls[1][calls[1].index("--out") + 1]).parent
        self.assertTrue(str(work).startswith("/tmp/sail-expansion."), work)
        self.assertEqual(calls[1], ["python3", "ci/test-standalone-repair.py", "--sail", sail, "--stock",
                                    str(self.base / "tools/verus"), "--runtime", "/engine", "--out", f"{work}/repair"])
        self.assertEqual(calls[2], ["python3", "ci/test-preparation.py", "--sail", sail, "--runtime", "/engine",
                                    "--out", f"{work}/preparation"])
        self.assertEqual(calls[3], ["python3", "ci/test-project-budget.py", "--sail", sail, "--runtime", "/engine",
                                    "--out", f"{work}/budget"])
        evidence = self.base / "evidence"
        for lane in ("repair", "preparation", "budget"):
            self.assertEqual((evidence / lane / "report.json").read_text(), lane)
            self.assertFalse((evidence / lane / "cache").exists())
            self.assertEqual((evidence / f"{lane}-daemon.log").read_text(), f"{lane} daemon")
            self.assertEqual((evidence / f"{lane}-worker.stderr").read_text(), f"{lane} worker")
        shutil.rmtree(work)

    def test_failure_still_captures(self) -> None:
        result = self.qualify("evidence", EXPANSION_TEST_FAIL="preparation")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(len(self.calls()), 3)
        self.assertTrue((self.base / "evidence/repair/report.json").exists())
        self.assertEqual((self.base / "evidence/preparation-daemon.log").read_text(), "preparation daemon")
        work = Path(self.calls()[1][-1]).parent
        shutil.rmtree(work)

    def test_requires_evidence_dir_and_runtime(self) -> None:
        self.assertNotEqual(self.qualify().returncode, 0)
        env = dict(self.env)
        env.pop("SAIL_ENGINE_BUILD")
        result = subprocess.run([*COMMAND, str(self.base / SCRIPT), "evidence"], cwd=self.base, env=env,
                                capture_output=True, text=True, check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("requires validated runtime", result.stderr)
        for call in self.calls() if self.log.exists() else []:
            if call[0] == "python3":
                shutil.rmtree(Path(call[-1]).parent, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
