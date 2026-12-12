#!/usr/bin/env python3
"""Tests for scripts/reader-gate.py with a fake ``sail``, probe and verifier.

The fake ``sail`` serves a real Unix socket, hands out job ids, answers job
status and results from a scripted sequence, and starts a stand-in verifier
process (its command line names ``--crate-name human_eval_verus``) for the
measured repair job. The fake probe logs its arguments and writes samples.
Offline.
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "reader-gate.py"
COMMAND = [sys.executable]

FAKE_SAIL = r'''#!{python}
import json, os, signal, socket, subprocess, sys, time
from pathlib import Path
state = Path(os.environ["READER_STATE"])
args = sys.argv[1:]
with open(state / "calls", "a") as log:
    where = os.path.basename(os.getcwd())
    log.write(json.dumps(["root" if where.startswith("sail-reader-") else where, *args]) + "\n")
def count(name):
    path = state / name
    value = int(path.read_text()) + 1 if path.exists() else 1
    path.write_text(str(value))
    return value
if args[0] == "serve":
    env = {k: os.environ.get(k, "") for k in ("SAIL_CACHE_DIR", "SAIL_DAEMON_SOCKET", "SAIL_MANAGED_FORCE",
                                             "SAIL_VERUS_BUILD", "VERUS_Z3_PATH", "RUSTUP_TOOLCHAIN")}
    (state / "serve-env.json").write_text(json.dumps(env))
    server = socket.socket(socket.AF_UNIX)
    server.bind(args[args.index("--socket") + 1])
    def stop(*_):
        (state / "serve-stopped").write_text(str(_[0]))
        sys.exit(0)
    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    while True:
        time.sleep(1)
elif args[:2] == ["engine", "install"]:
    print(json.dumps({"rust_toolchain": "1.99.1-fake"}))
elif args[0] == "verify":
    print('{"verified": true}')
elif args[0] == "repair-check":
    number = count("submissions")
    if number == int(os.environ.get("READER_SPAWN_AT", "4")):
        # A supervisor reaps the stand-in verifier, as the daemon reaps a real
        # one, so a killed verifier never lingers as a zombie (a container's
        # PID 1 may not reap orphans).
        supervisor = ("import subprocess, sys; from pathlib import Path; "
                      "v = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)', "
                      "'--crate-' + 'name', 'human_eval_' + 'verus']); "
                      "Path(sys.argv[1] + '.new').write_text(str(v.pid)); "
                      "Path(sys.argv[1] + '.new').rename(sys.argv[1]); v.wait()")
        (state / "verifier.tmp").unlink(missing_ok=True)
        subprocess.Popen([sys.executable, "-c", supervisor, str(state / "verifier.tmp")], start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        while not (state / "verifier.tmp").exists():
            time.sleep(0.01)
        (state / "verifier").write_text((state / "verifier.tmp").read_text())
    print(json.dumps({"id": f"job-{number}"}))
elif args[:2] == ["jobs", "status"]:
    print(json.dumps({"value": {"state": "running" if count("status-" + args[2]) == 1 else "succeeded"}}))
elif args[:2] == ["jobs", "result"]:
    results = json.loads(os.environ["READER_RESULTS"])
    accepted, currentness = results[count("results") - 1]
    print(json.dumps({"value": {"repair": {"accepted": accepted}, "result": {"currentness": currentness},
                                "job": args[2]}}))
elif args[:2] == ["jobs", "cancel"]:
    pid = state / "verifier"
    if pid.exists():
        try:
            os.kill(int(pid.read_text()), signal.SIGKILL)
        except OSError:
            pass
'''

FAKE_PROBE = r'''#!{python}
import json, os, signal, sys
from pathlib import Path
state = Path(os.environ["READER_STATE"])
(state / "probe.json").write_text(json.dumps(sys.argv[1:]))
Path(sys.argv[sys.argv.index("--out") + 1]).write_text("[]\n")
if os.environ.get("READER_PROBE_KILLS"):
    os.kill(int((state / "verifier").read_text()), signal.SIGKILL)
    import time; time.sleep(0.3)
sys.exit(int(os.environ.get("READER_PROBE_EXIT", "0")))
'''


class ReaderGate(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="sail-reader-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.bin = self.root / "bin"
        self.bin.mkdir()
        (self.bin / "sail").write_text(FAKE_SAIL.replace("{python}", sys.executable))
        (self.bin / "sail-z3").write_text("")
        self.probe = self.root / "probe"
        self.probe.write_text(FAKE_PROBE.replace("{python}", sys.executable))
        for path in (self.bin / "sail", self.probe):
            path.chmod(0o755)
        self.workspace = self.root / "workspace"
        for name in ("src", "target/debug", ".git", "nested/target"):
            (self.workspace / name).mkdir(parents=True)
        (self.workspace / "Cargo.toml").write_text("[package]\n")
        (self.workspace / "src/lib.rs").write_text("// lib\n")
        (self.workspace / "nested/target/kept").write_text("x\n")
        (self.workspace / "link").symlink_to("src/lib.rs")
        self.state = self.root / "state"
        self.state.mkdir()
        self.addCleanup(self.kill_verifier)

    def kill_verifier(self) -> None:
        pid = self.state / "verifier"
        if pid.exists():
            try:
                os.kill(int(pid.read_text()), signal.SIGKILL)
            except OSError:
                pass

    def gate(self, results: list, out: str = "out", **env: str) -> subprocess.CompletedProcess[str]:
        base = {key: value for key, value in os.environ.items() if not key.startswith(("SAIL_", "RUSTUP_"))}
        base.update(READER_STATE=str(self.state), READER_RESULTS=json.dumps(results), SAIL_ENGINE_BUILD="/opt/engine",
                    SAIL_STOCK_BIN="/opt/stock", **env)
        return subprocess.run([*COMMAND, str(SCRIPT), "bin", "probe", "workspace", out], cwd=self.root, env=base,
                              capture_output=True, text=True, timeout=120, check=False)

    def calls(self) -> list:
        return [json.loads(line) for line in (self.state / "calls").read_text().splitlines()]

    def test_passes_and_drives_every_step(self) -> None:
        result = self.gate([[True, "current"], [False, "current"], [True, "current"]])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout, "reader-gate: passed\n")
        out = self.root / "out"
        self.assertEqual(json.loads((self.state / "serve-env.json").read_text()), {
            "SAIL_CACHE_DIR": f"{out}/cache", "SAIL_DAEMON_SOCKET": f"{out}/cache.sock", "SAIL_MANAGED_FORCE": "1",
            "SAIL_VERUS_BUILD": "/opt/engine", "VERUS_Z3_PATH": "/opt/stock/z3", "RUSTUP_TOOLCHAIN": "1.99.1-fake"})
        self.assertEqual(json.loads((self.state / "probe.json").read_text()),
                         ["--socket", f"{out}/cache.sock", "--job", "job-1", "--active-job", "job-4", "--out",
                          f"{out}/samples.json"])
        selection = ["--package", "human_eval_verus", "--lib"]
        submit = ["repair-check", "--engine", "interactive", "--function", "human_eval_verus::human_eval_013::compute_gcd",
                  "--background", "--output", "json", *selection]
        calls = [call for call in self.calls() if call[1:3] != ["jobs", "status"]]
        self.assertEqual(calls, [
            ["root", "engine", "install", "--from", "/opt/engine", "--output", "json"],
            ["root", "serve", "--socket", f"{out}/cache.sock", "--cache", f"{out}/cache", "--idle-timeout", "0"],
            ["baseline", "verify", "--output", "json", *selection],
            ["baseline", *submit],
            ["root", "jobs", "result", "job-1", "--output", "json"],
            ["active", "verify", "--output", "json", *selection],
            ["active", *submit],
            ["root", "jobs", "result", "job-2", "--output", "json"],
            ["active", *submit],
            ["root", "jobs", "result", "job-3", "--output", "json"],
            ["active", *submit],
            ["root", "jobs", "cancel", "job-4"],
        ])
        statuses = [call for call in self.calls() if call[1:3] == ["jobs", "status"]]
        self.assertEqual([call[3] for call in statuses], ["job-1", "job-1", "job-2", "job-2", "job-3", "job-3"])
        for name in ("baseline", "active"):
            copy = out / name
            self.assertEqual(sorted(str(path.relative_to(copy)) for path in copy.rglob("*")),
                             ["Cargo.toml", "link", "nested", "nested/target", "nested/target/kept", "src",
                              "src/lib.rs"])
            self.assertTrue((copy / "link").is_symlink())
        self.assertTrue((out / "baseline-1.json").exists())
        self.assertEqual(json.loads((out / "active-2.json").read_text())["value"]["job"], "job-3")
        self.assertEqual((out / "baseline-verify.json").read_text(), '{"verified": true}\n')
        self.assertEqual((self.state / "serve-stopped").read_text(), str(int(signal.SIGINT)))

    def test_probe_failure_and_finished_verifier_fail_the_gate(self) -> None:
        results = [[True, "current"], [True, "current"]]
        result = self.gate(results, READER_SPAWN_AT="3", READER_PROBE_EXIT="3")
        self.assertEqual(result.returncode, 3, result.stderr)
        self.assertEqual(result.stdout, "reader-gate: FAILED\n")
        (self.state / "submissions").unlink()
        (self.state / "results").unlink()
        result = self.gate(results, out="out2", READER_SPAWN_AT="3", READER_PROBE_KILLS="1")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("reader-gate: the active verifier finished during the census", result.stderr)
        self.assertEqual(result.stdout, "reader-gate: FAILED\n")

    def test_no_accepted_current_job(self) -> None:
        result = self.gate([[True, "stale"], [False, "current"]])
        self.assertEqual(result.returncode, 1)
        self.assertIn("reader-gate: no accepted Current repair job in baseline", result.stderr)
        self.assertFalse((self.root / "out/samples.json").exists())

    def test_existing_output_is_refused(self) -> None:
        (self.root / "out").mkdir()
        result = self.gate([])
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.state / "calls").exists())


if __name__ == "__main__":
    unittest.main()
