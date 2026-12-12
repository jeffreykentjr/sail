#!/usr/bin/env python3
"""Write the two-member Verus workspace used to produce real result documents.

    make-workspace.py DIR VARIANT

VARIANT is one of: pass, fail, compile, resolve, parse, parse-outside, macro,
vir. Writes DIR/Cargo.toml, DIR/alpha and DIR/beta (see README.md); `beta` is
the same in every variant and `alpha/src/lib.rs` is the variant. Exit 2, before
anything is written, for an unknown variant.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

WORKSPACE = """[workspace]
members = ["alpha", "beta"]
resolver = "2"
"""

MANIFEST = """[package]
name = "{name}"
version = "0.1.0"
edition = "2021"

[dependencies]
vstd = "=0.0.0-2026-10-18-0147"

[package.metadata.verus]
verify = true

[lints.rust]
unexpected_cfgs = { level = "warn", check-cfg = ['cfg(verus_only)'] }
"""

BETA = """use vstd::prelude::*;

verus! {

pub fn clamp(x: u32, lo: u32, hi: u32) -> (r: u32)
    requires
        lo <= hi,
    ensures
        lo <= r <= hi,
{
    if x < lo { lo } else if x > hi { hi } else { x }
}

} // verus!
"""

ALPHA = {
    "pass": """use vstd::prelude::*;

verus! {

pub open spec fn double(x: int) -> int {
    2 * x
}

pub fn max(a: u64, b: u64) -> (r: u64)
    ensures
        r >= a,
        r >= b,
{
    if a > b { a } else { b }
}

pub fn add_one(x: u64) -> (r: u64)
    requires
        x < 100,
    ensures
        r == x + 1,
{
    x + 1
}

pub fn count_to(n: u64) -> (r: u64)
    requires
        n < 1000,
    ensures
        r == n,
{
    let mut i: u64 = 0;
    while i < n
        invariant
            i <= n,
        decreases n - i,
    {
        i = i + 1;
    }
    i
}

pub fn call_add_one(x: u64) -> (r: u64)
    requires
        x < 50,
{
    add_one(x)
}

pub proof fn lemma_double_monotone(a: int, b: int)
    requires
        a <= b,
    ensures
        double(a) <= double(b),
{
}

} // verus!
""",
    # Same functions; six Verus errors in five functions (`count_to` fails its
    # loop invariant twice: before the loop and at the end of the body) and no
    # warning: the result document holds none for the unused `let`.
    "fail": """use vstd::prelude::*;

verus! {

pub open spec fn double(x: int) -> int {
    2 * x
}

pub fn max(a: u64, b: u64) -> (r: u64)
    ensures
        r >= a,
        r > b,
{
    if a > b { a } else { b }
}

pub fn add_one(x: u64) -> (r: u64)
    ensures
        r == x + 1,
{
    x + 1
}

pub fn count_to(n: u64) -> (r: u64)
    requires
        n < 1000,
    ensures
        r == n,
{
    let mut i: u64 = 0;
    let unused = 3u8;
    while i < n
        invariant
            i < n,
        decreases n - i,
    {
        i = i + 1;
    }
    i
}

pub fn call_add_one(x: u64) -> (r: u64)
{
    let r = max(x, 7);
    assert(r == x);
    r
}

pub proof fn lemma_double_monotone(a: int, b: int)
    ensures
        double(a) <= double(b),
{
}

} // verus!
""",
    "compile": """use vstd::prelude::*;

verus! {

pub fn max(a: u64, b: u64) -> (r: u64)
    ensures
        r >= a,
        r >= b,
{
    if a > b { a } else { "b" }
}

} // verus!
""",
    # A Rust name-resolution error (E0425).
    "resolve": """use vstd::prelude::*;

verus! {

pub fn max(a: u64, b: u64) -> (r: u64)
    ensures
        r >= a,
        r >= b,
{
    if a > b { a } else { c }
}

} // verus!
""",
    # A syntax error inside `verus!`.
    "parse": """use vstd::prelude::*;

verus! {

pub fn max(a: u64, b: u64 -> (r: u64)
    ensures
        r >= a,
        r >= b,
{
    if a > b { a } else { b }
}

} // verus!
""",
    # A syntax error outside `verus!`.
    "parse-outside": """use vstd::prelude::*;

pub fn broken( -> u64 { 3 }

verus! {

pub fn max(a: u64, b: u64) -> (r: u64)
    ensures
        r >= a,
        r >= b,
{
    if a > b { a } else { b }
}

} // verus!
""",
    # A macro-expansion error: an unknown macro.
    "macro": """use vstd::prelude::*;

verus! {

pub fn max(a: u64, b: u64) -> (r: u64)
    ensures
        r >= a,
        r >= b,
{
    no_such_macro!(a);
    if a > b { a } else { b }
}

} // verus!
""",
    # Compiles as Rust; Verus rejects it (a proof function calls an exec one).
    "vir": """use vstd::prelude::*;

verus! {

pub fn add_one(x: u64) -> (r: u64)
    requires
        x < 100,
    ensures
        r == x + 1,
{
    x + 1
}

pub proof fn lemma_calls_exec(x: u64)
    requires
        x < 50,
{
    let y = add_one(x);
}

} // verus!
""",
}


def write(root: Path, variant: str) -> None:
    for name in ("alpha", "beta"):
        (root / name / "src").mkdir(parents=True, exist_ok=True)
    (root / "Cargo.toml").write_text(WORKSPACE)
    for name in ("alpha", "beta"):
        (root / name / "Cargo.toml").write_text(MANIFEST.replace("{name}", name))
    (root / "beta/src/lib.rs").write_text(BETA)
    (root / "alpha/src/lib.rs").write_text(ALPHA[variant])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("dir", type=Path)
    parser.add_argument("variant")
    args = parser.parse_args(argv)
    if args.variant not in ALPHA:
        print(f"unknown variant {args.variant}", file=sys.stderr)
        return 2
    write(args.dir, args.variant)
    return 0


if __name__ == "__main__":
    sys.exit(main())
