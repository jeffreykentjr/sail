#!/usr/bin/env python3
"""CI completion guard: every required job must have run successfully.

A required job must have run successfully, not merely been skipped. The one
exception is a documentation-only pull request (ADR 0195): its solver and
conformance jobs must then have been skipped, and every other gate,
including the End to end aggregate, must still have succeeded.

    ci/check-completion.py SCOPE AUTHORSHIP IMAGE GATE SOLVER E2E CONFORMANCE BOOK

Exit status: 0 when every result is as required, 1 otherwise.
"""

from __future__ import annotations

import argparse
import sys

JOBS = ("authorship", "image", "gate", "solver", "e2e", "conformance", "book")
SKIPPED_FOR_DOCS = {"solver", "conformance"}


def check(args: list[str]) -> str | None:
    """Return the first failure message for SCOPE and results, or None when complete."""
    if len(args) != len(JOBS) + 1:
        return ("expected the change scope, then authorship, image, gate, solver, e2e, "
                "conformance, and book results")
    scope, *results = args
    if scope not in ("full", "docs"):
        return f"unexpected change scope '{scope}'"
    for job, result in zip(JOBS, results):
        want = "skipped" if scope == "docs" and job in SKIPPED_FOR_DOCS else "success"
        if result != want:
            return f"required job {job} result was '{result}' for scope '{scope}'"
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("args", nargs="*", metavar="SCOPE RESULT",
                        help="full or docs (ci/change-scope.py), then the results of: " + ", ".join(JOBS))
    message = check(parser.parse_args(argv).args)
    if message is not None:
        print(f"completion: {message}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
