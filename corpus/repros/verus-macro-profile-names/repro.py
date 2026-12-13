#!/usr/bin/env python3
"""Verify one crate with Verus's proc-macro crates at opt-level 0 and 3 and compare SMT logs.

The opt-level is set with [profile.dev.build-override]. VERUS_SOURCE is a
built Verus source tree (its `source` directory: target-verus/release, vstd,
builtin, builtin_macros and z3). Prints each run's last "verification
results" line, then "SMT logs identical" or the differing files and the first
lines of the root module's difference.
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

MANIFEST = """[package]
name = "vi_macro_profile"
version = "0.1.0"
edition = "2021"

[dependencies]
vstd = {{ path = "{src}/vstd", default-features = false, features = ["std"] }}
verus_builtin = {{ path = "{src}/builtin" }}
verus_builtin_macros = {{ path = "{src}/builtin_macros" }}

[package.metadata.verus]
verify = true

[profile.dev.build-override]
opt-level = {opt}
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", metavar="VERUS_SOURCE")
    parser.add_argument("work", metavar="WORK_DIR", nargs="?", help="default: a new temporary directory")
    options = parser.parse_args()
    src = os.path.abspath(options.source)
    if not os.path.isdir(src):
        print(f"{options.source}: not a directory", file=sys.stderr)
        return 1
    work = Path(options.work or tempfile.mkdtemp())
    for opt in (0, 3):
        out = work / f"o{opt}"
        shutil.rmtree(out, ignore_errors=True)
        (out / "proj/src").mkdir(parents=True)
        (out / "proj/Cargo.toml").write_text(MANIFEST.format(src=src, opt=opt))
        shutil.copy(HERE / "lib.rs", out / "proj/src/lib.rs")
        env = dict(os.environ, VERUS_Z3_PATH=f"{src}/z3", CARGO_TARGET_DIR=str(out / "target"))
        with open(out / "out.txt", "wb") as sink:
            run = subprocess.run([f"{src}/target-verus/release/cargo-verus", "verus", "verify", "-p",
                                  "vi_macro_profile", "--", "--log", "smt", "--log-dir", str(out / "log")],
                                 cwd=out / "proj", env=env, stdout=sink, stderr=subprocess.STDOUT)
        if run.returncode:
            return run.returncode
        results = [line for line in (out / "out.txt").read_text(errors="replace").splitlines()
                   if "verification results" in line]
        if not results:
            return 1
        print(results[-1], flush=True)
    logs = subprocess.run(["diff", "-r", "-q", str(work / "o0/log"), str(work / "o3/log")])
    if logs.returncode == 0:
        print("SMT logs identical")
    else:
        root = "log/vi_macro_profile/root.smt2"
        diff = subprocess.run(["diff", str(work / "o0" / root), str(work / "o3" / root)],
                              capture_output=True, text=True)
        print("".join(line + "\n" for line in diff.stdout.splitlines()[:6]), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
