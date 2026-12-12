#!/usr/bin/env python3
"""Tests for ci/smoke-dive-image.py with fake ``sail``, ``dive`` and worker stager. Offline.

The fakes log every call and the requests they receive, and answer with the
documents a healthy image produces; each case then breaks one answer.
"""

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
SCRIPT = "ci/smoke-dive-image.py"
COMMAND = [sys.executable]

FAKE = """#!{python}
import json, os, sys
from pathlib import Path
name = Path(sys.argv[0]).name
args = sys.argv[1:]
entry = {{"tool": name, "args": args, "cwd": os.getcwd()}}
behaviour = json.loads(os.environ["SMOKE_TEST_BEHAVIOUR"])
def write(document):
    print(json.dumps(document))
if name == "dive" and args == ["--version"]:
    print("dive 7.8.9")
elif name == "dive" and args[0] == "check":
    entry["config"] = Path(args[args.index("--config") + 1]).read_text()
    write({{"counterexample": {{"trace": {{"properties": behaviour.get("trace_properties", ["Live"]),
                                            "states": []}}}}}})
    code = behaviour.get("dive_status", 13)
elif name == "sail" and args[:2] == ["runtime", "execute"]:
    entry["request"] = json.loads(Path(args[args.index("--file") + 1]).read_text())
    write({{"output": {{"result": {{"outcome": "completed", "backend_revision": behaviour.get("revision", "7.8.9"),
        "cache_hit": False, "response": {{"outcome": behaviour.get("temporal", "holds"),
        "completion": "temporal", "requested_checks": {{"properties": ["Live"]}}}}}}}}}})
elif name == "sail" and args[:2] == ["runtime", "witness-recheck"]:
    entry["trace"] = json.loads(Path(args[args.index("--trace") + 1]).read_text())
    write({{"route": "validated-witness", "validation": {{"result": behaviour.get("validation", "valid"),
        "repair": {{"status": "unchanged", "trace": {{"properties": ["Live"]}}}}}}}})
    code = behaviour.get("recheck_status", 13)
elif name == "stage-temporal-worker.py":
    Path(args[1], "sail-runtime-worker").write_text("staged")
with open(os.environ["SMOKE_TEST_LOG"], "a") as log:
    log.write(json.dumps(entry) + "\\n")
sys.exit(locals().get("code", 0))
"""

EXPECTED_REQUEST = {
    "version": 1,
    "input": {"kind": "temporal", "job": {
        "obligation_id": "image/temporal", "requirement_ids": [], "wall_time_ms": 10000,
        "request": {"version": 1,
                    "model": {"root": "Switch.tla", "config": "Fair.cfg"},
                    "operation": {"kind": "check", "max_states": 16, "max_depth": 16}}}},
}


class SmokeDiveImageTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="sail-smoke-")
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.checkout = self.base / "checkout"
        (self.checkout / "ci").mkdir(parents=True)
        (self.checkout / "scripts").mkdir()
        shutil.copy2(ROOT / SCRIPT, self.checkout / SCRIPT)
        tools = self.base / "tools"
        tools.mkdir()
        fake = FAKE.format(python=sys.executable)
        for path in (tools / "dive", self.base / "built" / "sail", self.checkout / "scripts/stage-temporal-worker.py"):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(fake)
            path.chmod(0o755)
        (self.base / "built" / "worker").write_text("worker")
        self.log = self.base / "log.jsonl"
        self.env = dict(os.environ, PATH=os.pathsep.join([str(tools), os.environ["PATH"]]),
                        SMOKE_TEST_LOG=str(self.log), SMOKE_TEST_BEHAVIOUR="{}")

    def smoke(self, **behaviour: object) -> subprocess.CompletedProcess[str]:
        env = dict(self.env, SMOKE_TEST_BEHAVIOUR=json.dumps(behaviour))
        # Relative executable paths, as the image workflow passes them.
        return subprocess.run([*COMMAND, str(self.checkout / SCRIPT), "built/sail", "built/worker"],
                              cwd=self.base, env=env, capture_output=True, text=True, check=False)

    def calls(self) -> list[dict]:
        return [json.loads(line) for line in self.log.read_text().splitlines()]

    def test_healthy_image(self) -> None:
        result = self.smoke()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "image smoke passed with dive 7.8.9\n")
        calls = self.calls()
        tools = [(call["tool"], call["args"][:2]) for call in calls]
        self.assertEqual(tools, [
            ("dive", ["--version"]),
            ("stage-temporal-worker.py", [str(self.base / "built/worker"), "bin"]),
            ("sail", ["runtime", "execute"]),
            ("dive", ["check", "Switch.tla"]),
            ("sail", ["runtime", "witness-recheck"]),
        ])
        work = calls[1]["cwd"]
        self.assertFalse(Path(work).exists(), "the work directory is removed")
        execute = calls[2]
        self.assertEqual(execute["args"], ["runtime", "execute", "--file", "temporal.json",
                                           "--cache", f"{work}/cache"])
        request = execute["request"]
        files = request["input"]["job"]["request"]["model"].pop("files")
        self.assertEqual(request, EXPECTED_REQUEST)
        self.assertEqual(sorted(files), ["Fair.cfg", "Switch.tla"])
        self.assertEqual(files["Fair.cfg"], "SPECIFICATION Fair\nPROPERTY Live\n")
        self.assertTrue(files["Switch.tla"].startswith("---- MODULE Switch ----\nVARIABLE flag\n"))
        self.assertTrue(files["Switch.tla"].endswith("Live == []<>(~flag)\n====\n"))
        check = calls[3]
        self.assertEqual(check["args"], ["check", "Switch.tla", "--config", "Unfair.cfg", "--compat=dive",
                                         "--seed", "0", "--fp", "0", "--workers", "1", "--output", "json"])
        self.assertEqual(check["config"], "SPECIFICATION Unfair\nPROPERTY Live\n")
        recheck = calls[4]
        self.assertEqual(recheck["args"], ["runtime", "witness-recheck", "--dive", str(Path(
            self.env["PATH"].split(os.pathsep)[0]) / "dive"), "--module", "Switch.tla", "--config",
            "Unfair.cfg", "--trace", "witness.json", "--time-limit", "10"])
        self.assertEqual(recheck["trace"], {"properties": ["Live"], "states": []})

    def test_broken_answers_fail(self) -> None:
        for behaviour in ({"revision": "other"}, {"temporal": "violated"}, {"dive_status": 0},
                          {"trace_properties": ["Other"]}, {"recheck_status": 0},
                          {"validation": "invalid"}):
            self.log.write_text("")
            result = self.smoke(**behaviour)
            self.assertNotEqual(result.returncode, 0, behaviour)
            self.assertNotIn("image smoke passed", result.stdout, behaviour)

    def test_usage(self) -> None:
        result = subprocess.run([*COMMAND, str(self.checkout / SCRIPT), "built/sail"], cwd=self.base,
                                env=self.env, capture_output=True, text=True, check=False)
        self.assertNotEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
