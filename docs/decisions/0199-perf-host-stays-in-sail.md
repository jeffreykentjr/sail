# 0199: Perf hosts stay in Sail, in Python

- **Status:** accepted
- **Date:** 2026-12-12

## Context

`scripts/perf-host.sh` and `scripts/perf-host-mac.sh` (ADR 0038) were shell.
The owner's separate `build-host` binary (`build-host host` and
`build-host mac`) manages short-lived EC2 hosts with lanes, a deadline, a
region and Mac dedicated hosts, so switching Sail to it was considered.

The two do not match on what Sail's hosts are for:

- `sync` copies the working checkout as it stands, with staged objects and
  standalone Git metadata (`scripts/sync-native-checkout.py`), to `~/sail`.
  `build-host host sync` sends `git archive` of a ref to `~/work`, without
  uncommitted bytes or `.git`, which Sail's gates and benchmarks need.
- Benchmark hosts use a 200 GB gp3 root at 6000 IOPS and 500 MB/s; build-host
  sets only the size. Benchmark numbers depend on the disk.
- Sail needs `allow` (re-authorise SSH after a network change), on-demand by
  default, the `SAIL9001` teardown errors and the `~/.sail-perf` lane state
  that `scripts/perf-fleet.py` (ADR 0191) reads.
- build-host requires a named AWS profile and, by default, an EventBridge
  backstop role that Sail's account does not have; the Mac release schedule
  and role are per lane in Sail (`sail-LANE-release`).
- Sail is public; its contributor tooling cannot depend on an unpublished
  binary.

## Decision

Keep the tools in Sail and port them to Python: `scripts/perf-host.py` and
`scripts/perf-host-mac.py`, with the same subcommands, environment, state
files, AWS calls and messages. `scripts/test-perf-host-up.py`, `-down.py`,
`-sync.py` and the new `scripts/test-perf-host-mac.py` pin the behaviour; they
passed against the shell scripts before the switch.
`SAIL_PERF_POLL_SECONDS` shortens the readiness and termination polls for
tests.

## Consequences

`scripts/perf-fleet.py` runs `scripts/perf-host.py` directly. Revisit if
build-host gains working-tree sync and disk performance settings.
