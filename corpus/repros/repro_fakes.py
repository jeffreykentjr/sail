#!/usr/bin/env python3
"""Offline stand-ins for verus, cargo-verus, sail and z3, for test-repro-ports.py.

`python3 corpus/repros/repro_fakes.py install DIR` writes one executable per
tool into DIR. Each call appends a JSON line (tool, arguments, working
directory and the environment variables named in FAKE_LOG_ENV) to FAKE_LOG,
and behaves just enough like the real tool for the corpus repro scripts: it
writes the logs, transcripts, dep-info and JSON those scripts read. FAKE_MODE
selects a variant (a differing log, a failing run); FAKE_STATE is a directory
of per-tool call counters, so repeated runs can differ.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

TOOLS = ("verus", "cargo-verus", "sail", "z3")


def mode() -> str:
    return os.environ.get("FAKE_MODE", "")


def count(tool: str) -> int:
    """Return how many earlier calls this tool has had, and count this one."""
    state = Path(os.environ["FAKE_STATE"])
    state.mkdir(parents=True, exist_ok=True)
    counter = state / tool
    n = int(counter.read_text()) if counter.exists() else 0
    counter.write_text(str(n + 1))
    return n


def log(tool: str, args: list[str], **extra: object) -> None:
    names = [n for n in os.environ.get("FAKE_LOG_ENV", "").split(",") if n]
    record: dict[str, object] = {"tool": tool, "args": args, "cwd": os.getcwd(),
                                 "env": {n: os.environ[n] for n in names if n in os.environ}}
    record.update(extra)
    with open(os.environ["FAKE_LOG"], "a") as out:
        out.write(json.dumps(record, sort_keys=True) + "\n")


def option(args: list[str], name: str) -> str | None:
    return args[args.index(name) + 1] if name in args and args.index(name) + 1 < len(args) else None


def verus(args: list[str]) -> int:
    n = count("verus")
    log("verus", args)
    if mode() == "verus-fails":
        print("error: fake verus failure", file=sys.stderr)
        return 3
    log_kind, log_dir = option(args, "--log"), option(args, "--log-dir")
    source = next((a for a in args if a.endswith(".rs")), "")
    if log_kind == "smt" and log_dir:
        text = Path(source).read_text()
        closure = len(text) if mode() == "closure-differs" else 0
        out = Path(log_dir)
        out.mkdir(parents=True, exist_ok=True)
        (out / "m2.smt2").write_text(f";; generated for {len(text)} bytes\n(declare-fun m2_f () Int)\n"
                                     f"  ;; indented comment {n}\n"
                                     f"(declare-fun anonymous_closure_{closure} () Int)\n(check-sat)\n")
        return 0
    if log_kind == "smt-transcript" and log_dir:
        if mode() == "trigger-fails" and n == 2:
            return 1
        pair = "x$ y$" if n % 2 == 0 else "x$ z$"
        out = Path(log_dir)
        out.mkdir(parents=True, exist_ok=True)
        query = (";;;>>> QUERY\n(assert (forall ((x Poly) (y Poly) (z Poly)) (! true "
                 ":pattern ((traits!Distance.dist.? Self%&. Self%& x$ y$)) "
                 f":pattern ((traits!Distance.dist.? Self%&. Self%& {pair})))))\n(check-sat)\n"
                 ";;;<<<\nunsat\n")
        (out / "root.smt_transcript").write_text(";; header\n" + query + query.replace("unsat", "sat"))
        return 0
    if "--output-json" in args and "--time" in args:
        if mode() == "timing-bad" and n == 1:
            print("not json")
            return 1
        modules = ["m1", "m2", "m3"]
        modules = modules[n % 3:] + modules[:n % 3]
        run = [{"module": m, "time": 10 + n, "function-breakdown":
                [{"function": f"{m}::f{k}", "time": k} for k in ((1, 2) if n % 2 else (2, 1))]}
               for m in modules]
        print(json.dumps({"verification-results": {"success": n != 0},
                          "times-ms": {"total-verify-module-times": [{"module": m, "time": n}
                                                                     for m in sorted(modules)],
                                       "smt": {"smt-run-module-times": run}}}))
        return 0 if n else 1
    if "--num-threads" in args:
        lines = ["error: assertion failed at a", "error: assertion failed at b"]
        if option(args, "--num-threads") != "1" and n % 3 == 1:
            lines.reverse()
        print("\n".join(lines), file=sys.stderr)
        return 1
    z3 = os.environ.get("VERUS_Z3_PATH")
    if z3:
        if mode() == "no-solver":
            return 0
        for k in range(2):
            query = f"(set-option :rlimit 1)\n(push)\n; query {k} order {n % 2 if k else 0}\n(check-sat)\n"
            subprocess.run([z3, "-smt2", "-in"], input=query, text=True, check=True,
                           stdout=subprocess.DEVNULL)
        return 0
    return 0


def cargo_verus(args: list[str]) -> int:
    count("cargo-verus")
    names = ("Cargo.toml",)
    extra = {"Cargo.toml": Path(names[0]).read_text()} if Path(names[0]).exists() and "-p" in args else {}
    log("cargo-verus", args, **extra)
    if args[:3] == ["verus", "new", "--lib"]:
        if mode() == "new-fails":
            return 101
        crate = Path(args[3])
        (crate / "src").mkdir(parents=True)
        (crate / "Cargo.toml").write_text(f'[package]\nname = "{crate.name}"\n')
        (crate / "src/lib.rs").write_text("// new\n")
        print(f"Created {crate.name}")
        return 0
    if args[:2] != ["verus", "verify"]:
        return 2
    target = option(args, "--target-dir")
    crate = Path.cwd().name
    if "-p" in args:  # verus-macro-profile-names
        log_dir = Path(option(args, "--log-dir") or "log") / "vi_macro_profile"
        opt = re.search(r"opt-level = (\d+)", Path("Cargo.toml").read_text())
        level = opt.group(1) if opt else "?"
        log_dir.mkdir(parents=True, exist_ok=True)
        differ = mode() == "macro-differs"
        (log_dir / "root.smt2").write_text("".join(f"(declare-fun line{k} () Int)\n" for k in range(8))
                                           + (f"(declare-fun closure_opt{level} () Int)\n" if differ else ""))
        (log_dir / "other.smt2").write_text("(check-sat)\n")
        if mode() != "macro-no-results":
            print("verification results:: 1 verified, 0 errors")
            print(f"verification results:: 3 verified, 0 errors (opt {level})")
        return 0
    assert target is not None
    stamp = Path(target) / "stamp"
    stale = stamp.exists()
    deps = Path(target) / "debug/deps"
    deps.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []
    if crate == "ghost_env":
        (deps / f"{crate}-1a2b.d").write_text(
            f"{target}/debug/deps/{crate}-1a2b.d: src/lib.rs\n\n# env-dep:CARGO_PKG_NAME=ghost_env\n"
            "# env-dep:CARGO_MANIFEST_DIR=/x\n")
        if not stale and "ORDINARY_PROOF_FLAG" not in os.environ:
            errors = ["error: assertion failed", "error: assertion failed"]
    else:
        (deps / f"{crate}-9f.d").write_text(f"{target}/debug/deps/{crate}-9f.d: src/lib.rs src/value.rs\n")
        if not stale:
            if Path("src/value.rs").read_text().strip() != "2":
                errors.append("error: assertion failed (value)")
            if "== 3" in Path("src/ghost.rs").read_text():
                errors.append("error: assertion failed (ghost)")
    stamp.write_text("built")
    for line in errors:
        print(line)
    print("note: done")
    return 1 if errors else 0


def sail(args: list[str]) -> int:
    n = count("sail")
    log("sail", args)
    cache = Path(os.environ.get("SAIL_CACHE_DIR", "cache"))
    warm = cache.exists()
    cache.mkdir(parents=True, exist_ok=True)
    print(json.dumps({"currentness": "current" if warm else "fresh",
                      "targets": [{"requested": False, "reused": True, "complete": True},
                                  {"requested": True, "reused": warm, "complete": n % 2 == 0}],
                      "execution": {"verifier_invocations": 0 if warm else 1}}))
    print("sail note", file=sys.stderr)
    return 0 if n % 2 == 0 else 1


def z3(args: list[str]) -> int:
    n = count("z3")
    data = sys.stdin.read()
    log("z3", args, stdin_bytes=len(data))
    if mode() == "z3-fails":
        return 1
    if mode() == "z3-no-rlimit":
        print("sat")
        return 0
    if "; query " in data:  # sent by the fake verus, behind the declaration-order wrapper
        print("unsat")
        return 0
    first = 1000 + (n % 2) * 7
    print(f"(:rlimit-count {first})\nunknown\n(:rlimit-count  {first + 50})\n{'sat' if n % 3 else 'unsat'}")
    return 0


def install(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    here = Path(__file__).resolve().parent
    for tool in TOOLS:
        stub = directory / tool
        stub.write_text(f"#!{sys.executable}\nimport sys\nsys.path.insert(0, {str(here)!r})\n"
                        f"import repro_fakes\nsys.exit(repro_fakes.run({tool!r}, sys.argv[1:]))\n")
        stub.chmod(0o755)


def run(tool: str, args: list[str]) -> int:
    return {"verus": verus, "cargo-verus": cargo_verus, "sail": sail, "z3": z3}[tool](args)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["install"])
    parser.add_argument("directory", type=Path)
    options = parser.parse_args()
    install(options.directory)
    return 0


if __name__ == "__main__":
    sys.exit(main())
