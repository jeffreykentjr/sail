#!/usr/bin/env python3
"""Real MCP client smoke test: the pinned Claude Code CLI must list sail's tools.

    ci/test-claude-code.py SAIL

Registers `sail mcp` with the pinned Claude Code CLI (ci/Dockerfile) exactly
as docs/mcp.md says, then has Claude Code list its tools. Claude Code opens
with `server/discover` on revision 2026-07-28 and rejects a `tools/list`
result it cannot validate, so this fails if Sail's list results stop
satisfying it. No credentials or model calls are needed: Claude Code runs
with a fresh, credential-free configuration. The server is registered
through a recording wrapper, so the check also reads the traffic rather than
the listing's wording alone. Exit status 0 when the tools were listed.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# The recording wrapper: copies Claude Code's requests to in.jsonl and
# sail's replies to out.jsonl, line by line, while relaying both.
WRAPPER = '''#!{python}
import subprocess, sys, threading
sail = subprocess.Popen([{sail!r}, "mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
def relay(source, sink, record):
    with open(record, "ab") as log:
        for line in iter(source.readline, b""):
            log.write(line)
            log.flush()
            sink.write(line)
            sink.flush()
    sink.close()
replies = threading.Thread(target=relay, args=(sail.stdout, sys.stdout.buffer, {out!r}))
replies.start()
relay(sys.stdin.buffer, sail.stdin, {requests!r})
replies.join()
sys.exit(sail.wait())
'''


def listed(requests_path: Path, replies_path: Path) -> str:
    """The summary line for the last tools/list exchange; AssertionError when it is missing or empty."""
    requests = [json.loads(line) for line in requests_path.read_text().splitlines() if line.strip()]
    replies = {json.dumps(m.get("id")): m for m in map(json.loads, replies_path.read_text().splitlines()) if m}
    lists = [r for r in requests if r.get("method") == "tools/list"]
    assert lists, "Claude Code never asked for tools/list"
    tools = replies[json.dumps(lists[-1]["id"])]["result"]["tools"]
    assert tools, "tools/list returned no tools"
    version = lists[-1]["params"]["_meta"].get("io.modelcontextprotocol/protocolVersion", "legacy")
    return f"claude-code: listed {len(tools)} sail tools on protocol {version}"


def smoke(sail: str, work: Path) -> int:
    (work / "home").mkdir()
    (work / "project").mkdir()
    env = dict(os.environ, HOME=str(work / "home"), CLAUDE_CONFIG_DIR=str(work / "claude"),
               DISABLE_AUTOUPDATER="1", CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1")
    wrapper = work / "sail-mcp"
    wrapper.write_text(WRAPPER.format(python=sys.executable, sail=sail, requests=str(work / "in.jsonl"),
                                      out=str(work / "out.jsonl")))
    wrapper.chmod(0o755)
    project = work / "project"
    subprocess.run(["claude", "mcp", "add", "--transport", "stdio", "sail", "--", str(wrapper)], cwd=project,
                   env=env, stdout=subprocess.DEVNULL, check=True)
    listing = subprocess.run(["claude", "mcp", "list"], cwd=project, env=env, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, check=False).stdout
    print(listing, end="", flush=True)
    if not re.search(r"^sail: .*Connected", listing, re.MULTILINE) or "failed" in listing.lower():
        version = subprocess.run(["claude", "--version"], env=env, stdout=subprocess.PIPE, text=True,
                                 check=False).stdout.strip()
        print(f"claude-code: Claude Code {version} could not list sail's tools", file=sys.stderr)
        return 1
    print(listed(work / "in.jsonl", work / "out.jsonl"))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("sail", help="the sail executable to register")
    args = parser.parse_args(argv)
    if shutil.which("claude") is None:
        print("claude-code: claude is not on PATH", file=sys.stderr)
        return 1
    with tempfile.TemporaryDirectory() as work:
        try:
            return smoke(args.sail, Path(work))
        except subprocess.CalledProcessError as error:
            return error.returncode or 1


if __name__ == "__main__":
    sys.exit(main())
