#!/usr/bin/env python3
"""Run the pinned Verus on examples/syntax.rs N times and count the Z3 byte streams.

A logging wrapper, put in front of the install's Z3 through VERUS_Z3_PATH,
records the exact bytes each solver process receives. Each run's digest is
taken over the sorted SHA-256 prefixes of its solver inputs; the distinct
run digests are counted `uniq -c` style. See README.md.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

# The wrapper tees stdin to streams/<pid>.smt2 while forwarding it, so Verus
# still talks to the solver interactively.
WRAPPER = '''import os, subprocess, sys
z3 = subprocess.Popen([{z3!r}, *sys.argv[1:]], stdin=subprocess.PIPE)
with open(os.path.join({streams!r}, f"{{os.getpid()}}.smt2"), "wb") as log:
    while True:
        chunk = os.read(0, 65536)
        if not chunk:
            break
        log.write(chunk)
        log.flush()
        try:
            z3.stdin.write(chunk)
            z3.stdin.flush()
        except BrokenPipeError:
            break
try:
    z3.stdin.close()
except BrokenPipeError:
    pass
sys.exit(z3.wait())
'''


def run_digest(streams: Path) -> str:
    inputs = sorted(hashlib.sha256(f.read_bytes()).hexdigest()[:16] for f in streams.glob("*.smt2"))
    return hashlib.sha1("".join(d + "\n" for d in inputs).encode()).hexdigest()[:16]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("install", help="the Verus install directory")
    parser.add_argument("source", help="the Verus source directory")
    parser.add_argument("runs", nargs="?", type=int, default=6)
    options = parser.parse_args()
    work = Path(tempfile.mkdtemp())
    streams = work / "streams"
    try:
        wrapper = work / "z3"
        wrapper.write_text(f"#!{sys.executable}\n"
                           + WRAPPER.format(z3=f"{options.install}/z3", streams=str(streams)))
        wrapper.chmod(0o755)
        env = dict(os.environ, VERUS_Z3_PATH=str(wrapper))
        digests = []
        for _ in range(options.runs):
            streams.mkdir(parents=True, exist_ok=True)
            subprocess.run([f"{options.install}/verus", "--crate-type=lib",
                            f"{options.source}/examples/syntax.rs"], env=env,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            digests.append(run_digest(streams))
            shutil.rmtree(streams)
        for digest, n in sorted(Counter(digests).items()):
            print(f"{n:7d} {digest}")
        return 0
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
