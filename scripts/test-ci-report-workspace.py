#!/usr/bin/env python3
"""Pin crates/sail-cli/tests/fixtures/ci-report/make-workspace.py byte for byte.

Each digest covers every file the writer produces for a variant (relative
path, NUL, bytes, NUL, in sorted order). The digests were taken from the
shell writer it replaces, so the committed `sail report` fixtures stay
reproducible. Offline.
"""

from __future__ import annotations

import hashlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

WRITER = Path(__file__).resolve().parents[1] / "crates/sail-cli/tests/fixtures/ci-report/make-workspace.py"
COMMAND = [sys.executable]
DIGESTS = {
    "pass": "0b3e222fdbc346b40efc9377f967874d7512754c3ecab3249260ca7fdd0dd7e5",
    "fail": "2b18c3c56f78a5a085680ac817547793c58918d6b59f8d003f7248307e2afc51",
    "compile": "706c92c6cdb50cc01dca7d79e676f733a4fa083997c6d568c9f3dc5a75c35bf1",
    "resolve": "7d7c3693c9b664a9b1c88a93777c1abfb0d685dd51a05d26d63d109a8b2ac2d7",
    "parse": "f3b83c39fe1044a5dd7baa16aaa069289bfc0168802b8a7e643d2cd09dc75b81",
    "parse-outside": "56e212dbe75efb4e3c1500e7310e8cc44b68938512c8994da57c1dff0d9436bd",
    "macro": "4106776c5444bc06354e231e4247716640d3f9501280461e573fea2f993b9669",
    "vir": "18c0d0180a98f62deb1013467e50c5798f9d82cc250219d9b707f37f9412ac74",
}


def digest(root: Path) -> str:
    return hashlib.sha256(b"".join(str(path.relative_to(root)).encode() + b"\0" + path.read_bytes() + b"\0"
                                   for path in sorted(root.rglob("*")) if path.is_file())).hexdigest()


class WorkspaceWriter(unittest.TestCase):
    def test_every_variant_matches(self) -> None:
        for variant, expected in DIGESTS.items():
            with self.subTest(variant), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary) / "workspace"
                subprocess.run([*COMMAND, str(WRITER), str(root), variant], check=True)
                self.assertEqual(digest(root), expected)

    def test_unknown_variant(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "workspace"
            result = subprocess.run([*COMMAND, str(WRITER), str(root), "bogus"], capture_output=True, text=True,
                                    check=False)
            self.assertEqual((result.returncode, result.stderr), (2, "unknown variant bogus\n"))


if __name__ == "__main__":
    unittest.main()
