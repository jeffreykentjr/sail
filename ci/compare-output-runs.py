#!/usr/bin/env python3
"""Compare two kept e2e output runs: ci/test-output.sh against ci/test-output.py.

    ci/compare-output-runs.py SHELL_DIR PYTHON_DIR

Each directory is a SAIL_E2E_OUTPUT_KEEP copy of one run of the same part on
the same build: LABEL.out, LABEL.err and LABEL.rc for every command, and
commands/LABEL.argv, .cwd and .target-dir. Both runs must record the same
labels, argv, directories and target directories (with each run's temporary
work directory written as <work>) and the same exit statuses. Streams are
compared with the work directory and Sail's runtime copy masked, Cargo's
`Finished ... in Ns` timing blanked, runs of `Compiling`/`Checking` lines
sorted, Cargo's lock waits dropped, and, in JSON documents, the fields that name a run, hash its paths or
time it masked. Every difference is
printed; the exit status is 1 when there is one.

Temporary: it exists for the port's same-run parity check and goes with
ci/test-output.sh.
"""

from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from pathlib import Path

# Values that name a run or its temporary paths, or time it.
VOLATILE = re.compile(r"^(run_id|wall_ms|establishing_run|input_revision|times-ms)$|_(ms|micros|unix|at|secs|sha256)$")
RUNTIME = re.compile(r"/tmp/sail-e2e-runtime\.[^/\s]+/")
UNIT = re.compile(r"^\S*\s+(Compiling|Checking)\S* ")


def work_dir(root: Path) -> str:
    """The run's temporary work directory, from the first command's directory."""
    for path in sorted((root / "commands").glob("*.cwd")):
        cwd = path.read_text().strip()
        if "/demo" in cwd:
            return cwd.split("/demo", 1)[0]
        return str(Path(cwd).parent)
    return "\0"


def mask_json(value: object) -> object:
    if isinstance(value, dict):
        return {key: "<masked>" if VOLATILE.search(key) else mask_json(item) for key, item in value.items()}
    if isinstance(value, list):
        return [mask_json(item) for item in value]
    return value


def units_sorted(text: str) -> str:
    """Each run of Cargo's `Compiling`/`Checking` lines in sorted order: a cold
    build's parallel order varies run to run and is never compared."""
    lines, out, block = text.split("\n"), [], []
    for line in lines:
        if UNIT.match(line):
            block.append(line)
            continue
        out += sorted(block)
        block = []
        out.append(line)
    return "\n".join(out + sorted(block))


def normalise(data: bytes, work: str) -> str:
    text = RUNTIME.sub("<runtime>/", data.decode(errors="replace").replace(work, "<work>"))
    text = re.sub(r"(Finished.* in )[0-9.]+s$", r"\1Ns", text, flags=re.M)
    # Lock waits depend on how the two concurrent warm-ups interleave.
    text = re.sub(r"^\S*\s+Blocking\S* waiting for file lock on .*\n", "", text, flags=re.M)
    text = units_sorted(text)
    try:
        return json.dumps(mask_json(json.loads(text)), indent=1, sort_keys=True)
    except ValueError:
        return text


def files(root: Path) -> set[str]:
    return {str(path.relative_to(root)) for path in root.rglob("*") if path.is_file()}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("shell", type=Path, help="the shell harness's kept run")
    parser.add_argument("python", type=Path, help="the Python harness's kept run")
    args = parser.parse_args(argv)
    works = work_dir(args.shell), work_dir(args.python)
    names = files(args.shell), files(args.python)
    differences = 0
    for name in sorted(names[0] ^ names[1]):
        print(f"only in {'shell' if name in names[0] else 'python'}: {name}")
        differences += 1
    for name in sorted(names[0] & names[1]):
        expected = normalise((args.shell / name).read_bytes(), works[0])
        actual = normalise((args.python / name).read_bytes(), works[1])
        if expected != actual:
            differences += 1
            print(f"differs: {name}")
            sys.stdout.writelines(list(difflib.unified_diff(expected.splitlines(keepends=True),
                                                            actual.splitlines(keepends=True),
                                                            "shell/" + name, "python/" + name))[:60])
    labels = len([n for n in names[0] if n.endswith(".rc")])
    print(f"compared {len(names[0] & names[1])} files ({labels} commands): {differences} difference(s)")
    return 1 if differences else 0


if __name__ == "__main__":
    sys.exit(main())
