#!/usr/bin/env python3
"""Show that a variable read only in ghost code is missing from the crate's dep-info.

Because of it, Cargo-Verus keeps a verified crate fresh after the variable
changes (VI-0036). The repro creates a crate with lib.rs, verifies it with
ORDINARY_PROOF_FLAG set into a new target, prints the final dep-info's
environment, then verifies with the flag removed in the same target and in
a new one, printing each exit status and assertion-failure count.
CARGO_VERUS is the pinned stock `cargo-verus`, or Sail's fork.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def verify(cargo_verus: str, crate: Path, work: Path, target: Path, flag: str | None) -> None:
    env = {k: v for k, v in os.environ.items() if k != "ORDINARY_PROOF_FLAG"}
    if flag is not None:
        env["ORDINARY_PROOF_FLAG"] = flag
    out = work / "out.txt"
    with open(out, "wb") as sink:
        run = subprocess.run([cargo_verus, "verus", "verify", "--target-dir", str(target)], cwd=crate,
                             env=env, stdout=sink, stderr=subprocess.STDOUT)
    failures = sum("assertion failed" in line for line in out.read_text(errors="replace").splitlines())
    print(f"   exit {run.returncode}, assertion failures: {failures}", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("cargo_verus", metavar="CARGO_VERUS")
    parser.add_argument("work", metavar="WORK_DIR", nargs="?", help="default: a new temporary directory")
    options = parser.parse_args()
    work = Path(options.work or tempfile.mkdtemp())
    work.mkdir(parents=True, exist_ok=True)
    for name in ("ghost_env", "target", "fresh"):
        shutil.rmtree(work / name, ignore_errors=True)
    new = subprocess.run([options.cargo_verus, "verus", "new", "--lib", "ghost_env"], cwd=work,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if new.returncode:
        return 1
    crate = work / "ghost_env"
    shutil.copy(HERE / "lib.rs", crate / "src/lib.rs")

    print("1. flag present, new target:", flush=True)
    verify(options.cargo_verus, crate, work, work / "target", "7")
    print("   final dep-info environment:")
    for dep_info in sorted((work / "target/debug/deps").glob("ghost_env-*.d")):
        for line in dep_info.read_text(errors="replace").splitlines():
            if line.startswith("# env-dep:"):
                print(f"     {line}")
    print("2. flag removed, same target:", flush=True)
    verify(options.cargo_verus, crate, work, work / "target", None)
    print("3. flag removed, new target:", flush=True)
    verify(options.cargo_verus, crate, work, work / "fresh", None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
