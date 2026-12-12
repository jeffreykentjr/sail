#!/usr/bin/env python3
"""Tests for scripts/release-smoke.py with a fake release helper, sail and shasum.

The script runs from a copy beside a fake ``release-shipped.py`` that logs
its argv; a fake ``sail`` logs each call with its working directory and
answers ``engine status`` and ``repair-check`` from the environment. Offline.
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

HERE = Path(__file__).resolve().parent
SCRIPT = "release-smoke.py"
COMMAND = [sys.executable]

FAKE_HELPER = """import json, os, sys
from pathlib import Path
with open(os.environ["SMOKE_LOG"], "a") as log:
    log.write(json.dumps(["helper", *sys.argv[1:]]) + "\\n")
if sys.argv[1] == "unpack":
    release = Path(sys.argv[sys.argv.index("--destination") + 1]) / "sail-1.0"
    (release / "bin").mkdir(parents=True)
    (release / "bin/sail").symlink_to(os.environ["SMOKE_SAIL"])
    print(release)
elif sys.argv[1] == "prerequisites":
    print('{"ok": true}')
"""

FAKE_SAIL = """#!{python}
import json, os, sys
args = sys.argv[1:]
with open(os.environ["SMOKE_LOG"], "a") as log:
    log.write(json.dumps(["sail", os.getcwd(), os.environ.get("SAIL_CACHE_DIR", ""),
                          os.environ.get("SAIL_VERUS_BUILD", "-"), *args]) + "\\n")
release = os.path.dirname(os.path.dirname(os.path.abspath(sys.argv[0])))
if args == ["--version"]:
    print("sail 1.0")
elif args[:2] == ["engine", "status"]:
    print(os.environ.get("SMOKE_STATUS", '{"build":"%s/engine/verus"}' % release))
elif args[:1] == ["new"]:
    os.makedirs(os.path.join(args[-1], "src"))
elif args[:1] == ["verify"]:
    if "--output" in args:
        print('{"verify": true}')
    else:
        print(open("src/lib.rs").read().splitlines()[4])
elif args[:1] == ["repair-check"]:
    print(os.environ["SMOKE_REPAIR"])
    sys.exit(int(os.environ.get("SMOKE_REPAIR_EXIT", "0")))
"""


def repair(accepted: bool = True, engine: str = "interactive", fault: object = None) -> str:
    return json.dumps({"accepted": accepted, "batch": {"engine_fault": fault, "selection_error": None,
                                                       "full": {"engine": {"name": engine}, "currentness": "stale"}}})


class ReleaseSmoke(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="sail-smoke-test-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.scripts = self.root / "scripts"
        self.scripts.mkdir()
        shutil.copy2(HERE / SCRIPT, self.scripts / SCRIPT)
        (self.scripts / "release-shipped.py").write_text(FAKE_HELPER)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        (self.bin / "fake-sail").write_text(FAKE_SAIL.replace("{python}", sys.executable))
        (self.bin / "fake-sail").chmod(0o755)
        (self.bin / "shasum").write_text('#!/bin/sh\necho "shasum $*" >>"$SMOKE_SHASUM"\n'
                                         'exit "${SMOKE_SHASUM_EXIT:-0}"\n')
        (self.bin / "shasum").chmod(0o755)
        self.dist = self.root / "dist"
        self.dist.mkdir()
        self.archive = self.dist / "sail-1.0-x.tar.gz"
        self.archive.write_text("archive")
        self.log = self.root / "log.jsonl"
        self.works: list[Path] = []

    def smoke(self, **env: str) -> tuple[subprocess.CompletedProcess[str], list]:
        self.log.unlink(missing_ok=True)
        base = {key: value for key, value in os.environ.items() if not key.startswith("SAIL_")}
        base.update(PATH=f"{self.bin}:/usr/bin:/bin", SMOKE_LOG=str(self.log), SMOKE_SAIL=str(self.bin / "fake-sail"),
                    SMOKE_SHASUM=str(self.root / "shasum.log"), SMOKE_REPAIR=repair(), SAIL_VERUS_BUILD="/opt/v",
                    SAIL_CARGO_VERUS="x", SAIL_RELEASE_PYTHON=sys.executable)
        base.update(env)
        result = subprocess.run([*COMMAND, str(self.scripts / SCRIPT), str(self.archive)], cwd=self.root, env=base,
                                capture_output=True, text=True, timeout=60, check=False)
        for line in result.stdout.splitlines():
            if line.startswith("release-smoke: working in "):
                work = Path(line.removeprefix("release-smoke: working in "))
                self.works.append(work)
                self.addCleanup(shutil.rmtree, work, ignore_errors=True)
        calls = [json.loads(line) for line in self.log.read_text().splitlines()] if self.log.exists() else []
        return result, calls

    def test_passes_through_every_step(self) -> None:
        result, calls = self.smoke()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        work = self.works[0]
        self.assertTrue(str(work).startswith("/tmp/sail-smoke."), work)
        release = work / "sail-1.0"
        lines = result.stdout.splitlines()
        self.assertEqual(lines, [f"release-smoke: working in {work}", "sail 1.0", "verus: bundled runtime selected",
                                 "verify: admitted release proof served", "pub fn max(a: u32, b: u32) -> (r: u32)",
                                 "verify (edited): ok", "repair-check: accepted through the bundled engine",
                                 f"release-smoke: pass ({work})"])
        self.assertEqual((self.root / "shasum.log").read_text(), "shasum -a 256 -c sail-1.0-x.tar.gz.sha256\n")
        cache = str(work / "cache")
        self.assertEqual(calls, [
            ["helper", "unpack", str(self.archive), "--destination", str(work)],
            ["helper", "prerequisites", str(release)],
            ["sail", str(self.root), cache, "-", "--version"],
            ["sail", str(self.root), cache, "-", "engine", "status", "--output", "json"],
            ["sail", str(work), cache, "-", "new", "--lib", "demo"],
            ["sail", str(work / "demo"), cache, "-", "verify", "--locked", "--output", "json"],
            ["helper", "first-use", str(release), "--report", str(work / "first-verify.json")],
            ["sail", str(work / "demo"), cache, "-", "verify"],
            ["sail", str(work / "demo"), cache, "-", "repair-check", "--package", "demo", "--lib", "--function",
             "demo::max", "--engine", "interactive", "--output", "json"],
        ])
        self.assertEqual((work / "prerequisites.json").read_text(), '{"ok": true}\n')
        self.assertEqual((work / "first-verify.json").read_text(), '{"verify": true}\n')
        self.assertTrue((work / "demo/src/lib.rs").read_text().startswith("use vstd::prelude::*;\n\nverus! {\n"))
        self.assertIn("pub proof fn lemma(x: int) ensures x + 0 == x { }", (work / "demo/src/lib.rs").read_text())

    def test_repair_rejection_exit_one_is_judged_by_the_document(self) -> None:
        result, _ = self.smoke(SMOKE_REPAIR_EXIT="1")
        self.assertEqual(result.returncode, 0, result.stderr)
        result, _ = self.smoke(SMOKE_REPAIR_EXIT="1", SMOKE_REPAIR=repair(accepted=False))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("repair not accepted: currentness stale", result.stderr)
        self.assertNotIn("release-smoke: pass", result.stdout)
        result, _ = self.smoke(SMOKE_REPAIR_EXIT="2")
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("repair-check: accepted", result.stdout)
        for document in (repair(engine="other"), repair(fault="boom")):
            result, _ = self.smoke(SMOKE_REPAIR=document)
            self.assertNotEqual(result.returncode, 0, document)

    def test_refusals(self) -> None:
        (self.bin / "cargo-verus").write_text("#!/bin/sh\n")
        (self.bin / "cargo-verus").chmod(0o755)
        result, calls = self.smoke()
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stderr, "release-smoke: remove cargo-verus from PATH; the archive must work without it\n")
        self.assertEqual(calls, [])
        (self.bin / "cargo-verus").unlink()
        result, calls = self.smoke(SMOKE_STATUS='{"build":"/opt/verus"}')
        self.assertEqual(result.returncode, 1)
        self.assertIn('release-smoke: sail did not select the bundled runtime: {"build":"/opt/verus"}', result.stderr)
        result, calls = self.smoke(SMOKE_SHASUM_EXIT="1")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(calls, [])
        old = self.root / "old-python"
        old.write_text("#!/bin/sh\nexit 1\n")
        old.chmod(0o755)
        result, calls = self.smoke(SAIL_RELEASE_PYTHON=str(old))
        self.assertEqual(result.returncode, 1)
        self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
