#!/usr/bin/env python3
"""Build a release-shaped Linux archive of this commit's Sail for the GitHub Action's hosted test.

    ci/github-action-archive.py E2E_BIN_TAR OUT_DIR

Used by the ``action-*`` jobs in .github/workflows/ci.yml, which install the
archive through the action's ``archive`` input. CI never builds the engine
runtime or a release (ADR 0013), so the archive is the newest published
release (or ``SAIL_ACTION_BASE_RELEASE``), renamed to this commit's version,
with bin/sail, bin/sail-z3 and bin/sail-kani-supervise replaced by (or added
from) the ones ``ci/run.py e2e-build`` built. That release must bundle the
engine runtime this commit pins: the script refuses otherwise (after a
re-pin, until the next release). The release index (release-files.json)
binds the published bin/sail, so Sail declines the archive's shipped vstd
proof and verifies vstd itself, as for any unqualified installation. This is
test packaging only; it is never published.

Downloads with ``gh release``. Prints the archive's path; writes it and its
``.sha256`` to OUT_DIR. Exit status non-zero on any check failure.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGET = "x86_64-unknown-linux-gnu"
BINARIES = ("sail", "sail-z3", "sail-kani-supervise")


class ArchiveError(Exception):
    """A check on the inputs failed."""


def workspace_version(cargo_toml: Path) -> str:
    """The first ``version = "..."`` line of the workspace manifest."""
    for line in cargo_toml.read_text().splitlines():
        match = re.fullmatch(r'version = "(.*)"', line)
        if match:
            return match.group(1)
    raise ArchiveError(f"no version in {cargo_toml}")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_sums(directory: Path, sums: str) -> None:
    """``sha256sum -c`` of the file ``sums`` in ``directory``."""
    for line in (directory / sums).read_text().splitlines():
        digest, name = line.split(None, 1)
        name = name.lstrip("*")
        if not (directory / name).is_file() or sha256(directory / name) != digest:
            raise ArchiveError(f"{directory / name}: checksum mismatch")


def gh(*args: str) -> str:
    return subprocess.run(["gh", *args], check=True, stdout=subprocess.PIPE, text=True).stdout


def build(binaries: Path, out: Path, work: Path) -> Path:
    version = workspace_version(ROOT / "Cargo.toml")
    # In CI this is the repository the workflow runs in, under whichever owner.
    repository = os.environ.get("GITHUB_REPOSITORY") or "jeffreykentjr/sail"
    base = os.environ.get("SAIL_ACTION_BASE_RELEASE") or gh(
        "release", "list", "--repo", repository, "--exclude-drafts", "--exclude-pre-releases",
        "--limit", "1", "--json", "tagName", "--jq", ".[0].tagName").strip()
    base = base.removeprefix("v")
    published = f"sail-{base}-{TARGET}"
    name = f"sail-{version}-{TARGET}"

    for directory in (work / "bin", work / "download", out):
        directory.mkdir(parents=True, exist_ok=True)
    with tarfile.open(binaries) as tar:
        tar.extractall(work / "bin", filter="tar")
    check_sums(work / "bin", "e2e-bin.sha256")
    reported = subprocess.run([str(work / "bin/sail"), "--version"], check=True,
                              stdout=subprocess.PIPE, text=True).stdout.strip()
    if reported != f"sail {version}":
        raise ArchiveError(f"built {reported}, not sail {version}")

    gh("release", "download", f"v{base}", "--repo", repository, "--dir", str(work / "download"),
       "--pattern", f"{published}.tar.gz", "--pattern", f"{published}.tar.gz.sha256")
    check_sums(work / "download", f"{published}.tar.gz.sha256")
    with tarfile.open(work / "download" / f"{published}.tar.gz") as tar:
        tar.extractall(work, filter="tar")
    if published != name:
        (work / published).rename(work / name)
    tree = work / name

    # Same engine runtime as this commit pins, by the pinned manifest digest.
    index = json.loads((tree / "release-files.json").read_bytes())
    pin = json.loads((ROOT / "engine/verus/artifact-linux.json").read_bytes())
    if index["proof"]["runtime_manifest_sha256"] != pin["manifest_sha256"]:
        raise ArchiveError("the newest release bundles another engine runtime than this commit pins")

    for binary in BINARIES:
        shutil.copyfile(work / "bin" / binary, tree / "bin" / binary)
        (tree / "bin" / binary).chmod(0o755)

    def owned_by_root(info: tarfile.TarInfo) -> tarfile.TarInfo:
        info.uid = info.gid = 0
        info.uname = info.gname = ""
        return info

    archive = out / f"{name}.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(tree, arcname=name, filter=owned_by_root)
    (out / f"{name}.tar.gz.sha256").write_text(f"{sha256(archive)}  {name}.tar.gz\n")
    return archive


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0],
                                     usage="ci/github-action-archive.py E2E_BIN_TAR OUT_DIR")
    parser.add_argument("binaries", type=Path, help="the e2e-bin.tar `ci/run.py e2e-build` wrote")
    parser.add_argument("out", type=Path, help="directory for the archive and its .sha256")
    args = parser.parse_args(argv)
    try:
        with tempfile.TemporaryDirectory() as work:
            print(build(args.binaries, args.out, Path(work)))
    except (ArchiveError, OSError, KeyError, ValueError) as error:
        print(f"github-action-archive: {error}", file=sys.stderr)
        return 1
    except subprocess.CalledProcessError as error:
        print(f"github-action-archive: {error}", file=sys.stderr)
        return error.returncode or 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
