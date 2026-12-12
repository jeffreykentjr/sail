#!/usr/bin/env python3
"""Scan every file of an unpacked runtime archive for host paths before it is
published (scripts/build-macos-runtime.sh, docs/releasing.md).

    scripts/scan-host-paths.py [--stock-builtin-namespace macos|linux] DIR [TOKEN...]

Searches the complete bytes of each regular file, and the target of each
symbolic link, for `/Users/`, `/home/` and every TOKEN (fixed strings). It
fails closed: any entry it cannot enumerate or read, any other file type and
an empty tree are errors, never a clean result.

With --stock-builtin-namespace, the three runtime metadata files under
verus/source/target-verus/release (libverus_builtin.rlib, libvstd.rlib,
vstd.vir) are checked for `/Users/` and `/home/` after
scripts/mask-stock-builtin-namespace.py masks that platform's public CI home
prefix (ADR 0112); explicit TOKENs still scan their original bytes.

Exit status: 0 clean, 1 at least one hit (each printed as `scan: TOKEN in
PATH`), 2 the scan could not be completed.
"""

from __future__ import annotations

import os
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import BinaryIO, NoReturn

HERE = Path(__file__).resolve().parent
HOMES = ("/Users/", "/home/")
SCOPES = ("macos", "linux")
SCOPED = {f"verus/source/target-verus/release/{name}" for name in ("libverus_builtin.rlib", "libvstd.rlib",
                                                                     "vstd.vir")}
CHUNK = 1024 * 1024
USAGE = f"usage: {sys.argv[0]} [--stock-builtin-namespace macos|linux] DIR [TOKEN...]"


class Incomplete(Exception):
    """The scan could not be completed."""


def fail(message: str) -> NoReturn:
    raise Incomplete(message)


def open_regular(path: Path) -> BinaryIO:
    return path.open("rb")


def found(path: Path, tokens: list[str], label: str) -> set[str]:
    """The TOKENS anywhere in PATH's bytes, streamed with overlap so no match is split."""
    needles = {token: token.encode() for token in tokens}
    overlap = max(len(needle) for needle in needles.values()) - 1
    hits: set[str] = set()
    tail = b""
    try:
        with open_regular(path) as handle:
            while chunk := handle.read(CHUNK):
                window = tail + chunk
                hits.update(token for token, needle in needles.items() if needle in window)
                tail = window[-overlap:] if overlap else b""
    except OSError as error:
        fail(f"cannot read {label} ({error})")
    return hits


def entries(directory: Path) -> list[Path]:
    """Every non-directory entry under DIRECTORY, in walk order; unreadable directories are fatal."""
    def refuse(error: OSError) -> NoReturn:
        fail(f"cannot enumerate {directory} ({error})")
    paths = []
    for top, dirs, files in os.walk(directory, onerror=refuse):
        base = Path(top)
        for name in dirs:
            if (base / name).is_symlink():
                paths.append(base / name)
        paths.extend(base / name for name in files)
    return paths


def scan(directory: Path, scope: str, extra: list[str]) -> tuple[list[str], int]:
    tokens = [*HOMES, *extra]
    hits: list[str] = []
    paths = entries(directory)
    for path in paths:
        rel = path.relative_to(directory).as_posix()
        mode = path.lstat().st_mode
        if stat.S_ISLNK(mode):
            try:
                target = os.readlink(path)
            except OSError:
                fail(f"cannot read link {rel}")
            hits += [f"scan: {token} in {rel} (link target)" for token in tokens if token in target]
        elif stat.S_ISREG(mode):
            if not os.access(path, os.R_OK):
                fail(f"cannot read {rel}")
            if scope and rel in SCOPED:
                with tempfile.NamedTemporaryFile(prefix="sail-scan-") as masked:
                    result = subprocess.run([sys.executable, str(HERE / "mask-stock-builtin-namespace.py"), scope,
                                             str(path), masked.name], check=False)
                    if result.returncode != 0:
                        fail(f"cannot complete scoped metadata scan: {rel}")
                    home_hits = found(Path(masked.name), list(HOMES), rel)
                hits += [f"scan: {token} in {rel}" for token in HOMES if token in home_hits]
                # Explicit tokens are always strict, even if they match the public namespace.
                extra_hits = found(path, extra, rel) if extra else set()
                hits += [f"scan: {token} in {rel}" for token in extra if token in extra_hits]
            else:
                present = found(path, tokens, rel)
                hits += [f"scan: {token} in {rel}" for token in tokens if token in present]
        else:
            fail(f"unexpected file type: {rel}")
    if not paths:
        fail(f"{directory} has no files")
    return hits, len(paths)


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args[:1] in (["-h"], ["--help"]):
        print(__doc__)
        return 0
    try:
        scope = ""
        if args[:1] == ["--stock-builtin-namespace"]:
            if len(args) < 3:
                fail("expected macos|linux and an archive directory")
            scope = args[1]
            if scope not in SCOPES:
                fail(f"unknown builtin namespace platform: {scope}")
            args = args[2:]
        if not args:
            print(USAGE, file=sys.stderr)
            return 2
        directory, extra = Path(args[0]), args[1:]
        if not directory.is_dir():
            fail(f"{args[0]} is not a directory")
        if any(not token for token in extra):
            fail("empty token")
        hits, count = scan(directory, scope, extra)
    except Incomplete as error:
        print(f"scan: {error}; the archive is not checked", file=sys.stderr)
        return 2
    if hits:
        print("\n".join(hits))
        return 1
    print(f"scan: clean ({count} files; stock builtin namespace {scope})" if scope else f"scan: clean ({count} files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
