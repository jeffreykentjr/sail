#!/usr/bin/env python3
"""Run Verus on test.rs N times with --output-json --time and count timing orders.

For each run, digests the names (not the times) in the timing report's
module and function lists, and prints one line per distinct order, `uniq -c`
style: the run count and the first 16 hex digits of the SHA-256 of the
names as JSON. A run whose output is not a timing report gets the digest of
nothing and ends the repro with status 1. See README.md.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent


def names(output: bytes) -> str:
    times = json.loads(output)["times-ms"]
    run = times["smt"]["smt-run-module-times"]
    return json.dumps([[m["module"] for m in times["total-verify-module-times"]],
                       [m["module"] for m in run],
                       [[f["function"] for f in m["function-breakdown"]] for m in run]]) + "\n"


def report(digests: list[str]) -> None:
    for digest, n in sorted(Counter(digests).items()):
        print(f"{n:7d} {digest}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("install", help="the Verus install directory")
    parser.add_argument("runs", nargs="?", type=int, default=10)
    options = parser.parse_args()
    work = Path(tempfile.mkdtemp())
    try:
        shutil.copy(HERE / "test.rs", work / "test.rs")
        digests = []
        for i in range(1, options.runs + 1):
            run = subprocess.run([f"{options.install}/verus", "--crate-type=lib", "--output-json",
                                  "--time", "test.rs"], cwd=work, stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL)
            (work / f"out-{i}.json").write_bytes(run.stdout)
            try:
                text = names(run.stdout)
            except (ValueError, KeyError, TypeError) as error:
                print(f"out-{i}.json: {error!r}", file=sys.stderr)
                digests.append(hashlib.sha256(b"").hexdigest()[:16])
                report(digests)
                return 1
            digests.append(hashlib.sha256(text.encode()).hexdigest()[:16])
        report(digests)
        return 0
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
