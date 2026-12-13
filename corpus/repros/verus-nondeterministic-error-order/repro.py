#!/usr/bin/env python3
"""Run the pinned Verus on test.rs N times and count the distinct stderr outputs.

Each run uses the given --num-threads. Prints one line per distinct stderr,
`uniq -c` style: the run count and the first 16 hex digits of the stderr's
SHA-256. See README.md.
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("install", help="the Verus install directory")
    parser.add_argument("runs", nargs="?", type=int, default=12)
    parser.add_argument("threads", nargs="?", default="8", help="--num-threads (default 8)")
    options = parser.parse_args()
    work = Path(tempfile.mkdtemp())
    try:
        shutil.copy(HERE / "test.rs", work / "test.rs")
        digests = []
        for _ in range(options.runs):
            run = subprocess.run([f"{options.install}/verus", "--crate-type=lib", "--num-threads",
                                  options.threads, "test.rs"], cwd=work, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.PIPE)
            digests.append(hashlib.sha256(run.stderr).hexdigest()[:16])
        for digest, n in sorted(Counter(digests).items()):
            print(f"{n:7d} {digest}")
        return 0
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
