#!/usr/bin/env python3
"""Print the CI scope for one run (ADR 0195).

    full   a pull request that changes anything outside the documentation;
    docs   a pull request that changes only docs/, book/ or top-level *.md;
    cache  a push to main (dependency, toolchain or image inputs changed):
           the cache-saving jobs refresh the rust-cache entries PRs restore.

    ci/change-scope.py push
    ci/change-scope.py pull_request BASE HEAD

Any other event, or a diff that cannot be computed, fails (exit 2 for usage,
git's failure otherwise), and with it `CI completion`.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def is_documentation(path: str) -> bool:
    """True for paths under docs/ or book/, and Markdown at the top level."""
    if path.startswith(("docs/", "book/")):
        return True
    return "/" not in path and path.endswith(".md")


def scope_of(paths: list[str]) -> str:
    """``docs`` when every changed path is documentation; ``full`` otherwise or when empty."""
    if paths and all(is_documentation(path) for path in paths):
        return "docs"
    return "full"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("args", nargs="*", metavar="EVENT [BASE HEAD]",
                        help="push, or pull_request BASE HEAD")
    args = parser.parse_args(argv).args
    event = args[0] if args else ""
    if event == "push":
        print("cache")
        return 0
    if event != "pull_request":
        print(f"change-scope: unsupported event '{event}'", file=sys.stderr)
        return 2
    if len(args) != 3:
        print("usage: ci/change-scope.py pull_request BASE HEAD", file=sys.stderr)
        return 2
    diff = subprocess.run(["git", "diff", "--name-only", "--no-renames", f"{args[1]}...{args[2]}"],
                          cwd=ROOT, stdout=subprocess.PIPE, text=True, check=False)
    if diff.returncode != 0:
        return diff.returncode
    print(scope_of(diff.stdout.splitlines()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
