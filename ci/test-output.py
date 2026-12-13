#!/usr/bin/env python3
"""The e2e `output` phase (ADR 0046): `sail verify`'s output against plain
stock `cargo verus verify` under the toolchain Sail selects for its Cargo
(`RUSTUP_TOOLCHAIN`, ADR 0058), byte for byte, across the edit loop and the
flags that change Verus's or Cargo's output. Run by `ci/run.py e2e output`
inside the CI image, with Sail's Verus selected (SAIL_VERUS_BUILD) and
stock `cargo verus` on PATH.

    ci/test-output.py SAIL loop [noop]|loader|flags|extra|cargo-range

`loop`: combined output, passing proofs, an unchanged re-run, a compile
error, partial verification and a seeded-mutation smoke; with `noop`
(`ci/run.py` always passes it), then unchanged-call replay (ADR 0082) and
every change that must miss it, on the same warm targets. `loader`: a loader
variable. `flags`: the setups verified without proof reuse. `extra`:
`-- --output-json --time` and a `-p`/`--features` workspace. `cargo-range`
(local-only): projects whose rust-toolchain.toml selects another qualified
Cargo (ADR 0084), named by SAIL_CARGO_RANGE_E2E, and an unqualified one
(SAIL_CARGO_RANGE_E2E_UNQUALIFIED); each must be installed. Every cold build
verifies vstd (one to two minutes on a two-CPU CI runner), so CI runs `loop`,
`loader` and `flags` as separate jobs with two each, run at once; `extra`,
which needs six, is local-only (`ci/local.py e2e extra`).

Every command's stdout, stderr and exit status go to LABEL.out, LABEL.err and
LABEL.rc in a temporary work directory, with its argv, directory and target
directory under commands/. On failure, ci/capture-output-evidence.py copies
selected observations to SAIL_E2E_OUTPUT_OUT (default
target/e2e-output-evidence) before the work directory is removed; the exit
status is the original failure's. SAIL_E2E_CHECK_OUTPUT overrides the
per-function verdict checker (target/release/examples/check_output).
SAIL_E2E_OUTPUT_KEEP, when set, receives a copy of every LABEL.out, .err and
.rc (the shell port's parity comparison). A port of the former
ci/test-output.sh with the same commands, labels and checks.
"""

from __future__ import annotations

import contextlib
import difflib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from collections.abc import Callable, Iterator
from pathlib import Path

USAGE = "usage: ci/test-output.py SAIL loop [noop]|loader|flags|extra|cargo-range"
CHECKOUT = Path(__file__).resolve().parent.parent
COMPILING = re.compile(r"^ *(Compiling|Checking) ", re.M)
SMOKE_MUTANTS = "smoke-compare-001 smoke-logic-001 smoke-statement-001 smoke-constant-001"

DEMO = """use vstd::prelude::*;

verus! {

pub fn max(a: u32, b: u32) -> (r: u32)
    ensures r >= a, r >= b, r == a || r == b,
{ if a > b { a } else { b } }

pub fn bad(x: u32) -> (r: u32)
    ensures r > x,
{ x }

} // verus!
"""

FALLBACK = """use vstd::prelude::*;
use vstd::std_specs::fmt::DisplaySpecImpl;

verus! {

pub struct S;

impl core::fmt::Display for S {
    #[verifier::external_body]
    fn fmt(&self, f: &mut core::fmt::Formatter<'_>) -> core::fmt::Result {
        Ok(())
    }
}

impl<'a> DisplaySpecImpl for &'a S {}

} // verus!
"""

WITNESS_TOML = """[package]
name = "witness"
version = "0.1.0"
edition = "2021"

[lib]
proc-macro = true
"""

WITNESS_LIB = """use proc_macro::TokenStream;

#[proc_macro]
pub fn witnesses(_: TokenStream) -> TokenStream {
    let argv = std::env::args().any(|a| {
        matches!(a.as_str(), "--time" | "--output-json" | "--log" | "--log-dir")
            || a.starts_with("-Zchecksum-hash-algorithm=")
    });
    let env = std::env::vars_os().any(|(k, _)| k.to_string_lossy().starts_with("SAIL_MANAGED_"));
    format!(
        "verus! {{ pub proof fn argv_witness() {{ assert({argv}); }} pub proof fn env_witness() {{ assert({env}); }} }}"
    )
    .parse()
    .unwrap()
}
"""

WITNESS_USER = """use vstd::prelude::*;

witness::witnesses!();

verus! {

proof fn injected_runtime_is_present() {
    assert(match option_env!("SAIL_MANAGED_RUNTIME") {
        Some(_) => true,
        None => false,
    });
}

} // verus!
"""

MODULE = """use vstd::prelude::*;

verus! {

pub fn one() -> (r: u32)
    ensures r == 1,
{ 1 }

} // verus!
"""

UNSUPPORTED_BUILD = """fn main() {
    println!("cargo:rerun-if-env-changed=CARGO_CFG_TARGET_OS");
    assert!(!std::env::var("CARGO_CFG_TARGET_OS").unwrap().is_empty());
}
"""

RANGE_BUILD = """fn main() {
    for key in ["CARGO_CFG_TARGET_OS", "CARGO_CFG_DEBUG_ASSERTIONS", "CARGO_FEATURE_STD",
                "CARGO_PKG_VERSION", "CARGO_MANIFEST_DIR", "OUT_DIR"] {
        println!("cargo::rerun-if-env-changed={key}");
    }
    println!("cargo::rerun-if-changed=build.rs");
    assert!(!std::env::var("CARGO_CFG_TARGET_OS").unwrap().is_empty());
}
"""

WS_A = """use vstd::prelude::*;

verus! {

pub fn double(x: u32) -> (r: u32)
    requires x < 1000,
    ensures r == 2 * x,
{ x + x }

} // verus!
"""

WS_B = """use vstd::prelude::*;

verus! {

pub fn quad(x: u32) -> (r: u32)
    requires x < 100,
    ensures r == 4 * x,
{ a::double(a::double(x)) }

#[cfg(feature = "extra")]
pub fn wrong(x: u32) -> (r: u32)
    ensures r == x + 1,
{ x }

} // verus!
"""

# A Cargo whose build-script protocol is unqualified: only its reported
# source commit changes.
UNSUPPORTED_CARGO = """#!{python}
import os, subprocess, sys
from pathlib import Path
real = (Path(sys.argv[0]).parent / "real-cargo").read_text().strip()
if sys.argv[1:] == ["--version", "--verbose"]:
    out = subprocess.run([real, *sys.argv[1:]], stdout=subprocess.PIPE, check=False)
    lines = out.stdout.decode().splitlines(keepends=True)
    sys.stdout.write("".join("commit-hash: 0000000000000000000000000000000000000000\\n"
                             if line.startswith("commit-hash: ") else line for line in lines))
    sys.exit(out.returncode)
os.execv(real, [real, *sys.argv[1:]])
"""


class Exit(Exception):
    """End the phase with ``code``, as `set -e` or an explicit `exit` would."""

    def __init__(self, code: int) -> None:
        super().__init__(code)
        self.code = code


def fail(message: str) -> None:
    print(message, file=sys.stderr, flush=True)
    raise Exit(1)


def status(code: int) -> int:
    return 128 - code if code < 0 else code


def text(path: Path) -> str:
    return path.read_bytes().decode(errors="surrogateescape")


def first_line_of(path: Path) -> str:
    return text(path).rstrip("\n")


def norm(path: Path) -> bytes:
    """The file with Cargo's `Finished ... in Ns` timing blanked."""
    lines = path.read_bytes().split(b"\n")
    return b"\n".join(re.sub(rb"(Finished.* in )[0-9.]+s$", rb"\1Ns", line) for line in lines)


def grep(pattern: str, path: Path) -> bool:
    return re.search(pattern, text(path), re.M) is not None


def require(pattern: str, path: Path) -> None:
    """`grep -q PATTERN PATH` under `set -e`."""
    if not grep(pattern, path):
        raise Exit(1)


def sub_lines(path: Path, old: str, new: str) -> None:
    """`sed 's/OLD/NEW/'` through a copy, keeping the file's inode and mode."""
    lines = path.read_bytes().split(b"\n")
    edited = b"\n".join(line.replace(old.encode(), new.encode(), 1) for line in lines)
    with open(path, "wb") as handle:
        handle.write(edited)


def delete_lines(path: Path, pattern: str) -> None:
    """`sed '/PATTERN/d'` through a copy, keeping the file's inode and mode."""
    data = path.read_bytes()
    lines = data.split(b"\n")
    trailing = lines[-1] == b""
    body = lines[:-1] if trailing else lines
    kept = [line for line in body if not re.search(pattern.encode(), line)]
    with open(path, "wb") as handle:
        handle.write(b"\n".join(kept) + (b"\n" if trailing and kept else b""))


def append(path: Path, data: str) -> None:
    with open(path, "a") as handle:
        handle.write(data)


def touch(path: Path) -> None:
    path.touch()
    os.utime(path, None)


@contextlib.contextmanager
def scoped(**values: str | None) -> Iterator[None]:
    """Variables for a block only (a shell prefix assignment); None unsets."""
    saved = {key: os.environ.get(key) for key in values}
    try:
        for key, value in values.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        yield
    finally:
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


@contextlib.contextmanager
def subshell() -> Iterator[None]:
    """A shell subshell: directory and environment changes stay inside."""
    saved, cwd = dict(os.environ), os.getcwd()
    try:
        yield
    finally:
        os.chdir(cwd)
        os.environ.clear()
        os.environ.update(saved)


def run_python(check: Callable[..., None], *args: str) -> None:
    """An inline check that failed exits 1 with its traceback, as `python3 -` did."""
    try:
        check(*args)
    except Exception:  # noqa: BLE001 - every failed check ends the phase
        traceback.print_exc()
        raise Exit(1) from None


class Output:
    """One part of the phase, its work directory and its recorded commands."""

    def __init__(self, sail: str, part: str, noop_part: str) -> None:
        self.sail = sail
        self.part = part
        self.noop_part = noop_part
        self.last_label = ""
        self.jobs: list[threading.Thread] = []
        evidence = os.environ.get("SAIL_E2E_OUTPUT_OUT") or str(CHECKOUT / "target/e2e-output-evidence")
        # Resolve a caller-relative observer path before entering the temporary fixture.
        self.evidence = evidence if evidence.startswith("/") else os.path.join(os.getcwd(), evidence)
        # The observer path is harness state, never a verifier input.
        os.environ.pop("SAIL_E2E_OUTPUT_OUT", None)
        # The per-function verdict checker (ci/test-output-evidence.py substitutes one).
        self.smoke_check = (os.environ.get("SAIL_E2E_CHECK_OUTPUT")
                            or str(CHECKOUT / "target/release/examples/check_output"))
        os.environ.pop("SAIL_E2E_CHECK_OUTPUT", None)
        self.keep = os.environ.pop("SAIL_E2E_OUTPUT_KEEP", "")
        self.work = Path(tempfile.mkdtemp())
        self.stock_toolchain = ""

    # Commands -------------------------------------------------------------------

    def argv(self, command: tuple[str, ...]) -> tuple[list[str], dict[str, str]]:
        """COMMAND as executed: `stock_cargo` is cargo with the stock toolchain."""
        if command and command[0] == "stock_cargo":
            return ["cargo", *command[1:]], {"RUSTUP_TOOLCHAIN": self.stock_toolchain}
        return list(command), {}

    def check(self, *command: str, quiet: bool = False) -> None:
        """A setup command; its failure ends the phase with its status."""
        argv, extra = self.argv(command)
        sys.stdout.flush()
        result = subprocess.run(argv, env={**os.environ, **extra},
                                stdout=subprocess.DEVNULL if quiet else None, check=False)
        if result.returncode != 0:
            raise Exit(status(result.returncode))

    def record_start(self, label: str, command: tuple[str, ...], cwd: str, env: dict[str, str]) -> None:
        # These copies are outside the project and are diagnostic observations
        # only. Failure to record metadata never changes a verifier command or
        # its exit code.
        self.last_label = label
        failed = False
        commands = self.work / "commands"
        try:
            commands.mkdir(parents=True, exist_ok=True)
            (commands / f"{label}.argv").write_bytes(b"".join(os.fsencode(a) + b"\0" for a in command))
            (commands / f"{label}.cwd").write_text(cwd + "\n")
            (commands / f"{label}.target-dir").write_text(env.get("CARGO_TARGET_DIR", "") + "\n")
            (commands / f"{label}.started").write_text(f"{int(time.time())}\n")
        except OSError:
            failed = True
        if not self.snapshot(label, cwd, env, "start"):
            failed = True
        if failed:
            print(f"e2e: could not record command metadata for {label}", file=sys.stderr, flush=True)
            with contextlib.suppress(OSError):
                append(self.work / "metadata-errors.err", f"{label} metadata recording failed\n")

    def record_finish(self, label: str, code: int, cwd: str, env: dict[str, str]) -> None:
        failed = not self.snapshot(label, cwd, env, "finish")
        try:
            (self.work / f"{label}.rc").write_text(f"{code}\n")
            (self.work / "commands" / f"{label}.finished").write_text(f"{int(time.time())}\n")
        except OSError:
            failed = True
        if failed:
            print(f"e2e: could not record command completion for {label}", file=sys.stderr, flush=True)
            with contextlib.suppress(OSError):
                append(self.work / "metadata-errors.err", f"{label} completion recording failed\n")

    def snapshot(self, label: str, cwd: str, env: dict[str, str], stage: str) -> bool:
        result = subprocess.run(["python3", str(CHECKOUT / "ci/capture-output-evidence.py"), "snapshot",
                                 "--work", str(self.work), "--cwd", cwd, "--label", label, "--stage", stage],
                                cwd=cwd, env=env, check=False)
        return result.returncode == 0

    def execute(self, label: str, command: tuple[str, ...], cwd: str, env: dict[str, str],
                combined: bool = False) -> None:
        """Run COMMAND with its streams in LABEL's files; never ends the phase."""
        self.record_start(label, command, cwd, env)
        argv, extra = self.argv(command)
        out = self.work / f"{label}.out"
        with open(out, "wb") as stdout, \
                (contextlib.nullcontext(None) if combined else open(self.work / f"{label}.err", "wb")) as stderr:
            try:
                code = subprocess.run(argv, cwd=cwd, env={**env, **extra, "PWD": cwd}, stdout=stdout,
                                      stderr=subprocess.STDOUT if combined else stderr, check=False).returncode
            except OSError as error:
                (stdout if combined else stderr).write(f"{error}\n".encode())
                code = 127
        self.record_finish(label, status(code), cwd, env)

    def quiet_run(self, label: str, *command: str) -> None:
        """Run, without touching the source."""
        self.execute(label, command, os.getcwd(), dict(os.environ))

    def run(self, label: str, *command: str) -> None:
        touch(Path("src/lib.rs"))
        self.quiet_run(label, *command)

    def plain_run(self, label: str, *command: str) -> None:
        with scoped(CARGO_TARGET_DIR=str(self.work / "target-plain")):
            self.run(label, *command)

    def sail_run(self, label: str, *command: str) -> None:
        with scoped(CARGO_TARGET_DIR=str(self.work / "target-sail")):
            self.run(label, *command)

    def plain_quiet(self, label: str, *command: str) -> None:
        with scoped(CARGO_TARGET_DIR=str(self.work / "target-plain")):
            self.quiet_run(label, *command)

    def sail_quiet(self, label: str, *command: str) -> None:
        with scoped(CARGO_TARGET_DIR=str(self.work / "target-sail")):
            self.quiet_run(label, *command)

    def background(self, target: str, label: str, *command: str) -> None:
        """A warm-up in its own target, started now (`&`); `wait` joins it."""
        env = dict(os.environ, CARGO_TARGET_DIR=str(self.work / target))
        cwd = os.getcwd()
        thread = threading.Thread(target=self.execute, args=(label, command, cwd, env))
        thread.start()
        self.jobs.append(thread)

    def wait(self) -> None:
        for thread in self.jobs:
            thread.join()
        self.jobs = []

    def same(self, plain: str, sail: str, parts: str = "rc out err") -> None:
        for part in parts.split():
            expected = norm(self.work / f"{plain}.{part}")
            actual = norm(self.work / f"{sail}.{part}")
            if expected != actual:
                print(f"e2e: {sail} {part} differs from plain cargo verus verify ({plain})", file=sys.stderr)
                sys.stderr.writelines(difflib.unified_diff(
                    expected.decode(errors="replace").splitlines(keepends=True),
                    actual.decode(errors="replace").splitlines(keepends=True),
                    str(self.work / f"{plain}.{part}"), str(self.work / f"{sail}.{part}")))
                if part != "err":
                    sys.stderr.write(text(self.work / f"{sail}.err"))
                sys.stderr.flush()
                raise Exit(1)

    def rc(self, label: str) -> str:
        return first_line_of(self.work / f"{label}.rc")

    def expect_rc(self, label: str, value: str) -> None:
        if self.rc(label) != value:
            raise Exit(1)

    def compiled(self, label: str) -> bool:
        return COMPILING.search(text(self.work / f"{label}.err")) is not None

    # The phase ----------------------------------------------------------------------

    def main(self) -> None:
        os.environ["SAIL_CACHE_DIR"] = str(self.work / "cache")
        # Stock runs with the toolchain Sail selects for its Cargo (ADR 0058).
        result = subprocess.run(["python3", str(CHECKOUT / "ci/stock-toolchain.py"), self.sail],
                                stdout=subprocess.PIPE, text=True, check=False)
        if result.returncode != 0:
            raise Exit(result.returncode)
        self.stock_toolchain = result.stdout.rstrip("\n")
        os.chdir(self.work)
        self.check("cargo", "verus", "new", "--lib", "demo", quiet=True)
        os.chdir("demo")
        Path("src/lib.rs").write_text(DEMO)
        # The original, restored before the replay cases.
        shutil.copyfile("src/lib.rs", self.work / "demo-lib.rs")
        # Cold warm-ups of both sides at once. Each builds and verifies vstd in
        # its own target (and Sail in its own cache), and their output is never
        # compared, so they need not run one after the other: on a two-CPU
        # runner a cold build leaves the other CPU partly idle. One resolve
        # first, so the two never write the lockfile together.
        self.check("cargo", "generate-lockfile", "--quiet")
        touch(Path("src/lib.rs"))
        # Warm-ups: each side builds and verifies vstd once, where the part
        # needs it. The loader part's Sail runs build their own target
        # meanwhile (below).
        if self.part in ("loop", "loader", "extra"):
            self.background("target-plain", "warmup-plain", "stock_cargo", "verus", "verify")
        if self.part in ("loop", "extra"):
            self.background("target-sail", "warmup-sail", self.sail, "verify")
        if self.part != "loader":
            self.wait()
        if self.part == "loop":
            self.loop()
        if self.noop_part == "noop":
            self.noop()
        if self.part == "flags":
            self.flags()
        if self.part == "cargo-range":
            self.cargo_range()
        if self.part == "loader":
            self.loader()
        if self.part == "extra":
            self.extra()

    def loop(self) -> None:
        sail, work = self.sail, self.work
        lib = Path("src/lib.rs")
        # Combined output (2>&1), as agents read it, on the failing proof.
        touch(lib)
        self.execute("combined-plain", ("stock_cargo", "verus", "verify"), os.getcwd(),
                     dict(os.environ, CARGO_TARGET_DIR=str(work / "target-plain")), combined=True)
        touch(lib)
        self.execute("combined-sail", (sail, "verify"), os.getcwd(),
                     dict(os.environ, CARGO_TARGET_DIR=str(work / "target-sail")), combined=True)
        self.same("combined-plain", "combined-sail", "out")
        # Passing proofs, then an unchanged re-run (Cargo's no-op; Sail reuses
        # its receipts), then a compile error.
        sub_lines(lib, "ensures r > x,", "ensures r >= x,")
        self.plain_run("pass-plain", "stock_cargo", "verus", "verify")
        self.sail_run("pass-sail", sail, "verify")
        self.same("pass-plain", "pass-sail")
        require("verified, 0 errors", work / "pass-plain.out")
        self.plain_quiet("noop-plain", "stock_cargo", "verus", "verify")
        self.sail_quiet("noop-sail", sail, "verify")
        self.same("noop-plain", "noop-sail")
        # Both routes take the full managed runner, with identical stock output.
        # Replay is disabled so these calls actually exercise the metadata decision.
        with scoped(SAIL_MANAGED_NOOP="0", SAIL_MANAGED_METADATA_MEMO="0"):
            self.sail_quiet("metadata-off", sail, "verify")
        self.same("noop-plain", "metadata-off")
        with scoped(SAIL_MANAGED_NOOP="0"):
            self.sail_quiet("metadata-on", sail, "verify")
        self.same("noop-plain", "metadata-on")
        append(lib, "pub fn broken() -> u32 { y }\n")
        self.plain_run("compile-plain", "stock_cargo", "verus", "verify")
        self.sail_run("compile-sail", sail, "verify")
        self.same("compile-plain", "compile-sail")
        require("cannot find value", work / "compile-plain.err")
        delete_lines(lib, "pub fn broken")
        # Partial verification under `verify`: plain Cargo-Verus's own refusal.
        self.plain_run("partial-plain", "stock_cargo", "verus", "verify", "--", "--verify-function", "max")
        self.sail_run("partial-sail", sail, "verify", "--", "--verify-function", "max")
        self.same("partial-plain", "partial-sail")
        require("Partial verification must use", work / "partial-plain.err")
        # An extension impl without a matching standard library impl: Verus
        # labels core's impl from vstd's VIR, cannot resolve that span and
        # prints its stored text with `dbg!`, location included (VI-0031).
        # Both must read as stock's.
        shutil.copyfile(lib, work / "lib.rs.keep")
        lib.write_text(FALLBACK)
        self.plain_run("fallback-plain", "stock_cargo", "verus", "verify")
        self.sail_run("fallback-sail", sail, "verify")
        self.same("fallback-plain", "fallback-sail")
        require(r"^\[rust_verify/src/verifier.rs:[0-9]*:[0-9]*\] &sp.as_string = ", work / "fallback-plain.err")
        shutil.copyfile(work / "lib.rs.keep", lib)
        # A log written into the workspace during a run (#259): that run cannot
        # be current, but the next unchanged run must still be Cargo's own
        # no-op, as plain Cargo-Verus's is, without re-running the registry
        # build scripts.
        for target, command in (("target-plain", ("stock_cargo", "verus", "verify")),
                                ("target-sail", (sail, "verify"))):
            argv, extra = self.argv(command)
            with open("in-workspace.log", "wb") as log:
                code = subprocess.run(argv, env={**os.environ, **extra, "CARGO_TARGET_DIR": str(work / target)},
                                      stdout=log, stderr=subprocess.STDOUT, check=False).returncode
            if code != 0:
                raise Exit(status(code))
        self.plain_quiet("logged-plain", "stock_cargo", "verus", "verify")
        self.sail_quiet("logged-sail", sail, "verify")
        self.same("logged-plain", "logged-sail")
        if self.compiled("logged-sail"):
            fail("e2e: the run after a workspace log compiled again")
        os.remove("in-workspace.log")
        print("e2e: combined output, passing, unchanged, compile error, partial verification, the stored-span "
              "fallback and the run after a workspace log identical to cargo verus verify", flush=True)
        self.smoke()
        self.witness()

    # A seeded-mutation smoke (ADR 0063) through managed `sail verify`: the
    # original, an unchanged re-run, seeded mutants from `cargo xtask
    # gen-mutants` (ci/fixtures/mutation-smoke/smoke.toml), each followed by a
    # revert to the original, and a forced re-run. Each step is compared with
    # stock as above (`same`); then an unchanged re-run of each side, Sail's
    # with `--output json`, whose per-function verdicts must be stock's
    # `--output-json` ones (check_output). Every revert and the forced run must
    # get the original's answers. The catalogue's `expected` is stock's outcome.

    def smoke_step(self, label: str, *environment: str) -> None:
        self.plain_run(f"{label}-plain", "stock_cargo", "verus", "verify")
        self.sail_run(f"{label}-sail", "env", *environment, self.sail, "verify")
        self.same(f"{label}-plain", f"{label}-sail")

    def smoke_json(self, label: str) -> None:
        """Unchanged re-runs: stock's human one and Sail's `--output json`, which
        must have the same exit code and stderr, and stock's verdicts."""
        self.plain_quiet(f"{label}-again", "stock_cargo", "verus", "verify")
        self.sail_quiet(f"{label}-json", self.sail, "verify", "--output", "json")
        self.same(f"{label}-again", f"{label}-json", "rc err")

    def smoke_verdicts(self, label: str, verus_json: str) -> None:
        result = subprocess.run([self.smoke_check, str(self.work / f"{label}-json.out"),
                                 str(self.work / f"{verus_json}.out")], stdout=subprocess.DEVNULL, check=False)
        if result.returncode != 0:
            fail(f"e2e: {label} per-function verdicts differ from stock's ({verus_json})")

    def smoke_verus_json(self, label: str) -> None:
        """Stock's `--output-json` results for the current source. Changed Verus
        arguments alone do not re-verify a fresh crate (VI-0005), so clean it first."""
        with scoped(CARGO_TARGET_DIR=str(self.work / "target-plain")):
            self.check("stock_cargo", "clean", "-q", "-p", "demo")
        self.plain_run(label, "stock_cargo", "verus", "verify", "--", "--output-json", "--time")

    def smoke_original(self, label: str, *environment: str) -> None:
        self.smoke_step(label, *environment)
        self.same("base-plain", f"{label}-sail")
        self.smoke_json(label)
        self.smoke_verdicts(label, "base-verusjson")

    def smoke(self) -> None:
        work = self.work
        start = time.monotonic()
        smoke_dir = CHECKOUT / "ci/fixtures/mutation-smoke"
        shutil.copyfile(smoke_dir / "lib.rs", "src/lib.rs")
        self.smoke_step("base")
        require("verified, 0 errors", work / "base-plain.out")
        self.plain_quiet("unchanged-plain", "stock_cargo", "verus", "verify")
        self.sail_quiet("unchanged-sail", self.sail, "verify")
        self.same("unchanged-plain", "unchanged-sail")
        self.smoke_json("base")
        self.smoke_verus_json("base-verusjson")
        self.smoke_verdicts("base", "base-verusjson")
        for mutant in SMOKE_MUTANTS.split():
            try:
                expected = apply_mutant(smoke_dir / "smoke.toml", mutant, smoke_dir / "lib.rs", Path("src/lib.rs"))
            except Exception:  # noqa: BLE001 - a malformed catalogue ends the phase
                traceback.print_exc()
                raise Exit(1) from None
            (work / f"{mutant}.expected").write_text(expected + "\n")
            self.smoke_step(mutant)
            code = self.rc(f"{mutant}-plain")
            if expected == "verified" and code == "0":
                pass
            elif expected == "errors" and re.fullmatch(r"[1-9].*", code, re.S):
                if not grep(r"verification results:: .*, [1-9][0-9]* errors", work / f"{mutant}-plain.out"):
                    print(f"e2e: stock did not reach verification errors for {mutant}", file=sys.stderr)
                    sys.stderr.write(text(work / f"{mutant}-plain.err"))
                    raise Exit(1)
            else:
                fail(f"e2e: stock's outcome for {mutant} differs from the catalogue's {expected} (exit {code})")
            self.smoke_json(mutant)
            self.smoke_verus_json(f"{mutant}-verusjson")
            self.smoke_verdicts(mutant, f"{mutant}-verusjson")
            shutil.copyfile(smoke_dir / "lib.rs", "src/lib.rs")
            self.smoke_original(f"{mutant}-revert")
        # Fresh verification forced on both sides of the unchanged original.
        with scoped(CARGO_TARGET_DIR=str(work / "target-plain")):
            self.check("stock_cargo", "clean", "-q", "-p", "demo")
        self.smoke_original("forced", "SAIL_MANAGED_FORCE=1")
        print(f"e2e: seeded mutants ({SMOKE_MUTANTS}), their reverts, unchanged and forced runs identical to "
              f"cargo verus verify ({int(time.monotonic() - start)} s)", flush=True)

    def witness(self) -> None:
        """The program the compiler sees (#385, #393). A procedural macro and
        `option_env!` read the compiler's arguments and environment; each proof
        holds only if Sail adds something plain Cargo-Verus does not give it.
        Both sides must reject all three, plain and with `--output json`. This
        witness deliberately asserts that no managed setting exists. Keep its
        original clean-environment assertion, even during opt-in
        qualification. The independent ambient case below checks the
        caller-visible settings too."""
        sail, work = self.sail, self.work
        with subshell():
            shutil.copyfile("Cargo.toml", work / "Cargo.toml.keep")
            shutil.copyfile("Cargo.lock", work / "Cargo.lock.keep")
            shutil.copyfile("src/lib.rs", work / "lib.rs.keep")
            Path("witness/src").mkdir(parents=True, exist_ok=True)
            Path("witness/Cargo.toml").write_text(WITNESS_TOML)
            Path("witness/src/lib.rs").write_text(WITNESS_LIB)
            dependency = 'witness = { path = "witness" }'
            lines, added = [], False
            for line in text(work / "Cargo.toml.keep").splitlines():
                lines.append(line)
                if line == "[dependencies]":
                    lines.append(dependency)
                    added = True
            if not added:
                lines += ["[dependencies]", dependency]
            Path("Cargo.toml").write_text("\n".join(lines) + "\n")
            require("^witness = ", Path("Cargo.toml"))
            Path("src/lib.rs").write_text(WITNESS_USER)
            with subshell():
                for name in ("SAIL_MANAGED_SOURCE_DIGEST_MEMO", "SAIL_MANAGED_TARGET_DIGEST_MEMO",
                             "SAIL_MANAGED_FILE_TARGET_DIGEST_MEMO"):
                    os.environ.pop(name, None)
                self.plain_run("visible-plain", "stock_cargo", "verus", "verify")
                self.sail_run("visible-sail", sail, "verify")
                self.same("visible-plain", "visible-sail")
                require("verification results:: 0 verified, 3 errors", work / "visible-plain.out")
                self.plain_quiet("visible-again", "stock_cargo", "verus", "verify")
                self.sail_quiet("visible-json", sail, "verify", "--output", "json")
                self.same("visible-again", "visible-json", "rc err")
            if any(os.environ.get(name) == "1" for name in (
                    "SAIL_MANAGED_SOURCE_DIGEST_MEMO", "SAIL_MANAGED_TARGET_DIGEST_MEMO",
                    "SAIL_MANAGED_FILE_TARGET_DIGEST_MEMO")):
                # A macro's untracked environment scan cannot invalidate Cargo
                # itself. Change source bytes for a genuinely new compilation of
                # this caller case.
                append(Path("src/lib.rs"), "\n// Explicit opt-in caller witness.\n")
                self.plain_run("visible-optin-plain", "stock_cargo", "verus", "verify")
                self.sail_run("visible-optin-sail", sail, "verify")
                self.same("visible-optin-plain", "visible-optin-sail")
                require("verification results:: 1 verified, 2 errors", work / "visible-optin-plain.out")
            shutil.copyfile(work / "Cargo.toml.keep", "Cargo.toml")
            shutil.copyfile(work / "Cargo.lock.keep", "Cargo.lock")
            shutil.copyfile(work / "lib.rs.keep", "src/lib.rs")
            shutil.rmtree("witness")
        print("e2e: the compiler's arguments and environment as plain cargo verus verify gives them (#385, #393)",
              flush=True)

    # Unchanged-call replay (ADR 0082) -----------------------------------------------

    def trace(self) -> Path:
        return Path(os.environ["SAIL_MANAGED_NOOP_TRACE"])

    def decision(self) -> str:
        lines = text(self.trace()).splitlines()
        return lines[-1] if lines else ""

    def expect(self, label: str, pattern: str) -> None:
        seen = [line for line in text(self.trace()).splitlines() if re.match(r"^(hit|miss: )", line)]
        last = seen[-1] if seen else ""
        if not re.search(pattern, last):
            print(f"e2e: {label}: expected replay decision /{pattern}/, got '{last}'", file=sys.stderr)
            sys.stderr.write(text(self.trace()))
            raise Exit(1)

    def recorded(self, label: str) -> None:
        if not self.decision().startswith("recorded: "):
            print(f"e2e: {label}: the unchanged call was not recorded", file=sys.stderr)
            sys.stderr.write(text(self.trace()))
            raise Exit(1)

    def settle(self) -> None:
        """Recorded stamps must be at least 2 s older than the recording run."""
        time.sleep(3)

    def pair(self, label: str) -> None:
        """Plain then Sail, without touching the source."""
        self.plain_quiet(f"{label}-plain", "stock_cargo", "verus", "verify")
        self.sail_quiet(f"{label}-sail", self.sail, "verify")
        self.same(f"{label}-plain", f"{label}-sail")

    def rerecord(self, label: str) -> None:
        """Record, then expect a replay that matches plain output."""
        self.settle()
        self.pair(f"{label}-record")
        self.recorded(f"{label}-record")
        self.pair(f"{label}-replay")
        self.expect(f"{label}-replay", "^hit$")

    def stock_build(self, manifest: Path) -> None:
        self.check("stock_cargo", "build", "--manifest-path", str(manifest), "--target-dir", f"{os.getcwd()}/target")

    def noop(self) -> None:
        sail, work = self.sail, self.work
        lib = Path("src/lib.rs")
        # Exercise the synchronous recorder itself. Automatic preparation has
        # its own actual-worker controls; it can otherwise finish this
        # recording before the foreground call whose exact trace transition
        # this block asserts.
        os.environ["SAIL_BACKGROUND_PREPARE"] = "0"
        # Unchanged-call replay (ADR 0082). The first unchanged call after a
        # verification takes the full path and records; an identical later
        # call replays it without Cargo. Every change below must miss, and
        # every output must still match plain Cargo-Verus. Each decision is
        # logged to the trace, which is constant for the whole part (it is part
        # of the replay key). The cases need warm stock and managed Sail
        # targets, so they follow `loop` and reuse its warm-ups rather than a
        # job of their own, starting from the original source.
        start = time.monotonic()
        shutil.copyfile(work / "demo-lib.rs", lib)
        os.environ["SAIL_MANAGED_NOOP_TRACE"] = str(work / "noop.trace")
        self.trace().write_text("")
        sub_lines(lib, "ensures r > x,", "ensures r >= x,")
        # A declared variable and an input outside the package, known only from
        # dep-info, so each later case changes one of them.
        (work / "outside.txt").write_text("first\n")
        append(lib, 'pub const PROBE: Option<&str> = option_env!("NOOP_PROBE_VALUE");\n'
                    f'pub const OUTSIDE: &str = include_str!("{work}/outside.txt");\n'
                    "pub mod m;\n")
        # A module, for an exact partial scope.
        Path("src/m.rs").write_text(MODULE)
        # Real Cargo writes into this package's conventional output directory
        # while the verifier arms retain their isolated target directories.
        writer = work / "output-writer"
        (writer / "src").mkdir(parents=True, exist_ok=True)
        (writer / "Cargo.toml").write_text('[package]\nname = "sail-output-writer"\nversion = "0.1.0"\n'
                                           'edition = "2024"\n[workspace]\n')
        (writer / "src/main.rs").write_text("fn main() {}\n")
        self.stock_build(writer / "Cargo.toml")
        self.plain_run("pass-plain", "stock_cargo", "verus", "verify")
        self.sail_run("pass-sail", sail, "verify")
        self.same("pass-plain", "pass-sail")
        # The first call after a newly discovered input outside the package is
        # Cargo's no-op on both sides; it no longer rebuilds the build-script
        # packages (#399).
        self.pair("discovered")
        if self.compiled("discovered-sail"):
            fail("e2e: the call after a discovered input rebuilt")
        self.rerecord("unchanged")
        # The same call again replays again.
        self.pair("unchanged-again")
        self.expect("unchanged-again", "^hit$")

        (writer / "src/main.rs").write_text("fn main() { let _ = 1; }\n")
        self.stock_build(writer / "Cargo.toml")
        self.pair("cargo-output-churn")
        self.expect("cargo-output-churn", "^hit$")
        shutil.copy2(lib, work / "cargo-output-source.keep")
        Path("target/proof.rs").write_text("verus! { proof fn cargo_output_source_guard() { assert(1 == 1); } }\n")
        append(lib, '\ninclude!("../target/proof.rs");\n')
        self.pair("cargo-declared-source")
        self.expect_rc("cargo-declared-source-sail", "0")
        self.rerecord("cargo-declared-source")
        # Cargo's dep-info now names a file under the marked output directory.
        # Its failing edit must reach the verifier, never the old replay.
        Path("target/proof.rs").write_text("verus! { proof fn cargo_output_source_guard() { assert(1 == 0); } }\n")
        self.pair("cargo-declared-source-edit")
        self.expect_rc("cargo-declared-source-edit-sail", "101")
        self.expect("cargo-declared-source-edit", "^miss: ")
        shutil.copyfile(work / "cargo-output-source.keep", lib)
        os.remove("target/proof.rs")
        self.pair("cargo-declared-source-restored")
        self.expect_rc("cargo-declared-source-restored-sail", "0")
        self.rerecord("after-cargo-declared-source")
        # Changing the routing marker invalidates replay; unrelated marker bytes
        # must still leave Cargo's ordinary no-op output and proof keys unchanged.
        Path("target/CACHEDIR.TAG").write_text("ordinary directory\n")
        self.pair("cargo-marker-changed")
        self.expect("cargo-marker-changed", "^miss: ")
        self.rerecord("after-cargo-marker")

        # A content edit with its mtime restored still changes ctime.
        shutil.copy2(lib, work / "lib.rs.orig")
        append(lib, "// same size\n")
        original = os.stat(work / "lib.rs.orig")
        os.utime(lib, ns=(original.st_atime_ns, original.st_mtime_ns))
        self.pair("restored-mtime")
        self.expect("restored-mtime", "^miss: changed: .*src/lib.rs$")
        self.rerecord("after-restored-mtime")
        # A touch alone.
        touch(lib)
        self.pair("touched")
        self.expect("touched", "^miss: changed: .*src/lib.rs$")
        self.rerecord("after-touch")
        # A new and a removed unreferenced source file: replay misses, and the
        # full path, like plain Cargo-Verus, verifies nothing (#398).
        Path("src/unused.rs").write_text("// unused\n")
        self.pair("added-file")
        self.expect("added-file", "^miss: changed: ")
        os.remove("src/unused.rs")
        self.pair("removed-file")
        self.expect("removed-file", "^miss: ")
        for label in ("added-file", "removed-file"):
            if self.compiled(f"{label}-sail"):
                fail(f"e2e: {label}: an unreferenced file re-verified the crate")
        self.rerecord("after-files")
        # A declared variable.
        with scoped(NOOP_PROBE_VALUE="set"):
            self.pair("env-dep")
        self.expect("env-dep", "^miss: ")
        self.pair("env-dep-unset")
        self.rerecord("after-env-dep")
        # A dep-info-only input outside the package.
        (work / "outside.txt").write_text("second\n")
        self.pair("outside-input")
        self.expect("outside-input", "^miss: changed: .*outside.txt$")
        self.rerecord("after-outside-input")
        # Cargo.lock.
        shutil.copy2("Cargo.lock", work / "Cargo.lock.orig")
        append(Path("Cargo.lock"), "\n")
        self.pair("lockfile")
        self.expect("lockfile", "^miss: changed: .*Cargo.lock$")
        shutil.copyfile(work / "Cargo.lock.orig", "Cargo.lock")
        self.pair("lockfile-restored")
        self.expect("lockfile-restored", "^miss: ")
        self.rerecord("after-lockfile")
        # Sail's own Cargo target loses the crate's fingerprints; plain
        # Cargo-Verus's target loses the same, so both rebuild the crate.
        self.check("find", str(work / "target-plain"), f"{os.environ['SAIL_CACHE_DIR']}/projects", "-type", "d",
                   "-path", "*/.fingerprint/demo-*", "-prune", "-exec", "rm", "-rf", "{}", "+")
        self.pair("fingerprints")
        self.expect("fingerprints", "^miss: ")
        self.rerecord("after-fingerprints")

        # JSON output has its own record: its first call takes the full path.
        self.settle()
        self.sail_quiet("json-record", sail, "verify", "--output", "json")
        self.expect("json-record", "^miss: no record$")
        self.recorded("json-record")
        self.sail_quiet("json-replay", sail, "verify", "--output", "json")
        self.expect("json-replay", "^hit$")
        run_python(check_json_replay, str(work / "json-record.out"), str(work / "json-replay.out"))
        # Full runs under other keys (the JSON record above, a disabled replay,
        # a job observer) rewrite the proof context's per-run settings; the
        # human record still replays (#575).
        self.pair("human-after-json")
        self.expect("human-after-json", "^hit$")
        with scoped(SAIL_MANAGED_NOOP="0"):
            self.pair("human-noop-disabled")
        self.pair("human-after-disabled")
        self.expect("human-after-disabled", "^hit$")
        with scoped(SAIL_JOB_EVENTS=str(work / "observer.jsonl")):
            self.pair("human-observed")
        self.pair("human-after-observed")
        self.expect("human-after-observed", "^hit$")
        # An exact partial scope replays only itself and is never promoted: the
        # whole-target call after it has no record of its own and stays complete.
        for record in Path(os.environ["SAIL_CACHE_DIR"], "noop").glob("*.json"):
            record.unlink()
        # A new scope builds its own target. Its first call discovers the input
        # outside the package, so it is Historical and records no receipt; the
        # second verifies the crate again to establish one; the third records.
        for _ in range(3):
            self.settle()
            self.sail_quiet("partial-record", sail, "verify", "--output", "json", "--", "--verify-module", "m")
            self.expect("partial-record", "^miss: no record$")
            if self.decision().startswith("recorded: "):
                break
        self.recorded("partial-record")
        self.sail_quiet("partial-replay", sail, "verify", "--output", "json", "--", "--verify-module", "m")
        self.expect("partial-replay", "^hit$")
        self.sail_quiet("whole-after-partial", sail, "verify", "--output", "json")
        self.expect("whole-after-partial", "^miss: no record$")
        run_python(check_partial_scope, str(work / "partial-replay.out"), str(work / "whole-after-partial.out"))

        # The focused fail -> fix loop (#441): the passing call after a failing
        # one rebuilds only what plain `cargo verus focus` rebuilds, never the
        # dependency closure behind the build-script packages.
        def focus_pair(label: str) -> None:
            self.plain_quiet(f"{label}-plain", "stock_cargo", "verus", "focus", "--", "--verify-module", "m")
            self.sail_quiet(f"{label}-sail", sail, "verify", "--output", "json", "--", "--verify-module", "m")

        def units(label: str) -> list[str]:
            return sorted(re.sub(r"^ +", "", line) for line in text(work / f"{label}.err").splitlines()
                          if re.match(r"^ *(Compiling|Checking) ", line))

        focus_pair("focus-warm")
        shutil.copyfile("src/m.rs", work / "m.rs.orig")
        sub_lines(Path("src/m.rs"), "ensures r == 1,", "ensures r == 2,")
        focus_pair("focus-fail")
        if not (self.rc("focus-fail-plain") != "0" and self.rc("focus-fail-sail") != "0"):
            raise Exit(1)
        shutil.copyfile(work / "m.rs.orig", "src/m.rs")
        focus_pair("focus-fix")
        if not (self.rc("focus-fix-plain") == "0" and self.rc("focus-fix-sail") == "0"):
            raise Exit(1)
        plain_units, sail_units = units("focus-fix-plain"), units("focus-fix-sail")
        extra_units = [unit for unit in sail_units if " demo v" not in unit]
        if plain_units != sail_units or extra_units:
            sys.stderr.writelines(difflib.unified_diff([u + "\n" for u in plain_units],
                                                       [u + "\n" for u in sail_units]))
            sys.stderr.writelines(u + "\n" for u in extra_units)
            fail("e2e: the passing focused call after a failing one rebuilt more than plain cargo verus focus")
        # A failing project re-verifies on every unchanged call, as plain does.
        sub_lines(lib, "ensures r >= x,", "ensures r > x,")
        self.plain_run("failing-plain", "stock_cargo", "verus", "verify")
        self.sail_run("failing-sail", sail, "verify")
        self.same("failing-plain", "failing-sail")
        self.settle()
        self.pair("failing-unchanged")
        self.pair("failing-again")
        if "hit" in text(self.trace()).splitlines()[-4:]:
            fail("e2e: a failing project was replayed")
        # A new binary target, then its removal. Each verifies only what plain
        # Cargo-Verus verifies: the binary, then nothing. Later unchanged calls
        # are Cargo's no-op again and replay (#401).
        sub_lines(lib, "ensures r > x,", "ensures r >= x,")
        self.settle()
        self.pair("bin-base")
        self.settle()
        self.pair("bin-record")
        self.recorded("bin-record")
        Path("src/bin").mkdir(parents=True, exist_ok=True)
        Path("src/bin/probe.rs").write_text("use vstd::prelude::*;\n\nverus! {\nfn main() {}\n} // verus!\n")
        self.pair("added-bin")
        self.expect("added-bin", "^miss: changed: ")
        require("demo v0.1.0", work / "added-bin-sail.err")
        shutil.rmtree("src/bin")
        self.pair("removed-bin")
        self.expect("removed-bin", "^miss: ")
        self.pair("after-removed-bin")
        for label in ("removed-bin", "after-removed-bin"):
            if self.compiled(f"{label}-sail"):
                fail(f"e2e: {label}: Sail rebuilt after the binary was removed")
        self.rerecord("after-bin")
        del os.environ["SAIL_MANAGED_NOOP_TRACE"]
        print("e2e: unchanged calls replay plain output; edits, restored mtimes, touches, files, binaries, declared "
              "variables, dep-info inputs, the lockfile, fingerprints, JSON and partial scope each miss "
              f"({int(time.monotonic() - start)} s)", flush=True)

    # Flags --------------------------------------------------------------------------

    def unbound_case(self, label: str, *args: str) -> None:
        """Setups managed verification cannot bind to a proof receipt (ADR 0046)
        are verified as plain Cargo-Verus verifies them, with Cargo-Verus's own
        output and exit code and no Sail note (`SAIL_EXPLAIN=1` adds it). Each
        side runs once (both at once) to warm its target; the second runs are
        compared, with Cargo's `Finished ... in Ns` timing blanked."""
        touch(Path("src/lib.rs"))
        self.background("target-plain", f"{label}-plainwarm", "stock_cargo", "verus", "verify", *args)
        self.background("target-sail", f"{label}-sailwarm", self.sail, "verify", *args)
        self.wait()
        self.plain_run(f"{label}-plain", "stock_cargo", "verus", "verify", *args)
        self.sail_run(f"{label}-sail", self.sail, "verify", *args)
        self.same(f"{label}-plain", f"{label}-sail")

    def flags(self) -> None:
        sail, work = self.sail, self.work
        self.unbound_case("config", "--config", "build.jobs=2")
        self.unbound_case("tests", "--tests")
        # The same setup as a background job, as jobs, `watch` and MCP run it
        # (#165): verified as plain Cargo-Verus verifies it, in its own target,
        # and reported as one project result marked `no_reuse`, never current.
        touch(Path("src/lib.rs"))
        submitted = subprocess.run([sail, "verify", "--background", "--output", "json", "--tests"],
                                   env=dict(os.environ, CARGO_TARGET_DIR=str(work / "target-sail")),
                                   stdout=subprocess.PIPE, check=False)
        if submitted.returncode != 0:
            raise Exit(status(submitted.returncode))
        try:
            job = str(json.loads(submitted.stdout)["id"])
        except (ValueError, KeyError, TypeError):
            traceback.print_exc()
            raise Exit(1) from None
        for _ in range(1500):
            with open(work / "tests-job.json", "wb") as result:
                code = subprocess.run([sail, "jobs", "result", job, "--output", "json"], stdout=result,
                                      check=False).returncode
            if code != 0:
                raise Exit(status(code))
            try:
                state = json.loads((work / "tests-job.json").read_text())["value"]["job"]["state"]
            except (ValueError, KeyError, TypeError):
                traceback.print_exc()
                raise Exit(1) from None
            if state not in ("queued", "running"):
                break
            time.sleep(0.2)
        run_python(check_tests_job, str(work / "tests-job.json"), self.rc("tests-plain"))
        print("e2e: a --tests job verified as plain cargo verus verify, without proof reuse", flush=True)
        with subshell():
            os.environ["RUSTUP_TOOLCHAIN"] = self.stock_toolchain
            self.unsupported_cargo_case()
        # An explicit target directory: each side its own, already built by the
        # cases above (a fresh one would add two cold builds to this job).
        self.run("target-dir-plain", "stock_cargo", "verus", "verify", "--target-dir", str(work / "target-plain"))
        self.run("target-dir-sail", sail, "verify", "--target-dir", str(work / "target-sail"))
        self.same("target-dir-plain", "target-dir-sail")
        # Last: plain Cargo-Verus then treats the crate as fresh for any later
        # Verus arguments, since `--no-verify` builds it successfully.
        self.unbound_case("no-verify", "--", "--no-verify")
        print("e2e: --no-verify, --config, --tests and --target-dir verified as plain cargo verus verify", flush=True)

    def unsupported_cargo_case(self) -> None:
        """An explicitly selected Cargo whose build-script protocol is
        unqualified keeps ordinary Cargo freshness. Only its reported source
        commit changes; compilation and all arguments still reach the real
        pinned Cargo."""
        sail, work = self.sail, self.work
        real_cargo = shutil.which("cargo") or ""
        wrapper = work / "unsupported-cargo"
        wrapper.mkdir()
        (wrapper / "real-cargo").write_text(real_cargo + "\n")
        (wrapper / "cargo").write_text(UNSUPPORTED_CARGO.replace("{python}", sys.executable))
        (wrapper / "cargo").chmod(0o755)
        os.environ["CARGO"] = str(wrapper / "cargo")
        Path("build.rs").write_text(UNSUPPORTED_BUILD)
        self.plain_run("unsupported-fail-plain", "stock_cargo", "verus", "verify")
        self.sail_run("unsupported-fail-sail", sail, "verify")
        self.same("unsupported-fail-plain", "unsupported-fail-sail")
        self.expect_rc("unsupported-fail-sail", "101")
        shutil.copyfile("src/lib.rs", work / "unsupported-failing.rs")
        sub_lines(Path("src/lib.rs"), "ensures r > x,", "ensures r >= x,")
        self.plain_run("unsupported-pass-plain", "stock_cargo", "verus", "verify")
        self.sail_run("unsupported-pass-sail", sail, "verify")
        self.same("unsupported-pass-plain", "unsupported-pass-sail")
        self.expect_rc("unsupported-pass-sail", "0")
        self.plain_quiet("unsupported-noop-plain", "stock_cargo", "verus", "verify")
        self.sail_quiet("unsupported-noop-sail", sail, "verify")
        self.same("unsupported-noop-plain", "unsupported-noop-sail")
        if self.compiled("unsupported-noop-sail"):
            fail("e2e: unsupported Cargo rebuilt an unchanged passing project")
        with open(work / "unsupported-json.out", "wb") as out, open(work / "unsupported-json.err", "wb") as err:
            code = subprocess.run([sail, "verify", "--output", "json"], stdout=out, stderr=err,
                                  env=dict(os.environ, CARGO_TARGET_DIR=str(work / "target-sail")),
                                  check=False).returncode
        if code != 0:
            raise Exit(status(code))
        run_python(check_unsupported_json, str(work / "unsupported-json.out"))
        shutil.copyfile(work / "unsupported-failing.rs", "src/lib.rs")
        os.remove("build.rs")
        print("e2e: unsupported Cargo preserves failing and passing output, unchanged Cargo no-ops, and explicit "
              "no-reuse JSON", flush=True)

    # Cargo range (local-only) ------------------------------------------------------

    def cargo_range(self) -> None:
        work = self.work
        # This block asserts foreground recording transitions, as the noop block does.
        os.environ["SAIL_BACKGROUND_PREPARE"] = "0"
        # Projects that pin their own Rust (ADR 0058 keeps the project's Cargo)
        # with a build script that declares Cargo-generated inputs. Each
        # qualified Cargo (ADR 0084) must match plain Cargo-Verus under the
        # same toolchain file, establish proof receipts, reuse them, and replay
        # unchanged calls. A real unqualified Cargo keeps the SAIL3139
        # fallback. Both sides select the toolchain only through the project's
        # rust-toolchain.toml.
        os.environ["SAIL_MANAGED_NOOP_TRACE"] = str(work / "noop.trace")
        self.trace().write_text("")
        shutil.copyfile("src/lib.rs", work / "range-failing.rs")
        Path("build.rs").write_text(RANGE_BUILD)
        for toolchain in (os.environ.get("SAIL_CARGO_RANGE_E2E") or "1.97.1 1.98.0 1.99.1").split():
            self.range_case(toolchain, "qualified")
        for toolchain in (os.environ.get("SAIL_CARGO_RANGE_E2E_UNQUALIFIED") or "1.92.0").split():
            self.range_case(toolchain, "unqualified")
        os.remove("rust-toolchain.toml")
        os.remove("build.rs")
        shutil.copyfile(work / "range-failing.rs", "src/lib.rs")
        del os.environ["SAIL_MANAGED_NOOP_TRACE"]

    def range_json(self, label: str, mode: str) -> None:
        self.sail_quiet(label, self.sail, "verify", "--output", "json")
        run_python(check_range_json, str(self.work / f"{label}.out"), mode, label)

    def range_replay(self, label: str) -> None:
        """Record, then a replay that matches plain output."""
        for _ in range(4):
            time.sleep(3)
            self.sail_quiet(f"{label}-record", self.sail, "verify")
            if self.decision().startswith("recorded: "):
                break
        if not self.decision().startswith("recorded: "):
            print(f"e2e: {label}: the unchanged call was never recorded", file=sys.stderr)
            sys.stderr.write(text(self.trace()))
            raise Exit(1)
        self.plain_quiet(f"{label}-plain", "cargo", "verus", "verify")
        self.sail_quiet(f"{label}-sail", self.sail, "verify")
        self.same(f"{label}-plain", f"{label}-sail")
        decisions = [line for line in text(self.trace()).splitlines() if re.match(r"^(hit|miss: )", line)]
        if not decisions or decisions[-1] != "hit":
            print(f"e2e: {label}: the unchanged call was not replayed", file=sys.stderr)
            sys.stderr.write(text(self.trace()))
            raise Exit(1)

    def range_case(self, toolchain: str, mode: str) -> None:
        work, sail = self.work, self.sail
        label = "range-" + toolchain.replace(".", "-")
        Path("rust-toolchain.toml").write_text(f'[toolchain]\nchannel = "{toolchain}"\n')
        version = subprocess.run(["cargo", "--version"], stdout=subprocess.PIPE, text=True, check=False).stdout
        if not re.search(rf"^cargo {re.escape(toolchain)} ", version, re.M):
            fail(f"e2e: rust-toolchain.toml did not select Cargo {toolchain}: {version.rstrip()}")
        shutil.copyfile(work / "range-failing.rs", "src/lib.rs")
        # Another Cargo rebuilds everything; cold output order is never compared.
        self.background("target-plain", f"{label}-warm-plain", "cargo", "verus", "verify")
        self.background("target-sail", f"{label}-warm-sail", sail, "verify")
        self.wait()
        self.plain_run(f"{label}-fail-plain", "cargo", "verus", "verify")
        self.sail_run(f"{label}-fail-sail", sail, "verify")
        self.same(f"{label}-fail-plain", f"{label}-fail-sail")
        self.expect_rc(f"{label}-fail-sail", "101")
        sub_lines(Path("src/lib.rs"), "ensures r > x,", "ensures r >= x,")
        self.plain_run(f"{label}-pass-plain", "cargo", "verus", "verify")
        self.sail_run(f"{label}-pass-sail", sail, "verify")
        self.same(f"{label}-pass-plain", f"{label}-pass-sail")
        self.expect_rc(f"{label}-pass-sail", "0")
        if mode == "unqualified":
            # Exercise the native early-refusal candidate after the genuine late
            # observation; the shell-wrapper flags fixture deliberately stays late.
            for repeat in (1, 2):
                self.plain_quiet(f"{label}-noop-{repeat}-plain", "cargo", "verus", "verify")
                self.sail_quiet(f"{label}-noop-{repeat}-sail", sail, "verify")
                self.same(f"{label}-noop-{repeat}-plain", f"{label}-noop-{repeat}-sail")
                if self.compiled(f"{label}-noop-{repeat}-sail"):
                    fail("e2e: unqualified Cargo rebuilt an unchanged project")
            if os.environ.get("SAIL_MANAGED_UNQUALIFIED_CARGO_MEMO", "1") != "0":
                hints = list(Path(os.environ["SAIL_CACHE_DIR"], "unqualified-cargo").glob("*.json"))
                if not hints:
                    print("AssertionError: no native negative hint", file=sys.stderr)
                    raise Exit(1)
            self.range_json(f"{label}-json", "unqualified")
            print(f"e2e: unqualified Cargo {toolchain}: plain output, SAIL3139 fallback without receipts", flush=True)
            return
        # A newly scripted package can take one more call to converge (#399).
        self.range_json(f"{label}-settle", "settle")
        self.range_json(f"{label}-established", "current")
        # A receipt: unchanged, and after a touch Cargo rebuilds for, nothing
        # is verified again. A crate with a build script is outside instant
        # revert's profile with every Cargo (SAIL3146), so a reverted edit
        # verifies again.
        self.range_json(f"{label}-unchanged", "reused")
        touch(Path("src/lib.rs"))
        self.range_json(f"{label}-touched", "reused")
        shutil.copyfile("src/lib.rs", work / "range-passing.rs")
        append(Path("src/lib.rs"), "// edit\n")
        self.range_json(f"{label}-edited", "current")
        shutil.copyfile(work / "range-passing.rs", "src/lib.rs")
        self.range_json(f"{label}-reverted", "current")
        require("SAIL3146", work / f"{label}-reverted.out")
        self.range_replay(f"{label}-replay")
        print(f"e2e: Cargo {toolchain}: plain output, receipts, reuse after a touch, edits verified, unchanged replay",
              flush=True)

    # Loader and extra ----------------------------------------------------------------

    def loader(self) -> None:
        """A process-loader variable: verified as plain Cargo-Verus verifies it,
        in the invocation's own Cargo target (#577), with the same output, no
        proof receipts, no managed context and no dependency store; the JSON
        run and `SAIL_EXPLAIN=1` carry one note saying why. The failing proof
        fails."""
        sail, work = self.sail, self.work
        loader = str(work / "no-libraries")
        with scoped(LD_LIBRARY_PATH=loader):
            self.sail_quiet("loader-json", sail, "verify", "--output", "json")
        require(r"^note\[SAIL3112\]: LD_LIBRARY_PATH is set", work / "loader-json.err")
        run_python(check_loader_json, str(work / "loader-json.out"), os.environ["SAIL_CACHE_DIR"])
        self.wait()  # the plain warm-up
        self.plain_run("loader-plain", "stock_cargo", "verus", "verify")
        with scoped(LD_LIBRARY_PATH=loader):
            self.sail_run("loader-sail", sail, "verify")
        self.same("loader-plain", "loader-sail")
        with scoped(SAIL_EXPLAIN="1", LD_LIBRARY_PATH=loader):
            self.sail_run("loader-explain", sail, "verify")
        notes = [line for line in text(work / "loader-explain.err").splitlines() if line.startswith("note[SAIL3112]")]
        if len(notes) != 1:
            raise Exit(1)
        delete_lines(work / "loader-explain.err", r"^note\[SAIL3112\]")
        self.same("loader-plain", "loader-explain")
        print("e2e: LD_LIBRARY_PATH verified as plain cargo verus verify, without proof reuse", flush=True)

    def edit_run(self, label: str, *command: str) -> None:
        append(Path("src/lib.rs"), f"// {label}\n")
        self.quiet_run(label, *command)

    def extra(self) -> None:
        """Verus's own stdout flags, as the conformance harness passes them. New
        Verus arguments are a new context for Sail (its first run verifies vstd
        again), so each side runs once first. The documents' timings and build
        information (Sail's Verus is built from the fork, ADR 0043) differ;
        their results must not."""
        sail, work = self.sail, self.work
        flags = ("--", "--output-json", "--time")
        for label, target, command in (("json-plainwarm", "target-plain", ("stock_cargo", "verus", "verify")),
                                       ("json-sailwarm", "target-sail", (sail, "verify")),
                                       ("json-plain", "target-plain", ("stock_cargo", "verus", "verify")),
                                       ("json-sail", "target-sail", (sail, "verify"))):
            with scoped(CARGO_TARGET_DIR=str(work / target)):
                self.edit_run(label, *command, *flags)
        self.same("json-plain", "json-sail", "rc err")
        run_python(check_json_documents, str(work / "json-plain.out"), str(work / "json-sail.out"))
        # A workspace: two crates, `-p` and a feature, each side warmed first.
        ws = work / "ws"
        (ws / "a/src").mkdir(parents=True, exist_ok=True)
        (ws / "b/src").mkdir(parents=True, exist_ok=True)
        dependencies = [line for line in text(Path("Cargo.toml")).splitlines() if line.startswith("vstd")]
        if not dependencies:
            raise Exit(1)
        vstd = "\n".join(dependencies)
        (ws / "Cargo.toml").write_text('[workspace]\nmembers = ["a", "b"]\nresolver = "2"\n')
        (ws / "a/Cargo.toml").write_text('[package]\nname = "a"\nversion = "0.1.0"\nedition = "2021"\n\n'
                                         f'[dependencies]\n{vstd}\n\n[package.metadata.verus]\nverify = true\n')
        (ws / "b/Cargo.toml").write_text('[package]\nname = "b"\nversion = "0.1.0"\nedition = "2021"\n\n'
                                         f'[features]\nextra = []\n\n[dependencies]\n{vstd}\na = {{ path = "../a" }}\n\n'
                                         '[package.metadata.verus]\nverify = true\n')
        (ws / "a/src/lib.rs").write_text(WS_A)
        (ws / "b/src/lib.rs").write_text(WS_B)
        with subshell():
            os.chdir(ws)

            def ws_run(label: str, *command: str) -> None:
                append(Path("b/src/lib.rs"), f"// {label}\n")
                self.quiet_run(label, *command)

            selection = ("verify", "-p", "b", "--features", "extra")
            with scoped(CARGO_TARGET_DIR=str(work / "target-ws-plain")):
                ws_run("ws-plainwarm", "stock_cargo", "verus", *selection)
                ws_run("ws-plain", "stock_cargo", "verus", *selection)
            ws_run("ws-sailwarm", sail, *selection)
            ws_run("ws-sail", sail, *selection)
            self.same("ws-plain", "ws-sail")
            require("postcondition not satisfied", work / "ws-plain.err")
        print("e2e: --output-json --time and a -p/--features workspace identical to cargo verus verify", flush=True)

    # Exit ----------------------------------------------------------------------------

    def cleanup(self, original_exit: int) -> int:
        """Failure evidence first (bounded), then the work directory goes."""
        for thread in self.jobs:
            thread.join()
        if self.keep:
            keep = Path(self.keep)
            (keep / "commands").mkdir(parents=True, exist_ok=True)
            for path in sorted(self.work.glob("*")):
                if path.is_file() and path.suffix in (".out", ".err", ".rc"):
                    shutil.copyfile(path, keep / path.name)
            for path in sorted(self.work.glob("commands/*")):
                if path.is_file() and path.suffix in (".argv", ".cwd", ".target-dir"):
                    shutil.copyfile(path, keep / "commands" / path.name)
        if original_exit != 0:
            command = ["python3", str(CHECKOUT / "ci/capture-output-evidence.py"), "--work", str(self.work),
                       "--out", self.evidence, "--part", self.part, "--exit", str(original_exit),
                       "--sail", self.sail]
            if self.last_label:
                command += ["--last-command", self.last_label]
            bounded = (["timeout"] if shutil.which("timeout") else ["python3", str(CHECKOUT / "ci/timeout.py")])
            sys.stdout.flush()
            sys.stderr.flush()
            capture_exit = subprocess.run([*bounded, "--signal=TERM", "--kill-after=5s", "60s", *command],
                                          check=False).returncode
            if capture_exit != 0:
                print(f"e2e: failure evidence collector exited {status(capture_exit)}; original test exit "
                      f"{original_exit} retained", file=sys.stderr, flush=True)
        shutil.rmtree(self.work, ignore_errors=True)
        return original_exit


def apply_mutant(catalogue: Path, mutant: str, original: Path, out: Path) -> str:
    """Write ORIGINAL with MUTANT's edit to OUT; return its expected outcome.
    The generator's strings: one-line JSON or a multi-line literal."""
    edits = []
    for block in catalogue.read_text().split("\n[[edit]]\n")[1:]:
        fields = re.finditer(r"^(\w+) = (?:'''\n(.*?)'''|(\"[^\n]*\"))$", block, re.M | re.S)
        edits.append({m[1]: json.loads(m[3]) if m[2] is None else m[2] for m in fields})
    [edit] = [e for e in edits if e["id"] == mutant]
    source = original.read_text()
    assert source.count(edit["find"]) == 1, mutant
    out.write_text(source.replace(edit["find"], edit["replace"]))
    return edit["expected"]


def check_json_replay(record_path: str, replay_path: str) -> None:
    recorded, replayed = (json.load(open(path)) for path in (record_path, replay_path))
    assert replayed["currentness"] == "current" and replayed["exit_code"] == 0, replayed
    assert replayed["run_id"] != recorded["run_id"], "a replay has its own run"
    for doc in (recorded, replayed):
        doc.pop("run_id")
        doc["execution"].pop("wall_ms")
    assert recorded == replayed, (recorded, replayed)


def check_partial_scope(partial_path: str, whole_path: str) -> None:
    partial, whole = (json.load(open(path)) for path in (partial_path, whole_path))
    assert any("partial" in note for note in partial["notes"]), partial["notes"]
    [requested] = [t for t in partial["targets"] if t["requested"]]
    assert not requested["complete"] and requested.get("scope_reuse"), requested
    [requested] = [t for t in whole["targets"] if t["requested"]]
    assert requested["complete"] and not requested.get("scope_reuse"), requested


def check_tests_job(path: str, plain_exit: str) -> None:
    value = json.load(open(path))["value"]
    job, result = value["job"], value["result"]
    assert job["state"] == "completed", job
    assert job["currentness"] == "unknown", job
    assert result["no_reuse"]["code"] == "SAIL3112", result.get("no_reuse")
    assert result["no_reuse"]["verified_as"] == "plain-cargo-verus", result["no_reuse"]
    assert "--tests" in result["no_reuse"]["reason"], result["no_reuse"]
    assert result["currentness"] == "unknown" and result["exit_code"] == int(plain_exit), result["exit_code"]
    [target] = result["targets"]
    assert target["requested"] and not target["reused"], target
    failed = [f["function"] for c in target["report"]["crates"] for f in c["functions"] if f["verdict"] == "failed"]
    assert any(name.endswith("bad") for name in failed), failed


def check_unsupported_json(path: str) -> None:
    result = json.load(open(path))
    assert result['currentness'] == 'unknown' and result['exit_code'] == 0, result
    assert result['no_reuse']['code'] == 'SAIL3112', result['no_reuse']
    assert result['no_reuse']['verified_as'] == 'plain-cargo-verus', result['no_reuse']
    assert 'cannot track' in result['no_reuse']['reason'], result['no_reuse']
    assert all(not t['reused'] and not t['complete'] for t in result['targets']), result['targets']


def check_range_json(path: str, mode: str, label: str) -> None:
    result = json.load(open(path))
    [target] = [t for t in result["targets"] if t["requested"]]
    summary = {k: result.get(k) for k in ("currentness", "exit_code", "no_reuse", "execution", "notes")}
    summary["label"] = label
    if mode == "settle":
        assert result["exit_code"] == 0, summary
        return
    if mode == "unqualified":
        assert result["currentness"] == "unknown" and result["exit_code"] == 0, summary
        assert result["no_reuse"]["code"] == "SAIL3112", summary
        assert "cannot track" in result["no_reuse"]["reason"], summary
        assert not target["reused"] and not target["complete"], target
        return
    assert result["currentness"] == "current" and result["exit_code"] == 0, summary
    assert result.get("no_reuse") is None, summary
    assert target["complete"], target
    if mode == "reused":
        assert target["reused"] and result["execution"]["verifier_invocations"] == 0, summary


def check_loader_json(path: str, cache: str) -> None:
    doc = json.loads(open(path).read())
    assert doc["error"] is None and doc["currentness"] == "unknown", doc["currentness"]
    assert any(n.startswith("SAIL3112:") for n in doc["notes"]), doc["notes"]
    assert doc["no_reuse"]["code"] == "SAIL3112", doc["no_reuse"]
    assert doc["no_reuse"]["verified_as"] == "plain-cargo-verus", doc["no_reuse"]
    assert doc["no_reuse"]["reason"].startswith("LD_LIBRARY_PATH is set"), doc["no_reuse"]
    assert doc["context_sha256"] == "" and doc["input_revision"] == "", doc["context_sha256"]
    [target] = doc["targets"]
    assert target["requested"] and not target["reused"] and not target["complete"], target
    failed = [f["function"] for c in target["report"]["crates"] for f in c["functions"] if f["verdict"] == "failed"]
    assert failed, target["report"]["summary"]
    assert not list(pathlib.Path(cache, "projects").glob("**/receipts/*.json")), "no receipts"


def check_json_documents(plain_path: str, sail_path: str) -> None:
    docs = [json.loads(open(path).read()) for path in (plain_path, sail_path)]
    for key in ("verification-results", "func-details"):
        assert docs[0][key] == docs[1][key], (key, docs[0][key], docs[1][key])
    assert all("times-ms" in d for d in docs), "times-ms with --time"


def main(argv: list[str]) -> int:
    shape = ":".join([argv[1] if len(argv) > 1 else "", argv[2] if len(argv) > 2 else "", str(len(argv))])
    if shape not in ("loop::2", "loop:noop:3", "loader::2", "flags::2", "extra::2", "cargo-range::2"):
        print(USAGE, file=sys.stderr)
        return 2
    sail = os.path.join(os.path.abspath(os.path.dirname(argv[0]) or "."), os.path.basename(argv[0]))
    output = Output(sail, argv[1], argv[2] if len(argv) > 2 else "")
    code = 0
    try:
        output.main()
    except Exit as stop:
        code = stop.code
    except Exception:  # noqa: BLE001 - an unexpected error is a failed phase, with evidence
        traceback.print_exc()
        code = 1
    return output.cleanup(code)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
