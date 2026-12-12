#!/usr/bin/env python3
"""Tests for the tracked ``.githooks/pre-commit`` hook with a fake ``cargo``.

The hook runs ``cargo fmt --manifest-path ROOT/Cargo.toml --all --check``
from inside a throwaway Git repository and refuses the commit when it fails.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

HOOK = Path(__file__).resolve().parents[1] / ".githooks" / "pre-commit"
COMMAND: list[str] = []

FAKE_CARGO = """#!/bin/sh
printf '%s\\n' "$@" >"$HOOK_TEST_ARGS"
pwd >>"$HOOK_TEST_ARGS"
echo noisy output
echo noisy error >&2
exit "$HOOK_TEST_STATUS"
"""


class PreCommitHook(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="sail-hook-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.repo = self.root / "repo"
        (self.repo / "sub").mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        tools = self.root / "bin"
        tools.mkdir()
        (tools / "cargo").write_text(FAKE_CARGO)
        (tools / "cargo").chmod(0o755)
        self.args = self.root / "args"
        self.env = {**os.environ, "PATH": f"{tools}:{os.environ['PATH']}", "HOOK_TEST_ARGS": str(self.args)}

    def run_hook(self, status: int) -> subprocess.CompletedProcess[str]:
        return subprocess.run([*COMMAND, str(HOOK)], cwd=self.repo / "sub", env={**self.env,
                              "HOOK_TEST_STATUS": str(status)}, capture_output=True, text=True, check=False)

    def test_formatted_tree_passes_silently(self) -> None:
        result = self.run_hook(0)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))
        self.assertEqual(self.args.read_text().splitlines(),
                         ["fmt", "--manifest-path", f"{self.repo}/Cargo.toml", "--all", "--check", f"{self.repo}/sub"])

    def test_unformatted_tree_is_refused(self) -> None:
        result = self.run_hook(1)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertEqual(result.stderr,
                         "pre-commit: rustfmt would change files; run `cargo fmt --all` and re-stage.\n")


if __name__ == "__main__":
    unittest.main()
