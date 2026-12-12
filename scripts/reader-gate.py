#!/usr/bin/env python3
"""M7 reader gate (docs/validation/m7.md, gate 5).

Four clients read the Status and complete Result of a Current HumanEval
repair job while a second repair job verifies. Linux, local-only; run inside
the CI image on a native host.

    scripts/reader-gate.py BIN_DIR PROBE WORKSPACE OUT

BIN_DIR holds `sail` and `sail-z3`; PROBE is the `job_read_bench` example;
WORKSPACE is the source-only HumanEval workspace; OUT must not exist. The
engine runtime (SAIL_ENGINE_BUILD, default /opt/sail-engine) and stock Verus
(SAIL_STOCK_BIN, default /opt/verus/verus-x86-linux) default to the CI
image's paths. Prints `reader-gate: passed` or `reader-gate: FAILED`; the
exit status is the probe's, or 1 when setup fails or the active verifier
finishes during the census.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

PACKAGE = "human_eval_verus"
FUNCTION = "human_eval_verus::human_eval_013::compute_gcd"
SELECTION = ["--package", PACKAGE, "--lib"]


class Failed(Exception):
    pass


def sail(*args: str, cwd: Path | None = None) -> Any:
    """Run `sail ARGS` and parse its JSON output; a failure ends the gate."""
    result = subprocess.run(["sail", *args], cwd=cwd, stdout=subprocess.PIPE, text=True, check=False)
    if result.returncode != 0:
        raise Failed(f"reader-gate: sail {' '.join(args[:2])} exited {result.returncode}")
    return json.loads(result.stdout)


def copy_workspace(source: Path, destination: Path) -> None:
    """The workspace without its top-level target/ and .git, symbolic links kept."""
    def ignore(directory: str, names: list[str]) -> list[str]:
        return [name for name in names if name in ("target", ".git")] if Path(directory) == source else []
    shutil.copytree(source, destination, symlinks=True, ignore=ignore, dirs_exist_ok=True)


def submit(copy: Path) -> str:
    return str(sail("repair-check", "--engine", "interactive", "--function", FUNCTION, "--background", "--output",
                    "json", *SELECTION, cwd=copy)["id"])


def finish(job: str) -> str:
    """Wait for JOB to end; its result document."""
    while sail("jobs", "status", job, "--output", "json")["value"]["state"] in ("queued", "running"):
        time.sleep(1)
    result = subprocess.run(["sail", "jobs", "result", job, "--output", "json"], stdout=subprocess.PIPE, text=True,
                            check=False)
    if result.returncode != 0:
        raise Failed(f"reader-gate: sail jobs result exited {result.returncode}")
    return result.stdout


def warm(out: Path, name: str) -> str:
    """Setup (unmeasured): an ordinary full proof, then the repair context.

    A first repair run may only establish build-script declarations; a second
    must be accepted and Current. Returns the accepted job's id.
    """
    copy = out / name
    with (out / f"{name}-verify.json").open("w") as report:
        if subprocess.run(["sail", "verify", "--output", "json", *SELECTION], cwd=copy, stdout=report,
                          check=False).returncode != 0:
            raise Failed(f"reader-gate: sail verify failed in {name}")
    for attempt in (1, 2):
        candidate = submit(copy)
        document = finish(candidate)
        (out / f"{name}-{attempt}.json").write_text(document)
        value = json.loads(document)["value"]
        if value["repair"]["accepted"] is True and value["result"]["currentness"] == "current":
            return candidate
    raise Failed(f"reader-gate: no accepted Current repair job in {name}")


def verifier() -> int | None:
    result = subprocess.run(["pgrep", "-f", "--", f"crate-name.{PACKAGE}( |$)"], stdout=subprocess.PIPE, text=True,
                            check=False)
    pids = [int(pid) for pid in result.stdout.split() if pid.isdigit()]
    return pids[0] if pids else None


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def gate(bin_dir: Path, probe: Path, source: Path, out: Path) -> int:
    engine = os.environ.get("SAIL_ENGINE_BUILD") or "/opt/sail-engine"
    stock = os.environ.get("SAIL_STOCK_BIN") or "/opt/verus/verus-x86-linux"
    out.mkdir()
    out = out.resolve()
    os.environ.update(SAIL_CACHE_DIR=f"{out}/cache", SAIL_DAEMON_SOCKET=f"{out}/cache.sock", SAIL_MANAGED_FORCE="1",
                      # Sail runs its own Verus, the fork runtime (ADR 0043).
                      SAIL_VERUS_BUILD=engine, VERUS_Z3_PATH=f"{stock}/z3", PATH=f"{bin_dir}:{os.environ['PATH']}")
    os.environ["RUSTUP_TOOLCHAIN"] = str(sail("engine", "install", "--from", engine, "--output", "json")
                                         ["rust_toolchain"])
    for name in ("baseline", "active"):
        (out / name).mkdir()
        copy_workspace(source, out / name)
    socket = os.environ["SAIL_DAEMON_SOCKET"]
    with (out / "daemon.log").open("w") as log:
        daemon = subprocess.Popen(["sail", "serve", "--socket", socket, "--cache", os.environ["SAIL_CACHE_DIR"],
                                   "--idle-timeout", "0"], stdout=log, stderr=subprocess.STDOUT)
    try:
        for _ in range(100):
            if Path(socket).is_socket():
                break
            time.sleep(0.1)
        job = warm(out, "baseline")
        warm(out, "active")
        # Measured: a further repair in the second copy is the active
        # verification. Start reading once its verifier for the selected crate
        # is live, and require the same verifier to be live afterwards.
        active = submit(out / "active")
        pid = None
        for _ in range(6000):
            pid = verifier()
            if pid:
                break
            time.sleep(0.1)
        if not pid:
            raise Failed("reader-gate: the active verifier never started")
        rc = subprocess.run([str(probe), "--socket", socket, "--job", job, "--active-job", active, "--out",
                             f"{out}/samples.json"], check=False).returncode
        if not alive(pid):
            print("reader-gate: the active verifier finished during the census", file=sys.stderr)
            rc = 1
        subprocess.run(["sail", "jobs", "cancel", active], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       check=False)
        print(f"reader-gate: {'passed' if rc == 0 else 'FAILED'}", flush=True)
        return rc
    finally:
        if daemon.poll() is None:
            daemon.send_signal(signal.SIGINT)
            try:
                daemon.wait(timeout=30)
            except subprocess.TimeoutExpired:
                pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("bin_dir", type=Path, help="directory holding sail and sail-z3")
    parser.add_argument("probe", type=Path, help="the job_read_bench example binary")
    parser.add_argument("workspace", type=Path, help="the source-only HumanEval workspace")
    parser.add_argument("out", type=Path, help="output directory; must not exist")
    args = parser.parse_args(argv)
    if not args.bin_dir.is_dir() or not args.workspace.is_dir():
        print("reader-gate: BIN_DIR and WORKSPACE must be directories", file=sys.stderr)
        return 1
    try:
        return gate(args.bin_dir.resolve(), args.probe.resolve(), args.workspace.resolve(), args.out)
    except FileExistsError:
        print(f"reader-gate: {args.out} already exists", file=sys.stderr)
        return 1
    except Failed as failure:
        print(failure, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
