#!/usr/bin/env python3
"""Tests for ci/test-claude-code.py with a fake ``claude`` and ``sail``. Offline.

The fake ``claude`` keeps the registered server command, and on ``mcp list``
starts it, sends ``tools/list`` and prints Claude Code's status line; the fake
``sail mcp`` answers. Each case breaks one side.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COMMAND = [sys.executable, str(ROOT / "ci/test-claude-code.py")]

FAKE_CLAUDE = """#!{python}
import json, os, subprocess, sys
from pathlib import Path
args = sys.argv[1:]
behaviour = json.loads(os.environ.get("CLAUDE_TEST_BEHAVIOUR", "{{}}"))
config = Path(os.environ["CLAUDE_CONFIG_DIR"]) / "servers.json"
with open(os.environ["CLAUDE_TEST_LOG"], "a") as log:
    log.write(json.dumps({{"args": args, "cwd": os.getcwd(), "home": os.environ["HOME"],
        "config": os.environ["CLAUDE_CONFIG_DIR"], "autoupdater": os.environ.get("DISABLE_AUTOUPDATER"),
        "traffic": os.environ.get("CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC")}}) + "\\n")
if args == ["--version"]:
    print("9.9.9 (Claude Code)")
elif args[:2] == ["mcp", "add"]:
    config.parent.mkdir(parents=True, exist_ok=True)
    config.write_text(json.dumps(args[args.index("--") + 1:]))
    print("Added stdio MCP server sail")
elif args[:2] == ["mcp", "list"]:
    command = json.loads(config.read_text())
    server = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    meta = {{"io.modelcontextprotocol/protocolVersion": "2026-07-28"}}
    server.stdin.write(json.dumps({{"jsonrpc": "2.0", "id": 1, "method": "server/discover"}}) + "\\n")
    server.stdin.write(json.dumps({{"jsonrpc": "2.0", "id": 2, "method": "tools/list",
                                    "params": {{"_meta": meta}}}}) + "\\n")
    server.stdin.flush()
    replies = [json.loads(server.stdout.readline()) for _ in range(2)]
    server.stdin.close()
    server.wait()
    print("Checking MCP server health...", file=sys.stderr)
    status = behaviour.get("status", "Connected")
    print(f"sail: {{' '.join(command)}} - ✓ {{status}}")
"""

FAKE_SAIL = """#!{python}
import json, os, sys
behaviour = json.loads(os.environ.get("CLAUDE_TEST_BEHAVIOUR", "{{}}"))
assert sys.argv[1:] == ["mcp"], sys.argv
for line in sys.stdin:
    request = json.loads(line)
    if request["method"] == "tools/list":
        result = {{"tools": behaviour.get("tools", [{{"name": "verify"}}, {{"name": "status"}}])}}
    else:
        result = {{}}
    print(json.dumps({{"jsonrpc": "2.0", "id": request["id"], "result": result}}), flush=True)
"""


class ClaudeCodeTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="sail-claude-code-")
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        tools = self.base / "tools"
        tools.mkdir()
        (tools / "claude").write_text(FAKE_CLAUDE.format(python=sys.executable))
        (tools / "claude").chmod(0o755)
        self.sail = self.base / "sail"
        self.sail.write_text(FAKE_SAIL.format(python=sys.executable))
        self.sail.chmod(0o755)
        self.log = self.base / "log.jsonl"
        self.env = dict(os.environ, PATH=os.pathsep.join([str(tools), os.environ["PATH"]]),
                        CLAUDE_TEST_LOG=str(self.log))

    def smoke(self, *args: str, **behaviour: object) -> subprocess.CompletedProcess[str]:
        env = dict(self.env, CLAUDE_TEST_BEHAVIOUR=json.dumps(behaviour))
        return subprocess.run([*COMMAND, *(args or (str(self.sail),))], cwd=self.base, env=env,
                              capture_output=True, text=True, check=False, timeout=60)

    def calls(self) -> list[dict]:
        return [json.loads(line) for line in self.log.read_text().splitlines()]

    def test_lists_the_tools(self) -> None:
        result = self.smoke()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(result.stdout.endswith("claude-code: listed 2 sail tools on protocol 2026-07-28\n"),
                        result.stdout)
        self.assertIn("Connected", result.stdout)
        add, listing = self.calls()
        self.assertEqual(add["args"][:5], ["mcp", "add", "--transport", "stdio", "sail"])
        self.assertEqual(add["args"][5], "--")
        self.assertEqual(len(add["args"]), 7)
        self.assertEqual(listing["args"], ["mcp", "list"])
        for call in (add, listing):
            work = Path(call["home"]).parent
            self.assertEqual(Path(call["cwd"]), work / "project")
            self.assertEqual(Path(call["config"]), work / "claude")
            self.assertEqual((call["autoupdater"], call["traffic"]), ("1", "1"))
        self.assertFalse(work.exists(), "the work directory is removed")

    def test_failures(self) -> None:
        for behaviour in ({"status": "Failed to connect"}, {"tools": []}):
            self.log.write_text("")
            result = self.smoke(**behaviour)
            self.assertNotEqual(result.returncode, 0, behaviour)
        self.assertIn("claude-code: Claude Code 9.9.9 (Claude Code) could not list sail's tools",
                      self.smoke(status="Failed to connect").stderr)

    def test_requires_claude_and_sail(self) -> None:
        env = dict(self.env, PATH="/nonexistent")
        result = subprocess.run([*COMMAND, str(self.sail)], env=env, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 1)
        self.assertIn("claude-code: claude is not on PATH", result.stderr)
        result = subprocess.run(COMMAND, env=self.env, capture_output=True, text=True, check=False)
        self.assertNotEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
