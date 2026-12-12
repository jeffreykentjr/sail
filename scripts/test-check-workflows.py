#!/usr/bin/env python3
"""Tests for scripts/check-workflows.py with a fake ``curl`` and actionlint archive. Offline."""

from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
COMMAND = [sys.executable, str(ROOT / "scripts/check-workflows.py")]

FAKE_CURL = """#!{python}
import json, os, shutil, sys
with open(os.environ["LINT_TEST_LOG"], "a") as log:
    log.write(json.dumps(["curl", *sys.argv[1:]]) + "\\n")
shutil.copy(os.environ["LINT_TEST_PAYLOAD"], sys.argv[sys.argv.index("-o") + 1])
"""
FAKE_ACTIONLINT = """#!{python}
import json, os, sys
with open(os.environ["LINT_TEST_LOG"], "a") as log:
    log.write(json.dumps(["actionlint", *sys.argv[1:], os.getcwd()]) + "\\n")
sys.exit(int(os.environ.get("LINT_TEST_STATUS", "0")))
"""


def load():  # noqa: ANN201 - a module object
    spec = importlib.util.spec_from_file_location("check_workflows", ROOT / "scripts/check-workflows.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class CheckWorkflowsTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="sail-check-workflows-")
        self.addCleanup(temporary.cleanup)
        base = Path(temporary.name)
        tools = base / "tools"
        tools.mkdir()
        (tools / "curl").write_text(FAKE_CURL.format(python=sys.executable))
        (tools / "curl").chmod(0o755)
        self.payload = base / "actionlint.tar.gz"
        linter = FAKE_ACTIONLINT.format(python=sys.executable).encode()
        with tarfile.open(self.payload, "w:gz") as tar:
            info = tarfile.TarInfo("actionlint")
            info.size, info.mode = len(linter), 0o755
            tar.addfile(info, io.BytesIO(linter))
            info = tarfile.TarInfo("README.md")
            tar.addfile(info, io.BytesIO(b""))
        self.log = base / "log.jsonl"
        self.env = dict(os.environ, PATH=os.pathsep.join([str(tools), os.environ["PATH"]]),
                        LINT_TEST_LOG=str(self.log), LINT_TEST_PAYLOAD=str(self.payload))

    def calls(self) -> list[list[str]]:
        return [json.loads(line) for line in self.log.read_text().splitlines()]

    @unittest.skipUnless(os.uname().sysname == "Linux" and os.uname().machine == "x86_64", "pinned platform")
    def test_digest_mismatch_never_runs_the_download(self) -> None:
        result = subprocess.run(COMMAND, cwd=tempfile.gettempdir(), env=self.env, capture_output=True,
                                text=True, check=False)
        self.assertNotEqual(result.returncode, 0)
        calls = self.calls()
        self.assertEqual(len(calls), 1, calls)
        self.assertEqual(calls[0][:5], ["curl", "-fsSL", "--retry", "3", "-o"])
        self.assertTrue(calls[0][5].endswith("/actionlint_1.7.12_linux_amd64.tar.gz"))
        self.assertEqual(calls[0][6], "https://github.com/rhysd/actionlint/releases/download/v1.7.12/"
                                      "actionlint_1.7.12_linux_amd64.tar.gz")

    def run_pinned(self, status: str) -> int:
        module = load()
        digest = hashlib.sha256(self.payload.read_bytes()).hexdigest()
        pins = {key: (name, digest) for key, (name, _) in module.PLATFORMS.items()}
        with mock.patch.dict(os.environ, dict(self.env, LINT_TEST_STATUS=status), clear=True), \
                mock.patch.object(module, "PLATFORMS", pins), contextlib.redirect_stdout(io.StringIO()):
            return module.main([])

    @unittest.skipUnless(os.uname().sysname == "Linux" and os.uname().machine == "x86_64", "pinned platform")
    def test_runs_the_checked_linter_from_the_checkout(self) -> None:
        self.assertEqual(self.run_pinned("0"), 0)
        self.assertEqual(self.calls()[1], ["actionlint", "-color", str(ROOT)])

    @unittest.skipUnless(os.uname().sysname == "Linux" and os.uname().machine == "x86_64", "pinned platform")
    def test_findings_fail(self) -> None:
        self.assertEqual(self.run_pinned("1"), 1)

    def test_unpinned_platform(self) -> None:
        module = load()
        with mock.patch.object(module.os, "uname", return_value=os.uname_result(
                ("Plan9", "h", "r", "v", "mips"))), contextlib.redirect_stderr(io.StringIO()) as stderr:
            self.assertEqual(module.main([]), 2)
        self.assertEqual(stderr.getvalue(), "check-workflows: no pinned actionlint for Plan9-mips\n")


if __name__ == "__main__":
    unittest.main()
