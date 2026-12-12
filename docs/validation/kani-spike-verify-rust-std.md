# Kani spike S8: verify-rust-std sample

Status: **ran on 2026-11-28; informational, no pass rule.** verify-rust-std's
hand-written suite is small in CPU terms: all 1,961 harnesses verify in
11 min 46 s at `-j16` on one 32-vCPU host, 2.3 hours of linking,
instrumenting and checking. A seeded, stratified sample of 400 of them
predicted that figure within 5%. About half of the post-build tool time is
CBMC and the rest is `goto-cc` and, mostly, `goto-instrument`'s contract
instrumentation. Stock Kani at the project's pin reproduces 0 of 400 CBMC
inputs across three rebuilds. The S3 patch ports with one trivial conflict
and makes 389 of 400 identical. A sixth fix, in Kani's contract macros, makes
400 of 400 identical, and 1,961 of 1,961 over the full suite. The 100 sampled autoharness functions cost little each,
but 48 of them fail and one hit the 10-minute cap. This is spike S8 of the
Kani phase design (`docs/design/kani-phase.md`, ADR 0180); nothing here is
product code and no Sail code ran.

The method follows S2 ([cost split](kani-spike-cost-split.md)) and S3
([GOTO determinism](kani-spike-goto-determinism.md)). Evidence handling
follows ADR 0038.

## Environment

| Item | Value |
|---|---|
| Host | EC2 r7i.8xlarge (32 vCPU Xeon Platinum 8488C, 247 GiB, no swap), us-east-2, Ubuntu 24.04.5, kernel 7.0.0-1018-aws, lane `kani-s8`, about 2.5 hours |
| verify-rust-std | model-checking/verify-rust-std at `f94155ef2983580c9c012740b75793df2922d2e5` (2026-11-25), submodules initialised |
| Kani | the project's pin in `tool_config/kani-version.toml`: model-checking/kani `87c87010eda7797d7fa14033ca68bcbe17184a63` (2026-11-22, main). It is 169 commits after the `kani-0.68.0` tag and still reports version 0.68.0. Built as `scripts/run-kani.sh` builds it: `scripts/setup/ubuntu/install_deps.sh` (20 s), then `cargo build-dev --release` (80 s) |
| Rust | `nightly-2026-11-21` (the pin's `rust-toolchain.toml`) |
| CBMC, solvers | CBMC 6.11.0 (`/usr/bin`, from `install_deps.sh`), Kissat 4.0.1 |

Every verification run uses the arguments of `scripts/run-kani.sh`:
`verify-std -Z unstable-options ./library -Z function-contracts
-Z mem-predicates -Z float-lib -Z c-ffi -Z loop-contracts -Z quantifiers
-Z stubbing --no-assert-contracts … --output-format=terse --cbmc-args
--object-bits 12`, with `--jobs=16`. The sample selects harnesses with
`--harness NAME … --exact`, as the CI partitions do. Hand-written runs add
`--harness-timeout 40m`, which no harness came near. Autoharness runs use the
CI job's `--harness-timeout 10m --default-unwind 1000`. `RUSTC_WRAPPER` was
empty.

## Census

From `kani list` and `kani autoharness -Z autoharness --list`, each with the
script's unstable flags, `--std ./library --format json`:

| Kind | core | alloc | std | Total |
|---|---|---|---|---|
| Hand-written `#[kani::proof]` | 652 | 55 | 0 | 707 |
| Hand-written `#[kani::proof_for_contract]` | 1,236 | 18 | 0 | 1,254 |
| Autoharness candidates, plain | 19,059 | 558 | 1,722 | 21,339 |
| Autoharness candidates, under a contract | 631 | 4 | 9 | 644 |

The 705 functions under contract are the same in both listings. The
autoharness listing also repeats the 1,961 hand-written harnesses. Leaving
those out, it offers 26,634 plain and 644 contract candidates over every
crate in the std build. The 4,951 outside core, alloc and std (registry
dependencies 3,044, `compiler_builtins` 1,686, `proc_macro` 322,
`kani_core` 135, `std_detect` 101 and a few others) are outside the
challenge and were not sampled. The two listing commands took 10 min 20 s
(3.8 GiB peak) and 19 min 39 s (11.4 GiB peak).

## Sample

`sample.py` with seed 20261128 draws 500 names without replacement inside
each stratum (kind × crate). Within a kind, the allocation is proportional to
crate size with at least min(5, size) per nonempty crate:

| Kind | Allocation |
|---|---|
| Hand-written proof (200) | core 184, alloc 16 |
| Hand-written contract (200) | core 195, alloc 5 |
| Autoharness, plain (70) | core 60, alloc 5, std 5 |
| Autoharness, contract (30) | core 21, alloc 4, std 5 |

Autoharness functions are selected with one anchored
`--include-pattern '^<crate>::<name>$'` per function; Kani matches patterns
against the crate-qualified name. Every one of the 100 was selected. A
`kani autoharness` run also verifies every hand-written harness, so the
autoharness runs below include the full hand-written suite. This
accidentally provides a second full run.

## Runs

| Run | Harnesses | Wall | user + sys s | Cargo `Finished` line | Largest process GiB | Result |
|---|---|---|---|---|---|---|
| verify-std, hand-written sample | 400 | 4:49 | 1,631 + 69 | 45.5 s | 4.47 | 400 of 400 verified |
| verify-std, full suite (no `--harness`) | 1,961 | 11:46 | 8,477 + 322 | 133 s | 7.55 | 1,961 of 1,961 |
| autoharness, no pattern matched (first attempt) | 1,961 | 12:20 | 8,413 + 324 | 136 s | 7.39 | 1,961 of 1,961 |
| autoharness sample | 1,961 + 100 | 18:30 | 8,853 + 342 | 148 s | 7.07 | hand-written 1,961 of 1,961; automatic 52 verified, 48 failed |

After the build, the share of wall time is 84% on the sample and 81% on the
full suite. These figures subtract only Cargo's `Finished` line, which is the
bracketed figure in S2; no `--only-codegen` runs were made here. The build
compiles std once for the whole selection. `kani-compiler` used 107 CPU s
for the sample and 345 CPU s for the full suite (core 310 CPU s, 131 s wall,
3.1 GiB). The target directory is 1.37 GB for the sample and 5.4 GB for the
full suite. The largest process of each run is neither CBMC (at most
3.94 GiB) nor `kani-compiler`. S2 found the same pattern and attributed it to
kani-driver.

## Cost split

The S2 wrapper times every `kani-compiler`, `goto-cc`, `goto-instrument`,
`cbmc` and `kissat` process with GNU `time -v`; CBMC's stdout is kept
(zstd) for its `Runtime` lines. Tool times are wrapper wall times summed per
harness. Peak RSS is the largest traced process of the harness.

| Set | n | goto-cc s | goto-instrument s | CBMC s | CBMC share of tool time | SAT share of CBMC | Symex share | Median / p90 / max CBMC s | Slowest 10% share | Peak RSS median / p90 / max MiB |
|---|---|---|---|---|---|---|---|---|---|---|
| Sample, proof | 200 | 112 | 130 | 171 | 41.3% | 42.4% | 17.3% | 0.13 / 0.70 / 64.5 | 78% | 26 / 108 / 4,041 |
| Sample, contract | 200 | 66 | 442 | 632 | 55.5% | 69.0% | 7.9% | 0.38 / 3.9 / 172 | 78% | 46 / 284 / 1,142 |
| Sample, all | 400 | 178 | 572 | 803 | 51.7% | 63.3% | 9.9% | 0.29 / 3.4 / 172 | 82% | 40 / 180 / 4,041 |
| Full, proof | 707 | 382 | 486 | 769 | 47.0% | 46.1% | 16.4% | 0.11 / 0.87 / 75.3 | 84% | 23 / 109 / 4,034 |
| Full, contract | 1,254 | 388 | 2,758 | 3,461 | 52.4% | 61.4% | 9.9% | 0.37 / 4.1 / 351 | 77% | 44 / 264 / 1,142 |
| Full, all | 1,961 | 770 | 3,244 | 4,230 | 51.3% | 58.6% | 11.1% | 0.31 / 3.5 / 351 | 80% | 39 / 193 / 4,034 |
| Autoharness, plain | 70 | 8.4 | 11.6 | 23.5 (+1 timeout) | 54.1% | 14.6% | 19.2% | 0.03 / 0.12 / 14.1 | 92% | 15 / 35 / 409 |
| Autoharness, contract | 30 | 3.0 | 19.3 | 162 | 87.8% | 37.6% | 2.6% | 0.21 / 30.1 / 50.2 | 78% | 30 / 1,702 / 2,268 |

- **CBMC is about half the tool time here, not 95% as on S2's heavy
  projects.** Harnesses are many and small: 1,545 of 1,961 finish CBMC in
  under 1 s, 353 in 1 to 10 s, 54 in 10 to 60 s, 9 in 1 to 10 min and none
  longer. The slowest is `num::nonzero::verify::nonzero_check_isqrt_u32` at
  351 s. The full-suite p99 is 35 s.
- **Contract instrumentation is the other half.** `goto-instrument` takes
  2,758 s over the 1,254 contract harnesses, 0.8 times their CBMC time,
  against 486 s for 707 plain proofs. A reuse key at the CBMC boundary skips
  CBMC only. A reuse layer that wants the rest has to key on the linked
  input before `--dfcc`, the step S2 found adds contract instrumentation.
- **SAT is 59% of CBMC time over the suite.** Solvers are CaDiCaL for 1,952
  harnesses and external Kissat for 9.
- **Memory is modest per harness.** Over the full suite the median is
  39 MiB, p99 841 MiB, 10 harnesses exceed 1 GiB and none reaches 4 GiB.
  The largest is `str::validations::verify::check_run_utf8_validation` at
  3.94 GiB, followed by `str::pattern::verify::check_small_slice_eq`
  (3.45 GiB) and `ffi::c_str::verify::check_to_str` (2.85 GiB). The CI
  workflow's note that some harnesses reach about 10 GB does not reproduce
  for CBMC on this Linux host; the 7.55 GiB whole-run peak is the driver
  side.
- **CBMC's exit code is not the verdict.** CBMC exits 10 for 1,781 of the
  1,961 harnesses that Kani reports verified, every contract harness among
  them, because Kani's reachability checks are encoded as assertions that
  fail when reachable. An executor has to take the verdict from Kani's
  post-processing of CBMC's results, as Kani does.
- **Output volume.** CBMC's JSON stream is 15.0 GB over the full suite
  (median 1.1 MB, largest 274 MB). The 400 sample CBMC inputs are 455 MB
  (median 378 KB, largest 4.4 MB).

## Full-run CPU estimate

Stratified on the sample (stratum mean × stratum size, summed), the
hand-written suite needs 8,584 s of post-build tool time (95% interval
±2,469 s), 2.4 hours. The two measured full runs took 8,244 s and 8,165 s
(2.3 hours), 4% to 5% below the estimate. Whole-process CPU for the full
verify-std run was 8,799 s (2.4 hours) including the build. For comparison,
the upstream workflow's four Linux and four macOS partition jobs for one
recent `main` run (run 45705394487) took 278 runner-minutes, 4.6 runner-hours.
Each of those jobs builds Kani and the library again.

For the 21,983 autoharness candidates in core, alloc and std, the same
estimator gives 15,019 s (4.2 hours) for the functions that finish. Timeouts
are what this misses. One of the 100 sampled functions,
`sys::sync::rwlock::futex::RwLock::try_read` in std, ran into the CI job's
10-minute cap. Counting it at 600 s puts the estimate at 61.5 hours. That
figure rests on one timeout in a stratum of five and only shows that the
timeout rate, not per-function cost, sets the price of a full autoharness
run. The wrapper recorded no CBMC end for the timed-out process; it is
excluded from the table above.

The 48 autoharness failures are 40 of 70 plain functions (shifts,
`core_arch::x86` intrinsics, SIMD masks, float arithmetic and others) and 8
of 30 contract functions (`System::grow`, `grow_zeroed`, `grow_impl`,
`__rdl_dealloc`, `Box::from_non_null`, `from_non_null_in`,
`NonNull::drop_in_place`, `Duration::checked_sub`). Why they fail was not
analysed. The CI job runs only a curated include list.

## Determinism

The S3 method was used at one checkout path (`~/w/vrs`). Each rebuild removes
`target/`, runs the hand-written sample through the verify-std command
above, and hashes per harness the compiler's `*.symtab.out` (L1) and the
exact file `cbmc` is started on (L2). CBMC is replaced by one recorded output
so that only the pipeline runs. A rebuild takes 1 min 41 s to 1 min 45 s.

| Kani tree | Rebuilds | L1 identical | L2 identical |
|---|---|---|---|
| Stock pin | 3 | 0 of 400 | 0 of 400 |
| Stock pin, the traced run plus the three rebuilds | 4 | 0 of 400 | 0 of 400 |
| S3 patch ported (five fixes) | 3 | 389 of 400 | 389 of 400 |
| Five fixes plus contract `old()` order (six fixes) | 3 | 400 of 400 | 400 of 400 |
| Six fixes, full suite (6 min 41 s to 6 min 47 s per rebuild) | 3 | 1,961 of 1,961 | 1,961 of 1,961 |

Under stock, 395 harnesses take a different value in every build and 5
repeat one value once.

**Porting the S3 patch.** The 0.68.0 patch (146 lines, five files) does not
apply as is. Four of its five files apply cleanly, `operand.rs` at an offset
of 1 to 50 lines. One hunk conflicts: `codegen_nested_static_allocation` now
takes the name as `String` where 0.68.0 took `Option<String>`, so the
ported line passes `self.stable_alloc_name(alloc_id)` without `Some`. The
stable-hashing API the patch uses is unchanged on `nightly-2026-11-21`. The
ported patch is the same 146 lines and builds in 16 s incrementally.

**The sixth cause.** The 11 harnesses that still differ under the five fixes
are every `align_to_mut` contract harness in the sample. Comparing text dumps
(`goto-instrument --show-symbol-table` and `--show-goto-functions`) of two
builds shows only the statements of `align_to_mut`'s second `ensures`
closure in a different order, with local names (`var_N`) renumbered to
match. That clause has three `old(…)` expressions. Kani's contract macro
(`library/kani_macros/src/sysroot/contracts/shared.rs`, `build_ensures`)
collects them in a `HashMap<Ident, Expr>` and emits one
`let remember_kani_internal_<hash> = …;` per entry in the map's iteration
order, which changes every time the macro runs. Changing the map to a
`BTreeMap` fixes it (a few lines, same file). The snapshots are independent `let`
bindings of pre-state values, so their order has no meaning. Across the full
suite this affects all 64 `align_to_mut` harnesses: two stock runs disagree
on their check variable names, while every other harness's checks agree once
the vtable description is masked. S3's projects had no contract harnesses,
so S3 could not see this.

**Verdicts, stock against patched** (one real run each of the 400 sample
harnesses, CBMC JSON compared per harness):

| | Five fixes | Six fixes |
|---|---|---|
| Kani summary | 400 of 400 verified, both arms | 400 of 400 verified, both arms |
| CBMC exit code equal | 400 of 400 | 400 of 400 |
| (property id, status) multiset equal | 400 of 400 | 400 of 400 |
| (property id, description, status) equal | 289 of 400 | 289 of 400 |
| The same, vtable sanity-check description masked | 389 of 400 | 389 of 400 |

Over 69,051 checks, the patch changes no property's status. The description
differences are the vtable sanity-check text that the patch prints with
`Display` (425 such checks) and the renumbered `var_N` in the 11
`align_to_mut` harnesses. Stock emits those in a random order, so no
fixed order can match it. Two stock runs of the full suite also differ there:
1,512 of 1,961 harnesses agree exactly and 1,897 agree with the vtable
description masked.

## What this means for the design

- verify-rust-std is a large suite, but in CPU terms its hand-written part is
  2.3 hours on one host. What the project pays for in CI is eight runners
  rebuilding Kani and std, and contract instrumentation. CBMC-boundary reuse
  would save up to the CBMC half of 2.3 hours per unchanged run. The
  `goto-instrument` half needs a key before contract instrumentation.
- The fork's determinism fixes carry to the project's pin with one trivial
  conflict. The pin needs one more fix, in `kani_macros`, which the fork
  should carry.
- The decoder widening that S5 asks for (contracts, Kissat, stubbing) is a
  precondition here too: 64% of harnesses are `proof_for_contract`.
- Memory supervision matters less here than on Firecracker: no harness
  reaches 4 GiB.

## Limits

- One host, one day, wall clock on shared tenancy, `-j16` on 16 physical
  cores. Per-harness wall times include that contention.
- One traced run per arm. Variance between the two full runs is 1% in total
  tool time.
- Determinism was measured at one checkout path only, with no second path
  and no second host.
- The autoharness stratum has 100 functions, and its timeout rate rests on a
  single event.
- macOS was not run; the upstream CI also runs macOS partitions.
- The patched trees were not run through Kani's own regression suite.

## Attempts

| Date | Attempt | Result |
|---|---|---|
| 2026-11-28 | Census as a `systemd-run --user` unit | Killed when the ssh session closed (no lingering); rerun as a system unit |
| 2026-11-28 | Autoharness sample, patterns `^<name>$` | No function selected: Kani matches against `<crate>::<name>`. The run verified the 1,961 hand-written harnesses instead, kept above as a full run. Rerun with the crate prefix |
| 2026-11-28 | Original 0.68.0 patch on the pin | `git apply --check`: `patch failed: kani-compiler/src/codegen_cprover_gotoc/codegen/operand.rs:406`; ported as described |
| 2026-11-28 | Five fixes, three rebuilds | 389 of 400; sixth cause found and fixed |

## Evidence

`2026-11-28-kani-spike-verify-rust-std.tar.gz`, 585,066,929 bytes, sha256
`91c119a5995a1ad9d670ed3663af889fe9d7672322b98092212c5405e4510625`, kept
outside the repository. It holds every script (`sample.py`, `run.sh` and
`run2.sh`, the wrapper, `analyze.py`, `compare.py`, `checks.py`), both
listings, the sample (`run2.sh` is `run.sh` plus the full-suite switch), both ported patches and the final tree diff, and per run
the command, driver log, Kani metadata, per-process traces with zstd CBMC
output, per-harness tables, L1 and L2 hashes and comparisons. It also holds
the goto binaries and text dumps of the 11 harnesses classified above, and
tool hashes. The host was terminated after the copy, and
`scripts/perf-host.py list` shows no `kani-s8` instance.

Documentation changed: this record only. No command, MCP tool or released
behaviour changes, so the user guides and the consumer skill are unchanged.
