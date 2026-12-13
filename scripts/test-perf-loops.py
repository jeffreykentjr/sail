#!/usr/bin/env python3
"""End-to-end tests for scripts/perf-loops.py and scripts/perf-agents.py
with the stand-in tools of scripts/perf_fakes.py. Offline (demo project).

The snapshots in scripts/testdata/perf-loops.json were recorded from the
former perf-loops.sh and perf-agents.sh: commands, environments, sources
at each call, output files and messages, with timings and load masked.

    python3 scripts/test-perf-loops.py
    PERF_TEST_LOOPS=PATH PERF_TEST_AGENTS=PATH python3 scripts/test-perf-loops.py
    PERF_TEST_RECORD=1 python3 scripts/test-perf-loops.py   # rewrite the snapshots
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("test_perf_real", HERE / "test-perf-real.py")
assert _spec is not None and _spec.loader is not None
real = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(real)

LOOPS = Path(os.environ.get("PERF_TEST_LOOPS", HERE / "perf-loops.py")).resolve()
AGENTS = Path(os.environ.get("PERF_TEST_AGENTS", HERE / "perf-agents.py")).resolve()
GOLDEN = HERE / "testdata/perf-loops.json"
RECORD = os.environ.get("PERF_TEST_RECORD") == "1"
TOOLS = ("sail", "sail-z3", "cargo", "cargo-verus", "verus")
DECIMAL = re.compile(r"\d+\.\d+")


def snapshot_tree(out: Path, root: Path) -> dict[str, object]:
    tree: dict[str, object] = {}
    for path in sorted(out.rglob("*")):
        relative = str(path.relative_to(out))
        if path.is_dir():
            tree[relative + "/"] = None
            continue
        if not path.is_file():
            continue  # the shell harness's MCP fifos: transport, not output
        text = real.normalise(path.read_bytes().decode(errors="replace"), root)
        if path.name == "results.tsv":
            tree[relative] = [DECIMAL.sub("T", line).split("\t") for line in text.splitlines()]
        elif path.name == "header.txt":
            tree[relative] = real.mask_header(text)
        elif path.name == "table.md" or path.suffix == ".end":
            tree[relative] = DECIMAL.sub("N", text).splitlines()
        else:
            tree[relative] = text.splitlines()
    return tree


def mask_stdout(text: str) -> list[str]:
    lines = []
    for line in text.splitlines():
        if line.startswith("load average"):
            line = "load average"
        elif line.startswith("machine: "):
            line = re.sub(r"; .*", "; <host>", line)
        lines.append(DECIMAL.sub("N", line))
    return lines


class Harness(unittest.TestCase):
    maxDiff = None
    golden: dict = {}
    recorded: dict = {}

    @classmethod
    def setUpClass(cls) -> None:
        cls.golden = json.loads(GOLDEN.read_text()) if GOLDEN.exists() else {}

    @classmethod
    def tearDownClass(cls) -> None:
        if RECORD:
            golden = dict(json.loads(GOLDEN.read_text()) if GOLDEN.exists() else {}, **cls.recorded)
            GOLDEN.parent.mkdir(exist_ok=True)
            GOLDEN.write_text(json.dumps(dict(sorted(golden.items())), indent=1) + "\n")

    def scenario(self, name: str, script: Path, args: list[str], env: dict[str, str] | None = None,
                 tools: tuple[str, ...] = TOOLS, baseline: bool = False, ordered: bool = True) -> dict:
        with tempfile.TemporaryDirectory(prefix="pl-") as temporary:
            root = Path(temporary).resolve()
            real.install_tools(root / "bin", tools)
            home = root / "home"
            home.mkdir()
            base = {key: os.environ[key] for key in ("LANG", "LC_ALL", "TMPDIR") if key in os.environ}
            base.update(PATH=os.pathsep.join([str(root / "bin"), "/usr/bin", "/bin"]), HOME=str(home),
                        PERF_FAKE_LOG=str(root / "calls.jsonl"), PERF_FAKE_ROOT=str(root),
                        SAIL_PERF_OUT=str(root / "out"), SAIL_PERF_MACHINE="test machine",
                        SAIL_CACHE_DIR="/inherited/cache", SAIL_ENGINE_BUILD="/owned/engine",
                        SAIL_JOB_WORKERS="9")
            if baseline:
                real.install_tools(root / "old", ("sail", "sail-z3"))
                base["SAIL_PERF_BASELINES"] = f"old={root}/old"
            base.update(env or {})
            command = [str(script), *args]
            if script.suffix == ".py":
                command = [sys.executable, *command]
            result = subprocess.run(command, cwd=root, env=base, capture_output=True, text=True, timeout=600,
                                    stdin=subprocess.DEVNULL)
            calls = real.calls(root / "calls.jsonl", root)
            if not ordered:
                calls = sorted(calls, key=lambda record: json.dumps(record, sort_keys=True))
            snap = {"exit": result.returncode, "stdout": mask_stdout(real.normalise(result.stdout, root)),
                    "stderr": real.normalise(result.stderr, root).splitlines(),
                    "tree": snapshot_tree(root / "out", root) if (root / "out").exists() else None,
                    "calls": calls}
        if RECORD:
            type(self).recorded[name] = snap
        return snap

    def check(self, name: str, snap: dict) -> None:
        if RECORD:
            return
        expected = self.golden[name]
        for key in ("exit", "stderr", "stdout", "calls", "tree"):
            self.assertEqual(snap[key], expected[key], f"{name}: {key}")


class Loops(Harness):
    def test_demo_with_baseline(self) -> None:
        snap = self.scenario("loops-demo", LOOPS, ["demo", "2"], baseline=True)
        self.assertEqual(snap["exit"], 0, snap["stderr"])
        self.check("loops-demo", snap)

    def test_refusals(self) -> None:
        cases = {"loops-bad-rounds": (["demo", "x"], {}, TOOLS),
                 "loops-missing-tool": (["demo", "1"], {}, ("sail", "sail-z3", "cargo", "cargo-verus")),
                 "loops-bad-baseline": (["demo", "1"], {"SAIL_PERF_BASELINES": "Bad=/nowhere"}, TOOLS),
                 "loops-missing-baseline": (["demo", "1"], {"SAIL_PERF_BASELINES": "old=/nowhere"}, TOOLS)}
        for name, (args, env, tools) in cases.items():
            with self.subTest(case=name):
                self.check(name, self.scenario(name, LOOPS, args, env=env, tools=tools))

    def test_usage(self) -> None:
        snap = self.scenario("loops-usage", LOOPS, [])
        self.assertEqual(snap["exit"], 2)
        self.assertIn("demo|vest", "\n".join(snap["stdout"]))


class Agents(Harness):
    def test_demo(self) -> None:
        snap = self.scenario("agents-demo", AGENTS, ["demo", "3", "2"], ordered=False)
        self.assertEqual(snap["exit"], 0, snap["stderr"])
        self.check("agents-demo", snap)

    def test_report_and_refusals(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            Path(temporary, "results.tsv").write_text(
                "1\tserial\t9.50\t4\n1\tdefault\t3.25\t4\n2\tdefault\t4.00\t4\n2\tserial\t10.00\t4\n")
            for args in ([temporary], [temporary, "4"]):
                command = [str(AGENTS), "report", *args]
                if AGENTS.suffix == ".py":
                    command = [sys.executable, *command]
                result = subprocess.run(command, capture_output=True, text=True, timeout=60)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, "| Daemon | 4 agents finish, median (min-max) s |\n|---|---:|\n"
                                 "| one job at a time (`SAIL_JOB_WORKERS=1`) | 9.8 (9.5-10.0) |\n"
                                 "| default workers | 3.6 (3.2-4.0) |\n\n"
                                 "Speedup of the default over one at a time: 2.69x\n")
        for name, args in (("agents-bad-number", ["demo", "x"]), ("agents-no-results", ["report", "/nowhere"])):
            with self.subTest(case=name):
                snap = self.scenario(name, AGENTS, args)
                if RECORD:
                    continue
                expected = self.golden[name]
                self.assertEqual(snap["exit"], expected["exit"])
                self.assertEqual(snap["stderr"], expected["stderr"])


if __name__ == "__main__":
    unittest.main()
