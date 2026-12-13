#!/usr/bin/env python3
"""Several agents on one Sail daemon, for docs/performance.md.

  scripts/perf-agents.py demo|vest [AGENTS] [ROUNDS]   (defaults 4 and 3)
  scripts/perf-agents.py report OUT_DIR [AGENTS]        (table of an earlier run)

AGENTS separate copies of the project (separate Cargo workspaces) share one
daemon and one cache. Each copy is verified once per arm as a warm-up (the
job environment, including SAIL_JOB_WORKERS, is part of the proof context,
so each arm has its own compiled dependencies and receipts). In each round,
every agent appends a comment to a source file and submits
`sail verify --background` at the same moment, then follows its job to the
end. The round's time is from submission until the last job finishes.
Two arms alternate by round, each with a freshly started daemon:
  serial    SAIL_JOB_WORKERS=1 (one job at a time, the behaviour before L15)
  default   SAIL_JOB_WORKERS unset (a quarter of the cores, 1 to 4)

Projects and environment are those of scripts/perf-loops.py
(SAIL_PERF_OUT, SAIL_PERF_VEST_SRC, SAIL_PERF_MACHINE). The output directory
keeps header.txt, results.tsv (round, arm, seconds, completed jobs),
table.md and every job log. A port of the former perf-agents.sh with the
same files.
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import platform
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("perf_loops", HERE / "perf-loops.py")
assert _spec is not None and _spec.loader is not None
loops = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(loops)

ARMS = ("serial", "default")


def report(results: Path, agents: str) -> str:
    """The table from a results.tsv."""
    samples: dict[str, list[float]] = {}
    for line in results.read_text().splitlines():
        fields = line.split("\t")
        if len(fields) > 2:
            samples.setdefault(fields[1], []).append(float(fields[2]))
    lines = [f"| Daemon | {agents} agents finish, median (min-max) s |", "|---|---:|"]
    medians = []
    for arm in ARMS:
        values = samples.get(arm, [])
        middle = loops.median(values) if values else 0.0
        medians.append(middle)
        label = "one job at a time (`SAIL_JOB_WORKERS=1`)" if arm == "serial" else "default workers"
        low, high = (min(values), max(values)) if values else (0.0, 0.0)
        lines.append(f"| {label} | {middle:.1f} ({low:.1f}-{high:.1f}) |")
    speedup = medians[0] / medians[1] if medians[1] else float("inf")
    return "\n".join(lines) + f"\n\nSpeedup of the default over one at a time: {speedup:.2f}x\n"


class Agents:
    def __init__(self, project: str, agents: int, rounds: int) -> None:
        self.project = project
        self.agents = agents
        self.rounds = rounds
        self.env = loops.perf_environment()
        self.out = Path(os.path.abspath(self.env.get("SAIL_PERF_OUT") or str(
            Path.home() / f"sail-perf/agents-{project}-{time.strftime('%Y%m%dT%H%M%S')}")))
        self.pkg_args = ["-p", "vest_lib"] if project == "vest" else []
        self.edit_file = "vest_lib/src/primitives/base128.rs" if project == "vest" else "src/lib.rs"

    def stop_daemon(self) -> None:
        sys.stdout.flush()
        result = subprocess.run(["python3", str(HERE / "sail-stop-daemon.py")], env=self.env, check=False)
        if result.returncode != 0:
            raise loops.Exit(result.returncode)
        time.sleep(1)

    def submit(self, directory: Path, log: Path, env: dict[str, str]) -> None:
        """Submit a background job, follow it, and keep its log and status."""
        submitted = subprocess.run(["sail", "verify", "--background", "--output", "json", *self.pkg_args],
                                   cwd=directory, env=dict(env, PWD=str(directory)), stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, check=False)
        ids = [m.group(1) for line in submitted.stdout.decode(errors="replace").splitlines()
               if (m := re.match(r'.*"id":"([^"]*)".*', line))]
        if not ids or not ids[0]:
            log.write_text("no job id\n")
            return
        job = "\n".join(ids)
        with open(log, "wb") as output:
            subprocess.run(["sail", "jobs", "logs", job, "--follow"], env=env, stdin=subprocess.DEVNULL,
                           stdout=output, stderr=subprocess.STDOUT, check=False)
        with open(log, "ab") as output:
            subprocess.run(["sail", "jobs", "status", job], env=env, stdin=subprocess.DEVNULL, stdout=output,
                           stderr=subprocess.STDOUT, check=False)

    def parallel(self, work: list[tuple[Path, Path, Path | None]], env: dict[str, str]) -> None:
        """Every (copy, log, end-stamp file) submitted at once; waits for all."""
        def one(directory: Path, log: Path, end: Path | None) -> None:
            self.submit(directory, log, env)
            if end is not None:
                end.write_text(loops.stamp() + "\n")
        threads = [threading.Thread(target=one, args=item) for item in work]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

    def tee(self, text: str, name: str, append: bool = False) -> None:
        sys.stdout.write(text)
        sys.stdout.flush()
        with open(self.out / name, "a" if append else "w") as handle:
            handle.write(text)

    def main(self) -> int:
        self.out.mkdir(parents=True, exist_ok=True)
        results = self.out / "results.tsv"
        results.write_text("")
        for tool in ("sail", "sail-z3", "cargo-verus", "git"):
            if not shutil.which(tool, path=self.env.get("PATH", "")):
                loops.fail(f"{tool} is not on PATH", 1)
        if self.project == "vest":
            vest_src = Path(self.env.get("SAIL_PERF_VEST_SRC") or str(self.out / "vest-src"))
            loops.ensure_vest(vest_src, self.env)
        cache = self.out / "c"
        self.env["SAIL_CACHE_DIR"] = str(cache)
        cache.mkdir(parents=True, exist_ok=True)

        loops.out(f"setting up {self.agents} copies")
        for a in range(1, self.agents + 1):
            d = self.out / f"a{a}"
            shutil.rmtree(d, ignore_errors=True)
            if self.project == "vest":
                loops.archive(vest_src, d, self.env)
            else:
                created = subprocess.run(["cargo", "verus", "new", "--lib", f"a{a}"], cwd=self.out, env=self.env,
                                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                         stderr=subprocess.DEVNULL, check=False)
                if created.returncode != 0:
                    raise loops.Exit(created.returncode)

        self.tee(f"project: {self.project}; agents: {self.agents}; rounds: {self.rounds}; output: {self.out}\n"
                 f"machine: {self.env.get('SAIL_PERF_MACHINE') or 'unspecified'}; {platform.system()} "
                 f"{platform.machine()}; {loops.cores()} cores\n"
                 f"load average at start: {loops.load_average()}\n", "header.txt")

        copies = [self.out / f"a{a}" for a in range(1, self.agents + 1)]
        for r in range(1, self.rounds + 1):
            for i in range(2):
                arm = ARMS[(r - 1 + i) % 2]
                self.stop_daemon()
                if arm == "serial":
                    self.env["SAIL_JOB_WORKERS"] = "1"
                else:
                    self.env.pop("SAIL_JOB_WORKERS", None)
                env = dict(self.env)
                if r == 1:
                    # The job environment is part of the proof context, so each arm warms up.
                    loops.out(f"warm-up ({arm}): one job per copy")
                    self.parallel([(d, self.out / f"warmup-{arm}-{d.name}.log", None) for d in copies], env)
                for d in copies:
                    with open(d / self.edit_file, "a") as source:
                        source.write(f"// perf-agents round {r} arm {arm}\n")
                t0 = loops.stamp()
                self.parallel([(d, self.out / f"r{r}-{arm}-{d.name}.log", self.out / f"r{r}-{arm}-{d.name}.end")
                               for d in copies], env)
                t1 = max(float(path.read_text().split()[0]) for path in self.out.glob(f"r{r}-{arm}-a*.end"))
                ok = sum(1 for path in self.out.glob(f"r{r}-{arm}-a*.log")
                         if b"Completed" in path.read_bytes())
                total = f"{t1 - float(t0):.2f}"
                with open(results, "a") as handle:
                    handle.write(f"{r}\t{arm}\t{total}\t{ok}\n")
                loops.out(f"  round {r} {arm:<7} {float(total):7.2f} s, {ok}/{self.agents} jobs completed")
        self.stop_daemon()
        self.tee(f"load average at end: {loops.load_average()}\n", "header.txt", append=True)

        loops.out()
        self.tee(report(results, str(self.agents)), "table.md")
        if any(line.split("\t")[3] != str(self.agents) for line in results.read_text().splitlines()):
            loops.out("SOME JOBS DID NOT COMPLETE")
            return 1
        return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="scripts/perf-agents.py", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("project", nargs="?", help="demo, vest or report")
    parser.add_argument("agents", nargs="?", default="4", help="copies (default 4), or OUT_DIR for report")
    parser.add_argument("rounds", nargs="?", default="3", help="rounds (default 3), or AGENTS for report")
    words = sys.argv[1:] if argv is None else argv
    args = parser.parse_args(words)
    if args.project == "report" and len(words) > 1 and Path(words[1], "results.tsv").is_file():
        sys.stdout.write(report(Path(words[1], "results.tsv"), words[2] if len(words) > 2 else "4"))
        return 0
    if args.project not in ("demo", "vest"):
        sys.stdout.write(__doc__)
        return 2
    if not (args.agents + args.rounds).isascii() or not (args.agents + args.rounds).isdigit():
        print("AGENTS and ROUNDS must be numbers", file=sys.stderr)
        return 2
    try:
        return Agents(args.project, int(args.agents), int(args.rounds)).main()
    except loops.Exit as stop:
        return stop.code


if __name__ == "__main__":
    sys.exit(main())
