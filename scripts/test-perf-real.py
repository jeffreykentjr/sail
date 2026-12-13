#!/usr/bin/env python3
"""End-to-end tests for scripts/perf-real.py with stand-in tools. Offline.

Each scenario runs the harness against a generated corpus copy of vest or
anvil (functions at the lines its edit table names) with the stand-ins of
scripts/perf_fakes.py on PATH, then reduces the output directory, stdout,
stderr, exit status and every tool call to a snapshot with timings, load and
memory figures masked. The snapshots in scripts/testdata/perf-real.json were
recorded from the former scripts/perf-real.sh, so these tests pin the shell
harness's commands, environments, edits and output files.

    python3 scripts/test-perf-real.py             # check the Python harness
    PERF_TEST_SCRIPT=PATH python3 scripts/test-perf-real.py   # another implementation
    PERF_TEST_RECORD=1 python3 scripts/test-perf-real.py      # rewrite the snapshots
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = Path(os.environ.get("PERF_TEST_SCRIPT", HERE / "perf-real.py")).resolve()
GOLDEN = HERE / "testdata/perf-real.json"
RECORD = os.environ.get("PERF_TEST_RECORD") == "1"
TOOLS = ("sail", "sail-z3", "sail-conformance", "cargo", "cargo-verus", "verus")


def install_tools(directory: Path, names: tuple[str, ...] = TOOLS) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    body = (HERE / "perf_fakes.py").read_text().split("\n", 1)[1]
    for name in names:
        path = directory / name
        path.write_text(f"#!{sys.executable}\n" + body)
        path.chmod(0o755)


def fn_file(length: int, functions: dict[int, str]) -> str:
    """LENGTH lines of filler with FUNCTIONS (line -> text) placed."""
    lines = [f"// filler {n}" for n in range(1, length + 1)]
    for number, text in functions.items():
        for offset, part in enumerate(text.split("\n")):
            lines[number - 1 + offset] = part
    return "\n".join(lines) + "\n"


BODY = "pub fn f@(a: [u8; 4], b: (u64, u64)) -> (r: u64) // a { comment\n    ensures r == b.0,\n{\n    b.0\n}"
def body(n: int) -> str:
    return BODY.replace("@", str(n))


SPEC = "pub open spec fn wide(x: int, y: int) -> bool {\n    x + 1 > y && x.abs() > 0 && y.x == x\n}"


def make_corpus(root: Path) -> Path:
    corpus = root / "corpus"
    (corpus / "verus-7d829946231d").mkdir(parents=True)
    vest = corpus / "vest-11af01ddaef7"
    (vest / ".git").mkdir(parents=True)
    (vest / "Cargo.toml").write_text('[workspace]\nmembers = ["vest_lib"]\n')
    lib = vest / "vest_lib"
    (lib / "src/asn1").mkdir(parents=True)
    (lib / "src/primitives").mkdir(parents=True)
    (lib / "src/core").mkdir(parents=True)
    (lib / "Cargo.toml").write_text('[package]\nname = "vest_lib"\n')
    (lib / "src/lib.rs").write_text("pub mod asn1;\n")
    (lib / "src/primitives/base128.rs").write_text(
        "fn lemma() {\n    assert(bytes.push(b).drop_last() == bytes);\n}\n")
    (lib / "src/asn1/der_ord.rs").write_text(fn_file(2400, {
        245: body(245), 2341: body(2341), 1784: body(1784),
        1768: "// doc for the item below", 1769: "#[verifier::opaque]", 1770: "pub fn item() {}"}))
    (lib / "src/core/spec.rs").write_text(fn_file(40, {24: SPEC}))
    anvil = corpus / "anvil-a597f9de7dbe"
    (anvil / "src/controllers/vdeployment_controller/proof/liveness").mkdir(parents=True)
    (anvil / "src/controllers/vdeployment_controller/trusted").mkdir(parents=True)
    (anvil / "Cargo.toml").write_text('[package]\nname = "anvil"\n')
    (anvil / "src/controllers/vdeployment_controller/proof/liveness/resource_match.rs").write_text(
        fn_file(2100, {23: body(23), 2025: body(2025), 1874: body(1874),
                       1106: "pub fn item() {}"}))
    (anvil / "src/controllers/vdeployment_controller/trusted/liveness_theorem.rs").write_text(
        fn_file(170, {161: SPEC}))
    return corpus


def normalise(text: str, root: Path) -> str:
    text = text.replace(str(root), "<root>")
    return text.replace(str(HERE.parent), "<checkout>")


NUMBER = re.compile(r"\d+\.\d+|(?<=running: max )\d+|\binf(?=x)")
# A speedup over a stand-in's near-zero wall time is a ratio or, at zero, NA.
SPEEDUP = re.compile(r"\| (Nx|NA) \|$")


def numbers(line: str) -> str:
    return SPEEDUP.sub("| R |", NUMBER.sub("N", line))


def mask_results(text: str) -> list[list[str]]:
    rows = []
    for line in text.splitlines():
        fields = line.split("\t")
        if len(fields) == 22:
            fields[3] = "T"
            fields[18] = "L"
            fields[19:22] = ["M" if value != "NA" else "NA" for value in fields[19:22]]
        rows.append(fields)
    return rows


def mask_header(text: str) -> list[str]:
    lines = []
    for line in text.splitlines():
        if line.startswith("load average"):
            line = "load average"
        elif line.startswith("machine: "):
            line = re.sub(r"; .*", "; <host>", line)
        lines.append(line)
    return lines


def snapshot_tree(out: Path, root: Path) -> dict[str, object]:
    tree: dict[str, object] = {}
    for path in sorted(out.rglob("*")):
        relative = str(path.relative_to(out))
        if path.is_dir():
            tree[relative + "/"] = None
            continue
        name = path.name
        text = path.read_bytes().decode(errors="replace")
        if name == "results.tsv" and "det" not in relative:
            tree[relative] = mask_results(text)
        elif name == "header.txt":
            tree[relative] = mask_header(normalise(text, root))
        elif name in ("table.md",):
            tree[relative] = [numbers(line) for line in text.splitlines()]
        elif name.endswith((".memory.json", "daemons.json", "daemon-memory.json")):
            try:
                document = json.loads(text)
                tree[relative] = sorted(document) if isinstance(document, dict) else type(document).__name__
            except ValueError:
                tree[relative] = "invalid"
        elif name == "host-quiet.json":
            tree[relative] = "present"
        else:
            tree[relative] = normalise(text, root).splitlines()
    return tree


def mask_stdout(text: str) -> list[str]:
    lines = []
    for line in text.splitlines():
        line = re.sub(r" +\d+\.\d+ s exit", " T s exit", line)
        line = re.sub(r"  load \S+", "  load L", line)
        if line.startswith("load average"):
            line = "load average"
        elif line.startswith("machine: "):
            line = re.sub(r"; .*", "; <host>", line)
        elif line.startswith("|") or "median" in line or "running: max" in line:
            line = numbers(line)
        lines.append(line)
    return lines


def calls(log: Path, root: Path) -> list[dict]:
    if not log.exists():
        return []
    records = []
    for line in log.read_text().splitlines():
        record = json.loads(normalise(line, root))
        # Readiness polls repeat as often as startup takes; keep one.
        if records and record == records[-1] and record["args"][:2] == ["status", "--json"]:
            continue
        records.append(record)
    # A daemon start races its readiness polls: keep the start, then one poll.
    tidy: list[dict] = []
    for record in records:
        poll = record["args"][:2] == ["status", "--json"]
        if poll and tidy and tidy[-1]["args"][:1] == ["serve"]:
            continue
        if record["args"][:1] == ["serve"]:
            while tidy and tidy[-1]["args"][:2] == ["status", "--json"] and tidy[-1]["env"] == record["env"]:
                tidy.pop()
            tidy += [record, dict(record, args=["status", "--json"])]
            continue
        tidy.append(record)
    return tidy


class PerfReal(unittest.TestCase):
    maxDiff = None
    golden: dict = {}
    recorded: dict = {}

    @classmethod
    def setUpClass(cls) -> None:
        cls.golden = json.loads(GOLDEN.read_text()) if GOLDEN.exists() else {}

    @classmethod
    def tearDownClass(cls) -> None:
        if RECORD:
            golden = dict(cls.golden, **cls.recorded)
            GOLDEN.parent.mkdir(exist_ok=True)
            GOLDEN.write_text(json.dumps(dict(sorted(golden.items())), indent=1) + "\n")

    def scenario(self, name: str, args: list[str], env: dict[str, str] | None = None,
                 fork: bool = False, tools: tuple[str, ...] = TOOLS) -> dict:
        with tempfile.TemporaryDirectory(prefix="pr-") as temporary:
            root = Path(temporary).resolve()
            bin_dir = root / "bin"
            install_tools(bin_dir, tools)
            corpus = make_corpus(root)
            home = root / "home"
            home.mkdir()
            base = {key: os.environ[key] for key in ("LANG", "LC_ALL", "TMPDIR") if key in os.environ}
            base.update(PATH=os.pathsep.join([str(bin_dir), "/usr/bin", "/bin"]), HOME=str(home),
                        PERF_FAKE_LOG=str(root / "calls.jsonl"), PERF_FAKE_ROOT=str(root),
                        SAIL_PERF_CORPUS=str(corpus), SAIL_PERF_OUT=str(root / "out"),
                        SAIL_PERF_SETTLE="0", SAIL_PERF_MACHINE="test machine",
                        SAIL_CACHE_DIR="/inherited/cache", SAIL_EXPLAIN="inherited")
            if fork:
                install_tools(root / "fork", ("cargo-verus", "verus"))
                (root / "fork/z3").write_text("#!/bin/sh\nexit 0\n")
                (root / "fork/z3").chmod(0o755)
                (root / "fork/version.txt").write_text("   fork 7d82994 test\n")
                install_tools(root / "baseline", ("cargo-verus",))
                base.update(SAIL_PERF_FORK=str(root / "fork"), SAIL_PERF_BASELINE=str(root / "baseline"))
            base.update(env or {})
            command = [str(SCRIPT), *args]
            if SCRIPT.suffix == ".py":
                command = [sys.executable, *command]
            result = subprocess.run(command, cwd=root, env=base, capture_output=True, text=True, timeout=600,
                                    stdin=subprocess.DEVNULL)
            out = root / "out"
            snap = {"exit": result.returncode,
                    "stdout": mask_stdout(normalise(result.stdout, root)),
                    "stderr": normalise(result.stderr, root).splitlines(),
                    "tree": snapshot_tree(out, root) if out.exists() else None,
                    "calls": calls(root / "calls.jsonl", root)}
        if RECORD:
            type(self).recorded[name] = snap
        return snap

    def check(self, name: str, snap: dict) -> None:
        if RECORD:
            return
        self.assertIn(name, self.golden, "no recorded snapshot; run with PERF_TEST_RECORD=1")
        expected = self.golden[name]
        for key in ("exit", "stderr", "stdout", "calls"):
            self.assertEqual(snap[key], expected[key], f"{name}: {key}")
        self.assertEqual(snap["tree"], expected["tree"], f"{name}: tree")

    def test_vest_every_mode(self) -> None:
        snap = self.scenario("vest-modes", ["run", "vest", "1"], fork=True, env={
            "SAIL_PERF_MODES": "plain sail incremental fork-plain fork-sail fork-shim",
            "SAIL_PERF_UNCHANGED": "2", "SAIL_PERF_NOREPLAY": "1", "SAIL_PERF_NOOPS": "1",
            "SAIL_PERF_REVERT": "body-early fix", "SAIL_PERF_VERUS_BUILD": "/owned/runtime",
            "SAIL_PERF_EDITS": "catalog body-early comment-top lemma-mid spec-wide fail fix",
            "SAIL_PERF_VERUS_ARGS": "--rlimit 100"})
        self.assertEqual(snap["exit"], 0, snap["stderr"])
        self.check("vest-modes", snap)

    def test_vest_rotation_diagnostics_without_memory(self) -> None:
        snap = self.scenario("vest-rotation", ["run", "vest", "2"], env={
            "SAIL_PERF_EDITS": "body-late fail", "SAIL_PERF_NOOPS": "2", "SAIL_PERF_REVERT": "1",
            "SAIL_PERF_DIAG": "1", "SAIL_PERF_MEMORY": "0", "SAIL_PERF_BACKGROUND_PREPARE": "0",
            "SAIL_PERF_VERUS_TIMES": "0"})
        self.assertEqual(snap["exit"], 0, snap["stderr"])
        self.check("vest-rotation", snap)

    def test_anvil_partial(self) -> None:
        snap = self.scenario("anvil-partial", ["run", "anvil", "1"], env={
            "SAIL_PERF_EDITS": "body-early spec-wide fail", "SAIL_PERF_NOOPS": "0"})
        self.assertEqual(snap["exit"], 0, snap["stderr"])
        self.check("anvil-partial", snap)

    def test_det(self) -> None:
        snap = self.scenario("vest-det", ["det", "vest", "2"], fork=True,
                             env={"SAIL_PERF_EDITS": "comment-top fail"})
        self.assertEqual(snap["exit"], 0, snap["stderr"])
        self.check("vest-det", snap)

    def test_refusals(self) -> None:
        cases = {
            "usage": ([], {}), "bad-count": (["run", "vest", "x"], {}),
            "zero-count": (["run", "vest", "0"], {}), "unknown-project": (["run", "nope"], {}),
            "unknown-edit": (["run", "vest"], {"SAIL_PERF_EDITS": "body-early nope"}),
            "unknown-mode": (["run", "vest"], {"SAIL_PERF_MODES": "plain bogus"}),
            "fork-mode": (["run", "vest"], {"SAIL_PERF_MODES": "fork-plain"}),
            "times": (["run", "vest"], {"SAIL_PERF_VERUS_TIMES": "2"}),
            "vstd": (["run", "vest"], {"SAIL_PERF_VSTD": "git"}),
            "prepare": (["run", "vest"], {"SAIL_PERF_BACKGROUND_PREPARE": "yes"}),
            "catalogue": (["run", "vest"], {"SAIL_PERF_CATALOGUE": "other"}),
            "relative-cli": (["run", "vest"], {"SAIL_PERF_FORK_SAIL": "bin/sail"}),
            "registry-lock": (["run", "vest"], {"SAIL_PERF_VSTD": "registry"}),
        }
        for case, (args, env) in cases.items():
            with self.subTest(case=case):
                snap = self.scenario(f"refuse-{case}", args, env=env)
                snap.pop("tree")
                if RECORD:
                    type(self).recorded[f"refuse-{case}"] = snap
                    continue
                expected = dict(self.golden[f"refuse-{case}"])
                expected.pop("tree", None)
                if case == "usage":
                    # The usage text is the module docstring now; the status stays.
                    self.assertEqual(snap["exit"], expected["exit"])
                    self.assertTrue(snap["stdout"])
                    continue
                self.assertEqual(snap, expected)

    def test_missing_tool(self) -> None:
        snap = self.scenario("refuse-missing-tool", ["run", "vest"],
                             tools=("sail", "sail-z3", "cargo", "cargo-verus", "verus"))
        self.check("refuse-missing-tool", snap)

    def test_report_reprints_tables(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            row = ["1", "plain", "cold", "1.5", "0", "0", "0", "0", "0", "0", "0", "0"] + ["NA"] * 6 + \
                  ["0/0", "NA", "NA", "NA"]
            Path(temporary, "results.tsv").write_text("\t".join(row) + "\n")
            command = [str(SCRIPT), "report", temporary]
            if SCRIPT.suffix == ".py":
                command = [sys.executable, *command]
            result = subprocess.run(command, capture_output=True, text=True, timeout=60)
            expected = subprocess.run([sys.executable, str(HERE / "perf-real-report.py"), temporary],
                                      capture_output=True, text=True, timeout=60)
            self.assertEqual((result.returncode, result.stdout), (expected.returncode, expected.stdout))


class Edits(unittest.TestCase):
    """The source edits on their own, including `spec`, which no project table uses."""

    def setUp(self) -> None:
        import importlib.util
        spec = importlib.util.spec_from_file_location("perf_real", HERE / "perf-real.py")
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)

    def test_spec_wraps_the_body_and_adds_the_conjunct_above_attributes(self) -> None:
        src = b"// a\n#[verifier::opaque]\npub open spec fn p(x: int) -> bool {\n    x > 0 // {\n}\n"
        self.assertEqual(self.module.edit_source(src, "spec", "3"),
                         b"pub open spec fn sail_perf_true() -> bool {\n    true\n}\n\n// a\n#[verifier::opaque]\n"
                         b"pub open spec fn p(x: int) -> bool { sail_perf_true() && ({\n    x > 0 // {\n})}\n")

    def test_body_skips_brackets_parentheses_and_comments(self) -> None:
        src = b"fn f(a: [u8; 2]) -> (r: u8) // {\n    ensures r == a[0],\n{\n    a[0]\n}\n"
        self.assertEqual(self.module.edit_source(src, "fail", "1"),
                         b"fn f(a: [u8; 2]) -> (r: u8) // {\n    ensures r == a[0],\n{ assert(1 + 1 == 3);\n"
                         b"    a[0]\n}\n")

    def test_refusals(self) -> None:
        with self.assertRaisesRegex(self.module.EditError, "no fn at line 1"):
            self.module.edit_source(b"// nothing\nfn f() {}\n", "body", "1")
        with self.assertRaisesRegex(self.module.EditError, "rename: x used once"):
            self.module.edit_source(b"fn f(x: int) {}\n", "rename", "1")
        with self.assertRaisesRegex(self.module.EditError, "catalog: 0 matches"):
            self.module.edit_source(b"fn f() {}\n", "catalog", "0")


if __name__ == "__main__":
    unittest.main()
