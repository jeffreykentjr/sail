#!/usr/bin/env python3
"""Verify before.rs and after.rs and compare module m2's SMT log.

after.rs adds one function to module m1. Both are verified with
--log smt, and m2's SMT log is compared without its `;;` comment lines. m2 is
unchanged, so its solver input should be too. Prints "m2 identical", or
"m2 differs:" with the first four differing closure lines and exits 1. See
README.md.
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("install", help="the Verus install directory")
    install = parser.parse_args().install
    work = Path(tempfile.mkdtemp())
    try:
        logs = {}
        for version in ("before", "after"):
            run = work / version
            run.mkdir(parents=True)
            # The same file name, so both runs compile the same crate name.
            shutil.copy(HERE / f"{version}.rs", run / "repro.rs")
            verus = subprocess.run([f"{install}/verus", "repro.rs", "--log", "smt", "--log-dir", "logs"],
                                   cwd=run, stdout=subprocess.DEVNULL)
            if verus.returncode:
                return verus.returncode
            text = (run / "logs/m2.smt2").read_text()
            logs[version] = work / f"{version}.m2.smt2"
            logs[version].write_text("".join(line for line in text.splitlines(keepends=True)
                                             if not re.match(r" *;;", line)))
        if logs["before"].read_bytes() == logs["after"].read_bytes():
            print("m2 identical")
            return 0
        print("m2 differs:", flush=True)
        diff = subprocess.run(["diff", str(logs["before"]), str(logs["after"])], capture_output=True,
                              text=True)
        print("".join([line + "\n" for line in diff.stdout.splitlines()
                       if "anonymous_closure" in line][:4]), end="")
        return 1
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
