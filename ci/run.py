#!/usr/bin/env python3
"""The CI steps. Every GitHub workflow runs these inside the CI image
(ci/Dockerfile), and `ci/local.py <step>` runs them in the same image
locally, so CI and local results come from one definition.

  gate                 fmt, clippy, tests, doctests, rustdoc, layering,
                       cargo-deny, docs/benchmarks.md freshness
  proofs               direct pinned stock-Verus model proofs and all
                       deliberate guard-removal controls; no Sail driver
  refinements          source-shared production bodies and refinement controls
  solver               the tests that need the pinned Z3 (real-solver,
                       cached-session and fault-injection suites)
  source-witness mutation-lexer
                       local-only exact source-corpus witness; requires
                       SAIL_MUTATION_LEXER_CORPUS from its owning runner
  boundary-witness admission|shapes
                       local-only external compiler witnesses; requires
                       frozen inputs and the owning bounded runner
  cargo-range          local-only: the build-script protocol self-test
                       (ADR 0084) against every qualified Cargo release
                       (SAIL_CARGO_RANGE_TOOLCHAINS) and a divergent
                       control (SAIL_CARGO_RANGE_DIVERGENT), installing
                       them with rustup; SAIL_CARGO_RANGE_CANDIDATES only
                       reports unqualified candidates' results
  e2e-build DIR        CI only: build the e2e binaries once (release sail,
                       sail-z3, sail-conformance, check_output, check_mcp)
                       into DIR/e2e-bin.tar, which every e2e phase job
                       unpacks (SAIL_E2E_PREBUILT) instead of building
  e2e [legacy|managed|managed-copies|managed-native|scripts|repair|output|loader|flags|extra|cargo-range]
                       Run all phases by default; CI runs them in parallel.
                       `sail new` writes what stock `cargo verus new`
                       writes, and its lib and bin projects verify;
                       `sail verify` (managed verification, the default,
                       ADR 0046, on Sail's Verus, the fork runtime,
                       ADR 0043) vs stock `cargo verus verify` (with the
                       toolchain Sail selects for its Cargo, ADR 0058) on
                       a fresh project, cold and warm: identical output
                       and exit;
                       then `sail verify --output json`: unchanged stderr
                       and exit, a sail-project-result whose requested
                       report agrees with Verus's own --output-json; then
                       one `verify` call through `sail mcp`, agreeing with
                       that document; managed receipts, durable jobs and
                       asynchronous MCP (`managed`), and reuse across build
                       scripts (`scripts`; one project with `managed` when
                       all phases run); repair CLI/MCP against a
                       validated prebuilt engine
  conformance kani TIER [ARGS...]
                       local-only: Sail's Kani backend against the original
                       Kani driver run twice per harness on
                       corpus/kani-corpus.toml, SAIL_KANI_ROUNDS rounds
                       (default 3), then the fault arm (ADR 0183)
  conformance TIER [pr | SELECTION...]
                       plain stock Verus vs Sail's Verus (the fork) run as
                       `sail verify` runs it (sail-z3 and the managed
                       driver's logging flags; ADR 0046): without the
                       daemon, then with the cache on (fill, then warm),
                       then the source-engine arm (validated prebuilt
                       engine vs plain Verus on verdicts and diagnostics).
                       standard and deep (without a selection) then run
                       the mutation suite (ADR 0063): two mutants per
                       class of human-eval, or every catalogue;
                       `pr` limits the fast tier to the guide examples;
                       otherwise extra arguments (for example
                       `--project anvil`) are passed to sail-conformance
  host                 local-only, outside the image, on the developer's
                       own machine (macOS or Linux): clippy and the
                       non-solver tests
  bench WORKLOAD TIER ROUNDS
                       a sail-bench workload (cold|warm|edit); `bench
                       mutants NAME ROUNDS` runs corpus/mutants/NAME.toml
  release              local-only: stage the Linux release tree (binaries
                       and the prebuilt engine) in $SAIL_RELEASE_OUT for
                       scripts/release.sh, with the native temporal
                       worker and its installation manifest
  build-verus-source [--force] [--keep-intermediates] [--fork]
                       a source build of the pinned Verus commit with its
                       rust_verify_test binaries, under the cache
  singular [ARGS...]   local-only: deep conformance of the Singular projects
                       against a Singular source build (ci/local-singular.py)
  deep-rvt [cache] [ARGS...]
                       deep tier: the fork's rust_verify_test suite with
                       exact fork vs sail-z3 checks, then the original
                       stock-with-and-without-shim control (ADR 0042);
                       with `cache`, then also with the cache daemon (fill,
                       warm). ARGS go to `sail-conformance
                       rust-verify-test` (for example --filter modes::)

CI runs gate, solver, e2e and `conformance fast pr`. Every other tier
(including `proofs` and `refinements`) and every benchmark is local-only:
run them with ci/local.py (`host` runs directly: ci/run.py host). A failing
command ends the step with that command's exit status; a local-only step
under CI=true exits 2.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
from collections.abc import Callable, Sequence
from contextlib import ExitStack
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STEPS = ("gate", "proofs", "refinements", "solver", "source-witness", "boundary-witness", "cargo-range",
         "e2e-build", "e2e", "conformance", "host", "bench", "release", "build-verus-source", "singular",
         "deep-rvt")
PHASES = ("legacy", "managed", "managed-copies", "managed-native", "scripts", "repair", "output", "loader",
          "flags", "extra", "cargo-range")
PHASE_LIST = "|".join(PHASES)

# The binaries every e2e phase uses, relative to target/release.
E2E_BINARIES = ("sail", "sail-z3", "sail-kani-supervise", "sail-conformance", "sail-conformance-tee",
                "examples/check_output", "examples/check_mcp")

# Every qualified Cargo release (QUALIFIED_CARGO in
# crates/sail-verus/src/managed/build_environment.rs, ADR 0084).
CARGO_RANGE_QUALIFIED = ("1.93.0 1.93.1 1.94.0 1.94.1 1.95.0 1.96.0 1.96.1 1.97.0 1.97.1 1.98.0 1.98.1 "
                         "1.99.0 1.99.1")

# Ignored entrypoints that belong to local compiler, toolchain or source-corpus
# witnesses. Their owning runners provide the captured inputs; missing-input
# failures stay strict. They are not pinned-Z3 solver fixtures.
ADMISSION_WITNESS = "managed::shipped::native::admission_actual_tests::actual_native_admission_child"
SHAPES_WITNESS = "managed::shipped::native::native_shape::tests::actual_retained_native_shapes"
CARGO_RANGE_TEST = "managed::build_environment::tests::qualified_cargo_range_self_test"
LEXER_WITNESS = "mutate::lexer::tests::original_corpus_has_identical_tokens_and_offsets"

# The gate's Python checks, in order, before the Rust gate.
GATE_PYTHON = (
    "scripts/crate-resources.py check",
    "scripts/test-publish-crates.py",
    "ci/test-completion.py",
    "ci/test-image-tag.py",
    "ci/test-wait-daemon.py",
    "ci/test-pin-action-rustup.py",
    "ci/test-github-action-archive.py",
    "ci/test-smoke-dive-image.py",
    "ci/test-run.py",
    "ci/test-local.py",
    "ci/selftest-claude-code.py",
    "ci/selftest-portfolio.py",
    "ci/test-qualify-expansion.py",
    "scripts/test-check-workflows.py",
    "-I tools/test_ai_markers.py",
    "tools/bin/ai-markers shell",  # the shell ratchet: the pinned binary, not Python
    "scripts/test-runtime-scan.py",
    "scripts/test-ci-report-snippet.py",
    "scripts/test-ci-report-workspace.py",
    "scripts/test-release-smoke.py",
    "scripts/test-reader-gate.py",
    # The image's engine installer: corrupt or stale runtimes never install.
    "ci/test-engine-artifact.py",
    "ci/test-fetch-cvc5.py",
    "ci/test-kani-bundle.py",
    "ci/test-kani-toolchain.py",
    "ci/test-kani-install.py",
    "ci/test-kani-fetch.py",
    "engine/verus/test-engine-oracle.py",
    "ci/test-output-evidence.py",
    "ci/test-local-target.py",
    "ci/test-timeout.py",
    "scripts/check-links.py",
    "scripts/test-check-links.py",
    "scripts/test-perf-matrix.py",
    "scripts/test-verus-determinism.py",
    "scripts/test-perf-mem.py",
    "scripts/test-perf-mac-quiet.py",
    "scripts/test-perf-real-command.py",
    "scripts/test-perf-real.py",
    "scripts/test-perf-loops.py",
    "scripts/test-perf-corpus.py",
    "corpus/repros/test-repro-ports.py",
    "scripts/test-perf-real-report.py",
    "scripts/test-perf-host-sync.py",
    "scripts/test-perf-host-up.py",
    "scripts/test-perf-host-down.py",
    "scripts/test-perf-host-mac.py",
    "scripts/test-sail-stop-daemon.py",
    "scripts/test-pre-commit-hook.py",
    "scripts/test-perf-fleet.py",
    "scripts/test-kani-solver-selection.py",
    "scripts/test-check-acceptance-proofs.py",
    "scripts/test-check-acceptance-refinements.py",
    "scripts/test-install.py",
    "scripts/test-github-action.py",
    "scripts/test-kani-cache-action.py",
    "scripts/test-release-notes.py",
    "scripts/test-stage-temporal-worker.py",
    "scripts/test-bench-cargo-compare.py",
)

LEGACY_LIB = """\
use vstd::prelude::*;

verus! {

pub fn max(a: u32, b: u32) -> (r: u32)
    ensures r >= a, r >= b, r == a || r == b,
{ if a > b { a } else { b } }

pub fn bad(x: u32) -> (r: u32)
    ensures r > x,
{ x }

} // verus!
"""


class Exit(Exception):
    """End the step with ``code``, as a failing command under ``set -e`` would."""

    def __init__(self, code: int, message: str | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.message = message


def env_flag(name: str) -> str:
    return os.environ.get(name, "")


def in_ci() -> bool:
    return env_flag("CI") == "true"


def local_only(*words: str) -> None:
    """CI runs only the fast, per-PR steps (ADR 0013). Long runs are local-only."""
    if in_ci():
        raise Exit(2, f"ci/run.py: '{' '.join(words)}' is local-only (ADR 0013); "
                      "run it locally (see AGENTS.md Gates)")


def require_env(name: str, message: str) -> str:
    value = env_flag(name)
    if not value:
        raise Exit(1, f"ci/run.py: {name}: {message}")
    return value


def sh(command: Sequence[str | Path], *, env: dict[str, str] | None = None, cwd: Path | None = None,
       stdout: int | None = None, stderr: int | None = None, check: bool = True) -> int:
    """Run ``command``; a failure ends the step with its status unless ``check`` is false."""
    sys.stdout.flush()
    full_env = None if env is None else {**os.environ, **env}
    code = subprocess.run([str(part) for part in command], env=full_env, cwd=cwd, stdout=stdout,
                          stderr=stderr, check=False).returncode
    if check and code != 0:
        raise Exit(code)
    return code


def python(*args: str | Path, **kwargs: object) -> int:
    """Run a Python script with the ``python3`` on PATH, as the CI image provides it."""
    return sh(["python3", *args], **kwargs)  # type: ignore[arg-type]


def capture(command: Sequence[str | Path], **kwargs: object) -> str:
    sys.stdout.flush()
    result = subprocess.run([str(part) for part in command], stdout=subprocess.PIPE, text=True, check=False,
                            **kwargs)  # type: ignore[call-overload]
    if result.returncode != 0:
        raise Exit(result.returncode)
    return result.stdout.rstrip("\n")


def release_build(*args: str) -> None:
    sh(["cargo", "build", "--release", "--locked", "-p", "sail-solve", "-p", "sail-shim", *args])


def e2e_build() -> None:
    release_build("-p", "sail-conformance", "--bins", "--example", "check_output", "--example", "check_mcp")


def nextest(*args: str) -> None:
    sh(["cargo", "nextest", "run", *args])


def count_files(directory: Path) -> int:
    """``find DIR -type f | wc -l``; a missing directory fails the step as find would."""
    if not directory.is_dir():
        raise Exit(1, f"find: '{directory}': No such file or directory")
    return sum(1 for path in directory.rglob("*") if path.is_file() and not path.is_symlink())


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_sums(directory: Path, sums: str) -> None:
    """``sha256sum --quiet -c``: every listed file must exist with its digest."""
    for line in (directory / sums).read_text().splitlines():
        digest, name = line.split(None, 1)
        name = name.lstrip("*")
        if not (directory / name).is_file() or sha256(directory / name) != digest:
            raise Exit(1, f"{name}: FAILED")


def unpack_e2e_binaries(archive: str) -> None:
    """Unpack the binaries `e2e-build` packed in this CI run, checking every
    file against the digests packed with them; a missing or altered file fails the phase."""
    release = ROOT / "target/release"
    release.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive) as tar:
        tar.extractall(release, filter="tar")
    check_sums(release, "e2e-bin.sha256")


class Daemon:
    """A cache daemon on a fresh cache, killed when the step ends."""

    def __init__(self, stack: ExitStack) -> None:
        self.sock = Path.home() / f".cache/sail/ci-{os.getpid()}.sock"
        self.cache = Path(tempfile.mkdtemp()) / "cache"
        self.sock.parent.mkdir(parents=True, exist_ok=True)
        sys.stdout.flush()
        process = subprocess.Popen(["./target/release/sail", "serve", "--socket", str(self.sock), "--cache",
                                    str(self.cache), "--idle-timeout", "0"])
        stack.callback(process.terminate)
        spec = importlib.util.spec_from_file_location("wait_daemon", ROOT / "ci/wait-daemon.py")
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        message = module.wait(self.sock, lambda: process.poll() is None)
        if message is not None:
            raise Exit(1, message)


def step_proofs(step: str, args: list[str], stack: ExitStack) -> None:
    local_only(step, *args)
    script, artifact = "scripts/check-acceptance-proofs.py", "acceptance-proofs"
    if step == "refinements":
        script, artifact = "scripts/check-acceptance-refinements.py", "acceptance-refinements"
    target = ROOT / "target" / artifact
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    with tempfile.TemporaryDirectory() as temporary:
        checked = Path(temporary) / "checked"
        # Git trust is restricted to this already executing checkout. No private
        # dependency authentication or injected Git helper is needed for blob reads.
        status = python(script, "--stock-archive", "/opt/verus/verus.zip", "--stock-dir",
                        "/opt/verus/verus-x86-linux", "--out", checked, check=False,
                        env={"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "safe.directory",
                             "GIT_CONFIG_VALUE_0": str(ROOT)})
        if checked.is_dir():
            shutil.copytree(checked, target, symlinks=True, dirs_exist_ok=True)
    raise Exit(status)


def step_gate(args: list[str], stack: ExitStack) -> None:
    for check in GATE_PYTHON:
        if check.endswith(".sh"):
            sh(["bash", check])
        elif check.startswith("tools/bin/"):
            binary, *rest = check.split()
            sh([ROOT / binary, *rest, "--root", ROOT])
        else:
            python(*check.split())
    sh(["cargo", "fmt", "--all", "--check"])
    sh(["cargo", "clippy", "--workspace", "--all-targets", "--locked", "--", "-D", "warnings"])
    nextest("--workspace", "--locked", "--profile", "ci")
    target = env_flag("CARGO_TARGET_DIR") or "target"
    python("scripts/test-temporal-cache-paths.py", "--stage", f"{target}/debug/sail",
           f"{target}/debug/sail-runtime-worker")
    # check_mcp drives the e2e legacy phase; its own unit tests stay here.
    sh(["cargo", "test", "--locked", "-p", "sail-solve", "--example", "check_mcp"])
    sh(["cargo", "test", "--workspace", "--doc", "--locked"])
    sh(["cargo", "doc", "--workspace", "--no-deps", "--locked"], env={"RUSTDOCFLAGS": "-D warnings"})
    sh(["cargo", "xtask", "check-layering"])
    sh(["cargo", "deny", "--locked", "check"])
    (ROOT / "target").mkdir(exist_ok=True)
    results = sorted(str(path.relative_to(ROOT)) for path in (ROOT / "bench/results").glob("*.json"))
    sh(["cargo", "run", "-q", "--locked", "-p", "sail-bench", "--", "report", "--out", "target/benchmarks.md",
        *(results or ["bench/results/*.json"])])
    sh(["diff", "-u", "docs/benchmarks.md", "target/benchmarks.md"])


def step_solver(args: list[str], stack: ExitStack) -> None:
    require_env("SAIL_TEST_Z3", "SAIL_TEST_Z3 must name the pinned z3 (set in the CI image)")
    witnesses = " or ".join(f"test(={name})" for name in
                            (ADMISSION_WITNESS, SHAPES_WITNESS, CARGO_RANGE_TEST, LEXER_WITNESS))
    nextest("--workspace", "--locked", "--profile", "ci", "--run-ignored", "only", "-E", f"not ({witnesses})")


def step_cargo_range(args: list[str], stack: ExitStack) -> None:
    # The build-script protocol self-test (ADR 0084) against real rustup
    # toolchains: every qualified Cargo must pass; every divergent one must
    # be unqualified and fail. Installs the toolchains (network), so local-only.
    local_only("cargo-range")
    os.environ["SAIL_CARGO_RANGE_TOOLCHAINS"] = env_flag("SAIL_CARGO_RANGE_TOOLCHAINS") or CARGO_RANGE_QUALIFIED
    os.environ["SAIL_CARGO_RANGE_DIVERGENT"] = env_flag("SAIL_CARGO_RANGE_DIVERGENT") or "1.87.0"
    toolchains = " ".join((os.environ["SAIL_CARGO_RANGE_TOOLCHAINS"], os.environ["SAIL_CARGO_RANGE_DIVERGENT"],
                           env_flag("SAIL_CARGO_RANGE_CANDIDATES"))).split()
    for toolchain in toolchains:
        sh(["rustup", "toolchain", "install", toolchain, "--profile", "minimal"])
    nextest("-p", "sail-verus", "--lib", "--locked", "--profile", "ci", "--run-ignored", "only", "--no-capture",
            "-E", f"test(={CARGO_RANGE_TEST})")


def step_source_witness(args: list[str], stack: ExitStack) -> None:
    local_only("source-witness")
    if args != ["mutation-lexer"]:
        raise Exit(2, "source-witness: expected mutation-lexer")
    require_env("SAIL_MUTATION_LEXER_CORPUS", "requires an explicit captured Rust source inventory")
    nextest("-p", "sail-verus", "--lib", "--locked", "--profile", "ci", "--run-ignored", "only", "--no-capture",
            "-E", f"test(={LEXER_WITNESS})")


def step_boundary_witness(args: list[str], stack: ExitStack) -> None:
    local_only("boundary-witness")
    if len(args) != 1 or args[0] not in ("admission", "shapes"):
        raise Exit(2, "boundary-witness: expected admission|shapes")
    if args[0] == "admission":
        require_env("SAIL_ACTUAL_ADMISSION_CONFIG", "requires frozen actual compiler admission inputs")
        test = ADMISSION_WITNESS
    else:
        require_env("SAIL_ACTUAL_NATIVE_TUPLES", "requires retained genuine Cargo tuple evidence")
        test = SHAPES_WITNESS
    nextest("-p", "sail-verus", "--lib", "--locked", "--profile", "ci", "--run-ignored", "only",
            "-E", f"test(={test})")


def step_e2e_build(args: list[str], stack: ExitStack) -> None:
    if not args or not args[0]:
        raise Exit(1, "ci/run.py: usage: ci/run.py e2e-build DIR")
    out = Path(args[0])
    out.mkdir(parents=True, exist_ok=True)
    out = out.resolve()
    e2e_build()
    release = ROOT / "target/release"
    sums = "".join(f"{sha256(release / name)}  {name}\n" for name in E2E_BINARIES)
    (release / "e2e-bin.sha256").write_text(sums)
    with tarfile.open(out / "e2e-bin.tar", "w", format=tarfile.GNU_FORMAT) as tar:
        for name in (*E2E_BINARIES, "e2e-bin.sha256"):
            tar.add(release / name, arcname=name)


def compare(work: Path, expected: str, actual: str, parts: Sequence[str], what: str) -> None:
    """Byte-compare ``expected.PART`` and ``actual.PART``; show a diff and fail on a difference."""
    for part in parts:
        if (work / f"{expected}.{part}").read_bytes() != (work / f"{actual}.{part}").read_bytes():
            print(f"e2e: {what} {part} differs from plain cargo verus verify", file=sys.stderr, flush=True)
            sh(["diff", "-u", work / f"{expected}.{part}", work / f"{actual}.{part}"], stdout=sys.stderr.fileno(),
               check=False)
            raise Exit(1)


def legacy_phase(sail: str, stack: ExitStack) -> None:
    """`sail new`, then `sail verify` vs `cargo verus verify` cold and warm,
    `--output json`, one MCP `verify` call and the portfolio."""
    check_output = str(ROOT / "target/release/examples/check_output")
    check_mcp = str(ROOT / "target/release/examples/check_mcp")
    work = Path(tempfile.mkdtemp())
    os.environ["SAIL_CACHE_DIR"] = str(work / "cache")
    # Stock runs with the toolchain Sail selects for its Cargo (ADR 0058).
    stock = {"RUSTUP_TOOLCHAIN": capture(["python3", ROOT / "ci/stock-toolchain.py", sail])}
    sh(["cargo", "verus", "new", "--lib", "demo"], cwd=work, stdout=subprocess.DEVNULL)
    # `sail new` (#148): the project stock `cargo verus new` at the pinned
    # release writes, so its vstd is the pinned one, and it verifies as
    # created. The first run also builds vstd into the Sail target dir.
    for kind in ("lib", "bin"):
        (work / f"sail-new-{kind}").mkdir()
        sh([sail, "new", f"--{kind}", "demo"], cwd=work / f"sail-new-{kind}")
    if sh(["diff", "-r", "-x", ".git", work / "demo", work / "sail-new-lib/demo"], check=False) != 0:
        raise Exit(1, "e2e: sail new --lib differs from stock cargo verus new --lib")
    demo = work / "demo"
    os.chdir(demo)
    (demo / "src/lib.rs").write_text(LEGACY_LIB)

    def start(label: str, command: Sequence[str], target: str, extra: dict[str, str] | None = None
              ) -> Callable[[], None]:
        (demo / "src/lib.rs").touch()
        out = (work / f"{label}.out").open("wb")
        err = (work / f"{label}.err").open("wb")
        sys.stdout.flush()
        process = subprocess.Popen(command, stdout=out, stderr=err,
                                   env={**os.environ, "CARGO_TARGET_DIR": str(work / target), **(extra or {})})

        def finish() -> None:
            code = process.wait()
            out.close()
            err.close()
            (work / f"{label}.rc").write_text(f"{code}\n")
        return finish

    # Stock (the oracle) keeps its own Cargo target directory. Managed
    # `sail verify` builds in its own target under the Sail cache whatever
    # CARGO_TARGET_DIR says; the variable reaches only setups it verifies
    # as plain Cargo-Verus does (ADR 0046), which then do not share stock's.
    def plain_run(label: str, *args: str) -> None:
        start(label, ["cargo", "verus", "verify", *args], "target-plain", stock)()

    def sail_run(label: str, *args: str) -> None:
        start(label, [sail, "verify", *args], "target-sail")()

    # Warm-up: the first build of a fresh project also builds its vstd
    # dependency; afterwards every run below re-verifies only the crate.
    # Stock's cold build runs while the `sail new` projects verify (their
    # first run verifies vstd for Sail); neither's output is compared.
    plain_warmup = start("warmup", ["cargo", "verus", "verify"], "target-plain", stock)
    for kind in ("lib", "bin"):
        out, err = work / f"new-{kind}.out", work / f"new-{kind}.err"
        with out.open("wb") as stdout, err.open("wb") as stderr:
            code = sh([sail, "verify"], cwd=work / f"sail-new-{kind}/demo", stdout=stdout.fileno(),
                      stderr=stderr.fileno(), env={"CARGO_TARGET_DIR": str(work / "target-sail")}, check=False)
        if code != 0:
            print(f"e2e: the project sail new --{kind} created does not verify", file=sys.stderr)
            sys.stderr.buffer.write(out.read_bytes() + err.read_bytes())
            raise Exit(1)
        if not any(b"verification results:: 1 verified, 0 errors" in path.read_bytes() for path in (out, err)):
            raise Exit(1)
    print("e2e: sail new: lib identical to cargo verus new; lib and bin verify", flush=True)
    plain_warmup()
    plain_run("plain")
    sail_run("sailwarmup")
    sail_run("cold")
    sail_run("warm")
    for label in ("cold", "warm"):
        compare(work, "plain", label, ("rc", "out", "err"), label)
    # The deliberate failure must be reported, and the cache must be used.
    if b"postcondition not satisfied" not in (work / "plain.err").read_bytes():
        raise Exit(1)
    entries = count_files(work / "cache/results/v2")
    print(f"e2e: identical to cargo verus verify (exit {(work / 'plain.rc').read_text().strip()}); "
          f"cache entries: {entries}", flush=True)
    if entries <= 0:
        raise Exit(1)
    # `--output json` (ADR 0014, ADR 0046): stderr and exit code unchanged,
    # stdout one sail-project-result whose requested target's schema-v2
    # report agrees with Verus's own --output-json. The runs above filled
    # the cache, so every answer is served from it.
    sail_run("json", "--output", "json")
    plain_run("verusjson", "--", "--output-json", "--time")
    compare(work, "plain", "json", ("rc", "err"), "--output json")
    sh([check_output, work / "json.out", work / "verusjson.out", "--attribution", "complete", "--source", "cache"])
    # `sail mcp` (ADR 0016): one real `verify` tool call. Its verdicts must
    # equal `sail verify --output json`'s, and its report must pass the same
    # checks against Verus's own --output-json.
    (demo / "src/lib.rs").touch()
    sh([check_mcp, sail, demo, work / "json.out", work / "mcp.json"],
       env={"CARGO_TARGET_DIR": str(work / "target-sail")})
    sh([check_output, work / "mcp.json", work / "verusjson.out", "--attribution", "complete", "--source", "cache"])
    python(str(ROOT / "ci/test-portfolio.py"))


def step_e2e(args: list[str], stack: ExitStack) -> None:
    if len(args) > 1:
        raise Exit(2, f"e2e: expected at most one phase: {PHASE_LIST}")
    phase = args[0] if args else "full"
    if phase != "full" and phase not in PHASES:
        raise Exit(2, f"e2e: unknown phase '{phase}'; expected {PHASE_LIST}")
    evidence = env_flag("SAIL_E2E_OUTPUT_OUT") or str(ROOT / "target/e2e-output-evidence")
    os.environ.pop("SAIL_E2E_OUTPUT_OUT", None)
    # Sail runs its own Verus, the validated fork runtime the image installs
    # (ADR 0043); stock `cargo verus` on PATH is only the oracle.
    engine = require_env("SAIL_ENGINE_BUILD",
                         "e2e needs the validated prebuilt fork runtime, the Verus Sail runs")
    os.environ["SAIL_VERUS_BUILD"] = engine
    # CI builds once for every phase (`e2e-build`); locally, build here.
    if env_flag("SAIL_E2E_PREBUILT"):
        unpack_e2e_binaries(env_flag("SAIL_E2E_PREBUILT"))
    else:
        e2e_build()
    # Copy the release runtime under /tmp. A host-mounted checkout can have an
    # unsupported FUSE ancestor even when target/ is a Linux volume. Execute
    # exact copied runtime bytes under /tmp, so managed freshness can observe
    # every runtime path on the native kernel.
    runtime = Path(tempfile.mkdtemp(prefix="sail-e2e-runtime.", dir="/tmp"))
    stack.callback(shutil.rmtree, runtime, ignore_errors=True)
    for name in ("sail", "sail-z3"):
        shutil.copy2(ROOT / "target/release" / name, runtime / name)
        (runtime / name).chmod(0o700)
    sail = str(runtime / "sail")

    def output_part(*part: str) -> None:
        python("ci/test-output.py", sail, *part, cwd=ROOT, env={"SAIL_E2E_OUTPUT_OUT": evidence})

    if phase in ("full", "legacy"):
        legacy_phase(sail, stack)
    if phase in ("full", "output"):
        # `sail verify` against plain `cargo verus verify` across the edit loop
        # (ADR 0046), then unchanged-call replay and its misses (ADR 0082).
        output_part("loop", "noop")
        Path(evidence).mkdir(parents=True, exist_ok=True)
        standalone = env_flag("SAIL_STANDALONE_OUT") or str(
            Path(tempfile.mkdtemp(prefix="standalone.", dir=evidence)) / "evidence")
        python(str(ROOT / "ci/test-standalone.py"), "--sail", sail, "--stock", shutil.which("verus") or "",
               "--runtime", engine, "--out", standalone)
    if phase in ("full", "loader"):
        # A loader variable: verified without proof reuse, with one note.
        output_part("loader")
    if phase in ("full", "flags"):
        # The setups verified as plain Cargo-Verus verifies them.
        output_part("flags")
    if phase == "extra" or (phase == "full" and not in_ci()):
        # `-- --output-json --time` and a workspace: four cold builds, so
        # local-only (ADR 0013).
        local_only("e2e", "extra")
        output_part("extra")
    if phase == "cargo-range":
        # Projects pinning another qualified Cargo, and an unqualified one
        # (ADR 0084): several cold builds per toolchain, so local-only and
        # never part of `full`.
        local_only("e2e", "cargo-range")
        toolchains = (env_flag("SAIL_CARGO_RANGE_E2E") or "1.97.1 1.98.0 1.99.1").split() + \
            (env_flag("SAIL_CARGO_RANGE_E2E_UNQUALIFIED") or "1.92.0").split()
        for toolchain in toolchains:
            sh(["rustup", "toolchain", "install", toolchain, "--profile", "minimal"])
        output_part("cargo-range")
    if phase in ("full", "managed", "managed-copies", "managed-native", "scripts"):
        managed_evidence = env_flag("SAIL_MANAGED_ACCEPTANCE_OUT") or str(ROOT / "target/managed-acceptance")
        # Bounded complete-report receipts: reuse, missing evidence and a failing
        # proof edit with restored timestamps, compared with the pinned Verus.
        # Fresh copies, native compilation and build-script cases run in their
        # own CI phases; the full local run checks every case on one project.
        part = {"full": "all", "managed": "core", "managed-copies": "copies", "managed-native": "native",
                "scripts": "scripts"}[phase]
        python(str(ROOT / "ci/test-managed.py"), sail, part, env={"SAIL_MANAGED_ACCEPTANCE_OUT": managed_evidence})
        if phase in ("full", "managed"):
            # Exercise automatic idle maintenance through the real CLI daemon;
            # manual pruning alone cannot detect a mismatched project-cache root.
            budget = Path(tempfile.mkdtemp(prefix="sail-budget-e2e.", dir="/tmp"))
            code = python(str(ROOT / "ci/test-project-budget.py"), "--sail", sail, "--runtime", engine,
                          "--out", budget / "evidence", check=False)
            shutil.copytree(budget, Path(managed_evidence) / "budget", symlinks=True, dirs_exist_ok=True,
                            ignore=shutil.ignore_patterns("cache"))
            shutil.rmtree(budget, ignore_errors=True)
            if code != 0:
                raise Exit(code)
            # A real MCP client (pinned Claude Code) must list sail's tools.
            python(str(ROOT / "ci/test-claude-code.py"), sail)
    if phase in ("full", "repair"):
        os.chdir(ROOT)
        require_env("SAIL_ENGINE_BUILD", "repair acceptance requires the validated prebuilt engine")
        # The pinned Verus source that repair fixtures use for Cargo's ordinary
        # builtin/macro dependencies. The engine runtime comes from the image;
        # this never builds Verus.
        sh(["./target/release/sail-conformance", "fetch", "--tier", "fast", "--project", "verus-examples"])
        cache = env_flag("SAIL_CACHE_DIR") or str(Path.home() / ".cache/sail")
        python(str(ROOT / "ci/test-repair.py"), "--sail", sail, "--engine-build", engine, "--verus-source",
               f"{cache}/corpus/verus-7d829946231d", "--out",
               env_flag("SAIL_REPAIR_ACCEPTANCE_OUT") or str(ROOT / "target/repair-acceptance"),
               "--environment-label", "Linux x86-64 prebuilt-engine CI/local container")


def step_host(args: list[str], stack: ExitStack) -> None:
    # Code must build, lint and test on macOS and Linux alike. CI runs only
    # Linux, so run this on a Mac before pushing platform-specific changes.
    local_only("host", *args)
    sh(["cargo", "clippy", "--workspace", "--all-targets", "--locked", "--", "-D", "warnings"])
    nextest("--workspace", "--locked", "--profile", "ci")


def kani_conformance(args: list[str]) -> None:
    # Kani conformance (ADR 0183), local-only: Sail's Kani backend against
    # the original driver run twice per harness, SAIL_KANI_ROUNDS rounds
    # (default 3), then the fault arm. Native Linux x86-64 and macOS arm64.
    local_only("conformance", "kani", *args)
    tier, rest = (args[0], args[1:]) if args else ("fast", [])
    release_build("-p", "sail-conformance", "--bins")
    if sh(["./target/release/sail", "engine", "status", "--backend", "kani"], stdout=subprocess.DEVNULL,
          stderr=subprocess.DEVNULL, check=False) != 0:
        sh(["./target/release/sail", "engine", "install", "--backend", "kani"])
    # Stock Kani is the oracle; Sail runs its fork bundle (ADR 0187).
    cache = env_flag("SAIL_CACHE_DIR") or f"{env_flag('XDG_CACHE_HOME') or Path.home() / '.cache'}/sail"
    if (platform.system(), platform.machine()) == ("Darwin", "arm64"):
        host, suffix = "macos", "macos-aarch64"
    else:
        host, suffix = "linux", "linux-x86_64"
    stock = f"{cache}/kani-stock-0.68.0-{suffix}"
    if not Path(stock).is_dir():
        python("ci/kani-fetch.py", "--bundle-pin", f"engine/kani/bundle-{host}.json", "--destination", stock)
    out = f"{env_flag('SAIL_CONFORMANCE_OUT') or 'conformance-out'}/kani-{tier}"
    sh(["./target/release/sail-conformance", "kani", "run", "--tier", tier, "--rounds",
        env_flag("SAIL_KANI_ROUNDS") or "3", "--jobs", env_flag("SAIL_KANI_JOBS") or "8", "--sail",
        "./target/release/sail", "--stock-runtime", stock, "--out", f"{out}/run", *rest])
    # The fault arm's Sail has its integrity supervisor run a faulty cbmc
    # (ADR 0182), a feature no released build carries; it builds apart.
    sh(["cargo", "build", "--release", "--locked", "-p", "sail-solve", "--features", "kani-fault-injection",
        "--bin", "sail", "--bin", "sail-kani-supervise", "--target-dir", "target/fault-injection"])
    sh(["./target/release/sail-conformance", "kani", "fault", "--sail", "./target/fault-injection/release/sail",
        "--out", f"{out}/fault"])


def step_conformance(args: list[str], stack: ExitStack) -> None:
    tier, rest = (args[0], args[1:]) if args else ("fast", [])
    if tier == "kani":
        kani_conformance(rest)
        return
    first = rest[0] if rest else ""
    if not (tier == "fast" and first == "pr"):
        local_only("conformance", tier, *rest)
    release_build("-p", "sail-conformance", "--bins")
    select = ["--tier", tier, *rest]
    if first == "pr":
        select = ["--tier", "fast", "--project", "verus-examples", "--filter", "/guide/"]
    jobs = "4" if tier == "fast" else "3"
    out = env_flag("SAIL_CONFORMANCE_OUT") or "conformance-out"
    conformance = "./target/release/sail-conformance"
    # The Sail side runs Verus as `sail verify` does (ADR 0046): first with
    # no daemon, as when the cache is unavailable.
    sh([conformance, "run", *select, "--jobs", jobs, "--out", f"{out}/pass-through"])
    # With the cache on: fill, then warm. A difference in either is a failure.
    daemon = Daemon(stack)
    for round_ in ("fill", "warm"):
        sh([conformance, "run", *select, "--jobs", jobs, "--out", f"{out}/cache-{round_}"],
           env={"SAIL_DAEMON_SOCKET": str(daemon.sock)})
    entries = count_files(daemon.cache / "v2")
    print(f"cache entries: {entries}", flush=True)
    if entries <= 0:
        raise Exit(1)
    # Source-engine arm (ADR 0027): the validated prebuilt engine's focused
    # and full phases, the full phase compared with plain Verus like the arms
    # above. The CI image always provides the engine; a host run without one
    # must opt out explicitly, and CI cannot.
    if env_flag("SAIL_CONFORMANCE_ENGINE") == "0" and not in_ci():
        print("conformance: engine arm explicitly skipped (SAIL_CONFORMANCE_ENGINE=0)", file=sys.stderr, flush=True)
    else:
        engine = require_env("SAIL_ENGINE_BUILD",
                             "the engine arm needs the validated prebuilt engine (SAIL_ENGINE_BUILD)")
        sh([conformance, "engine", *select, "--jobs", jobs, "--engine-build", engine, "--out", f"{out}/engine"])
    # Mutation suite (ADR 0063), one round, as a soundness probe: standard
    # runs two mutants per class of human-eval, deep every catalogue. Any
    # difference, false verified or failed revert check fails the step.
    # Skipped with a project selection, which names corpus projects only.
    if tier != "fast" and not rest:
        # Every committed catalogue regenerates byte for byte from the fetched
        # sources and its recorded oracle (`cargo xtask gen-mutants --check`).
        sh(["cargo", "xtask", "gen-mutants", "--check"])
        sh(["cargo", "build", "--release", "--locked", "-p", "sail-bench"])
        lock = ["--vstd-lock", "scripts/shipped-deps/Cargo.lock"]
        if tier == "standard":
            sh(["./target/release/sail-bench", "mutants", "run", "--catalogue", "corpus/mutants/human-eval.toml",
                "--per-class", "2", "--rounds", "1", *lock, "--out", f"{out}/mutants/human-eval"])
        else:
            for catalogue in sorted((ROOT / "corpus/mutants").glob("*.toml")):
                sh(["./target/release/sail-bench", "mutants", "run", "--catalogue",
                    f"corpus/mutants/{catalogue.name}", "--rounds", "1", *lock, "--out",
                    f"{out}/mutants/{catalogue.stem}"])


def step_bench(args: list[str], stack: ExitStack) -> None:
    local_only("bench", *args)
    if not args or not args[0]:
        raise Exit(1, "ci/run.py: bench needs a workload: cold|warm|edit|mutants")
    workload = args[0]
    tier = args[1] if len(args) > 1 and args[1] else "fast"
    rounds = args[2] if len(args) > 2 and args[2] else "3"
    release_build("-p", "sail-bench")
    now = datetime.datetime.now(datetime.timezone.utc)
    name = f"{workload}-{tier}-x86_64-linux-{env_flag('SAIL_BENCH_LABEL') or 'ci'}-{now:%Y-%m-%d}"
    bench = "./target/release/sail-bench"
    if workload in ("cold", "warm"):
        sh([bench, workload, "--tier", tier, "--rounds", rounds, "--name", name])
    elif workload == "edit":
        sh([bench, "edit", "--rounds", rounds, "--name", name])
    elif workload == "mutants":
        # `bench mutants NAME ROUNDS`: corpus/mutants/NAME.toml (ADR 0063);
        # timings only on a native host.
        out = env_flag("SAIL_BENCH_OUT") or str(Path.home() / "sail-mutants")
        sh([bench, "mutants", "run", "--catalogue", f"corpus/mutants/{tier}.toml", "--vstd-lock",
            "scripts/shipped-deps/Cargo.lock", "--rounds", rounds, "--out", f"{out}/{tier}-{now:%Y%m%dT%H%M%S}"])
    else:
        raise Exit(2, f"unknown workload {workload}")


def step_release(args: list[str], stack: ExitStack) -> None:
    # The Linux release tree (scripts/release.sh): release binaries and the
    # image's validated prebuilt engine, staged in $SAIL_RELEASE_OUT.
    local_only("release", *args)
    release_build()
    # The disposable CI container also installs verismo's bare-metal target.
    # A distributed proof uses the README's minimal verifier toolchain; its
    # exact sysroot identity includes every installed target library.
    # Keep the shared image and other CI steps intact.
    if env_flag("RUSTUP_HOME") == "/opt/rustup" and Path("/.dockerenv").is_file():
        build = json.loads((Path(env_flag("SAIL_ENGINE_BUILD")) / "sail-build.json").read_text())
        sh(["rustup", "target", "remove", "--toolchain", build["rust_toolchain"], "x86_64-unknown-none"],
           env={"RUSTUP_PERMIT_COPY_RENAME": "1"})
    out = require_env("SAIL_RELEASE_OUT", "release needs SAIL_RELEASE_OUT")
    engine = require_env("SAIL_ENGINE_BUILD", "release needs the validated prebuilt engine")
    sh(["bash", "scripts/release.sh", "stage", out, engine])


def step_build_verus_source(args: list[str], stack: ExitStack) -> None:
    local_only("build-verus-source", *args)
    sh(["cargo", "xtask", "build-verus-source", *args])


def step_singular(args: list[str], stack: ExitStack) -> None:
    local_only("singular", *args)
    sh(["cargo", "xtask", "build-verus-source", "--features=singular"])
    source = capture(["cargo", "xtask", "build-verus-source", "--features=singular", "--print-path"])
    os.environ["SAIL_VERUS_SOURCE_BUILD"] = source
    step_conformance(["deep", "--project", "verus-integer-ring", "--project", "verified-memory-allocator", *args],
                     stack)


def step_deep_rvt(args: list[str], stack: ExitStack) -> None:
    local_only("deep-rvt", *args)
    with_cache = bool(args) and args[0] == "cache"
    if with_cache:
        args = args[1:]
    sh(["cargo", "xtask", "build-verus-source", "--fork"])
    sh(["cargo", "xtask", "build-verus-source"])
    release_build("-p", "sail-conformance", "--bins")
    out = f"{env_flag('SAIL_CONFORMANCE_OUT') or 'conformance-out'}/rust-verify-test"
    rvt = ["./target/release/sail-conformance", "rust-verify-test", "--jobs", "4"]
    # Keep local parallelism modest: 4 tests at a time unless --jobs says so.
    sh([*rvt, "--out", f"{out}/pass-through", *args, "--baseline", "fork"])
    sh([*rvt, "--out", f"{out}/stock-oracle", *args, "--baseline", "stock"])
    if with_cache:
        daemon = Daemon(stack)
        for round_ in ("fill", "warm"):
            sh([*rvt, "--out", f"{out}/cache-{round_}", *args, "--baseline", "fork"],
               env={"SAIL_DAEMON_SOCKET": str(daemon.sock)})
        print(f"cache entries: {count_files(daemon.cache / 'v2')}", flush=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ci/run.py", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", metavar="STEP", help="|".join(STEPS))
    parser.add_argument("args", nargs=argparse.REMAINDER, help="the step's arguments")
    parsed = parser.parse_args(argv)
    os.chdir(ROOT)
    handlers: dict[str, Callable[[list[str], ExitStack], None]] = {
        "gate": step_gate, "solver": step_solver, "cargo-range": step_cargo_range,
        "source-witness": step_source_witness, "boundary-witness": step_boundary_witness,
        "e2e-build": step_e2e_build, "e2e": step_e2e, "host": step_host, "conformance": step_conformance,
        "bench": step_bench, "release": step_release, "build-verus-source": step_build_verus_source,
        "singular": step_singular, "deep-rvt": step_deep_rvt,
    }
    try:
        with ExitStack() as stack:
            if parsed.step in ("proofs", "refinements"):
                step_proofs(parsed.step, parsed.args, stack)
            elif parsed.step in handlers:
                handlers[parsed.step](parsed.args, stack)
            else:
                raise Exit(2, f"unknown step {parsed.step}")
    except Exit as done:
        if done.message:
            print(done.message, file=sys.stderr, flush=True)
        return done.code
    return 0


if __name__ == "__main__":
    sys.exit(main())
