#!/usr/bin/env python3
"""Stand-in tools for the offline perf harness tests (test-perf-real.py,
test-perf-loops.py, test-perf-agents.py).

Installed under several names (sail, sail-z3, cargo, cargo-verus, verus,
sail-conformance); the name it runs as selects the behaviour. Every call is
appended to $PERF_FAKE_LOG as one JSON line: the tool, its arguments, its
working directory, the SAIL_*/VERUS_*/CARGO_TARGET_DIR variables, the PATH,
which cargo-verus PATH resolves, and a digest of the project's sources, so a
test can compare what two implementations of a harness actually ran.

A verification fails (exit 1, with a diagnostic) when any source under the
project contains `1 + 1 == 3`, `r > a && r >= b` or `pow(128, exp) * 128 + 1`,
which are the harnesses' failing edits. `--time-expanded` prints a fixed
Verus time breakdown. `sail verify` and shimmed runs (VERUS_Z3_PATH set) count
daemon traffic in the cache and write a provenance session file. Deterministic:
no clocks, pids or random values reach the output.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import shutil
import signal
import sys
import time
from pathlib import Path

FAILING = (b"1 + 1 == 3", b"r > a && r >= b", b"pow(128, exp) * 128 + 1")
TIMES = """total-time: 120 ms
    rust-time: 30 ms
        vir-time: 7 ms
        verify-crate-time: 50 ms
    total verify-time: 60 ms
            total smt-run: 40 ms
"""


def project_root(start: Path) -> Path:
    """The outermost directory holding a Cargo.toml, at or above START, below the test root."""
    root = Path(os.environ.get("PERF_FAKE_ROOT", "/"))
    found = start
    for directory in [start, *start.parents]:
        if directory == root or root not in directory.parents:
            break
        if (directory / "Cargo.toml").exists():
            found = directory
    return found


def sources(start: Path) -> tuple[str, bytes]:
    root = project_root(start)
    digest = hashlib.sha256()
    text = b""
    for path in sorted(root.rglob("*.rs")):
        if "target" in path.relative_to(root).parts:
            continue
        data = path.read_bytes()
        digest.update(str(path.relative_to(root)).encode() + b"\0" + data + b"\0")
        text += data
    return digest.hexdigest()[:16], text


def log(tool: str, args: list[str]) -> None:
    keep = {k: v for k, v in os.environ.items()
            if (k.startswith(("SAIL_", "VERUS_")) and not k.startswith("SAIL_PERF_"))
            or k in ("CARGO_TARGET_DIR", "RUSTUP_TOOLCHAIN", "SAIL_PERF_MEMORY")}
    record = {"tool": tool, "args": args, "cwd": os.getcwd(), "env": dict(sorted(keep.items())),
              "path": os.environ.get("PATH", "").split(os.pathsep)[:3],
              "cargo_verus": shutil.which("cargo-verus"), "sources": sources(Path.cwd())[0]}
    with open(os.environ["PERF_FAKE_LOG"], "a") as handle:
        handle.write(json.dumps(record) + "\n")


def cache() -> Path | None:
    value = os.environ.get("SAIL_CACHE_DIR")
    return Path(value) if value else None


def counters() -> dict[str, int]:
    c = cache()
    if c is None or not (c / "fake-stats.json").exists():
        return {"hellos": 0, "gets": 0, "hits": 0, "puts": 0}
    return json.loads((c / "fake-stats.json").read_text())


def daemon_traffic() -> None:
    """One session's daemon traffic and provenance."""
    c = cache()
    if c is not None and c.is_dir():
        with open(c / "fake-stats.lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            stats = counters()
            for key, step in (("hellos", 1), ("gets", 3), ("hits", 2), ("puts", 1)):
                stats[key] += step
            (c / "fake-stats.tmp").write_text(json.dumps(stats))
            os.replace(c / "fake-stats.tmp", c / "fake-stats.json")
            (c / "fake-running").write_text("")
    provenance = os.environ.get("SAIL_PROVENANCE_DIR")
    if provenance:
        number = sum(counters().values()) if c else 0
        Path(provenance, f"session-{number}.json").write_text('{"solver_started":true,"replies_served":3}')


def verify(tool: str, args: list[str]) -> int:
    _, text = sources(Path.cwd())
    failed = any(marker in text for marker in FAILING)
    if tool == "sail" or os.environ.get("VERUS_Z3_PATH"):
        daemon_traffic()
    if "--log-dir" in args:
        smt = Path(args[args.index("--log-dir") + 1])
        smt.mkdir(parents=True, exist_ok=True)
        for name in ("root.smt2", "lib.smt2"):
            (smt / name).write_text(f"(check-sat)\n; {hashlib.sha256(text).hexdigest()[:8]} {name}\n")
    if "--output" in args and args[args.index("--output") + 1] == "json":
        print(json.dumps({"status": "failed" if failed else "verified"}))
    else:
        print("error: postcondition not satisfied" if failed else "verification results:: 4 verified, 0 errors")
    if "--time-expanded" in args:
        sys.stdout.write(TIMES)
    return 1 if failed else 0


def status() -> int:
    c = cache()
    running = c is not None and (c / "fake-running").exists()
    document = {"running": running, "socket": str(c / "d.sock") if c else ""}
    if running:
        document["stats"] = counters()
    print(json.dumps(document))
    return 0


def serve() -> int:
    c = cache()
    if c is not None:
        (c / "fake-running").write_text("")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    while True:
        time.sleep(0.05)


def cargo(args: list[str]) -> int:
    if args[:1] == ["verus"]:
        return verify("cargo-verus", args[1:])
    if args[:1] == ["build"]:
        manifest = Path(args[args.index("--manifest-path") + 1])
        target = Path(os.environ.get("CARGO_TARGET_DIR", manifest.parent / "target"))
        tool = target / "release/sail-perf-patcher"
        tool.parent.mkdir(parents=True, exist_ok=True)
        tool.write_text(f"#!{sys.executable}\nimport sys\n"
                        "if sys.argv[1] == 'source':\n    print('patched \"Cargo.toml\": vstd, verus_builtin')\n"
                        "else:\n    print('pinned vstd to ' + ' '.join(sys.argv[5:]))\n")
        tool.chmod(0o755)
        return 0
    if args[:1] == ["metadata"]:
        print(json.dumps({"packages": [{"name": "vstd", "source": "registry+https://github.com/rust-lang/crates.io-index"}],
                          "workspace_root": os.getcwd()}))
        return 0
    if args[:2] == ["verus", "new"] or args[:1] == ["new"]:
        return 0
    return 0


def main() -> int:
    tool = Path(sys.argv[0]).name
    args = sys.argv[1:]
    log(tool, args)
    if tool == "cargo":
        if args[:2] == ["verus", "new"]:
            return new_project(args[2:])
        return cargo(args)
    if tool == "cargo-verus":
        return verify(tool, args)
    if tool == "verus":
        print("Verus\n  Version: 0.2026.10.18.fake\n  Platform: test")
        return 0
    if tool == "sail":
        if args[:1] == ["--version"]:
            print("sail 0.0.0-fake (test)")
            return 0
        if args[:2] == ["status", "--json"]:
            return status()
        if args[:1] == ["serve"]:
            return serve()
        if args[:1] == ["verify"]:
            if "--background" in args:
                return background(args)
            return verify("sail", args)
        if args[:2] == ["jobs", "logs"]:
            print(Path(cache() / "jobs" / args[2]).read_text() if cache() else "", end="")
            return 0
        if args[:2] == ["jobs", "status"]:
            text = (cache() / "jobs" / (args[2] + ".status")).read_text() if cache() else ""
            print(text, end="")
            return 0
        if args[:1] == ["mcp"]:
            return mcp()
        return 0
    return 0


def new_project(args: list[str]) -> int:
    name = [a for a in args if not a.startswith("-")][0]
    root = Path(name)
    (root / "src").mkdir(parents=True)
    (root / "Cargo.toml").write_text(f'[package]\nname = "{name}"\nversion = "0.1.0"\nedition = "2021"\n')
    (root / "src/lib.rs").write_text("use vstd::prelude::*;\n\nverus! {\n\npub fn f() {}\n\n} // verus!\n")
    return 0


def background(args: list[str]) -> int:
    """`sail verify --background`: run now, keep the result for `jobs logs`/`status`."""
    c = cache()
    jobs = c / "jobs"
    jobs.mkdir(parents=True, exist_ok=True)
    copy = Path.cwd().name
    job = f"{copy}-{len(list(jobs.glob(copy + '-*.status'))) + 1}"
    import contextlib
    import io
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = verify("sail", [a for a in args if a != "--background"])
    (jobs / job).write_text(buffer.getvalue())
    (jobs / (job + ".status")).write_text(f"job {job}: {'Completed' if code == 0 else 'Failed'}\n")
    print(json.dumps({"id": job, "state": "queued"}, separators=(",", ":")))
    return 0


def mcp() -> int:
    for line in sys.stdin:
        message = json.loads(line)
        if "id" not in message:
            continue
        if message["method"] == "initialize":
            result = {"protocolVersion": "2025-11-25", "capabilities": {}}
        else:
            directory = Path(message["params"]["arguments"]["project_dir"])
            os.chdir(directory)
            log("sail-mcp-verify", [json.dumps(message["params"]["arguments"], sort_keys=True)])
            _, text = sources(directory)
            failed = any(marker in text for marker in FAILING)
            daemon_traffic()
            result = {"content": [{"type": "text", "text": "verified"}], "isError": failed}
        print(json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": result}, separators=(",", ":")),
              flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
