#!/usr/bin/env python3
"""Pin the actual Rustup and proxy bytes for the two hosted cache controls.

Runner image updates may otherwise change their proof contexts between the
cold and restored runs of the GitHub Action jobs (.github/workflows/ci.yml).
Downloads the pinned rustup-init with curl, checks its SHA-256, installs it
with no default toolchain, disables self-update, then checks that the
``rustup``, ``cargo`` and ``rustc`` found on PATH are those exact bytes. This
is fixture setup only; Sail keeps its original runtime-identity checks.

    ci/pin-action-rustup.py

Exit status: 0 when pinned; non-zero on any download, digest or install failure.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

RUSTUP_VERSION = "1.29.0"
RUSTUP_SHA256 = "4acc9acc76d5079515b46346a485974457b5a79893cfb01112423c89aeb5aa10"
URL = f"https://static.rust-lang.org/rustup/archive/{RUSTUP_VERSION}/x86_64-unknown-linux-gnu/rustup-init"
PROXIES = ("rustup", "cargo", "rustc")


class PinError(Exception):
    """A download, digest or installation check failed."""


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_digest(path: Path) -> None:
    actual = sha256(path)
    if actual != RUSTUP_SHA256:
        raise PinError(f"{path}: sha256 {actual}, expected {RUSTUP_SHA256}")
    print(f"{path}: OK")


def pin(work: Path) -> None:
    cargo_home = Path(os.environ.get("CARGO_HOME") or Path.home() / ".cargo")
    init = work / "rustup-init"
    subprocess.run(["curl", "--proto", "=https", "--tlsv1.2", "--fail", "--silent", "--show-error",
                    "--location", URL, "-o", str(init)], check=True)
    check_digest(init)
    init.chmod(0o755)
    subprocess.run([str(init), "-y", "--no-modify-path", "--profile", "minimal",
                    "--default-toolchain", "none"],
                   env=dict(os.environ, RUSTUP_INIT_SKIP_PATH_CHECK="yes"), check=True)
    rustup = cargo_home / "bin/rustup"
    subprocess.run([str(rustup), "set", "auto-self-update", "disable"], check=True)
    for proxy in PROXIES:
        found = shutil.which(proxy)
        if found is None:
            raise PinError(f"{proxy} is not on PATH")
        check_digest(Path(found))
    subprocess.run([str(rustup), "--version"], check=True)


def main(argv: list[str] | None = None) -> int:
    argparse.ArgumentParser(description=__doc__.splitlines()[0]).parse_args(argv)
    try:
        with tempfile.TemporaryDirectory() as work:
            pin(Path(work))
    except PinError as error:
        print(f"pin-action-rustup: {error}", file=sys.stderr)
        return 1
    except subprocess.CalledProcessError as error:
        print(f"pin-action-rustup: {error}", file=sys.stderr)
        return error.returncode or 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
