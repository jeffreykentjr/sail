#!/usr/bin/env python3
"""Lint every GitHub workflow with the pinned actionlint release.

actionlint also checks the inputs each workflow passes to the local GitHub
Action (action/action.yml) and, when shellcheck is installed, the shell in
every ``run:`` step. The release archive is downloaded with curl and checked
against its published SHA-256 before the linter runs, from the checkout root.

    scripts/check-workflows.py

Exit status: actionlint's (0 clean, 1 findings), 2 on an unpinned platform,
non-zero when the download or its digest check fails.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSION = "1.7.12"
# (uname -s, uname -m) -> (release platform, archive sha256)
PLATFORMS = {
    ("Linux", "x86_64"): ("linux_amd64", "8aca8db96f1b94770f1b0d72b6dddcb1ebb8123cb3712530b08cc387b349a3d8"),
}


def fetch(platform: str, sha256: str, work: Path) -> Path:
    """Download and verify the release archive; return the extracted linter."""
    archive = f"actionlint_{VERSION}_{platform}.tar.gz"
    path = work / archive
    subprocess.run(["curl", "-fsSL", "--retry", "3", "-o", str(path),
                    f"https://github.com/rhysd/actionlint/releases/download/v{VERSION}/{archive}"], check=True)
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != sha256:
        raise ValueError(f"{archive}: sha256 {actual}, expected {sha256}")
    with tarfile.open(path) as tar:
        tar.extract("actionlint", work, filter="data")
    return work / "actionlint"


def main(argv: list[str] | None = None) -> int:
    argparse.ArgumentParser(description=__doc__.splitlines()[0]).parse_args(argv)
    uname = os.uname()
    pin = PLATFORMS.get((uname.sysname, uname.machine))
    if pin is None:
        print(f"check-workflows: no pinned actionlint for {uname.sysname}-{uname.machine}", file=sys.stderr)
        return 2
    with tempfile.TemporaryDirectory() as work:
        try:
            linter = fetch(*pin, Path(work))
        except (subprocess.CalledProcessError, ValueError, KeyError, OSError) as error:
            print(f"check-workflows: {error}", file=sys.stderr)
            return 1
        return subprocess.run([str(linter), "-color"], cwd=ROOT, check=False).returncode


if __name__ == "__main__":
    sys.exit(main())
