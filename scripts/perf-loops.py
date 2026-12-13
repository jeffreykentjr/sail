#!/usr/bin/env python3
"""Edit-loop timings for docs/performance.md: plain `cargo verus verify` and
`sail verify` (managed verification, the default; ADR 0046) on one
project, plus MCP `verify` on unchanged code.

  scripts/perf-loops.py demo|vest [ROUNDS]       (default 3 rounds)

Each round gives each mode a fresh copy of the project and, for Sail, a
fresh cache (SAIL_CACHE_DIR), then runs the phases in order:
  cold   first verification of the new copy (builds and verifies vstd)
  warm   again, unchanged
  edit   a body edit that still verifies
  fail   a failing edit (a broken postcondition), on top of `edit`
  fix    the fix: the postcondition restored and the proof body changed,
         so the fixed function's query is new
  warm2  again, unchanged
After the `sail verify` phases, one `sail mcp` session calls `verify`
twice on the unchanged code (mcp1, mcp2). Mode order rotates by round.

Projects:
  demo   `cargo verus new --lib demo` plus four small functions
  vest   secure-foundations/vest 11af01dd, `-p vest_lib` (3,237 functions);
         the edits are the frozen repair catalogue's (corpus/repair-edits.json)

Needs `sail`, `sail-z3`, `cargo verus` and `verus` on PATH, plus git.
Environment:
  SAIL_PERF_OUT       output directory (default ~/sail-perf/PROJECT-TIMESTAMP);
                      keep it short, it holds the daemon sockets
  SAIL_PERF_VEST_SRC  an existing vest clone with commit 11af01dd (else cloned)
  SAIL_PERF_MACHINE   free-text machine description for the header
  SAIL_PERF_BASELINES other Sail builds to measure in the same rotation, as
                      space-separated NAME=DIR pairs (DIR holds that build's
                      `sail` and `sail-z3`); each adds a mode `sail@NAME`

Prints a table of median (min-max) wall seconds per mode and phase, and
keeps every log, results.tsv (round, mode, phase, seconds, exit), header.txt
and table.md in the output directory. A port of the former perf-loops.sh
with the same files.
"""

from __future__ import annotations

import argparse
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import NoReturn

HERE = Path(__file__).resolve().parent
VEST_COMMIT = "11af01ddaef76cceded03517cd48764adb9d35b1"
PHASES = ("cold", "warm", "edit", "fail", "fix", "warm2")

DEMO_SOURCE = """use vstd::prelude::*;

verus! {

pub open spec fn sum_to(n: nat) -> nat
    decreases n,
{
    if n == 0 { 0 } else { n + sum_to((n - 1) as nat) }
}

pub proof fn lemma_sum_to_monotone(a: nat, b: nat)
    requires
        a <= b,
    ensures
        sum_to(a) <= sum_to(b),
    decreases b,
{
    if a < b {
        lemma_sum_to_monotone(a, (b - 1) as nat);
    }
}

pub fn max(a: u64, b: u64) -> (r: u64)
    ensures
        r >= a && r >= b,
        r == a || r == b,
{
    if a >= b { a } else { b }
}

pub fn find(v: &Vec<u64>, x: u64) -> (r: Option<usize>)
    ensures
        match r {
            Some(i) => i < v.len() && v[i as int] == x,
            None => forall|j: int| 0 <= j < v.len() ==> v[j] != x,
        },
{
    let mut i = 0;
    while i < v.len()
        invariant
            i <= v.len(),
            forall|j: int| 0 <= j < i ==> v[j] != x,
        decreases v.len() - i,
    {
        if v[i] == x {
            return Some(i);
        }
        i += 1;
    }
    None
}

pub fn count_to(n: u64) -> (r: u64)
    ensures
        r == n,
{
    let mut i: u64 = 0;
    while i < n
        invariant
            i <= n,
        decreases n - i,
    {
        i += 1;
    }
    i
}

} // verus!
"""

# PHASE -> [(FIND, REPLACE)], each FIND occurring exactly once.
EDITS = {
    "vest": {
        "edit": [("    assert(bytes.push(b).drop_last() == bytes);\n",
                  "    assert(bytes.push(b).len() == bytes.len() + 1);\n"
                  "    assert(bytes.push(b).drop_last() == bytes);\n")],
        "fail": [("        pow(128, exp + 1) == pow(128, exp) * 128,\n",
                  "        pow(128, exp + 1) == pow(128, exp) * 128 + 1,\n")],
        "fix": [("        pow(128, exp + 1) == pow(128, exp) * 128 + 1,\n",
                 "        pow(128, exp + 1) == pow(128, exp) * 128,\n"),
                ("    lemma_pow_adds(128, exp, 1);\n    lemma_pow1(128);\n",
                 "    lemma_pow1(128);\n    lemma_pow_adds(128, exp, 1);\n")],
    },
    "demo": {
        "edit": [("} // verus!\n",
                  "pub fn min(a: u64, b: u64) -> (r: u64)\n    ensures\n        r <= a && r <= b,\n"
                  "        r == a || r == b,\n{\n    if a <= b { a } else { b }\n}\n\n} // verus!\n")],
        "fail": [("        r >= a && r >= b,\n", "        r > a && r >= b,\n")],
        "fix": [("        r > a && r >= b,\n", "        r >= a && r >= b,\n"),
                ("    if a >= b { a } else { b }\n", "    if b > a { b } else { a }\n")],
    },
}


class Exit(Exception):
    def __init__(self, code: int) -> None:
        super().__init__(code)
        self.code = code


def fail(message: str, code: int) -> NoReturn:
    print(message, file=sys.stderr, flush=True)
    raise Exit(code)


def out(text: str = "") -> None:
    print(text, flush=True)


def stamp() -> str:
    return f"{time.time():.3f}"


def perf_environment() -> dict[str, str]:
    """The caller's environment without SAIL_* selectors (SAIL_PERF_* stay),
    with Sail's Verus (ADR 0043): an explicit build, else the CI image's
    runtime, else the one in the Sail cache."""
    verus = os.environ.get("SAIL_VERUS_BUILD") or os.environ.get("SAIL_ENGINE_BUILD") or ""
    env = {key: value for key, value in os.environ.items()
           if not re.fullmatch(r"SAIL_[A-Z0-9_]*", key) or key.startswith("SAIL_PERF_")}
    if verus:
        env["SAIL_VERUS_BUILD"] = verus
    return env


def load_average() -> str:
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
        return result.stdout.strip() if result.returncode == 0 else "unknown"


def cores() -> str:
    try:
        return str(os.sysconf("SC_NPROCESSORS_ONLN"))
    except (OSError, ValueError):
        return "?"


def first_line(command: list[str], env: dict[str, str], stderr: bool = False) -> str:
    try:
        result = subprocess.run(command, env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT if stderr else subprocess.DEVNULL,
                                stdin=subprocess.DEVNULL, check=False)
    except OSError:
        return ""
    lines = result.stdout.decode(errors="replace").splitlines()
    return lines[0] if lines else ""


def verus_version(env: dict[str, str]) -> str:
    try:
        result = subprocess.run(["verus", "--version"], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                stdin=subprocess.DEVNULL, check=False)
        text = result.stdout.decode(errors="replace")
    except OSError:
        text = ""
    return "\n".join(m.group(1) for m in re.finditer(r"(?m)^ *Version: (.*)$", text))


def fmt(value: float) -> str:
    return f"{value:.2f}" if value < 10 else f"{value:.1f}"


def median(values: list[float]) -> float:
    ordered = sorted(values)
    n = len(ordered)
    return ordered[(n - 1) // 2] if n % 2 else (ordered[n // 2 - 1] + ordered[n // 2]) / 2


def table(rows: list[list[str]], modes: list[str]) -> str:
    """Median (min-max) seconds per mode and phase, then the MCP calls."""
    samples: dict[tuple[str, str], list[float]] = {}
    for row in rows:
        samples.setdefault((row[1], row[2]), []).append(float(row[3]))
    label = {"plain": "`cargo verus verify`", "sail": "`sail verify`"}
    for mode in modes[2:]:
        label[mode] = f"`sail verify` ({mode[5:]})"
    lines = ["| Mode | cold | warm | edit | fail | fix | warm2 |", "|---|---:|---:|---:|---:|---:|---:|"]
    for mode in modes:
        row = "| " + label.get(mode, "")
        for phase in PHASES:
            values = samples.get((mode, phase))
            if not values:
                row += " | -"
                continue
            row += f" | {fmt(median(values))} ({fmt(min(values))}-{fmt(max(values))})"
        lines.append(row + " |")
    text = "\n".join(lines) + "\n"
    for call in (1, 2):
        values = samples.get(("mcp", f"mcp{call}"))
        if values:
            text += (f"\nMCP `verify` on unchanged code, call {call} of one session: {fmt(median(values))} s "
                     f"({fmt(min(values))}-{fmt(max(values))})\n")
    return text


class Loops:
    def __init__(self, project: str, rounds: int) -> None:
        self.project = project
        self.rounds = rounds
        self.env = perf_environment()
        self.out = Path(os.path.abspath(self.env.get("SAIL_PERF_OUT") or str(
            Path.home() / f"sail-perf/{project}-{time.strftime('%Y%m%dT%H%M%S')}")))
        self.results = self.out / "results.tsv"
        self.pkg_args = ["-p", "vest_lib"] if project == "vest" else []
        self.mcp_args = ',"cargo_args":["-p","vest_lib"]' if project == "vest" else ""
        self.edit_file = "vest_lib/src/primitives/base128.rs" if project == "vest" else "src/lib.rs"
        self.baselines: dict[str, str] = {}
        self.modes = ["plain", "sail"]

    def tee(self, text: str, name: str, append: bool = False) -> None:
        sys.stdout.write(text)
        sys.stdout.flush()
        with open(self.out / name, "a" if append else "w") as handle:
            handle.write(text)

    def apply_edit(self, directory: Path, phase: str) -> None:
        path = directory / self.edit_file
        text = path.read_bytes()
        for find, replace in EDITS[self.project][phase]:
            count = text.count(find.encode())
            if count != 1:
                fail(f"expected one match, found {count}", 255)
            text = text.replace(find.encode(), replace.encode(), 1)
        path.write_bytes(text)

    def fresh_copy(self, directory: Path) -> None:
        if directory.is_dir() and not directory.is_symlink():
            shutil.rmtree(directory)
        elif directory.exists() or directory.is_symlink():
            directory.unlink()
        if self.project == "vest":
            archive(self.vest_src, directory, self.env)
        else:
            created = subprocess.run(["cargo", "verus", "new", "--lib", directory.name], cwd=directory.parent,
                                     env=self.env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL, check=False)
            if created.returncode != 0:
                raise Exit(created.returncode)
            (directory / "src/lib.rs").write_text(DEMO_SOURCE)

    def mode_env(self, mode: str) -> dict[str, str]:
        if mode.startswith("sail@"):
            return dict(self.env, PATH=f"{self.baselines[mode[5:]]}:{self.env.get('PATH', '')}")
        return self.env

    def stop_daemons(self, mode: str) -> None:
        # A baseline's daemon is asked through its own binary, whose socket
        # name can differ from the current one.
        sys.stdout.flush()
        result = subprocess.run(["python3", str(HERE / "sail-stop-daemon.py")], env=self.mode_env(mode), check=False)
        if result.returncode != 0:
            raise Exit(result.returncode)
        time.sleep(1)

    def record(self, round_: int, mode: str, phase: str, seconds: str, code: int) -> None:
        with open(self.results, "a") as results:
            results.write(f"{round_}\t{mode}\t{phase}\t{seconds}\t{code}\n")
        out(f"  round {round_} {mode:<11} {phase:<5} {float(seconds):8.2f} s  exit {code}")

    def run_phase(self, round_: int, mode: str, directory: Path, phase: str) -> None:
        log = self.out / f"r{round_}" / f"{mode}.{phase}.log"
        if mode == "plain":
            command = ["cargo", "verus", "verify", *self.pkg_args]
        else:
            command = ["sail", "verify", *self.pkg_args]
        env = dict(self.mode_env(mode), PWD=str(directory))
        t0 = time.time()
        with open(log, "wb") as output:
            try:
                code = subprocess.run(command, cwd=directory, env=env, stdin=subprocess.DEVNULL, stdout=output,
                                      stderr=subprocess.STDOUT, check=False).returncode
            except OSError as error:
                output.write(f"{error}\n".encode())
                code = 127
        t1 = time.time()
        self.record(round_, mode, phase, f"{t1 - t0:.3f}", 128 - code if code < 0 else code)

    def run_mcp(self, round_: int, directory: Path) -> None:
        """One MCP session over pipes: initialize, then `verify` twice."""
        d = self.out / f"r{round_}" / "mcp"
        d.mkdir(parents=True, exist_ok=True)
        with open(d / "stderr", "wb") as stderr:
            process = subprocess.Popen(["sail", "mcp"], cwd=directory, env=dict(self.env, PWD=str(directory)),
                                       stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=stderr)
        assert process.stdin is not None and process.stdout is not None

        def send(text: str) -> None:
            process.stdin.write(text.encode() + b"\n")
            process.stdin.flush()

        def reply(identifier: int) -> str:
            pattern = re.compile(rf'"id":{identifier}[,}}]')
            line = ""
            for raw in process.stdout:
                line = raw.decode(errors="replace").rstrip("\n")
                if pattern.search(line):
                    break
            else:
                line = ""
            return line

        send('{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25",'
             '"capabilities":{},"clientInfo":{"name":"perf-loops","version":"1"}}}')
        reply(1)
        send('{"jsonrpc":"2.0","method":"notifications/initialized"}')
        for identifier in (2, 3):
            t0 = time.time()
            send(f'{{"jsonrpc":"2.0","id":{identifier},"method":"tools/call","params":{{"name":"verify",'
                 f'"arguments":{{"project_dir":"{directory}"{self.mcp_args}}}}}}}')
            line = reply(identifier)
            t1 = time.time()
            (d / f"reply-{identifier}.json").write_text(line + "\n")
            code = 1 if '"isError":true' in line else 0
            self.record(round_, "mcp", f"mcp{identifier - 1}", f"{t1 - t0:.3f}", code)
        process.stdin.close()
        process.stdout.close()
        process.wait()

    def run_mode(self, round_: int, mode: str) -> None:
        # Cargo package names (the demo is named after its directory) take no `@`.
        slug = mode.replace("@", "-", 1)
        directory = self.out / f"r{round_}" / f"{slug}-proj"
        cache = self.out / f"r{round_}" / f"c-{slug}"
        shutil.rmtree(cache, ignore_errors=True)
        cache.mkdir(parents=True)
        self.fresh_copy(directory)
        self.env["SAIL_CACHE_DIR"] = str(cache)
        self.run_phase(round_, mode, directory, "cold")
        self.run_phase(round_, mode, directory, "warm")
        for phase in ("edit", "fail", "fix"):
            self.apply_edit(directory, phase)
            self.run_phase(round_, mode, directory, phase)
        self.run_phase(round_, mode, directory, "warm2")
        if mode == "sail":
            self.run_mcp(round_, directory)
        self.stop_daemons(mode)
        del self.env["SAIL_CACHE_DIR"]

    def main(self) -> int:
        self.out.mkdir(parents=True, exist_ok=True)
        self.results.write_text("")
        for tool in ("sail", "sail-z3", "cargo-verus", "verus", "git"):
            if not shutil.which(tool, path=self.env.get("PATH", "")):
                fail(f"{tool} is not on PATH", 1)
        if self.project == "vest":
            self.vest_src = Path(self.env.get("SAIL_PERF_VEST_SRC") or str(self.out / "vest-src"))
            ensure_vest(self.vest_src, self.env)
        described = (f"vest {VEST_COMMIT}, -p vest_lib" if self.project == "vest"
                     else "cargo verus new demo + 4 functions")
        sail = shutil.which("sail", path=self.env.get("PATH", "")) or ""
        self.tee(f"project: {self.project} ({described})\n"
                 f"machine: {self.env.get('SAIL_PERF_MACHINE') or 'unspecified'}; {platform.system()} "
                 f"{platform.machine()}; {cpu_name()}; {cores()} cores\n"
                 f"sail: {first_line(['sail', '--version'], self.env)} at {sail}\n"
                 f"verus: {verus_version(self.env)}\n"
                 f"rounds: {self.rounds}; output: {self.out}\n"
                 f"load average at start: {load_average()}\n", "header.txt")
        for pair in (self.env.get("SAIL_PERF_BASELINES") or "").split():
            name = pair.split("=", 1)[0]
            directory = pair.split("=", 1)[1] if "=" in pair else pair
            if not re.fullmatch(r"[a-z0-9-]+", name):
                fail(f"baseline name must be [a-z0-9-]: {pair}", 2)
            if not (os.access(os.path.join(directory, "sail"), os.X_OK)
                    and os.access(os.path.join(directory, "sail-z3"), os.X_OK)):
                fail(f"no sail and sail-z3 in {directory}", 2)
            self.baselines[name] = os.path.abspath(directory)
            self.modes.append(f"sail@{name}")
            version = first_line([os.path.join(directory, "sail"), "--version"], self.env)
            self.tee(f"baseline sail@{name}: {version} at {directory}\n", "header.txt", append=True)
        for round_ in range(1, self.rounds + 1):
            (self.out / f"r{round_}").mkdir(parents=True, exist_ok=True)
            for i in range(len(self.modes)):
                self.run_mode(round_, self.modes[(round_ - 1 + i) % len(self.modes)])
        self.tee(f"load average at end: {load_average()}\n", "header.txt", append=True)

        out()
        out(f"Wall seconds, median (min-max) over {self.rounds} round(s):")
        out()
        rows = [line.split("\t") for line in self.results.read_text().splitlines()]
        self.tee(table(rows, self.modes), "table.md")

        # Exit codes must agree across modes (MCP reports a failure inside a
        # successful call, so it is checked separately).
        out()
        previous: dict[tuple[str, str], str] = {}
        mismatched: dict[tuple[str, str], None] = {}
        for row in rows:
            if row[1] == "mcp":
                continue
            key = (row[0], row[2])
            if key in previous and previous[key] != row[4]:
                mismatched[key] = None
            previous[key] = row[4]
        if mismatched:
            out("EXIT CODES DIFFER between modes:")
            out("\n".join(f"round {r} phase {p}" for r, p in mismatched))
            return 1
        unexpected = [f"round {row[0]} {row[1]} {row[2]} exit {row[4]}" for row in rows
                      if row[1] != "mcp" and (row[2] == "fail") != (row[4] != "0")]
        if unexpected:
            out("UNEXPECTED EXIT CODES:")
            out("\n".join(unexpected))
            return 1
        out("exit codes: identical across modes; only the failing edit fails")
        return 0


def ensure_vest(source: Path, env: dict[str, str]) -> None:
    """A vest clone holding the pinned commit at SOURCE (cloned when missing)."""
    present = subprocess.run(["git", "-C", str(source), "cat-file", "-e", f"{VEST_COMMIT}^{{commit}}"], env=env,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False).returncode == 0
    if not present:
        result = subprocess.run(["git", "clone", "-q", "https://github.com/secure-foundations/vest", str(source)],
                                env=env, check=False)
        if result.returncode != 0:
            raise Exit(result.returncode)


def archive(source: Path, directory: Path, env: dict[str, str]) -> None:
    """The pinned vest commit's tree, extracted into DIRECTORY."""
    directory.mkdir(parents=True, exist_ok=True)
    git = subprocess.Popen(["git", "-C", str(source), "archive", VEST_COMMIT], env=env, stdout=subprocess.PIPE)
    tar = subprocess.run(["tar", "-x", "-C", str(directory)], stdin=git.stdout, env=env, check=False)
    assert git.stdout is not None
    git.stdout.close()
    if git.wait() != 0 or tar.returncode != 0:
        raise Exit(git.returncode or tar.returncode)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="scripts/perf-loops.py", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("project", nargs="?", help="demo or vest")
    parser.add_argument("rounds", nargs="?", default="3", help="rounds (default 3)")
    args = parser.parse_args(argv)
    if args.project not in ("demo", "vest"):
        sys.stdout.write(__doc__)
        return 2
    if not args.rounds.isascii() or not args.rounds.isdigit():
        print("ROUNDS must be a number", file=sys.stderr)
        return 2
    try:
        return Loops(args.project, int(args.rounds)).main()
    except Exit as stop:
        return stop.code


if __name__ == "__main__":
    sys.exit(main())
