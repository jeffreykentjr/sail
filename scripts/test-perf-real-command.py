#!/usr/bin/env python3
"""Check performance harness command selection without building or solving.

Unit tests of scripts/perf-real.py's mode commands, environments, stage
totals and mode admission; scripts/test-perf-real.py runs the whole harness.
"""
import contextlib
import importlib.util
import io
import os
from pathlib import Path
import tempfile
import unittest

HERE = Path(__file__).resolve().parent


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, HERE / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


perf_real = load("perf_real", "perf-real.py")


def harness(selector="", baseline="", fork="/owned/fork", candidate="", partial=None):
    """A configured Harness without touching the file system."""
    h = perf_real.Harness.__new__(perf_real.Harness)
    h.env = {"PATH": os.environ["PATH"]}
    h.cargs = ["--lib"]
    h.vargs = [selector] if selector else []
    h.fork = fork
    h.baseline = baseline
    h.fork_sail = candidate
    h.partial = (any(a.split("=", 1)[0] in perf_real.PARTIAL_FLAGS or a == "--verify-root" for a in h.vargs)
                 if partial is None else partial)
    h.time_args = ["--time-expanded"]
    return h


class Commands(unittest.TestCase):
    def test_diagnostics_are_opt_in_and_use_one_constant_arm_path(self):
        for flag, mode, enabled in [('0', 'sail', False), ('1', 'plain', False),
                                     ('1', 'sail', True), ('1', 'fork-sail', True),
                                     ('1', 'incremental', True)]:
            actual = perf_real.diagnostic_environment(mode, '/constant/arm', flag)
            expected = {'SAIL_EXPLAIN': '1', 'SAIL_JOB_EVENTS': '/constant/arm/events.jsonl',
                        'SAIL_MANAGED_NOOP_TRACE': '/constant/arm/noop.trace',
                        'SAIL_SHIPPED_TRACE': '/constant/arm/shipped'} if enabled else {}
            self.assertEqual(actual, expected)

    def command(self, mode, selector="", baseline="", candidate=""):
        return harness(selector, baseline, candidate=candidate).verus_cmd(mode, ["--time-expanded"])

    def test_every_mode_keeps_its_selector(self):
        for mode in ['plain', 'sail', 'incremental', 'fork-plain', 'fork-sail', 'fork-shim']:
            with self.subTest(mode=mode):
                command, added = self.command(mode, '--verify-root', '/owned/baseline')
                self.assertIn('--verify-root', command)
                if mode == 'fork-shim':
                    self.assertEqual(added['SAIL_Z3_PATH'], '/owned/fork/z3')
                elif mode == 'sail':
                    self.assertEqual(added, {'SAIL_CARGO_VERUS': '/owned/baseline/cargo-verus'})
                elif mode == 'fork-sail':
                    self.assertEqual(added, {'SAIL_CARGO_VERUS': '/owned/fork/cargo-verus'})
                else:
                    self.assertEqual(added, {})

    def test_explicit_cli_revision_changes_only_the_fork_sail_arm(self):
        for mode, selected in [('sail', False), ('fork-sail', True)]:
            command, added = self.command(mode, '--verify-module=module', candidate='/owned/candidate/sail')
            self.assertEqual(command[0] == '/owned/candidate/sail', selected)
            self.assertEqual(added, {})
            self.assertEqual(command[1:4], ['verify', '--output', 'json'])
            self.assertIn('--verify-module=module', command)

    def test_explicit_cli_keeps_the_callers_path(self):
        for candidate, expected in [('', '/owned/fork:' + os.environ['PATH']),
                                    ('/owned/candidate/sail', os.environ['PATH'])]:
            self.assertEqual(harness(candidate=candidate).mode_path('fork-sail'), expected)

    def test_focused_shim_uses_fork_solver(self):
        command, added = self.command("fork-shim", "--verify-module=module")
        self.assertEqual(command, ["cargo", "verus", "focus", "--lib", "--", "--verify-module=module",
                                   "--time-expanded"])
        self.assertEqual(added["SAIL_Z3_PATH"], "/owned/fork/z3")
        self.assertIn("VERUS_Z3_PATH", added)

    def test_full_shim_keeps_verify_subcommand(self):
        command, _ = self.command("fork-shim")
        self.assertEqual(command, ["cargo", "verus", "verify", "--lib", "--", "--time-expanded"])

    def test_plain_focus_stays_plain(self):
        command, added = self.command("fork-plain", "--verify-root")
        self.assertEqual(command[2], "focus")
        self.assertEqual(added, {})

    def test_unknown_mode_refuses_instead_of_recording_a_success(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(perf_real.Exit) as stop:
            self.command("unknown")
        self.assertEqual(stop.exception.code, 2)

    def test_plain_does_not_use_sail_runtime_override(self):
        _, added = self.command("plain", "", "/owned/baseline")
        self.assertEqual(added, {})

    def test_partial_sail_modes_use_public_json_before_separator(self):
        for mode in ["sail", "fork-sail", "incremental"]:
            with self.subTest(mode=mode):
                command, _ = self.command(mode, "--verify-module=selected")
                expected = ["sail", "verify"] + (["--incremental"] if mode == "incremental" else [])
                self.assertEqual(command, expected + ["--output", "json", "--lib", "--",
                                                      "--verify-module=selected", "--time-expanded"])

    def test_whole_sail_modes_keep_original_output_scope(self):
        for mode in ["sail", "fork-sail", "incremental"]:
            with self.subTest(mode=mode):
                command, _ = self.command(mode)
                self.assertNotIn("--output", command)

    def test_partial_stage_totals_are_unavailable_instead_of_zero(self):
        with tempfile.TemporaryDirectory(prefix="sail-perf-times-") as tmp:
            log = Path(tmp) / "raw.log"
            log.write_text("total-time: 17 ms\n")
            for partial, mode, expected in [(True, "sail", ["NA"] * 6),
                                            (True, "fork-sail", ["NA"] * 6),
                                            (True, "incremental", ["NA"] * 6),
                                            (True, "plain", ["17", "0", "0", "0", "0", "0"]),
                                            (False, "sail", ["17", "0", "0", "0", "0", "0"])]:
                self.assertEqual(harness(partial=partial).times_of(log, mode), expected)

    def test_report_reader_retains_unavailable_stage_values(self):
        module = load("perf_real_report", "perf-real-report.py")
        with tempfile.TemporaryDirectory(prefix="sail-perf-report-") as tmp:
            row = ["1", "sail", "cold", "1.5", "0", "1", "0", "1", "1", "1", "1", "0"] + ["NA"] * 6 + ["0/0"]
            (Path(tmp) / "results.tsv").write_text("\t".join(row) + "\n")
            actual = module.load(tmp)[0]
            self.assertTrue(all(actual[key] is None for key in module.STAGE_COLS))
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                module.report(tmp)
            self.assertIn("unavailable", output.getvalue())
            self.assertIn("1.50", output.getvalue())

    def modes(self, catalogue="", explicit="", fork="/owned/fork"):
        return perf_real.run_modes(explicit, catalogue, fork)

    def test_default_modes_keep_both_original_arms(self):
        self.assertEqual(self.modes(), ["plain", "sail"])

    def test_incidental_default_keeps_three_runtime_arms(self):
        self.assertEqual(self.modes(catalogue="incidental"), ["plain", "sail", "fork-sail"])

    def test_explicit_shim_and_unknown_mode_admission(self):
        self.assertEqual(self.modes(catalogue="incidental", explicit="fork-shim"), ["fork-shim"])
        for explicit, fork in (("fork-shim", ""), ("unknown", "/owned/fork")):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(perf_real.Exit) as stop:
                self.modes(explicit=explicit, fork=fork)
            self.assertEqual(stop.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
