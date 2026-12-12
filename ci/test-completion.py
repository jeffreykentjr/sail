#!/usr/bin/env python3
"""Tests for the CI completion guard, the End to end aggregate and the change scope.

Runs ``ci/check-completion.py``, ``ci/check-e2e.py`` and ``ci/change-scope.py``
as CI does (argv in, exit status and stdout out). Part of the workspace gate.
Offline: the change-scope cases build a throwaway git repository.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COMPLETION = "ci/check-completion.py"
E2E = "ci/check-e2e.py"
SCOPE_SCRIPT = "ci/change-scope.py"
OUTCOMES = ("failure", "cancelled", "skipped", "", "pending", "Success")


def load(script: str):  # noqa: ANN201 - a module object
    """Import a hyphenated ci/ script as a module."""
    spec = importlib.util.spec_from_file_location(Path(script).stem.replace("-", "_"), ROOT / script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


MODULES = {script: load(script) for script in (COMPLETION, E2E)}


def run(script: str, *args: str) -> subprocess.CompletedProcess[str]:
    """Call a check's ``main`` in process with ``args``, as its command line would."""
    stdout, stderr = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        code = MODULES[script].main(list(args))
    return subprocess.CompletedProcess(args, code, stdout.getvalue(), stderr.getvalue())


def run_command(script: str, *args: str, cwd: Path = ROOT) -> subprocess.CompletedProcess[str]:
    """Run a check as a separate process, as CI does."""
    return subprocess.run([sys.executable, script, *args], cwd=cwd, capture_output=True,
                          text=True, check=False)


class CompletionTests(unittest.TestCase):
    def accepts(self, *args: str) -> None:
        result = run(COMPLETION, *args)
        self.assertEqual(result.returncode, 0, (args, result.stderr))

    def rejects(self, *args: str) -> None:
        result = run(COMPLETION, *args)
        self.assertNotEqual(result.returncode, 0, f"incorrectly accepted: {args}")
        self.assertTrue(result.stderr.startswith("completion: "), result.stderr)

    def test_full_scope_requires_every_gate(self) -> None:
        self.accepts("full", *["success"] * 7)
        for outcome in OUTCOMES:
            for index in range(7):
                results = ["success"] * 7
                results[index] = outcome
                self.rejects("full", *results)

    def test_docs_scope_requires_skipped_solver_and_conformance(self) -> None:
        docs = ["success", "success", "success", "skipped", "success", "skipped", "success"]
        self.accepts("docs", *docs)
        for index in (0, 1, 2, 4, 6):
            for outcome in ("failure", "cancelled", "skipped", "", "pending"):
                results = list(docs)
                results[index] = outcome
                self.rejects("docs", *results)
        for index in (3, 5):
            for outcome in ("success", "failure", "cancelled", "", "pending"):
                results = list(docs)
                results[index] = outcome
                self.rejects("docs", *results)

    def test_unknown_scope_and_wrong_arity(self) -> None:
        for scope in ("", "cache", "Full", "partial"):
            self.rejects(scope, *["success"] * 7)
        self.rejects("full", "success")
        self.rejects("full", *["success"] * 6)
        self.rejects(*["success"] * 7)

    def test_failure_message_names_the_job(self) -> None:
        results = ["success"] * 7
        results[4] = "failure"
        result = run(COMPLETION, "full", *results)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stderr, "completion: required job e2e result was 'failure' for scope 'full'\n")

    def test_command_line(self) -> None:
        self.assertEqual(run_command(COMPLETION, "full", *["success"] * 7).returncode, 0)
        self.assertEqual(run_command(COMPLETION, "docs", *["success"] * 7).returncode, 1)
        self.assertEqual(run_command(COMPLETION).returncode, 1)


class EndToEndAggregateTests(unittest.TestCase):
    def test_complete_phases(self) -> None:
        self.assertEqual(run(E2E, "full", *["success"] * 9).returncode, 0)
        self.assertEqual(run(E2E, "docs", *["skipped"] * 9).returncode, 0)

    def test_any_other_phase_result_fails(self) -> None:
        for scope, base in (("full", "success"), ("docs", "skipped")):
            for outcome in ("failure", "cancelled", "skipped", "success", "", "pending", "Success"):
                if outcome == base:
                    continue
                for index in range(9):
                    phases = [base] * 9
                    phases[index] = outcome
                    result = run(E2E, scope, *phases)
                    self.assertEqual(result.returncode, 1, (scope, phases))
                    self.assertTrue(result.stderr.startswith("e2e: "), result.stderr)

    def test_unknown_scope_and_wrong_count(self) -> None:
        for scope in ("", "cache", "Full"):
            self.assertEqual(run(E2E, scope, *["success"] * 9).returncode, 1)
        for count in (0, 1, 7, 8, 10):
            self.assertEqual(run(E2E, "full", *["success"] * count).returncode, 1, count)

    def test_command_line(self) -> None:
        self.assertEqual(run_command(E2E, "full", *["success"] * 9).returncode, 0)
        self.assertEqual(run_command(E2E, "docs", *["success"] * 9).returncode, 1)


class ChangeScopeTests(unittest.TestCase):
    """Only docs/, book/ and top-level Markdown are documentation."""

    work: Path

    @classmethod
    def setUpClass(cls) -> None:
        cls._temporary = tempfile.TemporaryDirectory(prefix="sail-change-scope-")
        cls.work = Path(cls._temporary.name)
        cls.git("init", "-q")
        cls.git("commit", "-q", "--allow-empty", "-m", "base")
        (cls.work / "ci").mkdir()
        shutil.copy2(ROOT / SCOPE_SCRIPT, cls.work / SCOPE_SCRIPT)
        cls.git("add", "-A")
        cls.git("commit", "-q", "-m", "scope-script")
        cls.git("branch", "-q", "-f", "base")

    @classmethod
    def tearDownClass(cls) -> None:
        cls._temporary.cleanup()

    @classmethod
    def git(cls, *args: str) -> None:
        env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                        "-c", "init.defaultBranch=main", "-c", "commit.gpgsign=false", *args],
                       cwd=cls.work, env=env, check=True, capture_output=True)

    def scope(self, *args: str) -> subprocess.CompletedProcess[str]:
        return run_command(SCOPE_SCRIPT, *args, cwd=self.work)

    def expect(self, want: str, *paths: str) -> None:
        self.git("checkout", "-q", "base")
        self.git("checkout", "-q", "-B", "change")
        for path in paths:
            target = self.work / path
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("a") as handle:
                handle.write("change\n")
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", "change")
        result = self.scope("pull_request", "base", "change")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, want + "\n", paths)

    def test_documentation_paths(self) -> None:
        self.expect("docs", "docs/testing.md")
        self.expect("docs", "book/src/SUMMARY.md", "README.md", "CHANGELOG.md")
        self.expect("docs", "docs/decisions/0001-x.md", "docs/benchmarks.md")

    def test_anything_else_is_full(self) -> None:
        self.expect("full", "crates/sail-cli/src/main.rs")
        self.expect("full", "docs/testing.md", "crates/sail-cli/README.md")
        self.expect("full", "skills/sail-verification/SKILL.md")
        self.expect("full", "Cargo.toml")
        self.expect("full", ".github/workflows/ci.yml", "docs/testing.md")
        self.expect("full")

    def test_push_and_unsupported_events(self) -> None:
        self.assertEqual(self.scope("push").stdout, "cache\n")
        for args in (("workflow_dispatch",), ("schedule",), ("pull_request", "base"),
                     ("pull_request", "no-such-base", "HEAD"), ()):
            self.assertNotEqual(self.scope(*args).returncode, 0, args)
        self.assertEqual(self.scope("schedule").returncode, 2)
        self.assertEqual(self.scope("pull_request", "base").returncode, 2)


if __name__ == "__main__":
    unittest.main()
