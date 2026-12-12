#!/usr/bin/env python3
"""Check the linked native temporal backend and the external Dive shipped by ci/Dockerfile.

    ci/smoke-dive-image.py SAIL RUNTIME_WORKER

Run inside a freshly built CI image (.github/workflows/image.yml) with a
built ``sail`` and ``sail-runtime-worker``. In a scratch directory it stages
both (scripts/stage-temporal-worker.py), then:

1. ``sail runtime execute`` checks a fair switch with the linked backend:
   completed, not cached, ``holds``, at the revision ``dive --version`` reports;
2. ``dive check`` refutes the unfair switch (exit 13) with a ``Live`` trace;
3. ``sail runtime witness-recheck`` validates that trace unchanged (exit 13).

Prints ``image smoke passed with dive VERSION``; exits non-zero on any mismatch.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent

MODULE = """\
---- MODULE Switch ----
VARIABLE flag
Init == flag = FALSE
Flip == flag' = ~flag
Next == Flip \\/ UNCHANGED flag
Fair == Init /\\ [][Next]_flag /\\ WF_flag(Flip)
Unfair == Init /\\ [][Next]_flag
Live == []<>(~flag)
====
"""
FAIR = "SPECIFICATION Fair\nPROPERTY Live\n"
UNFAIR = "SPECIFICATION Unfair\nPROPERTY Live\n"
REFUTED = 13


class SmokeError(Exception):
    """The image answered something other than a healthy image would."""


def request(module: str, config: str) -> dict[str, Any]:
    """The runtime-execute document for the fair switch."""
    return {"version": 1, "input": {"kind": "temporal", "job": {
        "obligation_id": "image/temporal", "requirement_ids": [], "wall_time_ms": 10000,
        "request": {"version": 1,
                    "model": {"root": "Switch.tla", "config": "Fair.cfg",
                              "files": {"Switch.tla": module, "Fair.cfg": config}},
                    "operation": {"kind": "check", "max_states": 16, "max_depth": 16}}}}}


def run(command: list[str], expect: int = 0) -> Any:
    """Run ``command``, require exit ``expect`` and return its JSON stdout."""
    result = subprocess.run(command, stdout=subprocess.PIPE, text=True, check=False)
    if result.returncode != expect:
        raise SmokeError(f"{command[0]} {command[1]} exited {result.returncode}, expected {expect}")
    return json.loads(result.stdout)


def require(condition: bool, what: str) -> None:
    if not condition:
        raise SmokeError(what)


def smoke(sail: Path, worker: Path, dive: str, work: Path) -> str:
    version = subprocess.run([dive, "--version"], check=True, stdout=subprocess.PIPE,
                             text=True).stdout.split()[1]
    os.chdir(work)
    Path("bin").mkdir()
    shutil.copyfile(sail, "bin/sail")
    Path("bin/sail").chmod(0o755)
    subprocess.run([sys.executable, str(ROOT / "scripts/stage-temporal-worker.py"), str(worker), "bin"],
                   check=True)
    Path("Switch.tla").write_text(MODULE)
    Path("Fair.cfg").write_text(FAIR)
    Path("temporal.json").write_text(json.dumps(request(MODULE, FAIR)))

    result = run(["bin/sail", "runtime", "execute", "--file", "temporal.json", "--cache", f"{work}/cache"])
    result = result["output"]["result"]
    require(result.get("outcome") == "completed" and result.get("backend_revision") == version
            and result.get("cache_hit") is False and result["response"].get("outcome") == "holds"
            and result["response"].get("completion") == "temporal"
            and result["response"].get("requested_checks", {}).get("properties") == ["Live"],
            f"unexpected temporal result: {json.dumps(result)}")

    Path("Unfair.cfg").write_text(UNFAIR)
    refuted = run([dive, "check", "Switch.tla", "--config", "Unfair.cfg", "--compat=dive", "--seed", "0",
                   "--fp", "0", "--workers", "1", "--output", "json"], expect=REFUTED)
    trace = refuted["counterexample"]["trace"]
    require(trace.get("properties") == ["Live"], f"unexpected counterexample: {json.dumps(trace)}")
    Path("witness.json").write_text(json.dumps(trace))
    witness = run(["bin/sail", "runtime", "witness-recheck", "--dive", dive, "--module", "Switch.tla",
                   "--config", "Unfair.cfg", "--trace", "witness.json", "--time-limit", "10"], expect=REFUTED)
    validation = witness.get("validation", {})
    require(witness.get("route") == "validated-witness" and validation.get("result") == "valid"
            and validation.get("repair", {}).get("status") == "unchanged"
            and validation.get("repair", {}).get("trace", {}).get("properties") == ["Live"],
            f"unexpected witness recheck: {json.dumps(witness)}")
    return version


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("sail", type=Path, help="a built sail executable")
    parser.add_argument("worker", type=Path, help="a built sail-runtime-worker executable")
    args = parser.parse_args(argv)
    dive = shutil.which("dive")
    if dive is None:
        print("smoke-dive-image: dive is not on PATH", file=sys.stderr)
        return 1
    sail, worker = args.sail.resolve(strict=True), args.worker.resolve(strict=True)
    start = Path.cwd()
    try:
        with tempfile.TemporaryDirectory() as work:
            try:
                version = smoke(sail, worker, dive, Path(work))
            finally:
                os.chdir(start)
    except (SmokeError, KeyError, IndexError, ValueError, OSError, subprocess.CalledProcessError) as error:
        print(f"smoke-dive-image: {error}", file=sys.stderr)
        return 1
    print(f"image smoke passed with dive {version}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
