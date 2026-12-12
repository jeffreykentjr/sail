# Kani batch executor: the S1 rule in product

Status: **the optimized supervision candidate passes (2026-11-29).**
All measured warm runs match stock Kani's verdicts. Sail's median is
+4.8% on `arrayvec` and −18.0% on `s2n-quic-core`, within the 5% limit
on both projects. The [previous integrated run](#integrated-main-2026-11-28)
failed on `arrayvec` (+6.5%).

## Reduced supervision overhead (2026-11-29)

The candidate at `3e8f2958` preserves the actual delegation check and
isolates CBMC output analysis from forwarding. A successful availability
probe is remembered for the same tool and session. A pidfd wakes the Linux
observer at process exit, and the worker parses small regular captures
from a bounded buffer.

The measurements use native EC2 `r7i.8xlarge` hosts in `us-east-2`, with
stock Kani 0.68.0 and the pinned Sail fork release 2. Each arm warmed its own
target once. Then three warm rounds alternated plain
`cargo kani -j8 --output-format terse` and Sail. The stock command ran
with its ordinary incremental setting.

| Candidate | Project | Stock median (range), s | Sail median (range), s | Result |
|---|---|---:|---:|---:|
| `3e8f2958` | `arrayvec` | 4.23 (4.22–4.24) | 4.35 (4.31–4.43) | +2.8%, passes |
| `748fa1b5` | `arrayvec` | 4.59 (4.55–4.82) | 4.81 (4.75–4.89) | +4.8%, passes |
| `748fa1b5` | `s2n-quic-core` | 294.16 (288.31–300.28) | 241.23 (240.24–241.46) | −18.0%, passes |

All `748fa1b5` pairs agreed on exits and verdicts across the nine
arrayvec and 40 s2n-quic-core harnesses, with zero Sail refusals. The
earlier `3e8f2958` arrayvec pairs also agreed. That candidate passed all ten native supervisor integration tests,
including the delegated memory control. Three fast-tier rounds matched
stock in all 234 comparisons, with two direct runs per harness. The
separate fault arm passed all seven cases. Native Mac `ci/run.py host`
passed 1,559 tests with 59 skipped using one nextest thread. The serial
run kept the original assertions after earlier concurrent runs had
timeouts.

Independent controls exercised the original tool's exit and byte-for-byte
output under parser allocation failure, stalled parsing and failed
delegation. The parser's reader and slice paths agreed on completed
evidence. One malformed duplicate field gave a one-column difference in
the auxiliary JSON error location with the same no-claim result.

| Attempt | Result |
|---|---|
| `cda3a59c`, initial threaded parser | Rejected after a parser failure truncated the forwarded stream |
| `824da5fb`, isolated parser | Rejected when the observer sometimes counted the parser as a leftover tool process |
| `b92d49cd`, parser deadline grace | Rejected when a stalled parser could outlive the enclosing timeout |
| `e156fdc1`, ordinary stock environment | `arrayvec` +10.0%, failed. `s2n-quic-core` 242.03 s vs 299.30 s, held as predecessor evidence |
| `20d0376d`, 8 MiB slice path | Diagnostic only. The critical `arrayvec` capture still used the reader path |
| `3e8f2958`, first s2n timing | Host expired before the full timing report was collected |
| `748fa1b5`, first pre-push retry | The native user manager stopped at SSH logout and interrupted image creation. Archive SHA-256 `912a22dd613a1cc211bd16f28766737a52af3240e951650bdea3d8869e1b41cd`. |

The final stock-default timing archive is
`2026-11-29-kani-c1a-batch-748fa1b5.tar.gz`, SHA-256
`278fae2868912dd9264bc913546265bad7c34466e2295fa6b5320e9a7d1174bb`.
It contains the source and binary identities, unedited timing and result
files, and the strict pair checks.

The ordinary stock-environment predecessor timings are archived as
`2026-11-29-kani-batch-stock-default-e156fdc1.tar.gz` (SHA-256
`6dd6fd97303ac465c16644ea3e5245a98e76ae19e0363d279894ade90ac3e23d`).
The original threaded-parser failure is archived at SHA-256
`acf839304b645754c8c1b5c32b6ebbab88b9f16d971dd8262329a86e0a905179`.
Independent supervision and parser-delta evidence archives have SHA-256
`66b7fc12d39bdb0a18904c3e89b72fe99db742c552ab98cfda8aa583678d6ca4`
and `c043d4050d32f1d35c71526954909cf991e92bd073087df5868dcbe3df9e0cb7`.
The serial Mac host archive for `3e8f2958` is
`2026-11-29-kani-supervision-3e8f2958-mac.tar.gz`, SHA-256
`696516cb00ce67d4a2b124ad3e47a9b3fb43672283cf9030734867bc02ae20c3`.

The native Linux pre-push on `748fa1b5` passed the workspace, pinned
solver (55 tests), all end-to-end phases and fast PR conformance gates.
Each Verus conformance arm reported 33 of 33 Same with zero unstable,
different or infrastructure results. Evidence is
`2026-11-29-kani-c1a-prepush-748fa1b5-retry.tar.gz`, SHA-256
`e6fb2d1895f54656c1ec8cb6f3c51926391f700d6ba449fdcf3b01e452784b66`.

## Integrated main (2026-11-28)

What changed since the release 2 rerun: run modes (#836, ADR 0184), so Sail
now admits `s2n-quic-core`'s Kissat, MiniSat and `kani::cover` harnesses as
bounded results, and integrity supervision (#835, ADR 0182), so every batch
runs its driver in a delegated user scope and every `cbmc` and
`goto-instrument` under `sail-kani-supervise`.

### Environment

| | |
|---|---|
| Host | one `r7i.8xlarge` (32 vCPU, Xeon Platinum 8488C, 247 GiB), us-east-2, Ubuntu 24.04, kernel `7.0.0-1018-aws`, lane `kani-int`, 2026-11-28; the same session as the [supervision record's](kani-supervision.md#integrated-main-2026-11-28) integrated runs |
| Direct | stock Kani 0.68.0 (`cargo install --locked kani-verifier --version 0.68.0`, `cargo kani setup`) in `~/.kani`: `cbmc` sha256 `01ae2ae7…eb1643a`, `kissat` `53e430ee…098fecab` |
| Sail | `main` at `3f36b3c7` plus the conformance cleanup fix (`5b38ab8a`), release build, fork release `sail-kani-0.68.0-2` (same `cbmc`; `kissat` `bbd0fc59…cf88e6`) |
| Projects | as before: `arrayvec` 0.7.8 pilot (`Chelis-Lang/sail` at `b22a60f7`, `spikes/kani-pilot/pilot`), and `s2n-quic-core` at `e11382fd` with S3's `Cargo.lock` |

The arms, warm-ups and alternation are the release 2 rerun's (the same
script with new paths): `cargo kani -j8 --output-format terse` against
`sail verify --backend kani --project P --jobs 8 --output json`, each
warmed once, then three rounds.

### Results

Median wall in seconds (range), median user CPU seconds.

| Project | Arm | Rounds | Wall | User | Against direct |
|---|---|---|---|---|---|
| `arrayvec` | direct | 3 | 4.49 (4.41–4.54) | 14.14 | |
| `arrayvec` | sail | 3 | 4.78 (4.71–4.80) | 14.59 | **+6.5%** |
| `s2n-quic-core` | direct | 3 | 257.91 (254.85–268.88) | 1073.0 | |
| `s2n-quic-core` | sail | 3 | 235.54 (235.42–236.43) | 1024.5 | **−8.7%** |

Warm-ups, which also build: `arrayvec` direct 5.15 s, Sail 5.52 s;
`s2n-quic-core` direct 285.0 s, Sail 275.5 s (Kani's own order).

**Verdicts.** `arrayvec`: every run reports 6 successes and the same 3
failures; Sail decodes 6 `bounded_success`, 2 `counterexample` and 1
`bound_insufficient`. `s2n-quic-core`: every direct run reports 40 of 40
successful, and every Sail run admits all 40 as `bounded_success` with clean
supervision evidence (the release 2 rerun admitted none of them). Each timed
Sail round passed a `harness-order` file; on `s2n-quic-core` it starts with
`alloc_test`, `insert_test` and `vectored_copy_fuzz_test`.

**Against the pass rule.** `s2n-quic-core` passes. `arrayvec` fails: +6.5%
against the 5% rule. Sail took 0.29 s more than direct at the median, and
was slower in every round; in the release 2 rerun, before supervision, the
gap was 0.06 s.

**Where the fixed cost goes** (diagnostic, not a gate: five more runs of
each arm on the quiet host after the gates). Direct took a median 4.50 s;
Sail 4.81 s (+0.31 s); Sail with no user session, so the driver runs without
a delegated scope and memory supervision is reported unavailable while the
stand-in still checks exit, output and deadline, 4.69 s (+0.19 s). Creating
an empty delegated user scope takes 0.01 s. So about 0.12 s goes with
delegated memory supervision and about 0.13 s with the stand-in's per-process
work, on top of the 0.06 s Sail cost before supervision. On `s2n-quic-core`
the same cost is under 0.2% of the run, and the start order more than repays
it.

### Limits

- One host, three timed rounds per arm.
- Direct's `arrayvec` median here (4.49 s) is lower than on the release 2
  rerun's `c7i.8xlarge` (4.83 s), so the fixed cost weighs more.

### Attempts

| # | Arm | Result | Cause |
|---|---|---|---|
| 1 | first gate set, `s2n-quic-core` | Sail +12.7% | not isolated; not the target or bundle paths (fork record) |
| 2 | release 2 rerun, both projects | passes: `arrayvec` +1.2%, `s2n-quic-core` −17.5% | |
| 3 | integrated main, both projects | `arrayvec` +6.5% fails; `s2n-quic-core` −8.7% | fixed per-run cost on `arrayvec` |

### Evidence

`2026-11-28-kani-integrated.tar.gz`, 796,877,649 bytes, sha256
`8b79eb6218948f6ec88602a737580b508f1a9666b15c191fc4b5718d99932781`, shared with the
[supervision record](kani-supervision.md#evidence): the gate script, every
GNU `time` file, direct outputs, Sail result documents, each Sail round's
`request.json` and `harness-order` file, the summaries and the overhead
diagnostic.

## First gate set (2026-11-28)

`arrayvec` passed, `s2n-quic-core` failed. The batch executor ran the
nine-harness `arrayvec` pilot in 4.71 s, against 4.72 s for direct
`cargo kani -j8` on a warm target (−0.2%). On `s2n-quic-core` it took 294.2 s
against 261.1 s (+12.7%), outside the 5% rule. Sail's own per-run cost is now
about 70 ms, against S1's 7.4 s. The `s2n-quic-core` gap is CBMC time in a few
Kissat harnesses. It follows the absolute paths of the build target and the
Kani bundle, not the Sail process: replaying Sail's exact driver command
without Sail costs the same, and swapping the paths moves the time between
arms. Verdicts are equal in every run. (The rerun's path study shows the paths
do not reach the SAT formula, so the split below is not caused by them.)

### Environment

| | |
|---|---|
| Host | one `c7i.8xlarge` (32 vCPU, 61 GiB), us-east-2, Ubuntu 24.04.5, kernel 7.0.0-1018-aws, lane `kani-batch`, 2026-11-28, 2.4 hours |
| Kani | 0.68.0 for the direct arms (`cargo install --locked kani-verifier --version 0.68.0`, `cargo kani setup`); Sail's pinned stage for the Sail arms; `cbmc` and `kissat` byte-identical between the two |
| Sail | `feat/kani-batch` (this PR), release build; the baseline single-harness pairs use `origin/main` at `1127d615` |
| `arrayvec` | 0.7.8 pilot (`spikes/kani-pilot/pilot` on `spike/v030-kani`), nine harnesses, 6 succeed and 3 fail by design |
| `s2n-quic-core` | aws/s2n-quic at `e11382fda8a52979a2f952a789efc616db4ff4e4` with S3's `Cargo.lock` (sha256 `5b7738d1…6cd2b3`), 40 harnesses |

`RUSTC_WRAPPER` was empty. Wall, user and system time come from GNU `time`.
Each project was warmed once per arm before the timed rounds, and the arm order
alternated between rounds.

### Arms

- **direct**: `cargo kani -j8 --output-format terse` in the project, on the
  project's own `target/kani`.
- **sail**: `sail verify --backend kani --project P --jobs 8 --output json`, on
  Sail's kept target.
- **direct + export**: direct with `-Z unstable-options --export-json`, for
  per-harness times.
- **raw**: the `kani-driver` argv and environment Sail recorded in
  `request.json`, run with `env -i` without Sail. **raw /tmp** is the same with
  `TMPDIR=/tmp`.
- **direct in Sail's target**: direct with Sail's flags and
  `--target-dir` set to Sail's kept target. **raw in direct's target** is raw
  with `--target-dir` set to the project's `target`.

### Results

Median wall in seconds (range), median user CPU seconds.

| Project | Arm | Rounds | Wall | User | Against direct |
|---|---|---|---|---|---|
| `arrayvec` | direct | 3 | 4.72 (4.61–4.75) | 14.6 | |
| `arrayvec` | sail | 3 | 4.71 (4.71–4.74) | 14.6 | **−0.2%** |
| `s2n-quic-core` | direct | 3 | 261.11 (244.35–272.85) | 1075.7 | |
| `s2n-quic-core` | sail | 3 | 294.20 (291.44–301.08) | 1148.9 | **+12.7%** |
| `s2n-quic-core` | direct + export | 3 | 273.23 (257.33–289.53) | 1106.8 | |
| `s2n-quic-core` | sail | 3 | 287.09 (286.19–300.76) | 1147.4 | +5.1% against direct + export |
| `s2n-quic-core` | raw | 3 | 288.76 (267.97–293.42) | 1148.1 | +5.7% |
| `s2n-quic-core` | raw /tmp | 3 | 296.75 (293.78–297.51) | 1145.1 | +8.6% |
| `s2n-quic-core` | direct in Sail's target | 2 | 253.35, 267.88 | 1078.7, 1108.7 | |
| `s2n-quic-core` | raw in direct's target | 2 | 263.30, 281.37 | 1095.5, 1122.1 | |

**Verdicts.** `arrayvec`: every arm and round reports 6 successes and the same
3 failures. Sail's batch decodes them as 6 `bounded_success`, 2
`counterexample` and 1 `bound_insufficient`. `s2n-quic-core`: every arm and
round reports 40 of 40 successful, and Sail's per-harness native status is
`Success` for all 40. Sail admits none of the 40 as a bounded result, so the
batch exits 2. 31 pin Kissat or MiniSat, and the other 9 carry `kani::cover`
checks (39 checks with status `Satisfied`), which ADR 0128's decoder does not
admit. Both are B1's decoder widening. S5 counted those 9 as admissible from
metadata alone. Its export is 16,159,018 bytes, just under the old 16 MiB
capture bound; batch captures are now bounded at 256 MiB.

**Sail's own cost.** On `arrayvec`, `strace --seccomp-bpf -f -e trace=execve`
over three runs puts 33 ms between Sail's start and the driver's start, and
37–42 ms between the driver's exit and Sail's exit. S1 measured 5.4 s and
1.95 s there. The sealed manifest check walks about 7,100 Rust and 120 staged
files by metadata, once before the run and once after.

**Where the `s2n-quic-core` gap is.** Program sizes, VCC counts and the last
solver call's time are the same in every arm. The per-harness durations
differ in Kissat harnesses only. Seconds; one value is round 1, two values are both swap rounds:

| Harness (Kissat) | direct + export | sail | raw | direct in Sail's target | raw in direct's target |
|---|---|---|---|---|---|
| `vectored_copy_fuzz_test` | 228 | 247 | 248 | 203, 201 | 201, 201 |
| `oracle_test` | 126 | 151 | 150 | 127, 126 | 147, 146 |
| `alloc_test` | 238 | 240 | 240 | 240, 239 | 239, 239 |

`vectored_copy_fuzz_test` is slow in Sail's target, whoever runs it.
`oracle_test` is slow when the driver runs from Sail's stage rather than
`~/.kani`, whichever target it uses. Both are absolute paths that end up in the
GOTO program: the target directory, and the bundle's `kani_lib.c` that every
link includes. S3 found such paths in the GOTO bytes. The cause inside
CBMC or Kissat was not isolated further. It is a property of those paths, not
of Sail's per-run work. A different equally valid path could go either way.
S1's d3 shape, with other paths, was 0.6% faster than direct on this project.

### Single-harness pairs

The nine `arrayvec` pairs (`--harness X --unwind 6`, or 2 for `e1`) ran in
sequence with `origin/main`'s Sail and with this branch. Outcomes and the
complete observations are equal except `harness_metadata.goto_file`, which
names the target: fresh per call before, kept now. Wall for the nine fell from
82.4 s to 16.6 s.

### Against the pass rule

The rule: Sail batch within 5% of `cargo kani -j8` warm on both projects, with
equal verdicts. `arrayvec` passes (−0.2%). `s2n-quic-core` fails (+12.7% in the
gate rounds, +5.1% against direct with export in a second set). Verdicts are
equal on both. What remains is path sensitivity in Kissat-heavy harnesses.
Making Kani's GOTO output independent of where the target and bundle live, or
fixing both paths, belongs to the fork (A2) and the fixed-path rules of the
signed CI tier (D1). The executor work this gate measures is complete.

### Limits

- One host, three timed rounds per arm, and two in the swap set; direct alone
  varied by 11% between rounds on `s2n-quic-core`.
- `-j 8` only.
- Discovery was exercised on two projects; workspaces with several Kani
  crates and `--tests` targets beyond `s2n-quic-core`'s were not.

### Attempts

| # | Arm | Result | Cause |
|---|---|---|---|
| 1 | first gate set, `s2n-quic-core` | Sail +12.7% | path-dependent Kissat time, isolated by the split and swap sets |

### Evidence

`2026-11-28-kani-batch.tar.gz`, 23,642,348 bytes, sha256
`dd9553bd0f3fb940c28890af1050102510e046cc75454faeef9d1e656377f7da`, kept
outside the repository. It holds the host scripts, logs, GNU `time` files,
direct outputs and exports, every Sail result document and capture directory
(request, streams, export), the baseline and new single-harness pairs, the
strace timelines, binary hashes and the kept-target records. The host was
terminated after the copy.

## Rerun with fork release 2 and longest-first order (2026-11-28)

What changed since the first set: Sail runs fork release
`sail-kani-0.68.0-2`, whose driver takes `--harness-order`, and each parallel
batch passes the harnesses longest first by the `duration_ms` the previous
batch on its kept target reported
([ADR 0187](../decisions/0187-kani-deterministic-output-fork.md#amendment-release-2-2026-11-28)).
Kani 0.68.0's own order is by source location, and it divides that list
between its workers before any harness starts, so on `s2n-quic-core` the two
longest harnesses (`alloc_test` and `vectored_copy_fuzz_test`, about 240 s
each) used to start about 40 s into the run.

The first set's path hypothesis was tested in the
[fork record](kani-fork.md#paths-in-the-cbmc-input): the bundle and target
paths change only two source-location strings, every formula handed to Kissat
is byte-identical between path arms, and the two harnesses take the same time
to within 0.3% when run side by side. The first set's per-harness split is
therefore not path-caused. Its cause was not isolated further.

### Environment

| | |
|---|---|
| Host | one `c7i.8xlarge` (32 vCPU, 61 GiB), us-east-2, Ubuntu 24.04, kernel 7.0.0-1018-aws, lane `kani-fork2`, 2026-11-28 |
| Direct | stock Kani 0.68.0 (`cargo install --locked kani-verifier --version 0.68.0`, `cargo kani setup`) in `~/.kani`, its own `cbmc` and `kissat` (sha256 recorded) |
| Sail | `feat/kani-fork-2` (this PR), release build, `sail engine install --backend kani` from the published release 2 asset (`runtime_release: sail-kani-0.68.0-2`, authenticated) |
| Projects | the first set's: `arrayvec` 0.7.8 pilot, and `s2n-quic-core` at `e11382fd` with S3's `Cargo.lock` |

`RUSTC_WRAPPER` was empty. Wall and user time come from GNU `time`. Each
project was warmed once per arm, then three rounds with the arm order
alternating. Sail's warm-up is also the batch that records the durations the
timed rounds order by.

### Results

Median wall in seconds (range), median user CPU seconds.

| Project | Arm | Rounds | Wall | User | Against direct |
|---|---|---|---|---|---|
| `arrayvec` | direct | 3 | 4.83 (4.80–4.92) | | |
| `arrayvec` | sail | 3 | 4.89 (4.86–4.89) | | **+1.2%** |
| `s2n-quic-core` | direct | 3 | 294.14 (290.35–300.49) | 1142.7 | |
| `s2n-quic-core` | sail | 3 | 242.53 (242.01–243.62) | 1110.7 | **−17.5%** |

Warm-ups, which also build: `s2n-quic-core` direct 302.8 s, Sail 286.3 s
(Kani's own order, no durations recorded yet).

**Verdicts.** `arrayvec`: every run reports 6 successes and the same 3
failures; Sail decodes 6 `bounded_success`, 2 `counterexample` and 1
`bound_insufficient`, as in the first set. `s2n-quic-core`: every direct run
reports 40 of 40 successful, and Sail's per-harness native status is `Success`
for all 40 in every round. As in the first set, Sail admits none of the 40 as
a bounded result and exits 2 (Kissat/MiniSat pins and `kani::cover` checks
await B1's decoder).

**The order Sail passed.** Each timed Sail round wrote a 40-line
`harness-order` file into its capture and passed it with
`--harness-order` (recorded in `request.json`); it starts with
`sync::spsc::tests::alloc_test`, `slice::tests::vectored_copy_fuzz_test`,
`packet::number::sliding_window::test::insert_test` and
`sync::cursor::tests::oracle_test`. The `arrayvec` rounds passed all nine
harnesses.

**Against the pass rule.** Sail batch within 5% of `cargo kani -j8` warm on
both projects, with equal verdicts: passes. On `s2n-quic-core` the start
order more than closes the first set's gap. The two arms also differ in the
bundle (stock against the fork); the fork record finds the fork's checks equal
to stock's on all 40 harnesses.

### Limits

- One host, three timed rounds per arm. Direct varied by 3.5% between rounds
  here and by 11% in the first set.
- `-j 8` only. Longest-first helps most when a few long harnesses dominate; a
  project of equal harnesses gains little.
- The first batch on a kept target has no recorded times and runs in Kani's
  order.

### Attempts

| # | Arm | Result | Cause |
|---|---|---|---|
| 1 | first gate set, `s2n-quic-core` | Sail +12.7% | not isolated; not the target or bundle paths (fork record) |
| 2 | rerun, both projects | passes: `arrayvec` +1.2%, `s2n-quic-core` −17.5% | |

### Evidence

`2026-11-28-kani-fork-2.tar.gz`, 372,071,158 bytes, sha256
`7c0b8131b67cdabf6b3d2d8ab9e442b67eb0850613cea94c5a30b9edd1a57c4d`, kept
outside the repository and shared with the [fork record](kani-fork.md#evidence):
the gate script, every GNU `time` file, direct outputs, Sail result
documents, each Sail round's `request.json` and `harness-order` file, and the
summaries. The host was terminated after the copy.

