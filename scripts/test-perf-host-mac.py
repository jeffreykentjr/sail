#!/usr/bin/env python3
"""Exercise EC2 Mac host allocation, release scheduling, teardown and status with fake tools.

A fake ``aws`` answers each operation from a response table and logs its
argv; fake ``curl``, ``ssh`` and ``sleep`` stand in for the network. The
state directory is ``$HOME/.sail-perf`` under a temporary HOME. Offline.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("perf-host-mac.py")
COMMAND = [sys.executable]

FAKE_AWS = '''#!{python}
import json, os, pathlib, sys
args = sys.argv[1:]
if args[:1] == ["ec2"]:
    operation = args[3]
    if operation == "wait":
        operation += " " + args[4]
else:
    operation = args[0] + " " + args[1]
with open(os.environ["MAC_TEST_CALLS"], "a") as log:
    log.write(json.dumps(args) + "\\n")
path = pathlib.Path(os.environ["MAC_TEST_RESPONSES"])
responses = json.loads(path.read_text())
rows = responses.get(operation, [])
if not rows:
    print("Unexpected fake AWS command: " + operation, file=sys.stderr)
    sys.exit(99)
row = rows.pop(0)
path.write_text(json.dumps(responses))
print(row.get("out", ""), end="")
sys.exit(row.get("status", 0))
'''


def row(out: str = "", status: int = 0) -> dict:
    return {"out": out, "status": status}


def launch(**overrides: list) -> dict:
    responses = {
        "describe-instance-type-offerings": [row("us-east-1a\tus-east-1b\n")],
        "allocate-hosts": [row(status=254), row("h-new\n")],
        "describe-hosts": [row("2026-12-01T10:00:00.000Z\n")],
        "sts get-caller-identity": [row("123456789012\n")],
        "iam get-role": [row(status=254)],
        "iam create-role": [row("{}\n")],
        "iam put-role-policy": [row()],
        "scheduler create-schedule-group": [row("{}\n")],
        "scheduler create-schedule": [row("{}\n")],
        "scheduler get-schedule": [row("sail-mac-release-h-new\tat(2026-12-02T10:10:00)\tENABLED\tDELETE\n")],
        "describe-images": [row("ami-mac\n")],
        "describe-vpcs": [row("vpc-1\n")],
        "describe-subnets": [row("subnet-1\n")],
        "create-key-pair": [row("PRIVATE KEY\n")],
        "create-security-group": [row("sg-mac\n")],
        "authorize-security-group-ingress": [row("{}\n")],
        "run-instances": [row("i-mac\n")],
        "wait instance-running": [row()],
        "describe-instances": [row("198.51.100.20\n")],
    }
    responses.update(overrides)
    return responses


class MacHost(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="sail-perf-mac-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.state = self.home / ".sail-perf"
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.tool("aws", FAKE_AWS.format(python=sys.executable))
        self.tool("curl", "#!/bin/sh\necho 198.51.100.9\n")
        self.tool("sleep", "#!/bin/sh\nexit 0\n")
        self.ssh_log = self.root / "ssh.log"
        self.tool("ssh", f'#!/bin/sh\nprintf "%s\\n" "$@" >>"{self.ssh_log}"\necho --- >>"{self.ssh_log}"\nexit 0\n')
        self.calls_path = self.root / "calls.jsonl"
        self.responses = self.root / "responses.json"

    def tool(self, name: str, text: str) -> None:
        (self.bin / name).write_text(text)
        (self.bin / name).chmod(0o755)

    def run_mac(self, responses: dict, *command: str, **extra: str) -> tuple[subprocess.CompletedProcess[str], list]:
        self.responses.write_text(json.dumps(responses))
        self.calls_path.unlink(missing_ok=True)
        env = {key: value for key, value in os.environ.items()
               if key not in ("AWS_REGION", "SAIL_PERF_SSH_CONFIG", "SAIL_MAC_AMI", "SAIL_MAC_INSTANCE_TYPE")}
        env.update(PATH=f"{self.bin}:{env['PATH']}", HOME=str(self.home), MAC_TEST_CALLS=str(self.calls_path),
                   MAC_TEST_RESPONSES=str(self.responses), SAIL_PERF_POLL_SECONDS="0", **extra)
        result = subprocess.run([*COMMAND, str(SCRIPT), *command], env=env, text=True, capture_output=True,
                                timeout=60)
        calls = [json.loads(line) for line in self.calls_path.read_text().splitlines()] \
            if self.calls_path.exists() else []
        return result, calls

    def env(self) -> dict[str, str]:
        return dict(line.split("=", 1) for line in (self.state / "mac.env").read_text().splitlines())

    @staticmethod
    def find(calls: list, *prefix: str) -> list[str]:
        found = [call for call in calls if call[:len(prefix)] == list(prefix)
                 or (call[:1] == ["ec2"] and call[3:3 + len(prefix)] == list(prefix))]
        assert len(found) == 1, (prefix, found)
        return found[0]

    def test_up_allocates_schedules_and_launches(self) -> None:
        result, calls = self.run_mac(launch(), "up", "mac")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("mac ready: i-mac 198.51.100.20 on h-new (release scheduled for 2026-12-02T10:10:00Z)",
                      result.stdout)
        self.assertIn("no mac-m4.metal capacity in us-east-1a", result.stderr)
        allocations = [call for call in calls if call[3:4] == ["allocate-hosts"]]
        self.assertEqual([call[call.index("--availability-zone") + 1] for call in allocations],
                         ["us-east-1a", "us-east-1b"])
        self.assertIn("ResourceType=dedicated-host,Tags=[{Key=Project,Value=sail},{Key=Lane,Value=mac}]",
                      allocations[1])
        trust = json.loads(self.find(calls, "iam", "create-role")[-1])
        self.assertEqual(trust["Statement"][0]["Condition"], {"StringEquals": {"aws:SourceAccount": "123456789012"}})
        policy = self.find(calls, "iam", "put-role-policy")
        self.assertEqual(policy[policy.index("--policy-document") + 1],
                         '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Action":"ec2:ReleaseHosts",'
                         '"Resource":"arn:aws:ec2:us-east-1:123456789012:dedicated-host/h-new"}]}')
        schedule = self.find(calls, "scheduler", "create-schedule")
        self.assertEqual(schedule[schedule.index("--schedule-expression") + 1], "at(2026-12-02T10:10:00)")
        self.assertEqual(schedule[schedule.index("--name") + 1], "sail-mac-release-h-new")
        self.assertEqual(schedule[schedule.index("--target") + 1],
                         '{"Arn":"arn:aws:scheduler:::aws-sdk:ec2:releaseHosts",'
                         '"RoleArn":"arn:aws:iam::123456789012:role/sail-mac-release",'
                         '"Input":"{\\\\"HostIds\\\\":[\\\\"h-new\\\\"]}",'
                         '"RetryPolicy":{"MaximumRetryAttempts":185,"MaximumEventAgeInSeconds":86400}}'
                         .replace("\\\\", "\\"))
        run = self.find(calls, "run-instances")
        self.assertIn("HostId=h-new,Tenancy=host", run)
        self.assertEqual(run[run.index("--subnet-id") + 1], "subnet-1")
        subnets = self.find(calls, "describe-subnets")
        self.assertIn("Name=availability-zone,Values=us-east-1b", subnets)
        self.assertEqual(self.env(), {
            "host": "h-new", "az": "us-east-1b", "allocated": "2026-12-01T10:00:00.000Z", "role": "sail-mac-release",
            "schedule_group": "sail-mac", "schedule": "sail-mac-release-h-new", "release_at": "2026-12-02T10:10:00Z",
            "id": "i-mac", "sg": "sg-mac", "key": "sail-mac", "ami": "ami-mac", "addr": "198.51.100.20"})
        self.assertEqual((self.state / "mac.pem").read_text(), "PRIVATE KEY\n")
        self.assertEqual((self.state / "mac.pem").stat().st_mode & 0o777, 0o600)
        ssh = [call.strip("\n").split("\n") for call in self.ssh_log.read_text().split("---\n") if call.strip()]
        self.assertEqual([call[-2:] for call in ssh][0], ["ec2-user@198.51.100.20", "true"])
        self.assertIn("diskutil apfs resizeContainer", ssh[1][-1])

    def test_existing_host_and_role_are_reused(self) -> None:
        self.state.mkdir()
        (self.state / "mac.env").write_text("host=h-old\naz=us-east-1c\nallocated=x\nrole=r\nschedule_group=g\n"
                                            "schedule=s\nrelease_at=2026-12-02T00:00:00Z\nid=\nsg=\nkey=\naddr=\n")
        responses = launch()
        result, calls = self.run_mac(responses, "up", "mac", SAIL_MAC_AMI="ami-pinned")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(any(call[3:4] == ["allocate-hosts"] or call[:1] in (["iam"], ["scheduler"])
                             for call in calls), calls)
        self.assertFalse(any(call[3:4] == ["describe-images"] for call in calls))
        self.assertIn("HostId=h-old,Tenancy=host", self.find(calls, "run-instances"))
        self.assertEqual(self.env()["ami"], "ami-pinned")
        result, calls = self.run_mac({}, "up", "mac")
        self.assertEqual(result.returncode, 1)
        self.assertIn("lane mac already has instance i-mac", result.stderr)

    def test_no_capacity_anywhere(self) -> None:
        responses = launch(**{"allocate-hosts": [row(status=254), row(status=254)]})
        result, calls = self.run_mac(responses, "up", "mac")
        self.assertEqual(result.returncode, 1)
        self.assertIn("could not allocate a mac-m4.metal host", result.stderr)
        self.assertFalse((self.state / "mac.env").exists())

    def test_down_terminates_and_keeps_the_host_record(self) -> None:
        self.run_mac(launch(), "up", "mac")
        responses = {"terminate-instances": [row("{}\n")],
                     "describe-instances": [row("shutting-down\n"), row("terminated\n")],
                     "delete-key-pair": [row()], "delete-security-group": [row()]}
        result, calls = self.run_mac(responses, "down", "mac")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([call[3] for call in calls], ["terminate-instances", "describe-instances",
                                                       "describe-instances", "delete-key-pair",
                                                       "delete-security-group"])
        self.assertIn("mac: instance i-mac terminated by ", result.stdout)
        self.assertIn("aws iam delete-role --role-name sail-mac-release", result.stdout)
        self.assertIn(f"rm -f {self.state}/mac.env", result.stdout)
        self.assertEqual(self.env(), {
            "host": "h-new", "az": "us-east-1b", "allocated": "2026-12-01T10:00:00.000Z", "role": "sail-mac-release",
            "schedule_group": "sail-mac", "schedule": "sail-mac-release-h-new", "release_at": "2026-12-02T10:10:00Z",
            "id": "", "sg": "", "key": "", "addr": "198.51.100.20"})
        self.assertFalse((self.state / "mac.pem").exists())

    def test_down_keeps_an_unterminated_instance(self) -> None:
        self.run_mac(launch(), "up", "mac")
        responses = {"terminate-instances": [row(status=254)], "describe-instances": [row("running\n")] * 120,
                     "delete-key-pair": [row()]}
        result, calls = self.run_mac(responses, "down", "mac")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("mac: instance i-mac is still running; run:", result.stderr)
        self.assertNotIn("delete-security-group", [call[3] for call in calls])
        self.assertEqual((self.env()["id"], self.env()["sg"], self.env()["key"]), ("i-mac", "sg-mac", ""))
        self.assertTrue((self.state / "mac.pem").exists())

    def test_status_and_usage(self) -> None:
        self.run_mac(launch(), "up", "mac")
        result, calls = self.run_mac({"describe-hosts": [row("h-new\tavailable\n")],
                                      "scheduler get-schedule": [row(status=254)]}, "status", "mac")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "h-new\tavailable\nschedule sail-mac-release-h-new: gone (fired or deleted)\n")
        self.assertEqual(calls[1][:7], ["scheduler", "get-schedule", "--region", "us-east-1", "--group-name",
                                        "sail-mac", "--name"])
        for args in ((), ("bogus",), ("up",)):
            result, _ = self.run_mac({}, *args)
            self.assertEqual(result.returncode, 2, args)
            self.assertIn("EC2 Mac (Apple silicon) hosts", result.stdout)
        result, _ = self.run_mac({}, "up", "Bad_Lane")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stderr, "lane must be [a-z0-9-]\n")
        result, _ = self.run_mac({}, "status", "none")
        self.assertEqual(result.returncode, 1)
        self.assertIn("no host for lane none", result.stderr)


if __name__ == "__main__":
    unittest.main()
