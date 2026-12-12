#!/usr/bin/env python3
"""Regressions for scripts/scan-host-paths.py, the host-path scan that guards
runtime archive publication (issue #555).

Covers matches anywhere in large files, link targets, extra tokens, ADR 0112's
platform-scoped public namespace at its exact runtime positions, and
fail-closed behaviour (exit 2) when the tree cannot be read or the scoped
reader fails. Offline; permission cases are skipped as root.
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "scan-host-paths.py"
COMMAND = [sys.executable]
RUNTIME = "verus/source/target-verus/release"
MAC = "/Users/runner/work/verus/verus/source/builtin"
LINUX = "/home/runner/work/verus/verus/source/builtin"
NAMESPACE = {"macos": MAC, "linux": LINUX}


class RuntimeScan(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="sail-scan-")
        self.root = Path(temporary.name)

        def cleanup() -> None:
            subprocess.run(["chmod", "-R", "u+rwx", str(self.root)], check=False)
            temporary.cleanup()
        self.addCleanup(cleanup)

    def tree(self, name: str) -> Path:
        """A fresh tree with one clean binary-ish file."""
        tree = self.root / name
        subprocess.run(["rm", "-rf", str(tree)], check=True)
        (tree / "bin").mkdir(parents=True)
        (tree / "bin" / "tool").write_bytes(b"ordinary\0bytes\n")
        return tree

    def scan(self, *args: str | Path, path: str | None = None) -> subprocess.CompletedProcess[str]:
        env = dict(os.environ)
        if path:
            env["PATH"] = f"{path}:{env['PATH']}"
        return subprocess.run([*COMMAND, str(SCRIPT), *map(str, args)], capture_output=True, text=True, env=env,
                              check=False)

    def expect(self, want: int, label: str, *args: str | Path, path: str | None = None) -> str:
        result = self.scan(*args, path=path)
        self.assertEqual(result.returncode, want, f"{label}\n{result.stdout}{result.stderr}")
        return result.stdout + result.stderr

    @staticmethod
    def big(file: Path, prefix: bytes, suffix: bytes) -> None:
        """About 3.2 MB of printable lines between PREFIX and SUFFIX."""
        file.write_bytes(prefix + b"an ordinary printable line of text\n" * 100000 + suffix)

    def test_plain_scan(self) -> None:
        output = self.expect(0, "clean", self.tree("clean"))
        self.assertEqual(output, "scan: clean (1 files)\n")
        tree = self.tree("early")
        self.big(tree / "bin/large", b"/Users/sail-scan-probe\n", b"")
        self.assertEqual(self.expect(1, "large file, early match", tree), "scan: /Users/ in bin/large\n")
        tree = self.tree("late")
        self.big(tree / "bin/large", b"", b"\n/home/sail-scan-probe\n")
        self.assertEqual(self.expect(1, "large file, late match", tree), "scan: /home/ in bin/large\n")
        tree = self.tree("short")
        (tree / "bin/short").write_bytes(b"x\0/Users/a\0")
        self.expect(1, "match in a run shorter than strings' minimum", tree)
        tree = self.tree("token")
        (tree / "bin/info").write_bytes(b"built on sail-host-17\n")
        self.expect(0, "token not requested", tree)
        self.assertEqual(self.expect(1, "extra token", tree, "sail-host-17"), "scan: sail-host-17 in bin/info\n")
        tree = self.tree("link")
        (tree / "bin/lib").symlink_to("/home/someone/lib")
        self.assertEqual(self.expect(1, "symbolic link target", tree), "scan: /home/ in bin/lib (link target)\n")

    def test_fails_closed(self) -> None:
        self.assertEqual(self.expect(2, "missing directory", self.root / "does-not-exist"),
                         f"scan: {self.root}/does-not-exist is not a directory; the archive is not checked\n")
        (self.root / "empty/sub").mkdir(parents=True)
        self.assertEqual(self.expect(2, "no files", self.root / "empty"),
                         f"scan: {self.root}/empty has no files; the archive is not checked\n")
        self.expect(2, "empty token", self.tree("emptytoken"), "")
        tree = self.tree("fifo")
        os.mkfifo(tree / "bin/pipe")
        self.assertEqual(self.expect(2, "unexpected file type", tree),
                         "scan: unexpected file type: bin/pipe; the archive is not checked\n")
        self.assertIn("usage:", self.expect(2, "no arguments"))
        self.expect(2, "namespace without directory", "--stock-builtin-namespace", "macos")
        if os.getuid() != 0:
            tree = self.tree("unreadable")
            (tree / "bin/locked").write_text("secret\n")
            (tree / "bin/locked").chmod(0)
            self.expect(2, "unreadable file", tree)
            tree = self.tree("hidden")
            (tree / "locked").mkdir()
            (tree / "locked/file").write_text("x\n")
            (tree / "locked").chmod(0)
            self.expect(2, "unenumerable directory", tree)

    def test_scoped_namespace(self) -> None:
        """ADR 0112: explicit platform-scoped public namespace, at exact runtime positions."""
        for platform, namespace in NAMESPACE.items():
            for name in ("libverus_builtin.rlib", "libvstd.rlib", "vstd.vir"):
                tree = self.tree(f"scoped-{platform}-{name}")
                (tree / RUNTIME).mkdir(parents=True)
                file = tree / RUNTIME / name
                file.write_bytes(b"prefix\0" + namespace.encode() + b"/src/lib.rs\0suffix")
                self.expect(1, "canonical metadata remains strict by default", tree)
                self.assertEqual(self.expect(0, f"scoped canonical {platform} {name}", "--stock-builtin-namespace",
                                             platform, tree),
                                 f"scan: clean (2 files; stock builtin namespace {platform})\n")
                self.expect(1, "explicit public token stays strict", "--stock-builtin-namespace", platform, tree,
                            namespace)
                with file.open("ab") as handle:
                    handle.write(b"\0/home/another-person/private\0")
                self.expect(1, "mixed personal path in allowed metadata", "--stock-builtin-namespace", platform,
                            tree)
        for suffix in ("_lookalike", "/../private", "/src/../../private", "/./src/lib.rs", "//src/lib.rs",
                       "\\other"):
            tree = self.tree("scoped-lookalike")
            (tree / RUNTIME).mkdir(parents=True)
            (tree / RUNTIME / "vstd.vir").write_bytes(f"{MAC}{suffix}\0".encode())
            self.expect(1, f"namespace lookalike or noncanonical path {suffix}", "--stock-builtin-namespace",
                        "macos", tree)

    def test_scoped_delimiters_and_positions(self) -> None:
        for platform, namespace in NAMESPACE.items():
            for suffix in ("+private/src/lib.rs", "@private/src/lib.rs", " private/src/lib.rs", "=private/src/lib.rs",
                           "%private/src/lib.rs", "!private/src/lib.rs", "#private/src/lib.rs", "$private/src/lib.rs",
                           "&private/src/lib.rs", "/plus+directory/../../private", "/space directory/../../private"):
                tree = self.tree("scoped-punctuation")
                (tree / RUNTIME).mkdir(parents=True)
                (tree / RUNTIME / "vstd.vir").write_bytes(f"{namespace}{suffix}\0".encode())
                self.expect(1, f"punctuation does not end namespace {platform}", "--stock-builtin-namespace",
                            platform, tree)
            # Real rustc metadata uses a length-prefixed UTF-8 string followed by 0xc1.
            tree = self.tree("scoped-rustc-metadata")
            (tree / RUNTIME).mkdir(parents=True)
            root = namespace.encode()
            source = root + b"/src/lib.rs"
            (tree / RUNTIME / "libverus_builtin.rlib").write_bytes(
                bytes([len(source)]) + source + b"\xc1" + bytes([len(root)]) + root + b"\xc1")
            self.expect(0, f"actual Rust string delimiters {platform}", "--stock-builtin-namespace", platform, tree)
            self.expect(1, "explicit Rust string token remains strict", "--stock-builtin-namespace", platform, tree,
                        namespace)
        tree = self.tree("scoped-foreign-platform")
        (tree / RUNTIME).mkdir(parents=True)
        (tree / RUNTIME / "vstd.vir").write_bytes(f"{LINUX}/src/lib.rs\0".encode())
        self.expect(1, "other platform namespace", "--stock-builtin-namespace", "macos", tree)
        for wrong in ("bin/libvstd.rlib", "libvstd.rlib", f"{RUNTIME}/rust_verify",
                      "verus/source/target-verus/release-other/vstd.vir"):
            tree = self.tree("scoped-wrong-position")
            (tree / wrong).parent.mkdir(parents=True, exist_ok=True)
            (tree / wrong).write_bytes(f"{MAC}/src/lib.rs\0".encode())
            self.expect(1, f"canonical path in wrong runtime position {wrong}", "--stock-builtin-namespace", "macos",
                        tree)
        tree = self.tree("scoped-link")
        (tree / RUNTIME).mkdir(parents=True)
        (tree / RUNTIME / "vstd.vir").symlink_to(f"{MAC}/src/lib.rs")
        self.expect(1, "allowed filename symlink remains strict", "--stock-builtin-namespace", "macos", tree)

    def test_scoped_large_file(self) -> None:
        tree = self.tree("scoped-large")
        (tree / RUNTIME).mkdir(parents=True)
        file = tree / RUNTIME / "vstd.vir"
        file.write_bytes(b"x" * (1024 * 1024 - 10) + MAC.encode() + b"/src/lib.rs\0" + b"y" * (2 * 1024 * 1024))
        self.expect(0, "canonical namespace crosses streaming chunk", "--stock-builtin-namespace", "macos", tree)
        with file.open("ab") as handle:
            handle.write(b"\0/Users/not-runner/private\0")
        self.expect(1, "late personal path after canonical match", "--stock-builtin-namespace", "macos", tree)
        self.expect(2, "unknown platform is not an exemption", "--stock-builtin-namespace", "windows", tree)
        self.expect(2, "empty scoped explicit token", "--stock-builtin-namespace", "macos", tree, "")


class InjectedFailures(unittest.TestCase):
    """A read error or a failed scoped reader ends the scan with status 2, even as root."""

    def setUp(self) -> None:
        spec = importlib.util.spec_from_file_location("scan_host_paths", SCRIPT)
        assert spec and spec.loader
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)
        temporary = tempfile.TemporaryDirectory(prefix="sail-scan-")
        self.addCleanup(temporary.cleanup)
        self.tree = Path(temporary.name)
        (self.tree / RUNTIME).mkdir(parents=True)
        (self.tree / RUNTIME / "vstd.vir").write_bytes(f"{MAC}/src/lib.rs\0".encode())

    def run_main(self, *args: str) -> int:
        with mock.patch("sys.stdout"), mock.patch("sys.stderr"):
            return self.module.main([*args, str(self.tree)])

    def test_read_error_is_fatal(self) -> None:
        with mock.patch.object(self.module, "open_regular", side_effect=OSError("injected read error")):
            self.assertEqual(self.run_main(), 2)
            self.assertEqual(self.run_main("--stock-builtin-namespace", "macos"), 2)

    def test_scoped_reader_failure_is_fatal(self) -> None:
        failed = subprocess.CompletedProcess([], 2)
        with mock.patch.object(self.module.subprocess, "run", return_value=failed):
            self.assertEqual(self.run_main("--stock-builtin-namespace", "macos"), 2)
        self.assertEqual(self.run_main("--stock-builtin-namespace", "macos"), 0)


if __name__ == "__main__":
    unittest.main()
