# Kani on macOS arm64

Status: **runtime pinned; fast-tier conformance passes.** The
aarch64-apple-darwin fork bundle `sail-kani-0.68.0-4` (fork commit
`65ade112`) is pinned with its stock oracle and Rust payload, and
`sail engine install --backend kani` installs and authenticates it. All four
fast-tier projects match stock Kani 0.68.0 on every harness and round, and
the fault arm passes. The macOS supervision mechanisms of
[ADR 0196](../decisions/0196-macos-kani-supervision.md) pass their tests,
and Linux records, store keys, receipts and verdicts are pinned unchanged by
byte fixtures.

## Environment

| | |
|---|---|
| Host | `mac-m4.metal` (10 cores, 24 GiB), us-east-2, macOS 26.7.3, lane `kani-mac-dev`, 2026-11-30 |
| Toolchain | rustc 1.99.0, cargo-nextest 0.9.152, Command Line Tools with libclang (libproc 0.15.0's bindgen build works); Homebrew Python 3.12 for the setup scripts (the system `python3` is 3.9.6) |
| Sail | `feat/kani-macos`; debug builds for the tests, release builds for the Kani rows |
| Kani runtime | `sail-kani-0.68.0-4` (archive sha256 `16212c25…`, 109,267,844 bytes); oracle stock Kani 0.68.0 for aarch64-apple-darwin (archive sha256 `a5d39a5d…`) |

## Results

| Check | Result |
|---|---|
| `cargo clippy --workspace --all-targets -- -D warnings` | clean |
| `sail-kani`, `sail-api`, `sail-mcp`, `sail-conformance`, `sail-bench` | 509 passed, 2 skipped |
| `sail-kani --features fault-injection` | 157 passed |
| `kani_supervise` (unix and macOS cases) | 26 passed in each of nine runs but one; that run had one failure of `sails_deadline_kills_a_hang_and_its_descendants` (1.0 s), explained and fixed below |
| `kani_supervise --features kani-fault-injection` | 27 passed, three runs; injected tracking, footprint and lifetime-footprint failures are never clean |
| `sail-solve` tests matching `kani` and the `mcp` binary; the `SAIL6306` CLI test | 14 passed; 1 passed |
| `ci/test-kani-{bundle,toolchain,install,fetch}.py` under Python 3.12 | pass, including `renamex_np(RENAME_EXCL)` refusing an existing destination |
| `ci/run.py host` | clippy clean; nextest 1,715 passed, 20 failed, 60 skipped. The 13 daemon, shared cache, temporal, symbolic, edit-session and no-reuse failures that also fail in isolation fail at the base commit `cd27d859` too (14 failed there). The other seven pass in isolation: two `receipts` tests (an existing temporary directory), the MCP handshake, the stand-in's sampled-spike unit test (a sample landed inside the spike; the test now accepts that outcome) and two `kani_supervise` tests whose 60 s deadline fired during a macOS exec stall |

Under a full workspace run macOS held fresh `exec` calls for up to about
45 seconds (processes sat at 32 KiB resident before their first
instruction). Kani tests that read a pid file or waited 10 s for a first
record failed until they were changed to find descendants by a command-line
marker and to wait up to 120 s for readiness. None of those failures came
from the supervision code. The deadline tests now require the descendant's
pid, recorded by its parent right after the fork, and set the run up again
with a longer deadline if the deadline fired before the fork.

## Host gate on kani-mac-dev, 2026-12-01

The deadline sweep could miss a process. Under load (load average 32),
`sails_deadline_kills_a_hang_and_its_descendants` recorded one leftover where
macOS's deadline should leave none. The run ended at once and its verdict was
still a timeout, but the deadline and the memory-limit kill each ran one
sweep, so a process first listed after that sweep settled (a fork still in
flight) lived until the sweep after the tool's exit counted it. Both kills now
sweep until two sweeps in a row settle with nothing to kill, at most 64
sweeps; the sweep after exit still counts what is left. A unit test with a
process that appears only after a sweep settled fails when the kill runs one
sweep and passes with the fix
(`ending_a_tree_reaches_a_process_listed_only_after_a_sweep_settled`).
`a_deadline_during_a_fork_storm_leaves_nothing` checks a tool forking without
pause when the deadline fires; it passes with one sweep too on this host, so
it is coverage, not the regression. After the fix, `kani_supervise` passed 27
of 27 in five runs beside a `cargo build -j 8` loop (load average 8 to 17),
and `sail-kani` with and without fault injection and `kani_supervise` with
`kani-fault-injection` passed.

Three `kani_supervise` tests failed under load because of the tests:

- `a_kill_before_kanis_harness_timeout_stays_a_crash` and
  `a_signal_after_complete_results_is_mirrored_and_recorded` (71.5 s each)
  set Sail's deadline 60 s after setup. A stalled first exec let it fire
  before the driver's kill or the tool's output, and the verdicts were
  correctly timeouts. Tests that never mean to reach the deadline now set it
  600 s out; the deadline tests keep theirs.
- `a_chain_holding_the_output_does_not_hold_the_stand_in` hit nextest's
  180 s limit in its cleanup: its stand-in ended at its 5 s deadline, but
  `pkill` can miss a fork-and-exit chain until it ends after 150 s. Cleanup
  now also kills the chain's process group, and the test has six minutes for
  its eight runs, each still bounded by its own assertion.

Fifteen non-Kani tests (daemon, shared cache, temporal worker and service,
symbolic, edit session, no reuse and the MCP handshake) fail on kani-mac-dev
alone and at `main` `9da425ef` on the same host (17 and 20 of the 30 tests in
those binaries). On this host the first exec of a fresh copy of the 99 MB
debug `sail` took 16.2 s, the second 0.03 s; XProtect and Spotlight were the
busiest processes. The tests give fresh binaries 10 to 60 s. kani-mac-s9 ran
the same tests clean, so this is a property of the host, not the code.
`portfolio::tests::guard_kills_group_without_kill_on_path` failed once
(signal 6 where 9 was expected), observed and unexplained.

Full `ci/run.py host` at `e75cf8be`: 1,723 passed, 15 failed, none in
`kani_supervise`; all 15 are the host failures above. Logs:
`mac-hostgate-13df0253.tar.gz`, sha256
`3cc74bd0e68a206c9be77f6766baaa5a3ff675a2b8427473cacdc067ffc9a78c`.

A compiled fork-and-exit chain (each member forks and exits at once) left
in the tool's group made the sweep record zero leftovers and a clean run on
every attempt before the sweep required a repeated listing; it is never
clean now (`a_fork_and_exit_chain_is_never_clean`, ten attempts per run).
A chain that also held the tool's standard output kept the stand-in reading
until the chain ended, past Sail's deadline. A read that waits 5 s after the
sweep now ends forwarding, as no claim
(`a_chain_holding_the_output_does_not_hold_the_stand_in`); forwarding blocked
on a slow driver is not cut short (`a_slow_driver_gets_every_byte`).

Each review fix was reverted alone on this host, and its test failed:
the repeated-listing convergence, group retirement, the permanent-mismatch
cache, the reaped-children peak, events without the lifetime footprint, the
deadline tests' ready descendant, the `SAIL6306` prefix and the held-output
bound. The review's adversarial probes, re-run against the branch: the
compiled chain was clean 0 of 10 times (10 of 10 before), and the longest
stand-in took 6.6 s (19.7 s before). With a 5 s deadline it took at most
6.2 s (21 s before). Double fork with `setsid`, `daemon(3)`, the fork storm, the deadline
storm and a killed stand-in still leave no survivor and no clean run.

## Platform facts measured

C probes on the same host (sources `zombie.c`, sha256
`f748374a806251d45a88737c9ce385a2015d23e3f975417ad1ca0f5ecbd5115c`, and
`zombie2.c`, sha256
`ead7a8462ef19fda4d84def90c8b8e34a96ff95893d3b8b8c32bc04cfc24ee4f`, kept
outside the repository):

- `proc_pid_rusage` works on an unreaped zombie: after touching 512 MiB,
  `ri_lifetime_max_phys_footprint` read 513 MiB from the zombie. This is
  what lets the stand-in read the tool's lifetime peak before reaping.
- On a zombie, `PROC_PIDTBSDINFO` and `PROC_PIDT_SHORTBSDINFO` fail with
  `ESRCH`; the process-group and parent listings still list it, and
  `kill(pid, 0)` returns 0. After reaping, rusage and `kill` return
  `ESRCH` (errno 3).
- `killpg` on a group whose only members are zombies returns `EPERM`
  (Linux returns success), and `ESRCH` once they are reaped. The driver-group
  kill accepts `EPERM` only when the group lists nothing but exited
  processes.
- `RUSAGE_CHILDREN`'s `ru_maxrss` is in bytes on macOS (513 MiB for the same
  child).

Stock Kani 0.68.0 for aarch64-apple-darwin (`cargo install --locked
kani-verifier --version 0.68.0`, `cargo kani setup`) with `-Z
unstable-options --harness-timeout 3s`, and `cbmc` replaced by a script that
handles every catchable signal by logging it and keeps running: Kani reported
"CBMC timed out" after 5 s, the script logged no signal, and its process was
gone. Only an uncatchable signal ends it, so the harness timeout sends
`SIGKILL`, matching `cbmc_process.kill()` in `kani-driver/src/call_cbmc.rs`
(tokio's `Child::kill`). Probe script sha256
`2e565dafbee97a6a1ed512e4d1a4ea2d1c27e93566e1d96e16649a35ae7fa079`.

## The macOS fork bundle

`sail-kani-0.68.0-4` is fork commit `65ade112` built with
`cargo bundle -- 0.68.0` on `kani-mac-dev`, with upstream's `macos-14`
dependency step, rustup at `/Users/runner/.rustup`, Cargo at
`/Users/runner/.cargo` and the checkout at `/Users/runner/work/kani/kani`,
the paths stock's release build embeds. Its 145 archive entries have the
same layout and modes as the first macOS build; its 13 Mach-O files are
arm64 and pass `codesign -v`; `nm -u` finds no `setsid`, `setpgid`,
`daemon` or `posix_spawnattr_setpgroup` import in `cbmc`,
`goto-instrument`, `goto-cc`, `goto-analyzer` or `kissat`; and no file names
the build user's home. Through the same `kani-driver`
invocation, stage path, target and Cargo home, S9's nine arrayvec harnesses
give stock's exact check multisets (461 checks), summaries and exit codes; only
the order of check blocks and CBMC's solver rounds differ, which conformance
maps (ADR 0187). Build log, inspection and parity outputs:
`r4-evidence.tar.gz`, sha256
`88d815b2a3f65d0991935a9113719f06a7be99d482ab069b28a4b5fe15f162aa`.

## Kani runs against stock

Release build at `8859356e`, 2026-12-01, `-j 8`, `sail-kani-0.68.0-4`. Raw
logs, reports and bench JSON: `mac-validate-8859356e.tar.gz`, sha256
`6c64408d4c1e45f673978dab80d1ec5c86a929e9e98485d73358d8d1548f3d95`, kept
outside the repository.

| Check | Result |
|---|---|
| `sail engine install --backend kani` | installs from the published asset; `sail engine status` reports the runtime authenticated |
| arrayvec-pilot (S9's nine harnesses), 3 rounds | **Same 27**, 5,451 checks; report sha256 `a9638bf5…` |
| run-modes, 3 rounds | **Same 54**, 1,092 checks; report sha256 `c6924bd0…` |
| lading_throttle (`--solver cadical`), 3 rounds | **Same 51**, 12,075 checks; report sha256 `823f8347…` |
| x86_64 (`--all-features`), 3 rounds | **Same 102**, 18,069 checks; report sha256 `5ebb49e0…` |
| Fault arm | all six cases pass in each of the four runs (none, truncated exit, kill after results, kill before results, hang, Sail deadline); none gives a Sail claim or a state entry. The memory-cap case needs `systemd-run` and does not run on macOS. `fault.json` sha256 `aacf5f82…` |
| `ci/run.py host` (at `bca15a35`) | clippy clean; nextest 1,738 run, 1,724 passed, 13 failed, 1 timed out. Eleven failures are the daemon, shared-cache, temporal, symbolic, edit-session and no-reuse tests that also fail at the base. Two `kani_supervise` tests, `a_kill_before_kanis_harness_timeout_stays_a_crash` and `a_chain_holding_the_output_does_not_hold_the_stand_in` (timed out), failed under the full workspace's exec stalls; `kani_supervise` alone then passed 26 of 26 three times. `host.log` sha256 `8d8f60fe…` |

Timings, `-j 8`, wall seconds. Cold removes targets and replay state before
the pair; seed is the warm session's first run; warm-unchanged repeats it
with sources unchanged. Every pair's parity check passed. The `-4` rows are
one pair each; the medians from three pairs (nine for warm) on `-3`, the
same fork source, are beside them.

| Project | Arm | Stock | Sail | Stock, `-3` medians | Sail, `-3` medians |
|---|---|---|---|---|---|
| arrayvec-pilot | cold | 4.01 | 3.87 | 4.07 | 3.87 |
| arrayvec-pilot | seed | 4.08 | 3.89 | 4.04 | 3.89 |
| arrayvec-pilot | warm unchanged | 3.62 | 0.06 | 3.66 | 0.06 |
| run-modes | cold | 0.92 | 1.24 | 0.90 | 1.06 |
| run-modes | seed | 0.88 | 1.32 | 0.90 | 1.20 |
| run-modes | warm unchanged | 0.83 | 0.08 | 0.81 | 0.08 |

Earlier attempts:

- `bca15a35`, 2026-11-30, `sail-kani-0.68.0-3`: run-modes Same 54;
  arrayvec-pilot Different 27, lading_throttle Different 51, x86_64
  Different 102. Verdicts, claims and check counts equal stock's; the `-3`
  bundle's std was built with rustup under the build host's home, so std
  check locations named a different path. `-3` is superseded. Archive sha256
  `2b5de11b9cbeeae844bbabd44ebbb5b0f0a647314c5cb4846b9e43a91ea29840`.
- `8859356e`, 2026-12-01: refused with `SAIL6321` before running; the
  cached stock stage still linked the `-3` runtime's Rust prefix.

## Remaining gates

- `nm -u` over the programs outside the bundle that supervised tools run
  (the bundle's own supervised tools pass; `kani-driver` is not supervised
  and imports `setsid` through Rust std as stock Kani's does).
- The 60-commit replay and the two-crate workspace; ADR 0187 determinism.
- A clean `cargo install sail-solve` on a Mac with only the Command Line
  Tools, and one with Xcode alone and `SDKROOT` set (libproc's bindgen
  build looks for the SDK at `SDKROOT`, else at the Command Line Tools'
  path).
