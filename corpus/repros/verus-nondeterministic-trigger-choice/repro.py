#!/usr/bin/env python3
"""Run the pinned Verus on examples/guide/traits.rs N times and report triggers.

Each run uses --log smt-transcript. Per run, the repro digests the bytes sent
to Z3 and lists the automatically chosen triggers of the triangle-inequality
quantifier `forall |x, y, z| x.dist(y) <= x.dist(z) + z.dist(y)`, then counts
the distinct lines `uniq -c` style. VERUS_Z3_PATH, when set, names the Z3
(default: the install's). A failed run ends the repro. See README.md.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

PATTERN = re.compile(r":pattern \(\(traits!Distance\.dist\.\? Self%&\. Self%& (\w)\$ (\w)\$\)")


def summary(transcript: Path) -> str:
    raw = transcript.read_bytes()
    # Only the bytes sent to Z3: drop the transcript's response sections.
    sent = b"".join(part.split(b";;;<<<\n", 1)[0] for part in raw.split(b";;;>>> QUERY\n")[1:])
    pairs = PATTERN.findall(sent.decode(errors="replace"))
    return f"{hashlib.sha256(sent).hexdigest()[:16]} {' '.join(a + b for a, b in pairs)}"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("install", help="the Verus install directory")
    parser.add_argument("source", help="the Verus source directory")
    parser.add_argument("runs", nargs="?", type=int, default=6)
    options = parser.parse_args()
    work = Path(tempfile.mkdtemp())
    env = dict(os.environ, VERUS_Z3_PATH=os.environ.get("VERUS_Z3_PATH") or f"{options.install}/z3")
    lines: list[str] = []
    status = 0
    try:
        for i in range(1, options.runs + 1):
            run = subprocess.run([f"{options.install}/verus", "--crate-type=lib",
                                  f"{options.source}/examples/guide/traits.rs", "--log-dir", str(work / str(i)),
                                  "--log", "smt-transcript"], env=env, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
            if run.returncode:
                status = run.returncode
                break
            lines.append(summary(work / str(i) / "root.smt_transcript"))
        for line, n in sorted(Counter(lines).items()):
            print(f"{n:7d} {line}")
        return status
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
