#!/usr/bin/env python3
"""End to end aggregate: every phase must have completed, or all been skipped.

The required aggregate succeeds only after all complete phases have run,
or, for a documentation-only pull request (ADR 0195), after every phase was
skipped.

    ci/check-e2e.py SCOPE LEGACY MANAGED MANAGED_COPIES MANAGED_NATIVE SCRIPTS REPAIR OUTPUT FLAGS LOADER

Exit status: 0 when every phase result is as required, 1 otherwise.
"""

from __future__ import annotations

import argparse
import sys

PHASES = ("legacy", "managed", "managed-copies", "managed-native", "scripts", "repair",
          "output", "flags", "loader")


def check(args: list[str]) -> str | None:
    """Return the first failure message for SCOPE and phase results, or None when complete."""
    if len(args) != len(PHASES) + 1:
        return ("expected the change scope, then legacy, managed, managed-copies, managed-native, "
                "scripts, repair, output, flags and loader phase results")
    scope, *results = args
    want = {"full": "success", "docs": "skipped"}.get(scope)
    if want is None:
        return f"unexpected change scope '{scope}'"
    for result in results:
        if result != want:
            return f"required phase result was '{result}' for scope '{scope}'"
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("args", nargs="*", metavar="SCOPE RESULT",
                        help="full or docs, then the results of: " + ", ".join(PHASES))
    message = check(parser.parse_args(argv).args)
    if message is not None:
        print(f"e2e: {message}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
