#!/usr/bin/env python3
"""Native Linux EC2 hosts for builds, gates and benchmarks (ADR 0038): x86-64 by
default, arm64 when INSTANCE_TYPE is a Graviton type.

  scripts/perf-host.py up LANE [INSTANCE_TYPE]   launch (default c7i.4xlarge)
  scripts/perf-host.py sync LANE                 copy this checkout to ~/sail
  scripts/perf-host.py run LANE CMD...           run CMD in ~/sail
  scripts/perf-host.py ssh LANE [CMD...]         plain ssh
  scripts/perf-host.py extend LANE MINUTES       reset the self-termination watchdog
  scripts/perf-host.py allow [LANE]              allow SSH from this machine's current IP
                                                 (every lane by default; after a network change)
  scripts/perf-host.py down LANE                 verify termination, then delete group/key/state
  scripts/perf-host.py list                      every running Project=sail instance in the
                                                 default region and each recorded lane's region

Every host terminates itself after SAIL_PERF_TTL_MIN minutes (default 480)
unless extended, so a forgotten host cannot leak. Resources are tagged
Project=sail and Lane=LANE. State lives in ~/.sail-perf/LANE.*
(SAIL_PERF_STATE_DIR overrides that directory). Failed teardown retains it.

SAIL_PERF_MARKET=spot makes `up` request a one-time spot instance (recorded
as market=spot); a refused spot request is an ordinary failed `up`.
SAIL_PERF_SSH_CONFIG names the ssh config file (ssh -F) for every ssh and
sync connection, for example /dev/null to ignore an unreadable config. `up`
records it with the lane, so later subcommands use it without the variable;
a set variable always takes precedence.

`up` launches in AWS_REGION (default us-east-1) and records that region
before it creates anything. Every other subcommand uses the lane's recorded
region, whatever AWS_REGION says later. An `up` that fails before an instance
exists deletes the key pair, security group and local files it created; if
that cleanup fails, or the instance exists but never became ready, the state
is retained for `down LANE`.

Calls the aws CLI, curl (checkip.amazonaws.com), ssh and
scripts/sync-native-checkout.py. Exit status: 2 for usage, 1 for a refusal
or failed check, otherwise the failing command's own status.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import NoReturn

HERE = Path(__file__).resolve().parent
NAME = "scripts/perf-host.py"
LANE = re.compile(r"[a-z0-9-]+")
FILES = (".env", ".pem", ".known_hosts", ".bin")
INSTANCE_STATES = ("pending", "running", "stopping", "stopped", "shutting-down", "terminated")
LIST_QUERY = ("Reservations[].Instances[].[Tags[?Key==`Lane`]|[0].Value,InstanceId,InstanceType,State.Name,"
              "PublicIpAddress,LaunchTime,Placement.AvailabilityZone]")
USER_DATA = """\
#!/bin/bash
shutdown -h +{ttl}
export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get install -yq docker.io docker-buildx git rsync jq build-essential pkg-config libssl-dev python3 curl unzip time numactl
usermod -aG docker ubuntu
touch /var/lib/sail-perf-ready"""


class Exit(Exception):
    """End the command with ``code``."""

    def __init__(self, code: int) -> None:
        super().__init__(code)
        self.code = code


def fail(message: str, code: int = 1) -> NoReturn:
    print(message, file=sys.stderr, flush=True)
    raise Exit(code)


def usage() -> NoReturn:
    print(__doc__.split("\n\nCalls the aws CLI")[0])
    raise Exit(2)


def poll_seconds(default: float) -> float:
    """Seconds between readiness polls; SAIL_PERF_POLL_SECONDS overrides (tests set 0)."""
    value = os.environ.get("SAIL_PERF_POLL_SECONDS")
    return float(value) if value else default


class Hosts:
    def __init__(self) -> None:
        self.default_region = os.environ.get("AWS_REGION") or "us-east-1"
        self.region = self.default_region
        self.state_dir = Path(os.environ.get("SAIL_PERF_STATE_DIR") or Path.home() / ".sail-perf")
        self.ttl = os.environ.get("SAIL_PERF_TTL_MIN") or "480"
        self.market = os.environ.get("SAIL_PERF_MARKET") or "on-demand"
        self.lane_state: dict[str, str] = {}

    # --- state and connections ---------------------------------------------------------

    def aws(self, *args: str, stdout: int | None = subprocess.PIPE,
            stderr: int | None = None) -> subprocess.CompletedProcess[str]:
        """``aws ec2 --region REGION ARGS``; stdout captured and stderr passed through by default."""
        sys.stdout.flush()
        return subprocess.run(["aws", "ec2", "--region", self.region, *args], text=True, check=False,
                              stdout=stdout, stderr=stderr)

    def aws_value(self, *args: str) -> str:
        """The stdout of a required aws call; its failure ends the command with its status."""
        result = self.aws(*args)
        if result.returncode != 0:
            raise Exit(result.returncode)
        return result.stdout.rstrip("\n")

    def aws_combined(self, *args: str) -> tuple[int, str]:
        """Status and stdout plus stderr of an aws call, as ``$(aws ... 2>&1)``."""
        result = subprocess.run(["aws", "ec2", "--region", self.region, *args], text=True, check=False,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        return result.returncode, result.stdout.rstrip("\n")

    def env_file(self, lane: str) -> Path:
        return self.state_dir / f"{lane}.env"

    def read_state(self, path: Path) -> dict[str, str]:
        """A lane's KEY=VALUE file. Values the shell tool quoted (ssh_config) are unquoted."""
        state: dict[str, str] = {}
        for line in path.read_text().splitlines():
            if "=" not in line:
                continue
            key, value = line.split("=", 1)
            try:
                words = shlex.split(value)
            except ValueError:
                words = [value]
            state[key] = " ".join(words) if words else ""
        return state

    def host_of(self, lane: str) -> dict[str, str]:
        path = self.env_file(lane)
        if not path.is_file():
            fail(f"no host for lane {lane} (run: {NAME} up {lane})")
        # An interrupted `up` records only what it had created, so start from empty.
        self.lane_state = {"id": "", "sg": "", "key": "", "addr": "", "ssh_config": ""}
        self.lane_state.update(self.read_state(path))
        if self.lane_state.get("region"):
            self.region = self.lane_state["region"]
        return self.lane_state

    def reachable_host_of(self, lane: str) -> dict[str, str]:
        """A lane whose `up` did not finish has state for `down` but nothing to reach."""
        state = self.host_of(lane)
        if not state["addr"]:
            fail(f"lane {lane} has no reachable host (run: {NAME} down {lane})")
        return state

    def ssh_args(self, lane: str) -> list[str]:
        """The options of every connection to LANE: the config file from
        SAIL_PERF_SSH_CONFIG, else the one the lane recorded, then its key and
        known-hosts file."""
        config = os.environ.get("SAIL_PERF_SSH_CONFIG") or self.lane_state.get("ssh_config", "")
        args = ["-F", config] if config else []
        return [*args, "-i", str(self.state_dir / f"{lane}.pem"), "-o", "StrictHostKeyChecking=accept-new",
                "-o", f"UserKnownHostsFile={self.state_dir / f'{lane}.known_hosts'}", "-o",
                "ServerAliveInterval=30", "-o", "ConnectTimeout=10"]

    def ssh_command(self, lane: str) -> str:
        """The ssh command line for the sync helper: each argument in single quotes."""
        command = "ssh"
        for arg in self.ssh_args(lane):
            if "'" in arg:
                fail(f"ssh option contains a single quote: {arg}", 2)
            command += f" '{arg}'"
        return command

    @staticmethod
    def require_lane(args: list[str]) -> str:
        if not args or not args[0]:
            usage()
        if not LANE.fullmatch(args[0]):
            fail("lane must be [a-z0-9-]", 2)
        return args[0]

    @staticmethod
    def current_ip() -> str:
        result = subprocess.run(["curl", "-fsS", "https://checkip.amazonaws.com"], stdout=subprocess.PIPE,
                                text=True, check=False)
        if result.returncode != 0:
            raise Exit(result.returncode)
        return result.stdout.strip()

    def append(self, lane: str, line: str) -> None:
        with self.env_file(lane).open("a") as handle:
            handle.write(line + "\n")

    # --- up ----------------------------------------------------------------------------

    def up(self, args: list[str]) -> None:
        lane = self.require_lane(args)
        instance_type = args[1] if len(args) > 1 and args[1] else "c7i.4xlarge"
        name = f"sail-{lane}"
        if self.market not in ("on-demand", "spot"):
            fail("SAIL_PERF_MARKET must be on-demand or spot", 2)
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.state_dir.chmod(0o700)
        if self.env_file(lane).is_file():
            fail(f"lane {lane} already up")

        # The AMI follows the instance type's architecture (Graviton families such
        # as c7g, c8g, m7g and t4g report arm64). Anything else is refused, never
        # guessed.
        reported = self.aws_value("describe-instance-types", "--instance-types", instance_type, "--query",
                                  "InstanceTypes[0].ProcessorInfo.SupportedArchitectures", "--output", "text")
        words = reported.split()
        if "x86_64" in words:
            arch = "amd64"
        elif "arm64" in words:
            arch = "arm64"
        else:
            fail(f"unsupported architecture for {instance_type}: {reported}")
        ami = self.aws_value("describe-images", "--owners", "099720109477", "--filters",
                             f"Name=name,Values=ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-{arch}-server-*",
                             "--query", "sort_by(Images,&CreationDate)[-1].ImageId", "--output", "text")
        if not ami.startswith("ami-"):
            fail(f"no Ubuntu 24.04 {arch} image in {self.region}: {ami}")
        vpc = self.aws_value("describe-vpcs", "--filters", "Name=isDefault,Values=true", "--query", "Vpcs[0].VpcId",
                             "--output", "text")
        ip = self.current_ip()

        # The state file claims the lane and names the region before anything
        # exists there. Each resource is appended only once this run has created
        # it, so cleanup can never delete a key pair or group it does not own.
        try:
            with self.env_file(lane).open("x") as handle:
                handle.write(f"region={self.region}\ntype={instance_type}\narch={arch}\nmarket={self.market}\n")
        except FileExistsError:
            fail(f"lane {lane} already up")
        # Later subcommands connect with the same ssh config as this one.
        if os.environ.get("SAIL_PERF_SSH_CONFIG"):
            self.append(lane, f"ssh_config={shlex.quote(os.environ['SAIL_PERF_SSH_CONFIG'])}")
        try:
            self.launch(lane, instance_type, name, vpc, ami, ip)
        except Exit as done:
            self.up_failed(lane, done.code)
        except KeyboardInterrupt:
            self.up_failed(lane, 130)

    def launch(self, lane: str, instance_type: str, name: str, vpc: str, ami: str, ip: str) -> None:
        tags = f"{{Key=Project,Value=sail}},{{Key=Lane,Value={lane}}}"
        pem = self.state_dir / f"{lane}.pem"
        with pem.open("w") as handle:
            result = subprocess.run(["aws", "ec2", "--region", self.region, "create-key-pair", "--key-name", name,
                                     "--key-type", "ed25519", "--tag-specifications",
                                     f"ResourceType=key-pair,Tags=[{tags}]", "--query", "KeyMaterial", "--output",
                                     "text"], stdout=handle, text=True, check=False)
        if result.returncode != 0:
            raise Exit(result.returncode)
        self.append(lane, f"key={name}")
        pem.chmod(0o600)
        sg = self.aws_value("create-security-group", "--group-name", name, "--description", f"sail perf host {lane}",
                            "--vpc-id", vpc, "--tag-specifications", f"ResourceType=security-group,Tags=[{tags}]",
                            "--query", "GroupId", "--output", "text")
        self.append(lane, f"sg={sg}")
        if self.aws("authorize-security-group-ingress", "--group-id", sg, "--protocol", "tcp", "--port", "22",
                    "--cidr", f"{ip}/32", stdout=subprocess.DEVNULL).returncode != 0:
            raise Exit(1)
        market = []
        if self.market != "on-demand":
            market = ["--instance-market-options",
                      "MarketType=spot,SpotOptions={SpotInstanceType=one-time,InstanceInterruptionBehavior=terminate}"]
        instance = self.aws_value(
            "run-instances", "--image-id", ami, "--instance-type", instance_type, "--key-name", name, *market,
            "--security-group-ids", sg, "--instance-initiated-shutdown-behavior", "terminate",
            "--block-device-mappings",
            "DeviceName=/dev/sda1,Ebs={VolumeSize=200,VolumeType=gp3,Iops=6000,Throughput=500,"
            "DeleteOnTermination=true}",
            "--tag-specifications", f"ResourceType=instance,Tags=[{{Key=Name,Value={name}}},{tags}]",
            "--user-data", USER_DATA.format(ttl=self.ttl), "--query", "Instances[0].InstanceId", "--output", "text")
        self.append(lane, f"id={instance}")
        self.aws_value("wait", "instance-running", "--instance-ids", instance)
        addr = self.aws_value("describe-instances", "--instance-ids", instance, "--query",
                              "Reservations[0].Instances[0].PublicIpAddress", "--output", "text")
        self.append(lane, f"addr={addr}")
        print(f"waiting for {lane} ({instance}, {instance_type}, {addr}) to finish provisioning...", file=sys.stderr,
              flush=True)
        self.lane_state = self.read_state(self.env_file(lane))
        last = ""
        for _ in range(90):
            check = subprocess.run(["ssh", *self.ssh_args(lane), f"ubuntu@{addr}", "test", "-f",
                                    "/var/lib/sail-perf-ready"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, text=True, check=False)
            last = check.stdout.rstrip("\n")
            if check.returncode == 0:
                print(f"{lane} ready: {instance} {addr} (self-terminates in {self.ttl} min)", flush=True)
                return
            time.sleep(poll_seconds(10))
        print(f"{lane} did not become ready; the last ssh check said: {last or 'nothing'}", file=sys.stderr)
        if not os.environ.get("SAIL_PERF_SSH_CONFIG"):
            print("if ssh cannot read its config here, set SAIL_PERF_SSH_CONFIG=/dev/null", file=sys.stderr)
        raise Exit(1)

    def up_failed(self, lane: str, status: int) -> NoReturn:
        """Nothing is deleted once an instance ID is recorded: that host may
        still be provisioning, and `down` verifies termination first."""
        state = self.host_of(lane)
        if state["id"]:
            print(f"up {lane} failed; {state['id']} is recorded, run: {NAME} down {lane}", file=sys.stderr)
        else:
            stdout = sys.stdout
            try:
                with open(os.devnull, "w") as sys.stdout:
                    removed = self.down([lane]) == 0
            except Exit:
                removed = False
            finally:
                sys.stdout = stdout
            if removed:
                print(f"up {lane} failed before an instance existed; removed what it created", file=sys.stderr)
            else:
                print(f"up {lane} failed and cleanup did not finish; run: {NAME} down {lane}", file=sys.stderr)
        raise Exit(status)

    # --- remote commands ----------------------------------------------------------------

    def sync(self, args: list[str]) -> int:
        lane = self.require_lane(args)
        state = self.reachable_host_of(lane)
        # The helper freezes actual working bytes, preserves staged objects, and
        # builds standalone metadata instead of copying a linked .git pointer.
        return subprocess.run(["python3", str(HERE / "sync-native-checkout.py"), "--source", os.getcwd(),
                               "--destination", f"ubuntu@{state['addr']}", "--ssh-command", self.ssh_command(lane)],
                              check=False).returncode

    def run(self, args: list[str]) -> int:
        lane = self.require_lane(args)
        state = self.reachable_host_of(lane)
        remote = "cd ~/sail && " + " ".join(shlex.quote(arg) for arg in args[1:])
        return subprocess.run(["ssh", *self.ssh_args(lane), f"ubuntu@{state['addr']}",
                               f"bash -lc {shlex.quote(remote)}"], stdin=subprocess.DEVNULL, check=False).returncode

    def ssh(self, args: list[str]) -> NoReturn:
        lane = self.require_lane(args)
        state = self.reachable_host_of(lane)
        sys.stdout.flush()
        os.execvp("ssh", ["ssh", *self.ssh_args(lane), f"ubuntu@{state['addr']}", *args[1:]])

    def extend(self, args: list[str]) -> int:
        lane = self.require_lane(args)
        state = self.reachable_host_of(lane)
        if len(args) < 2 or not args[1]:
            fail(f"{NAME}: minutes: parameter null or not set")
        return subprocess.run(["ssh", *self.ssh_args(lane), f"ubuntu@{state['addr']}",
                               f"sudo shutdown -c; sudo shutdown -h +{args[1]}"], check=False).returncode

    def allow(self, args: list[str]) -> int:
        ip = self.current_ip()
        if args and args[0]:
            lanes = [self.require_lane(args)]
        else:
            lanes = sorted(path.name[:-4] for path in self.state_dir.glob("*.env")) if self.state_dir.is_dir() else []
        for lane in lanes:
            self.region = self.default_region
            state = self.host_of(lane)
            if not state["sg"]:
                print(f"{lane} has no security group (run: {NAME} down {lane})", file=sys.stderr)
                continue
            self.aws("authorize-security-group-ingress", "--group-id", state["sg"], "--protocol", "tcp", "--port",
                     "22", "--cidr", f"{ip}/32", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            print(f"{lane} allows {ip}", flush=True)
        return 0

    # --- down ----------------------------------------------------------------------------

    @staticmethod
    def ec2_absent(message: str, code: str, operation: str) -> bool:
        """Accept only the expected AWS operation/code, never arbitrary "not found"
        text. The CLI can put blank lines before its error message."""
        return message.lstrip("\n").startswith(f"An error occurred ({code}) when calling the {operation} operation: ")

    @staticmethod
    def down_failed(message: str, detail: str = "") -> None:
        print(f"error[SAIL9001]: {message}; retain lane state and retry down after fixing the error", file=sys.stderr)
        if detail:
            print(detail, file=sys.stderr)
        sys.stderr.flush()

    def instance_state(self, instance: str) -> str | None:
        code, result = self.aws_combined("describe-instances", "--instance-ids", instance, "--output", "json")
        if code != 0:
            if self.ec2_absent(result, "InvalidInstanceID.NotFound", "DescribeInstances"):
                return "absent"
            self.down_failed(f"cannot establish the state of {instance}", result)
            return None
        # The API can return success with an empty Reservations array for an old
        # terminated ID. A missing/malformed response or mismatched ID is ambiguous.
        try:
            reservations = json.loads(result)["Reservations"]
            if not isinstance(reservations, list):
                raise ValueError("Reservations is not an array")
            if not reservations:
                return "absent"
            if len(reservations) != 1:
                raise ValueError("ambiguous reservations")
            instances = reservations[0]["Instances"]
            if not isinstance(instances, list) or len(instances) != 1:
                raise ValueError("ambiguous instances")
            state = instances[0]["State"]["Name"]
            if instances[0]["InstanceId"] != instance or state not in INSTANCE_STATES:
                raise ValueError("unknown identity or state")
            return state
        except (KeyError, TypeError, ValueError, IndexError) as error:
            print(f"invalid instance response: {error}", file=sys.stderr)
            self.down_failed(f"AWS returned an unknown state for {instance}")
            return None

    def down(self, args: list[str]) -> int:
        lane = self.require_lane(args)
        if not self.env_file(lane).is_file():
            print(f"no recorded host for lane {lane}", flush=True)
            return 0
        state = self.host_of(lane)
        instance, sg, key = state["id"], state["sg"], state["key"]
        # A failed `up` records only what it created. With no instance ID there is
        # nothing to terminate; if an unrecorded instance does hold the group, its
        # deletion is refused below and the state is retained.
        if instance:
            current = self.instance_state(instance)
            if current is None:
                return 1
            if current not in ("terminated", "absent"):
                code, result = self.aws_combined("terminate-instances", "--instance-ids", instance)
                if code != 0:
                    self.down_failed(f"cannot terminate {lane} ({instance})", result)
                    return 1
                code, result = self.aws_combined("wait", "instance-terminated", "--instance-ids", instance)
                if code != 0:
                    self.down_failed(f"termination wait failed for {lane} ({instance})", result)
                    return 1
                current = self.instance_state(instance)
                if current is None:
                    return 1
                if current not in ("terminated", "absent"):
                    self.down_failed(f"termination is unconfirmed for {lane} ({instance}): {current}")
                    return 1
        if sg:
            code, result = self.aws_combined("delete-security-group", "--group-id", sg)
            if code != 0 and not self.ec2_absent(result, "InvalidGroup.NotFound", "DeleteSecurityGroup"):
                self.down_failed(f"cannot delete security group {sg}", result)
                return 1
        if key:
            code, result = self.aws_combined("delete-key-pair", "--key-name", key)
            if code != 0 and not self.ec2_absent(result, "InvalidKeyPair.NotFound", "DeleteKeyPair"):
                self.down_failed(f"cannot delete key pair {key}", result)
                return 1
        try:
            for suffix in FILES:
                path = self.state_dir / f"{lane}{suffix}"
                if path.is_dir() and not path.is_symlink():
                    shutil.rmtree(path)
                elif path.exists() or path.is_symlink():
                    path.unlink()
        except OSError:
            self.down_failed(f"resources are gone but local state cleanup failed for {lane}")
            return 1
        print(f"{lane} down ({instance or 'no instance'})", flush=True)
        return 0

    # --- list ----------------------------------------------------------------------------

    def list_regions(self) -> list[str]:
        """The default region plus every region a recorded lane names, each once."""
        regions = [self.default_region]
        for path in sorted(self.state_dir.glob("*.env")) if self.state_dir.is_dir() else []:
            if path.is_file():
                region = self.read_state(path).get("region", "")
                if region:
                    regions.append(region)
        return list(dict.fromkeys(regions))

    def list(self, args: list[str]) -> int:
        for region in self.list_regions():
            self.region = region
            sys.stdout.flush()
            code = self.aws("describe-instances", "--filters", "Name=tag:Project,Values=sail",
                            "Name=instance-state-name,Values=pending,running,stopping,stopped", "--query",
                            LIST_QUERY, "--output", "text", stdout=None).returncode
            if code != 0:
                return code
        return 0


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    hosts = Hosts()
    command, rest = (args[0], args[1:]) if args else ("", [])
    try:
        if command == "up":
            hosts.up(rest)
            return 0
        handlers = {"sync": hosts.sync, "run": hosts.run, "ssh": hosts.ssh, "extend": hosts.extend,
                    "allow": hosts.allow, "down": hosts.down, "list": hosts.list}
        if command not in handlers:
            usage()
        return handlers[command](rest)
    except Exit as done:
        return done.code


if __name__ == "__main__":
    sys.exit(main())
