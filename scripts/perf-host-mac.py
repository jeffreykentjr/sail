#!/usr/bin/env python3
"""EC2 Mac (Apple silicon) hosts for clean macOS measurements (ADR 0038).

  scripts/perf-host-mac.py up LANE [AZ]        allocate a mac-m4.metal dedicated host,
                                               schedule its release, launch macOS on it
  scripts/perf-host-mac.py sync LANE           copy this checkout to ~/sail
  scripts/perf-host-mac.py run LANE CMD...     run CMD in ~/sail
  scripts/perf-host-mac.py ssh LANE [CMD...]   plain ssh
  scripts/perf-host-mac.py down LANE           terminate; delete key and security group
  scripts/perf-host-mac.py status LANE         host, instance and release schedule

Apple's licence makes a Mac dedicated host billable for at least 24 hours,
and AWS refuses to release it earlier. `up` therefore schedules the release
on the AWS side, so it happens even if this machine is off: an EventBridge
Scheduler one-time schedule at allocation + 24 h 10 min calls
ec2:ReleaseHosts through the role sail-LANE-release, which may release
only that host, and deletes itself after it runs. `down` terminates the
instance at once; the host, its schedule and the role stay until the
release fires, and `down` prints the role's cleanup commands for after that.
Everything is tagged Project=sail, Lane=LANE. State lives in ~/.sail-perf/LANE.*.

AWS_REGION (default us-east-1), SAIL_MAC_INSTANCE_TYPE (mac-m4.metal),
SAIL_MAC_AMI (newest amzn-ec2-macos arm64 image) and SAIL_PERF_SSH_CONFIG
(an ssh -F file) select the rest. Calls the aws CLI, curl, ssh and
scripts/sync-native-checkout.py. Exit status: 2 for usage, 1 for a refusal,
otherwise the failing command's own status.
"""

from __future__ import annotations

import datetime
import json
import os
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path
from typing import NoReturn

HERE = Path(__file__).resolve().parent
NAME = "scripts/perf-host-mac.py"
LANE = re.compile(r"[a-z0-9-]+")
GROW_APFS = ('PDISK=$(diskutil list physical external | head -n1 | cut -d" " -f1); '
             'APFSCONT=$(diskutil list physical external | grep Apple_APFS | tr -s " " | cut -d" " -f8); '
             'yes | sudo diskutil repairDisk $PDISK >/dev/null 2>&1; '
             'sudo diskutil apfs resizeContainer $APFSCONT 0 >/dev/null 2>&1; df -h / | tail -1')
DOWN_FIELDS = ("host", "az", "allocated", "role", "schedule_group", "schedule", "release_at", "id", "sg", "key",
               "addr")


class Exit(Exception):
    """End the command with ``code``."""

    def __init__(self, code: int) -> None:
        super().__init__(code)
        self.code = code


def fail(message: str, code: int = 1) -> NoReturn:
    print(message, file=sys.stderr, flush=True)
    raise Exit(code)


def usage() -> NoReturn:
    print(__doc__.split("\n\nAWS_REGION (default")[0])
    raise Exit(2)


def poll_seconds(default: float) -> float:
    """Seconds between polls; SAIL_PERF_POLL_SECONDS overrides (tests set 0)."""
    value = os.environ.get("SAIL_PERF_POLL_SECONDS")
    return float(value) if value else default


def utc_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def release_time(allocated: str) -> str:
    """Allocation + 24 h 10 min, as the scheduler's at() wants it (UTC, no zone)."""
    start = datetime.datetime.fromisoformat(allocated.replace("Z", "+00:00"))
    return (start + datetime.timedelta(hours=24, minutes=10)).strftime("%Y-%m-%dT%H:%M:%S")


class MacHosts:
    def __init__(self) -> None:
        self.region = os.environ.get("AWS_REGION") or "us-east-1"
        self.state_dir = Path.home() / ".sail-perf"
        self.type = os.environ.get("SAIL_MAC_INSTANCE_TYPE") or "mac-m4.metal"
        self.state: dict[str, str] = {}

    def run_aws(self, *args: str, stdout: int | None = subprocess.PIPE, stderr: int | None = None,
                check: bool = True) -> str:
        sys.stdout.flush()
        result = subprocess.run(["aws", *args], text=True, stdout=stdout, stderr=stderr, check=False)
        if check and result.returncode != 0:
            raise Exit(result.returncode)
        return (result.stdout or "").rstrip("\n")

    def ec2(self, *args: str, **kwargs: object) -> str:
        return self.run_aws("ec2", "--region", self.region, *args, **kwargs)  # type: ignore[arg-type]

    def env_file(self, lane: str) -> Path:
        return self.state_dir / f"{lane}.env"

    def load(self, lane: str) -> None:
        for line in self.env_file(lane).read_text().splitlines():
            if "=" in line:
                key, value = line.split("=", 1)
                try:
                    words = shlex.split(value)
                except ValueError:
                    words = [value]
                self.state[key] = " ".join(words) if words else ""

    def host_of(self, lane: str) -> dict[str, str]:
        if not self.env_file(lane).is_file():
            fail(f"no host for lane {lane} (run: {NAME} up {lane})")
        self.load(lane)
        return self.state

    def append(self, lane: str, text: str) -> None:
        with self.env_file(lane).open("a") as handle:
            handle.write(text)

    @staticmethod
    def require_lane(args: list[str]) -> str:
        if not args or not args[0]:
            usage()
        if not LANE.fullmatch(args[0]):
            fail("lane must be [a-z0-9-]", 2)
        return args[0]

    def ssh_args(self, lane: str) -> list[str]:
        config = os.environ.get("SAIL_PERF_SSH_CONFIG", "")
        return [*(["-F", config] if config else []), "-i", str(self.state_dir / f"{lane}.pem"), "-o",
                "StrictHostKeyChecking=accept-new", "-o",
                f"UserKnownHostsFile={self.state_dir / f'{lane}.known_hosts'}", "-o", "ServerAliveInterval=30",
                "-o", "ConnectTimeout=10"]

    def ssh_command(self, lane: str) -> str:
        """The sync helper splits these single-quoted arguments."""
        command = "ssh"
        for arg in self.ssh_args(lane):
            if "'" in arg:
                fail(f"ssh option contains a single quote: {arg}", 2)
            command += f" '{arg}'"
        return command

    @staticmethod
    def tags(lane: str) -> str:
        return f"{{Key=Project,Value=sail}},{{Key=Lane,Value={lane}}}"

    # --- up ------------------------------------------------------------------------------

    def schedule_release(self, lane: str, host: str, allocated: str) -> None:
        account = self.run_aws("sts", "get-caller-identity", "--query", "Account", "--output", "text")
        role = f"sail-{lane}-release"
        exists = subprocess.run(["aws", "iam", "get-role", "--role-name", role], stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, check=False).returncode == 0
        if not exists:
            trust = json.dumps({"Version": "2012-10-17", "Statement": [{
                "Effect": "Allow", "Principal": {"Service": "scheduler.amazonaws.com"}, "Action": "sts:AssumeRole",
                "Condition": {"StringEquals": {"aws:SourceAccount": account}}}]}, separators=(",", ":"))
            self.run_aws("iam", "create-role", "--role-name", role, "--tags", "Key=Project,Value=sail",
                         f"Key=Lane,Value={lane}", "--assume-role-policy-document", trust, stdout=subprocess.DEVNULL)
        policy = json.dumps({"Version": "2012-10-17", "Statement": [{
            "Effect": "Allow", "Action": "ec2:ReleaseHosts",
            "Resource": f"arn:aws:ec2:{self.region}:{account}:dedicated-host/{host}"}]}, separators=(",", ":"))
        self.run_aws("iam", "put-role-policy", "--role-name", role, "--policy-name", "release-host",
                     "--policy-document", policy, stdout=None)
        time.sleep(poll_seconds(10))  # IAM propagation before the scheduler validates the role
        at = release_time(allocated)
        group, schedule = f"sail-{lane}", f"sail-{lane}-release-{host}"
        self.run_aws("scheduler", "create-schedule-group", "--region", self.region, "--name", group, "--tags",
                     "Key=Project,Value=sail", f"Key=Lane,Value={lane}", stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, check=False)
        target = json.dumps({"Arn": "arn:aws:scheduler:::aws-sdk:ec2:releaseHosts",
                             "RoleArn": f"arn:aws:iam::{account}:role/{role}",
                             "Input": json.dumps({"HostIds": [host]}, separators=(",", ":")),
                             "RetryPolicy": {"MaximumRetryAttempts": 185, "MaximumEventAgeInSeconds": 86400}},
                            separators=(",", ":"))
        self.run_aws("scheduler", "create-schedule", "--region", self.region, "--group-name", group, "--name",
                     schedule, "--schedule-expression", f"at({at})", "--schedule-expression-timezone", "UTC",
                     "--flexible-time-window", "Mode=OFF", "--action-after-completion", "DELETE", "--target", target,
                     stdout=subprocess.DEVNULL)
        self.append(lane, f"role={role}\nschedule_group={group}\nschedule={schedule}\nrelease_at={at}Z\n")
        self.run_aws("scheduler", "get-schedule", "--region", self.region, "--group-name", group, "--name", schedule,
                     "--query", "[Name,ScheduleExpression,State,ActionAfterCompletion]", "--output", "text",
                     stdout=None)

    def allocate(self, lane: str, want_az: str) -> None:
        if want_az:
            zones = want_az.split()
        else:
            zones = self.ec2("describe-instance-type-offerings", "--location-type", "availability-zone", "--filters",
                             f"Name=instance-type,Values={self.type}", "--query", "InstanceTypeOfferings[].Location",
                             "--output", "text").split()
        host = zone = ""
        for zone in zones:
            result = subprocess.run(["aws", "ec2", "--region", self.region, "allocate-hosts", "--instance-type",
                                     self.type, "--availability-zone", zone, "--quantity", "1", "--tag-specifications",
                                     f"ResourceType=dedicated-host,Tags=[{self.tags(lane)}]", "--query",
                                     "HostIds[0]", "--output", "text"], stdout=subprocess.PIPE,
                                    stderr=subprocess.DEVNULL, text=True, check=False)
            host = result.stdout.strip() if result.returncode == 0 else ""
            if host:
                break
            print(f"no {self.type} capacity in {zone}", file=sys.stderr)
        if not host:
            fail(f"could not allocate a {self.type} host")
        allocated = self.ec2("describe-hosts", "--host-ids", host, "--query", "Hosts[0].AllocationTime", "--output",
                             "text")
        self.env_file(lane).write_text(f"host={host}\naz={zone}\nallocated={allocated}\n")
        print(f"allocated {host} in {zone} at {allocated}", file=sys.stderr, flush=True)
        self.schedule_release(lane, host, allocated)
        self.load(lane)

    def up(self, args: list[str]) -> int:
        lane = self.require_lane(args)
        want_az = args[1] if len(args) > 1 else ""
        name = f"sail-{lane}"
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.state_dir.chmod(0o700)
        if self.env_file(lane).is_file():
            self.load(lane)
        if not self.state.get("host"):
            self.allocate(lane, want_az)
        if self.state.get("id"):
            fail(f"lane {lane} already has instance {self.state['id']}")
        host, zone = self.state["host"], self.state.get("az", "")
        ami = os.environ.get("SAIL_MAC_AMI") or self.ec2(
            "describe-images", "--owners", "amazon", "--filters", "Name=name,Values=amzn-ec2-macos-*-arm64",
            "Name=state,Values=available", "--query", "sort_by(Images,&CreationDate)[-1].ImageId", "--output", "text")
        vpc = self.ec2("describe-vpcs", "--filters", "Name=isDefault,Values=true", "--query", "Vpcs[0].VpcId",
                       "--output", "text")
        subnet = self.ec2("describe-subnets", "--filters", f"Name=vpc-id,Values={vpc}",
                          f"Name=availability-zone,Values={zone}", "Name=default-for-az,Values=true", "--query",
                          "Subnets[0].SubnetId", "--output", "text")
        ip = subprocess.run(["curl", "-fsS", "https://checkip.amazonaws.com"], stdout=subprocess.PIPE, text=True,
                            check=True).stdout.strip()
        pem = self.state_dir / f"{lane}.pem"
        pem.write_text(self.ec2("create-key-pair", "--key-name", name, "--key-type", "ed25519",
                                "--tag-specifications", f"ResourceType=key-pair,Tags=[{self.tags(lane)}]", "--query",
                                "KeyMaterial", "--output", "text") + "\n")
        pem.chmod(0o600)
        sg = self.ec2("create-security-group", "--group-name", name, "--description", f"sail mac host {lane}",
                      "--vpc-id", vpc, "--tag-specifications", f"ResourceType=security-group,Tags=[{self.tags(lane)}]",
                      "--query", "GroupId", "--output", "text")
        self.ec2("authorize-security-group-ingress", "--group-id", sg, "--protocol", "tcp", "--port", "22", "--cidr",
                 f"{ip}/32", stdout=subprocess.DEVNULL)
        instance = self.ec2(
            "run-instances", "--image-id", ami, "--instance-type", self.type, "--key-name", name, "--placement",
            f"HostId={host},Tenancy=host", "--subnet-id", subnet, "--security-group-ids", sg,
            "--block-device-mappings",
            "DeviceName=/dev/sda1,Ebs={VolumeSize=200,VolumeType=gp3,Iops=6000,Throughput=500,"
            "DeleteOnTermination=true}",
            "--tag-specifications", f"ResourceType=instance,Tags=[{{Key=Name,Value={name}}},{self.tags(lane)}]",
            "--query", "Instances[0].InstanceId", "--output", "text")
        self.append(lane, f"id={instance}\nsg={sg}\nkey={name}\nami={ami}\n")
        self.ec2("wait", "instance-running", "--instance-ids", instance, stdout=None)
        addr = self.ec2("describe-instances", "--instance-ids", instance, "--query",
                        "Reservations[0].Instances[0].PublicIpAddress", "--output", "text")
        self.append(lane, f"addr={addr}\n")
        print(f"waiting for {lane} ({instance} on {host}, {addr}); macOS takes 10-20 minutes...", file=sys.stderr,
              flush=True)
        for _ in range(180):
            if subprocess.run(["ssh", *self.ssh_args(lane), f"ec2-user@{addr}", "true"], stdin=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, check=False).returncode == 0:
                # Grow APFS into the 200 GB volume (a no-op once done).
                subprocess.run(["ssh", *self.ssh_args(lane), f"ec2-user@{addr}", GROW_APFS],
                               stdin=subprocess.DEVNULL, check=False)
                print(f"{lane} ready: {instance} {addr} on {host} (release scheduled for "
                      f"{self.state.get('release_at', '')})", flush=True)
                return 0
            time.sleep(poll_seconds(10))
        fail(f"{lane} did not become reachable; run: {NAME} down {lane}")

    # --- remote commands --------------------------------------------------------------------

    def sync(self, args: list[str]) -> int:
        lane = self.require_lane(args)
        state = self.host_of(lane)
        transport = self.ssh_command(lane)
        # Preserve the Mac transport/user while sharing the frozen source and
        # standalone Git metadata transfer with the Linux host helper.
        return subprocess.run(["python3", str(HERE / "sync-native-checkout.py"), "--source", os.getcwd(),
                               "--destination", f"ec2-user@{state.get('addr', '')}", "--ssh-command", transport],
                              check=False).returncode

    def run(self, args: list[str]) -> int:
        lane = self.require_lane(args)
        state = self.host_of(lane)
        remote = "cd ~/sail && " + " ".join(shlex.quote(arg) for arg in args[1:])
        return subprocess.run(["ssh", *self.ssh_args(lane), f"ec2-user@{state.get('addr', '')}",
                               f"bash -lc {shlex.quote(remote)}"], stdin=subprocess.DEVNULL, check=False).returncode

    def ssh(self, args: list[str]) -> NoReturn:
        lane = self.require_lane(args)
        state = self.host_of(lane)
        sys.stdout.flush()
        os.execvp("ssh", ["ssh", *self.ssh_args(lane), f"ec2-user@{state.get('addr', '')}", *args[1:]])

    # --- down and status --------------------------------------------------------------------

    def down(self, args: list[str]) -> int:
        lane = self.require_lane(args)
        state = self.host_of(lane)
        if state.get("id"):
            instance = state["id"]
            self.ec2("terminate-instances", "--instance-ids", instance, stdout=subprocess.DEVNULL, check=False)
            print(f"{lane}: termination of {instance} requested at {utc_now()}; a Mac can take 30 minutes or more",
                  file=sys.stderr, flush=True)
            current = ""
            for _ in range(120):  # up to an hour
                current = self.ec2("describe-instances", "--instance-ids", instance, "--query",
                                   "Reservations[0].Instances[0].State.Name", "--output", "text",
                                   stderr=subprocess.DEVNULL, check=False)
                if current == "terminated":
                    break
                time.sleep(poll_seconds(30))
            if current == "terminated":
                print(f"{lane}: instance {instance} terminated by {utc_now()}", flush=True)
                state["id"] = ""
            else:
                print(f"{lane}: instance {instance} is still {current}; run: {NAME} down {lane} again",
                      file=sys.stderr, flush=True)
        if state.get("key"):
            if subprocess.run(["aws", "ec2", "--region", self.region, "delete-key-pair", "--key-name", state["key"]],
                              stdout=subprocess.DEVNULL, check=False).returncode == 0:
                state["key"] = ""
        if state.get("sg") and not state.get("id"):
            if subprocess.run(["aws", "ec2", "--region", self.region, "delete-security-group", "--group-id",
                               state["sg"]], stdout=subprocess.DEVNULL, check=False).returncode == 0:
                state["sg"] = ""
        if not state.get("id"):
            for suffix in (".pem", ".known_hosts"):
                (self.state_dir / f"{lane}{suffix}").unlink(missing_ok=True)
        # Keep the host record (and anything not yet deleted): the host stays
        # allocated until the scheduled release.
        self.env_file(lane).write_text("".join(f"{field}={state.get(field, '')}\n" for field in DOWN_FIELDS))
        host, role, group = state.get("host", ""), state.get("role", ""), state.get("schedule_group", "")
        print(f"""{lane}: host {host} stays allocated until its scheduled release at {state.get('release_at', '')}.
After that, check and clean up:
  aws ec2 describe-hosts --region {self.region} --host-ids {host} --query 'Hosts[0].State'   # released
  aws iam delete-role-policy --role-name {role} --policy-name release-host
  aws iam delete-role --role-name {role}
  aws scheduler delete-schedule-group --region {self.region} --name {group}
  rm -f {self.state_dir}/{lane}.env""", flush=True)
        return 0

    def status(self, args: list[str]) -> int:
        lane = self.require_lane(args)
        state = self.host_of(lane)
        self.ec2("describe-hosts", "--host-ids", state.get("host", ""), "--query",
                 "Hosts[0].[HostId,State,AvailabilityZone,AllocationTime,Instances[0].InstanceId]", "--output", "text",
                 stdout=None)
        schedule = state.get("schedule", "")
        result = subprocess.run(["aws", "scheduler", "get-schedule", "--region", self.region, "--group-name",
                                 state.get("schedule_group", ""), "--name", schedule, "--query",
                                 "[Name,ScheduleExpression,State]", "--output", "text"], stderr=subprocess.DEVNULL,
                                check=False)
        if result.returncode != 0:
            print(f"schedule {schedule}: gone (fired or deleted)", flush=True)
        return 0


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    hosts = MacHosts()
    command, rest = (args[0], args[1:]) if args else ("", [])
    handlers = {"up": hosts.up, "sync": hosts.sync, "run": hosts.run, "ssh": hosts.ssh, "down": hosts.down,
                "status": hosts.status}
    try:
        if command not in handlers:
            usage()
        return handlers[command](rest)
    except Exit as done:
        return done.code
    except subprocess.CalledProcessError as error:
        return error.returncode or 1


if __name__ == "__main__":
    sys.exit(main())
