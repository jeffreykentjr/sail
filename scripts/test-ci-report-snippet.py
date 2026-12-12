#!/usr/bin/env python3
"""The CI snippet documented for `sail report` must work in the shells GitHub
Actions uses for a `run:` step.

Those are `bash -e` by default and `bash --noprofile --norc -eo pipefail`
under `shell: bash`. Both stop at the first failing command, so a snippet
that reads `$?` on the line after `sail verify` never reaches `sail report`
in the failing case the report exists for.

This extracts the snippet (the first fenced `sh` block that runs
`sail verify --output json`) from the guide and from the consumer skill and
runs each one, in both shells, with a `sail` on PATH whose `verify` prints a
document and exits with a chosen status. `sail report` is a stub that records
its call, or the real binary when SAIL_BIN names one (then the documents are
the `sail report` fixtures and the output is checked too). A control runs the
old `code=$?` shape and requires it to miss the report.

    scripts/test-ci-report-snippet.py [SOURCE.md ...]

Exit 0 when every check passes, 1 otherwise.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "crates/sail-cli/tests/fixtures/ci-report"
SOURCES = ("docs/ci-reports.md", "skills/sail-verification/references/verus.md")
SHELLS = (("bash", "-e"), ("bash", "--noprofile", "--norc", "-eo", "pipefail"))
CONTROL = """sail verify --output json > result.json; code=$?
sail report --format github-summary result.json >> "$GITHUB_STEP_SUMMARY"
exit "$code"
"""

FAKE_SAIL = """#!{python}
import os, sys
args = sys.argv[1:]
run = os.environ["SAIL_TEST_RUN"]
with open(os.path.join(run, "calls"), "a") as calls:
    calls.write(" ".join(args) + "\\n")
if args[:1] == ["verify"]:
    document = os.environ.get("SAIL_TEST_DOCUMENT")
    if document:
        sys.stdout.write(open(document).read())
    sys.exit(int(os.environ["SAIL_TEST_VERIFY_EXIT"]))
if args[:1] == ["report"]:
    if os.environ.get("SAIL_BIN"):
        sys.stdout.flush()
        os.execv(os.environ["SAIL_BIN"], [os.environ["SAIL_BIN"], *args])
    # The stub reads its document as the real command does.
    last = args[-1]
    if not os.path.isfile(last) or os.path.getsize(last) == 0:
        print("error[SAIL0908]: sail report: stub: empty document", file=sys.stderr)
        sys.exit(2)
    print("report " + " ".join(args[1:3]))
    sys.exit(0)
sys.exit(64)
"""


class Failure(Exception):
    pass


def snippet(text: str) -> str:
    """The first fenced `sh` block of TEXT that runs `sail verify --output json`."""
    for block in re.findall(r"^```sh\n(.*?)^```$", text, re.M | re.S):
        if "sail verify --output json" in block:
            return block
    return ""


class Runner:
    def __init__(self, scratch: Path) -> None:
        self.scratch = scratch
        self.bin = scratch / "bin"
        self.bin.mkdir()
        (self.bin / "sail").write_text(FAKE_SAIL.format(python=sys.executable))
        (self.bin / "sail").chmod(0o755)
        self.run_dir = scratch / "run"
        self.passed = 0

    def run(self, script: Path, verify_exit: int, document: str, shell: tuple[str, ...]) -> int:
        shutil.rmtree(self.run_dir, ignore_errors=True)
        self.run_dir.mkdir()
        env = {**os.environ, "PATH": f"{self.bin}:{os.environ['PATH']}", "SAIL_TEST_RUN": str(self.run_dir),
               "SAIL_TEST_VERIFY_EXIT": str(verify_exit), "SAIL_TEST_DOCUMENT": document,
               "GITHUB_STEP_SUMMARY": str(self.run_dir / "summary.md")}
        with (self.run_dir / "stdout").open("w") as stdout, (self.run_dir / "stderr").open("w") as stderr:
            return subprocess.run([*shell, str(script)], cwd=self.run_dir, env=env, stdout=stdout, stderr=stderr,
                                  check=False).returncode

    def file(self, name: str) -> str:
        path = self.run_dir / name
        return path.read_text() if path.exists() else ""

    def reports(self) -> int:
        return sum(1 for line in self.file("calls").splitlines() if line.startswith("report "))

    def fail(self, label: str, message: str) -> Failure:
        detail = "".join(f"--- {self.run_dir / name}\n{self.file(name)}" for name in ("stdout", "stderr", "calls")
                         if (self.run_dir / name).exists())
        return Failure(f"ci report snippet ({label}): {message}\n{detail}")

    def check_source(self, source: Path) -> None:
        step = self.scratch / "step.sh"
        step.write_text(snippet(source.read_text()))
        if not step.read_text():
            raise self.fail(str(source), "no snippet running sail verify --output json found")
        wanted = sum(1 for line in step.read_text().splitlines() if line.startswith("sail report "))
        if wanted < 2:
            raise self.fail(str(source), "the snippet does not call sail report")
        real = bool(os.environ.get("SAIL_BIN"))
        for shell in SHELLS:
            # Verification failed: every report is written and the step fails
            # with `sail verify`'s own exit code.
            label = f"{source}, {' '.join(shell)}, failing"
            status = self.run(step, 101, str(FIXTURES / "failing.json"), shell)
            if status != 101:
                raise self.fail(label, f"step exit {status}, expected 101")
            if self.reports() != wanted:
                raise self.fail(label, f"{self.reports()} of {wanted} reports ran")
            if not self.file("summary.md"):
                raise self.fail(label, "no job summary was written")
            if real:
                if "## Sail verification: failed" not in self.file("summary.md").splitlines():
                    raise self.fail(label, "the summary does not say failed")
                if not any(line.startswith("::error file=") for line in self.file("stdout").splitlines()):
                    raise self.fail(label, "no error annotation on stdout")
            self.passed += 1
            # Verification passed: the step passes.
            label = f"{source}, {' '.join(shell)}, passing"
            status = self.run(step, 0, str(FIXTURES / "passing.json"), shell)
            if status != 0:
                raise self.fail(label, f"step exit {status}, expected 0")
            if self.reports() != wanted:
                raise self.fail(label, f"{self.reports()} of {wanted} reports ran")
            if real and "## Sail verification: passed" not in self.file("summary.md").splitlines():
                raise self.fail(label, "the summary does not say passed")
            self.passed += 1
            # `sail verify` failed without printing a document: `sail report`
            # cannot read one, and the step still fails.
            label = f"{source}, {' '.join(shell)}, no document"
            if self.run(step, 2, "", shell) == 0:
                raise self.fail(label, "the step passed although sail verify failed")
            self.passed += 1

    def check_control(self) -> None:
        """The shape this test exists to keep out stops at `sail verify` under `bash -e`."""
        old = self.scratch / "old.sh"
        old.write_text(CONTROL)
        status = self.run(old, 101, str(FIXTURES / "failing.json"), ("bash", "-e"))
        if status != 101:
            raise self.fail("control", f"step exit {status}, expected 101")
        if self.reports() != 0:
            raise self.fail("control", "the control snippet reached sail report under bash -e")
        self.passed += 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("sources", nargs="*", type=Path, help=f"Markdown sources (default: {', '.join(SOURCES)})")
    args = parser.parse_args(argv)
    sources = args.sources or [ROOT / source for source in SOURCES]
    with tempfile.TemporaryDirectory(prefix="sail-ci-snippet-") as temporary:
        runner = Runner(Path(temporary))
        try:
            for source in sources:
                runner.check_source(source)
            runner.check_control()
        except Failure as failure:
            print(failure, file=sys.stderr)
            return 1
    print(f"ci report snippet: {runner.passed} checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
