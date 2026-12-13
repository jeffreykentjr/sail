#!/usr/bin/env python3
"""End-to-end tests for the corpus repro scripts with the stand-ins of
corpus/repros/repro_fakes.py. Offline: no Verus, Z3 or Sail is run.

Each case runs one repro against the fakes and compares its exit status,
standard output and the tool calls it made (arguments, working directory,
selected environment) with corpus/repros/testdata/repro-ports.json. The
snapshots were recorded from the former repro.sh scripts.

    python3 corpus/repros/test-repro-ports.py
    REPRO_TEST_IMPL=sh python3 corpus/repros/test-repro-ports.py   # run the shell scripts
    REPRO_TEST_RECORD=1 python3 corpus/repros/test-repro-ports.py  # rewrite the snapshots
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
GOLDEN = HERE / "testdata/repro-ports.json"
RECORD = os.environ.get("REPRO_TEST_RECORD") == "1"
IMPL = os.environ.get("REPRO_TEST_IMPL", "py")
LOG_ENV = "ORDINARY_PROOF_FLAG,SAIL_CACHE_DIR,VERUS_Z3_PATH,CARGO_TARGET_DIR"


def golden() -> dict[str, object]:
    return json.loads(GOLDEN.read_text()) if GOLDEN.exists() else {}


class ReproPorts(unittest.TestCase):
    maxDiff = None
    snapshots: dict[str, object] = {}

    @classmethod
    def setUpClass(cls) -> None:
        cls.snapshots = golden()

    @classmethod
    def tearDownClass(cls) -> None:
        if RECORD:
            GOLDEN.parent.mkdir(parents=True, exist_ok=True)
            GOLDEN.write_text(json.dumps(cls.snapshots, indent=1, sort_keys=True) + "\n")

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="repro_ports_")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.bin = self.tmp / "bin"
        subprocess.run([sys.executable, str(HERE / "repro_fakes.py"), "install", str(self.bin)],
                       check=True)
        (self.tmp / "t").mkdir()
        self.log = self.tmp / "calls.jsonl"

    def mask(self, text: str) -> str:
        text = text.replace(str(self.tmp), "<TMP>").replace(str(HERE), "<HERE>")
        return re.sub(r"<TMP>/t/[^/\s\"']+", "<WORK>", text)

    def run_repro(self, name: str, *args: str, mode: str = "", **env: str) -> dict[str, object]:
        script = HERE / name / ("repro.sh" if IMPL == "sh" else "repro.py")
        command = ["bash" if IMPL == "sh" else sys.executable, str(script), *args]
        environment = {k: v for k, v in os.environ.items()
                       if not k.startswith(("FAKE_", "SAIL_", "VERUS_", "CARGO_TARGET"))
                       and k != "ORDINARY_PROOF_FLAG"}
        environment.update(TMPDIR=str(self.tmp / "t"), LC_ALL="C", FAKE_MODE=mode,
                           FAKE_LOG=str(self.log), FAKE_STATE=str(self.tmp / "state"),
                           FAKE_LOG_ENV=LOG_ENV, **env)
        result = subprocess.run(command, env=environment, cwd=self.tmp, capture_output=True,
                                text=True, timeout=120)
        calls = [json.loads(self.mask(line)) for line in self.log.read_text().splitlines()] \
            if self.log.exists() else []
        return {"returncode": result.returncode,
                "stdout": [self.mask(line) for line in result.stdout.splitlines()],
                "calls": calls,
                "stderr": result.stderr}

    def check(self, key: str, record: dict[str, object]) -> dict[str, object]:
        stderr = record.pop("stderr")
        if RECORD:
            type(self).snapshots[key] = record
        self.assertIn(key, self.snapshots, "no snapshot; record with REPRO_TEST_RECORD=1")
        self.assertEqual(record, self.snapshots[key], stderr)
        return record

    def tool(self, name: str) -> str:
        return str(self.bin / name)

    def install(self) -> Path:
        """A Verus install directory holding the fake verus and z3."""
        install = self.tmp / "install"
        install.mkdir()
        for name in ("verus", "z3"):
            (install / name).symlink_to(self.bin / name)
        return install

    # verus-closure-renumbering

    def test_closure_identical(self) -> None:
        self.check("closure_identical", self.run_repro("verus-closure-renumbering", str(self.install())))

    def test_closure_differs(self) -> None:
        record = self.check("closure_differs", self.run_repro(
            "verus-closure-renumbering", str(self.install()), mode="closure-differs"))
        self.assertEqual(record["returncode"], 1)

    def test_closure_verus_fails(self) -> None:
        record = self.check("closure_verus_fails", self.run_repro(
            "verus-closure-renumbering", str(self.install()), mode="verus-fails"))
        self.assertEqual(record["returncode"], 3)

    # verus-ghost-env-dep-info

    def test_ghost_env(self) -> None:
        self.check("ghost_env", self.run_repro("verus-ghost-env-dep-info", self.tool("cargo-verus"),
                                               str(self.tmp / "work")))

    def test_ghost_env_new_fails(self) -> None:
        record = self.check("ghost_env_new_fails", self.run_repro(
            "verus-ghost-env-dep-info", self.tool("cargo-verus"), str(self.tmp / "work"),
            mode="new-fails"))
        self.assertEqual(record["returncode"], 1)

    def test_ghost_env_default_work(self) -> None:
        record = self.run_repro("verus-ghost-env-dep-info", self.tool("cargo-verus"))
        self.assertEqual(record["returncode"], 0, record["stderr"])
        self.assertTrue(any(c["cwd"].startswith("<WORK>") for c in record["calls"]))

    # verus-ghost-file-dep-info

    def test_ghost_file_plain(self) -> None:
        self.check("ghost_file_plain", self.run_repro(
            "verus-ghost-file-dep-info", self.tool("cargo-verus"), "", str(self.tmp / "work")))

    def test_ghost_file_with_sail(self) -> None:
        self.check("ghost_file_sail", self.run_repro(
            "verus-ghost-file-dep-info", self.tool("cargo-verus"), self.tool("sail"),
            str(self.tmp / "work")))

    # verus-macro-profile-names

    def source_tree(self) -> Path:
        source = self.tmp / "source"
        (source / "target-verus/release").mkdir(parents=True)
        (source / "target-verus/release/cargo-verus").symlink_to(self.bin / "cargo-verus")
        return source

    def test_macro_identical(self) -> None:
        self.check("macro_identical", self.run_repro("verus-macro-profile-names", str(self.source_tree()),
                                                     str(self.tmp / "work")))

    def test_macro_differs(self) -> None:
        self.check("macro_differs", self.run_repro("verus-macro-profile-names", str(self.source_tree()),
                                                   str(self.tmp / "work"), mode="macro-differs"))

    def test_macro_without_results_stops(self) -> None:
        record = self.check("macro_no_results", self.run_repro(
            "verus-macro-profile-names", str(self.source_tree()), str(self.tmp / "work"),
            mode="macro-no-results"))
        self.assertNotEqual(record["returncode"], 0)

    def test_macro_default_work(self) -> None:
        record = self.run_repro("verus-macro-profile-names", str(self.source_tree()))
        self.assertEqual(record["returncode"], 0, record["stderr"])
        self.assertEqual(record["stdout"][-1], "SMT logs identical")

    # verus-nondeterministic-declaration-order

    def test_declaration_order(self) -> None:
        self.check("declaration_order", self.run_repro(
            "verus-nondeterministic-declaration-order", str(self.install()), str(self.tmp / "vsrc"),
            "3"))

    def test_declaration_order_default_runs(self) -> None:
        record = self.check("declaration_order_default", self.run_repro(
            "verus-nondeterministic-declaration-order", str(self.install()), str(self.tmp / "vsrc")))
        self.assertEqual(len([c for c in record["calls"] if c["tool"] == "verus"]), 6)

    # verus-nondeterministic-error-order

    def test_error_order_default(self) -> None:
        self.check("error_order_default", self.run_repro("verus-nondeterministic-error-order",
                                                         str(self.install())))

    def test_error_order_one_thread(self) -> None:
        self.check("error_order_one_thread", self.run_repro("verus-nondeterministic-error-order",
                                                            str(self.install()), "4", "1"))

    # verus-nondeterministic-trigger-choice

    def test_trigger_choice(self) -> None:
        self.check("trigger_choice", self.run_repro("verus-nondeterministic-trigger-choice",
                                                    str(self.install()), str(self.tmp / "vsrc"), "4"))

    def test_trigger_choice_z3_override(self) -> None:
        self.check("trigger_choice_z3", self.run_repro(
            "verus-nondeterministic-trigger-choice", str(self.install()), str(self.tmp / "vsrc"), "2",
            VERUS_Z3_PATH="/opt/z3"))

    def test_trigger_choice_failed_run_stops(self) -> None:
        record = self.check("trigger_choice_fails", self.run_repro(
            "verus-nondeterministic-trigger-choice", str(self.install()), str(self.tmp / "vsrc"), "5",
            mode="trigger-fails"))
        self.assertNotEqual(record["returncode"], 0)

    # verus-timing-json-order

    def test_timing_order(self) -> None:
        self.check("timing_order", self.run_repro("verus-timing-json-order", str(self.install()), "4"))

    def test_timing_order_default_runs(self) -> None:
        record = self.check("timing_order_default", self.run_repro("verus-timing-json-order",
                                                                   str(self.install())))
        self.assertEqual(len(record["calls"]), 10)

    def test_timing_order_bad_json_stops(self) -> None:
        record = self.check("timing_order_bad", self.run_repro("verus-timing-json-order",
                                                               str(self.install()), "4", mode="timing-bad"))
        self.assertNotEqual(record["returncode"], 0)

    # z3-nla-rlimit-nondeterminism

    def test_z3_rlimit(self) -> None:
        self.check("z3_rlimit", self.run_repro("z3-nla-rlimit-nondeterminism", self.tool("z3"), "6"))

    def test_z3_rlimit_default_runs(self) -> None:
        record = self.check("z3_rlimit_default", self.run_repro("z3-nla-rlimit-nondeterminism",
                                                                self.tool("z3")))
        self.assertEqual(len(record["calls"]), 20)

    def test_z3_without_rlimit_stops(self) -> None:
        record = self.check("z3_no_rlimit", self.run_repro("z3-nla-rlimit-nondeterminism", self.tool("z3"),
                                                           "3", mode="z3-no-rlimit"))
        self.assertNotEqual(record["returncode"], 0)

    def test_z3_failure_stops(self) -> None:
        record = self.check("z3_fails", self.run_repro("z3-nla-rlimit-nondeterminism", self.tool("z3"),
                                                       "3", mode="z3-fails"))
        self.assertNotEqual(record["returncode"], 0)

    # every script

    def test_missing_arguments_fail(self) -> None:
        for name in ("verus-closure-renumbering", "verus-ghost-env-dep-info", "verus-ghost-file-dep-info",
                     "verus-macro-profile-names", "verus-nondeterministic-declaration-order",
                     "verus-nondeterministic-error-order", "verus-nondeterministic-trigger-choice",
                     "verus-timing-json-order", "z3-nla-rlimit-nondeterminism"):
            with self.subTest(name=name):
                record = self.run_repro(name)
                self.assertNotEqual(record["returncode"], 0)
                self.assertEqual(record["stdout"], [])
                self.assertEqual(record["calls"], [])


if __name__ == "__main__":
    unittest.main()
