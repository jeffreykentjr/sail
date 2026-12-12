# Error codes

Every error Sail reports carries a stable `SAILnnnn` code, printed as
`error[SAILnnnn]: …` or in a JSON `error.code`, `selection_error.code` or
`engine_fault.code` field. Scripts and agents may match on these codes.
`SAIL0899` and `SAIL0999` are internal errors: Sail reached a state it should
never reach. Report them with the full message and the command you ran. Sail
has stopped or fallen back without producing a wrong answer.

This page lists every code in the tools. A test
(`xtask/src/error_codes.rs`) fails when a code is used but not listed here, or
listed here but no longer used. Renamed and removed codes are listed in
`CHANGELOG.md`.

Human `sail verify` output is exactly what plain `cargo verus verify` prints:
Sail's explanatory `SAIL0003` (cache daemon unavailable), `SAIL3112`,
`SAIL3138` and `SAIL3146` lines appear there only with `SAIL_EXPLAIN=1`. `--output json`
results carry them in `notes`, and they stay on the stderr of JSON runs, jobs,
`watch` and MCP.

## Native temporal jobs

| Code | Meaning | Action |
|---|---|---|
| `SAIL4200` | Invalid worker protocol or payload identity | Submit the supported worker version and exact immutable input |
| `SAIL4201` | Invalid or incomplete temporal source closure | Supply unique relative module/configuration files and the explicit root |
| `SAIL4202` | Host-capable or unsupported temporal source | Use admitted pure native modules and operations |
| `SAIL4203` | Unsupported, malformed or lossy trace value | Supply complete, reversible ITF values in the admitted subset |
| `SAIL4204` | Native backend rejected or could not execute the model | Read the preserved native diagnostic; no model verdict is established |
| `SAIL4205` | Counterexample absent or failed independent replay | Treat the result as incomplete and retain the native evidence |
| `SAIL4206` | Success lacks complete exploration evidence | Increase explicit exploration bounds or address the native diagnostic |
| `SAIL4207` | Invalid simulation count or depth | Supply positive finite admitted limits |
| `SAIL4208` | Simulation evidence is absent or not exhaustive | Use concrete sampled traces; simulation does not establish a proof |
| `SAIL4210` | Worker input, execution or output failure | Inspect the bounded worker diagnostic |
| `SAIL4211` | Worker output exceeds its byte bound | Reduce requested evidence; truncated output is not a verdict |
| `SAIL4212` | Worker identity, lifecycle or protocol failure | Use the pinned worker and inspect the reported failure |
| `SAIL4213` | Worker response identity or native evidence does not match the request | Use the pinned worker; the response establishes no model result |
| `SAIL4214` | Duplicate JSON object member | Submit a unique field at every object depth |
| `SAIL4215` | Archive installation or prerequisite check failed | Check the selected platform/version, adjacent checksum, archive attestation, rustup and download access; existing installations are preserved |
| `SAIL4216` | Not one sampled trace, or the deciding trace alone, fits the worker response bound | Request a shorter depth; larger jobs keep the traces that fit instead of being refused |

## Command line (`sail`)

| Code | Meaning | What to do |
|---|---|---|
| `SAIL0001` | `sail serve` needs Unix sockets | Run the daemon on Linux or macOS |
| `SAIL0002` | Usage error: unknown command, option or missing value | Fix the command line; `sail help` lists commands |
| `SAIL0003` | Cannot start `sail-bench`, serve on the socket, or run the daemon. As a warning from `sail verify` (with `SAIL_EXPLAIN=1`, and a `SAIL0003:` note in `--output json`): the cache daemon is unavailable, so verification runs without the cache (same results) | `sail bench` is a contributor tool that is not in the release archives: build `sail-bench` from a Sail source checkout. Otherwise check that the socket path is free, writable and short enough (107 bytes on Linux, 103 on macOS; set `SAIL_CACHE_DIR` or `SAIL_DAEMON_SOCKET` to a shorter path). Run `sail serve` to see the daemon's own error |
| `SAIL0101` | Sail's Verus (the runtime built from Sail's Verus fork, which Sail runs for every verification and for `sail new`) is missing, does not match its pins, or its files changed. Sail never falls back to another Verus | Release archives bundle it under `engine/`: unpack the archive again and run its `bin/sail` without moving files out of the directory. In a source checkout, run `python3 ci/engine-artifact.py fetch --pin engine/verus/artifact-linux.json --cache ~/.cache/sail` (`artifact-macos.json` on macOS) or `cargo xtask build-verus-engine`. `sail engine status` shows what is wrong |
| `SAIL0102` | `sail-z3` not found next to `sail` | Reinstall so `sail` and `sail-z3` share a directory |
| `SAIL0103` | Cannot find the Z3 that Verus uses (Sail's Verus bundles the pinned Z3) | Reinstall Sail, or set `VERUS_Z3_PATH` |
| `SAIL0104` | Cannot create the fragility trace directory | Check free space and permissions in the temporary directory, or pass `--keep-traces DIR` |
| `SAIL0105` | Cannot run `cargo-verus` (fragility measurement or portfolio) | Check Sail's Verus with `sail engine status` |
| `SAIL0106` | Unknown `--output` format | Use `--output json` |
| `SAIL0107` | Cannot create a scratch directory for JSON output | Check free space and permissions in the temporary directory |
| `SAIL0108` | Warning: `SAIL_CARGO_VERUS` replaces Sail's Verus. This development override is not Sail's default mode, and its results are not checked against stock Verus | Unset `SAIL_CARGO_VERUS` |
| `SAIL0110` | Invalid portfolio or fragility options | Fix the options; a portfolio and a fragility measurement cannot be combined, and neither takes `--background` or `--engine` |
| `SAIL0111` | A portfolio attempt could not run or was cancelled | Re-run; the message names the failing step |
| `SAIL0112` | Cannot retain portfolio or fragility evidence | Check free space and permissions under the cache directory |
| `SAIL0113` | Not every requested target produced a result | Read the report's diagnostics; the scope was not verified |
| `SAIL0115` | Portfolio mode needs the pinned Z3 | Point `VERUS_Z3_PATH` at the pinned Z3 |
| `SAIL0116` | `bench/portfolio/report.py` cannot render the portfolio probe | Check the retained probe files it names |
| `SAIL0130` | `sail new`: the path already exists and is not an empty directory. Nothing was changed | Choose a new path, or empty the directory |
| `SAIL0131` | `sail new`: the package name (from `--name`, or the path's last component) is not one Cargo accepts | Pass `--name NAME` with ASCII letters, digits, `-` and `_`, starting with a letter or `_`, and not a Rust keyword, `test` or `vstd` |
| `SAIL0132` | `sail new` could not create the project: Sail's Verus's `cargo verus new` failed, or a file operation failed. Nothing is left at the path | Read the message, which includes `cargo verus new`'s own error; check permissions in the parent directory |
| `SAIL0201` | `sail watch` failed | Read the message; restart `sail watch` |
| `SAIL0301` | `sail mcp` cannot start | Read the message; check the cache directory |
| `SAIL0302` | `sail mcp` cannot read stdin | The MCP client closed or broke the pipe; restart it |
| `SAIL0401` | No daemon is listening (`sail status`) | Start one with `sail serve`; `sail verify` starts one on demand |
| `SAIL0501` | `sail cache verify` found bad cache files | Run `sail cache verify --remove`; a bad entry is only ever a miss |
| `SAIL0502` | `sail cache clear` needs confirmation | Pass `--yes` |
| `SAIL0503` | Cannot clear the cache directory | Check permissions |
| `SAIL0504` | `sail cache projects` cannot read its inventory or read/write its budget policy | Check permissions on `<cache>/projects` and `<cache>/project-budget.json`; replace an invalid policy with `budget --disable` or `budget --max-bytes N` |
| `SAIL0505` | `sail cache projects prune` cannot remove a workspace's directory | Check permissions; a later prune removes anything left over, and no run uses it |

## Shared cache tier

| Code | Meaning | What to do |
|---|---|---|
| `SAIL0601` | Cannot generate a signing key | Check the destination directory and free space |
| `SAIL0602` | Cannot write a key or trust file | Check permissions |
| `SAIL0603` | Cannot read a public or secret key file | Check the path and that the file is a Sail key |
| `SAIL0604` | Cannot remove a trusted key | Check permissions |
| `SAIL0605` | Some entries could not be published | Re-run `sail cache publish`; written entries remain |
| `SAIL0650` | HTTP shared-cache client error (connect, trust, token or response) | Check the endpoint, token, CA and trusted key files; a failed lookup is a miss, never a wrong answer |
| `SAIL0651` | HTTP shared-cache server cannot start or stopped | Check the bind address, store directory and `--behind-tls-proxy` for non-loopback binds |
| `SAIL0652` | Some remote publications failed | Re-run; completed uploads remain available |

## Jobs and the project service

| Code | Meaning | What to do |
|---|---|---|
| `SAIL0800` | The job service cannot start, or local jobs need Unix sockets | Read the message; check the socket directory |
| `SAIL0802` | Job RPC protocol error: malformed, oversized or incompatible frame, or an unexpected response | Use the same `sail` version for the CLI, MCP and daemon; restart the daemon after upgrading |
| `SAIL0803` | A job endpoint is already running on this socket | Use the running daemon, or stop it first |
| `SAIL0805` | Unknown job ID | Check the ID with `sail jobs list` |
| `SAIL0806` | Invalid project directory or arguments in a job submission | Pass an existing directory; arguments cannot contain NUL |
| `SAIL0807` | The daemon restarted before the job completed | Submit the job again |
| `SAIL0808` | The job failed, or its result could not be saved | Read the message; check free space under the cache directory |
| `SAIL0810` | Cannot start the job daemon on demand | Read the message; try `sail serve` directly |
| `SAIL0811` | `sail jobs` usage error | Fix the command line; see the usage text |
| `SAIL0812` | Managed jobs need UTF-8 environment names and values | Remove or fix the non-UTF-8 variable |
| `SAIL0813` | An MCP job tool failed | Read the message; the CLI equivalent shows more detail |
| `SAIL0814` | A result exceeds the RPC size limit | Read the retained files in the private job store |
| `SAIL0815` | The job service is stopping or its queue is full | Retry later |
| `SAIL0816` | A retained result no longer matches its seal | Re-run the job; the stored output was changed or damaged |
| `SAIL0899` | Internal error in the job service | Report it with the message |

## Proof events, evidence and baselines

| Code | Meaning | What to do |
|---|---|---|
| `SAIL0902` | The proof event stream has a gap, or a cursor is invalid | Resume from a valid cursor; the final result stays authoritative |
| `SAIL0903` | No interactive proof stream for this job, or the endpoint does not support proof contracts | Use `--engine interactive`, or upgrade the daemon |
| `SAIL0904` | The requested target, function or obligation evidence is missing or ambiguous | Wait for the job to complete, or name the exact target and function |
| `SAIL0905` | Invalid, duplicate or unreadable baseline | Use a new name of 1–80 letters, digits, `.`, `_` or `-` |
| `SAIL0906` | Usage error in `explain`, `compare`, `baseline` or `--engine` | Fix the command line |
| `SAIL0907` | An MCP proof tool failed | Read the message |
| `SAIL0908` | `sail report` cannot read its input, the input is not a version-2 `sail-project-result` document, or the report cannot be written | Pass the document `sail verify --output json` printed (or `sail jobs result JOB --output json`'s `result`), from the same Sail release |
| `SAIL0930` | The `actual_work` research observer cannot validate its arguments or complete current-run evidence | Pass a successful Current result and its matching retained run directory; missing or damaged evidence cannot count as zero solver work |
| `SAIL0945` | The contributor cvc5 fixture rejected its pin, archive, executable or notices | Restore the exact pinned cvc5 asset and an absent destination |
| `SAIL0944` | `ci/engine-artifact.py` rejected the engine pin or artifact | Fix `engine/verus/fork.toml` or the runtime artifact it names |
| `SAIL0999` | Internal error in the proof stream | Report it with the message |

## SMT-LIB and the solver shim (`sail-z3`)

| Code | Meaning | What to do |
|---|---|---|
| `SAIL1001` | Malformed SMT-LIB input (internal parsing; the shim still forwards the bytes unchanged) | Report it if it appears in output |
| `SAIL2001` | `VERUS_Z3_PATH` is not set | Point it at the pinned Z3 |
| `SAIL2002` | `VERUS_Z3_PATH` cannot be resolved | Fix the path |
| `SAIL2003` | `VERUS_Z3_PATH` points at `sail-z3` itself | Point it at the real Z3 |
| `SAIL2004` | Cannot start or keep track of the solver | Check the Z3 binary; re-run |
| `SAIL2005` | After a cache fallback, the pinned solver's replay differs from a reply already served from the cache; the session stops with exit status 1 | Clear the cache (`sail cache clear`) and re-run; report it if it recurs |

## Verus runs and corpus tooling (`sail-conformance`, `sail-bench`, `cargo xtask`)

| Code | Meaning | What to do |
|---|---|---|
| `SAIL3001` | No cache directory: none of `SAIL_CACHE_DIR`, `XDG_CACHE_HOME`, `HOME` is set (also reported by `sail verify`) | Set one of them |
| `SAIL3002` | Cannot read or parse the toolchain pins | Restore `corpus/toolchain.toml` |
| `SAIL3003` | No pinned Verus asset for this host, or it is not installed | Run `cargo xtask fetch-verus` |
| `SAIL3004` | Unknown Verus release | Use the primary or a secondary release in `corpus/toolchain.toml` |
| `SAIL3010` | Unknown corpus tier | Use `fast`, `standard` or `deep` |
| `SAIL3011` | Cannot read or parse a corpus file | Fix the file named in the message |
| `SAIL3012` | Cannot list a corpus directory | Check the path |
| `SAIL3013` | The corpus was validated against a different Verus pin | Re-validate the corpus or use the matching pin |
| `SAIL3014` | `git` failed while fetching a corpus project | Check network access and the pinned revision |
| `SAIL3015` | Unsupported corpus build settings | Fix the project entry in the corpus file |
| `SAIL3016` | Cannot patch a workspace manifest to the pinned Verus source | Check the project's `Cargo.toml` |
| `SAIL3017` | Unknown project, project outside the selected tier, or no runnable corpus units | Use an exact name from `corpus/corpus.toml`, its required tier and a filter that selects runnable units |
| `SAIL3018` | Compiler capture is missing, incomplete, corrupt or cannot explain aggregate stdout | Retain the complete output/capture directory and investigate; never treat this as a verification pass |
| `SAIL3020` | Cannot prepare or start a Verus run | Check the scratch directory and the Verus install |
| `SAIL3021` | The timing wrapper failed to run Verus | Check the Verus install |
| `SAIL3022` | A Verus run exceeded its limit or its scratch copy failed | An infrastructure error, never a verdict; re-run or raise the limit |
| `SAIL3030` | Shim not found, or a Verus log directory cannot be read | Build `sail-shim` or pass `--shim` |
| `SAIL3040` | Missing or incomplete Verus source build | Run `cargo xtask build-verus-source` |
| `SAIL3041` | Cannot find the toolchain sysroot for a source build | Install the Rust toolchain Verus pins |
| `SAIL3042` | A `rust_verify_test` binary cannot list its tests | Rebuild the source build |
| `SAIL3043` | Another process owns the source build | Wait for it, or remove a stale lock |

## Managed verification (`sail verify`, jobs, watch, MCP)

| Code | Meaning | What to do |
|---|---|---|
| `SAIL3100` | `sail verify` cannot run this project: Sail's Verus is missing (the message then carries `SAIL0101`), or managed state cannot be set up | Read the message; `cargo verus verify` runs the project without Sail |
| `SAIL3101` | Cannot read managed state | Check permissions under the cache directory |
| `SAIL3102` | Cannot write managed state | Check free space and permissions |
| `SAIL3103` | `cargo metadata` failed | Fix the error Cargo reports |
| `SAIL3104` | Cannot identify the toolchain, or the target stayed in use past `SAIL_MANAGED_LOCK_WAIT_SECS` | Check the Rust and Verus installs; wait or raise the limit |
| `SAIL3105` | Cleaning the edited package failed | Fix the error Cargo reports |
| `SAIL3106` | Cannot run Cargo or capture its output | Check the Cargo install |
| `SAIL3107` | Verification produced no complete or unambiguous proof observation for a Cargo target | Re-run; the result is not reused |
| `SAIL3108` | No Current run is recorded for this project and settings | Verify once; later reads can then be Current |
| `SAIL3111` | The managed adapter failed (solver capture, receipts or Cargo wrapper) | Read the message; re-run |
| `SAIL3112` | A setup managed verification cannot bind to a proof receipt: `--target-dir`, Verus `--log` options, `--no-verify`, `-v`, `--message-format`, `--sysroot`, tests, benches or examples, Cargo `--config` or configuration Sail cannot identify, `RUSTC_WORKSPACE_WRAPPER`, a loader variable (`LD_LIBRARY_PATH`, `LD_PRELOAD`, `DYLD_*`), or no target with `verify = true`. A note from `sail verify` (human output only with `SAIL_EXPLAIN=1`), a job, `watch` or MCP: the run is verified as plain `cargo verus verify` verifies it, in the project's own Cargo target, without proof reuse; a job's project result (and, for a loader variable, `--output json`'s) carries `no_reuse` and a `SAIL3112:` note and is never `current`. Still an error from `--engine interactive`, which verifies a loader-variable run inside managed verification without reuse | Nothing. Remove the setting to get proof reuse |
| `SAIL3114` | Inputs could not be confirmed unchanged; the result is not Current. The note names each failing check in parentheses (see [freshness](freshness.md#why-a-result-is-unknown)), and the `currentness-decision` job event carries the same `reasons` | Re-run for a current result |

## Interactive engine (`--engine interactive`)

| Code | Meaning | What to do |
|---|---|---|
| `SAIL3120` | The engine is not installed, does not match its pin, or the request is invalid | The message says what is missing or mismatched. Release archives bundle the engine under `engine/`, so from a release install this means the unpacked directory is damaged or incomplete: unpack the archive again and run its `bin/sail` without moving files out of the directory. Sail validates an engine in the Sail cache (`<cache>/verus-src-build/`) first. With matching validated manifests, ordinary verification uses the archive copy beside its proof. Remove a stale cache installation or explicitly select the bundled runtime with `SAIL_VERUS_BUILD`. In a Sail source checkout, build it with `cargo xtask build-verus-engine` (no credentials needed) or download the prebuilt runtime with `python3 ci/engine-artifact.py fetch --pin engine/verus/artifact-linux.json --cache ~/.cache/sail` (`artifact-macos.json` on macOS); or run `sail engine install --from PATH`. Repairs need one exact crate-qualified function |
| `SAIL3122` | The selected function was not found, or not exactly once | Name the exact function |
| `SAIL3123` | The engine faulted; the result is from stock Verus and accepts no repair | Use the stock result; report the fault if it repeats |
| `SAIL3124` | A target needs a Verus feature the engine is built without (for example `singular` for `by(integer_ring)`); it was verified by the configured stock Verus and accepts no repair | Use the stock result, or stock `sail verify`; see [Verus features the engine lacks](proof-repair.md#verus-features-the-engine-lacks) |
| `SAIL3130` | Note: a dependency (such as vstd) was verified by a run in another workspace and placed in this new project from Sail's [dependency store](decisions/0045-dependency-store.md) | None; plain Cargo-Verus would have verified it in this run, and its recorded report is the one shown |
| `SAIL3131` | Warning: a dependency store entry is damaged (its checksums or digests fail), so it was ignored | None; the dependency is verified normally. Delete `<cache>/dependency-store/` if the warning repeats |
| `SAIL3132` | Research note: a complete dependency proof was replayed at the vstd compiler boundary, with its original establishing invocation | The unselected [compiler-boundary experiment](validation/vstd-compile-boundary.md) records whether the proof was established locally or in a release build; this does not enable the quarantined native-artifact store |
| `SAIL3134` | Research dependency recording is incomplete, or checked restoration could not remove a partial output | Read the specific message. Incomplete recordings are unusable; a partial-restoration cleanup failure requires a fresh owned target |
| `SAIL3135` | Both compiler-reuse research switches are enabled; this combination is unsupported and refused before setup or child execution | Unset either `SAIL_VSTD_BOUNDARY_RESEARCH` or `SAIL_RETAINED_CONTENT_RESEARCH`; see the [integration limits](validation/proof-reuse-integration.md) |
| `SAIL3136` | Note: ordinary retained reuse (instant revert) is off because the valid engine in use is not the runtime Sail's ordinary reuse is qualified with on this platform (its manifest digest differs). Verification is unaffected | None for verdicts. Use the pinned runtime (`engine/verus/artifact-linux.json` or `artifact-macos.json`) to get instant revert; see [instant revert](validation/instant-revert.md) |
| `SAIL3137` | Note: the release ships a preverified vstd proof, but Rust's pinned toolchain (`pins.verus.rust_toolchain`, currently `1.99.1`) is not installed with `rust-src`, so managed verification ran the default Cargo and verifies vstd again ([ADR 0058](decisions/0058-managed-builds-use-the-pinned-cargo.md)). Verification is unaffected; Sail installs nothing | Run the command the note names, `rustup toolchain install 1.99.1 --profile minimal --component rust-src`, to use the shipped proof |
| `SAIL3138` | Note: the release ships a preverified vstd proof, but it did not apply to this new target, so the run verified vstd itself. The note names the first reason found: a `RUSTC_WRAPPER`-style variable; a Cargo configuration or flags variable that can change compilation; a vstd that is not from crates.io; an `LD_`/`DYLD_` variable; an unnameable Cargo home or target path; missing standard-library source for its diagnostics; Verus flags after `--` that reach vstd, other than one raised `--rlimit` ([ADR 0060](decisions/0060-shipped-vstd-under-a-raised-rlimit.md)), or a `--rlimit` below the default 10; extra components (such as `rustc-dev`) on the pinned toolchain, whose libraries rustc can load ([#264](https://github.com/jeffreykentjr/sail/issues/264)); vstd dependency versions that differ from the shipped build's; another installed toolchain or Verus; a vstd dependency unit that did not establish this run's compiler provenance, named with a stable reason code such as `lookup-unproduced` or `graph-unestablished` ([#563](https://github.com/jeffreykentjr/sail/issues/563)); or an otherwise unclassified lookup mismatch, diagnosed with `SAIL_SHIPPED_TRACE=DIR` rather than attributed to dependencies. Verification is unaffected, and output is otherwise unchanged. Printed in human output only with `SAIL_EXPLAIN=1`; always in `--output json` notes | Remove the named cause to use the proof, for example `rustup component remove rustc-dev --toolchain 1.99.1`, or pass `--fwd-verus-args-to roots` before `--` to keep Verus flags off vstd. When Cargo resolved vstd's dependencies differently, the note names each differing package and, when that covers every difference, the exact `cargo update -p … --precise …` commands and the vstd feature edit (enable its default features) that align the lock. The shipped proof and instant revert need the feature edit as well as the commands; Sail never changes the project itself. Another vstd release, other vstd features (such as `allow_panic`) or a non-crates.io dependency cannot use it ([#237](https://github.com/jeffreykentjr/sail/issues/237), [#238](https://github.com/jeffreykentjr/sail/issues/238)) |
| `SAIL3139` | The selected Cargo version is outside the qualified build-script input protocol (Cargo 1.93.0 to 1.99.1, [ADR 0084](decisions/0084-qualified-cargo-range.md)). Ordinary verification falls back (`SAIL3112`) to plain Cargo freshness and solver caching, without proof receipts. JSON remains a project result marked Unknown with `no_reuse`; the interactive engine reports the error | Select a qualified Rust toolchain, for example in the project's `rust-toolchain.toml` or with `RUSTUP_TOOLCHAIN=1.99.1 sail verify`, to enable receipt reuse; unset `CARGO` if it explicitly names another binary |
| `SAIL3146` | Note: optional retained-content publication may name its actual admission/storage stage, with repeated operations aggregated. These diagnostics have native Linux qualification (ADR 0139). Note: instant revert (automatic retention) did not apply to this run. The note names why: the dependency profile is not one of the qualified profiles (with the first mismatch, for example a vstd dependency version that belongs to the profile with vstd's default features); every selected target compiles in less than 16 times its measured retention, so retention would cost more than it saves; the target's earlier verified revision was evicted from the retained arena (its revision or byte limit); or the run rebuilt the build-script packages (named) because the target's build-script records were missing, so their dependents cannot be retained. Verification is unaffected. Printed in human output only with `SAIL_EXPLAIN=1`; always in `--output json` notes | None for verdicts. To get instant revert, align the named dependency difference (see `SAIL3138`'s commands, including enabling vstd's default features). A cheap target needs no action. See [instant revert](instant-revert.md) |

## Portfolio and solver libraries

| Code | Meaning | What to do |
|---|---|---|
| `SAIL5001` | A solver process could not be started or driven | Check the Z3 path |
| `SAIL5101` | A portfolio file or directory cannot be read | Check the path |
| `SAIL5102` | Invalid portfolio options | Fix the options, for example a non-zero number of configurations |
| `SAIL5103` | A diagnostic Z3 trace is unsupported, malformed, incomplete or exceeds its bounds | Retain the original capture; use the pinned producer and complete bounded trace, without treating missing measurements as zero |
| `SAIL5104` | Original diagnostic check/session descriptions are unavailable, inconsistent, ambiguous or over budget | Preserve original timing/AIR/session records; do not select a guessed replay input |

## Raw SMT runtime

| Code | Meaning | Action |
|---|---|---|
| `SAIL6101` | Invalid runtime configuration, request, limits or unsupported SMT command/option | Read the specific `kind` and message; submit a supported version-one request with positive bounded limits |
| `SAIL6102` | Backend unavailable, incomplete execution or response integrity failure | Inspect the structured result; install the existing pinned Sail runtime if unavailable, or address the recorded cancellation, timeout, output or process failure |
| `SAIL6103` | The `--dive` executable reports a different D.I.V.E. release than the one Sail links | Install the named release (`cargo install dive-cli --locked --version VERSION` or the D.I.V.E. release archive) and pass that executable |
| `SAIL6201` | Runtime transport framing, ownership, overload, cancellation or service failure | Check the structured category and endpoint permissions; restart the existing Sail daemon when it lacks the runtime endpoint; no direct solver fallback occurs |

## Benchmarks (`sail-bench`)

| Code | Meaning | What to do |
|---|---|---|
| `SAIL7001` | Usage error, or not the frozen repair catalogue | Fix the command line or catalogue path |
| `SAIL7002` | Cannot read or write a benchmark file | Check the path |
| `SAIL7003` | A trace line is not a valid trace record | Re-capture the trace |
| `SAIL7004` | The solver could not be started or driven | Check the Z3 path |
| `SAIL7005` | Results could not be serialised | Report it |
| `SAIL7101` | Repair gate: an invocation failed, timed out or was not recorded | Read the sample's stderr under `--out` |
| `SAIL7102` | Repair gate: full evidence was not Current | Re-run on an idle host |
| `SAIL7103` | Repair gate: more than one compiler driver per batch | Investigate the batch |
| `SAIL7104` | Repair gate: not a real source-engine batch | Check the engine install |
| `SAIL7106` | Repair gate: outcome differs from the catalogue | Investigate the cycle |
| `SAIL7107` | Repair gate: M6 and M7 full outcomes differ | Investigate the pair |
| `SAIL7108` | Repair gate: too few complete rounds | Run more rounds |
| `SAIL7109` | Repair gate: median speed-up below the target | A failing result; record it |
| `SAIL7110` | Repair gate: invalid M6 baseline sample | Read the baseline's stderr |

## Contributor proof checking

| Code | Meaning | What to do |
|---|---|---|
| `SAIL9002` | Direct stock-Verus acceptance-model check refused an identity, inventory, scope, evidence or mutation-control check | Read the failed control, use the exact committed proof inventory and validated stock archive/runtime, and rerun the complete checker. A refusal never establishes a proof. |

## Native benchmark host helper

| Code | Meaning | What to do |
|---|---|---|
| `SAIL9001` | `scripts/perf-host.py down` could not verify termination or complete resource cleanup; recorded lane files are retained | Read the AWS error, refresh authentication or permissions as needed, then retry the same `down LANE`. A failed `up` reports it when its own cleanup could not finish; the same retry applies. A successful waiter must also be followed by a confirmed terminated/absent instance before resource deletion |
| `SAIL9003` | Native host source sync could not freeze or transfer consistent source/index/HEAD inputs and standalone Git metadata | Read the error and retry from a stable full worktree. Unsupported index states refuse before transfer. After an interrupted connection, check that no sync is running before removing the owned remote `sail-sync.lock` and retrying. A failed sync is not a qualified source checkout. |

`SAIL3134`: the disabled retained-content experiment could not remove a
partially restored output. The attempt refuses; do not treat it as a cache miss
or reuse a receipt. A fresh owned target is required before retrying.

## Standalone Verus files

| Code | Meaning | Action |
|---|---|---|
| `SAIL3150` | Standalone setup, input observation or job protocol is unsupported or unavailable | Read the named input or setup error; restart an older daemon when requested |
| `SAIL3151` | Fresh standalone verification could not establish complete input coverage for a reusable Current proof | Read the verifier verdict and diagnostics; unsupported observations run fresh without receipt reuse |
| `SAIL3160` | A legacy requirement-attribution operation or stored attribution is invalid or unavailable | New attribution requests are retired with `SAIL3161`; submit ordinary jobs without requirement tags and keep intent tracking outside Sail. See [requirement attribution retirement](requirement-assurance.md) |
| `SAIL3161` | The requested requirement-attribution entry point was retired in Sail 0.3.0, or a retained job record or baseline was written by a neutral source job, which Sail 0.2 offered and 0.3.0 removed. It stays listed, but it is never read as verification evidence | Submit ordinary jobs without requirement tags; retain intent tracking outside Sail. Verify a neutral source again as ordinary Verus input. Sail 0.2.0 can still read the record |

## Verus mutation campaigns

| Code | Meaning | Action |
|---|---|---|
| `SAIL3170` | Campaign bounds exceed the supported inventory, copies, repetitions or wall-time limits | Use 1–10000 mutants, 1–8 copies, 2–20 repetitions and 1–86400 seconds |
| `SAIL3171` | An owned campaign source copy cannot be captured, created or patched coherently | Inspect the retained source/error; use a readable workspace without source symlinks and retry from a new plan |

## Experimental Kani decoder

| Code | Meaning | What to do |
|---|---|---|
| `SAIL6301` | Experimental Kani export admission refuses incomplete, contradictory or unsupported native records | Preserve original output/export and exact tool versions; no bounded result or reusable proof is established |
| `SAIL6303` | Development runtime tool-payload authentication refuses modified, unsupported, unreadable or excessive trees | Preserve the original immutable tool inputs; no execution, bounded result or reusable proof is established |
| `SAIL6302` | Original Kani Rust payload fixture admission refuses incomplete, modified or unsupported inputs | Preserve original archives and inventory; use the exact pinned immutable payload. This does not establish backend execution or proof authority |
| `SAIL6304` | Development original Kani driver attempt is invalid, cancelled, incomplete, excessive or unsupported | Preserve the partial raw captures; no bounded result, currentness or reusable proof follows |
| `SAIL6305` | Development original Kani/Rust payload installation refuses an invalid, changed, incomplete or unsupported input or destination | Preserve original archives; use a new destination under a private immutable parent. No backend, currentness, proof or reuse authority is established |
| `SAIL6308` | `sail engine install --backend kani` found no `python3` of version 3.11 or newer; its setup scripts need `tomllib` (macOS's Command Line Tools ship 3.9) | Put Python 3.11 or newer first on `PATH` as `python3`, from python.org or Homebrew, and rerun the install |
| `SAIL6307` | A bounded-evidence record's tier, strength, sufficiency, witness, integrity or provenance contradicts its outcome (internal groundwork, ADR 0185) | Report it as a Sail bug with the record; no bounded result is established |
| `SAIL6310` | An experimental multi-harness Kani run's run-level records disagree: producer, summary, process exit, textual verdict counts or harness inventory (ADR 0186) | Preserve the capture directory; no harness of that run has an admitted result |
| `SAIL6311` | The sealed Kani tool manifest is missing, unreadable, differs from the embedded pins, or a listed tool file was added, removed or changed (ADR 0186) | Sail falls back to full authentication and reseals; a changed tool byte then refuses with `SAIL6303`. Rerun `sail engine install --backend kani` if it persists |
| `SAIL6312` | The kept per-project Kani target is not a private directory owned by this user, or another Sail Kani run held it for the whole timeout | Wait for the other run, or remove the reported target directory; it holds only regenerable build output |
| `SAIL6313` | Harness discovery from the run's `kani-metadata.json` files disagrees with its export: a GOTO path outside the kept target, a harness without codegen metadata or with two records, or a harness the run did not report (ADR 0186) | Preserve the capture and target; no harness of that run has an admitted result |
| `SAIL6314` | Two selected crates each define a Kani harness of this name. Kani 0.68.0's export keys a harness's results, CBMC, error and property records by name alone, so neither harness's result can be attributed (#853) | Both harnesses are reported with their crates and no admitted result; the rest of the run keeps its results. A single-harness run of the name refuses, naming the crates. Select one crate with `-p` for a result |
| `SAIL6340` | Integrity supervision gives a Kani harness no claim: a `cbmc` or `goto-instrument` process timed out, ran out of memory, ended by a signal or with an inconsistent exit, left processes behind, produced incomplete output, or has missing or unsupervised evidence (ADR 0182) | Read the reasons; preserve the capture's `supervision/records`. Raise `--harness-memory-max`, `--memory-max` or `--timeout-ms` if the harness ran out of memory or time. Nothing is reported as verified |
| `SAIL6341` | The Kani integrity supervisor `sail-kani-supervise` is not installed beside `sail`, or a run's supervision directory or scope could not be set up | Install `sail-kani-supervise` next to `sail` (`cargo install sail-solve` does); no harness of the run was checked |
| `SAIL6342` | Memory supervision is unavailable: no user systemd manager, no `systemd-run`, or no cgroup delegation (ADR 0182) | Exit, signal, output and deadline are still supervised. For memory limits, run on a host with a user manager (`loginctl enable-linger` without a login session) |
| `SAIL6343` | A `--memory-max` or `--harness-memory-max` size is not a positive number with an optional `K`, `M`, `G` or `T` suffix | Pass a size such as `32G` or `1536M` |
| `SAIL6344` | The Kani tool supervisor was run outside Sail without its real-tool directory, or failed internally | Run Kani checks through `sail verify --backend kani`; report a persistent failure as a Sail bug with the capture |
| `SAIL6350` | Invalid Kani result-store options | Give `--store-max` a positive size or use `--no-store` on its own |
| `SAIL6360` | The local Kani receipt store (`<cache>/kani/receipts/kani-v1`) is not a private directory owned by this user (ADR 0189) | The run proceeds without receipts. Remove the reported directory or fix its owner and mode; it holds only regenerable results |
| `SAIL6361` | Sail could not authenticate a Kani run's input closure, for example because of incomplete compiler dep-info, unobserved reads by a custom build script or proc macro, a Cargo configuration `include`, or a workspace member unit whose freshness Cargo cannot establish (ADR 0189) | Sail executes the real tools and retains the refusal reason |
| `SAIL6362` | A Kani run's results were not stored as a receipt because a harness has no completed, supervised result (a timeout, out-of-memory, crash or other no-claim), or the run was cancelled (ADR 0189) | Nothing to do: no-claims are never stored, so the next run checks those harnesses again |
| `SAIL6363` | A Kani run's results were not stored as a receipt because an input outside the kept target changed after the run started (ADR 0189) | Nothing to do: the next run checks the current files and stores its receipt |
| `SAIL6364` | A Kani receipt could not be written, or a stored receipt could not be replayed (damaged capture, unreadable record); the real tools ran instead (ADR 0189) | Check free space and the store's permissions; a damaged receipt is replaced by the next clean run |
| `SAIL6365` | A Kani run could not be keyed for receipts: `cargo metadata --no-deps --offline` failed in the project, or a request input could not be read (ADR 0189) | Nothing to do for the run, which executes the real tools; fix the manifest error that `cargo metadata` reports |
| `SAIL6366` | A default-mode Kani run used `--randomize-layout`, which no stock Kani conformance entry covers, so it read and stored no receipt and no result-store entry | Nothing to do: the real tools ran. Use `--solver-policy remembered-best` for store-backed reuse with this option |
| `SAIL6370` | Incomplete Kani CI configuration or unreadable, invalid or unsafe trusted public key (ADR 0190) | Set all three Kani CI variables with the trusted public key in Sail keygen format. Sail checks live |
| `SAIL6371` | Kani CI bundle is missing, malformed, signed by a different key, has damaged original captures or uses an unsupported supervised solver route (ADR 0190) | Restore a valid signed bundle. Sail checks live |
| `SAIL6372` | The Kani CI scope, exact request or source closure differs from the reader (ADR 0190) | Check the fixed paths, runtime, arguments and source inputs, or publish a receipt for the new inputs. Sail checks live |
| `SAIL6373` | Experimental publication could not authenticate a local Kani receipt, load the private signing key or write the new bundle, or the Kani cache action refused its inputs or a publish outside a protected branch push (ADR 0190) | Publish a completed local receipt on the trusted runner using a private Sail keygen secret file and a new destination; give the action a valid key, slot and branch, and save only from a protected branch push |
| `SAIL6380` | Invalid experimental Kani solver policy | Use `--solver-policy remembered-best` or omit the flag for ordinary solver selection |
| `SAIL6381` | The selected solver's authenticated route, positional GOTO bytes or checks differ from the bound inputs or the prior measurement | Preserve both measurement keys, the original export and the CBMC supervision record. The run has no admitted result |
| `SAIL6320` | Kani conformance corpus file is unreadable or malformed, or a selected project is unknown or in another tier (contributor tool, ADR 0183) | Fix `corpus/kani-corpus.toml` or the selection; no conformance result was produced |
| `SAIL6321` | Kani conformance could not prepare a project: checkout, lock file, dependency fetch or harness discovery failed | Read the message; a project the shared argv cannot build is reported as blocked, not compared |
| `SAIL6322` | Kani conformance could not run an arm: a directory, process or capture was missing | Infrastructure error, never a conformance result; rerun after fixing the host |
| `SAIL6330` | An experimental Kani pass-through option, unstable feature, solver or value is not admitted (ADR 0184) | Use the options listed in the [Kani guide](kani.md); a project's own `[package.metadata.kani]` features need no option. No run started |
| `SAIL6390` | Experimental MCP `kani_verify` refused request arguments, could not run Kani or received no admissible bounded report | Check the native runtime, exact harness names and returned CLI diagnostic. The call carries no claim. |
| `SAIL6391` | Experimental MCP `kani_health` received invalid arguments or the capture is absent from its session history | Supply a retained capture from this server's `kani_verify` reply. |

- `SAIL6306`: experimental Kani CLI/setup refusal; use exact harness names, a prepared Cargo home and the pinned native runtime (Linux x86-64, or macOS arm64 once its bundle is pinned).
