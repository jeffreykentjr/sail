#!/usr/bin/env python3
"""Show that files read only by Verus's verification phase are missing from dep-info.

The files are a `#[cfg(verus_keep_ghost)]` module (ghost.rs) and an
`include!` inside a proof (value.rs) (VI-0037). For each file: verify, edit
it so the proof fails, and verify again in the same target and in a new one,
printing each exit status and error count and how often the final dep-info
names the file. With SAIL, also run `SAIL verify --output json` before and
after the edit and print a summary of its result.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent

# The edit that makes each file's proof fail: the first match on each line.
EDITS = {"value.rs": ("2", "3"), "ghost.rs": ("1 + 1 == 2", "1 + 1 == 3")}


def run_to(command: list[str], cwd: Path, out: Path, err: Path | None = None,
           env: dict[str, str] | None = None) -> int:
    with open(out, "wb") as stdout, open(err or os.devnull, "wb") as stderr:
        return subprocess.run(command, cwd=cwd, env=env, stdout=stdout,
                              stderr=stderr if err else subprocess.STDOUT).returncode


def failures(path: Path) -> int:
    return sum(line.startswith("error") for line in path.read_text(errors="replace").splitlines())


def sail_summary(path: Path) -> str:
    try:
        result = json.loads(path.read_text())
        target = [t for t in result["targets"] if t["requested"]][0]
        return (f"currentness {result['currentness']} reused {target['reused']} complete "
                f"{target['complete']} verifier_invocations {result['execution']['verifier_invocations']}")
    except (OSError, ValueError, KeyError, IndexError, TypeError) as error:
        print(f"{path}: {error!r}", file=sys.stderr)
        return ""


def named(dep_infos: list[Path], file: str) -> str:
    counts = [sum(f"src/{file}" in line for line in d.read_text(errors="replace").splitlines())
              for d in dep_infos]
    if len(counts) == 1:
        return str(counts[0])
    return "+".join(f"{d}:{c}" for d, c in zip(dep_infos, counts))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("cargo_verus", metavar="CARGO_VERUS")
    parser.add_argument("sail", metavar="SAIL", nargs="?", default="", help="optional: a sail binary")
    parser.add_argument("work", metavar="WORK_DIR", nargs="?", help="default: a new temporary directory")
    options = parser.parse_args()
    cargo_verus, sail = options.cargo_verus, options.sail
    work = Path(options.work or tempfile.mkdtemp())
    work.mkdir(parents=True, exist_ok=True)
    for file, (old, new) in EDITS.items():
        top = work / file
        shutil.rmtree(top, ignore_errors=True)
        top.mkdir(parents=True)
        made = subprocess.run([cargo_verus, "verus", "new", "--lib", "ghost_files"], cwd=top,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if made.returncode:
            return 1
        crate = top / "ghost_files"
        for source in ("lib.rs", "ghost.rs", "value.rs"):
            shutil.copy(HERE / source, crate / "src" / source)
        sail_env = dict(os.environ, SAIL_CACHE_DIR=str(top / "cache"))
        verify = [cargo_verus, "verus", "verify", "--target-dir"]
        print(f"== {file}", flush=True)
        code = run_to([*verify, str(top / "target")], crate, top / "plain-1.txt")
        print(f"   plain, original:            exit {code}, errors {failures(top / 'plain-1.txt')}")
        dep_infos = sorted((top / "target/debug/deps").glob("ghost_files-*.d"))
        print(f"   final dep-info names {file}: {named(dep_infos, file)}", flush=True)
        if sail:
            code = run_to([sail, "verify", "--output", "json"], crate, top / "sail-1.json",
                          top / "sail-1.err", sail_env)
            print(f"   sail, original:             exit {code}, {sail_summary(top / 'sail-1.json')}",
                  flush=True)
        edited = crate / "src" / file
        edited.write_text("".join(line.replace(old, new, 1)
                                  for line in edited.read_text().splitlines(keepends=True)))
        code = run_to([*verify, str(top / "target")], crate, top / "plain-2.txt")
        print(f"   plain, edited, same target: exit {code}, errors {failures(top / 'plain-2.txt')}",
              flush=True)
        code = run_to([*verify, str(top / "fresh")], crate, top / "plain-3.txt")
        print(f"   plain, edited, new target:  exit {code}, errors {failures(top / 'plain-3.txt')}",
              flush=True)
        if sail:
            code = run_to([sail, "verify", "--output", "json"], crate, top / "sail-2.json",
                          top / "sail-2.err", sail_env)
            print(f"   sail, edited:               exit {code}, {sail_summary(top / 'sail-2.json')}",
                  flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
