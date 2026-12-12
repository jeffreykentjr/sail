#!/usr/bin/env python3
"""Local native installed controls for the expansion lanes; deliberately not a required CI gate.

    SAIL_ENGINE_BUILD=... ci/qualify-expansion.py EVIDENCE_DIR

Builds the release `sail`, then runs three lanes against it and the
validated runtime (SAIL_ENGINE_BUILD): ci/test-standalone-repair.py (with
the `verus` on PATH as stock), ci/test-preparation.py and
ci/test-project-budget.py, in a scratch directory under /tmp. Whatever
happens, every lane's raw streams and sources are copied to EVIDENCE_DIR
(caches excluded), with each lane's daemon log and preparation worker
stderr as LANE-daemon.log and LANE-worker.stderr. Exits with the first
failing command's status.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LANES = ("repair", "preparation", "budget")


def capture(work: Path, out: Path) -> None:
    """Keep raw streams/sources outside caches, including unsuccessful attempts."""
    try:
        shutil.copytree(work, out, symlinks=True, dirs_exist_ok=True, ignore=shutil.ignore_patterns("cache"))
    except OSError as error:
        print(f"qualify-expansion: {error}", file=sys.stderr)
    for lane in LANES:
        cache = work / lane / "cache"
        if (cache / "daemon.log").is_file():
            shutil.copyfile(cache / "daemon.log", out / f"{lane}-daemon.log")
        for worker in (cache / "results/projects/jobs/preparation/stderr", cache / "projects/jobs/preparation/stderr"):
            if worker.is_file():
                shutil.copyfile(worker, out / f"{lane}-worker.stderr")


def run(work: Path, runtime: str) -> None:
    subprocess.run(["cargo", "build", "--release", "--locked", "-p", "sail-solve", "-p", "sail-shim"], cwd=ROOT,
                   check=True)
    sail = str(ROOT / "target/release/sail")
    lanes = [
        ["ci/test-standalone-repair.py", "--sail", sail, "--stock", shutil.which("verus") or "", "--runtime", runtime,
         "--out", f"{work}/repair"],
        ["ci/test-preparation.py", "--sail", sail, "--runtime", runtime, "--out", f"{work}/preparation"],
        ["ci/test-project-budget.py", "--sail", sail, "--runtime", runtime, "--out", f"{work}/budget"],
    ]
    for lane in lanes:
        subprocess.run(["python3", *lane], cwd=ROOT, check=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("out", type=Path, metavar="EVIDENCE_DIR")
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    out = args.out.resolve()
    runtime = os.environ.get("SAIL_ENGINE_BUILD", "")
    if not runtime:
        print("qualify-expansion: SAIL_ENGINE_BUILD: requires validated runtime", file=sys.stderr)
        return 1
    work = Path(tempfile.mkdtemp(prefix="sail-expansion.", dir="/tmp"))
    try:
        run(work, runtime)
    except subprocess.CalledProcessError as error:
        return error.returncode or 1
    finally:
        capture(work, out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
