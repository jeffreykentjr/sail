#!/usr/bin/env python3
"""Smoke-test one release archive in a fresh directory (docs/releasing.md).

    scripts/release-smoke.py ARCHIVE

Checks ARCHIVE against ARCHIVE.sha256 (`shasum -a 256 -c`), unpacks it with
scripts/release-shipped.py, and with an empty SAIL_CACHE_DIR checks that
`sail engine status` selects the bundled Verus runtime, that `sail verify`
succeeds on a new project written as the README's First verification says,
and that one `sail repair-check` through the engine is accepted. Needs the
user prerequisites only: rustup and the Rust toolchain Verus pins, including
its complete rust-src component for this proof-bundle archive. No Verus
installation is used (ADR 0043): PATH is checked to hold no `cargo-verus`,
and SAIL_VERUS_BUILD and SAIL_CARGO_VERUS are unset.

The release helper runs under SAIL_RELEASE_PYTHON (default python3), which
must be Python 3.12 or newer; installed Sail does not invoke Python. Works in
a new directory under /tmp, which it keeps and names. Exit 0 on a pass,
otherwise the failing step's status (1 for a failed check).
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
UNSET = ("SAIL_VERUS_BUILD", "SAIL_ENGINE_BUILD", "SAIL_CARGO_VERUS", "SAIL_VSTD_BOUNDARY_RESEARCH",
         "SAIL_VSTD_BOUNDARY_LOCAL", "SAIL_SHIPPED_RECORD", "SAIL_SHIPPED_DEPS", "SAIL_RETAINED_CONTENT_RESEARCH")
VERSION_CHECK = ("import sys; sys.exit(0 if sys.version_info >= (3, 12) else "
                 "\"release tooling requires Python 3.12 or newer; set SAIL_RELEASE_PYTHON\")")
LIB_RS = """use vstd::prelude::*;

verus! {

pub fn max(a: u32, b: u32) -> (r: u32)
    ensures r >= a, r >= b, r == a || r == b,
{ if a > b { a } else { b } }

pub proof fn lemma(x: int) ensures x + 0 == x { }

} // verus!
"""


class Failed(Exception):
    def __init__(self, code: int, message: str = "") -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
    sys.stdout.flush()
    result = subprocess.run(command, text=True, check=False, **kwargs)  # type: ignore[call-overload]
    if result.returncode != 0:
        raise Failed(result.returncode)
    return result


def check_repair(path: Path) -> None:
    value = json.loads(path.read_text())
    batch = value["batch"]
    full = batch["full"]
    if batch.get("engine_fault") is not None or batch.get("selection_error") is not None:
        raise Failed(1, f"release-smoke: repair-check did not run cleanly: {batch}")
    if (full.get("engine") or {}).get("name") != "interactive":
        raise Failed(1, f"release-smoke: repair-check used another engine: {full.get('engine')}")
    if value["accepted"] is not True:
        raise Failed(1, "release-smoke: repair not accepted: currentness " + full["currentness"])
    print("repair-check: accepted through the bundled engine")


def smoke(archive_arg: str) -> None:
    python = os.environ.get("SAIL_RELEASE_PYTHON") or "python3"
    run([python, "-c", VERSION_CHECK])
    helper = str(HERE / "release-shipped.py")
    archive = Path(archive_arg).parent.resolve() / Path(archive_arg).name
    for name in UNSET:
        os.environ.pop(name, None)
    if shutil.which("cargo-verus"):
        raise Failed(1, "release-smoke: remove cargo-verus from PATH; the archive must work without it")
    # A short path: the job socket lives under SAIL_CACHE_DIR, and macOS's
    # default TMPDIR makes it longer than a Unix socket path allows (SAIL0810).
    # Native dependency snapshots require canonical owned cache/output paths.
    work = Path(tempfile.mkdtemp(prefix="sail-smoke.", dir="/tmp")).resolve()
    print(f"release-smoke: working in {work}", flush=True)

    run(["shasum", "-a", "256", "-c", f"{archive.name}.sha256"], cwd=archive.parent)
    release = run([python, "-B", helper, "unpack", str(archive), "--destination", str(work)],
                  stdout=subprocess.PIPE).stdout.rstrip("\n")
    sail = f"{release}/bin/sail"
    os.environ["SAIL_CACHE_DIR"] = str(work / "cache")
    with (work / "prerequisites.json").open("w") as out:
        run([python, "-B", helper, "prerequisites", release], stdout=out)
    run([sail, "--version"])

    status = run([sail, "engine", "status", "--output", "json"], stdout=subprocess.PIPE).stdout.rstrip("\n")
    if f'"build":"{release}/engine/' not in status:
        raise Failed(1, f"release-smoke: sail did not select the bundled runtime: {status}")
    print("verus: bundled runtime selected")

    # The README's new-project steps (First verification).
    run([sail, "new", "--lib", "demo"], cwd=work)
    demo = work / "demo"
    with (work / "first-verify.json").open("w") as out:
        run([sail, "verify", "--locked", "--output", "json"], cwd=demo, stdout=out)
    run([python, "-B", helper, "first-use", release, "--report", str(work / "first-verify.json")], cwd=demo)
    print("verify: admitted release proof served")

    # A function to repair: the project's own lib.rs, with real specifications.
    (demo / "src/lib.rs").write_text(LIB_RS)
    run([sail, "verify"], cwd=demo)
    print("verify (edited): ok")

    # Exit 0 is acceptance and 1 rejection; the document says why.
    with (work / "repair.json").open("w") as out:
        sys.stdout.flush()
        code = subprocess.run([sail, "repair-check", "--package", "demo", "--lib", "--function", "demo::max",
                               "--engine", "interactive", "--output", "json"], cwd=demo, stdout=out,
                              check=False).returncode
    if code not in (0, 1):
        raise Failed(1, f"release-smoke: repair-check exited {code}")
    check_repair(work / "repair.json")
    print(f"release-smoke: pass ({work})")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("archive", help="the release archive; ARCHIVE.sha256 must sit beside it")
    args = parser.parse_args(argv)
    try:
        smoke(args.archive)
    except Failed as failed:
        if failed.message:
            print(failed.message, file=sys.stderr)
        return failed.code
    return 0


if __name__ == "__main__":
    sys.exit(main())
