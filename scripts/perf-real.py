#!/usr/bin/env python3
"""Edit loops on pinned real projects: plain `cargo verus` against `sail verify`,
with cache hits, misses and Verus's own time breakdown for every run.

  scripts/perf-real.py run PROJECT [ROUNDS]     timed edit loops (default 3 rounds)
  scripts/perf-real.py det PROJECT [RUNS]       SMT logs: unchanged reruns and each
                                                edit compared with the first run
  scripts/perf-real.py report OUT_DIR           print a run's tables again

Projects (corpus/corpus.toml pins; sources from `sail-conformance fetch`):
  vest        vest_lib                     (secure-foundations/vest)
  capybarakv  capybaraKV/capybarakv        (microsoft/verified-storage)
  verismo     source/verismo, which also verifies its dependency verismo_tspec
  ironkv      ironsht                      (verus-lang/verified-ironkv)
  anvil       --lib, --verify-module vdeployment_controller
Each copy has its Verus dependencies patched to the pinned Verus source, as
the conformance harness does (sail_verus::patch), unless SAIL_PERF_VSTD is
`registry` (below). verismo needs the x86_64-unknown-none Rust target on
the pinned toolchain (corpus `requires`); the run refuses without it. An
extra target changes the toolchain's identity, so Sail's shipped vstd
proof cannot apply while it is installed.

`run`: each round gives each mode a fresh copy and, for Sail, an empty cache,
then runs, in order:
  cold        first verification (dependencies, vstd and the project)
  noop1..N    a new comment at the end of the edit file: no query changes,
              so every check should hit (the all-hits floor, and unchanged
              reruns for nondeterminism)
  each edit   applied alone to the pristine source (see EDITS)
  noopend     the pristine source plus a comment, after the edits
Modes (SAIL_PERF_MODES, default "plain sail"):
  plain        cargo verus verify (focus with --verify-module)
  sail         sail verify (public --output json for partial selectors)
  incremental  explicit legacy alias for sail verify --incremental
Partial Sail modes use their supported public JSON route; this changes output
scope, not the Verus module selector. Their JSON omits compiler stage totals,
so those six table fields are unavailable (NA), never invented zero timings.
  fork-plain, fork-sail  the same with the Verus in SAIL_PERF_FORK: first on
               PATH, and for fork-sail also as SAIL_CARGO_VERUS (Sail does not
               search PATH, ADR 0043)
  fork-shim    cargo verus verify/focus with sail-z3 and its cache daemon,
               using SAIL_PERF_FORK; measures the shim, not managed Sail CLI
Every run passes `--time-expanded` to Verus unless SAIL_PERF_VERUS_TIMES=0
(then the six stage fields are NA). Sail runs record the daemon's
counters (`sail status --json`) before and after, and the shim's per-session
provenance (SAIL_PROVENANCE_DIR: replies served, solver started).

`det`: plain runs with `--log smt` into separate directories: RUNS unchanged
reruns, then each edit once. Every SMT file is compared with the first run's:
identical, or the number of (check-sat)s before the first differing line,
with that line's context kept under det/diffs/.

Environment:
  SAIL_PERF_OUT      output directory (default ~/sail-perf/real-PROJECT-TIMESTAMP);
                     keep it short, it holds the daemon sockets
  SAIL_PERF_MODES    modes for `run`
  SAIL_PERF_FORK     directory holding a fork build's cargo-verus, verus and z3
                     (fork-* modes; for `det`, every run uses it)
  SAIL_PERF_VERUS_BUILD  Sail's Verus for the Sail modes, passed as
                     SAIL_VERUS_BUILD (each Sail run has its own empty cache,
                     so Sail cannot find a runtime installed in ~/.cache/sail)
  SAIL_PERF_FORK_SAIL  absolute CLI path for fork-sail (default: sail on PATH),
                     using that CLI's normal runtime selection and PATH;
                     without it, fork-sail uses the development runtime override
  SAIL_PERF_EDITS    edits to run (default: all of the project's; `none`
                     selects only cold and requested unchanged calls)
  SAIL_PERF_CATALOGUE  incidental: frozen comment/blank/helper/rename edits
  SAIL_PERF_BASELINE directory holding the old fork for `sail` mode only;
                     `plain` stays the stock conformance oracle on PATH
  SAIL_PERF_NOOPS    comment-only edits after cold (default 3)
  SAIL_PERF_UNCHANGED N: measure N unmodified reruns immediately after cold
                     (`unchanged`, `unchanged2`, ...; Sail records its
                     unchanged-call replay on the first and replays later ones)
  SAIL_PERF_NOREPLAY N: then N full-path unmodified reruns with
                     SAIL_MANAGED_NOOP=0 (`unchanged-noreplay`, then numbered
                     from 2); 1 retains the release measurement recipe
  SAIL_PERF_REVERT   1: after each edit, restore the pristine source and
                     measure that as `EDIT-revert`; or a list of edit names
                     to revert only after those (e.g. "body-early fix", so
                     `fix` follows `fail` directly)
  SAIL_PERF_STOCK_HOME stock release install root for corpus fetching only
  SAIL_PERF_CORPUS   fetched corpus (default ~/.cache/sail/corpus)
  SAIL_PERF_VERUS_ARGS  extra Verus arguments for every run (e.g. "-V spinoff-all")
  SAIL_PERF_MACHINE  free-text machine description for the header
  SAIL_PERF_SOURCE_PATCH  a `patch -p1` file applied to the pristine
                     project copy before any arm runs (kept as source.patch)
  SAIL_PERF_VSTD     where the copies' Verus dependencies come from:
                     `source` (default) patches them to the pinned Verus
                     source on disk; `registry` pins vstd and the verus_*
                     crates to the crates.io versions of the shipped vstd
                     build's Cargo.lock, as a user moving the project to
                     the release's Verus would (git sources become registry
                     versions; changes go to vstd-adjustments.txt, and
                     vstd-setup.txt lists the resolved versions that differ
                     from the shipped lock). Sail runs then record, after
                     `cold`, whether the shipped vstd proof was served
                     (r*/MODE.vstd-proof.txt)
  SAIL_PERF_VERUS_TIMES  0 drops `--time-expanded`: cargo-verus forwards
                     Verus flags to vstd as well, and the shipped vstd proof
                     binds them, so the release matrix runs without it, as
                     a user would
  SAIL_PERF_MEMORY  0 disables the 50 ms process-tree/daemon RSS sampler
                     (for sampler overhead controls only)
  SAIL_PERF_DIAG    1 retains per-arm explanations, setup events, replay
                     traces and run result notes; never use for timed acceptance
  SAIL_PERF_BACKGROUND_PREPARE  0 or 1 explicitly controls daemon preparation
                     for all measured arms; unset retains product defaults
  SAIL_PERF_VSTD_LOCK  the shipped build's Cargo.lock for `registry`
                     (default: the one in the release beside `sail`)
  SAIL_PERF_SETTLE   seconds to settle before each measured run (default 5)
Needs sail, sail-z3, sail-conformance, cargo verus, verus and git on PATH.

Output (in SAIL_PERF_OUT): header.txt, selected-edits.txt, results.tsv (one
row of 22 tab-separated fields per run: round, mode, phase, wall seconds,
exit, provenance sessions, solver starts, replies served, the daemon's hello,
get, hit and put deltas, Verus's six stage totals, 1-minute load/running
processes, tree, largest-child and daemon peak RSS), table.md, and every
run's log under rN/. A port of the former perf-real.sh with the same files.
"""

from __future__ import annotations

import argparse
import fnmatch
import glob
import hashlib
import json
import math
import os
import platform
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import NoReturn

HERE = Path(__file__).resolve().parent
SAIL_ROOT = HERE.parent
VEST_CATALOG_FIND = b"    assert(bytes.push(b).drop_last() == bytes);\n"

# Edit lines are "NAME OP FILE LINE EXPECTED_EXIT", LINE being the line of
# the target `fn` (body, fail, fix, spec), or the insertion point (comment,
# lemma). See apply_op for the operations.
PROJECTS: dict[str, dict] = {
    "multilog": dict(entry="verified-storage", src="verified-storage-41cab9505122", pkg="multilog/multilog",
                     cargs=["--no-default-features"], noop_file="multilog/multilog/src/lib.rs", edits=""),
    "pmemlog": dict(entry="verified-storage", src="verified-storage-41cab9505122", pkg="pmemlog",
                    cargs=["--no-default-features"], noop_file="pmemlog/src/lib.rs", edits=""),
    "vest-generated": dict(entry="vest-generated", src="vest-11af01ddaef7", pkg="vest_tests",
                           vargs=["--verify-module", "tls"], noop_file="vest_tests/src/lib.rs", edits=""),
    "verus-tla": dict(entry="verus-tla", src="verus-tla-84487a0ef8c0", pkg=".",
                      manifest="corpus/performance-candidates.toml", noop_file="src/lib.rs", edits=""),
    "semi-containers": dict(entry="semi-persistent", src="semi-persistent-10de512a3374", pkg="containers-verus",
                            manifest="corpus/performance-candidates.toml",
                            noop_file="containers-verus/src/lib.rs", edits=""),
    "semi-abstract-domains": dict(entry="semi-persistent", src="semi-persistent-10de512a3374",
                                  pkg="abstract-domains", manifest="corpus/performance-candidates.toml",
                                  noop_file="abstract-domains/src/lib.rs", edits=""),
    "semi-au": dict(entry="semi-persistent", src="semi-persistent-10de512a3374", pkg="au-verus",
                    manifest="corpus/performance-candidates.toml", noop_file="au-verus/src/lib.rs", edits=""),
    "vest": dict(entry="vest", src="vest-11af01ddaef7", pkg="vest_lib", noop_file="vest_lib/src/asn1/der_ord.rs",
                 edits="""\
catalog catalog vest_lib/src/primitives/base128.rs 0 0
body-early body vest_lib/src/asn1/der_ord.rs 245 0
body-late body vest_lib/src/asn1/der_ord.rs 2341 0
comment-top comment vest_lib/src/asn1/der_ord.rs 1 0
lemma-mid lemma vest_lib/src/asn1/der_ord.rs 1770 0
spec-wide rename vest_lib/src/core/spec.rs 24 0
fail fail vest_lib/src/asn1/der_ord.rs 1784 1
fix fix vest_lib/src/asn1/der_ord.rs 1784 0
"""),
    "capybarakv": dict(entry="verified-storage", src="verified-storage-41cab9505122", pkg="capybaraKV/capybarakv",
                       cargs=["--no-default-features"], noop_file="capybaraKV/capybarakv/src/kv2/rwkv_v.rs",
                       edits="""\
body-early body capybaraKV/capybarakv/src/kv2/rwkv_v.rs 68 0
body-late body capybaraKV/capybarakv/src/kv2/rwkv_v.rs 1073 0
comment-top comment capybaraKV/capybarakv/src/kv2/rwkv_v.rs 1 0
lemma-mid lemma capybaraKV/capybarakv/src/kv2/rwkv_v.rs 673 0
spec-wide rename capybaraKV/capybarakv/src/common/subrange_v.rs 31 0
fail fail capybaraKV/capybarakv/src/kv2/rwkv_v.rs 375 1
fix fix capybaraKV/capybarakv/src/kv2/rwkv_v.rs 375 0
"""),
    # source/.cargo/config.toml builds for x86_64-unknown-none (corpus
    # `requires`). fail and fix sit in tspec_e/array/sort.rs, not
    # security/mem.rs: verismo's trusted axiom_size_from_cast_bytes with
    # SpecSize for char (1) contradicts vstd's size_of::<char>() == 4, so
    # `assert(false)` verifies in any function whose context keeps both
    # facts, including all of mem.rs (#160).
    "verismo": dict(entry="verismo-main", src="verismo-6bc6dd326d8b", pkg="source/verismo",
                    rust_targets=["x86_64-unknown-none"], noop_file="source/verismo/src/security/mem.rs",
                    edits="""\
body-early body source/verismo/src/security/mem.rs 191 0
body-late body source/verismo/src/security/mem.rs 1264 0
comment-top comment source/verismo/src/security/mem.rs 1 0
lemma-mid lemma source/verismo/src/security/mem.rs 627 0
lemma-early lemma source/verismo/src/arch/rmp/db_u.rs 53 0
spec-wide rename source/verismo/src/arch/rmp/db_u.rs 53 0
fail fail source/verismo/src/tspec_e/array/sort.rs 9 1
fix fix source/verismo/src/tspec_e/array/sort.rs 9 0
upstream-body body source/verismo_tspec/src/security/sectype.rs 221 0
upstream-spec rename source/verismo_tspec/src/range_set.rs 66 0
"""),
    "ironkv": dict(entry="verified-ironkv", src="verified-ironkv-7e35ed097c40", pkg="ironsht",
                   noop_file="ironsht/src/host_impl_v.rs", edits="""\
body-early body ironsht/src/host_impl_v.rs 151 0
body-late body ironsht/src/host_impl_v.rs 1780 0
comment-top comment ironsht/src/host_impl_v.rs 1 0
lemma-mid lemma ironsht/src/host_impl_v.rs 1336 0
spec-wide rename ironsht/src/app_interface_t.rs 24 0
fail fail ironsht/src/host_impl_v.rs 639 1
fix fix ironsht/src/host_impl_v.rs 639 0
"""),
    "anvil": dict(entry="anvil", src="anvil-a597f9de7dbe", pkg=".", cargs=["--lib"],
                  vargs=["--verify-module", "vdeployment_controller"],
                  noop_file="src/controllers/vdeployment_controller/proof/liveness/resource_match.rs", edits="""\
body-early body src/controllers/vdeployment_controller/proof/liveness/resource_match.rs 23 0
body-late body src/controllers/vdeployment_controller/proof/liveness/resource_match.rs 2025 0
comment-top comment src/controllers/vdeployment_controller/proof/liveness/resource_match.rs 1 0
lemma-mid lemma src/controllers/vdeployment_controller/proof/liveness/resource_match.rs 1106 0
spec-wide rename src/controllers/vdeployment_controller/trusted/liveness_theorem.rs 161 0
fail fail src/controllers/vdeployment_controller/proof/liveness/resource_match.rs 1874 1
fix fix src/controllers/vdeployment_controller/proof/liveness/resource_match.rs 1874 0
"""),
}

MODES = ("plain", "sail", "incremental", "fork-plain", "fork-sail", "fork-shim")
PARTIAL_FLAGS = ("--verify-module", "--verify-only-module", "--verify-function")
SAIL_MODES = ("sail", "fork-sail", "incremental")

PATCHER_MAIN = r'''//! `source PACKAGE ROOT VERUS`: patches a project's Verus dependencies to the
//! pinned Verus source exactly as the conformance harness does.
//! `registry PACKAGE ROOT GIT_NAMES NAME=VERSION...`: pins them to crates.io
//! versions instead (GIT_NAMES: comma-separated crates to patch in Verus's
//! git source), printing one line per change.
use std::collections::{BTreeMap, BTreeSet};
fn main() -> std::process::ExitCode {
    let a: Vec<String> = std::env::args().skip(1).collect();
    let result = match a.as_slice() {
        [mode, package, root, verus, toolchain] if mode == "source" => {
            sail_verus::patch::patch_verus_workspace(package.as_ref(), root.as_ref(), verus.as_ref(), Some(toolchain))
                .map(|patches| patches.into_iter().map(|p| format!("patched {:?}: {}", p.manifest, p.crates.join(", "))).collect())
        }
        [mode, package, root, toolchain, git, versions @ ..] if mode == "registry" => {
            let git: BTreeSet<String> =
                git.split(',').filter(|n| !n.is_empty()).map(ToOwned::to_owned).collect();
            let versions: BTreeMap<String, String> = versions
                .iter()
                .filter_map(|kv| kv.split_once('='))
                .map(|(k, v)| (k.to_owned(), v.to_owned()))
                .collect();
            sail_verus::patch::pin_verus_workspace_to_registry(package.as_ref(), root.as_ref(), &versions, &git, Some(toolchain))
        }
        _ => return std::process::ExitCode::from(2),
    };
    match result {
        Ok(lines) => {
            for line in lines {
                println!("{line}");
            }
            std::process::ExitCode::SUCCESS
        }
        Err(e) => {
            eprintln!("{e}");
            std::process::ExitCode::FAILURE
        }
    }
}
'''


class Exit(Exception):
    """End the run with ``code`` (after cleanup)."""

    def __init__(self, code: int) -> None:
        super().__init__(code)
        self.code = code


def fail(message: str, code: int) -> NoReturn:
    print(message, file=sys.stderr, flush=True)
    raise Exit(code)


def out(text: str = "") -> None:
    """Print a line to stdout immediately (the harness interleaves children)."""
    print(text, flush=True)


def now() -> float:
    return time.time()


def status_code(code: int) -> int:
    """A shell-style exit status: 128+N for a child killed by signal N."""
    return 128 - code if code < 0 else code


def awk_number(text: str) -> float:
    """The leading number of TEXT as awk reads it (0 when there is none)."""
    match = re.match(r"\s*[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?", text)
    return float(match.group(0)) if match else 0.0


def awk_d(value: float) -> str:
    """awk's %d: truncation toward zero."""
    return str(int(math.trunc(value)))


def jq_text(value: object) -> str:
    """A JSON value as `jq -r` prints it (`tostring` for scalars)."""
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, str):
        return value
    if isinstance(value, float) and value.is_integer() and abs(value) < 1e17:
        return str(int(value))
    if isinstance(value, (int, float)):
        return json.dumps(value)
    return json.dumps(value, separators=(",", ":"))


def tsv_escape(text: str) -> str:
    """jq's @tsv escaping of one string field."""
    return text.replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n").replace("\r", "\\r")


def load_average() -> str:
    """`uptime`'s load averages, as the shell scripts printed them."""
    result = subprocess.run(["uptime"], capture_output=True, text=True, check=False)
    return re.sub(r".*load average[s]*: ", "", result.stdout.rstrip("\n").split("\n")[-1])


def cpu_name() -> str:
    try:
        for line in Path("/proc/cpuinfo").read_text(errors="replace").splitlines():
            match = re.match(r"^model name[ \t\n\r\f\v]*: (.*)", line)
            if match:
                return match.group(1)
        return ""
    except OSError:
        result = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True,
                                check=False)
        return result.stdout.strip()


def first_line(command: list[str], env: dict[str, str], stderr: bool = False) -> str:
    """The first line of COMMAND's output, or empty when it cannot run."""
    try:
        result = subprocess.run(command, env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT if stderr else subprocess.DEVNULL,
                                stdin=subprocess.DEVNULL, check=False)
    except OSError:
        return ""
    lines = result.stdout.decode(errors="replace").splitlines()
    return lines[0] if lines else ""


def verus_version(env: dict[str, str]) -> str:
    """Every `Version:` line of `verus --version`, its prefix removed."""
    try:
        result = subprocess.run(["verus", "--version"], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                stdin=subprocess.DEVNULL, check=False)
        text = result.stdout.decode(errors="replace")
    except OSError:
        text = ""
    return "\n".join(m.group(1) for m in re.finditer(r"(?m)^ *Version: (.*)$", text))


def scrubbed_environment() -> dict[str, str]:
    """The caller's environment without SAIL_* selectors (SAIL_PERF_* stay):
    inherited selectors would change what is measured."""
    return {key: value for key, value in os.environ.items()
            if not re.fullmatch(r"SAIL_[A-Z0-9_]*", key) or key.startswith("SAIL_PERF_")}


def which(name: str, env: dict[str, str]) -> str | None:
    return shutil.which(name, path=env.get("PATH", ""))


def remove(path: Path) -> None:
    """`rm -rf PATH`."""
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)


def copy_tree(source: Path, target: Path) -> None:
    """`cp -r SOURCE TARGET` (TARGET absent): symlinks kept, modes kept, fresh mtimes."""
    shutil.copytree(source, target, symlinks=True, copy_function=shutil.copy)


def copy_file(source: Path, target: Path) -> None:
    """`cp SOURCE TARGET`: an existing TARGET keeps its mode."""
    if target.exists():
        shutil.copyfile(source, target)
    else:
        shutil.copy(source, target)


# --- Source edits --------------------------------------------------------------


class EditError(Exception):
    """An edit that cannot be applied (the shell harness's perl `die`)."""


def _first_line_length(src: bytes, start: int) -> int:
    rest = src[start:]
    return len(rest.split(b"\n")[0]) if rest else 0


def body_open(src: bytes, start: int, line: str) -> int:
    """The offset of the body's `{` of the `fn` on the line at START."""
    fn = src.find(b"fn ", start)
    if fn < 0 or fn > start + _first_line_length(src, start):
        raise EditError(f"no fn at line {line}")
    par = brk = 0
    i = fn
    while i < len(src):
        c = src[i:i + 1]
        if c == b"/" and src[i:i + 2] == b"//":
            i = src.find(b"\n", i) + 1
            continue
        par += (c == b"(") - (c == b")")
        brk += (c == b"[") - (c == b"]")
        if c == b"{" and par == 0 and brk == 0:
            return i
        i += 1
    raise EditError("no body")


def body_close(src: bytes, start: int) -> int:
    """The offset of the `}` matching the `{` at START."""
    depth = 0
    i = start
    while i < len(src):
        c = src[i:i + 1]
        if c == b"/" and src[i:i + 2] == b"//":
            i = src.find(b"\n", i) + 1
            continue
        if c == b"{":
            depth += 1
        if c == b"}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    raise EditError("unbalanced")


def _line_number(line: str) -> int:
    """LINE as perl's numeric context reads it (a counter like `end` is 0)."""
    match = re.match(r"\s*[+-]?\d+", line)
    return int(match.group(0)) if match else 0


ATTRIBUTE_OR_COMMENT = re.compile(rb"^\s*(#\[|//)")


def _item_start(lines: list[bytes], number: int) -> int:
    """The offset of the line before which an item at NUMBER is inserted:
    attributes and comments directly above it stay attached to it."""
    i = number - 1
    while i > 0 and ATTRIBUTE_OR_COMMENT.match(lines[i - 1] if i - 1 < len(lines) else b""):
        i -= 1
    return sum(len(lines[k]) for k in range(max(i, 0)) if k < len(lines))


def edit_source(src: bytes, op: str, line: str) -> bytes:
    """SRC with one harness edit applied (see apply_op)."""
    lines = src.splitlines(keepends=True)
    number = _line_number(line)
    pos = sum(len(lines[k]) for k in range(max(number - 1, 0)) if k < len(lines))
    if op in ("body", "fail", "fix"):
        statement = {"body": b"assert(true);", "fail": b"assert(1 + 1 == 3);", "fix": b"assert(1 + 1 == 2);"}[op]
        o = body_open(src, pos, line)
        return src[:o + 1] + b" " + statement + src[o + 1:]
    if op == "spec":
        # Verus drops a literal `true &&`, so the conjunct is a new spec fn.
        o = body_open(src, pos, line)
        c = body_close(src, o)
        src = src[:c] + b"})" + src[c:]
        src = src[:o + 1] + b" sail_perf_true() && ({" + src[o + 1:]
        p = _item_start(lines, number)
        return src[:p] + b"pub open spec fn sail_perf_true() -> bool {\n    true\n}\n\n" + src[p:]
    if op == "rename":
        o = body_open(src, pos, line)
        c = body_close(src, o)
        fn = src.find(b"fn ", pos)
        region = src[fn:c + 1]
        match = re.match(rb"fn\s+\w+\s*(?:<[^(]*>)?\s*\(\s*(\w+)\s*:", region)
        if not match:
            raise EditError("rename: no first parameter")
        name = match.group(1)
        region, count = re.subn(rb"(?<![.\w])" + re.escape(name) + rb"(?!\w)", name + b"_renamed", region)
        if count <= 1:
            raise EditError(f"rename: {name.decode(errors='replace')} used once")
        return src[:fn] + region + src[c + 1:]
    if op == "comment":
        return src[:pos] + b"// sail-perf: an inserted comment line\n" + src[pos:]
    if op == "lemma":
        p = _item_start(lines, number)
        return (src[:p] + b"pub proof fn sail_perf_new_lemma(x: int)\n    ensures\n        x + 0 == x,\n{\n}\n\n"
                + src[p:])
    if op == "noop":
        return src + b"// sail-perf noop " + line.encode() + b"\n"
    if op == "catalog":
        count = src.count(VEST_CATALOG_FIND)
        if count != 1:
            raise EditError(f"catalog: {count} matches")
        return src.replace(VEST_CATALOG_FIND,
                           b"    assert(bytes.push(b).len() == bytes.len() + 1);\n" + VEST_CATALOG_FIND, 1)
    raise EditError(f"unknown op {op}")


# --- The harness -----------------------------------------------------------------


class Harness:
    """One `run` or `det` invocation and its state."""

    def __init__(self, command: str, project: str, count: int) -> None:
        self.cmd = command
        self.project = project
        self.count = count
        self.env = scrubbed_environment()
        self.sample_failures = 0
        self.shim: subprocess.Popen | None = None
        self.edit_cache: str | None = None

    # Configuration ----------------------------------------------------------

    def configure(self) -> None:
        env = self.env
        self.corpus = Path(env.get("SAIL_PERF_CORPUS") or str(Path.home() / ".cache/sail/corpus"))
        self.verus_src = self.corpus / "verus-7d829946231d"
        self.rust_toolchain = ""
        for text in (SAIL_ROOT / "corpus/toolchain.toml").read_text().splitlines():
            match = re.fullmatch(r'rust_toolchain = "(.*)"', text)
            if match:
                self.rust_toolchain = match.group(1)
                break
        self.vstd_mode = env.get("SAIL_PERF_VSTD") or "source"
        times = env.get("SAIL_PERF_VERUS_TIMES") or "1"
        if times not in ("0", "1"):
            fail("SAIL_PERF_VERUS_TIMES must be 0 or 1", 2)
        self.time_args = ["--time-expanded"] if times == "1" else []
        if self.vstd_mode not in ("source", "registry"):
            fail("SAIL_PERF_VSTD must be source or registry", 2)
        if env.get("SAIL_PERF_BACKGROUND_PREPARE", "unset") not in ("unset", "0", "1"):
            fail("SAIL_PERF_BACKGROUND_PREPARE must be 0 or 1", 2)

        definition = PROJECTS.get(self.project)
        if definition is None:
            fail(f"unknown project `{self.project}`; see docs/performance.md for supported projects", 2)
        self.entry = definition["entry"]
        self.src = definition["src"]
        self.pkg = definition["pkg"]
        self.cargs = list(definition.get("cargs", []))
        self.vargs = list(definition.get("vargs", []))
        self.rust_targets = list(definition.get("rust_targets", []))
        self.noop_file = definition["noop_file"]
        self.corpus_manifest = SAIL_ROOT / definition.get("manifest", "corpus/corpus.toml")
        self.project_edits = definition["edits"]

        # The incidental acceptance catalogue is opt-in; historical L40 edits
        # and explicit legacy modes retain their existing meaning.
        self.catalogue = env.get("SAIL_PERF_CATALOGUE") or ""
        if self.catalogue == "incidental":
            self.edits()
        elif self.catalogue:
            fail(f"unknown SAIL_PERF_CATALOGUE={self.catalogue}", 2)

        # Extra Verus arguments for every mode (for example "-V spinoff-all").
        self.vargs += (env.get("SAIL_PERF_VERUS_ARGS") or "").split()

        stamp = time.strftime("%Y%m%dT%H%M%S")
        self.out = Path(os.path.abspath(env.get("SAIL_PERF_OUT") or
                                        str(Path.home() / f"sail-perf/real-{self.project}-{stamp}")))
        self.out.mkdir(parents=True, exist_ok=True)
        selected = self.selected_edits()
        if selected is None:
            (self.out / "selected-edits.txt").write_text(self.partial_selection)
            raise Exit(2)
        (self.out / "selected-edits.txt").write_text(selected)

        for tool in ("sail", "sail-z3", "sail-conformance", "cargo-verus", "verus", "git"):
            if not which(tool, env):
                fail(f"{tool} is not on PATH", 1)
        if self.rust_targets:
            result = subprocess.run(["rustup", "target", "list", "--installed", "--toolchain", self.rust_toolchain],
                                    env=env, capture_output=True, text=True, check=False)
            installed = result.stdout.splitlines() if result.returncode == 0 else []
            for target in self.rust_targets:
                if target not in installed:
                    fail(f"{self.project} needs the {target} target: rustup target add --toolchain "
                         f"{self.rust_toolchain} {target}", 1)
        self.vstd_lock = ""
        if self.vstd_mode == "registry":
            self.vstd_lock = env.get("SAIL_PERF_VSTD_LOCK") or ""
            if not self.vstd_lock:
                sail = which("sail", env) or ""
                locks = glob.glob(os.path.join(os.path.dirname(sail), "..", "deps", "*", "Cargo.lock"))
                if len(locks) != 1 or not os.path.isfile(locks[0]):
                    fail("SAIL_PERF_VSTD=registry: no single shipped deps/*/Cargo.lock beside sail; "
                         "set SAIL_PERF_VSTD_LOCK", 1)
                self.vstd_lock = locks[0]
            if not os.path.isfile(self.vstd_lock):
                fail(f"SAIL_PERF_VSTD_LOCK={self.vstd_lock} does not exist", 1)
        self.fork = env.get("SAIL_PERF_FORK") or ""
        if self.fork and not os.access(os.path.join(self.fork, "cargo-verus"), os.X_OK):
            fail(f"SAIL_PERF_FORK={self.fork} has no cargo-verus", 1)
        self.fork_sail = env.get("SAIL_PERF_FORK_SAIL") or ""
        if self.fork_sail:
            if not self.fork_sail.startswith("/"):
                fail("SAIL_PERF_FORK_SAIL must be absolute", 2)
            if not os.access(self.fork_sail, os.X_OK):
                fail("SAIL_PERF_FORK_SAIL is not executable", 2)
        self.baseline = env.get("SAIL_PERF_BASELINE") or ""
        if self.baseline and not os.access(os.path.join(self.baseline, "cargo-verus"), os.X_OK):
            fail(f"SAIL_PERF_BASELINE={self.baseline} has no cargo-verus", 1)
        if self.catalogue == "incidental" and self.cmd == "run" and (not self.baseline or not self.fork):
            fail("incidental timing requires explicit SAIL_PERF_BASELINE and SAIL_PERF_FORK runtimes", 2)
        self.modes: list[str] = []
        if self.cmd == "run":
            self.modes = run_modes(env.get("SAIL_PERF_MODES") or "", self.catalogue, self.fork)
        self.partial = any(a.split("=", 1)[0] in PARTIAL_FLAGS or a == "--verify-root" for a in self.vargs)
        self.results = self.out / "results.tsv"

    def edits(self) -> str:
        """The project's edit lines (the incidental catalogue's when selected)."""
        if self.catalogue != "incidental":
            return self.project_edits
        if self.edit_cache is None:
            result = subprocess.run([sys.executable, "-I", str(HERE / "perf-incidental.py"), "list", self.project],
                                    env=self.env, stdout=subprocess.PIPE, text=True, check=False)
            if result.returncode != 0:
                raise Exit(result.returncode)
            self.edit_cache = result.stdout
        return self.edit_cache

    def selected_edits(self) -> str | None:
        """SAIL_PERF_EDITS's lines in its order; None (after a message) for an unknown edit."""
        chosen = self.env.get("SAIL_PERF_EDITS") or ""
        if chosen == "none":
            return ""
        if not chosen:
            return self.edits()
        lines = self.edits().splitlines()
        text = ""
        for name in chosen.split():
            selected = [line for line in lines if line.split()[:1] == [name]]
            if not selected:
                print(f"unknown edit {name} for {self.project}", file=sys.stderr, flush=True)
                self.partial_selection = text
                return None
            text += "".join(line + "\n" for line in selected)
        return text

    # Source preparation -------------------------------------------------------

    def fetch(self) -> None:
        if (self.corpus / self.src).is_dir() and self.verus_src.is_dir():
            return
        env = dict(self.env)
        if env.get("SAIL_PERF_STOCK_HOME"):
            env["SAIL_VERUS_HOME"] = env["SAIL_PERF_STOCK_HOME"]
        self.check(["sail-conformance", "fetch", "--corpus", str(self.corpus_manifest), "--tier", "deep",
                    "--project", self.entry], env=env, stdout=sys.stderr)

    def check(self, command: list[str], **options) -> subprocess.CompletedProcess:
        """Run COMMAND; a failure ends the harness with its status."""
        options.setdefault("env", self.env)
        sys.stdout.flush()
        result = subprocess.run(command, check=False, **options)
        if result.returncode != 0:
            raise Exit(status_code(result.returncode))
        return result

    def metadata(self, directory: Path, *extra: str, stderr=None) -> subprocess.CompletedProcess:
        env = dict(self.env, CARGO_TARGET_DIR=str(self.out / "metadata-target"))
        return subprocess.run(["cargo", "metadata", "--format-version", "1", *extra], cwd=directory, env=env,
                              stdout=subprocess.PIPE, stderr=stderr, check=False)

    def prepare_pristine(self) -> None:
        p = self.out / "pristine"
        patcher = self.out / "patcher"
        if (p / ".sail-perf-ready").is_file():
            return
        (patcher / "src").mkdir(parents=True, exist_ok=True)
        (patcher / "Cargo.toml").write_text(f"""[package]
name = "sail-perf-patcher"
version = "0.0.0"
edition = "2024"
publish = false

[dependencies]
sail-verus = {{ path = "{SAIL_ROOT}/crates/sail-verus" }}

[workspace]
""")
        (patcher / "src/main.rs").write_text(PATCHER_MAIN)
        # From the Sail checkout, so that its pinned Rust toolchain builds it.
        self.check(["cargo", "build", "--release", "-q", "--manifest-path", str(patcher / "Cargo.toml")],
                   cwd=SAIL_ROOT, env=dict(self.env, CARGO_TARGET_DIR=str(patcher / "target")))
        remove(p)
        copy_tree(self.corpus / self.src, p)
        remove(p / ".git")
        tool = str(patcher / "target/release/sail-perf-patcher")
        if self.vstd_mode == "source":
            self.check([tool, "source", str(p / self.pkg), str(p), str(self.verus_src), self.rust_toolchain])
            result = self.metadata(p / self.pkg)
            if result.returncode != 0:
                raise Exit(result.returncode)
        else:
            self.pin_registry(tool, p)
        remove(self.out / "metadata-target")
        # An optional source patch applied to the pristine copy, so every arm
        # (stock and Sail) verifies the same patched source.
        source_patch = self.env.get("SAIL_PERF_SOURCE_PATCH") or ""
        if source_patch:
            with open(source_patch, "rb") as handle:
                self.check(["patch", "-p1", "-d", str(p)], stdin=handle, stdout=sys.stderr)
            shutil.copyfile(source_patch, self.out / "source.patch")
        (p / ".sail-perf-ready").touch()

    def verus_git_crates(self, p: Path) -> str | None:
        """The Verus crates of verus-lang/verus's git source in P's resolution,
        comma-separated; None when the resolution fails."""
        with open(self.out / "metadata.err", "wb") as err:
            result = self.metadata(p / self.pkg, stderr=err)
        if result.returncode != 0:
            return None
        try:
            packages = json.loads(result.stdout)["packages"]
            names = {package["name"] for package in packages
                     if (package.get("source") or "").startswith("git+https://github.com/verus-lang/verus.git")}
        except (ValueError, KeyError, TypeError):
            return None
        return ",".join(sorted(names))

    def pin_registry(self, patcher: str, p: Path) -> None:
        """Verus crates to the shipped lock's crates.io versions."""
        listed = self.check([sys.executable, "-I", str(HERE / "perf-matrix.py"), "vstd-versions", self.vstd_lock],
                            stdout=subprocess.PIPE, text=True)
        versions = listed.stdout.splitlines()
        with open(self.out / "vstd-adjustments.txt", "w") as adjustments:
            self.check([patcher, "registry", str(p / self.pkg), str(p), self.rust_toolchain, "", *versions],
                       stdout=adjustments)
        # A git dependency's own Verus git dependencies (anvil's verus-tla, for
        # example) follow through Verus's git source. When they cannot even
        # resolve beside the registry crates (Verus's git head can pin other
        # versions of crates that declare the same `links`), patch every Verus
        # crate of the shipped lock there: a git vstd brings all of them.
        git = self.verus_git_crates(p)
        if git is None:
            git = ",".join(v.split("=", 1)[0] for v in versions)
        if git:
            with open(self.out / "vstd-adjustments.txt", "a") as adjustments:
                self.check([patcher, "registry", str(p / self.pkg), str(p), self.rust_toolchain, git, *versions],
                           stdout=adjustments)
            git = self.verus_git_crates(p)
            errors = (self.out / "metadata.err").read_text(errors="replace")
            if git is None:
                sys.stderr.write(errors)
                raise Exit(1)
            if git:
                fail(f"Verus git crates remain after pinning: {git}", 1)
            # Every added patch must be used, or each build would warn about it.
            unused = [line for line in errors.splitlines() if "was not used in the crate graph" in line.lower()]
            if unused:
                print("\n".join(unused), file=sys.stderr, flush=True)
                raise Exit(1)
        result = self.metadata(p / self.pkg, "--no-deps")
        if result.returncode != 0:
            raise Exit(result.returncode)
        root = json.loads(result.stdout)["workspace_root"]
        with open(self.out / "vstd-setup.txt", "w") as setup:
            self.check([sys.executable, "-I", str(HERE / "perf-matrix.py"), "lock-diff", self.vstd_lock,
                        os.path.join(root, "Cargo.lock")], stdout=setup)

    def fresh_copy(self, directory: Path) -> None:
        remove(directory)
        copy_tree(self.out / "pristine", directory)

    def apply_op(self, directory: Path, op: str, file: str, line: str) -> None:
        """Edit FILE (relative to DIRECTORY), starting from the pristine copy of it.

        body     `assert(true);` as the first statement of the fn at LINE
        fail     `assert(1 + 1 == 3);` there (fails)
        fix      `assert(1 + 1 == 2);` there (verifies; new query bytes)
        spec     the body of the module-level bool spec fn at LINE wrapped as
                 `sail_perf_true() && ({ ... })`, with that spec fn added before it
                 (a semantic no-op, but it can push dependent proofs over rlimit)
        rename   the first parameter of the fn at LINE renamed throughout the fn
                 (a pure refactoring; used for `spec-wide`)
        comment  a comment line inserted before LINE
        lemma    a new small lemma inserted before the item at LINE
        noop     a comment appended at the end (LINE is a counter)
        catalog  vest only: the frozen catalogue's edit (scripts/perf-loops.py)
        """
        if op == "incidental":
            with open(self.out / "source-edits.jsonl", "a") as log:
                self.check([sys.executable, "-I", str(HERE / "perf-incidental.py"), "apply", self.project, line,
                            str(self.out / "pristine"), str(directory)], stdout=log)
            return
        pristine = self.out / "pristine" / file
        target = directory / file
        copy_file(pristine, target)
        try:
            edited = edit_source(pristine.read_bytes(), op, line)
        except EditError as error:
            fail(str(error), 255)
        temporary = target.with_name(target.name + ".tmp")
        temporary.write_bytes(edited)
        os.replace(temporary, target)

    def reset_files(self, directory: Path) -> None:
        """Every edited file back to pristine."""
        files = sorted({fields[2] for fields in (line.split() for line in self.edits().splitlines())
                        if len(fields) > 2})
        for file in [*files, self.noop_file]:
            pristine = self.out / "pristine" / file
            target = directory / file
            try:
                same = target.read_bytes() == pristine.read_bytes()
            except OSError:
                same = False
            if not same:
                copy_file(pristine, target)
        if self.catalogue == "incidental":
            self.check([sys.executable, "-I", str(HERE / "perf-incidental.py"), "restore", self.project,
                        str(directory)])

    # Commands -------------------------------------------------------------------

    def verus_cmd(self, mode: str, extra: list[str]) -> tuple[list[str], dict[str, str]]:
        """The mode's command and the variables it adds."""
        sub, sail_output = "verify", []
        if self.partial:
            sub, sail_output = "focus", ["--output", "json"]
        cargo = ["cargo", "verus", sub, *self.cargs, "--", *self.vargs, *extra]
        sail_args = [*sail_output, *self.cargs, "--", *self.vargs, *extra]
        if mode == "fork-shim":
            shim = which("sail-z3", {"PATH": self.mode_path(mode)}) or ""
            return cargo, {"VERUS_Z3_PATH": shim, "SAIL_Z3_PATH": f"{self.fork}/z3"}
        if mode in ("plain", "fork-plain"):
            return cargo, {}
        if mode == "sail":
            if self.baseline:
                return ["sail", "verify", *sail_args], {"SAIL_CARGO_VERUS": f"{self.baseline}/cargo-verus"}
            return ["sail", "verify", *sail_args], {}
        if mode == "fork-sail":
            if self.fork_sail:
                return [self.fork_sail, "verify", *sail_args], {}
            # Sail never searches PATH for Verus (ADR 0043). This arm explicitly
            # selects a development build; an installed CLI comparison above does not.
            return ["sail", "verify", *sail_args], {"SAIL_CARGO_VERUS": f"{self.fork}/cargo-verus"}
        if mode == "incremental":
            return ["sail", "verify", "--incremental", *sail_args], {}
        fail(f"unknown performance mode: {mode}", 2)

    def mode_path(self, mode: str) -> str:
        path = self.env.get("PATH", "")
        if mode == "fork-sail" and self.fork_sail:
            return path
        return f"{self.fork}:{path}" if mode.startswith("fork-") else path

    def stats(self, status_file: Path | None) -> list[str]:
        """The daemon's hello, get, hit and put counters for SAIL_CACHE_DIR, or zeros."""
        try:
            result = subprocess.run(["sail", "status", "--json"], env=self.env, stdout=subprocess.PIPE,
                                    stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, check=False)
            text = result.stdout
        except OSError:
            text = b""
        if status_file is not None:
            status_file.write_bytes(text)
        try:
            document = json.loads(text)
            if document.get("running") not in (None, False):
                stats = document.get("stats")
                return [jq_text(None if stats is None else stats.get(key))
                        for key in ("hellos", "gets", "hits", "puts")]
        except (ValueError, AttributeError, TypeError):
            pass
        return ["0", "0", "0", "0"]

    def times_of(self, log: Path, mode: str) -> list[str]:
        """Verus's --time output, summed over every crate verified in the run:
        total rust vir verify-crate (wall ms), verify and smt-run (ms summed
        over threads)."""
        if self.time_args == [] or (self.partial and mode in SAIL_MODES):
            # The public Sail JSON report does not contain Verus's times-ms.
            # Retain raw output, and make absent stage measurements explicit.
            return ["NA"] * 6
        sums = [0.0] * 6
        prefixes = (("total-time:", 1), ("    rust-time:", 1), ("        vir-time:", 1),
                    ("        verify-crate-time:", 1), ("    total verify-time:", 2),
                    ("            total smt-run:", 2))
        for text in log.read_bytes().decode(errors="surrogateescape").split("\n"):
            for index, (prefix, field) in enumerate(prefixes):
                if text.startswith(prefix):
                    fields = text.split()
                    sums[index] += awk_number(fields[field]) if len(fields) > field else 0
        return [awk_d(value) for value in sums]

    def perf_mem(self, *args: str, env: dict[str, str] | None = None) -> None:
        sys.stdout.flush()
        self.check(["python3", "-I", str(HERE / "perf-mem.py"), *args], env=env or self.env)

    # Measurement ------------------------------------------------------------------

    def run_one(self, round_: int, mode: str, directory: Path, phase: str, run_env: dict[str, str] | None = None) -> None:
        """One measured command; appends its results.tsv row."""
        r = self.out / f"r{round_}"
        memory_file = r / f"{mode}.{phase}.memory.json"
        memory_state = r / f"{mode}.daemons.json"
        memory_ready = r / f"{mode}.{phase}.ready"
        memory_go = r / f"{mode}.{phase}.go"
        daemon_status = r / f"{mode}.daemon-status.json"
        log = r / f"{mode}.{phase}.log"
        prov = r / "prov" / f"{mode}.{phase}"
        # Sail keys unchanged-call replay on every SAIL_* variable, so each run
        # of an arm sees the same provenance directory; its files move to the
        # phase's own directory afterwards.
        live = r / "prov" / f"{mode}.live"
        prov.mkdir(parents=True, exist_ok=True)
        live.mkdir(parents=True, exist_ok=True)
        diag = r / f"{mode}.diagnostics"
        diagnostics = self.env.get("SAIL_PERF_DIAG", "0") == "1"
        if diagnostics:
            diag.mkdir(parents=True, exist_ok=True)
            with open(diag / "noop.trace", "a") as trace:
                trace.write(f"\nphase: {phase}\n")
        s0 = self.stats(daemon_status)
        # Quietness: settle, then record the 1-minute load average (which still
        # carries the previous run's own work) and the processes running right now.
        time.sleep(float(self.env.get("SAIL_PERF_SETTLE") or "5"))
        try:
            fields = Path("/proc/loadavg").read_text().split()
            load1 = f"{fields[0]}/{awk_d(awk_number(fields[3].split('/')[0]) - 1)}"
        except OSError:
            load1 = load_average().split(",")[0]
        os.mkfifo(memory_go)

        child = dict(self.env)
        if self.env.get("SAIL_PERF_VERUS_BUILD"):
            child["SAIL_VERUS_BUILD"] = self.env["SAIL_PERF_VERUS_BUILD"]
        child.update(run_env or {})
        if "SAIL_PERF_BACKGROUND_PREPARE" in self.env:
            child["SAIL_BACKGROUND_PREPARE"] = self.env["SAIL_PERF_BACKGROUND_PREPARE"]
        child.update(diagnostic_environment(mode, str(diag), self.env.get("SAIL_PERF_DIAG", "0")))
        child["PATH"] = self.mode_path(mode)
        child["SAIL_PROVENANCE_DIR"] = str(live)
        command, added = self.verus_cmd(mode, self.time_args)
        child.update(added)
        child.pop("SAIL_PERF_MEMORY", None)
        cwd = directory / self.pkg
        child["PWD"] = str(cwd)
        options = ["--ready", str(memory_ready), "--go", str(memory_go)]
        if self.env.get("SAIL_PERF_MEMORY", "1") == "0":
            options.append("--no-sample")
        sampler = ["python3", "-I", str(HERE / "perf-mem.py"), "--output", str(memory_file), "--state",
                   str(memory_state), "--status", str(daemon_status), *options, "--", *command]
        code = 0
        with open(log, "wb") as output:
            try:
                process: subprocess.Popen | None = subprocess.Popen(
                    sampler, cwd=cwd, env=child, stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT)
            except OSError as error:
                output.write(f"{error}\n".encode())
                process = None
        # Bound sampler setup, retaining a failed sample if it cannot become ready.
        for _ in range(3000):
            if memory_ready.is_file() or process is None or process.poll() is not None:
                break
            time.sleep(0.01)
        t0 = now()
        if memory_ready.is_file():
            with open(memory_go, "w") as gate:
                gate.write("go\n")
        else:
            if process is not None and process.poll() is None:
                process.terminate()
            with open(log, "a") as output:
                output.write("sampler did not become ready; command was not started\n")
            code = 2
        returned = process.wait() if process is not None else 1
        if returned != 0:
            code = status_code(returned)
        for entry in sorted(live.iterdir()):
            os.replace(entry, prov / entry.name)
        t1 = now()
        timing_refused = False
        command_seconds = valid_wall_seconds(memory_file)
        if command_seconds is None:
            with open(log, "a") as output:
                output.write("sampler did not retain a valid command wall time; sample refused\n")
            if code == 0:
                code = 2
            timing_refused = True
            # Retain the enclosing interval only for this failed sample's diagnosis.
            command_seconds = f"{t1 - t0:.3f}"
        memory_ready.unlink(missing_ok=True)
        memory_go.unlink(missing_ok=True)
        s1 = self.stats(daemon_status)
        if self.env.get("SAIL_PERF_MEMORY", "1") != "0":
            # Status now knows even a daemon that detached before its first sample.
            # Completion sampling stays outside the measured wall interval.
            self.perf_mem("--snapshot", "--output", str(memory_file), "--state", str(memory_state),
                          "--status", str(daemon_status))
        sessions = sum(1 for path in prov.rglob("*") if fnmatch.fnmatch(path.name, "*.json"))
        # One JSON object per file, without a trailing newline.
        joined = b""
        for path in sorted(glob.glob(str(prov / "*.json"))):
            try:
                joined += Path(path).read_bytes()
            except OSError:
                pass
        started = joined.count(b'"solver_started":true')
        served = sum(int(m.group(1) or b"0") for m in re.finditer(rb'"replies_served":([0-9]*)', joined))
        delta = [awk_d(awk_number(after) - awk_number(before)) for before, after in zip(s0, s1)]
        memory = ["NA", "NA", "NA"]
        if memory_file.is_file() and memory_file.stat().st_size > 0:
            document = json.loads(memory_file.read_text())
            memory = ["NA" if document.get(key) is None else tsv_escape(jq_text(document.get(key)))
                      for key in ("tree_peak_kb", "largest_kb", "daemon_peak_kb")]
        row = [str(round_), mode, phase, command_seconds, str(code), str(sessions), str(started), str(served),
               *delta, *self.times_of(log, mode), load1, *memory]
        with open(self.results, "a") as results:
            results.write("\t".join(row) + "\n")
        out(f"  r{round_} {mode:<11} {phase:<14} {float(command_seconds):8.2f} s exit {code}  load {load1}  "
            f"sessions {sessions} (solver {started})  daemon {chr(9).join(delta)}")
        # Every incidental edit must verify, including cold/unchanged controls.
        # Retain a failed sample and finish the table, then refuse acceptance.
        if timing_refused or (self.catalogue == "incidental" and code != 0):
            self.sample_failures += 1

    def cleanup_shim(self) -> None:
        if self.shim is not None:
            if self.shim.poll() is None:
                self.shim.terminate()
            self.shim.wait()
            self.shim = None

    def run_mode(self, round_: int, mode: str) -> None:
        r = self.out / f"r{round_}"
        directory = r / f"{mode}-proj"
        cache = r / f"c-{mode}"
        remove(cache)
        cache.mkdir(parents=True)
        self.fresh_copy(directory)
        self.reset_files(directory)
        self.env["SAIL_CACHE_DIR"] = str(cache)
        if mode == "fork-shim":
            if not self.fork or not os.access(os.path.join(self.fork, "z3"), os.X_OK):
                fail("fork-shim requires SAIL_PERF_FORK with z3", 2)
            self.env["SAIL_DAEMON_SOCKET"] = str(cache / "d.sock")
            with open(r / f"{mode}.daemon.log", "wb") as daemon_log:
                self.shim = subprocess.Popen(["sail", "serve", "--socket", self.env["SAIL_DAEMON_SOCKET"]],
                                             env=self.env, stdin=subprocess.DEVNULL, stdout=daemon_log,
                                             stderr=subprocess.STDOUT)
            ready = False
            for _ in range(100):
                if daemon_running(self.env):
                    ready = True
                    break
                if self.shim.poll() is not None:
                    break
                time.sleep(0.05)
            if not ready:
                fail(f"fork-shim daemon did not start; see {r}/{mode}.daemon.log", 2)
        self.run_one(round_, mode, directory, "cold")
        unchanged = int(self.env.get("SAIL_PERF_UNCHANGED") or "0")
        for i in range(1, unchanged + 1):
            self.run_one(round_, mode, directory, "unchanged" + ("" if i == 1 else str(i)))
        noreplay = self.env.get("SAIL_PERF_NOREPLAY") or "0"
        if not noreplay.isdigit() or not noreplay.isascii():
            fail("SAIL_PERF_NOREPLAY must be a nonnegative integer", 2)
        for i in range(1, int(noreplay, 10) + 1):
            self.run_one(round_, mode, directory, "unchanged-noreplay" + ("" if i == 1 else str(i)),
                         {"SAIL_MANAGED_NOOP": "0"})
        if mode in SAIL_MODES:
            with open(r / f"{mode}.vstd-proof.txt", "w") as note:
                subprocess.run([sys.executable, "-I", str(HERE / "perf-matrix.py"), "vstd-proof", str(cache),
                                str(r / f"{mode}.cold.log")], env=self.env, stdout=note, check=False)
        noops = int(self.env.get("SAIL_PERF_NOOPS") or "3")
        for i in range(1, noops + 1):
            self.apply_op(directory, "noop", self.noop_file, str(i))
            self.run_one(round_, mode, directory, f"noop{i}")
        revert = self.env.get("SAIL_PERF_REVERT") or "0"
        for text in (self.out / "selected-edits.txt").read_text().splitlines():
            fields = text.split()
            if not fields:
                continue
            name, op, file, line = (fields + ["", "", "", ""])[:4]
            self.reset_files(directory)
            self.apply_op(directory, op, file, line)
            self.run_one(round_, mode, directory, name)
            if revert == "1" or name in revert.split():
                self.reset_files(directory)
                self.run_one(round_, mode, directory, f"{name}-revert")
        self.reset_files(directory)
        if noops > 0:
            self.apply_op(directory, "noop", self.noop_file, "end")
            self.run_one(round_, mode, directory, "noopend")
            self.reset_files(directory)
        if self.env.get("SAIL_PERF_DIAG", "0") == "1":
            diag = r / f"{mode}.diagnostics"
            (diag / "results").mkdir(parents=True, exist_ok=True)
            (diag / "retention-costs").mkdir(parents=True, exist_ok=True)
            for result in (cache / "projects").rglob("result.json") if (cache / "projects").is_dir() else []:
                if result.is_file() and fnmatch.fnmatch(str(result), "*/runs/*/result.json"):
                    shutil.copyfile(result, diag / "results" / f"{result.parent.name}.json")
            for source in cache.glob("projects/**/retention-costs/*.json"):
                target = diag / "retention-costs" / source.relative_to(cache)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)
        # Capture the daemon's lifetime Linux HWM before either stop path; it is
        # not the sampled simultaneous tree peak and is reported separately.
        if self.env.get("SAIL_PERF_MEMORY", "1") != "0":
            daemon_status = r / f"{mode}.daemon-status.json"
            self.stats(daemon_status)
            self.perf_mem("--snapshot", "--state", str(r / f"{mode}.daemons.json"), "--status", str(daemon_status),
                          "--output", str(r / f"{mode}.daemon-memory.json"))
        if mode == "fork-shim":
            self.cleanup_shim()
            del self.env["SAIL_DAEMON_SOCKET"]
        else:
            self.check(["python3", str(HERE / "sail-stop-daemon.py")])
        time.sleep(1)
        del self.env["SAIL_CACHE_DIR"]
        # Timings, solver statistics and the shipped-proof note are already saved.
        # This arm is finished: keep its logs, discard its source/build/cache work.
        remove(directory)
        remove(cache)

    def header(self) -> str:
        env = self.env
        lines = [f"project: {self.project} ({self.src}, package {self.pkg}, cargo args: "
                 f"{' '.join(self.cargs) or 'none'}, verus args: {' '.join(self.vargs) or 'none'})",
                 f"machine: {env.get('SAIL_PERF_MACHINE') or 'unspecified'}; {platform.system()} "
                 f"{platform.machine()}; {cpu_name()}; {os.sysconf("SC_NPROCESSORS_ONLN")} cores",
                 f"sail: {first_line(['sail', '--version'], env)} at {which('sail', env) or ''}"]
        if self.fork_sail:
            lines.append(f"fork-sail CLI (normal runtime selection): {first_line([self.fork_sail, '--version'], env)} "
                         f"at {self.fork_sail}")
        lines.append(f"verus: {verus_version(env)}")
        lines.append(f"vstd: {self.vstd_mode}" + (f" (shipped lock {self.vstd_lock})" if self.vstd_lock else ""))
        lines.append(f"background preparation: {env.get('SAIL_PERF_BACKGROUND_PREPARE', 'product default')}")
        lines.append("wall clock: command spawn through child exit; sampler setup and teardown excluded")
        for name, prefix in (("vstd-adjustments.txt", "  adjusted: "), ("vstd-setup.txt", "  ")):
            path = self.out / name
            if path.is_file() and path.stat().st_size > 0:
                lines += [prefix + text for text in path.read_text().splitlines()]
        if self.rust_targets:
            lines.append(f"rust targets: {' '.join(self.rust_targets)} on {self.rust_toolchain} (changes the "
                         "toolchain identity: the shipped vstd proof cannot apply)")
        if self.fork:
            try:
                version = Path(self.fork, "version.txt").read_text().splitlines()[0].lstrip(" ")
            except (OSError, IndexError):
                version = ""
            lines.append(f"fork: {version} at {self.fork}")
        if self.catalogue == "incidental":
            with open(self.out / "catalogue-manifest.json", "w") as manifest:
                self.check([sys.executable, "-I", str(HERE / "perf-incidental.py"), "check", str(self.corpus)],
                           stdout=manifest)
            lines.append("acceptance identities: " + json.dumps(self.identities()))
        lines.append(f"load average at start: {load_average()}")
        return "\n".join(lines) + "\n"

    def identities(self) -> dict[str, str]:
        files = [SAIL_ROOT / "corpus/incidental-edits.json"]
        files += [Path(p) for n in ("sail", "sail-z3", "cargo-verus", "verus") if (p := which(n, self.env))]
        if self.fork_sail:
            files.append(Path(self.fork_sail))
        for directory in (self.baseline, self.fork):
            if directory:
                files += [Path(directory) / n for n in ("cargo-verus", "verus", "z3", "version.txt")]
        return {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in files if p.is_file()}

    def tee(self, text: str, path: Path, append: bool = False) -> None:
        sys.stdout.write(text)
        sys.stdout.flush()
        with open(path, "a" if append else "w") as handle:
            handle.write(text)

    def report(self, *args: str) -> str:
        sys.stdout.flush()
        result = subprocess.run([sys.executable, "-I", str(HERE / "perf-real-report.py"), *args], env=self.env,
                                stdout=subprocess.PIPE, text=True, check=False)
        return result.stdout

    # Commands ------------------------------------------------------------------------

    def det(self) -> int:
        """Plain runs with SMT logs, compared file by file with the first. With
        SAIL_PERF_FORK set, the fork's Verus runs them."""
        d = self.out / "det"
        d.mkdir(parents=True, exist_ok=True)
        if self.catalogue == "incidental" and (d / "results.tsv").exists():
            fail("incidental SMT capture needs a fresh output directory", 2)
        (d / "results.tsv").write_text("")
        if self.fork:
            self.env["PATH"] = f"{self.fork}:{self.env.get('PATH', '')}"
        self.tee(self.header() + f"det: {self.count} unchanged reruns, then each edit; verus: "
                 f"{which('cargo-verus', self.env) or ''}\n", d / "header.txt")
        directory = d / "proj"
        self.fresh_copy(directory)
        cold_code = self.plain(directory, [], d / "cold.log")
        with open(d / "results.tsv", "a") as results:
            results.write(f"cold\t{cold_code}\t-\n")
        if self.catalogue == "incidental" and cold_code != 0:
            self.sample_failures += 1

        def logrun(name: str) -> None:
            smt = d / f"smt-{name}"
            remove(smt)
            smt.mkdir(parents=True)
            code = self.plain(directory, ["--log", "smt", "--log-dir", str(smt)], d / f"{name}.log")
            files = sum(1 for path in smt.rglob("*") if path.is_file() and not path.is_symlink())
            out(f"  det {name}: exit {code}, {files} SMT files")
            with open(d / "results.tsv", "a") as results:
                results.write(f"{name}\t{code}\t{files}\n")
            if self.catalogue == "incidental" and (code != 0 or files == 0):
                self.sample_failures += 1

        for i in range(1, self.count + 1):
            self.apply_op(directory, "noop", self.noop_file, str(i))
            logrun(f"rerun{i}")
        for text in (self.out / "selected-edits.txt").read_text().splitlines():
            fields = text.split()
            if not fields:
                continue
            name, op, file, line = (fields + ["", "", "", ""])[:4]
            self.reset_files(directory)
            self.apply_op(directory, "noop", self.noop_file, f"e{name}")
            self.apply_op(directory, op, file, line)
            logrun(name)
        self.tee(self.report("--det", str(d)), d / "table.md")
        self.reset_files(directory)
        remove(directory)
        if self.sample_failures:
            fail("incidental SMT capture failed; not acceptance evidence", 1)
        return 0

    def plain(self, directory: Path, extra: list[str], log: Path) -> int:
        """An unmeasured plain run in DIRECTORY's package; its exit status."""
        command, added = self.verus_cmd("plain", extra)
        cwd = directory / self.pkg
        env = dict(self.env, **added, PWD=str(cwd))
        sys.stdout.flush()
        with open(log, "wb") as output:
            try:
                return status_code(subprocess.run(command, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                                                  stdout=output, stderr=subprocess.STDOUT, check=False).returncode)
            except OSError as error:
                output.write(f"{error}\n".encode())
                return 127

    def run(self) -> int:
        self.results.write_text("")
        self.tee(self.header(), self.out / "header.txt")
        names = "".join(text.split()[0] + " " for text in
                        (self.out / "selected-edits.txt").read_text().splitlines() if text.split())
        self.tee(f"modes: {' '.join(self.modes)}; rounds: {self.count}; edits: {names}\n",
                 self.out / "header.txt", append=True)
        for round_ in range(1, self.count + 1):
            (self.out / f"r{round_}").mkdir(parents=True, exist_ok=True)
            n = len(self.modes)
            for i in range(n):
                self.run_mode(round_, self.modes[(round_ - 1 + i) % n])
        self.tee(f"load average at end: {load_average()}\n", self.out / "header.txt", append=True)
        self.tee(self.report(str(self.out)), self.out / "table.md")
        if self.sample_failures:
            fail(f"{self.sample_failures} benchmark samples failed; not an acceptance result", 1)
        return 0

    def main(self) -> int:
        self.configure()
        self.fetch()
        self.prepare_pristine()
        # Resource validation belongs outside every timed command. An observed
        # busy headless Mac cannot qualify a native comparison merely by being
        # dedicated.
        if platform.system() == "Darwin":
            # Let project preparation drain before the unchanged fresh CPU preflight.
            time.sleep(float(self.env.get("SAIL_PERF_SETTLE") or "5"))
            self.check([sys.executable, "-I", str(HERE / "perf-mac-quiet.py"), "--wait-seconds", "120",
                        "--output", str(self.out / "host-quiet.json")])
        return self.det() if self.cmd == "det" else self.run()


def run_modes(explicit: str, catalogue: str, fork: str) -> list[str]:
    """SAIL_PERF_MODES, or the default arms; refuses unknown or unusable modes."""
    default = "plain sail fork-sail" if catalogue == "incidental" else "plain sail"
    modes = (explicit or default).split()
    for mode in modes:
        if mode not in MODES:
            fail(f"unknown performance mode: {mode}", 2)
        if mode.startswith("fork-") and not fork:
            fail(f"{mode} requires SAIL_PERF_FORK", 2)
    return modes


def diagnostic_environment(mode: str, directory: str, flag: str) -> dict[str, str]:
    """The opt-in diagnostic variables for a Sail arm (one constant path per arm)."""
    if mode in SAIL_MODES and flag == "1":
        return {"SAIL_EXPLAIN": "1", "SAIL_JOB_EVENTS": f"{directory}/events.jsonl",
                "SAIL_MANAGED_NOOP_TRACE": f"{directory}/noop.trace", "SAIL_SHIPPED_TRACE": f"{directory}/shipped"}
    return {}


def valid_wall_seconds(path: Path) -> str | None:
    """The sampler's command wall time as recorded, or None when absent or invalid."""
    try:
        text = path.read_text()
        document = json.loads(text)
        value = document["wall_seconds"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value < 1e9:
        return None
    return jq_text(value)


def daemon_running(env: dict[str, str]) -> bool:
    try:
        result = subprocess.run(["sail", "status", "--json"], env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, check=False)
        return json.loads(result.stdout).get("running") not in (None, False)
    except (OSError, ValueError, AttributeError):
        return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="scripts/perf-real.py", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter, add_help=True)
    parser.add_argument("command", nargs="?", help="run, det or report")
    parser.add_argument("target", nargs="?", help="PROJECT (run, det) or OUT_DIR (report)")
    parser.add_argument("count", nargs="?", default="3", help="ROUNDS (run) or RUNS (det); default 3")
    args = parser.parse_args(argv)
    if args.command not in ("run", "det", "report"):
        sys.stdout.write(__doc__)
        return 2
    if args.command == "report":
        if not args.target:
            print("OUT_DIR is required", file=sys.stderr)
            return 2
        return subprocess.run([sys.executable, "-I", str(HERE / "perf-real-report.py"), args.target],
                              check=False).returncode
    count = args.count
    if not count or not count.isascii() or not count.isdigit():
        print("count must be a number", file=sys.stderr)
        return 2
    if int(count) <= 0:
        print("count must be positive", file=sys.stderr)
        return 2
    harness = Harness(args.command, args.target or "", int(count))
    try:
        return harness.main()
    except Exit as stop:
        return stop.code
    finally:
        harness.cleanup_shim()


if __name__ == "__main__":
    signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    sys.exit(main())
