# Kani run modes

Status: **passed** on 2026-11-28. Every corpus harness is admitted and
conformant with direct stock Kani run twice: the fast tier, `x86_64` with
`--all-features` included, three rounds, and the standard tier's
`s2n-quic-core` 40 of 40 and Firecracker 41 of 41.

Decision: [ADR 0184](../decisions/0184-kani-run-modes.md). Corpus:
`corpus/kani-corpus.toml`. Fixture: `corpus/kani/run-modes`.

## Environment

| | |
|---|---|
| Host | EC2 r7i.8xlarge (32 vCPU, 247 GiB), us-east-2, Ubuntu 24.04.5 LTS, kernel `7.0.0-1018-aws`, native, lane `kani-modes`, 2026-11-28 |
| Source | `feat/kani-run-modes` on `main` at `ac75f57e` (PR #827 merged) |
| Sail runtime | the fork bundle `sail-kani-0.68.0-1` (`engine/kani/fork-bundle-linux.json`), installed by `sail engine install --backend kani` |
| Oracle | stock Kani 0.68.0, CBMC 6.11.0, from `ci/kani-fetch.py --bundle-pin engine/kani/bundle-linux.json`; its stage is checked file by file against that pin and links to Sail's Rust payload |
| Extra host package | libseccomp 2.6.0 from the release tarball (sha256 `83b60852…784dc`, as S2), for Firecracker |

## Run modes on the fixture

`corpus/kani/run-modes` has one harness per mode. Its `Cargo.toml` enables
`stubbing`, `function-contracts` and `loop-contracts` under
`[package.metadata.kani.unstable]`; no option is passed. Kani's own results
(the fork bundle; stock agrees on every one, see the fast tier):

| Harness | Kani verdict | Failed categories | Sail outcome | Recorded qualifiers |
|---|---|---|---|---|
| `solver_kissat` | SUCCESSFUL | | `bounded_success` | solver `kissat` 4.0.1, `bin/kissat` sha256 |
| `solver_minisat` | SUCCESSFUL | | `bounded_success` | solver `minisat` |
| `solver_cadical` | SUCCESSFUL | | `bounded_success` | solver `cadical`, source `annotation` |
| `cover_statuses` | SUCCESSFUL | | `bounded_success` | `cover`; covers satisfied, satisfied, unsatisfiable, unreachable |
| `cover_with_failure` | FAILED | assertion | `counterexample` | `cover`; one satisfied |
| `stubbed_clock` | SUCCESSFUL | | `bounded_success` | `stubbing`; stub `now => fixed_clock` |
| `gcd_contract` | SUCCESSFUL | | `bounded_success` | `proof_for_contract` target `gcd`; unwind 15 (annotation) |
| `gcd_assumed` | SUCCESSFUL | | `bounded_success` | `stubbing`; assumed contract `gcd` |
| `loop_invariant_only` | SUCCESSFUL | | `bounded_success` | `loop_contracts`; loop invariant, termination unchecked |
| `loop_with_decreases` | SUCCESSFUL | | `bounded_success` | the same |
| `loop_wrong_decreases` | SUCCESSFUL | | `bounded_success` | the same (see below) |
| `panics_as_expected` | SUCCESSFUL (encountered one or more panics as expected) | assertion | `bounded_success` | `expected_panic` |
| `overflow_is_a_panic` | SUCCESSFUL (encountered one or more panics as expected) | assertion (overflow) | `bounded_success` | `expected_panic` |
| `panic_expected_but_absent` | FAILED (encountered no panics, but at least one was expected) | none | `expected_panic_missing` | `expected_panic` |
| `unexpected_failure_kind` | FAILED (encountered failures other than panics, which were unexpected) | safety_check | `counterexample` | `expected_panic` |
| `mixed_assertion_and_dereference` | FAILED | assertion, safety_check | `counterexample` | |
| `mixed_assertion_and_unwind` | FAILED | assertion, unwind | `counterexample` | unwind 3 (annotation) |
| `unwind_attribute_too_small` | FAILED | unwind | `bound_insufficient` | unwind 2 (annotation) |

The batch run of all 18 (`-j`, terse output) decodes to the same outcomes.
Kani's records for each harness are kept in `corpus/kani/run-modes/recorded/`
and the decoder's unit tests read them, together with mutations that must
refuse: a should_panic reason that contradicts the export, a missing reason,
`should_panic` cleared, an unadmitted solver, an unknown harness kind, a
cover status on an ordinary check and an ordinary status on a cover.

Kani's limits have their own fixture, `corpus/kani/limitations`, recorded
with stock Kani 0.68.0 on 2026-11-30 and read by the decoder's unit tests.
It is not in the conformance corpus.

| Harness | Kani verdict | Failed categories | Sail outcome |
|---|---|---|---|
| `reaches_clock` | FAILED | unsupported_construct (`clock_gettime`) | `unsupported` |
| `expected_panic_and_clock` | FAILED (encountered failures other than panics, which were unexpected) | assertion (the expected panic), unsupported_construct | `unsupported` |
| `missing_definition` (`-Z c-ffi`) | FAILED | assertion (``Function `no_definition_anywhere` with missing definition is unreachable``) | `unsupported` |
| `clock_and_real_failure` | FAILED | assertion, unsupported_construct | `counterexample` |

**Kani does not check loop termination.** `loop_wrong_decreases` declares
`#[kani::loop_decreases(x)]` on a loop whose `x` climbs to 100 and stays there,
so the loop never ends. Kani 0.68.0 reports it SUCCESSFUL with 55 checks and
no decreases check in the export, and the same holds for
`loop_with_decreases`. Sail therefore records `termination_unchecked` for
every loop-contract harness, with or without a decreases clause.

## Pass-through

`sail verify --backend kani` passes Cargo selection (`-p`, `--features`,
`--all-features`, `--no-default-features`, `--workspace`), `-Z` for five
unstable features, `--solver` and `--harness-timeout` to the driver after
`--unwind` and before `--manifest-path`, in the order given; anything else
refuses with `SAIL6330`. The conformance runner builds both argvs itself
from each project's `ci_args` and compares the driver argv Sail recorded
with the direct one, so every compared harness below is also an argv check.

## Fast tier, three rounds

`ci/run.py conformance kani fast` (`SAIL_KANI_JOBS=8`, default three rounds):
each harness runs stock Kani twice and Sail once per round.

| Project | Harnesses | Verdicts (all rounds) | Sail claims | Checks compared | CI args (both arms) |
|---|---|---|---|---|---|
| arrayvec-pilot | 9 | Same 27 | bound-insufficient 3, bounded-success 18, counterexample 6 | 5451 | none |
| lading_throttle | 17 | Same 51 | bounded-success 51 | 12075 | `--solver cadical` |
| run-modes | 18 | Same 54 | bound-insufficient 3, bounded-success 36, counterexample 12, expected-panic-missing 3 | 1092 | none |
| x86_64 | 34 | Same 102 | bounded-success 102 | 18069 | `--all-features` |

234 of 234 harness rounds `same`, no unwitnessed named field; 15 min 3 s
wall clock. Rejudged with the final comparison from the kept records
(`sail-conformance kani rejudge`): unchanged.

## Standard tier

One round, two direct runs and Sail per harness, `--timeout-ms 3600000`.

| Project | Harnesses | Verdicts | Sail claims | Checks compared | CI args (both arms) | Run |
|---|---|---|---|---|---|---|
| s2n-codec | 66 | Same 66 | bounded-success 66 | 25295 | none | standard 3, rejudged |
| s2n-quic-core | 40 | Same 40 | bounded-success 40 | 28709 | none | core 1, live, 37 min |
| s2n-quic-platform | 6 | Same 6 | bounded-success 6 | 7700 | none | platform 1, rejudged |
| firecracker | 41 | Same 41 | bounded-success 41 | 115660 | `-Z unstable-options -Z stubbing -Z function-contracts -Z restrict-vtable --harness-timeout 40m --workspace` | six `--filter` groups, live |

`s2n-quic-core` also came out 40 of 40 when standard 3's records were
rejudged with the final comparison. Firecracker ran as six concurrent
`--filter` groups with their own caches (`-j4` each); the
`devices::virtio::queue` group took 1 h 5 min and peaked at 25.2 GiB
(`verify_checked_new`), as in S2. Its 9 stubbing harnesses, the
`should_panic` harness and `gcd_contract_harness` are among the 41.

## What the comparison maps

Stock against the fork, after the run modes landed, every harness of the
first fast run differed, and only in four ways, which ADR 0184 now maps:

- the stage path, absolute and, in check locations, relative to the package;
- Cargo's build-directory hash for the harness crate;
- check order: the fork writes the symbol table sorted by name, so CBMC
  lists properties in another order. For `p5_retain_filters` the 360 checks
  are equal as a multiset once the position-assigned `id` is set aside, and
  so are the printed `Check N:` blocks and the summary's failed-check list;
- ADR 0187's vtable-size description.

The standard tier added a fifth: CBMC sometimes takes one solver round more
or less to decide the same properties in the fork's order (4 of the 106 s2n-codec and s2n-quic-core
harnesses in standard run 3, for example `crypto::tls::tests::parse_hello_test`: one extra
`SATISFIABLE` round, then the same `UNSATISFIABLE` result and identical
checks). Those lines are compared apart from the rest.

Two build-output rules also apply between Sail and direct runs. Sail's kept
target (ADR 0186) lets Cargo skip crates a fresh direct build compiles, so
Sail may omit compiler diagnostics and `Compiling` lines (never add or
change one). Cargo's parallel jobs print diagnostics in job order, which two
direct `s2n-codec` runs were seen to differ on, so they are compared as a
multiset.

## For integrity supervision (ADR 0182)

- The decoder alone still admits a well-formed false success. A
  `should_panic` harness is a success whenever every failed check is an
  assertion and the summary says "panics as expected", so a CBMC stand-in
  that prints such a record would pass the decoder. Tool authentication is
  what keeps it out today.
- A harness whose every check is a cover, all `Unreachable`, refuses rather
  than succeeds; one that is cover-only with any satisfied or unsatisfiable
  cover is a success with no assertion checked. That is Kani's own semantics.
- `sail-conformance kani fault` cannot start on `main` since the fork
  bundle became the runtime: it copies Sail's runtime from the pre-fork name
  `kani/original-0.68.0-linux-x86_64` (and its stage from
  `kani/stage-0.68.0-linux-x86_64`), which `sail engine install` no longer
  creates. `ci/run.py conformance kani fast` therefore ends with
  `error[SAIL6321]: cp -a …/kani/original-0.68.0-linux-x86_64 failed` after
  the run passes. Its direct side now copies the stock oracle stage. The
  fault arm was not changed here.

## Limits

- Kani's default unwind applies wherever the corpus sets no
  `default_unwind`; only arrayvec (6) and lading (12) set one, as before.
- Secondary Kani pins and the `ci/local.py` container path were not run.
- Generated harnesses (`autoharness`), concrete playback and every Kani
  option not listed above remain refused.

## Evidence

`~/.sail-perf/evidence/2026-11-28-kani-run-modes.tar.gz` (not in the
repository), 91809994 bytes, sha256
`5a2dafa1c3e753849b10910838ed5ead0e63fc05a2391df532b089108600889d`: the
reports, rejudged reports, per-harness `records.json` (both direct runs and
Sail, full stdout, stderr and export) and run logs of fast 5, standard 3,
core 1, platform 1 and the Firecracker groups. Host time about 3 h 50 min.

## Attempts

- 2026-11-28, fast 1 (fork against stock, before the mappings): every
  harness `different`, from stage paths, build hash, check order, Sail's kept
  target in the argv and `PATH` (`/bin` deduplicated by Sail, not by the
  runner). Fixed in the runner and comparison.
- 2026-11-28, fast 3: 177 of 234 harness rounds `same`; `different` were
  53 run-modes rounds and one arrayvec round (Sail's warm kept target omitting
  build output) and three arrayvec `f2_drain_any_range_never_panics` rounds
  (summary failed-check order). Fixed by the build-output rule and by mapping
  that list's order too.
- 2026-11-28, fast 2: the release build failed (`failed to write …rmeta`)
  while an earlier run was still building; rerun as fast 3.
- 2026-11-28, standard 1: stopped during discovery to pick up the summary
  order fix.
- 2026-11-28, standard 2 (stopped after 69 harnesses): every `s2n-codec`
  harness `different`, from the stage path written relative to the package
  and the order of compiler diagnostics between two direct runs. Fixed.
- 2026-11-28, standard 3 (stopped at Firecracker to take the final code):
  s2n-codec 66 of 66 `same`; six s2n-quic-core and s2n-quic-platform
  harnesses `different`, from CBMC solver rounds in the fork's order (one
  external Kissat round among them). Mapped as `fork:solver rounds`;
  rejudged all `same`.
- 2026-11-28, Firecracker 1 and 2: `different` from the build hash in the
  export's `project.output_dir`, then `unstable` between the two direct
  runs only on Cargo's `Finished … in 1m 22s` time, which the comparison
  read as text from one minute on. Both fixed; the serialized runs were
  stopped for the six-group rerun.
- 2026-11-28, platform 1: `address_inverse_pair_test` `unstable` on the
  same minute-format time; rejudged 6 of 6 `same`.
- 2026-11-28, fast 5: 234 of 234 `same`. `ci/run.py conformance kani fast`
  then failed in the fault arm (`error[SAIL6321]: cp -a …`), see above.
