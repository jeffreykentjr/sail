#!/usr/bin/env python3
"""Tests for ci/local.py and ci/local-singular.py with a fake ``docker``. Offline.

Pins the Docker commands each wrapper runs: which image target it selects,
when it builds, the volumes, the passed-through environment and the solver
job's fault-injection options. ci/test-local-target.py covers the target volume.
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
LOCAL, SINGULAR = "ci/local.py", "ci/local-singular.py"
INTERPRETER = [sys.executable]
FILES = (LOCAL, SINGULAR)

FAKE_DOCKER = """#!{python}
import json, os, sys
with open(os.environ["LOCAL_TEST_LOG"], "a") as log:
    log.write(json.dumps(sys.argv[1:]) + "\\n")
if sys.argv[1:3] == ["image", "inspect"]:
    sys.exit(0 if os.environ.get("LOCAL_TEST_IMAGE_PRESENT") == "1" else 1)
sys.exit(int(os.environ.get("LOCAL_TEST_RUN_STATUS", "0")) if sys.argv[1] == "run" else 0)
"""

PASSED = ("CI", "SAIL_UNIT_TIMEOUT", "SAIL_VERUS_RELEASE", "SAIL_CONFORMANCE_OUT", "SAIL_KANI_ROUNDS",
          "SAIL_KANI_JOBS", "SAIL_RELEASE_OUT", "SAIL_VERSION", "SAIL_BUILD_JOBS", "SAIL_BENCH_LABEL",
          "SAIL_E2E_OUTPUT_OUT", "SAIL_CARGO_RANGE_TOOLCHAINS", "SAIL_CARGO_RANGE_DIVERGENT",
          "SAIL_CARGO_RANGE_CANDIDATES", "SAIL_CARGO_RANGE_E2E", "SAIL_CARGO_RANGE_E2E_UNQUALIFIED",
          "SAIL_MANAGED_SOURCE_DIGEST_MEMO", "SAIL_MANAGED_TARGET_DIGEST_MEMO",
          "SAIL_MANAGED_FILE_TARGET_DIGEST_MEMO")


class LocalWrapperTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="sail-local-")
        self.addCleanup(temporary.cleanup)
        base = Path(temporary.name)
        self.checkout = base / "checkout"
        (self.checkout / "ci").mkdir(parents=True)
        for name in FILES:
            shutil.copy2(ROOT / name, self.checkout / name)
        # The image tag script the wrappers call.
        (self.checkout / "ci/image-tag.py").write_text(
            "import sys\nprint('tag-' + (sys.argv[1] if len(sys.argv) > 1 else 'default'))\n")
        tools = base / "tools"
        tools.mkdir()
        (tools / "docker").write_text(FAKE_DOCKER.format(python=sys.executable))
        (tools / "docker").chmod(0o755)
        self.log = base / "docker.jsonl"
        self.env = {key: value for key, value in os.environ.items()
                    if key not in PASSED and key != "LOCAL_TEST_IMAGE_PRESENT"}
        self.env.update(PATH=os.pathsep.join([str(tools), os.environ["PATH"]]), LOCAL_TEST_LOG=str(self.log))

    def wrapper(self, script: str, *args: str, **env: str) -> subprocess.CompletedProcess[str]:
        self.log.write_text("")
        return subprocess.run([*INTERPRETER, str(self.checkout / script), *args], cwd=self.checkout.parent,
                              env={**self.env, **env}, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              check=False)

    def calls(self) -> list[list[str]]:
        return [json.loads(line) for line in self.log.read_text().splitlines()]

    def volume(self, script: str) -> str:
        return self.wrapper(script, "target-volume").stdout.strip()

    def test_gate_in_the_core_image(self) -> None:
        result = self.wrapper(LOCAL, "gate", LOCAL_TEST_IMAGE_PRESENT="1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.calls(), [
            ["image", "inspect", "sail-ci:tag-core"],
            ["run", "--rm", "--platform", "linux/amd64", "-v", f"{self.checkout}:/work", "-w", "/work",
             "-v", f"{self.volume(LOCAL)}:/work/target", "-v", "sail-ci-cache:/root/.cache/sail",
             "sail-ci:tag-core", "ci/run.py", "gate"],
        ])

    def test_builds_a_missing_image(self) -> None:
        result = self.wrapper(LOCAL, "conformance", "fast", "pr")
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = self.calls()
        self.assertEqual(calls[1], ["buildx", "build", "--platform", "linux/amd64", "-f", "ci/Dockerfile",
                                    "--target", "core", "-t", "sail-ci:tag-core", "--load", "."])
        self.assertEqual(calls[2][-4:], ["ci/run.py", "conformance", "fast", "pr"])

    def test_mcp_image_for_full_and_managed_e2e(self) -> None:
        for args, target in ((["e2e"], "mcp"), (["e2e", "managed"], "mcp"), (["e2e", "legacy"], "core"),
                             (["e2e", "full"], "mcp"), (["e2e-build", "x"], "core")):
            self.wrapper(LOCAL, *args, LOCAL_TEST_IMAGE_PRESENT="1")
            self.assertEqual(self.calls()[0], ["image", "inspect", f"sail-ci:tag-{target}"], args)

    def test_solver_gets_the_fault_options(self) -> None:
        self.wrapper(LOCAL, "solver", LOCAL_TEST_IMAGE_PRESENT="1")
        run = self.calls()[1]
        self.assertEqual(run[2:8], ["--cap-add", "SYS_ADMIN", "--security-opt", "seccomp=unconfined",
                                    "--security-opt", "apparmor=unconfined"])

    def test_passes_the_named_environment(self) -> None:
        values = {name: f"value of {name}" for name in PASSED}
        self.wrapper(LOCAL, "gate", LOCAL_TEST_IMAGE_PRESENT="1", SAIL_OTHER="no", **values)
        run = self.calls()[1]
        passed = [run[index + 1] for index, arg in enumerate(run) if arg == "-e"]
        self.assertEqual(passed, [f"{name}=value of {name}" for name in PASSED])

    def test_exit_status_and_usage(self) -> None:
        result = self.wrapper(LOCAL, "gate", LOCAL_TEST_IMAGE_PRESENT="1", LOCAL_TEST_RUN_STATUS="7")
        self.assertEqual(result.returncode, 7)
        result = self.wrapper(LOCAL, "target-volume", "extra")
        self.assertEqual(result.returncode, 2)
        self.assertIn("usage", result.stderr)

    def test_singular(self) -> None:
        volume = self.volume(SINGULAR)
        result = self.wrapper(SINGULAR, "--project", "x", LOCAL_TEST_IMAGE_PRESENT="1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.calls(), [
            ["image", "inspect", "sail-ci:tag-default"],
            ["buildx", "build", "--platform", "linux/amd64", "--build-arg", "SAIL_CI_IMAGE=sail-ci:tag-default",
             "-f", "ci/Dockerfile.singular", "-t", "sail-singular:tag-default", "--load", "."],
            ["run", "--rm", "--platform", "linux/amd64", "-v", f"{self.checkout}:/work", "-w", "/work",
             "-v", f"{volume}:/work/target", "-v", "sail-singular-cache:/root/.cache/sail",
             "sail-singular:tag-default", "ci/run.py", "singular", "--project", "x"],
        ])
        self.wrapper(SINGULAR)
        self.assertEqual(self.calls()[1], ["buildx", "build", "--platform", "linux/amd64", "-f", "ci/Dockerfile",
                                           "-t", "sail-ci:tag-default", "--load", "."])
        result = self.wrapper(SINGULAR, CI="true")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stderr, "Singular validation is local-only (ADR 0013)\n")
        self.assertEqual(self.calls(), [])


if __name__ == "__main__":
    unittest.main()
