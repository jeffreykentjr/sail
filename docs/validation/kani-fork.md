# Kani fork: deterministic output and stock conformance

Status: **passes with release 2.** Sail's Kani runtime is `Chelis-Lang/kani`
release `sail-kani-0.68.0-2`, with stock Kani 0.68.0 kept as the oracle
([ADR 0187](../decisions/0187-kani-deterministic-output-fork.md)). Its CBMC
input is byte-identical for 49 of 49 harnesses across ten rebuilds from one
checkout path (S3's rule needs 99%), and on the fast corpus and s2n-quic-core
it agrees with stock on every verdict and every check of all 100 harnesses
(44,623 checks), with the vtable sanity-check description as the one masked
field. Release 2 adds the sixth determinism cause's fix, which makes a
contract harness with `old()` snapshots reproducible (stock and release 1: 10
distinct inputs in 10 rebuilds; release 2: 1), and a hidden
`--harness-order` driver option that Sail uses to start long harnesses first.
Paths in the GOTO program were studied: they do not reach the SAT formula, and
nothing was built for them.

## Release 2

| | |
|---|---|
| Branch | `sail/0.68.0` at `65ade112`: release 1's `320178f6` and `ecf42b98`, then `b358df58` (`old()` snapshots in a `BTreeMap`), `ff175806` (`--harness-order`), `65ade112` (fork note) |
| Bundle build | `sail-bundle.yml` run 46155599807, dispatched with `sail-kani-0.68.0-2`; a build-only run of the same tree minus the note commit (46153211163) gave the bundle the experiments below used before release |
| Release | prerelease `sail-kani-0.68.0-2` at `65ade112`: `kani-0.68.0-x86_64-unknown-linux-gnu.tar.gz`, 140,357,018 bytes, sha256 `f9e298783f00ff9744cc9af1c26c057d25fa1d7ae069dc2c3e132e24d7f6a68d`, and its `.sha256` file |
| Sail pin | `engine/kani/fork-bundle-linux.json`, regenerated from the released archive (the generator reproduces release 1's pin byte for byte from its archive) |
| Host | one `c7i.8xlarge` (32 vCPU, 61 GiB), us-east-2, Ubuntu 24.04, kernel 7.0.0-1018-aws, lane `kani-fork2`, 2026-11-28 |

Against release 1 the archive has the same 120 file names, modes and empty
directory. Thirteen files differ: `kani-driver` (the option), `kissat`
(build date and host), the macro source
`library/kani_macros/src/sysroot/contracts/shared.rs`, the three
`libkani_macros.so` builds, and the six Kani library archives built against
them. `kani-compiler`, CBMC, `goto-cc`, `goto-instrument` and every Rust
library are byte-identical to release 1 and so to stock.

### Sixth cause: `old()` snapshots

S8 found that Kani's contract macros collect the expressions lifted out of
`old(...)` in a `HashMap` and emit the `let` statements that snapshot them in
its iteration order, which is seeded afresh every time the macro runs. Kani
0.68.0 has the same code. The fix collects them in a `BTreeMap` keyed by the
generated name, ported unchanged from S8's patch.

Fixture: `corpus/kani/old-snapshots`, one `proof_for_contract` harness on a
function whose postcondition takes four `old()` snapshots (run on the host
without its `[workspace]` line, outside any workspace). Ten rebuilds per arm
from one checkout path, fresh target each, real runs,
`cargo kani -Z function-contracts -Z unstable-options -j 4 --output-format terse`:

| Arm | Distinct L1 symbol tables | Distinct L2 CBMC inputs | Verdict |
|---|---|---|---|
| stock 0.68.0 | 10 of 10 builds | 10 of 10 | successful in all 10 |
| release 1 | 10 of 10 | 10 of 10 | successful in all 10 |
| release 2 | **1** | **1** | successful in all 10 |

Release 1 already removes S3's five causes, so its remaining variation is
this one. Stock against release 2, build 1 of each: the same 342 checks (333
`SUCCESS`, 9 `FAILURE`), exact.

### Start order: `--harness-order`

Kani sorts harnesses by source location, then hands that list to an indexed
parallel iterator, which splits it between workers before any starts. The
fork option replaces only the start order: a queue gives each idle worker the
next listed harness, unlisted ones follow in Kani's order, unknown names are
ignored, and results are still collected in Kani's order. Without the option
the code path is unchanged. Driver unit tests cover the schedule, start order,
reporting order and fail-fast abort; all 105 `kani-driver` tests pass.

On the host, release 1 and the pre-release build without the option gave the
same arrayvec pilot output, apart from timing, thread numbers and the install
prefix. On `s2n-quic-core`, warm, `-j 8`, the pre-release build without the
option and then with an order file listing the harnesses longest first by the
first run's export:

| | Without the option | Longest first |
|---|---|---|
| Wall | 278.5 s | 241.4 s |
| CBMC start of `alloc_test`, `vectored_copy_fuzz_test` (the two longest) | 38.7 s, 43.9 s after the first harness | 1.1 s, 1.4 s |
| Export: harness order, statuses, checks | | identical |
| Terse output | | identical as a multiset; streamed result lines come in completion order, as stock already prints them under `-j` |

One pair of runs, so the wall times show the effect, not its size; the batch
gate below measures it.

A missing order file fails before any work:
``Failed to read the harness order file `…`: No such file or directory``.

### Paths in the CBMC input

A3 saw two Kissat harnesses in `s2n-quic-core` take about 20% longer in one
arm, and the time followed the absolute target and bundle paths. To find
where paths enter, the same release-1 bundle was installed twice, at
`~/fork1home` and at the longer `~/p/install-b-with-a-longer-name`, and each
project was built in the project's own target (arm A) and in
`~/p/target-b-elsewhere` (arm B). A wrapper captured every CBMC input.

- **Bytes.** No CBMC input was byte-identical between the arms (0 of 9 pilot,
  0 of 40 `s2n-quic-core`). After replacing arm A's install prefix with arm
  B's, all 49 were. Per harness, the install path appears in exactly two
  strings, the directory and file name of the bundle's `kani_lib.c`, which
  `goto-cc` records in source locations. The target path is in no input; it
  reaches CBMC only as its file argument. Rust standard library locations
  carry the bundle build machine's path
  (`/home/runner/.rustup/toolchains/…`), the same for every install, and
  dependency sources carry `CARGO_HOME`.
- **Formula.** For `vectored_copy_fuzz_test` and `oracle_test`, the DIMACS
  output of each arm's own CBMC on its own input and argument list was
  identical, clauses and comments (9,565,939 and 5,602,871 lines). Under
  `--external-sat-solver kissat`, a wrapper hashed every formula CBMC passed
  to Kissat: the same 7 and 5 formulas in both arms, in all three rounds.
- **Time.** Both arms of both harnesses ran side by side, three rounds, full
  CBMC and Kissat: `vectored_copy_fuzz_test` 237.5, 238.3, 237.6 s against
  237.4, 238.2, 238.0 s; `oracle_test` 145.5, 145.8, 145.6 s against 145.0,
  145.4, 145.4 s. Every property status was equal.
- **What a user sees.** The `kani_lib.c` path is printed in the location and
  trace of checks in Kani's C library, for example the `__rust_dealloc`
  alignment checks (46 of `oracle_test`'s 1,820 properties differ between the
  arms only there). Stock prints its own install path in the same field.

So paths do not change what CBMC or Kissat compute, and mapping them to fixed
prefixes cannot recover A3's gap. Nothing was built: `goto-cc` records the
real working directory, so a fixed prefix would need rewriting the GOTO
binary or precompiling Kani's C library into the bundle, for no solver
effect. The gap's cause is outside the GOTO program; see the batch record.

### S3 rule and stock-versus-fork with release 2

The release 1 method below, unchanged, with release 2 installed by
`cargo kani setup --use-local-bundle` (sha256 checked; all 120 files match
the new pin) and stock from `cargo install`.

| Project | Builds | L1 identical | L2 identical |
|---|---|---|---|
| arrayvec pilot | 10, all real runs | 9 of 9 | 9 of 9 |
| s2n-quic-core | 10: build 1 real, 2 to 10 byte-only | 40 of 40 | 40 of 40 |
| lading_throttle | 2 real | 17 of 17 | 17 of 17 |
| x86_64 | 2 real | 34 of 34 | 34 of 34 |

Stock across its two real builds: arrayvec 8 of 9, lading 9 of 17, x86_64
23 of 34 at L2.

| Project | Harnesses | Checks | Kani summary | Exact | Prefixes mapped | Vtable description masked |
|---|---|---|---|---|---|---|
| arrayvec pilot | 9 | 2,127 | identical (6 verified, 3 failed by design) | 2 of 9 | 2 of 9 | **9 of 9** |
| lading_throttle | 17 | 4,374 | identical (17 verified) | 9 of 17 | 9 of 17 | **17 of 17** |
| x86_64 | 34 | 6,757 | identical (34 verified) | 34 of 34 | 34 of 34 | **34 of 34** |
| s2n-quic-core | 40 | 31,365 | identical (40 verified) | 1 of 40 | 20 of 40 | **40 of 40** |

Statuses are equal in every project. Release 2 against itself, build 1
against build 2: exact on every harness of arrayvec, lading and x86_64.

### Sail against direct: `ci/run.py conformance kani fast`

Same host, this branch, `SAIL_KANI_JOBS=12`, three rounds; both arms run
release 2 from Sail's stage. Sail's claims equal the direct claims in all 78
harness rounds (arrayvec 18 bounded-success, 6 counterexample, 3
bound-insufficient; lading 51 bounded-success), and no property, check,
status or count differs (17,526 checks compared). The harness still reports
every round as `Different`, on invocation fields only: the driver's
`--target-dir`, the goto and output paths below it, the `Reading GOTO
program` line, `PATH` without the duplicate `/bin`, and in 10 rounds a
compiler warning that a cold build prints and Sail's warm kept target does
not. All of them come from the batch executor's kept target and
authenticated `PATH` (ADR 0186), which landed after the conformance harness
was written; the fault arm's control row fails the same way, on the kept
target's `targets` directory, while every fault row passes. Recorded as
[#833](https://github.com/Chelis-Lang/sail/issues/833) for the harness's owner.
x86_64 stays blocked on Cargo features, as before. The stock-versus-fork
comparison above, not this harness, is the qualification for release 2.

The sections below record release 1's qualification, which release 2 repeats
above.

## The fork and its bundle

| | |
|---|---|
| Repository | `Chelis-Lang/kani`, public GitHub fork of `model-checking/kani`, default branch `sail/0.68.0` |
| Branch | `sail/0.68.0` = tag `kani-0.68.0` (`0d2328a9`) + `320178f6` (the S3 patch, `kani-0.68.0-deterministic-goto.diff`, applied unchanged) + `ecf42b98` (fork note in the README, `.github/workflows/sail-bundle.yml`) |
| Upstream workflows | all 14 disabled on the fork; the three push-triggered runs started by the first push were cancelled |
| Bundle build | `sail-bundle.yml` run 46136353516 on `ubuntu-22.04`: upstream's setup scripts (rustup, CBMC 6.11.0 `.deb`, Kissat 4.0.1, cvc5), the `charon` submodule, then `cargo bundle -- 0.68.0`; 5 min 47 s end to end |
| Release | prerelease `sail-kani-0.68.0-1` at `ecf42b98`: `kani-0.68.0-x86_64-unknown-linux-gnu.tar.gz`, 140,334,843 bytes, sha256 `b0b2561a4dfa6deaba292bd1775f5c217371dbaed6cc1be942efd6f50c0b97cb`, and its `.sha256` file |
| Sail pin | `engine/kani/fork-bundle-linux.json` (all 120 files and the empty `scripts/` directory); stock stays in `engine/kani/bundle-linux.json` |

The fork archive has the same 120 file names, modes and empty directory as
stock. Three files differ:

| File | Stock | Fork | Why |
|---|---|---|---|
| `bin/kani-compiler` | 11,415,008 bytes | 11,447,496 bytes | the patch |
| `bin/kani-driver` | 8,485,320 bytes | 8,484,328 bytes | the patch |
| `bin/kissat` | 529,600 bytes | 529,600 bytes | built from source by upstream's setup; the only differing string is its embedded build date and runner host name |

`cbmc`, `goto-cc`, `goto-instrument`, `goto-analyzer`, the Kani library and
every Rust library are byte-identical to stock: the hosted runner reproduces
upstream's library build exactly.

## Environment

| | |
|---|---|
| Host | one `c7i.8xlarge` (32 vCPU, 64 GiB), us-east-2, Ubuntu 24.04.5, kernel 7.0.0-1018-aws, lane `kani-fork`, 2026-11-28 |
| Stock (oracle) | `cargo install --locked kani-verifier --version 0.68.0`, `cargo kani setup`; all 120 installed files match `engine/kani/bundle-linux.json` |
| Fork | `KANI_HOME=~/forkhome cargo kani setup --use-local-bundle` with the release archive (sha256 checked); all 120 installed files match the fork pin |
| Rust | nightly-2026-08-21 (rustc 1.100.0-nightly 8925ea358), installed by Kani setup for both arms |
| Projects | arrayvec 0.7.8 pilot (Sail `b22a60f7`, `spikes/kani-pilot/pilot`, its `Cargo.lock`); rust-osdev/x86_64 `9fc13798` (`--all-features`); DataDog/lading `7b3d3f78` (`lading_throttle`, `--solver cadical`); aws/s2n-quic `e11382fd` (`quic/s2n-quic-core`, S3's `Cargo.lock`, sha256 `5b7738d1…6cd2b3`) |

## Method

S3's method, unchanged: a wrapper installed as each bundle's `cbmc` records
the sha256 of the exact file CBMC reads (L2) and runs the real binary, or
replays one recorded output in byte-only builds. L1 is the `*.symtab.out`
file `kani-compiler` writes. Every build removes the target directory and runs
`cargo kani ARGS -Z unstable-options -j N --output-format terse` from one
checkout path; builds 1 to 5 use 32 Cargo jobs and `-j 16`, builds 6 to 10
use 3 and `-j 5`. `RUSTC_WRAPPER` was empty.

Per-check comparison uses S3's `compare_checks.py`: per harness the CBMC exit
code, `cProverStatus` and the multiset of (property, description, file, line,
column, function, status) from the raw `cbmc --json-ui` output, plus Kani's
summary lines. Install prefixes (`~/.kani/kani-0.68.0` and
`~/forkhome/kani-0.68.0`) are mapped to one token; then the description of
the "Correct CBMC vtable size" check is masked.

## S3 rule: rebuilds from one checkout path

| Project | Builds | L1 identical | L2 identical |
|---|---|---|---|
| arrayvec pilot | 10, all real runs | 9 of 9 | 9 of 9 |
| s2n-quic-core | 10: build 1 real, 2 to 10 byte-only | 40 of 40 | 40 of 40 |
| lading_throttle | 2 real | 17 of 17 | 17 of 17 |
| x86_64 | 2 real | 34 of 34 | 34 of 34 |

Stock across its two real builds: arrayvec 1 of 9, lading 9 of 17, x86_64
26 of 34 at L2. No harness's goto file name varied in either arm.

## Stock versus fork, per check

Build 1 of each arm, real runs.

| Project | Harnesses | Checks | Kani summary | Exact | Prefixes mapped | Vtable description masked |
|---|---|---|---|---|---|---|
| arrayvec pilot | 9 | 2,127 | identical (6 verified, 3 failed by design) | 2 of 9 | 2 of 9 | **9 of 9** |
| lading_throttle | 17 | 4,374 | identical (17 verified) | 9 of 17 | 9 of 17 | **17 of 17** |
| x86_64 | 34 | 6,757 | identical (34 verified) | 34 of 34 | 34 of 34 | **34 of 34** |
| s2n-quic-core | 40 | 31,365 | identical (40 verified) | 1 of 40 | 20 of 40 | **40 of 40** |

Statuses are equal in every project (for example arrayvec 2,040 `SUCCESS`
and 87 `FAILURE` in both arms). The masked checks number 22, 48, 0 and 100
and are `SUCCESS` in both arms; masking hides their description only, and
their status, location and property stay compared. Stock prints, for example,
`(MIR type RigidTy(Adt(AdtDef(DefId { id: 768, …` where the fork prints
`(MIR type arrayvec::CapacityError<u8>)`.

The oracle does not reproduce that field itself. Stock against stock, build 1
against build 2: arrayvec 2 of 9 exact and 9 of 9 masked, lading 9 of 17 and
17 of 17, x86_64 34 of 34. Fork against fork: exact on every harness of all
three projects.

## Release version bumps (investigation, nothing built)

S4 found that each s2n-quic release commit, which bumps every crate's
version, misses every harness. Question: could a fork change name symbols
without the version-derived hash and keep user-visible output identical?

**Where the version enters.** Cargo hashes the package version into the
`-C metadata` value it passes to the compiler, and rustc derives the crate's
`StableCrateId` from it. Kani's GOTO names reach that identity four ways:
function symbols are rustc's v0 mangled names (`…Cs<disambiguator>_10kani_pilot…`);
type tags are `tag-_<type_id_hash>`; constant allocations and `global::N`
names carry the codegen-unit name (`kani_pilot.<16 hex>::kani_pilot::…`); and
the fork's allocation fingerprints hash definition paths, which include the
crate identity. Kani's own check IDs (`KANI_CHECK_ID_<cgu>_<n>`) carry the
codegen-unit name too, but `kani-driver` strips them before printing.

**Experiment.** Fork arm, one checkout path, real runs. The arrayvec pilot
goes from version 0.0.0 to 0.0.1; s2n-quic-core from 0.92.0 to 0.92.1 (its
nine exact `=0.92.0` requirements follow). Symbol tables are dumped with
`goto-instrument --show-symbol-table` and compared field by field.

| | arrayvec pilot | s2n-quic-core |
|---|---|---|
| L1 and L2 identical across the bump | 0 of 9 | 0 of 40 |
| Symbol tables identical after masking the four identity token families | 3 of 9 | 0 of 40 |
| Per-check records identical (check-ID tags masked) | 9 of 9 | 28 of 40 |
| The same, vtable description masked | 9 of 9 | 35 of 40 |

Masking tokens after the fact is not enough: the residue is unnamed
`global::N` allocations whose numbers now name other allocations (31 against
36 bytes), because Kani numbers them in code-generation order and that order
follows the hashed names. S4's renumbered check IDs have the same cause.

To test a version-free identity without building anything, a
`RUSTC_WORKSPACE_WRAPPER` replaced Cargo's `-C metadata` for workspace
members with a hash of the crate name, crate types, `--test`, the `--cfg` set,
edition and crate root path, leaving `-C extra-filename` alone:

| With the version-free identity | arrayvec pilot | s2n-quic-core |
|---|---|---|
| L1 and L2 identical across the bump | **9 of 9** | **40 of 40** |
| Per-check records identical across the bump, exact | 9 of 9 | 40 of 40 |
| Per-check records against the Cargo identity at the same version (check-ID tags and vtable description masked) | 9 of 9 | 34 of 40 |

Kani's printed output already carries the crate identity. Across the pilot
bump, Kani's regular output differs in 1,380 lines: CBMC's progress lines
name loops and goto files by mangled symbol (`Unwinding loop
_RNvNtCskqJ6IaSJL2h_10kani_pilot9harnesses7any_vec.0`). In the per-check
records, the six s2n-quic-core harnesses that differ name some properties by
mangled symbol, print `sizeof(struct _<type-id hash>)` in CBMC's `memcpy`
check descriptions, and attach a vtable sanity check to a different
monomorphisation, since only the first function generated carries it.

**Verdict.** A fork change can remove the miss but not while keeping
Kani's printed output identical to stock, so it is not clean and nothing is
built:

- *How it would work.* `kani-compiler` already rewrites the rustc arguments
  it receives (it appends its required flags in `kani_compiler::run`), so it
  could replace `-C metadata` as the wrapper did. The simulation shows that
  removes every release-bump miss on both projects, with verdicts and checks
  unchanged across the bump.
- *Why it is not output-preserving.* Stock prints rustc's crate identity in
  property names, CBMC `memcpy` descriptions, loop names and goto file names.
  A fork with its own identity prints different hashes there: 6 of 40
  s2n-quic-core harnesses would differ from stock in fields the conformance
  compares exactly today, and Kani's regular output would differ on every
  harness. Conformance would have to mask hash tokens inside those fields.
- *Other costs.* The replacement must stay unique (two versions of one
  registry crate differ only in their source path), it changes every
  `TypeId` value a program can observe, and no stock run can produce its
  names. It would need its own ADR under ADR 0049's conformance rule and
  whole-corpus validation. The gain is S4's release-commit misses: 16 of 60
  s2n-quic commits, none on Firecracker.

## Sail's runtime path

The changed `sail` binary, built on the same host, installed the fork runtime
with `sail engine install --backend kani`: it downloaded the release asset
named by the pin, authenticated every file and reported
`"runtime_release":"sail-kani-0.68.0-1"`. `sail verify --backend kani` then
ran two pilot harnesses through the staged fork bundle:
`harnesses::p1_push_pop_roundtrip` was `bounded_success` (exit 0) and
`harnesses::f1_push_never_panics` was `counterexample` (exit 1), matching
Kani's summary for both arms above.

## Limits

- One host, one checkout path. The cross-path loss S3 found on bolero
  harnesses (`CARGO_MANIFEST_DIR` in the program) is unchanged.
- s2n-quic-core builds 2 to 10 replayed a recorded CBMC output; their L2
  bytes are real, their verdicts are not.
- Kani's own regression suite was not run on the fork.
- No harness here uses contracts, stubbing or loop contracts; Firecracker and
  the rest of the standard tier were not compared.
- No macOS bundle exists yet.
- Release 2: the `--harness-order` timing is one pair of runs; the batch
  record's gate is the measurement. The path study covers one host and two
  install and target locations.
- Release 2: Sail-against-direct conformance does not pass until #833 is
  fixed; the stock-versus-fork per-check comparison does.

## Attempts

| # | Date | Result | Cause |
|---|---|---|---|
| 1 | 2026-11-28 | Pilot version-bump runs with Kani's regular output failed at once | `--jobs` requires `--output-format=terse`; rerun without `-j` |
| 2 | 2026-11-28 | Release 2 longest-first run of `s2n-quic-core` failed in 1.9 s | the order file was never written (the generator read the export's `harness_id` under the wrong key); rerun with it |
| 3 | 2026-11-28 | `ci/run.py conformance kani fast` stopped before any harness: `Sail's Kani stage: No such file or directory` | conformance looked for stock-era stage names; fixed in this change |
| 4 | 2026-11-28 | `ci/run.py conformance kani fast`: every harness round `Different` | kept-target invocation fields (#833); claims and checks equal |

## Evidence

`2026-11-28-kani-fork.tar.gz`, 4,494,814 bytes, sha256
`9c7772790ab6aa45b7e10b38e33ded3626e532063af177822c9fef5088acfcfe`, kept
outside the repository. It holds the two fork commits as patches, the bundle
workflow log, every script and wrapper, both install inventories, per-build
metadata, hashes at both levels, driver logs, compact per-check records of
every real run, the version-bump dumps' analysis, Kani's regular output for
the pilot bump, the Sail runtime log and results, and the Kissat string diff.
Goto binaries and raw CBMC JSON were not retained. The host was terminated
after the copy (about one hour up).

Release 2: `2026-11-28-kani-fork-2.tar.gz`, 372,071,158 bytes, sha256
`7c0b8131b67cdabf6b3d2d8ab9e442b67eb0850613cea94c5a30b9edd1a57c4d`, kept
outside the repository. It holds the three new fork commits as patches, both
bundle workflow logs, the release and pre-release pins and the pin
generator, every host script and wrapper, the path study's input hashes,
argument lists, CNF hashes, timings and CBMC JSON, the `old()` fixture runs,
the order-hook runs and exports, per-build metadata, hashes and compact
per-check records of every corpus run, the batch gate's files, the
conformance and fault-arm reports, and #833's text. GOTO binaries and CNF
files were not retained. Lane `kani-fork2` was up about 2 hours 10 minutes
and was terminated after the copy.
