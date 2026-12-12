# Compatibility matrix

Sail is tested against the Verus releases in `corpus/toolchain.toml`. The primary pin is the release the corpus
is validated against. Secondary pins are compatibility targets (ADR 0010),
run locally with `SAIL_VERUS_RELEASE=<release>` (ADR 0013).

**Sail's Verus.** Sail runs its own Verus for every verification
([ADR 0043](decisions/0043-default-mode-runs-the-fork.md)). It is built from
its fork (`engine/verus/fork.toml`, commit `36d65c3f`), rebased onto the primary
pin `7d829946`. Its Linux and macOS runtimes include the spec-formal correction
and the erasure shadow-check index; consumer qualification is tracked in
[the runtime record](validation/shadow-index.md). See [engine](../engine/verus/README.md) and
[macOS engine](validation/macos-engine.md). Stock releases
are the conformance oracle: `sail-conformance run` compares Sail on its fork
with plain stock Verus at the primary pin. Under a secondary pin the fork has
no build, so the Sail side runs that stock release with `sail-z3`. The secondary
rows therefore test the shim. They are not supported product configurations.

| Release | Role | Z3 | Rust | sail conformance (fast tier) | Notes |
|---|---|---|---|---|---|
| `0.2026.10.18.7d82994` | primary | 4.16.0 (bundled, same bytes as 426d8b0's) | 1.99.1 | 36d65c3f: native Linux fast 147/147, standard/deep 159/159 Same in every mandatory corpus arm; fork direct/cache-fill/cache-warm each 4,901 Same. Both installed matrices have 31 valid comparisons and 651 matching mutation/control comparisons each | The corpus is validated against this release; Sail's Verus is built on it. See [the upgrade](#upgrade-to-0202610187d82994) |
| `0.2026.10.04.426d8b0` | secondary | 4.16.0 (bundled) | 1.98.1 | As primary: 147 of 147 the same (macOS arm64 and Linux x86-64); standard tier 159 of 159 (Linux), stock pass-through before ADR 0043; Sail on fork `73dea021`: see [the fork-default record](validation/fork-default.md). Not yet run as a secondary | Previous primary, kept as an A/B baseline; needs `rustup toolchain install 1.98.1` |
| `0.2026.09.06.8dea4a2` | secondary | 4.16.0 (primary's build; VI-0006) | 1.98.0 | 147 of 147 the same (macOS arm64, 2026-10-09), against the 426d8b0 tree | See below |

## Upgrade to 0.2026.10.18.7d82994

The primary moved from 0.2026.10.04.426d8b0 to 0.2026.10.18.7d82994 (81
upstream commits; Rust 1.98.1 to 1.99.1; Z3 unchanged). The published crates
moved with it: `vstd`, `verus_builtin_macros` and
`verus_state_machines_macros` to `0.0.0-2026-10-18-0147`, `verus_builtin` to
`0.0.0-2026-10-11-0230` (the pinned `vstd` is in `corpus/toolchain.toml`,
[ADR 0059](decisions/0059-pinned-vstd-and-generated-source-policies.md)).
Upstream changes that can show in corpus results:

- `--verify-only-module` is now reported as partial verification (upstream
  `0a5e114f`): the summary line gains "(partial verification with
  `--verify-*`)" and the JSON `is-verifying-entire-crate` is `false`. Sail
  already treated the flag as partial, and no Sail golden or fixture records
  the old output; both conformance arms run the same release.
- vstd removed `pervasive::assume` (#3265) and added `no_unwind` and atomic
  `Ordering` preconditions (#3111, #3226), which can make previously verifying
  code fail. Corpus projects use `patch_verus_deps`, so they build against the
  pinned source.
- Vest at its corpus pin no longer verifies with the default rlimit:
  `parse_cbor_with_child` (`vest_lib/src/cbor/format.rs`) exceeds it under
  stock 7d82994 and Sail alike. Upstream verita runs Vest with
  `--rlimit 100`. The corpus entry now expects that one error
  ([VI-0032](verus-issues/VI-0032-vest-rlimit-on-7d82994.md)).
- Cargo 1.99.1 no longer passes a registry package's `[lints]` to the compiler
  under `--cap-lints allow`; the shipped native shapes were re-observed.

The previous `7d9d5410` runtime's corpus tiers, source suite, installed mutation
cohorts and matrices have completed. Mac solver input streams are stable over three
runs of 320 direct inputs; one existing NLA resource-count variation leaves
the strict output check at 319/320. Performance acceptance remains open; see
the [runtime record](validation/spec-signature-runtime.md).
Current `36d65c3f` qualification is in the
[erasure index record](validation/shadow-index.md).

## Explicit Cargo selection

Sail respects `RUSTUP_TOOLCHAIN`, project toolchain files and an explicitly
selected Cargo (ADR 0058). Build-script receipt tracking is qualified for
these Cargo releases ([ADR 0084](decisions/0084-qualified-cargo-range.md)):

| Cargo | Source commit |
|---|---|
| 1.93.0, 1.93.1 | `083ac5135f96` |
| 1.94.0 | `85eff7c80277` |
| 1.94.1 | `29ea6fb6a5db` |
| 1.95.0 | `f2d3ce0bd7f2` |
| 1.96.0 | `30a34c6821b5` |
| 1.96.1 | `356927216a2d` |
| 1.97.0, 1.97.1 | `c980f4866141` |
| 1.98.0, 1.98.1 | `797e8a9bca27` |
| 1.99.0, 1.99.1 (the pin) | `5f94df4789f0` |

A project whose `rust-toolchain.toml` selects one of them, as Anvil's selects
1.98.0, gets proof receipts and unchanged-call replay, with output identical
to `cargo verus verify` under the same file. Instant revert keeps its own
narrower profile, which excludes crates with build scripts or dependencies
other than vstd whatever the Cargo (`SAIL3146`). The shipped vstd proof still applies only with the pinned Cargo.

When the selected Cargo has any other source commit (1.92 and earlier, a
newer release not yet qualified, or a locally built Cargo), projects whose
selected dependency closure contains build scripts use plain Cargo freshness
with Sail's solver cache. They establish no proof receipts; JSON reports
Unknown and explains `no_reuse` (`SAIL3139`). Select a qualified toolchain,
for example `RUSTUP_TOOLCHAIN=1.99.1 sail verify`, to enable the protocol;
unset `CARGO` if it explicitly names a different Cargo binary. Missing or
malformed protocol observations still fail closed rather than identifying a
different Cargo version. `ci/run.py cargo-range` reruns the self-test and
`scripts/cargo-protocol-audit.py` the audit when a new release is qualified.

## Plain Verus under the secondary release (fast tier)

The fast tier's in-tree sources (vstd, examples) are those of the **primary**
release's commit. The results below were taken when 426d8b0 was the primary;
the fast tier now uses 7d82994's sources. Under the older secondary release, some of them fail
simply because they are newer than that release. sail matches plain Verus on
every unit either way (147 of 147 the same).

- **Exit non-zero under the secondary:** 21 of 147 units.
- **Of those, 5 are expected-failure examples** (`assertions.rs`,
  `basic_failure.rs`, `debug.rs`, `debug_expand.rs`,
  `test_expand_errors.rs`). They fail under the primary too.
- **The rest fail to build or verify** because their sources need the newer
  release: vstd itself, human-eval-verus (it depends on the newer vstd), and
  14 further examples, including `guide/*`, `iterators/*` and `mergesort.rs`.

Use the secondary pin for external projects written against that release, such
as vest's recent history (`sail-bench history-replay`). The in-tree tier
targets the primary.

## Optional Singular validation

The binary releases omit Singular support. Use `ci/local-singular.py` to build
the pinned commit with `--features=singular` and compare the tagged integer-ring
examples and memory allocator in pass-through, fill and warm modes. The separate
image pins the Singular package and uses separate build/cache volumes. No CI
workflow runs this step. Source selection is explicit through
`SAIL_VERUS_SOURCE_BUILD`; artifact identity failures are infrastructure errors.
A local run on 2026-10-09, after the diagnostic fix, completed all three modes:
3 units, 606 functions, all the same, zero differences, zero infrastructure
errors and zero skips in each mode. Verus reports 9 and 27 verified for the
integer-ring examples and 736 for the allocator, all with zero errors. The
final cache held 8,080 entries. One unit had resource-count drift without
verdict or diagnostic drift. The source build ran natively on macOS arm64;
its Singular subprocess used the pinned local Linux image under amd64
emulation, so these results show correctness and give no Linux benchmark numbers.
