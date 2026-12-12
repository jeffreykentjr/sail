#!/usr/bin/env python3
"""Optional local Singular environment, separate from every required CI gate.

    ci/local-singular.py [ARGS...]        # ci/run.py singular ARGS in the Singular image
    ci/local-singular.py target-volume    # print this checkout's Singular build volume

Builds the CI image if it is missing, then ci/Dockerfile.singular on top of
it, and runs `ci/run.py singular` there with its own build volume and cache
(ADR 0021). Local-only: refuses to run under CI=true (exit 2).
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_local():  # noqa: ANN201 - a module object
    spec = importlib.util.spec_from_file_location("local", ROOT / "ci/local.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0],
                                     usage="ci/local-singular.py [ARGS...]")
    parser.add_argument("args", nargs="*", help="arguments for ci/run.py singular")
    args = sys.argv[1:] if argv is None else argv
    if args[:1] in (["-h"], ["--help"]):
        parser.print_help()
        return 0
    local = load_local()
    volume = local.target_volume("sail-singular-target")
    if args[:1] == ["target-volume"]:
        if len(args) != 1:
            print("usage: ci/local-singular.py target-volume", file=sys.stderr)
            return 2
        print(volume)
        return 0
    if os.environ.get("CI") == "true":
        print("Singular validation is local-only (ADR 0013)", file=sys.stderr)
        return 2
    tag = local.image_tag()
    base, image = f"sail-ci:{tag}", f"sail-singular:{tag}"
    if not local.image_present(base):
        subprocess.run(["docker", "buildx", "build", "--platform", "linux/amd64", "-f", "ci/Dockerfile", "-t", base,
                        "--load", "."], cwd=ROOT, check=True)
    subprocess.run(["docker", "buildx", "build", "--platform", "linux/amd64", "--build-arg",
                    f"SAIL_CI_IMAGE={base}", "-f", "ci/Dockerfile.singular", "-t", image, "--load", "."],
                   cwd=ROOT, check=True)
    return subprocess.run(["docker", "run", "--rm", "--platform", "linux/amd64", "-v", f"{ROOT}:/work", "-w", "/work",
                           "-v", f"{volume}:/work/target", "-v", "sail-singular-cache:/root/.cache/sail", image,
                           "ci/run.py", "singular", *args], cwd=ROOT, check=False).returncode


if __name__ == "__main__":
    try:
        sys.exit(main())
    except subprocess.CalledProcessError as error:
        sys.exit(error.returncode or 1)
