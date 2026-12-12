#!/usr/bin/env python3
"""Tests for ci/pin-action-rustup.py with fake curl and rustup on PATH. Offline."""

from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
COMMAND = [sys.executable, str(ROOT / "ci/pin-action-rustup.py")]

# A fake rustup-init: logs its argv, installs copies of itself as the proxies
# and as rustup, which logs its own calls.
FAKE_INIT = """#!{python}
import json, os, shutil, sys
from pathlib import Path
with open(os.environ["PIN_TEST_LOG"], "a") as log:
    log.write(json.dumps([Path(sys.argv[0]).name, *sys.argv[1:],
                          os.environ.get("RUSTUP_INIT_SKIP_PATH_CHECK", "")]) + "\\n")
if Path(sys.argv[0]).name == "rustup-init":
    bin = Path(os.environ["CARGO_HOME"]) / "bin"
    bin.mkdir(parents=True, exist_ok=True)
    for proxy in ("rustup", "cargo", "rustc"):
        shutil.copy2(sys.argv[0], bin / proxy)
"""

# A fake curl: logs its argv and writes PIN_TEST_PAYLOAD to its -o path.
FAKE_CURL = """#!{python}
import json, os, shutil, sys
with open(os.environ["PIN_TEST_LOG"], "a") as log:
    log.write(json.dumps(["curl", *sys.argv[1:]]) + "\\n")
shutil.copy(os.environ["PIN_TEST_PAYLOAD"], sys.argv[sys.argv.index("-o") + 1])
"""


def load():  # noqa: ANN201 - a module object
    spec = importlib.util.spec_from_file_location("pin_action_rustup", ROOT / "ci/pin-action-rustup.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class PinActionRustupTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="sail-pin-rustup-")
        self.addCleanup(temporary.cleanup)
        base = Path(temporary.name)
        tools = base / "tools"
        tools.mkdir()
        (tools / "curl").write_text(FAKE_CURL.format(python=sys.executable))
        (tools / "curl").chmod(0o755)
        self.payload = base / "payload"
        self.payload.write_text(FAKE_INIT.format(python=sys.executable))
        self.log = base / "log.jsonl"
        self.cargo_home = base / "cargo"
        self.env = dict(os.environ, PIN_TEST_LOG=str(self.log), PIN_TEST_PAYLOAD=str(self.payload),
                        CARGO_HOME=str(self.cargo_home),
                        PATH=os.pathsep.join([str(self.cargo_home / "bin"), str(tools), os.environ["PATH"]]))

    def calls(self) -> list[list[str]]:
        return [json.loads(line) for line in self.log.read_text().splitlines()]

    def test_digest_mismatch_never_runs_the_download(self) -> None:
        result = subprocess.run(COMMAND, env=self.env, capture_output=True, text=True, check=False)
        self.assertNotEqual(result.returncode, 0)
        calls = self.calls()
        self.assertEqual(len(calls), 1, calls)
        self.assertEqual(calls[0][:-2], ["curl", "--proto", "=https", "--tlsv1.2", "--fail", "--silent",
                                         "--show-error", "--location",
                                         "https://static.rust-lang.org/rustup/archive/1.29.0/"
                                         "x86_64-unknown-linux-gnu/rustup-init"])
        self.assertEqual(calls[0][-2], "-o")
        self.assertFalse(self.cargo_home.exists())

    def test_pinned_install(self) -> None:
        module = load()
        digest = hashlib.sha256(self.payload.read_bytes()).hexdigest()
        stdout = io.StringIO()
        with mock.patch.dict(os.environ, self.env, clear=True), \
                mock.patch.object(module, "RUSTUP_SHA256", digest), contextlib.redirect_stdout(stdout):
            self.assertEqual(module.main([]), 0)
        self.assertEqual([call[:-1] for call in self.calls()[1:]], [
            ["rustup-init", "-y", "--no-modify-path", "--profile", "minimal", "--default-toolchain", "none"],
            ["rustup", "set", "auto-self-update", "disable"],
            ["rustup", "--version"],
        ])
        self.assertEqual(self.calls()[1][-1], "yes")
        self.assertEqual(stdout.getvalue().count(": OK\n"), 4)

    def test_changed_proxy_fails(self) -> None:
        module = load()
        digest = hashlib.sha256(self.payload.read_bytes()).hexdigest()
        other = Path(self.env["PATH"].split(os.pathsep)[1]) / "rustc"
        other.write_text("#!/bin/false\n")
        other.chmod(0o755)
        env = dict(self.env, PATH=os.pathsep.join([str(other.parent), self.env["PATH"]]))
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(module, "RUSTUP_SHA256", digest), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(module.main([]), 1)


if __name__ == "__main__":
    unittest.main()
