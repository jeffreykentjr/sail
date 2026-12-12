#!/usr/bin/env python3
"""Print the CI image tag: a hash of every input to ci/Dockerfile.

The image is rebuilt exactly when one of the inputs changes. The optional
``core`` target omits only the MCP smoke client and gets a ``-core`` suffix;
``mcp`` (the default) keeps the complete image.

    ci/image-tag.py [core|mcp]

Exit status: 0 with the tag on stdout, 2 for usage, 1 when an input is missing.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INPUTS = (
    ".dockerignore", "ci/Dockerfile", "ci/fetch-verus.py", "ci/fetch-cvc5.py", "ci/engine-artifact.py",
    "engine/verus/artifact-linux.json", "engine/verus/fork.toml",
    "engine/verus/Cargo.lock", "rust-toolchain.toml", "corpus/toolchain.toml",
)


def image_tag(root: Path, target: str) -> str:
    """The tag for ``target``. Every input is read before hashing, so a
    missing pin never yields an apparently usable tag from a partial hash."""
    contents = [(root / name).read_bytes() for name in INPUTS]
    digest = hashlib.sha256()
    for content in contents:
        digest.update(content)
    return digest.hexdigest()[:16] + ("-core" if target == "core" else "")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0],
                                     usage="ci/image-tag.py [core|mcp]")
    parser.add_argument("target", nargs="?", default="mcp", choices=("core", "mcp"))
    args = parser.parse_args(argv)
    try:
        print(image_tag(ROOT, args.target))
    except OSError as error:
        print(f"image-tag: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
