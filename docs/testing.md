# Testing Sail

The complete gate and testing tiers are defined in [AGENTS.md](../AGENTS.md).
Run Linux checks on a native EC2 host with `ci/local.py`; use `ci/run.py host`
for the macOS platform check. Performance measurements require a quiet native
host, separate from builds and gates.

Local containers use a Cargo target volume per physical checkout (#475).
Distinct worktrees cannot reuse one another's binaries merely because both are
mounted at `/work`; normal edits and symlink aliases retain the same checkout's
warm target. `ci/local.py target-volume` prints its volume; the optional
`ci/local-singular.py target-volume` prints its separate Singular volume.
Shared non-target cache volumes are unchanged. Custom Docker qualification
runners must also isolate prepared snapshots or rebuild the changed packages;
a clean Git checkout does not establish which binary Cargo executed.

Real-project benchmarks keep their timings and logs and delete each completed
arm's temporary source, build artifacts and cache before starting the next arm.

The explicit recorder-transition blocks in `ci/test-output.py` set
`SAIL_BACKGROUND_PREPARE=0`, retaining their exact foreground miss/record/hit
assertions. The ordinary output comparisons retain product defaults. Native
preparation acceptance uses `ci/qualify-expansion.py EVIDENCE_DIR` with the actual
pinned engine and stock Verus available; it separately requires default-enabled
new-project preparation, immediate foreground calls, genuine zero-Cargo replay
and edit invalidation, scheduling-policy versus declared ghost-read changes,
exact focused replay and independent whole-target verification afterward.
Oversized private output declines capture.

`scripts/perf-real.py` records `SAIL_PERF_BACKGROUND_PREPARE=0|1` when supplied;
unset retains the product default. Use the explicit off control to isolate
full-path cost, and compare default-enabled immediate and delayed calls separately.
A diagnostic run does not qualify a performance selection.
`SAIL_PERF_FORK_SAIL=/absolute/path/to/sail` selects a separate CLI for the
existing `fork-sail` arm, preserving its caller's `PATH` and normal runtime
selection. Use independently staged CLIs with matching pins to isolate a CLI
change. Without this setting the arm retains its explicit development runtime
override. The stock arm, selectors, output checks and report classifications
are unchanged.

`scripts/perf-real.py` wraps each measured command with `python3 -I
scripts/perf-mem.py`. Each `rN/MODE.PHASE.memory.json` records process-tree
peak RSS, largest accounted child high-water RSS and separate daemon peak RSS,
in KiB. Tree and daemon peaks sample every 50 ms; shared pages are counted per
process and shorter peaks may be missed. The sampler's own process and its
`ps` children are excluded. Observed detached daemons remain tracked by PID
and start identity across phases; the cache daemon reported by `sail status`
is also seeded before each run. A daemon that detaches before its first
observation is discovered from fresh status at completion and sampled again
outside the wall interval. This can still miss an earlier short peak;
Linux's final per-process `VmHWM` supplies a separate lifetime cross-check.
At arm end, `MODE.daemon-memory.json` retains
that cross-check before the harness stops the daemon. Cache byte usage from
`sail status` is not RSS.

The last three `results.tsv` columns are `tree_peak_kb`, `largest_kb` and
`daemon_peak_kb`. The report accepts both original 19-column rows and new
22-column rows; old memory is `NA`. Malformed row widths refuse reporting
instead of silently losing samples. `SAIL_PERF_MEMORY=0` disables sampling
for paired overhead controls, leaving memory unavailable. The wrapper changes
no child arguments or environment variables. Use the same setting throughout
an arm, and never treat disabled or failed sampling as memory acceptance.
The wrapper signals readiness before the wall clock starts and waits on an
owned FIFO; the harness then releases the actual command. Python startup and
the initial process inventory are outside the timed interval. Disabled
sampling primes the same initial inventory but performs no timed process
inventories, so the overhead control retains the same command-launch boundary.
Native sampler overhead and the four-project Linux/macOS memory matrix must
be measured before claiming memory acceptance for a release.
`cargo xtask fetch-verus` and stock-runtime lookup share cache selection:
`SAIL_VERUS_HOME` overrides the primary install; otherwise `SAIL_CACHE_DIR`,
`XDG_CACHE_HOME/sail` or `HOME/.cache/sail` supplies the root, in that order.
Secondary releases always use the selected Sail cache.

`SAIL_PERF_DIAG=1` retains a `rN/MODE.diagnostics/` directory with explanatory
notes, managed setup events, a replay trace marked by phase, run results and
retention-cost records before the arm's cache is removed. Sail runs use one
constant event/trace path per arm, because trace settings are replay inputs.
Use this only to diagnose a slowdown; rerun without diagnostics for acceptance
numbers. A replay miss on a source revert is expected and does not explain a
retained-restoration miss; use result notes and retention costs.
The replay trace also records preparation costs separately for target walks,
tool identity stamps, cache contents, declared environment and record commit
as `record timing: PHASE=N ms`. These timings are diagnostic only and do not
change the recorded transcript or replay eligibility (#558).

`cargo xtask fetch-verus` and stock-runtime lookup share cache selection:
`SAIL_VERUS_HOME` overrides the primary install; otherwise `SAIL_CACHE_DIR`,
`XDG_CACHE_HOME/sail` or `HOME/.cache/sail` supplies the root, in that order.
Secondary releases always use the selected Sail cache.

Both native host helpers support primary Git checkouts and linked worktrees:

```sh
scripts/perf-host.py sync LANE
scripts/perf-host.py run LANE git status --short
```

For an already approved Mac host, use `scripts/perf-host-mac.py sync LANE`;
its `ec2-user` transport and host allocation policy are unchanged.
`SAIL_PERF_SSH_CONFIG` passes an alternate SSH config file to the Mac helper,
including paths containing spaces. See the [Mac host validation
record](validation/mac-perf-host.md).

Sync freezes the actual tracked/untracked working files, committed HEAD and
staged entries, then installs standalone Git metadata on the host. Dirty inputs
stay dirty; staged-new files modified again retain both versions. It copies no
local Git config, hooks, linked-worktree pointers or index optimization flags.
Content checks and current timestamps remain in force; native Cargo outputs
remain on the host. The existing target, agent, bytecode, conformance and release
output exclusions still apply.
The release factory's `release-out-proof-evidence/` is also protected from
ordinary source transfer and deletion, including container-root-owned records.
Tracked source under that exclusion still transfers through the same explicit
tracked-file rules as other output directories.

This is not a clean-source certificate: proof
gates must retain their normal clean-source and canonical-byte checks.

HEAD/index-tracked paths override those exclusions: tracked project settings
under `.claude` still transfer, including dirty contents and staged additions.
Tracked deletions stay deleted; files are not restored from committed blobs.
Untracked private siblings and agent worktrees remain excluded. A host-side
`sail-sync-owned-paths.json` ledger records prior tracked names so committed
branch deletions also retire previously transferred files inside exclusions.
It is replaced atomically under the sync lock and retains the union of owned
names after failure, allowing a retry to remove stale source without deleting
unknown private siblings. Initial migration reads only standalone Git metadata,
never a linked-worktree pointer or redirected/shared Git metadata. A legacy
pointer or nonempty checkout without known ownership refuses with `SAIL9003`;
use a fresh lane, or explicitly clean the destination under owner control while
preserving any needed build/private files. This is not an in-place migration of
unknown legacy source. Malformed ledger state refuses before source
mutation; do not discard the ledger while reusing a native checkout.

Sparse/skip-worktree, intent-to-add and submodule index entries refuse before
remote mutation. Stage or unstage intent entries and use a full ordinary
worktree. Source, index or HEAD changes during sync also refuse. A failed
transfer leaves no admitted Git metadata; an interrupted connection can retain
the owned `sail-sync.lock` on the host. Check that no sync is running before
removing that lock and retrying. Full local Git merge-operation state is not
exported; unmerged index stages and actual conflict files are preserved.

`scripts/perf-host.py up LANE [INSTANCE_TYPE]` asks EC2 for the instance type's
architecture and launches the matching Ubuntu 24.04 image: amd64 by default,
arm64 for a Graviton type such as `c7g.4xlarge`. Any other architecture is
refused before anything is created. `up` launches in `AWS_REGION` (default
`us-east-1`) and records the region in the lane's state before it creates the
key pair. `sync`, `run`, `ssh`, `extend`, `allow` and `down` then use the
recorded region, so a later shell need not export `AWS_REGION` again. `list`
covers the default region and every region a recorded lane names, and prints
each host's availability zone.

An `up` that fails before an instance exists, for example on
`VcpuLimitExceeded`, deletes the key pair, security group and local files that
run created and leaves nothing behind. If that cleanup fails, or the instance
was launched but never became ready, the lane's state is retained and
`scripts/perf-host.py down LANE` removes the rest.

`SAIL_PERF_MARKET=spot` makes `up` request a one-time spot instance that
terminates on interruption; the lane records `market=spot`. A refused spot
request is an ordinary failed `up` and leaves nothing behind.
`SAIL_PERF_SSH_CONFIG=/dev/null` passes `-F /dev/null` to every ssh and rsync
connection, including `up`'s readiness check, for shells whose ssh config is
unreadable (agent sandboxes). `up` records the setting with the lane, so later
`sync`, `run`, `ssh` and `extend` calls use it without the variable; a set
variable takes precedence. When `up` times out it prints the last ssh error.

`python3 scripts/test-perf-host-sync.py` exercises real Git and rsync with local
SSH transport. `python3 scripts/test-perf-host-up.py` and
`python3 scripts/test-perf-host-down.py` drive launch, regions and teardown
against a fake AWS CLI. All three are included in the workspace gate. See the
[source-sync record](validation/host-source-sync.md) for qualification scope.

### Perf fleets

`scripts/perf-fleet.py` (ADR 0191) runs many `perf-host.py` lanes as one fleet,
named `FLEET-1` to `FLEET-N`. Set `AWS_REGION` explicitly; prefer a region other
than `us-east-1`.

```sh
scripts/perf-fleet.py up kani-fleet 3 --type c7i.2xlarge   # spot, on-demand fallback
scripts/perf-fleet.py ship kani-fleet path/to/build         # same bytes everywhere
scripts/perf-fleet.py run kani-fleet jobs.jsonl --results out/ --setup 'CMD' --timeout 900
scripts/perf-fleet.py down kani-fleet                       # fails unless none is listed
```

- `up` checks the standard-family vCPU quota first. The `sail-automation` user
  cannot read service quotas, so the check reports the quota as unknown and
  proceeds unless `--vcpu-limit N` or `SAIL_FLEET_VCPU_LIMIT` gives one.
  `--market spot` and `--market on-demand` disable the fallback.
- `submit LANE NAME [--mem 12G] [--timeout S] [--grace S] -- CMD...` starts a
  detached job that survives disconnects. Each command runs in its own
  transient unit with `MemoryMax`, no swap, `timeout --kill-after` and
  `/usr/bin/time -v`. It always writes `rc`, `result` and `DONE` under
  `~/fleet/jobs/NAME`, even after an out-of-memory kill or a timeout. `status
  LANE` reports `ok` only for exit 0 with a successful unit. Otherwise it
  reports `oom`, `timeout`, `killed`, `failed`, `refused`, `running` or `died`
  (no marker and no running unit). `fetch LANE NAME DEST` copies the directory.
- `run` reads JSONL items `{"id": ..., "cmd": ...}`. Each result key is the id
  plus a digest of the command. Items are sharded longest prior time first
  (`--times FILE`, or earlier results in the results directory). Each lane's
  `--setup` runs once, and finished items are copied off at every poll. If a
  node is lost (terminated, spot-interrupted or unreachable past
  `--dead-after`), only its unfinished items move to idle lanes. Restarting
  the same `run` command resumes: collected items are skipped and items still
  running on live lanes are left alone. A second result for a key counts as a
  duplicate and fails the run. The results directory holds `events.jsonl`,
  `summary.json`, `times.json` and one directory per item.
- While `run` polls, it keeps every live lane alive `--heartbeat` minutes
  (default 120) past the latest poll. `extend FLEET MINUTES` does the same by
  hand.
- `helpers LANE` writes lane-private `ssh`, `scp` and `host` files under
  `~/.sail-perf/LANE.bin` (with `-F /dev/null`). Use those, never a wrapper
  shared between lanes; `down` removes them.
- `quiet LANE` configures a bare-metal lane such as `c7i.metal-24xl` for timed
  rows. It turns SMT and turbo off, fixes the frequency (`--freq-khz`, default
  2400000) and stops background timers, then verifies the result.
  `--quiet-pool` jobs then run one at a time on `--cpus` (default `0-15`) and
  NUMA node 0. Each one refuses to start if CPU time was stolen or other
  tasks are runnable. `quiet --dry-run LANE` prints the script. Benchmark
  harnesses alternate arm order themselves.
- The IAM user cannot create AWS Budgets or CloudWatch alarms, so there is no
  budget alarm; TTL self-termination, the heartbeat and `down` bound cost.

`python3 scripts/test-perf-fleet.py` runs the real job and runner scripts
against fake hosts, including a lost host and a restarted coordinator. It is
part of the workspace gate. The [fleet record](validation/perf-fleet.md) holds
the EC2 gate.

The e2e shell scripts need no GNU tools on macOS: fixture edits use portable
`sed`, and bounded steps use coreutils' `timeout` where it is installed or
`ci/timeout.py` (the same options and exit statuses, checked against GNU by
`ci/test-timeout.py`) where it is not.

Fixture waits must tolerate slow process starts. macOS assesses a freshly
written executable (a mock worker script, a copied binary) on its first exec,
and during a parallel `cargo nextest run --workspace` on a loaded Mac that has
taken over ten seconds, while a known executable or `sh SCRIPT` starts in
milliseconds. A wait that only guards against a hang therefore uses a bound of
minutes, and a bound that is itself under test must not include the start of a
new executable. A test that needs another package's binary supplies a stand-in
(Cargo builds `sail-bench`, for example, only when that package is selected)
and leaves checks of the real binary to that package's tests.

On a fresh Mac, configure the terminal used for validation under System
Settings → Privacy & Security → Developer Tools, following
[Nextest's macOS instructions](https://nexte.st/docs/installation/macos/).
Run `ci/run.py host` from that terminal. Nextest documents launch scanning
that can delay executables before their own code runs. Retain failed runs
and rerun the unchanged gate after configuring the development environment;
record the actual launch environment with the qualification results.

## Release performance matrix

`scripts/perf-matrix.py run` measures passing verification workflows. Both arms
must exit zero and retain the existing strict identity checks. A matching pair
of failed verifications keeps its observed exit codes and `same` identity,
but its performance row is invalid; failures are never dropped.

The matrix runs Vest with `--rlimit 100` on both stock and Sail, including
the untimed baseline and timed new checkout in the worktree scenario. An
unsuccessful baseline invalidates that scenario. Its default
limit reproduces VI-0032 and cannot qualify a passing-workload speed claim.
The ordinary conformance corpus retains that default-limit regression. The
matrix header records additional project flags in `extra_verus_args_by_project`.

## End-to-end phases

CI builds the release binaries once, then runs nine independent jobs. Each
job retains the existing ten-minute hard limit. The required `End to end`
aggregate accepts only nine successful results: failure, cancellation and a
skipped job all fail the aggregate. The one exception is a pull request that
changes only `docs/`, `book/` or top-level Markdown (`ci/change-scope.py`,
ADR 0195): then all nine phases must have been skipped.

Hosted CI runs on ready pull requests only; a draft runs nothing and its
run stays green until it is marked ready. Pushes to `main` run only the
cache-saving jobs, and only when dependency, toolchain, corpus or image inputs
change. `ci/test-completion.py` (part of the workspace gate) checks the scope
selection and both aggregates.

| `ci/local.py e2e PHASE` | Scope | Image |
|---|---|---|
| `legacy` | New projects, cold/warm output parity, JSON, MCP and portfolio | core |
| `output` | Edit-loop output, compile errors, partial verification, a seeded-mutation smoke, then (same warm targets) unchanged-call replay against stock and misses for edits, restored mtimes, touches, files, binaries, declared variables, dep-info inputs, the lockfile, fingerprints, JSON and partial scope | core |
| `flags` | Cargo/Verus invocation flags | core |
| `loader` | Loader-variable fallback | core |
| `managed` | Failing-first vstd reuse, complete receipts, jobs/MCP, missing evidence, edits, source-alias retargeting, prune and Cargo metadata | mcp |
| `managed-copies` | Own passing donor, two fresh workspace-member proofs, Current adoption and each project's own receipt reuse | core |
| `managed-native` | Own passing donor, fresh plain summaries, unchanged silence and same-PATH compiler replacement against Sail and stock | core |
| `scripts` | Generated includes, build scripts and declared environment inputs | core |
| `repair` | Repair CLI/MCP against the pinned prebuilt engine | core |

The two fresh-project phases each own their workspace, target directories,
daemon, private compiler wrapper and passing donor. They share no receipts or
compiled artifacts with other jobs. Their requested-target and vstd verdict,
cardinality, Current and publication-refusal assertions remain required.
Only `managed` invokes the real external Claude Code tool-listing check;
the ordinary MCP checks remain there too.

Every stock oracle runs `RUSTUP_TOOLCHAIN=<effective toolchain> cargo verus
verify`, the toolchain Sail selects for its own Cargo
([ADR 0058](decisions/0058-managed-builds-use-the-pinned-cargo.md)); Sail runs
without the variable, so its pinned selection is exercised. `ci/stock-toolchain.py`
prints it (the caller's `RUSTUP_TOOLCHAIN`, else the engine's pin) and fails
when the pin lacks `rust-src`, which the CI image installs.

`ci/local.py e2e` runs the complete union, including both extracted fresh-project
groups once using the already established managed donor, then the local-only
`extra` flag/workspace cases. Validate standalone `managed-copies` and
`managed-native` as well: their independent donor setup is an additional entry
path. No phase or assertion can be omitted to authorize a merge.

## Output failure evidence

`ci/test-output.py` retains selected failure observations outside its temporary
fixture. Set `SAIL_E2E_OUTPUT_OUT` to choose the destination; the default is
`target/e2e-output-evidence`. The index records the original test exit,
executable identity, retained byte hashes, refusals and incomplete captures.

Selection prioritizes the last command's streams and metadata, then newer
producer records, current source, other streams and older command snapshots.
At most 1,024 files, 8 MiB per file and 64 MiB total are retained, under the
existing 60-second collector deadline. Discovery retains only a bounded heap
of 1,025 candidate paths, including an overflow witness. Hitting a limit still
marks the capture incomplete; collector failure preserves the test's exit.
Modification times prioritize diagnostics only: they do not associate a
producer with a command or reconstruct stdout/stderr order.

`python3 ci/test-output-evidence.py` checks the real harness's exit handling with
controlled children and filesystem overflow/refusal fixtures, and pins the
loop's verifier calls and messages. It does not run Verus.
The [validation record](validation/e2e-output-evidence.md#priority-selection)
distinguishes these checks from real failed-run qualification.

## Managed timeout evidence

The managed fixture writes an operation record and a flushed progress line
before each bounded verification starts, then records its exit and elapsed
time. Verifications retain their 240-second child limit; the independent failing
stock oracle retains 300 seconds. These limits are unchanged by sharding.
Partial producer output is drained after owned process groups are killed.

Managed jobs request bounded fixture evidence on failure or cancellation.
GitHub's hard job timeout can bypass that upload step, so a missing artifact
does not locate the blocked command or establish a product failure. The original
containment cancellation and the revised layout's completed native scope are in
the [containment record](validation/dependency-store-fail-closed.md).

## Kani conformance

`ci/local.py conformance kani fast` (local-only, native Linux x86-64 or macOS arm64) compares
the experimental Kani backend, which runs Sail's Kani fork, with stock Kani run
twice per harness without Sail (installed on first use with
`ci/kani-fetch.py --bundle-pin engine/kani/bundle-<linux|macos>.json`; `--stock-runtime
DIR` names another copy), on the pinned projects in `corpus/kani-corpus.toml`,
each with its own CI arguments,
for `SAIL_KANI_ROUNDS` rounds (default 3) with `SAIL_KANI_JOBS` slots
(default 8), then runs the fault arm. `sail-conformance kani run` and
`sail-conformance kani fault` run the two parts alone; `--help` lists their
options. Parity and the named variance set are in
[ADR 0181](decisions/0181-kani-parity-and-outcomes.md), the harness, fault arm
and tiers in [ADR 0183](decisions/0183-kani-conformance-harness.md), and the
results in the [validation record](validation/kani-conformance.md). Stock
against the fork, the stage path, Cargo's build-directory hash, check order
(with `Check N:` numbers and failed-check order), CBMC's solver rounds and the
vtable-size description are mapped, and Sail's warm kept target may omit
build output; see [ADR 0184](decisions/0184-kani-run-modes.md) and the
[run-modes record](validation/kani-run-modes.md). Sail's integrity
supervisor's three driver-environment entries are mapped too
([ADR 0182](decisions/0182-kani-integrity-supervision.md)). Sail runs one
check at a time on a project's kept target, so with several slots a Sail run
waits for the others within its `--timeout-ms`; for the standard tier pass
`--timeout-ms 3600000` (Firecracker: `7200000` with `SAIL_KANI_JOBS=4`), as the
[supervision record](validation/kani-supervision.md#integrated-main-2026-11-28)
did. A run that waits longer is no claim (`SAIL6312`) and counts against the
harness.
After a runtime repin, delete the cached stock stage
(`kani-corpus/stock-stage-0.68.0-<host>` under Sail's cache): it links the
previous runtime's Rust prefix, and the harness and `sail-bench kani` refuse
it with `SAIL6321`.
Run the batch benchmarks on a native Linux validation host after
installing both the Sail Kani runtime and the pinned stock runtime
described above.

```sh
sail-bench kani cold --project arrayvec-pilot --jobs 8 --rounds 3 --out cold.json
sail-bench kani warm --project arrayvec-pilot --jobs 8 --rounds 3 --out warm.json
sail-bench kani history-replay --project s2n-quic-core --jobs 8 --commits 60 --out history.json
```

`cold` clears both target and replay state before every measured pair.
`warm` seeds both arms once and repeats the same request. `edit` appends a
different comment to `src/lib.rs` in a private checkout before each pair.
`history-replay` keeps each arm's target across an unmeasured seed and the
requested first-parent commits. It prepares each commit's dependencies
before timing and retains the actual lockfile with the sample. When a
commit has no tracked or corpus lock, the pinned Cargo generates one
before either arm runs. To reuse recorded inputs, set `--history-locks
DIR` with a `DIR/<commit>/Cargo.lock` for each untracked revision. Use
`--stock-runtime PATH` to select an existing copy of the pinned stock runtime.
The `ci-rerun` stock arm measures a fresh target. Its Sail row reports
`not-configured` until you provide the three [signed Kani CI inputs](kani.md#signed-ci-receipts)
and `--ci-cargo-home PATH`. With those inputs, the corpus checkout under
`--cache`, Sail cache and prepared Cargo home must use the writer's canonical
paths. Use `--ci-memory-max SIZE` for the writer's explicit memory budget.
The signed row requires a signer and passes `--no-store`. Any
fallback or check disagreement fails the row and retains both samples.
To check Linux compiler discovery against an installed archive or Cargo binary,
run `python3 scripts/test-kani-linux-cc.py /path/to/sail` on a native host.
Repeat inside a user namespace with the host root UID unmapped, first running
`sail engine install --backend kani` there, then add `--expect-fallback`.
The two locked fixtures exercise CBMC preprocessing, a Cargo dependency build
script, unchanged receipt eligibility and a failing assertion after an edit.

Native qualification uses [the W8 runner](validation/kani-signed-ci.md).

Both arms pass the project's recorded CI flags. Kani applies harness-specific
unwind attributes and its ordinary batch defaults.

Run order alternates after the seed. Each pair compares the batch exit,
per-harness outcomes and the complete native check inventory under the
named [stock/fork allowances](decisions/0187-kani-deterministic-output-fork.md).
The report keeps refused and different samples, and marks a row failed if
a sample or its seed fails. The private `evidence_directory` in the JSON
report contains timings, unedited outputs and the parity verdicts. See
[the native benchmark validation record](validation/kani-bench-batch.md).

### Kani cost policy

The big Kani rows take hours of native host time, so they run on this
schedule (owner direction):

| When | Run |
|---|---|
| Every Kani fix | The fast tier's small projects and the fault arm |
| Once per release candidate | The s2n-quic-core 60-commit history replay, and Firecracker conformance at `-j 8` |
| Once per release | Firecracker timing at `-j 8`, 3 rounds; never single-worker |
| When verdict, store or receipt code changes | Rerun the affected big-corpus rows |

Otherwise big-corpus results carry forward when the diff from their head
leaves that code unchanged; the
[qualification record](validation/kani-native-qualification.md) states each
head and why it still stands.

## Mutation suite

Both stock and managed commands explicitly use the pinned runtime's Rust
Cargo toolchain, including projects with a checked-in nightly override.
The run header records `cargo_toolchain`; attaching it to a release matrix
requires the same pin. This is a controlled comparison, not a claim that Sail
ignores a user's project toolchain in ordinary use.

The seeded mutation suite ([ADR 0063](decisions/0063-seeded-mutation-suite.md))
is both a soundness probe and the release benchmark's edit loop. Catalogues
live in `corpus/mutants/` (`<name>.toml` in the `corpus/edits.toml` format,
plus a `<name>.meta.json` sidecar); results are in the
[validation record](validation/mutation-suite.md).

| Catalogue | Unit | Generated with |
|---|---|---|
| `human-eval` | `human-eval-verus/tasks/lib.rs` (wrapped as a Cargo library) | `--project human-eval-verus --name human-eval --per-class 6` |
| `ironkv` | `verified-ironkv/ironsht` | `--project verified-ironkv --name ironkv --per-class 6` |
| `vest` | `vest/vest_lib` | `--project vest --name vest --per-class 6` |
| `capybarakv` | `verified-storage/capybaraKV/capybarakv` | `--project verified-storage --unit verified-storage/capybaraKV/capybarakv --name capybarakv --per-class 6` |

Project selectors use the corpus project name, which can differ from the
catalogue name: fetch HumanEval with
`sail-conformance fetch --tier fast --project human-eval-verus`.
The `fetch`, `run` and `engine` commands refuse unknown projects, explicit
projects outside the chosen tier and selections without runnable units with
`SAIL3017`. An empty selection establishes no conformance; unavailable coverage
is never counted as Same.

All use `--seed 20261020`. To make or extend a catalogue:

```sh
sail-conformance fetch --tier standard --project vest       # the pinned source
cargo xtask gen-mutants --project vest --name vest --seed 20261020 --per-class 6
# On native Linux x86-64 (the reference platform), with stock Verus installed
# (`cargo xtask fetch-verus`): three stock runs per mutant settle `expected`
# and drop mutants that vary, never compile or do not finish.
cargo build --release -p sail-solve -p sail-shim -p sail-bench
./target/release/sail-bench mutants oracle --catalogue corpus/mutants/vest.toml --jobs 4
```

Generation reads only the source text and is byte-identical for the same
seed, generator version and pin on macOS and Linux; the sidecar records the
generated catalogue's sha256. The oracle rewrites the catalogue in place,
keeping only settled mutants, and records every run in the sidecar. The
generator is `sail_verus::mutate`; xtask is its command line.

`cargo xtask gen-mutants --check` regenerates every catalogue in
`corpus/mutants/` from its sidecar (project, unit, seed, count), replays the
recorded oracle and fails unless the result equals the committed catalogue
byte for byte and the sidecar's generator fields match. It reads the fetched
sources from the corpus cache (`sail-conformance fetch`), or `--source
NAME=DIR` per catalogue; `ci/local.py conformance standard` and `deep` run it
after fetching. A catalogue whose generator changed must be regenerated and
settled again before the check passes. In CI, the generator's output is
pinned by a checked-in fixture crate,
`crates/sail-verus/tests/fixtures/mutate/`, whose catalogue must regenerate
byte for byte (`SAIL_BLESS=1 cargo test -p sail-verus the_fixture` rewrites
it after an intended generator change).

To run a catalogue (Sail's Verus from `SAIL_VERUS_BUILD`, or the CI image's
`SAIL_ENGINE_BUILD`; otherwise Sail's own lookup):

```sh
./target/release/sail-bench mutants run --catalogue corpus/mutants/vest.toml \
  --vstd-lock scripts/shipped-deps/Cargo.lock --rounds 3 [--per-class N] [--filter SUBSTR] --out ~/mut/vest --machine "EC2 c7i.8xlarge, us-east-1"
./target/release/sail-bench mutants report ~/mut/vest      # the tables again
```

Per round it keeps one working copy and one Sail cache, so one daemon serves
every mutant; stock `cargo verus verify` and `sail verify` run in the same
tree with separate target directories, alternating order. After the last
mutant the original is restored and verified ordinarily and with
`SAIL_MANAGED_FORCE=1`; Sail must match stock and its own cold result. The
command exits non-zero on any difference, false verified (a function stock
rejects that Sail reports verified), failed revert check or step that could
not run, and copies those steps' logs to `<out>/failing/`. Every sample is in
`<out>/samples.jsonl`; `report.md` has per-class medians, total and geomean
speedups with 95% bootstrap intervals, the cache hit share of solver lookups and the share of Sail runs with a
newly published retained-proof receipt.

Tiers: the e2e `output` phase (CI) ends with a smoke on a tiny local crate,
`ci/fixtures/mutation-smoke/lib.rs`, with four mutants of its catalogue
`smoke.toml` (`cargo xtask gen-mutants --file ci/fixtures/mutation-smoke/lib.rs
--name smoke --seed 1 --per-class 1`; `expected` settled from stock runs and
checked on every run). It runs the original, an unchanged re-run, each mutant
followed by a revert and a forced re-run, comparing each step's exit code,
stdout and stderr with stock's as the rest of `ci/test-output.py` does and
each step's per-function verdicts (`check_output`); reverts and the forced
run must get the original's answers. `ci/local.py conformance standard` ends
with two mutants per class of `human-eval` for one round;
`ci/local.py conformance deep` runs every catalogue for one round. Both are
local-only. Timings come only from a native
host (`ci/run.py bench mutants NAME ROUNDS`, three rounds for a release).

For release-product mutation measurements, pass `--vstd-lock release-out/deps/<bundle>/Cargo.lock` to both `mutants oracle` and
`mutants run`. Both arms then use the release's registry Verus crate versions;
workspace adjustments and the selected release lock are retained with the run.
Without that option, the suite keeps source-patched preparation for explicit
diagnostic runs. The standard and deep mutation probes use the registry lock,
matching the checked-in catalogues. The runner refuses an oracle from another
platform, stock release or preparation, or one with fewer than three runs.
Regenerate the stock oracle for the selected setup before measuring it.

With `SAIL_EXPLAIN=1`, the benchmark records the known optional publication
explanations separately using the exact production vocabulary and a canonical
positive u64 count (ADR0142). Each publication stage may occur once; repeated
stages, unknown reasons and malformed wording remain failures. All original
stderr is retained, and other verifier diagnostics remain exact.

Root-only JSON/time logging leaves vstd's product path intact. Both arms ask
Verus to suppress wall-time notices; the reader preserves all stderr. The
oracle must match protocol `roots-json-strict-2`, not merely the generator
version. Historical all-crate logging runs do not qualify this protocol.

A round fails if its daemon disappears or changes. Retained-proof share uses
newly published retained receipts; a run with no solver sessions alone is not
evidence of instant revert. Timeouts retain partial logs and stop descendant
processes, including when their original parent has already exited.

For changes that overlap managed input checks and receipt reads, also run
`python3 scripts/check-managed-retry.py SAIL_INSTALL NEW_OUTPUT_DIRECTORY` on a
native host. It removes only the selected receipt, mutates the proof during the
actual retry's Cargo cleanup, and requires a real failed proof with no Current
result. This is a local acceptance control, outside CI and timed benchmarks.

Real-project command clocks use the memory helper's monotonic spawn-to-child-
exit interval, for sampled and disabled controls alike. Sampler preparation,
completion inventory and teardown are outside that interval. The harness
removes its `SAIL_PERF_MEMORY` switch before starting the command, preserving
identical measured environments. Invalid timing is a retained failed sample.
Older reports retain their original clock method; compare matching methods.

The sampler's on/off controls prime the same initial process inventory before
command timing. On macOS the observer and its later `ps` children run at lower
priority after command spawn; the measured command keeps the caller's original
priority. The 50 ms process inventory and all RSS definitions are unchanged.
Native overhead qualification remains required; see the memory acceptance record.

Mac real-project measurements first run `scripts/perf-mac-quiet.py` and retain
`host-quiet.json`. A fresh one-second observation above 0.10 CPU cores refuses
measurement before samples begin. Headless macOS27 can leave audio/configuration
services busy; confirm a quiet host after establishing its console session and
allowing initial indexing to settle. Native hardware alone does not establish
an uncontended benchmark. See the memory acceptance record for actual limits.

The memory inventory runs in a separate process from the command waiter.
Inventory parsing therefore cannot hold the waiter's Python execution lock.
The command and waiter keep their original priority; on Mac only the observer
and its `ps` children receive lower priority. Sampling cadence and overhead
acceptance thresholds remain unchanged.

### Cargo compiler capture

Build both harness binaries with `cargo build --release -p sail-conformance
--bins`; `ci/run.py conformance` does this automatically. Cargo units retain
an `invocations/` directory beside their exact `stdout.txt` and `stderr.txt`,
with a `capture-check.json` explaining the aggregate stdout interleaving and
an independent `capture-errors` health record. Format 3 metadata retains both
requested and effective packed Verus channels, including their leading spaces.
Compiler logs use isolated owned directories through the product option helper.
Commands using `-` retain exact stdin in each record. Known hidden binary metadata
probes remain byte-exact; all generated probe ordinals, source bytes and outcomes
stay bound, even when their temporary instance labels differ.
Keep the entire directory when diagnosing `SAIL3018`, including incomplete
`.tmp` entries. Never remove an entry to retry comparison. The harness checks
compiler identities, every probe, complete stream multiplicity, structured
per-function stdout, exact per-invocation stderr, aggregate diagnostics and
exit codes. Direct Verus units use their ordinary whole-run comparison.
See [ADR 0113](decisions/0113-conformance-invocation-capture.md).

## Captured mutation-source corpus

The local-only `ci/run.py source-witness mutation-lexer` entry runs the strict
original/new source-token witness. Its owning acceptance runner supplies
`SAIL_MUTATION_LEXER_CORPUS`, a newline-separated inventory of captured Rust
source paths visible to the runner. Missing or empty inputs fail; they are not
optional skips. This witness compares token kinds and byte offsets without a
solver, and is kept separate from the pinned-Z3 solver tier. Compiler-image
callers must mount those frozen files and the inventory explicitly.
