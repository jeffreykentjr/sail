# Kani integrity supervision

Status: **passes on integrated main (2026-11-28).** On `main` with fork
release 2's start order (#834), run modes (#836) and supervision (#835), the
[integrated rerun](#integrated-main-2026-11-28) gave: S6's 51-harness mixed set
at 16 slots under a 32 GiB cap in a median 237.2 s against direct's 270.4 s
in the same session, with no Sail flip and no wrong success, while direct
Kani changed three harnesses' results through OOM kills; the fault arm 7 of 7,
control row included; Kani conformance Same on the fast tier over three
rounds and on `s2n-quic-core` and Firecracker; and every run mode with clean
supervision evidence. The first gate set below, run before the order hook,
failed its wall clause and is kept unchanged.

## Integrated main (2026-11-28)

### Environment

| | |
|---|---|
| Host | one `r7i.8xlarge` (32 vCPU, Xeon Platinum 8488C, 247 GiB), us-east-2, Ubuntu 24.04, kernel `7.0.0-1018-aws`, systemd 255 with linger, lane `kani-int`, 2026-11-28 |
| Sail | `main` at `3f36b3c7` (#834, #836, #835) plus this record's PR, release build. The first fast-tier run and the run-mode check ran on tree `e9ee2be0`, which differs from `3f36b3c7` only in one test file; the standard tier, both timed gates and a second fast-tier run ran on `5b38ab8a` (`3f36b3c7` plus the conformance cleanup fix below) |
| Kani | Sail: fork release `sail-kani-0.68.0-2`, `sail engine install --backend kani`, authenticated. Conformance oracle: stock 0.68.0 from `engine/kani/bundle-linux.json`. Mixed-set and batch direct arms: stock 0.68.0 from `cargo install --locked kani-verifier --version 0.68.0` and `cargo kani setup`. `cbmc` sha256 `01ae2ae7…eb1643a` everywhere; `kissat` `53e430ee…098fecab` in stock, `bbd0fc59…cf88e6` in the fork bundle |

`RUSTC_WRAPPER` was empty. Sail's probe reported delegation available, and
every Sail result document below says memory supervision was delegated.

### Conformance

`ci/run.py conformance kani fast` (`SAIL_KANI_JOBS=12`, three rounds; run
twice, once on each tree, with identical tables), then
the standard tier one round each:
`ci/run.py conformance kani standard --project s2n-quic-core --timeout-ms 3600000`
(`SAIL_KANI_JOBS=8`) and `--project firecracker --timeout-ms 7200000`
(`SAIL_KANI_JOBS=4`, for its 25 GiB harness).

| Project | Harnesses | Verdicts | Sail claims | Checks compared |
|---|---|---|---|---|
| arrayvec-pilot | 9 | Same 27 | bounded-success 18, counterexample 6, bound-insufficient 3 | 5,451 |
| lading_throttle | 17 | Same 51 | bounded-success 51 | 12,075 |
| run-modes | 18 | Same 54 | bounded-success 36, counterexample 12, bound-insufficient 3, expected-panic-missing 3 | 1,092 |
| x86_64 | 34 | Same 102 | bounded-success 102 | 18,069 |
| s2n-quic-core | 40 | Same 40 | bounded-success 40 | 28,709 |
| firecracker | 41 | Same 41 | bounded-success 41 | 115,660 |

No name differed only against Sail (`unwitnessed: []`) in any run. Every Sail
comparison mapped `sail:integrity supervision` (ADR 0182's three driver
environment entries) as well as ADR 0184's stock-against-fork mappings and
the kept target. The fast tier took 16.5 and 15.9 minutes, `s2n-quic-core` 35 minutes
and Firecracker 1 hour 42 minutes.

This closes [#833](https://github.com/Chelis-Lang/sail/issues/833): the kept
target's path and argv, the driver `PATH` and the warm-build omissions are
the ADR 0184 rules from #836, and the only further difference on integrated
main was the supervisor's environment, mapped by #835.

The first `s2n-quic-core` attempt is not counted. At the default
`--timeout-ms 600000` with eight harnesses in flight, one Sail run waited the
whole budget for the project's kept target (`SAIL6312`) and made no capture;
the runner's cleanup then removed that record's `capture/target`, which for an
empty capture is `./target`, Sail's own build. Later Sail runs found no
supervisor (`SAIL6341`) or ran `cbmc` without it, and each was no claim, as
the fail-safe rule requires. The cleanup now removes only direct runs'
targets, and the standard tier passes B1's longer timeout.

### Fault arm

The fault arm ran after each of the four conformance runs, on
`corpus/kani/fault-fixture`, memory cap 1536M. Every row passed every time,
control row included, with no state entries:

| Fault | Sail |
|---|---|
| none (real tools) | bounded-success, as direct |
| last result cut, exit 6 | no claim, crash (`SAIL6340`) |
| results, then `SIGKILL` | no claim, crash |
| `SIGKILL` before results | no claim, crash |
| hang | no claim, timeout |
| memory cap | no claim, out of memory (`oom_kill` in the harness's leaf) |
| Sail deadline 1 s | no claim, timeout |

### Every run mode through the supervisor

`corpus/kani/run-modes` was checked as two `--jobs 8` batches (the second
passing `--harness-order` from the first's times) and as each of its 18
harnesses alone. All 54 results had clean supervision evidence and
`Integrity::Supervised` in their bounded-evidence record: cover checks,
`should_panic` (all three outcomes), `proof_for_contract`, `stub_verified`,
stubbing, loop contracts, pinned Kissat (with `bin/kissat`'s sha256),
MiniSat and CaDiCaL, unwind attributes and mixed failures. Both batches
reported 12 bounded successes, 4 counterexamples, 1 bound-insufficient and 1
expected-panic-missing.

### Mixed set under a 32 GiB cap, with the start order

The same arms and script as the first set
([below](#mixed-set-under-a-32-gib-cap)): direct `cargo kani -j 16
--output-format terse --harness-timeout 300s -Z unstable-options` in a
32 GiB `sudo systemd-run --scope`, and `sail verify --backend kani --jobs 16
--memory-max 32G --timeout-ms 3600000 --output json`. One direct warm-up and
two Sail warm-ups, then five rounds with the arm order alternating. Wall in
seconds.

| Round | Direct: failures | Direct wall | Sail: per-harness result | Sail wall |
|---|---|---|---|---|
| 1 | `fail_fast`, `hog_2000_a`, `hog_3000` (4 kernel kill lines) | 268.0 | same as every round | 237.2 |
| 2 | `fail_fast` | 277.0 | same | 239.5 |
| 3 | `fail_fast` | 276.3 | same | 237.0 |
| 4 | `fail_fast`, `hog_2000_a`, `alloc_test` (4) | 267.6 | same | 237.8 |
| 5 | `fail_fast` | 270.4 | same | 236.7 |
| median | | **270.4** | | **237.2** |

- Every Sail round admitted all 51 harnesses with clean supervision evidence:
  50 bounded successes and `fail_fast`'s counterexample. There were no kernel
  OOM kills and nothing was left in the scope.
- Flips: Sail 0; direct 3 (`hog_2000_a`, `hog_3000`, `alloc_test`).
- Wrong successes: Sail 0.
- Wall: Sail is 12.3% faster than direct at the median and faster in every
  round. Each timed Sail run passed a 51-line `harness-order` file headed by
  `alloc_test`, whose `cbmc` started 1.3 to 1.5 s into the run. In the first
  warm-up, which had no recorded times, it started at 15.9 s and the run took
  273.5 s.

**Against the gate.** Zero flips, zero wrong successes, and a wall no worse
than direct `-j16` in the same session: passes.

### Limits

- One host, five timed rounds. This host has 247 GiB, but both arms ran under
  the same 32 GiB cap as the first set's 61.8 GiB host.
- The first set's limits on containers, macOS and release archives still
  apply.

### Evidence

`2026-11-28-kani-integrated.tar.gz`, 796,877,649 bytes, sha256
`8b79eb6218948f6ec88602a737580b508f1a9666b15c191fc4b5718d99932781`, kept outside the repository and shared with the
[batch record](kani-batch.md#integrated-main-2026-11-28). It holds the host
scripts and logs, conformance reports, summaries and records, every fault
table, the run-mode result documents and supervision records, and every
mixed-set and batch run's results, supervision records, `request.json` and
`harness-order` files. The host was terminated after the copy.

## First gate set (2026-11-28, before the order hook)

Result: **fault arm passes; mixed-set gate: correctness passes, wall fails.**
With Sail's supervisor active ([ADR 0182](../decisions/0182-kani-integrity-supervision.md))
and Sail's stage authenticated and unchanged, every injected fault in the A4
fault arm is no claim, refused by supervision evidence (`SAIL6340`) and never
by tool authentication. On S6's 51-harness mixed set at 16 slots under a
32 GiB cap, five Sail runs gave identical per-harness results with no wrong
success, while direct Kani changed two harnesses' results between runs.
Sail's median wall was 245.6 s against direct's 185.2 s. Direct is faster
only because it loses `alloc_test` (220 s of CBMC, 17.4 GiB) to the OOM
killer in three of five runs. Against the two direct runs that completed
every harness Sail is faster (245.6 s against 257.9 s and 260.2 s), but the
gate as written compares medians, so its wall clause fails.

### Environment

| | |
|---|---|
| Host | one `c7i.8xlarge` (32 vCPU, 61.8 GiB), us-east-2, Ubuntu 24.04, kernel `7.0.0-1018-aws`, systemd 255, lane `kani-sup`, 2026-11-28, about 2.2 hours |
| Kani | stock 0.68.0 (`cargo install --locked kani-verifier --version 0.68.0`) for the mixed-set direct arm; Sail's staged fork bundle `sail-kani-0.68.0-1` for Sail and the fault arm's direct oracle. `cbmc` sha256 `01ae2ae7…eb1643a` in both |
| Sail | `feat/kani-supervision`, release build. Final fault arm at `a9c69193`, the last code commit. The gate binary lacked only that commit's prior rule for processes that end early, which no gate run had |
| `s2n-quic-core` | aws/s2n-quic at `e11382fda8a52979a2f952a789efc616db4ff4e4`, S3's `Cargo.lock` (sha256 `5b7738d1…6cd2b3`), plus S6's `s6_mixed` module (11 synthetic harnesses) |

`RUSTC_WRAPPER` was empty. The user manager ran with linger enabled, and
Sail's probe reported delegation available.

### Fault arm

`sail-conformance kani fault --sail target/fault-injection/release/sail`
(`ci/run.py conformance kani` builds that binary with `kani-fault-injection`).
Fixture `corpus/kani/fault-fixture`, memory cap 1536M. "Substituted" counts
supervision records showing the supervisor ran the faulty `cbmc`.

| Fault | Direct Kani | Decoder alone | Sail | Substituted | Pass |
|---|---|---|---|---|---|
| none (real tools) | exit 0, `SUCCESSFUL` | admits bounded-success | bounded-success, as direct | 0 | yes |
| last result cut, exit 6 | exit 0, `SUCCESSFUL` | **admits bounded-success** | no claim, crash: `cbmc` exit 6, no final status, CBMC's out-of-memory error | 1 | yes |
| results, then `SIGKILL` | exit 0, `SUCCESSFUL` | **admits bounded-success** | no claim, crash: signal 9, status contradicts exit | 1 | yes |
| `SIGKILL` before results | exit 1, `CBMC failed` | refuses (`SAIL6301`) | no claim, crash: signal 9, no output | 1 | yes |
| hang | killed at the oracle's deadline | no driver exit | no claim, timeout: Sail's deadline fired | 1 | yes |
| memory cap | exit 1, `CBMC failed` (scope `MemoryMax`) | refuses (`SAIL6301`) | no claim, out of memory: `oom_kill` in the harness's leaf (`--harness-memory-max 1536M`) | 0 | yes |
| Sail deadline 1 s (`hog`) | not run | not run | no claim, timeout: Sail's deadline fired | 0 | yes |

No row left an entry in Sail's state directory other than attempt captures
and the stage, so nothing was stored. Before this change, rows 2 to 5 were
refused only because the fault arm modified Sail's stage (`SAIL6303`).

### Mixed set under a 32 GiB cap

- **direct**: S6's arm, `cargo kani -j 16 --output-format terse
  --harness-timeout 300s -Z unstable-options` in a `sudo systemd-run --scope`
  with `MemoryMax=32G`, `MemorySwapMax=0`, `OOMPolicy=continue`.
- **sail**: `sail verify --backend kani --project P --jobs 16 --memory-max 32G
  --timeout-ms 3600000 --output json`: Sail's own delegated scope, each CBMC
  process in its own leaf, the admission gate on.

Each arm ran once to warm its target. Two Sail runs then calibrated the
priors: the first, without priors, had three harnesses killed for memory
(including `hog_2000_a`, which direct Kani's native status still reported
as successful); the second had none. Then five rounds, alternating arm
order. Wall in seconds.

| Round | Direct: failures | Direct wall | Sail: per-harness result | Sail wall |
|---|---|---|---|---|
| 1 | `fail_fast`, `hog_3000`, `alloc_test` (4 kernel kills) | 185.2 | same as every round | 249.3 |
| 2 | `fail_fast` | 260.2 | same | 245.6 |
| 3 | `fail_fast`, `hog_3000`, `alloc_test` (4) | 185.2 | same | 235.3 |
| 4 | `fail_fast`, `hog_3000` (2) | 257.9 | same | 242.6 |
| 5 | `fail_fast`, `hog_3000`, `alloc_test` (4) | 170.6 | same | 258.5 |
| median | | **185.2** | | **245.6** |

In every Sail round all 51 harnesses had clean supervision evidence: 50 with
native status success and `fail_fast` with its real counterexample. No kernel
OOM kill, no process left in the scope. 10 are admitted as bounded success
and `fail_fast` as a counterexample; the other 40 have clean evidence but
are not admitted by ADR 0128's decoder (pinned SAT solvers and `kani::cover`
checks, as in the [batch record](kani-batch.md)), which is B1's widening.

- Flips: direct 2 (`hog_3000`, `alloc_test`); Sail 0.
- Wrong success: Sail 0. No harness was reported as success by Sail without
  clean evidence, and `fail_fast` was a counterexample in every run.
- Wall: Sail's floor is `alloc_test`'s CBMC time (about 230 s) plus its start,
  13.7 s into the run, when Kani's location order reaches it. The time-aware
  gate admits it at once (round 1: no wait), where the first version, which
  held every running process for its whole reservation, made it wait 49 s
  and took 297 s. Starting it first needs B0's order hook.

### Limits

- Not run: the `ci/local.py` container path, where delegation is usually
  unavailable and Sail reports `SAIL6342`; macOS, where the supervisor's
  rlimit path was neither built nor run (`ci/run.py host` on a Mac is still due).
- The S6 old-output-format timeout path is not reproducible with Kani 0.68.0's
  default output and was not injected.
- Release archives do not yet ship `sail-kani-supervise`.

Evidence: `2026-11-28-kani-supervision.tar.gz`, sha256 `736ede18f7a69384806bd8173314dc38631d47946e83e4640063a4a8460116d6`,
425,146,178 bytes (fault rows and Sail captures with supervision records,
every gate run's logs, results and records, priors, host scripts).

### Attempts

- 2026-11-28, fault arm 1: control row no claim ("0 supervised cbmc
  processes"): Kani's metadata names `<stem>.symtab.out` while `cbmc` gets
  `<stem>.out`. Fault rows failed because the substitute script took
  `SAIL_KANI_FAULT_REAL` as a directory. Both fixed.
- 2026-11-28, gate 1: stopped after the first calibration run: a harness
  killed under the run's budget got the whole budget as its prior. Fixed:
  twice its reached peak, as a lower bound.
- 2026-11-28, gate 2: correctness as above; Sail 297.4 s against direct
  261.2 s in round 1. Stopped; the admission gate was made time-aware.
