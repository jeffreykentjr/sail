#!/usr/bin/env python3
"""Run a CI step (see ci/run.py) locally, in the same image CI uses.

    ci/local.py gate
    ci/local.py solver
    ci/local.py e2e
    ci/local.py conformance fast pr
    ci/local.py conformance kani fast
    ci/local.py target-volume        # print this checkout's build volume

The image is linux/amd64 (the reference platform; Verus publishes no Linux
arm64 build), so on Apple silicon it runs under emulation: correct, but
slower than CI. The build directory and sail's cache live in Docker
volumes, so they never mix with the host's own `target/`. Each physical
checkout gets its own build volume, so Cargo fingerprints never cross
distinct checkouts mounted at /work. Builds the image with `docker buildx`
when its tag (ci/image-tag.py) is missing. Exits with the step's status.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# The environment a step may read from the caller.
PASSED_ENV = ("CI", "SAIL_UNIT_TIMEOUT", "SAIL_VERUS_RELEASE", "SAIL_CONFORMANCE_OUT", "SAIL_KANI_ROUNDS",
              "SAIL_KANI_JOBS", "SAIL_RELEASE_OUT", "SAIL_VERSION", "SAIL_BUILD_JOBS", "SAIL_BENCH_LABEL",
              "SAIL_E2E_OUTPUT_OUT", "SAIL_CARGO_RANGE_TOOLCHAINS", "SAIL_CARGO_RANGE_DIVERGENT",
              "SAIL_CARGO_RANGE_CANDIDATES", "SAIL_CARGO_RANGE_E2E", "SAIL_CARGO_RANGE_E2E_UNQUALIFIED",
              "SAIL_MANAGED_SOURCE_DIGEST_MEMO", "SAIL_MANAGED_TARGET_DIGEST_MEMO",
              "SAIL_MANAGED_FILE_TARGET_DIGEST_MEMO")


def target_volume(prefix: str = "sail-ci-target") -> str:
    """The build volume for this checkout. Physical identity keeps symlink
    aliases warm while separating prepared worktrees whose source mtimes may
    all predate another checkout's build."""
    return f"{prefix}-{hashlib.sha256(os.fsencode(ROOT.resolve())).hexdigest()}"


def image_tag(*target: str) -> str:
    return subprocess.run(["python3", "ci/image-tag.py", *target], cwd=ROOT, check=True,
                          stdout=subprocess.PIPE, text=True).stdout.strip()


def image_target(args: list[str]) -> str:
    """Only full and managed e2e invoke the real external MCP client. The
    core target keeps every pinned Rust, verifier, solver and corpus tool."""
    if args[:1] == ["e2e"] and (args[1] if len(args) > 1 else "full") in ("full", "managed"):
        return "mcp"
    return "core"


def docker_run(image: str, volume: str, cache: str, step: list[str], extra: list[str]) -> int:
    command = ["docker", "run", "--rm"]
    if sys.stdout.isatty():
        command.append("-t")
    for name in PASSED_ENV:
        if name in os.environ:
            command += ["-e", f"{name}={os.environ[name]}"]
    command += [*extra, "--platform", "linux/amd64", "-v", f"{ROOT}:/work", "-w", "/work",
                "-v", f"{volume}:/work/target", "-v", f"{cache}:/root/.cache/sail", image, "ci/run.py", *step]
    return subprocess.run(command, cwd=ROOT, check=False).returncode


def image_present(image: str) -> bool:
    return subprocess.run(["docker", "image", "inspect", image], stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL, check=False).returncode == 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0], usage="ci/local.py STEP [ARGS...]")
    parser.add_argument("step", nargs=argparse.REMAINDER, help="a ci/run.py step and its arguments")
    args = parser.parse_args(argv).step
    volume = target_volume()
    if args[:1] == ["target-volume"]:
        if len(args) != 1:
            print("usage: ci/local.py target-volume", file=sys.stderr)
            return 2
        print(volume)
        return 0
    target = image_target(args)
    image = f"sail-ci:{image_tag(target)}"
    if not image_present(image):
        subprocess.run(["docker", "buildx", "build", "--platform", "linux/amd64", "-f", "ci/Dockerfile",
                        "--target", target, "-t", image, "--load", "."], cwd=ROOT, check=True)
    extra = []
    # Match the one CI job whose real fault control needs a private mount namespace.
    if args[:1] == ["solver"]:
        extra = ["--cap-add", "SYS_ADMIN", "--security-opt", "seccomp=unconfined",
                 "--security-opt", "apparmor=unconfined"]
    return docker_run(image, volume, "sail-ci-cache", args, extra)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except subprocess.CalledProcessError as error:
        sys.exit(error.returncode or 1)
