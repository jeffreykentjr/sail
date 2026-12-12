#!/usr/bin/env python3
"""Small real-Verus complete-run portfolio, cold then warm. No long corpus runs.

    ci/test-portfolio.py

Run by `ci/run.py e2e legacy` inside the CI image, after the release build.
Starts a cache daemon (target/release/sail serve) on a fresh cache, then runs
`sail verify --portfolio accept-first-proof` twice on the seed-portfolio
reproduction (corpus/repros/z3-nla-seed-portfolio): seed 0 must be refused and
seed 4 must give one complete, confirmed proof, solved cold and served warm,
on the pinned solver named by SAIL_TEST_Z3. Exit status 0 when both rounds
pass, non-zero otherwise.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent


def wait_daemon(sock: Path, daemon: subprocess.Popen[bytes]) -> str | None:
    """ci/wait-daemon.py's bounded wait, with this process's own view of its child."""
    spec = importlib.util.spec_from_file_location("wait_daemon", ROOT / "ci/wait-daemon.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.wait(sock, lambda: daemon.poll() is None)


def check(label: str, report: dict[str, Any], solver_hash: str) -> None:
    """The portfolio report's required shape; an AssertionError names what differs."""
    assert report['exit_code'] == 0 and report['error'] is None, report
    assert report['mode'] == 'accept-first-proof', report
    assert report['solver']['sha256'] == solver_hash, report
    portfolio = report['portfolio']
    assert portfolio['seeds'] == [0, 4] and portfolio['winner_seed'] == 4, portfolio
    attempts = portfolio['attempts']
    assert [a['configuration']['seed'] for a in attempts] == [0, 4], attempts
    assert [a['verified'] for a in attempts] == [False, True], attempts
    assert [a['exit_code'] for a in attempts] == [1, 0], attempts
    assert all(a['error'] is None for a in attempts), attempts
    assert all(a['report']['solver']['sha256'] == solver_hash for a in attempts), attempts
    assert attempts[0]['report']['summary']['unknown'] == 1, attempts[0]
    baseline_functions = [f for c in attempts[0]['report']['crates'] for f in c['functions']]
    assert sum(f['provenance']['checks_solved'] for f in baseline_functions) > 0, baseline_functions
    assert all(c['verus']['errors'] == 0 for c in report['crates']), report
    assert report['summary']['functions'] == report['summary']['verified'] == 1, report
    assert report['summary']['failed'] == report['summary']['unknown'] == report['summary']['provisional'] == 0
    functions = [f for c in report['crates'] for f in c['functions']]
    assert len(functions) == 1 and functions[0]['function'] == 'input::square', functions
    function = functions[0]
    assert (function['verdict'] == 'verified' and function['establishment'] == 'confirmed'
            and function['evidence_tier'] == 'smt_verified'), function
    provenance = function['provenance']
    assert provenance['mode'] == 'accept-first-proof' and provenance['configuration']['seed'] == 4, provenance
    if label == 'warm':
        assert provenance['checks_served'] > 0, provenance
    else:
        assert provenance['checks_solved'] > 0, provenance


def run(work: Path, z3: str) -> int:
    sail = str(ROOT / "target/release/sail")
    os.environ.update(SAIL_CACHE_DIR=str(work / "cache"), SAIL_DAEMON_SOCKET=str(work / "daemon.sock"),
                      VERUS_Z3_PATH=z3)
    log = (work / "daemon.log").open("wb")
    daemon = subprocess.Popen([sail, "serve", "--socket", os.environ["SAIL_DAEMON_SOCKET"], "--cache",
                               os.environ["SAIL_CACHE_DIR"], "--idle-timeout", "0"], stdout=log, stderr=log)
    try:
        message = wait_daemon(Path(os.environ["SAIL_DAEMON_SOCKET"]), daemon)
        if message is not None:
            print(message, file=sys.stderr, flush=True)
            sys.stderr.buffer.write((work / "daemon.log").read_bytes())
            return 1
        for label in ("cold", "warm"):
            with (work / f"{label}.json").open("wb") as out:
                code = subprocess.run([sail, "verify", "--portfolio", "accept-first-proof", "--portfolio-seeds", "4",
                                       "--portfolio-timeout-secs", "60", "--output", "json", "--verus-source",
                                       str(ROOT / "corpus/repros/z3-nla-seed-portfolio/input.rs"), "--",
                                       "--crate-type", "lib", "--rlimit", "0.01", "--no-report-long-running"],
                                      cwd=ROOT, stdout=out, check=False).returncode
            if code != 0:
                return code
        solver_hash = hashlib.sha256(Path(z3).read_bytes()).hexdigest()
        for label in ("cold", "warm"):
            check(label, json.loads((work / f"{label}.json").read_text()), solver_hash)
            print(f'portfolio {label}: baseline refused; one complete proof from seed 4', flush=True)
    finally:
        daemon.kill()
        daemon.wait()
        log.close()
    return 0


def main(argv: list[str] | None = None) -> int:
    argparse.ArgumentParser(description=__doc__.splitlines()[0]).parse_args(argv)
    z3 = os.environ.get("SAIL_TEST_Z3", "")
    if not z3:
        print("test-portfolio: SAIL_TEST_Z3 must name the pinned solver", file=sys.stderr)
        return 1
    work = Path(tempfile.mkdtemp())
    try:
        return run(work, z3)
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
