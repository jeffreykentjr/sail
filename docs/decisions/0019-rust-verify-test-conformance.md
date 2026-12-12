# 0019: `rust_verify_test` conformance from a Verus source build

- **Status:** accepted
- **Date:** 2026-10-09

## Context

ADR 0010 (item 4) put Verus's own test suite, `rust_verify_test`, in the
deep tier only. The corpus survey (`docs/survey/corpus.md` §1.3) found:
- it is the widest feature-coverage set Verus has, with many expected
  errors;
- its tests embed Verus code in Rust test macros, and the harness
  (`tests/common/mod.rs`) runs only against a source build: it finds
  `rust_verify`, `vstd.vir` and the macro libraries relative to its own
  executable, in `source/target-verus/<profile>`;
- it passes `VERUS_Z3_PATH` through to `rust_verify`, so the suite can run
  through `sail-z3` unchanged;
- `VERUS_KEEP_TEST_DIR=1` keeps each test's materialized input and prints
  how to rerun it.

Facts found while building it at the pinned commit (`426d8b0`):
- **Layout.** Verus's `source/.cargo/config.toml` sets `target-dir =
  "target-verus"`, so the test executables are in
  `source/target-verus/release/deps`, next to 1.1 GB of intermediates.
- **Size.** The suite has 4,695 tests in 142 test binaries; 58 are
  `#[ignore]`d.
- **Speed.** Most tests take a fraction of a second. The 19 `cargo::`
  tests drive `cargo verus` on small crates, each with a fresh temporary
  target directory, so each one builds (and its `verify` step verifies)
  vstd from scratch: minutes per run.
- **Two pieces of the output vary between identical runs,** and neither is
  Verus output: the OS thread id in a panic message (`thread 'name'
  (12345) panicked at`, Rust 1.98) and libtest's `finished in 0.52s`.
- **Temporary paths.** The two `cargo::cargo_new_*` tests fail plainly in
  a source build (`cargo-verus new` reports "no known toolchain manifest
  for Verus version 0.2026.10.04.426d8b0"), and their panic message
  names a `tempfile` directory with a random name, so plain runs of them
  never agree byte for byte.
- **Error order.** Verus verifies modules on several threads and prints
  each module's errors as it finishes, so errors from different modules
  come out in a run-dependent order (VI-0007). In the first full run (with
  Verus's default threads and 2 confirming plain runs), plain Verus
  disagreed with itself on 11 tests besides the two above, and 7 of them
  were first reported as `different`, because no plain run had happened to
  produce sail's order. None was a sail difference: rerun with up to 30
  confirming plain runs, 4 matched a plain run; for the other 3, 20 plain
  runs each produced sail's exact stderr several times (5 to 9 of 20).
- **One thread is stable but reports less.** With `--num-threads 1` the
  error order is the same in every run. But Verus then reports fewer
  errors on a few inputs: three tests whose expected outcome counts errors
  in two modules (`recursion::termination_checked_across_modules`,
  `exec_termination::mutually_recursive_exec_functions_in_different_modules_need_decreases_clause`,
  `state_machines::test_state_machine_req_custom_err_is_inert`) get one
  error instead of two and fail, plainly and under sail alike.
- **Other plain variation remains.** The `output_json` tests print
  Verus's `--output-json` document, whose `func-details` come out in hash
  order (VI-0008): one test showed 4 orders in 40 plain runs, even with one
  thread. Tests without `--no-report-long-running` can print timing notes
  ("has been running for 2 seconds") under load.

## Decision

**The build.** `cargo xtask build-verus-source` builds the pinned commit
(`corpus/toolchain.toml` `[verus].commit`) with Verus's own tooling, as
`BUILD.md` describes:
- **Location.** `<cache>/verus-src-build/<commit>`, never inside the
  repository: the commit is fetched shallowly into `verus/` there.
- **Toolchain.** `rustup toolchain install` in the checkout installs
  exactly what Verus's `rust-toolchain.toml` lists (1.98.1 with
  `rustc-dev`, `llvm-tools`, `rustfmt`). Its channel must equal
  `rust_toolchain` in `corpus/toolchain.toml`.
- **z3.** `tools/get-z3.sh` is never run. `VERUS_Z3_PATH` names the
  pinned z3 of the installed release (`cargo xtask fetch-verus`), checked
  by SHA-256 before the build and again after `vargo` copies it into
  `target-verus/release`.
- **Steps.** Build `vargo` (`tools/vargo`), then `vargo build --release`
  (Verus, and vstd built and verified), then `vargo test -p
  rust_verify_test --release --no-run --message-format=json`, whose
  messages name the test executables. At most 4 Cargo jobs
  (`SAIL_BUILD_JOBS` overrides).
- **Pruning.** Unless `--keep-intermediates`, everything the test
  executables do not need at run time is deleted: vargo's build,
  `source/target`, and in `target-verus/release` the `build`,
  `incremental`, `.fingerprint` and `examples` directories and every file
  in `deps` except the test executables. 1,481 MiB becomes 471 MiB.
- **Manifest.** `sail-build.json` (schema 1, `sail_verus::source_build`)
  records the commit, toolchain, z3 SHA-256, build time and the test
  executables. A complete build matching the pins is left alone; `--force`
  rebuilds.

**Executable digest correction (2026-10-16, #202).** Each listed test
executable now records its SHA-256 at build time, in addition to the existing
runtime-artifact hashes. Completeness checks read every executable and require
the recorded bytes; missing files, malformed or missing digests, empty names,
duplicate names and duplicate executable paths are incomplete. This closes
the previous existence-only test check. It does not establish that files
cannot change after the check or replace the exclusive build lock.

Schema 1 remains readable. Older entries deserialize with an empty digest
and fail completeness instead of inheriting trust from their present bytes.
A runner refuses an incomplete suite with `SAIL3040`. Before a non-engine
source rebuild, the builder removes both fixed release-output trees under the
selected checkout: `source/target/release` (Vargo's Cargo outputs and runtime
copy sources) and `source/target-verus/release` (the separate Cargo build
directory and assembled runtime). This also clears Cargo freshness records,
so `--keep-intermediates`, `--force` or legacy-manifest migration cannot establish
new digests merely by hashing previously cached executable bytes. Complete
matching caches still return without resetting either tree. Engine-only build
and release-runtime validation retain their existing behavior.
The nested build environment also removes `CARGO_BUILD_BUILD_DIR`, alongside
the existing Cargo target overrides, so callers cannot redirect the freshness
state outside these fixed trees.

The reset uses fixed checkout-relative paths, never paths supplied by an old
manifest. Missing output directories are allowed only under unredirected
existing parents; non-directory, symlink or redirected output trees and reset
errors refuse the rebuild. Source files remain in place. Digests are recorded
after the fresh compilation, not inferred from an old cache. Do not manually
add hashes to an old manifest to qualify an old build. The exclusive build lock
still governs cooperating builders and runners; this correction does not claim
to prevent arbitrary external mutation during or after validation.

**The runner.** `sail-conformance rust-verify-test` lists every test
(`--list --format terse`, plus `--ignored` for the ignored ones) and runs
each one alone, as `<binary> --exact <test> --nocapture --test-threads 1`
in the `rust_verify_test` package directory, with the environment `vargo
test` gives the suite (`VERUS_IN_VARGO`, `RUSTC_BOOTSTRAP`,
`RUST_MIN_STACK`), Verus's toolchain, and its library directory on the
dynamic-library path (`sail_verus::rvt`).
- **One verification thread by default** (until 2026-10-13; see the last
  section: Verus's default threads since ADR 0042). Both sides get
  `VERUS_EXTRA_ARGS="--num-threads 1"` (the harness appends it to Verus's
  arguments), so errors come out in a stable order (VI-0007). Like `-Z
  write-long-types-to-disk=no` for corpus units (ADR 0006), this removes
  variation at the source, and both sides run with identical arguments.
  The cost is the three tests above, which fail on both sides. A
  difference is then far less likely to be noise, which matters more for
  a conformance check than three expected-outcome assertions (conformance
  compares sail with plain Verus, not with the tests' expectations).
  `--verus-threads 0` runs Verus's default instead, and should be run too
  before a release: it covers those three inputs fully, and its error-order
  variation is classified as unstable.
- **Two sides per test.** Plain (`VERUS_Z3_PATH` = the pinned z3) and sail
  (`VERUS_Z3_PATH` = `sail-z3`, `SAIL_Z3_PATH` = the pinned z3, and
  `SAIL_DAEMON_SOCKET` when the harness has one). Both sides of a test run
  back to back in one worker, rather than as two whole-suite passes, so
  load affects them alike and they never share a test's input directory
  concurrently. Ignored tests are listed with outcome `ignored` and not
  run.
- **What must be equal:** libtest's outcome (`ok`, `FAILED`, `ignored`),
  the exit code, stderr (every diagnostic Verus reported, as the harness
  renders it, and any panic message; since ADR 0042 its complete messages
  as a multiset and the rest byte for byte), and stdout (libtest's
  report). The only text blanked is the panic thread id, libtest's
  timing, and the six-character tempfile name in the two cargo-new tests'
  known missing-manifest panic (the complete message and path suffix are
  retained). These are not Verus diagnostics.
- **Flakiness is classified, never hidden** (ADR 0009). On a difference the
  plain side runs again, up to `--confirm-runs` times (default 10: tests
  are cheap, and a 4-way variation escaped 5 confirming runs once). The test is
  `unstable` if the plain runs disagree among themselves and sail matches a complete observed plain run after the documented
  normalization. An unobserved message or a combination of lines from
  different plain runs remains `different`. Otherwise it is
  `different`. Unstable tests are listed in the report and summary.
- **Reproductions.** For a `different` test the runner saves every run's
  stdout and stderr under `<out>/tests/<test>/`, reruns the test plainly
  with `VERUS_KEEP_TEST_DIR=1`, copies the materialized input to
  `input/`, and writes `reproduce.txt` with Verus's own rerun line and the
  exact plain and sail commands.
- **Report.** `report.json` (schema 1) with machine details and per-test
  verdicts and timings. Exit 0 if no test is `different`, 1 otherwise, 2
  on infrastructure errors (a test that cannot be run or exceeds
  `SAIL_UNIT_TIMEOUT`).

**Where it runs.** `ci/run.py deep-rvt [cache] [ARGS...]` builds (or
reuses) the source build, then runs the suite pass-through; with `cache`
it then runs it twice more with a fresh cache daemon (fill, warm). It is
local-only, refused when `CI=true` (ADR 0013), and runs through
`ci/local.py` in the CI image or on the host. `ci/run.py
build-verus-source` builds only. The CI image is unchanged: the build
installs `rustc-dev` and `llvm-tools` with rustup when it runs, and running
the tests needs only the `rustc` component the image already has.

**Original Singular deferral (superseded by ADR 0021).** Singular was not built
in this initial deep-suite change. Verus's `singular` feature is a plain Cargo
feature (no build dependencies), so `vargo build --features singular`
would work. Using it for the corpus's Singular entries
(`examples/integer_ring/*`, `verified-memory-allocator`) would also need:
- the Singular binary at run time (`VERUS_SINGULAR_PATH`): Ubuntu's
  `singular` package in the image or installed at run time, and a
  separate install on the macOS host;
- a second source build (another 12 to 18 minutes and about 500 MiB);
- the corpus harness pointed at a source build's `verus` launcher instead
  of the release's, which `Installed` does not support yet.

ADR 0021 adds the optional tool image, isolated feature build and explicit
source-build selection. The required CI gates continue to use the binary release.

## Consequences

- The deep tier gains Verus's whole feature-coverage suite, with
  diagnostics compared byte for byte.
- The first `deep-rvt` builds Verus: 12 minutes on the development
  machine (macOS arm64, 4 jobs, load average 30 to 50 from other work) and
  18 minutes in the CI image under amd64 emulation on the same machine.
  Later runs reuse the build.
- The `cargo::` tests dominate the run time (about 25 of 32 minutes on
  the host), and two of them fail plainly in a source build; both are
  upstream behaviour, recorded here rather than worked around.
- Expect a handful of `unstable` tests per full run (random temporary
  paths, JSON order, timing notes); each is listed with its runs saved, and
  a growing count is a signal to look at.
- A Verus pin change needs a new source build (`<cache>/verus-src-build`
  is keyed by commit); old builds can be deleted by hand.

## Historical results (superseded for acceptance)

Verus `0.2026.10.04.426d8b0`, Z3 4.16.0, 2026-10-09. Development machine
(macOS arm64, 8 cores, shared: load average 20 to 50 throughout), 4 tests
at a time. These historical runs used the broad varying-line classifier.
They do not establish acceptance of the strict comparator or corrected cache;
the complete results below supersede them.

| Run | Tests | Same | Unstable | Different | Wall |
|---|---|---|---|---|---|
| Host, full, Verus's default threads, 2 confirming runs | 4,695 (58 ignored) | 4,682 | 4 | 9, all plain variation (below) | 51 min |
| Host, full, `ci/run.py deep-rvt` (one thread, 5 confirming runs) | 4,695 (58 ignored) | 4,687 | 8 | 0 | 32 min |
| CI image (`ci/local.py deep-rvt --every 20`, amd64 emulation) | 235 (4 ignored) | 234 | 1 | 0 | 4 min |
| Host, `deep-rvt cache --every 5`: pass-through | 939 (10 ignored) | 937 | 2 | 0 | 5 min |
| same, cache daemon fill | 939 | 937 | 2 | 0 | 4 min |
| same, cache daemon warm (50,948 cache entries) | 939 | 937 | 2 | 0 | 3 min |

- **The 9 first-run differences.** Two were the `cargo::cargo_new_*`
  temporary paths, before the by-line unstable rule existed. The other 7
  were error order (VI-0007) and `func-details` order (VI-0008): with up
  to 30 confirming runs 4 matched a plain run, and for the other 3, 20
  plain runs each produced sail's exact stderr 5 to 9 times.
- **One earlier cache-fill difference**, in a run with 5 confirming runs,
  was `output_json::test_json_proof_note_on_assume_and_req_with_no_cheating`:
  sail's output was one of the 4 plain variants (9 of 40 plain runs). The
  runs in the table above used 10 confirming runs.
- **Unstable tests** in the one-thread full run: `cargo::cargo_new_builds`
  and `cargo::cargo_new_verifies` (temporary paths), three `output_json`
  tests (VI-0008), and `bitvector::div_mod_signed_properties`,
  `core_special_setup::test_is_core` and
  `examples::examples_cuckoo_hash_table_cuckoo` (timing notes).
- **Plain outcomes** (one thread): 4,632 ok and 5 FAILED, the same on both
  sides: the two `cargo_new_*` tests and the three tests that need two
  threads' errors (above).

## Strict comparison correction (2026-10-09)

The original varying-line rule could accept an arbitrary new diagnostic
on a line where plain output varied. It is removed before merge. The
regressions reject both an unseen message and a hybrid of two plain outputs.
The historical results above used that broader classifier; the strict
rerun results below supersede them for acceptance.

The same `--no-report-long-running` flag is supplied to both sides, as in
ADR 0006. It suppresses timing-triggered Verus progress and completion notices
at their source; no Verus diagnostics are removed by the comparator.

## Exclusive build ownership

A targeted normal-thread run overlapped the full suite during takeover testing.
Both suites called `clear_inputs` on the same materialized input directory,
causing missing-file panics in the other suite. Those results were discarded.
The runner and source builder now hold the same exclusive OS file lock for
the entire operation (including cleanup). A second operation fails with
`SAIL3043` before touching the shared directory; process exit releases the lock.
No dependency or unsafe code is needed. Normal-thread coverage runs separately.

## Effective progress option supplied once

`examples::examples_assert_by_compute` already adds `--no-report-long-running`
from its example header. Adding it through `VERUS_EXTRA_ARGS` a second time
caused Verus to reject the invocation before verification. This extra plain
and Sail test failure is a runner defect, not an upstream proof failure.
The runner checks that known example's actual header and omits its redundant
extra flag, preserving the thread selection and the same effective options
on both sides. Source files and diagnostics remain unchanged.

The original fork VI-0012 progress-order regression also supplies this option
directly. On combined runtime `8a373f81`, the full suite rejected the runner's
duplicate before verification ([#203](https://github.com/Chelis-Lang/sail/issues/203)).
The extension omits only the redundant runner default for that exact binary,
case and whole source SHA-256; changed, missing and unrelated sources retain
injection. It never deduplicates arbitrary arguments or drops explicit thread
overrides. The original regression and all its assertions remain unchanged.
Run execution and exported reproduction commands share the exact effective
`VERUS_EXTRA_ARGS`, including the empty value for a source-supplied default.
The original strict failure remains indexed; the original regression and
BASIC and the complete corrected suite now pass on private `af339f8a`
(4,709 Same, 58 ignored, every nonignored plain test passed). The main-based
join and broader runtime gates remain pending in the
[validation record](../validation/rvt-progress-option.md).


Historical full runs before the `examples_assert_by_compute` correction retain
their raw reports. That example's failed invocation was not accepted as
coverage: a separate corrected example test in all three modes supplied its
evidence without repeating unaffected cases. This historical scope does not
waive a fresh complete fork-suite run for the VI-0012 correction above.

The corrected example was run in an isolated clone of the immutable source
build (its materialized inputs and OS lock are separate). Pass-through,
cache-fill and cache-warm each reported one `ok`, one `same`, zero differences
and zero infrastructure errors. Its original failed invocation is excluded
from source coverage; the raw full-suite count is not rewritten.

## Complete corrected acceptance (2026-10-09)

After the strict comparator, exclusive OS lock, duplicate-option correction
and solver-diagnostic publication fix (ADR 0022), the entire suite was run
in all three modes. Each unstable result matches one complete observed plain
output; no unseen or hybrid diagnostic is accepted.

| Mode | Cases | Same | Unstable | Different | Infrastructure errors | Wall seconds |
|---|---:|---:|---:|---:|---:|---:|
| Pass-through | 4,695 | 4,691 | 4 | 0 | 0 | 3,536 |
| Cache fill | 4,695 | 4,691 | 4 | 0 | 0 | 3,293 |
| Cache warm | 4,695 | 4,692 | 3 | 0 | 0 | 4,433 |

Every mode retains 58 ignored cases and the same five plain failures: the two
source-build `cargo_new_*` cases and the three tests requiring multi-module
error reporting described above. There are 4,632 plain `ok` cases. The corrected
example invocation is included in these full runs and passes. The earlier
warm disagreements from suppressed Z3 warnings were genuine cache defects;
these full corrected results supersede them, without removing a diagnostic.

Separate normal-thread coverage matched 13 selected cases in each mode,
including the three module-error tests. All 13 plain cases passed. This
supplies the coverage unavailable under the full suite's one-thread setting.
Concurrent development load makes these wall times correctness evidence,
not reference performance measurements. Long suites remain local-only.

## Verus's default threads again (ADR 0042, 2026-10-13)

With diagnostics compared as a multiset of complete messages (ADR 0042),
the error order that one thread was chosen to fix (VI-0007) is no longer a
difference, so the runner now passes no `--num-threads` by default
(`--verus-threads 0`). `--verus-threads 1` still selects one thread.

The change was made only because the full suite showed it loses nothing.
Pass-through, `a1f3874`, macOS arm64 host under load from other lanes, 4
tests at a time, 10 confirming runs:

| Threads | Cases | Same | Unstable | Different | Plain FAILED |
|---|---:|---:|---:|---:|---:|
| Verus's default | 4,695 (58 ignored) | 4,691 | 3 | 1 | 2 |
| One (acceptance above) | 4,695 (58 ignored) | 4,691 | 4 | 0 | 5 |

- **No module-order variation is left.** The first default-thread run
  (above) had 11 tests whose plain runs disagreed with each other, mostly on
  error order; this run has no `unstable` or `different` test outside
  `output_json`.
- **The three multi-module tests pass** on both sides and are `same`, so
  their second module's error is compared too. Plain failures are only the
  two source-build `cargo_new_*` cases.
- **All four non-`same` results are `output_json` tests (VI-0008),** whose
  `func-details` hash order does not depend on threads. The one `different`
  had a plain order the 10 confirming runs did not produce. With 30
  confirming runs, three rounds at each thread count of the nine
  `output_json` tests gave 4 to 5 `unstable` with one thread and 3 to 4 with
  Verus's default, and no `different`.
- The 68 module-related tests (`modules::`, `traits_modules::` and the three
  above) were `same` in three rounds at each thread count.

Raw logs: `~/sail-raw-evidence/l20/rvt-full-t0.log` (sha256 `d9048101…`)
on the lead's machine. The cache fill and warm modes have not been rerun
with Verus's default threads.


## Fork runtime and retained stock control (2026-10-16, #124)

The default deep arm runs the pinned fork with and without `sail-z3`, with
exact stderr order and passing nonignored libtests. Identical failed tests
cannot qualify the fork. Observed fork variation is a determinism defect,
not a stock-unstability exemption. `build-verus-source --fork` builds the
full suite in a distinct variant whose identity binds the fork commit,
source lock and generated toolchain-manifest behavior. The installed engine
runtime is untouched.

A separate `--baseline stock` arm preserves the original stock-with-and-without-
shim control, ADR 0042's complete-message comparison and ADR 0009's
complete-observed-stock-run rule. It does not normalize JSON or accept
combinations from separate stock runs. Mandatory stock-versus-fork equivalence
continues in the corpus fast, standard and deep gates; these source-suite
arms make no cross-runtime equivalence claim.

The attempted new cross-runtime source-test arm was rejected after identical
stock test programs reported different input paths when relocated beside the
fork runtime. The [deep-tier record](../validation/deep-tier.md) indexes that
failure; no comparator exemption was added.

`deep-rvt cache` also runs fill and warm exact-fork rounds. Each arm records
the build and comparison policy, and holds its source-build lock through
execution and reporting. The [guide](../deep-verus-tests.md) gives commands
and limits. Historical stock-only acceptance above remains scoped to those
earlier sources and does not qualify the new fork gate.
