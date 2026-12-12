#!/usr/bin/env python3
"""Tests for ci/image-tag.py: the CI image tag binds every Dockerfile input.

Each case runs the script in a throwaway copy of its inputs, so a missing or
changed input can be shown to change or refuse the tag. Offline.
"""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = "ci/image-tag.py"
INPUTS = (
    ".dockerignore", "ci/Dockerfile", "ci/fetch-verus.py", "ci/fetch-cvc5.py", "ci/engine-artifact.py",
    "engine/verus/artifact-linux.json", "engine/verus/fork.toml",
    "engine/verus/Cargo.lock", "rust-toolchain.toml", "corpus/toolchain.toml",
)


class ImageTagTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="sail-image-tag-")
        self.addCleanup(temporary.cleanup)
        self.work = Path(temporary.name)
        for name in (SCRIPT, *INPUTS):
            (self.work / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / name, self.work / name)

    def tag(self, *args: str) -> subprocess.CompletedProcess[str]:
        # Run from elsewhere: the script resolves its own checkout.
        return subprocess.run([sys.executable, str(self.work / SCRIPT), *args], cwd=self.work / "ci",
                              capture_output=True, text=True, check=False)

    def expected(self) -> str:
        digest = hashlib.sha256()
        for name in INPUTS:
            digest.update((self.work / name).read_bytes())
        return digest.hexdigest()[:16]

    def test_tags(self) -> None:
        self.assertEqual(self.tag().stdout, self.expected() + "\n")
        self.assertEqual(self.tag("mcp").stdout, self.expected() + "\n")
        self.assertEqual(self.tag("core").stdout, self.expected() + "-core\n")

    def test_every_input_changes_the_tag(self) -> None:
        before = self.tag().stdout
        for name in INPUTS:
            with (self.work / name).open("ab") as handle:
                handle.write(b"\n")
            after = self.tag().stdout
            self.assertNotEqual(before, after, name)
            before = after

    def test_missing_input_prints_no_tag(self) -> None:
        (self.work / "engine/verus/fork.toml").unlink()
        result = self.tag("core")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")

    def test_usage(self) -> None:
        for args in (("other",), ("core", "mcp")):
            result = self.tag(*args)
            self.assertEqual(result.returncode, 2, args)
            self.assertEqual(result.stdout, "")
            self.assertIn("usage:", result.stderr)


if __name__ == "__main__":
    unittest.main()
