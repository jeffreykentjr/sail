#!/usr/bin/env python3
"""Tests for ci/github-action-archive.py with a fake ``gh`` and fixture release. Offline."""

from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = "ci/github-action-archive.py"
COMMAND = [sys.executable]
TARGET = "x86_64-unknown-linux-gnu"

FAKE_GH = """#!{python}
import json, os, shutil, sys
with open(os.environ["ARCHIVE_TEST_LOG"], "a") as log:
    log.write(json.dumps(sys.argv[1:]) + "\\n")
if sys.argv[1:3] == ["release", "list"]:
    print("v0.9.0")
elif sys.argv[1:3] == ["release", "download"]:
    out = sys.argv[sys.argv.index("--dir") + 1]
    for name in os.listdir(os.environ["ARCHIVE_TEST_RELEASE"]):
        shutil.copy(os.path.join(os.environ["ARCHIVE_TEST_RELEASE"], name), out)
"""


def add(tar: tarfile.TarFile, name: str, data: bytes, mode: int = 0o644) -> None:
    info = tarfile.TarInfo(name)
    info.size, info.mode = len(data), mode
    tar.addfile(info, io.BytesIO(data))


class GithubActionArchiveTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="sail-action-archive-")
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.checkout = self.base / "checkout"
        (self.checkout / "ci").mkdir(parents=True)
        (self.checkout / "engine/verus").mkdir(parents=True)
        shutil.copy2(ROOT / SCRIPT, self.checkout / SCRIPT)
        (self.checkout / "Cargo.toml").write_text('[workspace.package]\nversion = "1.2.3"\nrust-version = "1"\n')
        (self.checkout / "engine/verus/artifact-linux.json").write_text(json.dumps({"manifest_sha256": "pin"}))
        tools = self.base / "tools"
        tools.mkdir()
        (tools / "gh").write_text(FAKE_GH.format(python=sys.executable))
        (tools / "gh").chmod(0o755)
        self.release = self.base / "release"
        self.release.mkdir()
        self.log = self.base / "gh.jsonl"
        self.env = dict(os.environ, PATH=os.pathsep.join([str(tools), os.environ["PATH"]]),
                        ARCHIVE_TEST_LOG=str(self.log), ARCHIVE_TEST_RELEASE=str(self.release),
                        GITHUB_REPOSITORY="owner/sail")
        self.env.pop("SAIL_ACTION_BASE_RELEASE", None)
        self.binaries = self.base / "e2e-bin.tar"
        self.write_binaries("sail 1.2.3")
        self.write_release("pin")

    def write_binaries(self, version: str) -> None:
        files = {
            "sail": f"#!/bin/sh\necho '{version}'\n".encode(),
            "sail-z3": b"new z3\n",
            "sail-kani-supervise": b"new supervise\n",
        }
        sums = "".join(f"{hashlib.sha256(data).hexdigest()}  {name}\n" for name, data in files.items())
        with tarfile.open(self.binaries, "w") as tar:
            for name, data in files.items():
                add(tar, name, data, 0o755)
            add(tar, "e2e-bin.sha256", sums.encode())

    def write_release(self, manifest: str) -> None:
        published = f"sail-0.9.0-{TARGET}"
        archive = self.release / f"{published}.tar.gz"
        with tarfile.open(archive, "w:gz") as tar:
            add(tar, f"{published}/bin/sail", b"old sail\n", 0o755)
            add(tar, f"{published}/bin/sail-z3", b"old z3\n", 0o755)
            add(tar, f"{published}/README.md", b"readme\n")
            add(tar, f"{published}/release-files.json",
                json.dumps({"proof": {"runtime_manifest_sha256": manifest}}).encode())
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        (self.release / f"{published}.tar.gz.sha256").write_text(f"{digest}  {published}.tar.gz\n")

    def archive(self, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        return subprocess.run([*COMMAND, str(self.checkout / SCRIPT), str(self.binaries), str(self.base / "out")],
                              cwd=self.base, env=env or self.env, capture_output=True, text=True, check=False)

    def test_repackages_the_newest_release(self) -> None:
        result = self.archive()
        self.assertEqual(result.returncode, 0, result.stderr)
        name = f"sail-1.2.3-{TARGET}"
        path = self.base / "out" / f"{name}.tar.gz"
        self.assertEqual(result.stdout, f"{path}\n")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        self.assertEqual((self.base / "out" / f"{name}.tar.gz.sha256").read_text(), f"{digest}  {name}.tar.gz\n")
        with tarfile.open(path) as tar:
            members = {member.name: member for member in tar.getmembers()}
            self.assertEqual(tar.extractfile(f"{name}/bin/sail-z3").read(), b"new z3\n")
            self.assertEqual(tar.extractfile(f"{name}/bin/sail-kani-supervise").read(), b"new supervise\n")
            self.assertEqual(tar.extractfile(f"{name}/README.md").read(), b"readme\n")
            self.assertIn(b"sail 1.2.3", tar.extractfile(f"{name}/bin/sail").read())
        for member in members.values():
            self.assertTrue(member.name == name or member.name.startswith(name + "/"), member.name)
            self.assertEqual((member.uid, member.gid), (0, 0), member.name)
        self.assertEqual(members[f"{name}/bin/sail-kani-supervise"].mode & 0o777, 0o755)
        calls = [json.loads(line) for line in self.log.read_text().splitlines()]
        self.assertEqual(calls[0], ["release", "list", "--repo", "owner/sail", "--exclude-drafts",
                                    "--exclude-pre-releases", "--limit", "1", "--json", "tagName",
                                    "--jq", ".[0].tagName"])
        self.assertEqual(calls[1][:5], ["release", "download", "v0.9.0", "--repo", "owner/sail"])
        self.assertEqual(calls[1][7:], ["--pattern", f"sail-0.9.0-{TARGET}.tar.gz",
                                        "--pattern", f"sail-0.9.0-{TARGET}.tar.gz.sha256"])

    def test_explicit_base_release(self) -> None:
        result = self.archive(dict(self.env, SAIL_ACTION_BASE_RELEASE="v0.9.0"))
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = [json.loads(line) for line in self.log.read_text().splitlines()]
        self.assertEqual([call[:2] for call in calls], [["release", "download"]])

    def test_refuses_another_engine_runtime(self) -> None:
        self.write_release("other")
        result = self.archive()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("another engine runtime", result.stderr)
        self.assertFalse((self.base / "out" / f"sail-1.2.3-{TARGET}.tar.gz").exists())

    def test_refuses_another_version(self) -> None:
        self.write_binaries("sail 1.2.4")
        result = self.archive()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("built sail 1.2.4, not sail 1.2.3", result.stderr)

    def test_refuses_altered_binaries_or_download(self) -> None:
        sums = self.release / f"sail-0.9.0-{TARGET}.tar.gz.sha256"
        sums.write_text("0" * 64 + sums.read_text()[64:])
        self.assertNotEqual(self.archive().returncode, 0)
        self.write_release("pin")
        self.assertEqual(self.archive().returncode, 0)
        with tarfile.open(self.binaries, "a") as tar:
            add(tar, "sail-z3", b"altered\n", 0o755)
        self.assertNotEqual(self.archive().returncode, 0)

    def test_usage(self) -> None:
        result = subprocess.run([*COMMAND, str(self.checkout / SCRIPT), str(self.binaries)],
                                env=self.env, capture_output=True, text=True, check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("usage", result.stderr)


if __name__ == "__main__":
    unittest.main()
