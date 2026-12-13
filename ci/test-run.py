#!/usr/bin/env python3
"""Tests for ci/run.py, the CI step dispatcher, with fake tools. Offline.

Each case runs the dispatcher in a throwaway checkout whose ``cargo``,
``rustup``, ``python3`` and release binaries are fakes that log their argv
(and the environment a step must set), then checks the commands a step runs,
its exit status and its local-only refusals. The e2e legacy phase's real
comparison runs in CI's End to end (legacy) job, not here.
"""

from __future__ import annotations

import hashlib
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
SCRIPT = "ci/run.py"
COMMAND = [sys.executable]
WITNESSES = ("managed::shipped::native::admission_actual_tests::actual_native_admission_child",
             "managed::shipped::native::native_shape::tests::actual_retained_native_shapes",
             "managed::build_environment::tests::qualified_cargo_range_self_test",
             "mutate::lexer::tests::original_corpus_has_identical_tokens_and_offsets")
RECORDED_ENV = ("CARGO_TARGET_DIR", "RUSTDOCFLAGS", "SAIL_DAEMON_SOCKET", "SAIL_E2E_OUTPUT_OUT",
                "SAIL_VERUS_BUILD", "SAIL_MANAGED_ACCEPTANCE_OUT", "SAIL_CARGO_RANGE_TOOLCHAINS",
                "SAIL_CARGO_RANGE_DIVERGENT", "SAIL_VERUS_SOURCE_BUILD", "GIT_CONFIG_VALUE_0",
                "RUSTUP_PERMIT_COPY_RENAME")

# Every fake: logs its name, argv and the recorded environment, then acts.
FAKE = r'''#!{python}
import json, os, socket, sys, time
from pathlib import Path
name = Path(sys.argv[0]).name
args = sys.argv[1:]
if name == "python3" and args[:1] == ["-I"]:
    args = args[1:]
tool = Path(args[0]).stem if name in ("python3", "bash-log") and args else name
if name in ("python3", "bash-log"):
    args = args[1:]
env = {{key: os.environ[key] for key in {recorded} if key in os.environ}}
with open(os.environ["RUN_TEST_LOG"], "a") as log:
    log.write(json.dumps([tool, args, env]) + "\n")
release = Path("target/release")
if tool == "cargo" and args[:1] == ["build"] and "--release" in args:
    release.mkdir(parents=True, exist_ok=True)
    names = ["sail", "sail-z3", "sail-kani-supervise", "sail-conformance", "sail-conformance-tee",
             "sail-bench"]
    if "check_output" in args:
        (release / "examples").mkdir(exist_ok=True)
        names += ["examples/check_output", "examples/check_mcp"]
    for binary in names:
        (release / binary).write_text(Path(sys.argv[0]).read_text())
        (release / binary).chmod(0o755)
elif tool == "cargo" and args[:2] == ["run", "-q"]:
    Path(args[args.index("--out") + 1]).write_text(os.environ.get("RUN_TEST_REPORT", "benchmarks\n"))
elif tool == "cargo" and "--print-path" in args:
    print("/fake/singular-build")
elif tool == "sail" and args[:1] == ["serve"]:
    cache = Path(args[args.index("--cache") + 1])
    (cache / "v2").mkdir(parents=True)
    (cache / "v2/entry").write_text("x")
    socket.socket(socket.AF_UNIX).bind(args[args.index("--socket") + 1])
    time.sleep(120)
elif tool == "check-acceptance-proofs":
    out = Path(args[args.index("--out") + 1])
    out.mkdir(parents=True)
    (out / "result.json").write_text("{{}}")
    sys.exit(int(os.environ.get("RUN_TEST_PROOF_STATUS", "0")))
sys.exit(int(os.environ.get("RUN_TEST_FAIL_" + tool.upper().replace("-", "_"), "0")))
'''


class RunTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="sail-run-")
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.checkout = self.base / "checkout"
        for directory in ("ci", "scripts", "docs", "bench/results", "corpus/mutants"):
            (self.checkout / directory).mkdir(parents=True)
        for name in (SCRIPT, "ci/wait-daemon.py"):
            shutil.copy2(ROOT / name, self.checkout / name)
        fake = FAKE.format(python=sys.executable, recorded=repr(RECORDED_ENV))
        # The shell callee still runs with bash; its fake logs like the rest.
        (self.checkout / "scripts/release.sh").write_text(
            f'exec "{self.base}/tools/bash-log" "scripts/release.sh" "$@"\n')
        (self.checkout / "docs/benchmarks.md").write_text("benchmarks\n")
        for name in ("b-second.json", "a-first.json"):
            (self.checkout / "bench/results" / name).write_text("{}")
        for name in ("zeta.toml", "alpha.toml"):
            (self.checkout / "corpus/mutants" / name).write_text("")
        tools = self.base / "tools"
        tools.mkdir()
        for name in ("cargo", "rustup", "python3", "bash-log"):
            (tools / name).write_text(fake)
            (tools / name).chmod(0o755)
        # The gate runs the pinned ai-markers binary from the checkout itself.
        (self.checkout / "tools/bin").mkdir(parents=True)
        (self.checkout / "tools/bin/ai-markers").write_text(fake)
        (self.checkout / "tools/bin/ai-markers").chmod(0o755)
        self.log = self.base / "log.jsonl"
        self.home = self.base / "home"
        self.home.mkdir()
        keep = ("PATH", "LANG", "LC_ALL", "TMPDIR", "SYSTEMROOT")
        self.env = {key: os.environ[key] for key in keep if key in os.environ}
        self.env.update(PATH=os.pathsep.join([str(tools), os.environ["PATH"]]), RUN_TEST_LOG=str(self.log),
                        HOME=str(self.home))

    def run_step(self, *args: str, **env: str) -> subprocess.CompletedProcess[str]:
        self.log.write_text("")
        return subprocess.run([*COMMAND, str(self.checkout / SCRIPT), *args], cwd=self.base,
                              env={**self.env, **env}, capture_output=True, text=True, check=False, timeout=60)

    def calls(self) -> list[list]:
        return [json.loads(line) for line in self.log.read_text().splitlines()]

    def commands(self) -> list[list[str]]:
        # The daemon starts in the background, so its log line may come at any point.
        return [[tool, *args] for tool, args, _ in self.calls() if tool != "wait-daemon"]

    def test_usage_and_unknown_step(self) -> None:
        self.assertNotEqual(self.run_step().returncode, 0)
        result = self.run_step("nope")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stderr, "unknown step nope\n")

    def test_local_only_steps_refuse_ci(self) -> None:
        for args, named in ((["proofs"], "proofs"), (["refinements"], "refinements"), (["cargo-range"], "cargo-range"),
                            (["source-witness", "mutation-lexer"], "source-witness"),
                            (["boundary-witness", "admission"], "boundary-witness"), (["host", "x"], "host x"),
                            (["bench", "cold"], "bench cold"), (["release"], "release"),
                            (["build-verus-source", "--fork"], "build-verus-source --fork"),
                            (["singular"], "singular"), (["deep-rvt", "cache"], "deep-rvt cache"),
                            (["conformance", "standard"], "conformance standard"),
                            (["conformance", "fast"], "conformance fast"),
                            (["conformance", "kani", "fast"], "conformance kani fast")):
            result = self.run_step(*args, CI="true")
            self.assertEqual(result.returncode, 2, args)
            self.assertIn(f"'{named}' is local-only (ADR 0013)", result.stderr, args)
            self.assertEqual(self.calls(), [], args)

    def test_gate(self) -> None:
        result = self.run_step("gate")
        self.assertEqual(result.returncode, 0, result.stderr)
        commands = self.commands()
        cargo = [command for command in commands if command[0] == "cargo"]
        self.assertEqual(cargo, [
            ["cargo", "fmt", "--all", "--check"],
            ["cargo", "clippy", "--workspace", "--all-targets", "--locked", "--", "-D", "warnings"],
            ["cargo", "nextest", "run", "--workspace", "--locked", "--profile", "ci"],
            ["cargo", "test", "--locked", "-p", "sail-solve", "--example", "check_mcp"],
            ["cargo", "test", "--workspace", "--doc", "--locked"],
            ["cargo", "doc", "--workspace", "--no-deps", "--locked"],
            ["cargo", "xtask", "check-layering"],
            ["cargo", "deny", "--locked", "check"],
            ["cargo", "run", "-q", "--locked", "-p", "sail-bench", "--", "report", "--out", "target/benchmarks.md",
             "bench/results/a-first.json", "bench/results/b-second.json"],
        ])
        first_cargo = commands.index(cargo[0])
        checks = [command[0] for command in commands[:first_cargo]]
        self.assertEqual(commands[0], ["crate-resources", "check"])
        for check in ("test-publish-crates", "test-completion", "test_ai_markers", "ai-markers",
                      "test-runtime-scan", "test-ci-report-snippet", "test-engine-artifact", "test-local-target",
                      "test-bench-cargo-compare"):
            self.assertIn(check, checks)
        self.assertEqual(checks[-1], "test-bench-cargo-compare")
        self.assertEqual(commands[first_cargo + 3], ["test-temporal-cache-paths", "--stage", "target/debug/sail",
                                                     "target/debug/sail-runtime-worker"])
        docs = next(env for tool, args, env in self.calls() if args[:1] == ["doc"])
        self.assertEqual(docs["RUSTDOCFLAGS"], "-D warnings")
        result = self.run_step("gate", CARGO_TARGET_DIR="/elsewhere")
        self.assertIn(["test-temporal-cache-paths", "--stage", "/elsewhere/debug/sail",
                       "/elsewhere/debug/sail-runtime-worker"], self.commands())

    def test_gate_fails_on_the_first_failure(self) -> None:
        result = self.run_step("gate", RUN_TEST_FAIL_AI_MARKERS="1")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(self.commands()[-1], ["ai-markers", "shell", "--root", str(self.checkout)])
        result = self.run_step("gate", RUN_TEST_REPORT="stale\n")
        self.assertEqual(result.returncode, 1)
        self.assertIn("-benchmarks", result.stdout)

    def test_solver(self) -> None:
        result = self.run_step("solver")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("SAIL_TEST_Z3 must name the pinned z3", result.stderr)
        self.assertEqual(self.calls(), [])
        result = self.run_step("solver", SAIL_TEST_Z3="/z3")
        self.assertEqual(result.returncode, 0, result.stderr)
        expression = "not (" + " or ".join(f"test(={name})" for name in WITNESSES) + ")"
        self.assertEqual(self.commands(), [["cargo", "nextest", "run", "--workspace", "--locked", "--profile", "ci",
                                            "--run-ignored", "only", "-E", expression]])

    def test_cargo_range(self) -> None:
        result = self.run_step("cargo-range", SAIL_CARGO_RANGE_CANDIDATES="2.0.0 2.1.0")
        self.assertEqual(result.returncode, 0, result.stderr)
        qualified = "1.93.0 1.93.1 1.94.0 1.94.1 1.95.0 1.96.0 1.96.1 1.97.0 1.97.1 1.98.0 1.98.1 1.99.0 1.99.1"
        installs = [*qualified.split(), "1.87.0", "2.0.0", "2.1.0"]
        commands = self.commands()
        self.assertEqual(commands[:-1], [["rustup", "toolchain", "install", toolchain, "--profile", "minimal"]
                                         for toolchain in installs])
        self.assertEqual(commands[-1], ["cargo", "nextest", "run", "-p", "sail-verus", "--lib", "--locked",
                                        "--profile", "ci", "--run-ignored", "only", "--no-capture", "-E",
                                        f"test(={WITNESSES[2]})"])
        env = self.calls()[-1][2]
        self.assertEqual((env["SAIL_CARGO_RANGE_TOOLCHAINS"], env["SAIL_CARGO_RANGE_DIVERGENT"]),
                         (qualified, "1.87.0"))
        self.run_step("cargo-range", SAIL_CARGO_RANGE_TOOLCHAINS="1.99.0", SAIL_CARGO_RANGE_DIVERGENT="1.80.0")
        self.assertEqual([command[3] for command in self.commands()[:-1]], ["1.99.0", "1.80.0"])

    def test_witnesses(self) -> None:
        for args in (["source-witness"], ["source-witness", "other"], ["boundary-witness"],
                     ["boundary-witness", "other"], ["boundary-witness", "admission", "shapes"]):
            self.assertEqual(self.run_step(*args).returncode, 2, args)
        self.assertNotEqual(self.run_step("source-witness", "mutation-lexer").returncode, 0)
        self.assertNotEqual(self.run_step("boundary-witness", "shapes").returncode, 0)
        self.assertEqual(self.calls(), [])
        self.run_step("source-witness", "mutation-lexer", SAIL_MUTATION_LEXER_CORPUS="/corpus")
        self.assertEqual(self.commands()[0][-1], f"test(={WITNESSES[3]})")
        self.assertIn("--no-capture", self.commands()[0])
        self.run_step("boundary-witness", "admission", SAIL_ACTUAL_ADMISSION_CONFIG="/c")
        self.assertEqual(self.commands(), [["cargo", "nextest", "run", "-p", "sail-verus", "--lib", "--locked",
                                            "--profile", "ci", "--run-ignored", "only", "-E",
                                            f"test(={WITNESSES[0]})"]])
        self.run_step("boundary-witness", "shapes", SAIL_ACTUAL_NATIVE_TUPLES="/t")
        self.assertEqual(self.commands()[0][-1], f"test(={WITNESSES[1]})")

    def e2e_build(self) -> Path:
        result = self.run_step("e2e-build", "out/bin")
        self.assertEqual(result.returncode, 0, result.stderr)
        # Relative to the checkout: every step runs from its root.
        return self.checkout / "out/bin/e2e-bin.tar"

    def test_e2e_build(self) -> None:
        archive = self.e2e_build()
        self.assertEqual(self.commands(), [["cargo", "build", "--release", "--locked", "-p", "sail-solve", "-p",
                                            "sail-shim", "-p", "sail-conformance", "--bins", "--example",
                                            "check_output", "--example", "check_mcp"]])
        names = ["sail", "sail-z3", "sail-kani-supervise", "sail-conformance", "sail-conformance-tee",
                 "examples/check_output", "examples/check_mcp"]
        with tarfile.open(archive) as tar:
            self.assertEqual(tar.getnames(), [*names, "e2e-bin.sha256"])
            sums = tar.extractfile("e2e-bin.sha256").read().decode()
            release = self.checkout / "target/release"
            self.assertEqual(sums, "".join(f"{hashlib.sha256((release / name).read_bytes()).hexdigest()}  {name}\n"
                                           for name in names))
            self.assertEqual(tar.getmember("sail").mode & 0o777, 0o755)
        self.assertNotEqual(self.run_step("e2e-build").returncode, 0)

    def test_e2e_phases(self) -> None:
        archive = self.e2e_build()
        self.assertEqual(self.run_step("e2e", "loader", "flags").returncode, 2)
        result = self.run_step("e2e", "nope")
        self.assertEqual(result.returncode, 2)
        self.assertIn("e2e: unknown phase 'nope'", result.stderr)
        result = self.run_step("e2e", "loader")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("e2e needs the validated prebuilt fork runtime", result.stderr)
        env = {"SAIL_ENGINE_BUILD": "/engine", "SAIL_E2E_PREBUILT": str(archive)}
        result = self.run_step("e2e", "loader", **env, SAIL_E2E_OUTPUT_OUT="/evidence")
        self.assertEqual(result.returncode, 0, result.stderr)
        (tool, args, recorded), = self.calls()
        self.assertEqual((tool, args[1:]), ("test-output", ["loader"]))
        self.assertTrue(args[0].startswith("/tmp/sail-e2e-runtime.") and args[0].endswith("/sail"), args)
        self.assertFalse(Path(args[0]).exists(), "the runtime copy is removed")
        self.assertEqual(recorded["SAIL_E2E_OUTPUT_OUT"], "/evidence")
        self.assertEqual(recorded["SAIL_VERUS_BUILD"], "/engine")
        self.run_step("e2e", "flags", **env)
        self.assertEqual(self.calls()[0][1][1:], ["flags"])
        self.assertEqual(self.calls()[0][2]["SAIL_E2E_OUTPUT_OUT"], f"{self.checkout}/target/e2e-output-evidence")
        self.run_step("e2e", "output", **env, SAIL_STANDALONE_OUT="/standalone")
        commands = self.commands()
        self.assertEqual([commands[0][0], *commands[0][2:]], ["test-output", "loop", "noop"])
        self.assertEqual(commands[1][0], "test-standalone")
        self.assertEqual(commands[1][-4:], ["--runtime", "/engine", "--out", "/standalone"])
        self.run_step("e2e", "managed-copies", **env)
        (tool, args, recorded), = self.calls()
        self.assertEqual((tool, args[1:]), ("test-managed", ["copies"]))
        self.assertEqual(recorded["SAIL_MANAGED_ACCEPTANCE_OUT"], f"{self.checkout}/target/managed-acceptance")
        self.run_step("e2e", "managed", **env, SAIL_MANAGED_ACCEPTANCE_OUT=str(self.base / "managed"))
        self.assertEqual([command[0] for command in self.commands()],
                         ["test-managed", "test-project-budget", "test-claude-code"])
        self.assertEqual(self.commands()[0][2:], ["core"])
        self.assertTrue((self.base / "managed/budget").is_dir())
        result = self.run_step("e2e", "managed", **env, RUN_TEST_FAIL_TEST_PROJECT_BUDGET="5")
        self.assertEqual(result.returncode, 5)
        self.assertEqual([command[0] for command in self.commands()], ["test-managed", "test-project-budget"])
        self.run_step("e2e", "repair", **env, SAIL_CACHE_DIR="/cache")
        commands = self.commands()
        self.assertEqual(commands[0], ["sail-conformance", "fetch", "--tier", "fast", "--project", "verus-examples"])
        self.assertEqual(commands[1][0], "test-repair")
        self.assertEqual(commands[1][3:], ["--engine-build", "/engine", "--verus-source",
                                           "/cache/corpus/verus-7d829946231d", "--out",
                                           f"{self.checkout}/target/repair-acceptance", "--environment-label",
                                           "Linux x86-64 prebuilt-engine CI/local container"])
        result = self.run_step("e2e", "extra", **env, CI="true")
        self.assertEqual(result.returncode, 2)
        self.assertIn("'e2e extra' is local-only", result.stderr)

    def test_e2e_refuses_altered_binaries(self) -> None:
        archive = self.e2e_build()
        with tarfile.open(archive, "a") as tar:
            tar.add(self.checkout / "ci/wait-daemon.py", arcname="sail-z3")
        result = self.run_step("e2e", "loader", SAIL_ENGINE_BUILD="/engine", SAIL_E2E_PREBUILT=str(archive))
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.calls(), [])

    def test_conformance_pr(self) -> None:
        result = self.run_step("conformance", "fast", "pr", CI="true", SAIL_ENGINE_BUILD="/engine")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("cache entries: 1", result.stdout)
        select = ["--tier", "fast", "--project", "verus-examples", "--filter", "/guide/", "--jobs", "4"]
        calls = self.calls()
        commands = self.commands()
        self.assertEqual(commands[0], ["cargo", "build", "--release", "--locked", "-p", "sail-solve", "-p",
                                       "sail-shim", "-p", "sail-conformance", "--bins"])
        self.assertEqual(commands[1], ["sail-conformance", "run", *select, "--out", "conformance-out/pass-through"])
        serve = next(command for command in commands if command[:2] == ["sail", "serve"])
        sock = serve[3]
        self.assertEqual(sock, f"{self.home}/.cache/sail/ci-{Path(sock).stem.removeprefix('ci-')}.sock")
        self.assertEqual(serve[4:], ["--cache", serve[5], "--idle-timeout", "0"])
        rounds = [command for command in commands if command[:2] == ["sail-conformance", "run"]][1:]
        self.assertEqual(rounds, [["sail-conformance", "run", *select, "--out", "conformance-out/cache-fill"],
                                  ["sail-conformance", "run", *select, "--out", "conformance-out/cache-warm"]])
        self.assertTrue(all(env["SAIL_DAEMON_SOCKET"] == sock for tool, args, env in calls
                            if args[:1] == ["run"] and "cache" in args[-1]))
        self.assertEqual(commands[-1], ["sail-conformance", "engine", *select, "--engine-build", "/engine", "--out",
                                        "conformance-out/engine"])
        result = self.run_step("conformance", "fast", "pr", CI="true")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("the engine arm needs the validated prebuilt engine", result.stderr)
        result = self.run_step("conformance", "fast", "pr", SAIL_CONFORMANCE_ENGINE="0")
        self.assertEqual(result.returncode, 0)
        self.assertIn("engine arm explicitly skipped", result.stderr)
        self.assertNotEqual(self.run_step("conformance", "fast", "pr", CI="true", SAIL_CONFORMANCE_ENGINE="0")
                            .returncode, 0)

    def test_conformance_tiers(self) -> None:
        env = {"SAIL_ENGINE_BUILD": "/engine", "SAIL_CONFORMANCE_OUT": "/out"}
        self.run_step("conformance", "standard", **env)
        commands = self.commands()
        self.assertIn("--jobs", commands[1])
        self.assertEqual(commands[1][commands[1].index("--jobs") + 1], "3")
        self.assertEqual(commands[-3:], [
            ["cargo", "xtask", "gen-mutants", "--check"],
            ["cargo", "build", "--release", "--locked", "-p", "sail-bench"],
            ["sail-bench", "mutants", "run", "--catalogue", "corpus/mutants/human-eval.toml", "--per-class", "2",
             "--rounds", "1", "--vstd-lock", "scripts/shipped-deps/Cargo.lock", "--out", "/out/mutants/human-eval"],
        ])
        self.run_step("conformance", "deep", **env)
        self.assertEqual([command[4] for command in self.commands()[-2:]],
                         ["corpus/mutants/alpha.toml", "corpus/mutants/zeta.toml"])
        self.assertEqual(self.commands()[-1][-1], "/out/mutants/zeta")
        self.run_step("conformance", "standard", "--project", "anvil", **env)
        commands = self.commands()
        self.assertEqual(commands[1], ["sail-conformance", "run", "--tier", "standard", "--project", "anvil",
                                       "--jobs", "3", "--out", "/out/pass-through"])
        self.assertEqual(commands[-1][:2], ["sail-conformance", "engine"])

    def test_host_build_verus_source_and_deep_rvt(self) -> None:
        self.run_step("host")
        self.assertEqual(self.commands(), [
            ["cargo", "clippy", "--workspace", "--all-targets", "--locked", "--", "-D", "warnings"],
            ["cargo", "nextest", "run", "--workspace", "--locked", "--profile", "ci"]])
        self.run_step("build-verus-source", "--force", "--fork")
        self.assertEqual(self.commands(), [["cargo", "xtask", "build-verus-source", "--force", "--fork"]])
        self.run_step("deep-rvt", "--filter", "modes::")
        rvt = ["sail-conformance", "rust-verify-test", "--jobs", "4"]
        self.assertEqual(self.commands(), [
            ["cargo", "xtask", "build-verus-source", "--fork"],
            ["cargo", "xtask", "build-verus-source"],
            ["cargo", "build", "--release", "--locked", "-p", "sail-solve", "-p", "sail-shim", "-p",
             "sail-conformance", "--bins"],
            [*rvt, "--out", "conformance-out/rust-verify-test/pass-through", "--filter", "modes::", "--baseline",
             "fork"],
            [*rvt, "--out", "conformance-out/rust-verify-test/stock-oracle", "--filter", "modes::", "--baseline",
             "stock"]])
        result = self.run_step("deep-rvt", "cache")
        self.assertIn("cache entries: 1", result.stdout)
        self.assertEqual([command[5] for command in self.commands() if command[:2] == rvt[:2]][2:],
                         ["conformance-out/rust-verify-test/cache-fill",
                          "conformance-out/rust-verify-test/cache-warm"])

    def test_bench(self) -> None:
        self.assertNotEqual(self.run_step("bench").returncode, 0)
        self.run_step("bench", "cold", "standard", "5", SAIL_BENCH_LABEL="lab")
        commands = self.commands()
        self.assertEqual(commands[0][-2:], ["-p", "sail-bench"])
        self.assertEqual(commands[1][:6], ["sail-bench", "cold", "--tier", "standard", "--rounds", "5"])
        self.assertTrue(commands[1][7].startswith("cold-standard-x86_64-linux-lab-20"), commands[1])
        self.run_step("bench", "edit")
        self.assertEqual(self.commands()[1][:4], ["sail-bench", "edit", "--rounds", "3"])
        self.assertTrue(self.commands()[1][5].startswith("edit-fast-x86_64-linux-ci-"))
        self.run_step("bench", "mutants", "human-eval", "2", SAIL_BENCH_OUT="/bench")
        command = self.commands()[1]
        self.assertEqual(command[:9], ["sail-bench", "mutants", "run", "--catalogue",
                                       "corpus/mutants/human-eval.toml", "--vstd-lock",
                                       "scripts/shipped-deps/Cargo.lock", "--rounds", "2"])
        self.assertTrue(command[10].startswith("/bench/human-eval-20"), command)
        result = self.run_step("bench", "other")
        self.assertEqual(result.returncode, 2)
        self.assertIn("unknown workload other", result.stderr)

    def test_release_and_singular(self) -> None:
        result = self.run_step("release")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("release needs SAIL_RELEASE_OUT", result.stderr)
        self.run_step("release", SAIL_RELEASE_OUT="/rel", SAIL_ENGINE_BUILD="/engine")
        self.assertEqual(self.commands(), [
            ["cargo", "build", "--release", "--locked", "-p", "sail-solve", "-p", "sail-shim"],
            ["release", "stage", "/rel", "/engine"]])
        self.run_step("singular", "--every", "2", SAIL_ENGINE_BUILD="/engine")
        calls = [call for call in self.calls() if call[0] != "wait-daemon"]
        self.assertEqual([[tool, *args] for tool, args, _ in calls[:3]], [
            ["cargo", "xtask", "build-verus-source", "--features=singular"],
            ["cargo", "xtask", "build-verus-source", "--features=singular", "--print-path"],
            ["cargo", "build", "--release", "--locked", "-p", "sail-solve", "-p", "sail-shim", "-p",
             "sail-conformance", "--bins"]])
        self.assertEqual(calls[3][:2], ["sail-conformance", ["run", "--tier", "deep", "--project", "verus-integer-ring",
                                                             "--project", "verified-memory-allocator", "--every", "2",
                                                             "--jobs", "3", "--out", "conformance-out/pass-through"]])
        self.assertEqual(calls[3][2]["SAIL_VERUS_SOURCE_BUILD"], "/fake/singular-build")

    def test_proofs(self) -> None:
        stale = self.checkout / "target/acceptance-proofs/stale"
        stale.parent.mkdir(parents=True)
        stale.write_text("")
        result = self.run_step("proofs", RUN_TEST_PROOF_STATUS="3")
        self.assertEqual(result.returncode, 3)
        (tool, args, env), = self.calls()
        self.assertEqual(tool, "check-acceptance-proofs")
        self.assertEqual(args[:4], ["--stock-archive", "/opt/verus/verus.zip", "--stock-dir",
                                    "/opt/verus/verus-x86-linux"])
        self.assertEqual(Path(env["GIT_CONFIG_VALUE_0"]).resolve(), self.checkout.resolve())
        self.assertEqual(sorted(path.name for path in stale.parent.iterdir()), ["result.json"])
        self.assertFalse(Path(args[-1]).parent.exists(), "the scratch directory is removed")
        self.assertEqual(self.run_step("proofs").returncode, 0)


if __name__ == "__main__":
    unittest.main()
