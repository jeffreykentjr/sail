#!/usr/bin/env python3
"""Replay query.smt2 into the pinned Z3 N times and tally the replies.

Each run's line holds its rlimit-count replies and its check-sat answers;
the lines are counted `uniq -c` style. A run that fails, or that reports no
rlimit-count or no answer, ends the repro with status 1. See README.md.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("z3", help="the pinned Z3 binary")
    parser.add_argument("runs", nargs="?", type=int, default=20)
    options = parser.parse_args()
    lines = []
    status = 0
    for _ in range(options.runs):
        with open(HERE / "query.smt2", "rb") as query:
            run = subprocess.run([options.z3, "-smt2", "-in"], stdin=query, stdout=subprocess.PIPE,
                                 text=True)
        counts = [m.group(1) for m in re.finditer(r"rlimit-count +([0-9]+)", run.stdout)]
        answers = [line for line in run.stdout.splitlines() if line in ("sat", "unsat", "unknown")]
        if run.returncode or not counts or not answers:
            status = run.returncode or 1
            break
        lines.append(f"rlimit-counts: {' '.join(counts)} | answers: {' '.join(answers)}")
    for line, n in sorted(Counter(lines).items()):
        print(f"{n:7d} {line}")
    return status


if __name__ == "__main__":
    sys.exit(main())
