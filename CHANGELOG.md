# Changelog

All notable user-visible changes are recorded here. The project follows
semantic versioning once the API is published.

## Unreleased

### Planned with D.I.V.E. 0.3 (#805)

These symbolic-check features need D.I.V.E.'s symbolic worker, which D.I.V.E.
0.2.0 does not ship. They are not part of the next release: when a release
renames this section, this subsection stays under a fresh Unreleased heading
until it ships with D.I.V.E. 0.3.

- Recheck [source induction across edits](docs/design/symbolic-check.md#recheck-source-induction-across-edits) with a fresh Dive proof worker and optional authenticated obligation reuse.
- Recheck [one named TLA+ invariant](docs/design/symbolic-check.md#recheck-one-named-state-invariant-across-edits) across edits with a portable Dive predicate. Each proof names its scope and records transition obligations.
- Named temporal checks can repair a rejected candidate in the same worker process as the induction attempt.
- `sail runtime symbolic-check --strategy occupancy` can recheck [portable population predicates](docs/design/symbolic-check.md#recheck-finite-safety-properties-with-a-portable-predicate) across source edits and preserve exact counts on a fresh search.
- `sail runtime symbolic-check --strategy finite-induction` can carry a complete bounded safety certificate into a fresh session.
- Recheck finite safety models across processes with `sail runtime symbolic-check` and a Dive installation supporting symbolic predicate transfer. Each receiving process proves the candidate against its current model.
- **Breaking:** `sail runtime symbolic-check` reads and returns D.I.V.E. 0.3's `dive check` exit codes: 12 (or 10) for an invariant violation, 11 for a deadlock, 3 for a refusal or inconclusive proof, 4 for an internal error and 5 for a stop, in place of 1, 2, 3 and 4. Usage and protocol errors stay 2.

## 0.4.2

- Verus keeps validated dependency build-script observations after a package
  library fails verification and Cargo consequently never starts its binary.
  Shipped-vstd traces identify differences in native compiler inputs. See
  [managed cold starts](docs/managed-cold-start.md).

- Fixed Kani error `SAIL6304` on Linux x86-64 when the verification process
  cannot find a system C compiler, including inside Linux user namespaces.
  Run `sail engine install --backend kani` in the affected environment after
  upgrading. See the [release notes](docs/release-notes/0.4.2.md).

## 0.4.1

Sail 0.4.1 follows the repository's move to
[`jeffreykentjr/sail`](https://github.com/jeffreykentjr/sail). It has no new
features: verification behavior, output and D.I.V.E. 0.2.0 are the same as in
0.4.0. See the [release notes](docs/release-notes/0.4.1.md).

- The GitHub Action is now `jeffreykentjr/sail/action@v0.4.1`. GitHub does not redirect `uses:` after a repository moves, and the installer inside the `v0.3.0` and `v0.4.0` actions checks attestations under the old name only, so workflows that use `Chelis-Lang/sail/action` must change this line.
- The installer and the GitHub Action accept a release archive attested for either `jeffreykentjr/sail` or `Chelis-Lang/sail`, and download from whichever name serves the release. Every released archive, 0.1.0 to 0.4.0, is also attested under the new name: verify with `gh attestation verify ARCHIVE --repo jeffreykentjr/sail`.
- Crate metadata, documentation and the consumer skill link to `jeffreykentjr/sail` and `jeffreykentjr/dive`.
- Update `serde_json` to 1.0.157 for [RUSTSEC-2026-0649](https://rustsec.org/advisories/RUSTSEC-2026-0649.html) and [RUSTSEC-2026-0650](https://rustsec.org/advisories/RUSTSEC-2026-0650.html), and move off the yanked `pin-project-lite` 0.2.17.
- `LICENSE` and every crate licence name Jeffrey Kent as the copyright holder; the licence stays MIT. The `sail-dive` crate now carries its licence file.
- The quickstart installs the current release instead of 0.3.0 ([#870](https://github.com/jeffreykentjr/sail/issues/870)).

## 0.4.0

Sail 0.4.0 adds an experimental Kani backend on native Linux x86-64 and
macOS arm64: `sail verify --backend kani` runs a project's Kani harnesses with
the same per-check results as `cargo kani` and reuses earlier work, so an
unchanged rerun takes a fraction of a second where receipts apply. Default
`sail verify` output, verdicts and diagnostics are unchanged, and D.I.V.E.
stays at 0.2.0. See the [release notes](docs/release-notes/0.4.0.md).

- Update the shared-cache signature dependencies to address [RUSTSEC-2026-0620](https://rustsec.org/advisories/RUSTSEC-2026-0620.html). Existing signed entries remain compatible.
- Quiet bare-metal performance setup verifies the frequency policy for every online CPU and skips offline SMT siblings.
- The macOS performance-host helper accepts an alternate SSH config through `SAIL_PERF_SSH_CONFIG`, including paths with spaces.
- Add hidden `sail_api::bounded` groundwork: one bounded-evidence record for Kani and D.I.V.E. symbolic results (ADR 0185). It is not supported API and no command, MCP tool or report uses it.
- `sail runtime symbolic-check`, including `--strategy source-obligations`, is no longer listed in `sail help runtime` or the user guide: D.I.V.E. 0.2.0 does not ship the symbolic worker. It follows with D.I.V.E. 0.3 (#805).

### Experimental Kani backend

An experimental backend runs Kani harnesses with the same per-check results as `cargo kani` and reuses earlier work ([guide](docs/kani.md), [qualification](docs/validation/kani-native-qualification.md)).

- **Runtime.** `sail engine install --backend kani` installs the pinned bundle of Sail's Kani fork: `sail-kani-0.68.0-2` on native Linux x86-64 and `sail-kani-0.68.0-4` on native macOS arm64. Setup needs Python 3.11 or newer (`SAIL6308`). The fork's CBMC input is byte-identical across rebuilds, including contract harnesses that use `old()`; stock Kani 0.68.0 is the conformance oracle ([ADR 0187](docs/decisions/0187-kani-deterministic-output-fork.md)). Building Sail on macOS needs the SDK headers from the Command Line Tools, or `SDKROOT=$(xcrun --show-sdk-path)` with Xcode alone.
- **Batches.** One original driver runs every harness or a selection with `-j` on a kept per-project target and a metadata-checked tool manifest (ADR 0186). Harnesses start longest first by their previous times, or on a fresh target by the newest sibling target's times.
- **Run modes.** Pinned SAT solvers, cover checks, stubbing, function and loop contracts, `should_panic`, unwind attributes and mixed failures run with Kani's own results and their qualifiers recorded. Cargo selection, `-Z` features, `--solver` and `--harness-timeout` pass through to the driver. New no-claim outcomes: `expected_panic_missing`; `unsupported` when a harness fails only because Kani reached something it cannot model (the exit status is unchanged); and `timeout` when Kani's `--harness-timeout` stops a harness ([ADR 0184](docs/decisions/0184-kani-run-modes.md)).
- **Integrity supervision.** Every `cbmc` and `goto-instrument` process runs under the new `sail-kani-supervise` binary, shipped beside `sail` in release archives, with per-process memory limits (`--memory-max`, `--harness-memory-max`), a memory admission gate and Sail's deadline. A harness is reported only with clean evidence for every process; otherwise it has no claim (`SAIL6340`), as does any record whose leftover count was not observed. On Linux each CBMC process starts from a helper already inside its memory-limited cgroup leaf, and `goto-instrument` runs in the driver's cgroup. On macOS each tool runs in its own process group with kqueue fork tracking, and memory is the sampled physical footprint with the tool's lifetime peak ([ADR 0182](docs/decisions/0182-kani-integrity-supervision.md), [ADR 0196](docs/decisions/0196-macos-kani-supervision.md)).
- **Reuse.** A private exact-byte store replays completed CBMC runs (`--no-store`, `--store-max SIZE`; [ADR 0188](docs/decisions/0188-exact-cbmc-result-store.md)). Local receipts replay a whole run whose input closure Sail can authenticate, with its original capture and bounded evidence (`--no-receipts`; [ADR 0189](docs/decisions/0189-kani-closure-receipts.md)). Projects that build proc macros are refused a receipt (`SAIL6361`) and reuse only the store.
- **Signed CI receipts.** A fixed-layout transport and a GitHub composite action offer a pull request its base branch's latest trusted publication; Sail decides reuse from the signature and closure, hits name the original signer, and refused inputs run live ([ADR 0190](docs/decisions/0190-kani-signed-ci-receipts.md)).
- **Solver policy.** `--solver-policy remembered-best` chooses a SAT solver measured at least 10% faster than the ordinary one, respects harness pins and records the actual solver under separate reuse keys. A selected solver's timeout, out-of-memory or crash is no claim, with no retry. It admits `--randomize-layout`, which in default mode always runs live with no receipt (`SAIL6366`) and no store entry ([ADR 0192](docs/decisions/0192-kani-remembered-best.md)).
- **Harness identity.** A harness is identified by name and crate; JSON rows carry `crate`, and the bounded-evidence `subject` gains an optional `namespace`. Same-named harnesses in two workspace crates are reported with no result (`SAIL6314`, naming the crates) while the rest of the run keeps its results; receipts made earlier are not replayed ([#853](https://github.com/Chelis-Lang/sail/issues/853)). The evidence's unwind bound follows the manifest's `unwind` and `default-unwind`, and states no bound when Sail cannot establish it ([#854](https://github.com/Chelis-Lang/sail/issues/854)).
- **Surfaces.** `sail mcp` exposes bounded `kani_verify` and recorded `kani_health` on native Linux x86-64 and macOS arm64; a run stops when its MCP server's input ends or the server exits. CLI JSON records each harness's `backend`, `evidence_tier`, costs, memory and observed limits with their provenance ([guide](docs/kani.md#recorded-harness-health)).
- **Performance on native Linux.** An unchanged rerun is 7.9–167× faster than stock with receipts (0.10 s) and 3.4–19× with the store alone; the s2n-quic-core 60-commit history runs 3.0× faster. A first run with nothing to reuse is 1–5% slower on projects of 6 s or more and 13–20% on run-modes (1–3.5 s); later cold-start changes save about 105 ms per run and 12 ms per CBMC process, bringing run-modes `-j1` from about 18% to 9%.
- **Performance on native macOS arm64.** An unchanged rerun takes 0.06 s on arrayvec (stock 3.62 s) and 0.08 s on run-modes (stock 0.83 s); a first arrayvec run is 3–5% faster than stock and a first run-modes run 0.2–0.4 s slower.

## 0.3.1

Sail 0.3.1 moves native temporal checking to D.I.V.E. 0.2.0 from crates.io
and adds reuse across edits for temporal jobs: replay of completed checks,
rechecks, edit sessions and rechecks of saved counterexamples. Large
simulations return the traces that fit the response bound instead of failing.
Default `sail verify` output, verdicts and diagnostics are unchanged. See the
[release notes](docs/release-notes/0.3.1.md).

- Native temporal jobs link D.I.V.E. 0.2.0 from crates.io and accept its report schema 4 (#786).
- A temporal simulation with `CHECK_DEADLOCK FALSE` whose traces stop before the depth now returns them as independently validated samples with D.I.V.E.'s `terminal` ending instead of failing with `SAIL4203`. Saved witnesses with `bad-prefix` or `invariant-error` endings also round-trip through ITF with their exact trace version.
- Native temporal witnesses can carry TLA+ model values through checks, simulations and independent trace validation using a versioned lossless state-value tag. Older encodings and request hashes remain readable.
- Native [temporal jobs](docs/temporal-jobs.md) can check pure TLC function updates, finite permutations and pinned finite-set utilities used by SlateDB.
- A temporal simulation job whose evidence exceeds the 16 MiB response bound now runs: D.I.V.E. samples every trace, and the response keeps and independently replays the lowest-numbered traces that fit, counted in `statistics.traces_kept`. A 1,000-trace, depth-100 bosco job samples all 1,000 traces and returns 80 replayed ones in a 15 MB response, where Sail 0.3.0 failed with `SAIL4210`. `SAIL4216` now means not one trace fits (#767).
- Replay completed native temporal checks and validated refutations after identical reruns and undo. Results identify the matched key. Supporting installations can prepare the first check in the background and transport signed receipts between CI jobs (#774).
- `sail runtime recheck` can retain a completed native proof across a project edit when both executions resolve the same module bytes and selected configuration. The result lists the loaded modules.
- Recheck a named invariant counterexample after an equivalent CFG edit with `sail runtime recheck`. The report identifies the previous receipt and includes independent validation against the current job.
- After a complete native check of several temporal properties, `sail runtime recheck` and `edit-session` can certify the first property alone, including on aggregate-state models such as InternalMemory.
- `sail runtime edit-session` checks successive versions with one authenticated native worker. Edited safety invariants can reuse ordered states. Edited temporal properties can reuse a complete labelled graph. `sail runtime recheck` can also prove that a persisted complete safety result covers the current invariant subset.
- Reuse earlier complete ordinary results for identical checks and undo in an installed temporal edit session.
- [Recheck a saved temporal counterexample](docs/temporal-jobs.md#recheck-a-saved-temporal-counterexample) against the edited source with an external Dive worker and ordinary checking as fallback.
- Discover saved temporal witnesses for an edited job and try typed finite-carrier mappings before ordinary checking.
- `sail runtime witness-recheck` checks `dive --version` first and refuses a Dive release other than the one Sail links with `SAIL6103` and an install command.

## 0.3.0 (2026-11-19)

Sail 0.3.0's headline is native temporal checking with D.I.V.E. 0.1.0:
TLA+ safety and liveness checking, finite simulation and trace validation,
with no Java or TLC. It also adds proof health, CI reports and a GitHub
Action, and removes the neutral-contract surfaces that 0.2.0 published.
Removing published API makes this a breaking release; default `sail verify`
output, verdicts and diagnostics are unchanged. Verus mutation testing,
profiling, the Kani and cvc5 backends and the remaining performance work move
to 0.4.0 (ADR 0174).

On one native Linux host, against one standard TLC process per check, every
measured job gave the same result and distinct-state count as the pinned TLC
golden. The smallest checks were 30 to 39 times faster through `sail runtime
execute` and 23 to 27 times faster through a warm MCP session; 100 small
checks in one MCP session took 6.7 s against 84.5 s for TLC, about 13 times
faster. Large models approach parity (1.1 times for MCLamportMutex). See
`docs/validation/sail-dive-vs-tlc.md`.

- Add experimental native temporal checking on D.I.V.E. 0.1.0, resolved
  from crates.io (ADR 0172). The `sail` binary links the D.I.V.E. backend, and the new
  published crate `sail-dive` carries it. `sail-solve` builds the isolated
  temporal worker as its third binary, `sail-runtime-worker`, so `cargo
  install sail-solve` installs it beside `sail`. Release archives also ship
  its installation manifest, so `sail runtime capabilities` reports temporal
  checking installed; a Cargo installation reports it not installed until the
  manifest is staged. Temporal jobs run through `sail runtime execute`, MCP
  `runtime_execute` and the `sail-dive` client.
- Genuine temporal (liveness) properties are checked with the same exact
  state store and the job's state and depth limits as safety properties. A
  property holds only with complete graph evidence, is refuted only with a
  counterexample that D.I.V.E.'s independent trace validator accepts, and
  returns `Stopped` with no claim when a state or depth limit ends graph
  capture. Safety-only properties still use ordinary safety checking.
- A finite simulation that ends in a simulation deadlock, where the model's
  constraints prune every successor, returns `Refuted`: Sail validates sampled
  behaviors and simulation deadlocks under D.I.V.E.'s sampling rules, as
  D.I.V.E.'s own simulation does. Before, Sail replayed them as
  exhaustive-checking words and reported `SAIL4205` (#766).
- Native temporal jobs reuse the verified private copy of the worker while
  the installed worker's settled complete stat stamp is unchanged, instead of
  hashing and copying the 76 MB worker on every job (#765, ADR 0173). Any
  change to the installed worker or the copy verifies the bytes again.
  The runtime service also wakes for a new connection at once instead of
  polling every 5 ms, which each socket and MCP call paid two or three times.
- `sail_api::temporal::DIVE_REVISION` (a Git commit) is replaced by
  `DIVE_VERSION` (`"0.1.0"`), which the wire field `backend_revision` now
  carries. Conclusive native evidence is D.I.V.E. report schema 3.
  `Origin::Bundled` modules (CommunityModules and TLAPS) are refused with
  `SAIL4202`, like any unadmitted module.
- Stop a worker and its process group through a direct kernel signal when its owning service dies, instead of running an external `kill` from the captured `PATH` (#760).

- Recognize the exact newer development compilers’ AIR identity format while
  preserving mixed/unknown-source and incomplete-evidence checks. This does not
  select or publish those runtimes.

- Refuse non-UTF-8 arguments to the contributor Kani export inspector with SAIL6301 instead of panicking (#756).

- Pin the contributor-only original Linux Rust payload for Kani groundwork; executable backend qualification remains pending.

- Retire active ordinary requirement attribution: `--requirement`, `sail assurance` and MCP grouping entry points. Historical ordinary job data remains readable; legacy calls refuse without launching replacement work (ADR0148).
- Add native-qualified development groundwork for uncached plain/traced prefix replay; full profiler integration remains pending.
- Prepare read-only diagnostic descriptions of complete solver-session check positions; ambiguous owners remain unavailable and no profile command is introduced.

- Add bounded diagnostic quantifier trace counting groundwork; no profile command or verification behavior changes.

- Preserve the defining crate namespace independently of function timing row order, including compiler-escaped names (#746).
- Attribute repeated friendly function names only through adjacent, matching compiler-owned AIR identities from the named supporting producer; missing or ambiguous evidence remains partial.

- Recognize exact optional publication explanations in mutation comparisons, preserving raw diagnostics and duplicate-stage refusals (#748).

- Prepare exact solver-session prefixes for future diagnostic profiling; no profile command or verification behavior changes.
- Explain optional retained-content publication failures by their actual stage, with bounded aggregate notes.

- Explain optional retained-proof plan declines with their actual typed failure stage; verification falls back to normal compilation.
- Pin the internal Linux Kani release-bundle fixture, including all original files and notices; executor and CLI availability remain pending.

- Stage explicit raw-SMT backend policies and an unadvertised cvc5 development
  config. Z3 retains its argv, keys and dialect; cvc5 uses separate identity and
  limits. Linux qualification passes; Mac qualification remains pending.

- Use exact longest-prefix punctuation dispatch in the mutation-source lexer,
  preserving token kinds and source byte positions.

- Add unpublished Kani bounded-observation decoder groundwork; no CLI backend or proof-cache availability is selected.

- Fix compiler-capture conformance for complete JSON verification-progress
  notes under ADR 0064, retaining exact other bytes, counts and boundaries (#726).
- Add `sail health`, optional schema-v2 per-check health measurements and MCP
  `proof_health`, with bounded requested-target views and separate retained
  job/baseline comparisons. Missing effort stays unavailable; no verdict or
  unmeasured stability/fragility changes.
- Fix mutation benchmark classification of the existing explained dependent
  retention notice, preserving strict Verus diagnostics and per-category
  duplicate-note refusals (#728).

- Fix observation target kinds when a Cargo library and binary share a name; ambiguous compiler mappings remain unavailable (#722).

### Removed

This release removes the experimental neutral-contract surfaces that 0.2.0
published ([ADR 0109](docs/decisions/0109-oyster-retired-v030-scope.md)). The
last commit that contains them is tagged `archive/neutral-contracts-final`. The
published 0.2.0 crates stay on crates.io and are not yanked. Default
`sail verify` output, verdicts and diagnostics are unchanged.

- The crates `sail-contracts` (the `requires`, `ensures`, `requirement` and
  `satisfies` attributes, `Int`, `Scalar` and the checked scalar runtime),
  `sail-contracts-macros` and `sail-contracts-ir` (`validate_expression`, `ExpressionContext`, the source
  and function admission items and `VERSION`). No 0.3.0 versions are published.
- Neutral source jobs: `Request::SubmitContracts`, `Client::submit_contracts`,
  the `sail_api::contracts` module (`Submission`, `SourceRange`,
  `ContractBinding`, `LoweringManifest`, `ContractProof`, `TranslationTrust`,
  `Evidence`, `WorkerResult`, `VERSION` and its size and time limits), the
  hidden `sail _contracts-worker` command, and the `contracts` member of
  `jobs::ResultDocument` and `evidence::Baseline`.
- Neutral-to-Verus lowering: the `sail_verus::contracts` module (`lower`,
  `lower_profile`, `lower_closure`, `validate_manifest`,
  `validate_closure_manifest`, `verify`, `verify_profile`, `verify_closure`,
  `struct_field_names`, `ContractRun`, `LoweredSource`, `observed_proof`,
  `LOWERING_VERSION`, and its `mutation` and `literal_witness` modules), neutral
  profiles one to three and the neutral shadow workspaces. `sail-verus` no
  longer depends on `syn`, `quote`, `proc-macro2` or `num-bigint`.
- Bounded neutral mutation: `Request::SubmitMutation`, `Request::Mutation`,
  `Request::CancelMutation`, `Response::Mutation`, `Client::submit_mutation`,
  `Client::mutation`, `Client::cancel_mutation` and the `sail_api::mutation`
  module (`Submission`, `Candidate`, `Plan`, `Outcome`, `State`,
  `OriginalEvidence`, `Observation`, `View`, `POLICY`, `classify`,
  `decode_original`, `validate_view`, `attach_assurance`, `qualifiers`,
  `digest`).
- Scalar literal witnesses: `Request::PrepareLiteralWitness`,
  `Request::ValidateLiteralWitness`, `Response::LiteralWitness`,
  `Response::LiteralWitnessValidated`, `Client::literal_witnesses`,
  `Client::validate_literal_witness` and the `sail_api::literal_witness` module.
- The neutral requirement assurance view: `Request::Assurance`,
  `Response::Assurance`, `Client::requirement_assurance`, and from
  `sail_api::assurance` the items `View`, `Requirement`, `Evidence`,
  `Relationship`, `Scope`, `VERSION`, `from_contract_result` and
  `observed_contract_proof`. `EvidenceTier` and `MutationStatus` stay.
  `ProofState` and `CheckCounts` move from `sail_api::contracts` to
  `sail_api::assurance`.
- The capability fields `neutral_contracts_version`,
  `neutral_contract_profiles`, `assurance_version` and `mutation_version` of
  `Response::Capabilities`. A 0.2.0 client reads
  their absence as "not supported" and refuses with its existing codes; a
  removed operation sent without negotiation is answered with `SAIL0802`.
- Error codes `SAIL0701` to `SAIL0703` and `SAIL3140` to `SAIL3145`.
- The guides for neutral contracts, neutral source jobs, neutral mutation and
  literal witnesses, and the three neutral specifications.
- Unreleased neutral work that was on `main` after 0.2.0 goes with it: profile
  three (with its `invariant!` and `decreases!` macros), multi-file closures,
  and the `sail assurance JOB --inputs` view
  (`Request::AssuranceInputs`, `Client::assurance_inputs`). Counterexample
  decoding itself is kept (see Changed).
- The `contracts` end-to-end phase. The required `End to end` check keeps its
  name and now aggregates nine phases.
- The separate temporal extension workspace (`extensions/temporal`), its
  `sail-temporal` and `sail-runtime-worker` packages and lock, and the
  `ci/run.sh extension` and `extension-install` steps. Native temporal
  checking is part of the main workspace (see above).
- The private-dependency credential for building Sail:
  `scripts/with-private-dependencies.sh`, `docs/private-dependencies.md`, the
  `SAIL_RELEASE_TEMPORAL` release switch and the `SAIL_DEPENDENCY_READ_TOKEN`
  forwarding in `ci/run.sh` and `ci/local.sh`. Building, testing and
  publishing Sail needs no credential. Managed verification of a user's own
  private Git dependencies still treats `SAIL_DEPENDENCY_READ_TOKEN` and
  `SAIL_PRIVATE_GIT_READY` as authentication only.

### Changed

- Background preparation waits briefly for a worker lock inherited by another
  daemon child instead of discarding the task (#711). The wait is bounded to
  one second and stops on foreground preemption or daemon shutdown.
- Runtime archive scanning has an explicit platform-scoped stock builtin
  namespace mode (ADR 0112). Only three expected compiler-metadata positions
  qualify; explicit tokens, other home paths, symlinks and failures stay strict.
  Runtime rebuilding, qualification and selection for #710 remain separate.
- Near-limit ledger reporting correctly marks effort above half of `u64::MAX`
  as unstable, including cached proofs, without changing their solver answers
  or Verus verdicts (#719).
- Add the separately versioned `sail_api::campaign` evidence model and ADR 0111
  classifier as implementation groundwork; campaign execution/CLI/MCP are not
  available yet. Ordinary verification output and proof tiers are unchanged.
- Unfinished groundwork in published crates is hidden from their
  documentation and is not supported API: `sail_api::campaign`,
  `sail_verus::mutate`, `sail_portfolio::profile` and
  `sail_portfolio::quantifiers` serve the planned `sail mutate` and
  `sail profile`, which move to v0.4.0 (ADR 0174).

- Cargo conformance captures and pairs complete compiler invocations, including
  discovery probes, and refuses incomplete or unexplained output (#632).
- `sail-conformance` refuses unknown project names, explicit projects outside
  the chosen tier and selections with no runnable units (`SAIL3017`), instead
  of succeeding with zero comparisons (#716).
- Daemon shutdown and partial-startup cleanup cannot miss an idle job worker's
  wakeup while joining it (#715).
- Update the main and temporal workspaces' `rustix` pin to 1.1.6, fixing
  RUSTSEC-2026-0486 without a dependency-policy exception (#714).
- The shipped vstd proof now applies to projects whose target directory also
  holds crates outside vstd's dependency closure, such as CapybaraKV (#563).
  Each closure unit's private lookup copy keeps only the files a lookup of its
  crate names could consider; every provenance check is unchanged (ADR 0090,
  2026-11-10 amendment). When a closure unit still cannot establish its
  compiler provenance, the `SAIL3138` note names the unit and a stable reason
  code instead of the generic lookup mismatch, and the `SAIL_SHIPPED_TRACE`
  events carry the same codes.
- Keep instant revert after an edit that lands while background preparation
  runs (#595). A call used to kill the running preparation, which left the
  compiler target without its build-script records: the call then rebuilt
  every dependency, vstd included, and instant revert could not apply to what
  it compiled. A running preparation that re-runs a successful verification of
  the same workspace now finishes, for at most 60 seconds from its start, and
  the call waits for it. Preparation for any other workspace, and a new
  project's initial preparation, are still killed at once (ADR 0096
  amendment). A preparation that ends without a Current result can still
  leave the target without those records.
- `SAIL3146` now also says when a run rebuilt the build-script packages
  (named) because the target's build-script records were missing.
- Decided how the planned `sail mutate` will count mutants (ADR 0111). A Verus rejection counts as a detection when it is attributed to the
  mutated function, is not only a resource limit, repeats on every run, and
  the unmutated function proves with headroom. Each detection shows whether
  the solver returned a counterexample or gave up, and solver answers stay
  verbatim. The score is `rejected / (rejected + survived)`, with
  inconclusive, unviable and unsupported mutants listed separately. Detected
  means the specification and its proof reject the change, not that the
  specification provably forbids it. Nothing changes in `sail verify`.
- A result that is not Current names why. The `SAIL3114` note lists every
  failing currentness predicate, for example `SAIL3114: inputs could not be
  confirmed unchanged (absent-queue-overflow); re-run for a current result`,
  and a `currentness-decision` job event carries the same reasons. A service
  read-back that withholds Current is named `readback-unconfirmed`.
- Fewer correct results read Unknown (#696). A run after an interrupted first
  run of the same setup (a cancelled job, or a job that preempted the
  service's preparation of a new project) no longer reads Unknown: it discards
  everything the interrupted run left, including the compiler family's Cargo
  target and its proof receipts, and verifies as a first run (ADR 0110). A
  run of another setup in the same compiler family (for example a different
  `-p` selection) performs the same discard before it reads the shared
  target. On
  Linux, the watcher of absent Cargo configuration files drains its kernel
  queue continuously, so unrelated churn in `/tmp` or the home directory no
  longer overflows it during a long proof; an overflow still withholds
  Current.
- A target whose report has a check with no `source` (an answer the cache
  never recorded) is not reused or published as a reusable proof; its next run
  verifies it again (#683). Standalone files verified by the service now
  record per-check sources: they set `SAIL_PROVENANCE_DIR` (#684).
- Add `sail report --format github-summary|github-annotations|sarif
  [--baseline FILE]`, which renders a `sail verify --output json` document
  for CI without running anything: a Markdown job summary within a byte
  limit, ranked GitHub annotations within GitHub's per-step limit with a
  notice stating what was left out, and SARIF 2.1.0 holding every located
  diagnostic. `--baseline` adds what changed against an earlier document, or
  why the two are not comparable. New error `SAIL0908`. See
  `docs/ci-reports.md`.
- Add a GitHub Action, `uses: Chelis-Lang/sail/action@<tag>`. It installs
  the selected Sail release with its attestation checked, restores file
  commit times (except for files changed since the commit a restored Cargo
  build came from, so Cargo cannot trust that build), restores and saves solver replies, proof receipts and Cargo
  downloads under keys bound to the runner, Sail version, toolchains and
  lockfiles, runs `sail verify --output json`, writes the `sail report` job
  summary, annotations and SARIF (optionally uploaded to code scanning and
  compared with a baseline result from another run), and ends with the exit
  code of `sail verify`. It needs a release with `sail report`. The action is
  in a subdirectory, so it cannot be listed on GitHub Marketplace. The CI
  cache walkthrough now runs through it. See `docs/github-action.md`.
- `sail jobs result` leads a failing target's line with its failures (`1
  failed, 3126 passed by Verus's totals (not attributed one by one), 0
  unknown`, not `0 verified, 1 failed, …`). A target whose crate stopped
  before any function was checked no longer reads `0 verified, 0 failed, 0
  unknown`: it reads `compilation failed before verification` after a Rust
  compile error and `rejected by Verus before verification` when Verus
  rejects a crate that compiles as Rust (a mode error, for example). A line
  whose functions include provisional verdicts ends its counts with `, N
  provisional (not verified)`. Other passing lines are unchanged, and so are
  `sail verify`'s output and the JSON documents.
- `Response::Capabilities` carries `capabilities_version`
  (`sail_api::jobs::CAPABILITIES_VERSION`, now 2). A 0.2 service sends none,
  which reads as 1, the set that still had the neutral operations. The job
  frame version is unchanged, so 0.2 clients and retained records keep working
  for ordinary jobs.
- The MCP `counterexample` tool returns `decoded_inputs`: the parameters, return
  binder and positionally named struct fields decoded from the first failed or
  unknown check's model (ADR 0106), or `null` without a model. Decoded values
  are the solver's model, never a validated counterexample.
- A retained job record or baseline written by a 0.2 neutral source job stays
  listed and reads as the new `SAIL3161`; it is never read as an ordinary
  result.
- Internal: the mutation catalogue generator moved from xtask into
  `sail-verus` (`sail_verus::mutate`, internal to the workspace) for the
  planned `sail mutate`; `cargo xtask gen-mutants` is its command line, and
  `cargo xtask gen-mutants --check` requires every committed catalogue to
  regenerate byte for byte (run by the local standard and deep conformance
  tiers). Generator version 3 reads `spec(checked)`/`proof(axiom)` and mode
  attributes and no longer takes a brace in a `requires`/`ensures` clause for
  the function body; the four catalogues in `corpus/mutants/` are regenerated
  and settled again by the stock oracle. A fail-closed exec-only planner
  (`sail_verus::mutate::exec`) adds `loop-bound`, `off-by-one`,
  `swapped-args`, `dropped-else` and `early-return` mutations of executable
  code only. No command or output changes.
- `scripts/perf-host.sh up` launches the arm64 Ubuntu image for a Graviton
  instance type and the amd64 image otherwise, and installs `unzip` on the host
  for `cargo xtask fetch-verus`. An `up` that fails before an instance exists
  removes the key pair, security group and local key it created; otherwise the
  lane's state is retained for `down LANE`. The lane's region is recorded
  before launch and used by every later subcommand, and `list` covers the
  default region plus each recorded lane's region and prints the availability
  zone.
- `sail runtime` and the MCP tools `runtime_capabilities` and
  `runtime_execute` are part of the supported command set (ADR 0108).
  `sail --help` lists `runtime`, its help no longer starts with the
  EXPERIMENTAL note, and the MCP descriptions no longer start with
  "Experimental:". The commands and the request schema are unchanged.
- The book highlights Verus syntax in Rust examples and shell commands, flags
  and subcommands in shell examples, and lists every release under one
  "Release notes" part, now including 0.1.0.

## 0.2.0 (2026-11-04)

Published as attested Linux/macOS archives and eighteen matching crates.io
packages from `3d7782bf`. The owner approved the exact candidate and rollout;
see [release qualification](docs/validation/stable-candidate.md).

- Add crates.io distribution as `sail-solve`, installing the CLI and companion
  shim together. `sail engine install` fetches and validates the exact pinned
  verifier runtime without a source checkout. Future released tags publish
  their matching verified crate versions automatically.

- Bound Unix connection establishment for preparation, solver-cache and job
  clients, so a full listener backlog cannot indefinitely delay handoff or
  pinned-solver fallback. Existing read/write deadlines remain.
- Bound remaining service startup and shutdown probes; uncertain connection failures leave the existing endpoint in place (#654).
- Add an explicit determinism-qualification mode for ADR 0097’s three consumed-resource counters, retaining strict comparison by default, original values and exact solver/verdict/diagnostic checks.


- Reject already-edited queued preparation before it enters managed verification, preserving dependency observations for the foreground edit (#648).

- Bind idle cache-budget maintenance to the configured managed-project cache,
  independently of the daemon job store and solver-reply store.

- Add the installable `sail-verification` agent skill for Verus proof iteration,
  proof-repair checks and cached Z3 queries. The Sail repository is its canonical
  source; see `skills/sail-verification/SKILL.md`.
- Bind background preparation to the complete closing revision, so a cold build
  that discovers generated inputs can prepare its next unchanged call. Preserve
  proof provenance and require an exact fresh closing-revision match.

- Observe actual compiler-returned bytes for non-UTF-8 binary includes in both
  compiler phases (#599). Standalone proofs can retain Current binary-input
  receipts; same-size/restored-mtime changes still require fresh verification.
- Prepare subsequent Cargo verification through an optional daemon-owned worker,
  with foreground priority and `SAIL_BACKGROUND_PREPARE=0` opt-out. New projects
  can begin ordinary preparation after `sail new` returns. Implementation is
  qualified on native Linux/macOS; see `docs/background-preparation.md`.
- Add focused repair validation for standalone Verus files through
  `sail repair-check`, durable jobs and MCP, with provisional focus and
  independent complete Current full validation.
- Add opt-in managed-project byte budgeting and oldest-first pruning with
  `sail cache projects budget` and `prune --to-bytes`. Busy workspaces and the
  newest workspace remain protected; a soft-cap overage stays visible.
- Preserve the complete output-guard namespace in a new family's speculative
  source snapshot, allowing its existing exact admission check to reuse that
  observation instead of reading the inputs twice. Native timing selection
  remains separate from the regression control.
- Reject incomplete trailing solver output in both session test comparators,
  even after all expected replies have arrived (#611).

- Add standalone Verus-file verification without a Cargo project, sharing
  successful proof reuse, durable jobs, watch and MCP (`source_file`). Native
  Linux/macOS qualification passes; see `docs/standalone-verification.md`.

- Collect macOS benchmark memory from the watched process forest through
  the public process APIs, avoiding recurring ps launches. Permission or
  ABI failures retain the complete original ps observation. The cadence,
  clock, memory definitions and overhead criterion remain unchanged.
  Allow project setup to settle before the existing fresh CPU preflight.
  Preflight may wait up to 120 seconds during setup for a fresh passing
  reading; every reading is retained, and timeout still refuses the run.

- Compare benchmark diagnostics with ADR 0042's existing multiset rule using
  the Rust splitter, retaining complete message bytes and multiplicity while
  allowing their print order to vary. Remaining output stays ordered.

- Record the owner-approved pinned-stock source-test debug-order exceptions
  separately while preserving all values, diagnostics, original differences
  and raw captures (ADR 0093).

- Run memory inventories in a separate observer process so inventory parsing
  cannot hold the command waiter's Python execution lock. The command and its
  waiter retain their caller's priority; only the Mac sampler lowers its own
  priority. Sampling intervals, memory definitions and overhead gates remain.

- Preserve unaffected build-script observations when a newly discovered
  external compiler input introduces a symlink ancestor. Existing source
  bindings must remain exact; the discovering proof stays Historical and
  publishes no proof receipt.

- Preserve the original solver-version check in the specification-termination
  companion, including programs with no ordinary proof query. The existing
  version request, explicit opt-out, solver commands and limits are unchanged.

- Isolate specification termination checks from ordinary proof history,
  repairing the demonstrated Mac abstract-domain disagreement (#634).
  The bounded runtime passes native correctness and whole-call cost controls
  on Linux and macOS and is published and consumed from the Verus fork
  (ADR 0094). First/full-path overhead and Mac Anvil cold remain open.

- Add an opt-in per-file owned-target digest prototype under ADR 0092:
  `SAIL_MANAGED_FILE_TARGET_DIGEST_MEMO=1`. Original settled file observations
  may survive unrelated target-directory changes, with fresh complete current
  barriers and unchanged proof admission. It is off by default everywhere;
  the complete Linux experiment found no whole-call gain.
- Add explicit corpus selection to conformance and benchmark tools, validated
  fork selection for paired benchmarks, and broader local performance recipes
  with pinned intake projects, held-out workloads and scaling controls.
- Prepare the complete scratch Cargo workspace for corpus comparisons,
  including non-selected members whose exact Verus pins participate in shared
  resolution. Fetched repositories and proof bodies remain unchanged.
- Add exact arithmetic and temporal-logic proof edit/failure/fix catalogues.
  Evaluation refuses changed capture inputs; diagnostic syscall accounting
  preserves the measured child command's locale.

- Prime the same memory inventory in both overhead-control arms and reduce
  Mac observer priority after command spawn, preserving the command's priority,
  environment and arguments. Refuse busy Mac measurement before timing;
  bound observer interpreter delays in the command clock. Native overhead
  and release-memory acceptance remain pending.

- Enable settled owned-target digest observations by default on Linux after
  independent native qualification. `SAIL_MANAGED_TARGET_DIGEST_MEMO=0` keeps
  fresh reads; macOS keeps fresh reads by default. Source memoization remains
  opt-in. All full-stamp, source, receipt and Currentness guards remain.

- Add separately controlled source and owned-target digest observations under
  ADR 0091. Fresh namespaces, complete original settled stamps and successful
  Current provenance guard reuse; changed inputs, retries and force keep fresh
  reads. Source reuse remains opt-in; target reuse defaults to fresh reads on
  macOS and uses the independently qualified guarded path on Linux.

- Record Vest's exact shipped-vstd source/features profile without changing
  consumer manifests or locks. Each schema-13 unit binds its own closed source
  policy and establishing run; releases admit at most eight explicit units.
  Native factories and first-Serve pass on Linux and Mac. Complete release
  performance qualification remains open.

- Remember a previously observed unqualified Cargo and take the existing
  no-reuse fallback before managed setup when its native tool identities,
  rustup selection, invocation, environment and metadata stamps still match.
  Custom wrappers and external path toolchains retain the ordinary late check.
- Measure real-project command wall time from spawn through child exit,
  excluding sampler setup/teardown. Sampling controls no longer reach the
  child environment; invalid clocks retain a failed sample and refuse acceptance.

- Keep working-directory and argument-specific managed observations in eight
  bounded slots, so alternating workspace and member calls can retain their
  own unchanged-call records. Replays republish their validated latest-context
  views; proof receipts and Cargo targets stay shared.

- Share target-revision projection work within one full managed call while
  preserving fresh configuration discovery and the original source-stamp
  check for every batch. Retries still read their own inputs.

- Keep unchanged managed input, read-check and snapshot-hint sidecars in place
  after comparing their complete serialized bytes. Input observations and
  currentness checks still run on every full invocation.

- Retain the final source mutation vector for unchanged-call recording from
  the same keyed reads used by currentness, avoiding a second source stat
  pass while preserving every replay and recording guard (#558).
- Preserve unchanged-call replay across writes to an existing package-local
  Cargo `target/` only when its physical Cargo marker qualifies and no source
  or declared input is inside; marker changes and ambiguity keep full checks.
- Bind cached SMT command keys to their owned original input and independently
  acknowledged solver writes; freeze complete delivery before terminal metadata.
- Answer Cargo-Verus's own `cargo metadata` call from Sail's identical read in
  the same managed run when program, arguments, directory, effective
  environment and every stamped metadata and toolchain input match; anything
  else runs Cargo. `SAIL_MANAGED_METADATA_MEMO=0` turns this off and
  `SAIL_MANAGED_METADATA_MEMO_TRACE=FILE` checks it against real Cargo. Skip
  receipt reads and the dep-info walk when their results would go unused
  (#560).
- Preserve the release factory's proof evidence during native source sync,
  including root-owned evidence, while retaining tracked-source overrides.
- Retain optional per-arm benchmark diagnostics, run notes and retention costs
  with `SAIL_PERF_DIAG=1`, so replay and retained-restoration misses remain
  diagnosable after benchmark caches are removed (#595).

- Record sampled process-tree and daemon peak RSS, plus child high-water RSS,
  in real-project benchmark rows and reports on Linux and macOS. Existing
  reports remain readable with memory marked unavailable.
- Use the same cache selection for `cargo xtask fetch-verus` and runtime
  lookup, including `SAIL_CACHE_DIR` (#581). Managed verification resolves
  symlinked cache roots before deriving compiler and proof paths (#601).
  An unclassified shipped-vstd miss now names the trace route without
  attributing it to dependency versions.

- Source-share shallow command classification and response expectation through
  the existing SMT API and Session delegate, preserving original borrowed
  spans and error behavior; [qualification and limits](docs/validation/checked-command-classifier.md).

- Share cache record framing and write sequencing while retaining the disk
  format, exclusive temporary creation and original failure behavior;
  [qualification and limits](docs/validation/checked-cache-persistence.md).

- Share the actual SMT streaming splitter and token lexer operations with
  conditionally checked stock-Verus proofs for original bytes, ordered
  emissions and token spans. Preserve the public chunk/finish behavior and
  lexical errors; [qualification and limits](docs/validation/checked-stream-parser.md).

- Carry deferred solver replies through checked ownership while recording
  effort and reason-unknown metadata.

- Validate decoded compiler filenames with a source-shared exact-byte check.
  Unsupported empty, NUL or line-ending names withhold reusable input coverage;
  literal spaces, backslashes and path components retain their original bytes.

## 0.1.0 (2026-10-29)

First release. `sail verify` is a drop-in for `cargo verus verify` that gives
the same verdicts and output while reusing solver answers, a preverified vstd
and proofs of unchanged targets, so one-line edits are 1.2-2.5x faster than
stock and undoing an edit can be up to about 34x faster. Prebuilt archives for
Linux x86-64 and macOS on Apple silicon bundle Sail's Verus fork (`47fb3be6`)
and its pinned Z3. See the [release notes](docs/release-notes/0.1.0.md) for
known issues.

- `scripts/install.py` now installs every directory with the archive's
  recorded mode instead of the caller's umask. Under umask `002` (Ubuntu's
  default) directories came out `0775`, unlike the release index's `0755`, so
  the shipped vstd proof was refused with a `SAIL3138` note that blamed the
  toolchain or Verus, and the first `sail verify` checked vstd in full.
  Verdicts were unaffected. `release-shipped.py verify` now names a directory
  mode or layout mismatch as the installation's own (#591).


- Verify runs with a process-loader variable (`LD_LIBRARY_PATH`,
  `LD_PRELOAD`, `DYLD_*`) as plain `cargo verus verify` does, in the
  project's own Cargo target, instead of in a fresh managed target per loader
  value that rebuilt and re-verified everything, vstd included (#577). JSON,
  job and MCP results stay `unknown` project results with `no_reuse`, now
  `verified_as: plain-cargo-verus`. The first loader run in a project
  verified only with `sail verify` builds that target once, as a cold stock
  run does.

- Let unchanged background jobs and MCP `verify` and `start_verification`
  calls use unchanged-call replay. A replay writes the recorded run's
  `context-ready` and `target-reused` job events under its own run identity;
  forced jobs never replay. Replay records move to version 6 (#559).

- MCP `verify` now waits on the job's lifecycle status over the service
  socket and reads the complete result once, after the job ends, instead of
  starting `sail jobs result` every 100 ms. Replies are unchanged (#578).

- Keep unchanged-call replay records valid across full runs under other
  keys: `--output json`, `SAIL_MANAGED_NOOP=0` and job calls no longer make
  the next unchanged `sail verify` take the full path. The per-run settings
  files those runs rewrite are no longer bound by content (#575).

- Make native host source sync work from linked Git worktrees while preserving
  dirty/staged inputs and current Cargo source timestamps. Sync installs fresh
  standalone metadata instead of copying local Git config or worktree pointers
  (#589).

- Make unchanged-call replay print what plain Cargo-Verus prints: key it by
  the terminal-capability variables Cargo's colour and hyperlink detection
  reads and by the colour Sail asks Cargo for (#573), never record a run whose
  output holds Cargo's transient lock-wait, index or download lines (#574),
  and bind the exact daemon socket a managed API caller supplies (#571).
  Older replay records take the full path once.

- Benchmark scripts (`perf-real.sh`, `perf-loops.sh`, `perf-agents.sh`) stop
  each arm's daemon by the socket and pid `sail status --json` reports, through
  the new `scripts/sail-stop-daemon.sh`; the old command-line match missed
  daemons whose socket is outside the cache directory (#580). Daemons bound
  inside the cache, such as a baseline's, are still stopped. Document that
  hard-linking an installed binary ends unchanged-call replay.

- `sail --help` no longer lists `sail runtime`, and `sail runtime --help` now
  starts with the EXPERIMENTAL note, matching its documented status as an
  experimental integration API. The command itself is unchanged.

- Add compiler-read schema2 support that keeps source reads of
  ` __VERUS_DRIVER_ARGS__` distinct from Verus driver bookkeeping. Such
  source-reading units and units reading Sail's named compiler-child controls
  recompile instead of reusing proofs; routine units keep reuse. Family-scoped write-ahead state prevents stale Cargo freshness after
  interrupted or unsupported observations. Both platform pins select the matching qualified producer (#551). Origin cleanup follows the actual
  Cargo profile/target and checks physical invalidation before retiring older
  unit observations, so removing a read can recover ordinary unchanged reuse.

- Bind unchanged-call replay to the environment names required by the proof
  receipts admitted for that call, including ghost-only reads absent from
  Cargo dep-info. Retire older replay records that omitted those inputs (#552).

- Forward the caller's Cargo manifest, profile, target and configuration
  selectors during managed package cleanup (#553), preserving whole-family
  origin migration and strict invalidation checks.

- Reject forbidden runtime paths and scan errors reliably during macOS runtime
  qualification, including large files whose early matches caused SIGPIPE (#555).

- Document the owner-approved equivalence exception for code that observes
  Sail's named compiler-visible integration settings (ADR 0088). Solver-answer
  correctness and acceptance checks for actual effective inputs remain required.

- Reuse successful proof-source envelope syntax checks for identical source
  and proof mode while keeping binding and drift validation fresh.

- Extend acceptance-model checks for engine completion, normal declines,
  same-subject fallback and per-target repair origins; require every enrolled
  model failure control.
- Stage the checked cache generation, complete-key map and index kernels; native cache adoption remains separate.

- Resolve managed configuration homes from the supplied environment, keeping
  CARGO_HOME precedence and native path bytes from that observation.
- Validate source tokens without repeatedly copying the remaining input;
  retain exact spans, literal boundaries and refusal behavior. Distinguish
  reviewed Set union expressions from erased type declarations.

- Restore generated-file E2E inputs before later stock-oracle comparisons in
  the full local managed suite.

- Keep local container build targets separate between physical checkouts, so
  prepared worktrees cannot accidentally run one another's stale binaries.
- Accept reviewed proof-import identifiers containing digits while retaining
  exact import bindings and executable-configuration refusals.

- Refuse production proof controls that change contracts or loop obligations,
  change erased proof syntax or alter runtime intervals on both sides of it,
  instead of introducing an executable fault.

- Prioritize the last output-test command and original producer records over
  older command snapshots when a failure archive reaches its file cap (#477).
  File, byte and time limits stay fixed, incomplete captures stay indexed, and
  collector failures preserve the original test exit.
- Fail safe on several cache and daemon edge cases. The disk cache creates
  its temporary entry file exclusively, so a preexisting file or symlink at
  that name is refused rather than followed and truncated, and a name the
  writer did not create is never removed (#412). `check-sat-using` is framed
  as producing one response, so its reply is stored and served like
  `check-sat`'s instead of ending reuse for the session (#397). The memory
  tier's recency counter renumbers at exhaustion instead of overflowing
  under its lock (#474), and a daemon `queue_wait` too large for the clock
  drops the write instead of panicking (#478). The (still disabled)
  dependency store's family key binds the native tools' bytes and fails
  closed when a linker is chosen by configuration or flags (#187).
- Track every input the compiler and build scripts declare under its exact
  name. The dep-info reader split file names at non-ASCII whitespace such
  as U+00A0 and dropped literal backslashes, so an included file could go
  untracked (#408); it now decodes rustc's own escaping and refuses a
  dep-info whose rules disagree. Ghost-only files are now added to every
  output rule of a dep-info, not only the first. Declared environment names were trimmed
  and rustc's `\n`, `\r` and `\\` escapes were not decoded, so another
  variable was sampled (#383); build-script lines now follow Cargo's own
  framing, so indented instructions count and bare `rerun-if-changed=`
  lines do not. A build-script output or artifact journal that cannot be
  read now leaves the run without a receipt instead of an empty contract
  (#382). Within one run a cached tool digest is used only while the path
  still resolves to the same file (#381), and a read-back check whose files
  changed while it read them reports Unknown instead of Current (#387). A
  `--workspace` or `--all` after `--` no longer widens the targets Sail
  expects Cargo to build (#467). Existing receipts, read-back records and
  replay records are not used after this upgrade.
- Replay unchanged calls on macOS. Cargo copies each build script to
  `build-script-build` again on every macOS run, so the copy never looked
  settled and no unchanged call was recorded (#437); unchanged Anvil took
  1.6 s and Vest 0.6 s. Replay now binds that copy by its bytes, which must
  equal the compiled script's, and its directory by its exact entries.
  Existing replay records are not used after this upgrade.
- Reuse proofs in projects that pin their own Rust. Build-script receipt
  tracking now accepts Cargo 1.93.0 through 1.99.1 (ADR 0084), not only the
  pinned 1.99.1, so a project whose `rust-toolchain.toml` selects, for
  example, 1.98.0 (as Anvil's does) gets proof receipts and unchanged-call
  replay instead of the `SAIL3139` fallback. Each release is qualified by a
  source audit (`scripts/cargo-protocol-audit.py`) and a real-Cargo
  self-test (`ci/run.sh cargo-range`). Any other Cargo still falls back.
- Keep the dependency build after a failing focused `sail verify`
  (`--verify-module`, `--verify-function`). The passing call after a failing
  focused one cleaned every build-script package and rebuilt the dependency
  closure, re-verifying vstd; a failing focused run whose verifier finished
  normally now keeps the dependencies' build-script contracts, as an
  unfocused one already did (#441).

- Stop reusing a proof after a file read only in ghost code changes. An
  `include!`, `include_str!` or `include_bytes!` inside a `proof fn`, spec or
  assertion left its file out of the crate's dep-info, so editing that file
  so the proof fails kept the old receipt Current (#439, VI-0037). Sail now
  declares the verification phase's files from the fork's report in the
  unit's dep-info, with the checksum the compiler computed when Cargo checks
  checksums, so Cargo and receipts treat them like any other source file.
  Existing receipts are not reused after this upgrade.

- Stop reusing a proof after an environment variable read only in ghost code
  changes. Verus's erased compilation leaves an `env!` or `option_env!` read
  in a `proof fn`, spec or assertion out of the crate's dep-info, so Sail
  bound nothing for it: a proof established with the variable set was reused
  as Current after it was removed (#386, VI-0036). Sail now reads the fork's
  report of the variables both compiler phases tracked, declares the
  ghost-only ones in the unit's dep-info, so Cargo recompiles when they change
  as it does for exec reads, and refuses a receipt without that report.
  The report needs a source checksum, which Sail requests through the same
  ` __VERUS_DRIVER_ARGS__` channel as its other Verus options, so the
  compiler's command line stays plain Cargo-Verus's; verdicts and diagnostics
  are unchanged. Existing receipts are not reused after this upgrade.

- Fix two default-mode verdict differences: managed `sail verify` changed the
  program the compiler sees. Its private `SAIL_MANAGED_*` settings reached
  Cargo, build scripts and compilers, so `option_env!("SAIL_MANAGED_RUNTIME")`
  was set (#385). Its `--output-json`, `--time` and attribution options were on
  the compiler's command line, so a procedural macro reading `std::env::args`
  saw them (#393). In both cases a proof that plain `cargo verus verify`
  rejects was reported verified. The settings now live in a file beside Sail's
  aliases, the caller's own `CARGO` is restored for Cargo, and Sail's Verus
  options travel in Cargo-Verus's ` __VERUS_DRIVER_ARGS__` instead of the
  command line. Proof contexts, receipts, retained archives and managed
  targets from earlier builds are not reused, so the first run after upgrading
  verifies afresh. The solver route and fork requests that remain visible are
  listed in known issues (#435).
- Promote proof repair, the evidence commands and MCP to the supported set.
  `sail --help` now lists `repair-check`, `explain`, `baseline` and `compare`,
  and their help no longer starts with an EXPERIMENTAL note. MCP's evidence,
  event and repair tools (`explain_failure`, `compare_verification`,
  `save_baseline`, `list_baselines`, `get_baseline`, `verification_events`,
  `start_repair_validation`) are supported. Fragility, the portfolio and team
  caching stay experimental; MCP descriptions of the `fragility` tool, the
  `portfolio` and `measure_fragility` options and the integration tools
  (`requirement_assurance`, `runtime_capabilities`, `runtime_execute`) now
  start with "Experimental:".
- Reuse a restored `~/.cache/sail/projects/` on a new machine or CI runner.
  Installed tools (Sail, Cargo, Cargo-Verus, Verus, the solver, rustc, rustup
  and sysroot libraries) are now identified in the proof context and compiler
  family by their bytes rather than by device and inode, so identical tools
  at the same paths reuse the restored managed targets and proof receipts
  (#421). Each tool is read once per machine and then trusted while its
  complete stat stamp is unchanged (ADR 0041 note). Existing receipts from
  earlier Sail builds are not reused after this upgrade.

- Stop `sail verify` rebuilding where `cargo verus verify` is a no-op. After a
  `src/bin` file was added and removed, every call rebuilt the build-script
  packages and re-verified vstd (about 26 s); it is a no-op again (#401). A new
  or removed file that no `mod` names no longer re-verifies the crate, and
  adding a binary verifies only that binary (#398). The call after a newly
  discovered `include_str!` file outside the workspace no longer rebuilds the
  build-script packages and vstd (#399).
- Build Sail without any private dependency. Native temporal jobs, which link
  the private D.I.V.E. library, moved to a separate extension workspace
  (`extensions/temporal`) that builds the temporal-enabled `sail` and
  `sail-runtime-worker`. Release archives and builds of the main workspace no
  longer contain the worker; their `sail runtime capabilities` reports
  temporal jobs unavailable ("native temporal support is not included in this
  sail build"). This replaces the `temporal` Cargo feature. See
  docs/private-dependencies.md.
- Cut managed `sail verify` setup on edits and unchanged reruns of projects
  with build scripts: a Current run's Cargo unit-graph and compiler cfg query
  is reused while the proof context, metadata, manifests and lockfile are
  unchanged; the after-run `cargo metadata` is skipped while every path it
  reads keeps its stamp; and build-script input snapshots are read once per
  run while their paths are unchanged.
- Reuse the solver's identity across handshakes (ADR 0082 amendment). The
  daemon no longer launches `z3 --version` and reads the whole Z3 executable
  for every Verus solver session while the executable's complete stat stamp
  (device, inode, size, mode, mtime, ctime) is unchanged and its last change is
  at least 2 s old. A replaced or rewritten solver, even with its mtime
  restored, is identified afresh. A fresh project's first `sail verify` is
  about 0.67 s faster (31.13 to 30.46 s, native Linux) and the daemon's CPU
  per Vest edit falls from 3.4 to 1.0 s.

- Document caching Sail in CI ([guide](docs/ci-cache.md)): which directories
  to persist, a GitHub Actions example, and measured fresh-clone results on
  Anvil and CapybaraKV.
- Replay an unchanged `sail verify` (ADR 0082). A call identical to an earlier
  one that ended Current without starting a verifier prints that call's
  output (only Cargo's `Finished` time is regenerated) without running Cargo,
  when the complete stat-stamp vector of its inputs, the owned Cargo target,
  the installed tools, the cache records and declared variables still
  matches. Unchanged Anvil and Vest calls take 26 ms, against 0.26 s and
  0.20 s for `cargo verus verify`. `SAIL_MANAGED_NOOP=0` disables replay.
- Keep instant revert to a target's original verified revision after many
  edits. Retention now keeps up to 16 revisions per target, still within the
  per-target 1 GiB and arena byte limits, and pins the first verified revision
  of the current lineage against count eviction. A new `SAIL3146` note
  (`--output json`, or `SAIL_EXPLAIN=1`) says when instant revert did not
  apply and why: an unqualified dependency profile, a target too cheap to
  retain, or an evicted revision. `SAIL3138`'s alignment advice now says the
  vstd default-features step is needed too.
- Stop `sail watch` cancelling a run for a notification that arrives late or
  repeats an edit the run already includes: a notification now restarts only
  when the inputs differ from the snapshot recorded as the run was submitted.
  In content-scan mode, refreshing the watched inputs after a completed run no
  longer adopts an edit the next scan had not yet reported.
- Make `sail watch` see every input edit within about two seconds on macOS
  and Linux, even when macOS drops the edit's notification. A metadata stamp
  of the inputs is now compared every two seconds alongside native events,
  and the inputs are rehashed only when a stamp changes (about 19 ms of CPU
  per pass on Vest's 3,458 entries).
- Cut about 2.5 s from a first run on a new project or a fresh clone (native
  Linux: `sail new` plus the first `sail verify` 13.7 → 11.2 s, IronKV 22.4 →
  19.9 s). Shipped-proof admission hashes the standard-library source tree on
  several workers while its sysroot query runs, overlaps its remaining
  complete reads, and `sail verify` notices a newly started daemon within
  about a millisecond instead of 25 ms. Every check still reads the same
  bytes; verdicts and output are unchanged.
- Sign a GitHub build-provenance attestation for each release archive, and have
  `scripts/install.py` verify it with `gh attestation verify` when GitHub CLI
  is signed in. A failed attestation refuses installation; without `gh` the
  installer notes that only the checksum was checked. `--require-attestation`
  makes the check mandatory.
- Keep fresh per-target input revisions independent: a target whose revision
  cannot be read again now marks only its own receipt changed, instead of every
  receipt package in the run.
- Overlap path resolution and link checks in managed input mutation stamps; an
  unchanged Anvil rerun spends about 38 ms (2.5%) less in setup.
- A malformed or unreadable `sail-runtime-worker.json` now only makes
  temporal jobs unavailable instead of preventing `sail serve` from starting.
- Report a stored managed result as Unknown, not Current, in job status, MCP
  and repair acceptance once the Sail, Verus, Cargo or rustc installation it was
  recorded against has changed.
- Bound the input and output a cached solver session retains
  (`SAIL_SHIM_BUFFER_BYTES`, default 256 MiB); a larger session continues as
  exact pass-through without further cache lookups or recording. A cached reply
  that cannot be written now exits non-zero, as forwarding does.
- Keep Verus's own exit status when the Verus binary disappears during a target's
  verification, recording the target as not reusable rather than failing the
  build, and publish no receipt when a unit's dep-info or build-script output
  cannot be read.
- Serve, store or keep a cached solver reply only when it is exactly one
  complete response frame (#379). After a cache fallback, compare the pinned
  solver's replay with every reply already served; a difference stops the
  session with `SAIL2005` instead of continuing on a diverged stream.
- Treat a missing, unreadable, malformed or unclosed artifact journal, or a
  lost source-input record after earlier runs, as incomplete compiler-input
  coverage (#377): that run verifies again and grants no current receipt.
- Human `sail verify` stderr is now exactly plain `cargo verus verify`'s: the
  `warning[SAIL0003]` (cache daemon unavailable), `note[SAIL3112]` (verified
  without proof reuse) and `note[SAIL3138]` (shipped vstd proof unused) lines
  are printed only with `SAIL_EXPLAIN=1`. `--output json` results carry them
  in `notes` (now including `SAIL0003`); JSON runs, jobs, `watch` and MCP keep
  them on stderr.

- Add linked acceptance lifecycle models and a conditional composed proof,
  checked directly by stock Verus with complete captured dependencies and
  guard-removal controls. CI completion requires the model-proof job.
  Selected production acceptance paths now share checked executable source and
  concrete refinement proofs; full service composition remains an explicit
  proof obligation.
- Refuse compile-only verification runs as proof authority, including effective
  per-package options and older retained completeness records. Preserve Current
  input observations separately from proof success. CLI and MCP proof labels
  require checked authority and qualify historical or unknown inputs.
- Preserve actual input descriptors through parallel read admission, and block
  solver-reply publication after incomplete input delivery or metadata loss.

- Avoid an extra `sail watch` startup verification when unrelated file removals
  or renames arrive alongside delayed input-creation notifications. Actual input
  edits, removals and renames still cancel and restart the active verification.

- Reduce unchanged managed-verification setup work by calculating internal
  revisions without building unused snapshot maps and by merging ordered input
  paths. Complete content and filesystem-mutation checks are preserved.

- Add opt-in scalar literal-contract queries and independently evaluated concrete
  assignments through the existing source-owner and pinned SMT runtime APIs.
  Unsupported scope stays explicit; native mutation UNKNOWN and proof tiers
  retain their existing meanings.

- Add explicitly negotiated neutral source profile two for admitted unit enums,
  flat records, shared references, mutable scalar references, and several
  requirement identities sharing a conjunctive guarantee. Legacy profile-one
  source and retained evidence keep their original interpretation and bytes.
  Runtime postconditions borrow actual results without requiring Copy.

- Honor an explicitly selected older Cargo by verifying build-script projects
  with ordinary Cargo freshness when its input protocol cannot support proof
  receipts. Explain how to enable receipt reuse with the pinned toolchain;
  JSON results stay Unknown and explicitly report no proof reuse.
- Reduce repeated Verus erasure work in large proof modules. Native cached
  Anvil compiler runs take about 10–13% less wall time with identical solver
  input bytes. Both platform runtimes are rebuilt for the same fork commit.

- Keep unchanged CLI proofs reusable when private dependency credentials change.
  Source and build-script declarations that read those variables still
  invalidate their receipts when the values change.

- Hash attribution transcripts without allocating a second complete copy of
  the solver input. Proof keys still bind the exact same bytes.

- Add an explicit-version or local-archive installer with checksum and runtime
  validation, custom install prefixes and opt-in pinned Rust setup. Existing
  installations, shell profiles and the default Rust toolchain are preserved.
- Keep ephemeral private-dependency authentication available when checking
  third-party notices during archive staging.

- Preserve floating-point values when decoding retained JSON evidence in both
  producers and API consumers. Mutation receipt hashes no longer depend on a
  consumer independently enabling `serde_json/float_roundtrip`. Inconsistent
  older receipts remain rejected; their original evidence is never rewritten.

- Add opt-in bounded neutral source mutation jobs with exact original worker
  receipts, explicit killed/survived/inconclusive outcomes and offline receipt
  validation. Requirement assurance version two attaches mutation counts
  separately from proof outcomes and evidence tiers.

- Shared runtime native temporal jobs preserve exact D.I.V.E. evidence through an authenticated installed worker.
- Read requirement-aware neutral source evidence through `sail assurance JOB`,
  the Rust client and MCP. Report exact snapshot relationships, original tool
  identities, conservative proof outcomes and explicit missing assurance.

- Preserve record-base arithmetic definedness through scalar field selection in
  neutral lowering version two. Recheck retained manifests with corrected
  semantics, retaining exact unaffected version-one evidence and refusing
  affected history without changing its original backend reports.

- Stage rc.6 Linux and Apple-silicon Mac archives from the qualified frozen
  consumer, with complete realistic edit-loop and installation checks.
  Performance acceptance remains open for cold and unchanged overhead.

- Benchmark Vest with its passing resource limit; matching failed verification
  no longer qualifies a passing-workload performance row.

- Avoid repeating verification when the compiler declares an alternate path to
  an already observed source file; preserve source-alias retarget checks.

- Require a successful solver/mode handshake before cache reads or writes.
  Reject failed or repeated handshakes and isolate older daemons under the
  version-five socket; status remains available without a solver.

- Reuse complete source observations between checks in one verification call,
  with original mutation guards and fresh reads on uncertainty. This reduces
  repeated source hashing without retaining source hashes between calls.

- Update Tokio to 1.53.3 for RUSTSEC-2026-0386 (Unix AsyncFd I/O safety).

- Reject repair acceptance when full reports contain inconsistent summaries,
  nonverified function evidence, missing or nonzero verifier error counts, or
  partial-scope reuse.

- Keep distinct Cargo binary target names such as `foo-bar` and `foo_bar`
  separate in proof reports, receipts and selected-target coverage. Ambiguous
  compiler observations cannot authorize reuse.

- Bind source symlinks and linked path ancestors to their destinations when
  identifying proof inputs and rechecking retained results. Retargeting a link
  invalidates old evidence even when both destinations were already hashed.

- Keep Rustc artifact metadata out of structured diagnostic text, including
  the final verification-progress note. Verifier messages retain their text.

- Correct a macOS HumanEval proof regression from positional spec-formal names.
  Include complete signature size in those names, preserving source-rename
  stability while restoring the proof that stock verifies. Rebuild both Verus
  runtimes, their exact shipped proofs and signed solver replies together.

- Limit optional proof retention to targets whose measured compile cost is at
  least sixteen times its retention cost. Cheaper targets use ordinary solver
  caching on undo; unknown costs still capture the first proof.

- Record a separate exact vstd proof at resource limit 100 when a subsumption
  witness is unavailable. macOS uses independently verified default and 100
  profiles because its pinned solver's resource counts can vary. Both profiles
  retain complete member checks and exact keys.

- Discard completed benchmark caches so a full matrix does not exhaust the host disk.

- Overlap independent Cargo setup reads and completed-input observations with
  receipt validation. Retries discard the earlier snapshot and read inputs again.

- Reject a known vstd dependency or feature mismatch before hashing the runtime
  and Rust sysroot for an unusable shipped proof.
- Recognize the daemon's runtime endpoint while staging release archives.
- Observe explicitly configured native headers before the first build, allowing
  the first unchanged recheck to reuse reports once all inputs are confirmed.
- Decline native proof observation before compiler and source hashing when
  lookup artifacts have no current producer provenance. Normal compilation and
  complete admission checks remain unchanged.
- Skip pre-invocation artifact cleanup in a genuinely absent or empty compiler
  target. Existing targets and every retry keep their cleanup checks.

- Keep unchanged build-script outputs when declared Cargo package metadata
  and the exact unit's `OUT_DIR` remain valid, avoiding redundant TLS rebuilds.

- Reuse successful partial reports only for their exact invocation scope.
  Keep partial targets explicitly incomplete and exclude their receipts from
  whole-target, shared dependency and instant-revert proof admission.
- Mutation comparisons preserve repeated function entries, constrain the
  approved bit-vector exception to its reproduced function and location,
  enforce one daemon per round and identify retained restores from receipts.
  Both oracle and runner support release registry setup through `--vstd-lock`.
- Avoid injecting a duplicate progress option into the pinned dispatch-order
  regression. Require the exact test identity and full original source hash.
- Preserve independently verified dependencies after a requested proof fails
  when platform-disabled build scripts have no current Cargo execution unit.
  Keep conservative cleanup for unknown plans and reject unexpected units.
- Add negotiated source-only neutral contract jobs with bounded Sail-owned workers,
  exact retained evidence, conservative proof summaries and independently retained
  immutable baselines.

- Add the neutral-to-Verus lowering library for a supported complete scalar
  source file. It emits an immutable owned shadow and exact source/requirement
  mapping, preserves checked arithmetic definedness, and reuses the managed
  backend with actual obligation logging. Ordinary Verus verification is
  unchanged; native oracle qualification is a separate acceptance gate.

- Add private neutral contract libraries for requirement-tagged scalar Rust
  functions and methods. Runtime preconditions, postconditions, old scalar
  snapshots and checked specification arithmetic remain enabled in release
  builds. Shared source admission rechecks actual predicate definitions;
  runtime checks do not constitute an SMT proof.

- Measure real-project unchanged reruns without adding source comments. Mark
  older comment-edit rows separately and show nonzero verification exit codes.
- Preserve Cargo metadata pipelining while observing native compiles for
  shipped vstd. Require producer certificates after compilation, before
  publishing any reusable result.

- Serve raw SMT runtime requests through an owner-private, separately versioned
  daemon endpoint, CLI `--socket`, and MCP `runtime_capabilities` and
  `runtime_execute`. Preserve exact evidence and cancellation without local
  fallback on endpoint errors.

- Add `sail runtime capabilities` and `sail runtime execute` for versioned raw
  SMT batches and incremental transcripts through Sail's bundled pinned Z3.
  Complete solver evidence is attributed and cached separately from Verus;
  unknown, timeout, cancellation and malformed responses remain explicit.
- Avoid duplicate watch startup jobs from replayed macOS creation events.
  Preserve cancellation for real edits, including edit-and-restore changes.

- Add `scripts/bench-cargo-compare.py` for repeated Cargo verification
  comparisons across stock Verus, the plain fork, and Sail.
  Support fresh verification, unchanged runs, proof edits, and daemon restarts.
  Record source and runtime identities, cache states, raw samples, and separate
  scenario results. Invalid scenarios retain evidence without timing aggregates.
  Include a generic proof workload and behavioral checks in CI.
- Accept human coauthor email addresses ending in `.ai` in the authorship guard,
  while continuing to reject tool identities and generated-attribution markers.

- Reuse saved proofs when unchanged build scripts declare supported
  `CARGO_FEATURE_*` or `CARGO_CFG_*` inputs (#298). Use exact Cargo units
  and compiler cfg queries instead of parent values. Unknown Cargo versions
  and ambiguous or missing observations still refuse reuse. Preserve content,
  output, environment, and receipt checks.

- Keep native compiler metadata files in the owned Sail run directory.
  Preserve stdout bytes, diagnostics, exit status, and source-relative paths.
  This prevents source directory timestamp changes from compiler probes.
  Pass metadata filenames through `-o` so cache paths can contain commas.
- Compare standalone verification-progress notes independent of worker order,
  with exact text and counts, under the owner-approved VI-0012 exception.
  Verdicts, errors and other output retain their exact checks.

- Measure real-project release scenarios with the shipped registry vstd
  versions, record bundle reuse and dependency adjustments, and report slower
  rows for review under the relative performance bar. Missing or duplicated
  rounds and output differences invalidate the comparison.

- Reserve dependency-publication staging directories exclusively, leaving
  another publisher’s files untouched on a collision.
- Discover initial watch inputs before starting filesystem notifications.
  Cargo's startup creation of `Cargo.lock` no longer cancels the first
  verification when macOS delivers that notification late. Later input edits
  retain the existing invalidation behavior.

- Instant revert certifies each native dependency right after its own compile
  instead of making it wait for its dependencies' certificates and for other
  crates' scratch directories first, so Cargo's metadata pipelining is kept
  (ADR 0061). A crate whose certificate fails is never reused. A run whose
  dependencies were built without certificates (for example after a forced
  first run) no longer waits 2 s for them on every later run (#285). Linux
  public-profile Vest's cold run falls from 71.31 s to 69.91 s (stock
  71.45 s); see the
  [record](docs/validation/cold-first-run.md#pipelined-native-admission-adr-0061).

- Instant revert's source check reads only the packages the selected
  targets depend on, plus every workspace member's manifest, instead of every
  package in the workspace and registry (#278; ADR 0050
  amendment). On public-profile Vest, a cold run takes this check five times,
  and each one falls from 200–265 ms to 25–50 ms on macOS. Editing a package
  outside that closure no longer invalidates a retained proof. Verdicts,
  diagnostics and receipts are unchanged. See the
  [record](docs/validation/cold-first-run.md#follow-up-closure-scoped-retained-source-check-278).

- When a toolchain's extra components (such as `rustc-dev`) make the shipped
  vstd proof inapplicable, `sail verify` and `sail new` now see that from the
  sysroot's file names and sizes instead of hashing about a gigabyte of
  libraries and the runtime first (#286). The toolchain's libraries are hashed
  on several workers when the full check does run, and one run reads Sail's
  Verus runtime once for both the shipped proof and instant revert. Admission,
  verdicts and output are unchanged; see the
  [record](docs/validation/shipped-miss-hashing.md).

- The release archive ships signed solver replies for its pinned vstd
  (`replies/vstd.pack` and `replies/release.pub`, ADR 0062). When the
  preverified vstd proof does not apply, the daemon answers vstd's solver
  queries from them instead of running Z3. Examples are extra toolchain
  components, another lock file or a loader variable. On Linux, a first run
  that misses the proof because of `rustc-dev` and `llvm-tools` took
  29.93 s, against 31.76 s without the replies and 29.82 s for stock.
  Lock-file and loader-variable misses run 7–10% faster than stock.
  - **Trust.** The daemon trusts the release's key only for that pack, and
    only if both files match `release-files.json`.
  - **Checks.** Every entry passes the shared tier's signature, solver and
    shape checks; anything else is solved normally.
  - **Diagnostics.** `sail status` shows the pack, and
    `SAIL_BUNDLED_REPLIES=0` turns it off. Verdicts and diagnostics are
    unchanged.

- The shipped vstd proof also applies when the only Verus flag forwarded to
  vstd is a raised `--rlimit N` (N at least the default 10).
  The release recorder now proves, for its own unit, that raising the limit
  changes nothing but the limit (`units/<key>/rlimit.json`;
  [ADR 0060](docs/decisions/0060-shipped-vstd-under-a-raised-rlimit.md)).
  Any other forwarded flag, or a lower `--rlimit`, still verifies vstd again,
  and `note[SAIL3138]` names it; use `--fwd-verus-args-to roots` to keep
  flags off vstd. Vest at its corpus pin still misses the proof: its vstd
  closure differs from the shipped one (vstd's default features are off, and
  three locked versions differ); its note names the edits that align it.

- Print one `note[SAIL3138]` when a release's preverified vstd proof does not
  apply to a new project, naming the reason, such as a wrapper or loader
  variable, extra toolchain components like `rustc-dev`, or vstd dependency
  versions that differ from the shipped build (#238, #264). Output is
  otherwise unchanged, and verification is unaffected. For differing vstd
  dependencies the note lists each package and, when that is enough, the
  exact `cargo update -p … --precise …` commands and vstd feature edit that
  let the project use the proof; Vest with vstd `0.0.0-2026-10-18-0147`
  needs three updates and vstd's default features (#237).
- A seeded mutation suite (ADR 0063, #284): `cargo xtask gen-mutants`
  generates catalogues of nine mutation classes from a seed,
  `sail-bench mutants oracle` settles each mutant's outcome from three stock
  Verus runs, and `sail-bench mutants run` runs the edit loop with one Sail
  daemon across every mutant, compares every result with stock (counting
  false verified separately), checks that the restored original gets its own
  answers, and reports speedups with bootstrap intervals. Catalogues for
  human-eval-verus, IronKV, Vest and CapybaraKV are in `corpus/mutants/`; the
  local standard and deep conformance tiers run them. See the
  [record](docs/validation/mutation-suite.md).

- Conformance recognises the fork's VI-0003 fix as an accepted divergence:
  a function whose `by (bit_vector)` assertion failed is reported failed by
  Sail where stock says it succeeded, with identical diagnostics and exit
  code. Only exactly that case is accepted; see
  [divergences](docs/divergences.md).

- Check instant revert's workspace sources and namespace facts on several
  workers, and skip a graph reread that repeated the one just done (#232).
  Public-profile Vest's cold run is 0.48 s shorter (now 4.9% slower than stock)
  and its returned A 0.10 s shorter; see the
  [record](docs/validation/cold-first-run.md#follow-up-namespace-checks-and-a-repeated-graph-reread).

- Sail's Verus moves to fork `f8589ed4` (Linux and macOS). Closure and trait-function
  solver names no longer depend on Cargo's crate metadata, so building the
  proc-macro crates with another profile keeps cache hits (VI-0033).
  Parallel verification starts the largest buckets first, and VIR's hot maps
  use a deterministic Fx hasher; neither changes any query, verdict or
  diagnostic. The runtime now includes `rustc-hash` 2.1.1.

- Release staging refuses to record the shipped vstd proof unless the
  verifier toolchain has exactly the minimal profile and `rust-src`: the
  proof binds every installed compiler library, so any other component makes
  a proof no README installation can use. The notices check no longer lets
  rustup install a missing toolchain.

- An unchanged rerun no longer takes its input snapshot twice when Cargo
  ran build scripts in a different order than last time: the snapshot hint
  now lists build-script inputs in sorted order (#156). On Vest, the second
  unchanged rerun after a cold run fell from 0.69 s to 0.57 s.

- Cut fixed overhead on small managed runs (#156). Instant-revert
  retention now skips a target whose last compile cost less than four times
  retention's own checks, which on a one-function project took 1.5 s per
  edit and 0.7 s per revert; Vest-class targets keep instant revert. The
  per-target revision snapshots of a run overlap, and copied driver aliases
  (sail installed on another filesystem than its cache) are compared byte
  for byte instead of by two digests. Linux demo project: small edit
  2.55 s to 1.04 s, revert 1.72 s to 1.01 s, unchanged 0.22 s to 0.215 s
  (stock 0.79, 0.79 and 0.12 s); verdicts and output are unchanged. See
  [managed overhead](docs/validation/managed-overhead.md#small-project-overhead-156).
- A file written into the project during `sail verify`, such as
  `sail verify > verify.log`, no longer makes the following runs rebuild
  vstd and its macro crates and print output plain Cargo-Verus does not. The
  following unchanged run is again Cargo's no-op (#259; ADR 0046 amendment).

- `sail --help` lists only the supported commands. `explain`, `baseline`,
  `compare`, `fragility`, `serve` and the team-cache subcommands of
  `sail cache` (`keygen`, `trust`, `publish`, `serve`, `connect`,
  `disconnect`) still run. Their own help now starts with an experimental
  note. `repair-check` stays listed, marked experimental. `sail verify --help`
  no longer lists `--portfolio` or `--measure-fragility`. MCP's fragility
  tool detects `sail fragility` with `sail help fragility`.

- Release archives carry `LICENSE` and `THIRD-PARTY-NOTICES`. The notices
  cover Z3, Sail's Verus with its copies of Rust compiler crates, the crates
  compiled into the runtime, the shipped vstd proof and `sail`/`sail-z3`, and
  the Rust standard library. `scripts/third-party-notices.py` generates them
  from the locks and the pinned fork.
- Make first runs faster without changing what is checked (#232). The daemon
  compares the solver with its retained bytes in place during each handshake,
  while the version command runs. Finished solver sessions send their stores
  in windows instead of one round trip each, and shim exit no longer waits out
  the stderr monitor's poll. Instant revert's native admission waits for
  producers on a path listing instead of a discarded copy. Its graph copies,
  rereads, certificate, source and runtime checks run on up to eight workers,
  and its source snapshot overlaps the graph capture. On native Linux the demo's
  first run went from 22.5% to 8.2% slower than stock, and public-profile Vest's
  from 12.6% to 4.8%. Vest's returned A went from 2.75 s to 1.62 s. The demo is
  still above the release bar; see the
  [record](docs/validation/cold-first-run.md).

- Move Sail's Verus to upstream 0.2026.10.18.7d82994 (Rust 1.99.1, Z3 4.16.0
  unchanged), with the fork rebased onto it. Install Rust with
  `rustup toolchain install 1.99.1 --profile minimal --component rust-src`.
  `sail new` projects use the matching `vstd 0.0.0-2026-10-18-0147`. Under
  this release `--verify-only-module` reports partial verification, as the
  other `--verify-*` options do. The published vstd version is now a pin in
  `corpus/toolchain.toml`, and `scripts/source-policies.py` generates the
  shipped and retained source policies from the pins
  ([ADR 0059](docs/decisions/0059-pinned-vstd-and-generated-source-policies.md)).
  0.2026.10.04.426d8b0 stays available as a secondary pin. The shipped vstd
  proof now names standard-library files by rustc's virtual `/rustc/<commit>`
  paths, not the recording host's `rust-src` copy (VI-0031). The new runtime's
  qualification is pending.

- Diagnostics that print an imported span's stored text (for example an
  extension impl with no matching standard-library impl) now read exactly as
  stock's when Sail serves the shipped vstd: standard-library and registry
  paths name this machine's files, and the printed `dbg!` location is
  stock's (VI-0031, runtime `64baccbb`; byte comparison on Linux and macOS).

- Run managed Cargo with the engine's pinned toolchain (currently `1.99.1`) when the
  caller made no toolchain choice, so the shipped vstd proof applies with a
  newer default Cargo ([ADR 0058](docs/decisions/0058-managed-builds-use-the-pinned-cargo.md)).
  `RUSTUP_TOOLCHAIN`, `CARGO`, `RUSTC`, a `rust-toolchain` file, a rustup
  override or a Cargo that is not a rustup proxy keep the caller's Cargo.
  Nothing is installed: without the pinned toolchain's `rust-src`, Sail runs
  the default Cargo and a release with a shipped proof notes `SAIL3137`. Stock
  comparisons now run `RUSTUP_TOOLCHAIN=<effective toolchain> cargo verus
  verify`. The README's install step adds `rust-src`.

- Bind the runtime manifest digest in the engine pins (`manifest_sha256`),
  checked on install. A unit test requires the qualified Linux retained-reuse
  manifest to equal the pin, and a valid engine with another manifest now
  notes `SAIL3136` instead of silently leaving instant revert off.

- Add candidate coexistence between adjacent vstd release proofs and requested
  target instant revert. A single actual native observation is independently
  checked for each authority; served vstd has a distinct indexed-release
  witness, and requested targets retain their own compiler-read checks.
  The closed public default-feature profile joins the existing Vest profile.
  Source review and 14 focused Mac controls pass; native combined-profile and
  late-mutation qualification remain pending. No new release is selected.

- Stop the release recorder's whole owned process group when a command or
  server leader exits early, including descendants that ignore termination.
  Cleanup outcomes remain visible on failure; these mock-qualified recorder
  controls do not qualify a real release or change proof eligibility.

- Skip optional proof-archive planning on unchanged runs
  for already covered receipt revisions (#156). A 36-call native Vest screen
  lowers unchanged checks from 0.895 s to 0.544 s (39.29%) and the four-call sum
  by 0.73%, with no observed cold/edit/revert median regression. The qualified
  optimization is merged in #225; Mac performance is unmeasured. See the
  [paired validation](docs/validation/instant-revert.md#unchanged-run-optional-plan-candidate-156).

- Correct final managed-output completion and build-script scheduling (#215,
  #174). Final driver stdout stays on Cargo's original pipe and is acknowledged
  before driver exit; stderr keeps Cargo's diagnostic handling. Optional facts
  avoid cleaning scripts a successful Current build did not schedule, only under
  identical inputs and the existing selected dependency closure. The current
  affected fixture improves 0.896 s to 0.174 s (5.14×). Complete retained Vest
  data shows no gain: changed-B median is 0.99% slower and unchanged timings
  overlap; no CPU gain is claimed. Both earlier Vest capture failures remain
  recorded. Joined Mac and full native qualification, including all four FAST
  and STANDARD arms, final guards and complete capture, pass; PR #226 is merged
  after delivery CI and review passed. See [output](docs/validation/managed-output-order.md)
  and [scheduling](docs/validation/unscheduled-script-cleaning.md) records.
- Require the complete pinned Rust-source component for candidate proof-bundle
  recording and smoke tests, and require actual indexed release-proof origin
  on the smoke's first verification. A successful full fallback no longer
  passes that first-Serve smoke. Ordinary minimal installs remain unchanged;
  proof-bundle eligibility and both-platform first-use gain remain unqualified.

- Add candidate release-time recording of the vstd proof with the final staged
  binaries, complete release-member integrity checks, and automatic serving only
  from the matching adjacent bundle. Native prerequisites still compile and all
  compiler-input/byte checks remain required. Release first-use on both platforms
  and changed Rustup roots remains unqualified; no release is published here.
  New projects seed the admitted bundle's dependency lock before their final
  rename, preserving any generator-written lock. Compiler children locate the
  admitted bundle through the bound runtime and must match the indexed Sail
  executable even when running under a cache alias.
  A further unqualified source candidate binds and remaps the verifier's exact
  compiler-source tree for portable native builds; missing or changed sources
  decline proof reuse. Portable native changes are further restricted to pinned
  Cargo compiler shapes; unsupported warning/cfg/Rustflag contexts retain
  original arguments and genuine verification. A further Mac-only candidate
  removes native proc-macro debug maps at link time in portable modes, without
  changing consumer arguments or rewriting artifacts. Literal panic/backtrace
  and staged first-use acceptance remain required.
  Cancelling release proof recording now reaps its owned commands and daemon
  before removing private scratch.

- Restore a previously verified workspace revision on ordinary Linux checks
  within the qualified public alloc/std dependency profile (#163). Restored
  results preserve their original establishing run and require fresh Current
  checks. Three paired native Vest cycles fall from 130.66 s to 113.08 s;
  returned A falls from 26.54 s to 2.51 s, while cold/edit/unchanged costs rise
  and cache use grows about 519 MB. The small control remains fresh and is
  essentially unchanged against earlier Sail. See the
  [guide](docs/instant-revert.md) and [qualification](docs/validation/instant-revert.md).

- Add an explicit compiler-boundary vstd research path that compiles native
  prerequisites freshly and binds actual compiler inputs and private dependency
  graphs (#161). Same-host Linux and Mac moved-root Record/Serve/unchanged
  functionality passes with full stock verdict/diagnostic checks. Candidate
  release packaging and actual Mac first-use components now pass with the
  indexed proof origin at changed physical Rustup/sysroot roots. Linux clean
  consumer acceptance and default fresh-machine performance remain pending;
  the old native-artifact store remains quarantined. See the
  [research limits](docs/validation/vstd-compile-boundary.md).

- Pin the qualified Linux/macOS Verus runtime with positional spec-formal
  solver names and request-driven native compiler observations. Three paired
  native rounds lower specification-parameter rename medians by 22.63% on
  CapybaraKV and 59.49% on Anvil; stock verdict/diagnostic comparisons and all
  four DEEP modes pass. Native-artifact store reuse remains disabled. See the [qualification record](docs/validation/spec-parameter-names.md).

- Route partial real-project benchmark arms through the public JSON verification
  API, preserving the requested module. Missing compiler-stage timings are
  reported as unavailable; whole-project benchmark commands stay unchanged.

- Reuse solver-handshake digests after complete fresh-byte equality (#213).
  It reuses SHA-256 only after comparing every freshly read executable byte;
  version execution and full reads still occur on every handshake. All 50
  matched native samples and the full local merge gates pass. Active-case wall
  medians improve about 1–3% and daemon self CPU falls 34–37%, with roughly
  34 MiB higher observed daemon RSS; these are scoped observations, not
  whole-pipeline CPU or default cold-start claims.

- Pin the full crate-qualified closure-identity runtime (#118): matched native
  helper edits fall from 34.682 s to 25.107 s (27.6%), while body edits regress
  from 25.130 s to 25.437 s (1.2%). The [qualification record](docs/validation/closure-full-identity.md)
  includes both platform bindings, all correctness gates and the Mac inventory
  guard's enclosing failure. Selection takes effect with this pin change.

- Recompute solver identity at every daemon handshake: equal executable path,
  length and mtime no longer retain a stale binary hash (#213). Native
  correctness checks pass. The original matched native screen records slower
  edit workloads; the fresh-byte digest memo above recovers hashing CPU while
  preserving the identity correction.
- Keep Cargo dependency artifacts when package/target selection changes, such
  as adding `--lib` for interactive repair. The matched cc7-runtime screen
  reduces the first-repair median from 67.87 to 32.73 seconds; later warm repair
  is unchanged. Exact proof contexts and dependency receipt checks stay separate.

- Add a disabled, opt-in kernel-accounting research path for the one-use
  continuation driver (#158). It requires complete sole-`wait4` accounting
  and the original resource bound. Twelve native controls and the two fixed
  solver traces pass its named policy; application/default acceptance and
  selection remain open. Preparation costs and all earlier failures stay visible.

- Retain the disabled one-use solver-continuation research driver and its
  strict failure evidence (#158). A separate opt-in timing-token comparator
  does not change Sail verification, default cache keys or shipped behavior.

- Split fresh managed-workspace and native-compiler checks into separate CI
  phases, preserving every assertion and the complete local end-to-end run.

- Retain bounded original output E2E failure streams, command/source snapshots
  and producer records without changing comparisons or the original exit code.

- Disable v1 compiled-dependency store consumption and publication: it could
  suppress a fresh native compilation failure after the compiler changed at
  an unchanged `PATH` (#187, ADR 0053). Positive
  `SAIL_DEPENDENCY_STORE_ENTRIES` settings cannot re-enable it. Fresh projects
  lose the former first-run speedup; same-project proof receipts and exact
  solver caching remain. A sound replacement and first-run performance
  recovery are still required.

- Linux benchmark host teardown retains connection state on AWS errors and
  confirms termination before deleting cloud resources (#201). Refresh
  credentials or fix `SAIL9001`, then retry `scripts/perf-host.sh down LANE`.

- **Source-suite executable integrity** (#202): cached Verus test executables
  must match their recorded SHA-256 before a source suite can be reused.
  Older manifests without these digests require a deliberate source rebuild;
  changed, missing or duplicate executable entries are rejected.

- The source-suite runner avoids its duplicate progress flag for the exact
  original VI-0012 regression source, binary and case (#203). Changed or missing
  source keeps the default, explicit threads remain unchanged, and reproduction
  commands now show the same effective `VERUS_EXTRA_ARGS` as actual execution.
  The original regression, native BASIC and complete fork source suite pass on
  private qualification source. Remaining runtime gates are separate; the
  original failure stays recorded.

- **CI image packaging candidate** (#195): checks share a core image with
  every pinned toolchain/runtime; only managed e2e adds the pinned external
  MCP client. Local checks select the same targets. Actual startup improvement
  remains unqualified; required checks and timeouts are unchanged.
- Avoid repeated conservative cleaning for scripts a successful Current Cargo
  run did not schedule (#174), preserving observed contracts and all proof
  checks. Optional facts cover only the existing selected dependency closure;
  empty scheduling facts do not bind or publish a memo. On the pending #215
  output correction, all nine native fixture samples
  pass: unchanged median 1.098 s to 0.217 s (5.06×), versus stock 0.109 s.
  The implementation remains unselected; real-Vest costs and current full gates
  are pending. See the [scope and preserved histories](docs/validation/unscheduled-script-cleaning.md).

- Solver-continuation research now records its failed exactness gates,
  preserved source/evidence and minimal timer-state reproduction. No solver
  continuation, runtime pin or default behavior is changed.
- **Faster managed checks** (#156, [ADR 0047 note](docs/decisions/0047-attribution-logs-on-request.md#note-2026-10-16-cheaper-checks-156)).
  `sail verify` reads the same inputs and receipts as before, completely
  and at the same points around Cargo, but overlaps the reads with Cargo's
  metadata and the receipt checks, reads each artifact once per check, and
  no longer re-validates a dependency the store already holds. On a native
  c7i.8xlarge, final-head unchanged medians are 0.54 s for vest
  (rc.5: 1.01 s) and 0.21 s for a small project (rc.5: 0.39 s), with
  three interleaved rounds. Small-project edits fall from 1.15 to 0.96 s;
  vest edit ranges overlap, so that gain is inconclusive. See the
  [validation record](docs/validation/managed-overhead.md) for scope and
  evidence. Sail keeps a few kilobytes per invocation in
  `<cache>/snapshot-hints/`, safe to delete.
- **Dependency-store seeding preserves verifier stdout** (#184). A fresh
  project's reused vstd prints its original result before the project's own
  result, as plain Cargo-Verus does on a fresh target. Ordinary unchanged
  runs remain silent. Damaged or missing displayed output verifies normally.
- **Incidental-edit performance qualification** (#118): an opt-in frozen
  catalogue covers comments, blank lines, helper insertion/relocation and
  local renames across three pinned projects. The benchmark checks exact
  source restoration, records source/runtime identities and retains failed
  samples. Final combined-runtime performance and correctness gates remain
  pending; this does not change Sail's runtime pin or cache keys.
- **The deep Verus test gate tests Sail's fork** (#124). `deep-rvt` compares
  the fork with and without `sail-z3` using exact output, then retains
  the original stock-with-and-without-shim control using ADR 0042 for complete
  diagnostic messages. Fork-only regression tests remain in the exact arm.
  `cargo xtask build-verus-source --fork` builds an isolated test variant,
  without replacing the installed runtime.
  An explicit `SAIL_VERUS_SOURCE_BUILD` fork suite is checked by the suite
  loader, separately from the pinned release lookup; it is no longer refused
  by the ordinary stock-source installer before testing.

- **Real-project benchmarks avoid duplicate managed runs** (#167).
  `scripts/perf-real.sh` now defaults to `plain sail`; `--incremental`
  selects the same managed verification as `sail verify`. The explicit
  `incremental` arm and the reader for earlier results remain available.

- Managed metadata always uses an owned probe target. A Cargo configuration
  that names a source directory as its ordinary target can no longer hide
  newly appearing compiler inputs or cause false proof reuse (#189). A Sail
  cache that physically overlaps any resolved package directory now takes
  the ordinary Cargo-Verus fallback with SAIL3112 and no proof receipts.

- Setting, changing or unsetting `CARGO_TARGET_DIR` shares the same managed
  Cargo target (#166), avoiding a redundant cold context. Declared source
  and build-script reads still invalidate proof receipts when its value changes.


- **Jobs, `watch` and MCP verify unbound setups instead of refusing them**
  (#165). Setups managed verification cannot bind to a proof receipt
  (tests, benches and examples, `--target-dir`, Verus `--log`,
  `--no-verify`, `--sysroot`, `-v`, `--message-format`, Cargo `--config`,
  `RUSTC_WORKSPACE_WRAPPER`, no `verify = true` target) failed as `SAIL3112`
  infrastructure errors in background jobs, `sail watch` and the MCP tools.
  They are now verified as `sail verify` verifies them, exactly as
  `cargo verus verify` does, in the project's own target and without proof
  reuse. The job's `sail-project-result` carries a new optional `no_reuse`
  object (`code`, `reason`, `verified_as`), one requested target named
  `cargo verus verify` holding the run's schema-v2 report, a `SAIL3112`
  note, and currentness `unknown`; it is never `current` and nothing reuses
  it. MCP summaries add a `No proof reuse (SAIL3112)` line and the agent view
  a `no_reuse` field; `sail jobs result` names the missing reuse; `sail watch
  --output jsonl` emits a `no-reuse` event and no longer restarts on writes
  to an explicit `--target-dir`. A loader-variable run (`LD_LIBRARY_PATH` and
  the like) also reports `no_reuse`, with `verified_as` `managed`. Comparisons
  involving these results remain `incomparable`, including saved baselines.
- Unselected frontend research includes an offline ordinary-AST difference
  analyzer and a bounded capture plan. It preserves original fields and raw
  byte failures; it does not enable frontend reuse or change the runtime.
- The native read-only pruning research controller records cold and edited
  compiler runs, restores pristine manifests/lockfiles between arms, and
  fails on verification or exact SMT-stream differences. Its initial
  Vest/IronKV comparison leaves the compiler candidate unselected; no default
  runtime or verification behavior changes.
- **Reports state the release version** (#180). A release build's reports
  (`sail_version`), daemon status and MCP server info now state the same
  version as `sail --version`, suffix included (for example `0.1.0-rc.5`);
  they used to state the workspace version (`0.1.0`).
- **The repair benchmark compares schema v2 outcomes** (#179). `sail-bench
  repair` hashed each function's v1 `tier`, which schema v2 (ADR 0044) renamed
  `establishment`, so every M6/M7 pair was judged as differing (`SAIL7107`).
  The outcome now holds each function's verdict and establishment, read from a
  v2 document's `establishment` or the frozen M6 baseline's v1 `tier`, and an
  unknown schema version is refused as no outcome.
- **Adding a dependency no longer verifies vstd again** (#177). vstd's proof
  receipt was bound to the bytes of the workspace `Cargo.toml` and
  `Cargo.lock`, so adding any dependency cleaned vstd and verified it again,
  which plain `cargo verus verify` never does. A dependency whose whole
  closure comes from a registry or git source is now bound to how Cargo
  resolved that closure (versions, features, edges), the workspace's
  `[profile]` table, its own bytes and the toolchain files: a new dependency
  reuses vstd, while a profile change or a different resolution of vstd's
  closure still verifies it. The run after such a change no longer verifies
  vstd a second time either (a stale build-script record of the removed
  unit cleaned it). The dependency store now ignores package and target
  selection, so `sail verify -p a` in a workspace starts from the vstd that
  a single-package project stored. On a native c7i.8xlarge: adding
  `serde` 22.3 s → 2.6 s (plain: 2.2 s); adding a dev-dependency and a
  `build.rs` 22.2 s → 2.1 s (plain: 0.8 s); the unchanged run after a
  profile change 22.1 s → 0.5 s; the first `-p a` run of the #121 workspace
  28.9 s → 1.3 s. Run currentness still binds every manifest and lockfile.
- The real-project performance harness has an explicit `fork-shim` arm for
  focused Cargo-Verus runs through Sail's solver shim and an owned daemon.
  It does not claim managed CLI support for partial verification. The
  frontend stage report counts failed samples and distinguishes missing
  instrumentation from zero work. Unknown modes and fork modes without a
  selected fork are refused before source preparation.

- **Plain `sail verify` asks Verus for no attribution logs** (ADR 0047).
  Per-obligation detail (op kinds, spans, per-check answers and cache
  provenance, counterexample models) needs Verus's AIR and SMT transcript
  logs, hundreds of megabytes on a large crate. Only runs whose report is
  read now ask for them: `sail verify --output json`, and so jobs,
  `--background`, `watch` and MCP, and repairs. Output, verdicts and exit
  codes are unchanged. A passing target reused from a plain run's proof
  receipt reports Verus's verdicts, rlimit and time with
  `attribution.status` `unavailable` and a note instead of obligations.
  Sail's targeted cleans now keep rustc's incremental state, as plain Cargo
  does, and the input checks walk and stamp inputs faster. On a native
  c7i.4xlarge a vest edit takes 27.8 s (managed before: 29.9 s; the removed
  pass-through: 26.4 s; plain Verus: 41.8 s) and an unchanged re-run 0.99 s
  (before: 1.31 s); a small project's edit 1.11 s (before: 1.17 s; plain:
  0.80 s).
  `scripts/perf-loops.sh` measures other Sail builds in the same rotation
  (`SAIL_PERF_BASELINES`).
- **`sail verify` in a workspace member's directory reuses its work** (#157).
  Run there without `-p`, every managed run used to end with unconfirmed
  inputs (`SAIL3114`), rebuild the Verus macro crates and verify vstd again,
  even with nothing changed: on vest, 61 s for each unchanged run. Sail now
  takes the packages Cargo builds by default from that directory (the member
  alone) as the run's selection, as `-p` does, so build scripts that only
  other members use are no longer required. Unchanged runs reuse every
  receipt and compile nothing, as from the workspace root with `-p`.
- **`sail verify` runs managed verification by default** (ADR 0046). What
  `--incremental` used to switch on is now every `sail verify`: Sail's own
  Cargo target under the Sail cache, proof receipts that skip unchanged
  targets, complete reports and durable jobs. The plain pass-through mode is
  gone. Without `--output json`, the output is plain `cargo verus verify`'s:
  Cargo's lines and Verus's diagnostics on stderr, Verus's own stdout
  (`verification results:: …`, a requested `--output-json` document or the
  `--time` report, rebuilt from the document Sail asks Verus for), and its
  exit code; the `Current evidence: …` summary line is no longer printed.
  `sail verify --output json` now prints a `sail-project-result` envelope (a
  schema-v2 report per target) instead of one schema-v2 report;
  `--measure-fragility` and the portfolio still print one report.
  `--incremental` is accepted and does nothing (deprecated). Setups managed
  verification cannot bind to a receipt (`--target-dir`, Verus `--log`
  options, `--no-verify`, tests, benches, examples, Cargo `--config`
  overrides) are verified as plain `cargo verus verify` verifies them, with
  one `note[SAIL3112]` line and no proof reuse. With `LD_LIBRARY_PATH`,
  `LD_PRELOAD` or a `DYLD_*` loader variable set, which managed runs used to
  refuse, managed verification now runs without proof reuse and prints one
  `note[SAIL3112]` line. Passing
  `-- --output-json` or `-- --time` to managed verification no longer fails
  with "Option given more than once". The conformance harness's Sail arm now
  adds the managed driver's logging flags (`--sail-arm shim` keeps the bare
  shim for diagnosis).
- **Breaking before release: output schema version 2** (#149, ADR 0044).
  `sail verify --output json` writes `schema_version` 2 and the managed
  `sail-project-result` envelope is version 2. Each function's `tier` is
  renamed `establishment` (`confirmed` or `provisional`, unchanged meaning),
  and a new `evidence_tier` says how strong a settled verdict's evidence is:
  `smt_verified` for every `verified` or `failed` verdict today, `null` for
  `unknown` and `provisional`. Counterexample assignments gain `itf`, the
  value in ITF's value encoding, alongside the verbatim `value` and the
  verbatim `get-model` reply. MCP lookups and the agent view carry the same
  two fields. Version 1 was never released, so there is no compatibility
  mode; project results and baselines stored by earlier builds are not read
  and are re-established by the next run. Verdicts, diagnostics and solver
  input are unchanged.
- **`sail new` creates a ready-to-verify project** (#148). `sail new
  [--bin | --lib] [--name NAME] PATH` writes what `cargo verus new` writes,
  made by Sail's own Verus, so the `vstd` dependency always matches the
  Verus Sail runs; `cd PATH && sail verify` then verifies it. The bundled
  `cargo-verus` stays off `PATH`. It refuses an existing non-empty path
  (`SAIL0130`) or an invalid package name (`SAIL0131`), reports a failed
  creation as `SAIL0132` and a missing runtime as `SAIL0101`, creates no
  nested Git repository inside an existing one, and works without `git`
  (VI-0016). The README's *First verification* now uses it instead of
  hand-editing `Cargo.toml` and `src/lib.rs`.
- **New projects, worktrees and sandboxes no longer verify vstd again**
  (ADR 0045, roadmap B1). The first managed run on a machine (`sail verify
  --incremental`, MCP `verify`, jobs, `watch`, repairs) stores the verified
  vstd it built, with its compiled dependencies and receipt, in
  `<cache>/dependency-store/`. The first managed run of any later project
  whose vstd resolves identically (same version, features, dependency
  versions, profile, toolchain, Sail and arguments) starts from that copy and
  verifies only its own crates: on a native Linux host, a new one-function
  project's first run fell from 27.5 s to 1.3 s (MCP `verify`: 1.5 s), and a
  new vest worktree's from 52.3 s to 25.7 s. Cargo's own fingerprints and every receipt check
  still decide reuse; anything else is verified as before. The reused target
  names the run that verified it, carries the new optional `dependency_store`
  field, and the result notes `SAIL3130`. A damaged entry prints
  `warning[SAIL3131]` and vstd is verified normally. The store keeps four
  entries of about 120 MB; `SAIL_DEPENDENCY_STORE_ENTRIES` changes that and
  `0` turns it off. Release archives are unchanged: a vstd built elsewhere
  would print another source path in diagnostics.
- **Fixed: build scripts no longer make managed runs verify vstd again**
  (#119, #120, #121). Three cases made every managed run (`sail verify`,
  MCP `verify`, jobs, `watch`, repairs) rebuild the macro
  dependencies and verify vstd again, about 31 s natively instead of 0.4 s
  unchanged and 1.1–1.4 s after a comment edit:
  - an edit to a crate whose `build.rs` declares no `rerun-if-changed`
    discarded every package's build-script record, not just that crate's.
    Now only the changed package and the packages that depend on it lose
    theirs;
  - a crate depending on serde 1.0.228 never became Current, because the
    `OUT_DIR/private.rs` that serde's scripts regenerate counted as a changed
    input. Files generated inside Sail's own target are now compared by
    content after the run, not across it; their inputs are still compared;
  - a `-p` selection whose closure, in Cargo's workspace-wide resolve,
    reaches a build script that the build never runs (a feature only another
    member enables, a dev-dependency or another platform's dependency) was
    always Unknown. After a finished build, a script package Cargo reported
    no unit of no longer needs a record.

  The "Build-script input declarations were established during this run"
  note now appears only when a script Cargo ran had no current record.
  Verdicts and diagnostics are unchanged.
- **Fixed: the dependency store no longer skips vstd when a query is slow.**
  With one verifier thread (Verus's default on a two-CPU machine), Verus
  prints a `… has been running for N seconds` / `… finished in N seconds`
  note for any query that takes over two seconds. The store treated these
  timing notes as vstd output that seeding would hide and refused to store
  vstd, and, because later runs reuse that same verification, no run stored
  it until vstd was verified again; new projects then verified vstd too.
  The notes are now ignored when deciding whether to store (plain Cargo-Verus
  prints them only when a query happens to be slow); any other output still
  prevents storing. A skipped publication is now recorded as a
  `dependency-store-skipped` event with its reason in `SAIL_JOB_EVENTS`.
- **Fixed: a failing first managed run no longer costs vstd on every later
  run** (#123). When a project's first `sail verify --incremental`, MCP
  `verify` or background job failed a proof or hit a compile error in the
  user crate, Sail discarded the dependencies' build-script records, so every
  later managed run rebuilt them and verified vstd again (about 21–27 s) until
  one passed. A Current, unfocused failing run now keeps them, as a passing
  run does, when Cargo finished its build and ran every recorded build
  script; the next run reuses vstd and any other dependency that verified.
  The failing crate still gets no receipt. Verdicts and diagnostics are
  unchanged.
- **README First verification writes `src/lib.rs`.** The file `cargo new
  --lib` writes is not Verus code, so the README's steps failed with `The
  verus_builtin crate was not imported`; they now write a minimal verified
  `src/lib.rs`.
- **Sail's Verus is pinned to fork `73dea021`** (runtimes
  `engine-runtime-73dea021-linux` and `-macos`). Two more run-to-run
  differences are gone from every Sail verification: `--output-json --time`
  lists modules and functions by name (VI-0017), and errors from several
  modules print in module order (VI-0007). Verdicts and diagnostics are
  unchanged. The runtime's `cargo verus new` now works (VI-0018).
  `scripts/verus-determinism.py` repeats a Verus command and fails on any
  byte difference in solver input, stdout (times blanked), stderr or exit
  code ([determinism record](docs/validation/determinism.md)).
- **Sail runs its own Verus** (ADR 0043). Every verification (`sail verify`,
  `--incremental`, `--output json`, `watch`, MCP, jobs, portfolios,
  `fragility`, repairs) runs the runtime built from Sail's Verus fork, which
  removes known run-to-run variation in the SMT stock Verus emits (VI-0001,
  VI-0015) so the cache hits. Release archives ship it; users install Sail
  and the Rust toolchain only. Sail no longer runs a `cargo-verus` found on
  `PATH`. It uses `SAIL_VERUS_BUILD`, then a runtime in the Sail cache, then
  the bundled one, each validated against its pins. `SAIL0101` now means
  that runtime is missing or invalid (there is no fallback to another
  Verus). `SAIL_CARGO_VERUS` remains a development override and prints
  `warning[SAIL0108]`. `sail engine status` checks the runtime. The README
  creates new projects with `cargo new` plus two `Cargo.toml` entries, since
  no `cargo-verus` need be on `PATH`. Conformance compares Sail on its Verus with plain stock Verus
  (`sail-conformance run --sail-verus stock` keeps the old arm). `--output
  json` reads the per-crate log directory the fork writes (VI-0004 fix).
  `cargo xtask build-verus-engine` writes Verus's toolchain manifest so the
  runtime's `cargo verus new` works (VI-0018).

- The README installs Sail from the release archive (checksum check,
  unpacked `bin/` on `PATH`) and installs the pinned stock Verus and its Rust
  toolchain without a Sail checkout; the source build is a short contributor
  alternative. The repair section says the engine is bundled in both
  archives. `SAIL0101` names the Verus release to install, and `SAIL3120`
  says that from a release install it means a damaged or incomplete unpacked
  directory (or a stale engine in the cache), with the checkout options
  after it.
- `sail --version` reports the exact release version, suffix included
  (`scripts/release.sh` builds with `SAIL_VERSION`, for example
  `0.1.0-rc.1`). `sail --help` no longer lists `sail bench`, a contributor
  tool that is not in the release archives; run without `sail-bench`, it
  says to build it from a source checkout.
- Release archives ship `sail` and `sail-z3` stripped of debug line tables
  (`scripts/release.sh` runs `strip -S`): measured on v0.1.0-rc.1, the Linux
  archive shrinks from 57.5 MB to 42.0 MB (`sail` 76.3 MB to 17.6 MB); the
  macOS archive from 35.3 MB to 35.0 MB, where the engine runtime is most of
  the size.
- `docs/mcp.md` keeps user instructions only; repair validation status is in
  `docs/validation/m7.md`.

- A compile error no longer costs a vstd re-verification. After a Rust compile
  error in the selected crate, managed runs (`sail verify --incremental`, MCP
  `verify`, `sail watch`) verified vstd again on every following run until one
  succeeded; plain `cargo verus verify` keeps it fresh. They now keep the
  dependencies' build-script records when Cargo's own records show that every
  dependency completed and only the selected crate failed. On vest a repeated
  compile error takes 6.7 s instead of 34 s, and the fixed run 25 s
  instead of 52 s (plain: 6 s and 36 s). The failing crate still gets no
  receipt, and any doubt still rebuilds
  ([ADR 0036](docs/decisions/0036-managed-compiler-artifact-families.md#amendment-2026-10-14-l41-compile-errors-confined-to-the-selected-crate)).

- Comparisons after a fix report the fix. `sail compare` and MCP
  `compare_verification` classify a function that passed by Verus's totals
  (reported `unknown`, not attributed one by one) as verified, on either
  side. A repeated friendly name (VI-0010) is compared as one group when both
  sides hold the same number of functions under it and every one has the same
  result on each side; otherwise it stays `incomparable`. On vest, fixing the
  one failing function against a baseline now reads `1 recovered, 3014
  unchanged` in a 2.4 KB MCP reply, where it read `95 incomparable, 2920
  recovered` in 1.26 MB. Verdicts are unchanged: each difference keeps the
  reported `before`/`after` verdicts and flags the totals with
  `before_passed_by_verus_totals`/`after_passed_by_verus_totals`; notes say
  how many functions and names this covers. `sail compare` without
  `--output json` now prints counts by change, the changed functions and the
  notes, instead of one line per function.

- A performance page ([performance](docs/performance.md)) states where Sail
  is faster than plain `cargo verus verify` and where it is not, each claim
  measured on Linux and macOS. `scripts/perf-loops.sh` (edit loops, unchanged
  re-verification and MCP re-queries) and `scripts/perf-agents.sh` (several
  agents on one daemon) reproduce the numbers.

- The commit hook and the `No AI authorship markers` check also reject git's
  hostname-fallback identities (for example `user@machine.local`), which a
  clone without a configured `user.email` produces.

- Honest counts after a failure. When a failing crate's attribution is
  incomplete (for example, vest's duplicate friendly names, VI-0010), the
  functions Sail cannot confirm one by one stay `unknown`. If Verus's own
  totals report no error beyond the failed functions, summaries now report
  those functions as "passed by Verus's totals" instead of `unknown`: a
  failing vest edit reads `0 verified, 1 failed, 3126 passed by Verus's totals
  (not attributed one by one), 0 unknown`. This applies to the
  `--incremental` evidence line, `sail jobs result` and MCP replies
  (`counts.unknown_passed_by_verus_totals`). Summaries also say that Verus's
  totals count verification units (each loop separately), not functions,
  which is why a five-function demo reads `5 functions` against Verus's
  `6 verified, 1 errors`. Report verdicts and the `--output json` schema are
  unchanged.

- Release archives (`sail-VERSION-TARGET.tar.gz`, for
  `x86_64-unknown-linux-gnu` and `aarch64-apple-darwin`) bundle the repair
  engine runtime under `engine/<variant>`, and `sail` now finds it beside its
  own `bin/` directory when no engine is installed in the cache, with the same
  identity and artifact validation. `scripts/release.sh VERSION` builds both
  archives and a draft GitHub release ([releasing](docs/releasing.md)). The
  macOS engine runtime is pinned in `engine/verus/artifact-macos.json` and
  published on the fork as `engine-runtime-13a1176c-macos`
  ([qualification](docs/validation/macos-engine.md)).

- MCP replies are agent-sized. `verify`, `verification_result`,
  `save_baseline` and `get_baseline` now return, by default, a failures-first
  summary and the requested targets' failures, errors and counts; dependency
  targets such as vstd are only counted. Counterexamples show source-level
  variables (`a = 1, b = 0`) without `fuel%…` and other solver internals. The
  JSON is sent once (as `structuredContent`, starting with `summary`), not
  also as text. Every tool's summary states its result. A new `detail`
  argument returns the requested targets' complete reports (`targets`) or
  everything, including raw models (`full`). On a failing demo edit the
  `verify` reply shrank from 4.4 MB to 3.6 KB; on a failing vest edit, from
  18.3 MB to 14.7 KB. The CLI's `--output json` is unchanged.

- `sail mcp` now works in Claude Code. Claude Code (2.1.296 and later) speaks
  MCP revision 2026-07-28, which requires `ttlMs` and `cacheScope` caching
  hints on `server/discover` and `tools/list` results; without them it listed
  no Sail tools ("tools fetch failed"). Both results now carry
  `ttlMs: 300000` and `cacheScope: "public"`. The e2e managed phase registers
  `sail mcp` with a pinned Claude Code CLI and checks that it lists the tools.

- Managed runs on macOS (`sail verify --incremental`, MCP `verify`,
  `sail watch`) now reuse proofs. Before, every run read Historical and
  rebuilt the macro dependencies and verified vstd again, even with nothing
  changed. On macOS, absent Cargo configuration files are now checked at the
  start and end of a run, instead of through their parent directories, which
  Cargo and other programs change all the time. The shared dependency
  build-script records are now read on macOS too. A Cargo configuration file
  created and deleted again within one macOS run is not detected; see
  [freshness](docs/freshness.md#what-these-checks-do-not-catch).

- Sail is licensed under the MIT License (`LICENSE`). `CONTRIBUTING.md`
  states the contribution policy: issues are welcome; pull requests are
  limited to collaborators for now.

- The optional interactive engine runtime is now downloaded from a public
  release on Sail's Verus fork
  (`https://github.com/Chelis-Lang/verus/releases/download/engine-runtime-13a1176c-linux/engine-runtime.tar.gz`,
  the same bytes as before). Building the CI image, `ci/local.sh` and
  `scripts/perf-host.sh run` no longer need `SAIL_ENGINE_ARTIFACT_TOKEN` or
  `gh auth token`; the image build has no BuildKit secret. The runtime pin
  names the release by `repo`, `release_tag` and `asset` instead of a private
  asset id, and every digest check is unchanged.

- `cargo xtask fetch-verus` installs the Rust toolchain the pinned Verus
  release needs (with rustup; without rustup it prints the exact command),
  stops early with the package to install when `curl` or `unzip` is missing,
  and prints the `export PATH=...` line that puts `verus` and `cargo-verus` on
  `PATH`.
- The README is now a user guide: what Sail is, install (source build until
  release binaries exist), installing Verus, first verification, jobs and
  watch, MCP, team cache, maintenance and honest limits with measured numbers.
  Validation status and commit-level evidence moved out of the user guides into
  `docs/validation/` (new: `docs/validation/http-shared-cache.md`).

- Sail's Verus fork (`Chelis-Lang/verus`) is public. `cargo xtask
  build-verus-engine` clones it without a GitHub token. `sail engine status`
  and `sail repair-check` now say that the engine is not installed, name the
  file they expected, and say how to build or install it. `sail repair-check`
  checks this before it submits a job, so a missing engine returns `SAIL3120`
  and leaves no infrastructure-error job. A job whose worker exits without a
  result reports the worker's error instead of a JSON parse error.

- A deep `HOME` or a long `SAIL_CACHE_DIR` no longer silently disables the
  cache daemon. When the default socket path would exceed the Unix limit
  (107 bytes on Linux, 103 on macOS), Sail puts the daemon and job sockets in
  a private per-cache directory, `/tmp/sail-<hash>/`. If the daemon still
  cannot start, `sail verify` prints one `warning[SAIL0003]` line saying why
  (for a path that is too long, at once instead of after a 5 s wait) and
  verifies without the cache, with the same results.
- `--help` works for every command: `sail COMMAND --help`, `sail COMMAND -h`
  and `sail help COMMAND` print the command's usage and exit 0 without
  running it. `sail watch --help` no longer starts a watcher, `sail cache gc
  --help` is no longer rejected, and `sail verify --help` lists Sail's own
  options before `cargo verus verify`'s help.
- `sail jobs list` shows each completed job's currentness (`Current`,
  `Historical` or `Unknown`) as `sail jobs status` does, instead of
  `Unknown` for every job.

- `sail cache projects list` shows each managed workspace's compiled targets
  and receipts: size, when a run last started, its path and whether that path
  still exists. `sail cache projects prune --all | [--older-than DAYS]
  [--missing]` removes them (`--dry-run`, `--json`); the next run of a pruned
  workspace is a cold run. Prune never waits for or removes a workspace that a
  managed run, job or repair is using; it reports it as skipped. `sail cache
  stats` now ends with the managed total (`managed_projects` in `--json`).
  New error codes `SAIL0504` (cannot read `projects/`) and `SAIL0505` (cannot
  remove a workspace). Managed runs now also hold a shared
  `projects/<workspace-key>/workspace.lock`.

- `sail verify --engine interactive` and `sail repair-check` no longer
  return the engine's ``Please cargo build with `--features singular` ``
  error for `by(integer_ring)` lemmas. The engine is built without that
  Verus feature; such a target now falls back to the configured stock Verus,
  like an engine fault, with `engine.established_by: stock-fallback`, a
  `warning[SAIL3124]` and, for a repair, `batch.engine_fault` code
  `SAIL3124` (never accepted). `sail engine status` and the pinned runtime
  (`engine/verus/artifact-linux.json`) record the engine's Verus features as
  `verus_features` (none). The `sail-conformance engine` arm reports units of
  projects that need a feature the engine lacks as `engine-lacks-feature`,
  a separate count, instead of different.

- The optional interactive engine runtime is rebuilt from fork commit
  `13a1176c` (release `engine-runtime-13a1176c-linux`). It adds the VI-0001
  verifier fix: enum `arrow_*` accessors are declared in source order even
  when Cargo builds the Verus macros from the project's own dependency source,
  so engine runs of identical input send identical SMT. Default
  `sail verify` still runs the stock release.

- `sail repair-check` no longer verifies vstd again for each new function.
  Every repair function now shares one Cargo target with the other engine
  runs of the same workspace and arguments, as plain `cargo verus` shares one
  target directory (ADR 0036 amendment). On a native c7i.8xlarge a function's
  first repair dropped from about 40 s to 6.5–8.9 s on HumanEval and from
  about 61 s to 30 s on Vest. A dependency can now be reused on a receipt from
  another repair function's run when its bytes and inputs are unchanged; the
  result names that run. Selected targets still need their own receipt.
  Old per-function targets under `repair-targets-v1/` are no longer used and
  can be deleted.

- A managed `sail verify` that ends in ordinary proof errors now keeps vstd
  and the other compiled dependencies, as plain `cargo verus verify` does.
  Previously the next run rebuilt every package with a build script and
  verified vstd again: the passing run after a fix took about 32 s instead of
  5 s on HumanEval and 50 s instead of 24 s on Vest. Runs that end in a
  compiler error, crash, partial scope or uncertain inputs still rebuild those
  packages. Verdicts, diagnostics and proof receipts are unchanged.
- `sail-conformance` compares diagnostics as a multiset of complete
  messages (ADR 0042), in corpus units and in `rust-verify-test`. Messages
  from different modules may come in any order; each must appear with
  identical bytes the same number of times. Summary lines and other text
  outside messages are still compared byte for byte and in order. A
  difference now names the message (header and location) that is missing
  from sail, only in sail, printed a different number of times, or altered,
  with its first differing line; text outside messages is reported as
  `diagnostics (stderr) outside messages differ at line N`.
- `sail-conformance rust-verify-test` runs Verus with its default thread
  count unless `--verus-threads N` is given (previously one thread). The
  three multi-module tests that failed on both sides with one thread now
  pass (ADR 0019).
- Error codes are listed, with what to do about each, in
  [docs/errors.md](docs/errors.md); `cargo xtask check-error-codes` and a
  workspace test keep that list and the code in step. Codes that named
  internal states were folded into user-meaningful ones. Scripts matching the
  old codes should match the new ones:

  | Old | New | Meaning now |
  |---|---|---|
  | `SAIL0801` | `SAIL0802` | job RPC protocol error (malformed, oversized or incompatible frame) |
  | `SAIL0804` | `SAIL0899` | internal job-service error (new code) |
  | `SAIL0809` | `SAIL0808` | the job failed or its result could not be saved |
  | `SAIL0814` (missing RPC response only) | `SAIL0899` | internal job-service error |
  | `SAIL0901` | `SAIL0902` | proof event rejected; the stream has a gap |
  | `SAIL0902` (journal lock and load failures only) | `SAIL0999` | internal proof-stream error (new meaning) |
  | `SAIL0104` (no cache directory, `sail verify`) | `SAIL3001` | no cache directory |
  | `SAIL1002`–`SAIL1008` | `SAIL1001` | malformed SMT-LIB input |
  | `SAIL2005`, `SAIL2006` | `SAIL2004` | cannot start or keep track of the solver |
  | `SAIL3110` | `SAIL3111` | the managed adapter failed |
  | `SAIL3121` | `SAIL3123` | interactive engine fault; stock result reported |

  `SAIL7105` (a retired repair-gate check) is no longer used.
- Removed `sail-bench seeds` and `sail-bench history`. Their survey results
  stay in `bench/results/`; `sail-bench profile` is the remaining trace
  analysis and no longer takes `--quiet`.
- The optional interactive engine is built from Sail's Verus fork
  (`Chelis-Lang/verus`, pinned in `engine/verus/fork.toml`) instead of the
  upstream commit plus `engine/verus/interactive.patch`. `sail engine status`
  reports `fork_commit` in place of `patch_sha256` (status version 2), and the
  runtime pin records the fork commit. The fork fixes eight known Verus issues
  (VI-0001, 0003, 0004, 0008, 0009, 0010, 0012, 0015): stable declaration,
  trigger and progress-note order, correct `--output-json` success and
  selection, a `function-path` timing field, and per-crate log directories
  under `cargo verus`. Default `sail verify` still runs the stock release.
- Managed runs are 1–3 s faster per edit cycle and warm unchanged runs take
  0.4–1.6 s. Sail now checks a result's currentness by rehashing exactly the
  files the verified target depended on, and identifies toolchain files by
  their file stats. Large workspaces such as Vest now read back Current
  instead of Unknown. A result is never shown as Current when any input it
  depended on may have changed; in doubt it reads back Unknown with the note
  "inputs could not be confirmed unchanged; re-run". See
  [freshness](docs/freshness.md) for the rare cases this does not detect.
- Concurrent managed runs on one workspace now wait for a busy target
  (`SAIL_MANAGED_LOCK_WAIT_SECS`) instead of failing with `SAIL3104`.
- Removed the Python kernel-lease helper, the daemon sysroot handoff endpoint
  (`.sysroots-v1` socket) and the kernel-lease notes on `SAIL3114`.

- Managed verification binds only the environment that `cargo verus` treats
  as input: the variables Cargo, rustc, Verus and Z3 read, plus every variable
  the project declares through `env!`/`option_env!` or
  `rerun-if-env-changed`, recorded per receipt. `PATH` and `HOME` count only
  through the tools and homes they resolve to. Agent sessions, terminals and
  the CLI therefore share one proof context per project: an agent's first
  `sail mcp` verify after a CLI run, or in a new session, no longer verifies
  vstd again. Receipts are version 3; older receipts are not reused.
- MCP `verify` no longer forces the requested targets fresh. It reuses a
  Current report for unchanged inputs, as `sail verify --incremental` does,
  and names the run that established it.
- The project job service runs jobs from different Cargo workspaces
  concurrently, so several agents sharing one daemon no longer wait for each
  other. `SAIL_JOB_WORKERS` sets the bound (default: a quarter of the available
  cores, from 1 to 4). Jobs in the same workspace still run one at a time, in
  submission order, and queue rather than fail.
- Repair job results carry the full report once, as `result`; `repair.batch`
  no longer repeats it as `full`, halving the frame every reader receives
  (4.9 MB to 2.5 MB on a HumanEval repair). Foreground `sail repair-check
  --output json` still prints a standalone repair document with
  `batch.full`.

- `sail-bench repair` no longer records peak RSS or writes a raw sidecar;
  `--raw` is removed. Each invocation's command, stdout and stderr stay under
  `--out`. The report drops its preparation and peak-RSS columns.

- `sail_api::jobs::Client` no longer caches decoded Results. Removed
  `Client::with_result_decoding_cache`, `without_result_decoding_cache`,
  `with_socket`, `call_cancellable` and `CancellableError`; use `Client::new`
  and `call`, or `call_with` to abandon a call by shutting down its stream.
- `sail mcp` direct job reads report plain errors: `SAIL0813: job read failed:
  …` (`{"error":"read_failed"}`) and `SAIL0813: job read cancelled`
  (`{"error":"cancelled"}`), instead of reproducing the CLI's error text and
  exit code.

- Remove the `SAIL_JOB_RPC_TIMINGS` diagnostic and the daemon's
  `rpc-timings.json` export. Job reads are unchanged: every Status and Result
  read still re-reads and hashes the job's output and checks input freshness.

- Interactive engine: remove prepared-lowering reuse and the same-input
  oracle. Repairs no longer pay for preparation, and progress events no longer
  rebuild every function name per obligation. A one-round native candidate
  measured 1.70× M6 on HumanEval and 1.54× on Vest. Removed
  `batch.preparation`, `engine.persistent_preparation`,
  `SAIL_ENGINE_PERSISTENT_PREPARATION` and `sail-conformance engine`'s
  `--oracle*` options; `sail-bench repair` no longer reports `SAIL7105`.

- Fix managed focused checks (`sail verify --incremental -- --verify-function
  …`) failing with `SAIL3107` when the source matched the last focused build.
  Sail now cleans `<target>/verus-partial`, where `cargo verus focus` builds.
- Fix managed runs that were always Unknown (`SAIL3114
  native-observer-setup-unavailable`) on workspaces, such as Vest, whose
  members resolve dependencies the selected package never builds. Proof-time
  coverage now spans the selected targets' dependency closure; a Cargo unit
  outside it reports `native-observer-scope-exceeded`.
- `sail-bench repair` reports `SAIL7110` for an M6 check that ended in a Sail
  error; such a sample never counts as M6 time.

- Add `sail-bench repair prepare|run`, the M7 repair acceptance workload. It
  replaces `scripts/m7-repair-bench.py`, which stopped at the first refusal.
  The new workload records every M6 (focused then full) and M7 (one repair
  batch) sample, keeping its refusal, flags and timings, and continues the run.
  `sail-bench report` applies the gate per catalogue in `docs/benchmarks.md`
  and lists every failing sample:
  - `SAIL7101`: an invocation timed out, failed to start or printed no JSON;
  - `SAIL7102`: the full evidence is not Current;
  - `SAIL7103`: M7 used other than one compiler driver;
  - `SAIL7104`: M7 is not a real engine batch;
  - `SAIL7106`: the outcome differs from the catalogue;
  - `SAIL7107`: the M6 and M7 outcomes differ;
  - `SAIL7108`: fewer than three complete rounds;
  - `SAIL7109`: the median whole-loop speedup is below 2×.

  Committed results are compact. A raw sidecar (`--raw`, by default under
  `--out`) holds arguments, full errors and canonical outcomes, and its sha256
  is recorded in the result. Use `--resume` to continue an interrupted run.
  See [M7 repair acceptance](docs/bench/m7-repair-acceptance.md).

- Add evidence commands for completed jobs: `sail explain`, immutable named
  baselines (`sail baseline save|list|get`) and `sail compare` against an
  earlier job or baseline, plus the MCP tools `explain_failure`,
  `save_baseline`, `list_baselines`, `get_baseline` and
  `compare_verification`. Comparisons label transitions as regressions only
  when contexts and scopes agree. Baselines are always historical and survive
  job pruning. Add a version-one proof-event journal (`sail jobs events`, MCP
  `verification_events`) with resumable cursors. Stock verification writes no
  proof events yet, so a finished stock job returns an empty terminal page
  with an explicit `SAIL0903` gap until the optional interactive engine lands. The job endpoint socket is now
  `jobs-v1-proof-v1-*.sock`; a running older job service is not reused. See
  [workspace verification](docs/workspace-verification.md#evidence-from-completed-jobs)
  and [the MCP guide](docs/mcp.md#evidence-tools).

- Shared HTTP cache: move trust and configuration filesystem work onto owned
  helpers, so status and lookups never block on a stalled mount (#76). Start a
  configured HTTP client asynchronously when the daemon binds, let lookups wait
  for that setup within the existing 250 ms budget, and deliver verified replies
  directly to concurrent readers. Reuse an unchanged loopback connection pool on
  reload, read exact small bodies without an extra EOF read, and reject a
  private CA file that contains no PEM certificate.
  Lookup deadlines, signature and trust checks and the local-solver
  fallback are unchanged. Development and test builds optimize
  `curve25519-dalek` arithmetic; release builds are unchanged. See
  [the HTTP shared cache guide](docs/http-shared-cache.md).

- Add explicit managed workspace verification with complete per-target reports,
  successful proof receipts, and verification-context isolation. Linux supports
  precise missing-configuration observation; macOS remains conservative and may
  reverify after unrelated directory activity.
- Add persistent local verification jobs, background submission, status/results,
  cancellation, diagnostics, and workspace-aware watch and MCP job tools.
- Add optional authenticated HTTP shared-cache reading and signed publication,
  private connection settings, and a deployable local/private team server.
- Record complete frontend-reuse acceptance, full local conformance and measured
  freshness costs. Preserve conservative macOS currentness and explicit bounded
  failures; default verification and existing SMT verdict policy stay unchanged.


- Add feature-scoped Singular source builds, validated runtime identities, and
  an optional local conformance environment for integer-ring examples and the
  pinned memory allocator.

- Keep portfolio mode and seed provenance in compact MCP result lookups and
  summaries. Unknown summaries no longer infer an unobserved resource failure.

- Failing crates with incomplete attribution no longer confirm successful
  timing entries that may hide bit-vector failures (VI-0003). They report
  uncertainty while preserving Verus's raw fields and diagnostics. MCP retires
  old persisted result records; reverify to establish current results.

- `sail bench` runs the installed workload tool with unchanged arguments and
  standard streams.

- Fresh fragility measurements force reverification in a locked Sail-owned
  target, preserving the caller’s Cargo artifacts and dependency compilation.

- Join fragility captures to functions by exact transcript hashes and check
  order; expose conservative function scores in JSON and MCP on request.
- Require reports for every requested verifying Cargo target before accepting
  a portfolio proof; reject ambiguous or unsupported target coverage.

- Exercise a real seeded proof, cold and warm, in the fast end-to-end check.
  Bound daemon readiness to sixty seconds and fail early when the daemon exits.

- Exclude skipped timing successes from function-scoped reports and portfolio
  acceptance (pinned Verus issue VI-0009).

- Explicit complete-run seed portfolio mode, retained attempt evidence, MCP
  selection, and isolated protocol-v4 cache namespaces (ADR 0020).

- Avoid adding a second progress-suppression flag to the deep suite example
  that supplies it itself. Verification arguments remain identical on both sides.

- Exclude overlapping deep suites and source rebuilds with exclusive build
  ownership; reject concurrency before materialized input cleanup.

- Deep tier: Verus's own `rust_verify_test` suite (4,695 tests) runs
  plain and through `sail-z3`, test by test (ADR 0019).
  - `cargo xtask build-verus-source` builds the pinned Verus commit from
    source with vargo, the pinned z3 and toolchain, under
    `<cache>/verus-src-build/<commit>`, and prunes it to what the tests
    need.
  - `sail-conformance rust-verify-test [--filter S]... [--every N]
    [--jobs N]` compares outcomes, exit codes and diagnostics, classifies
    plain-Verus flakiness separately, and exports a reproduction for each
    difference.
  - `ci/run.sh deep-rvt [cache]` (local-only) runs both, optionally also
    with the cache daemon.

- Preserve solver stderr during cached verification. Publish replies only after
  a clean, silent session completes; warning sessions always re-solve. Refuse
  older daemon and cache formats that could suppress diagnostics.

- Required `CI completion` rejects failed, cancelled and skipped gates,
  including CI image failures. Branch protection requires an updated branch;
  every CI job now has at most ten minutes.

- A shared cache tier (ADR 0017, `docs/trust.md`). Its entries are signed
  with ed25519 and verified before use. Each signature binds the key, the
  reply hash, the command, the solver identity, the platform class, the
  effort and the format version.
  - `sail serve --shared DIR` (`SAIL_SHARED_STORE`) consults the store on
    local misses, with a 250 ms timeout (`SAIL_SHARED_TIMEOUT_MS`) and a
    back-off after a timeout. Verified hits are copied locally with
    provenance `shared:<key id>`. Every failed check is a miss. Entries
    for another solver or platform class are refused and counted.
  - `sail cache keygen --out FILE`, `sail cache trust add|list|remove`,
    and `sail cache publish --to STORE --key FILE [--filter ...]
    [--dry-run]`. Only local pinned-solver entries are published: never
    shared copies, and never `unknown`s the serving policy would not serve.
  - `STATS` gains `shared_*` counters and `INFO` a `shared` section;
    `sail status` shows both. The protocol version is unchanged.
  - The daemon now records each session's solver identity in the entries it
    stores. Entries stored earlier are not published.
- `sail mcp`: an MCP server on stdio (`docs/mcp.md`, ADR 0016). Its tools:
  - `verify`: a crate, module or function, through `sail verify --output
    json`;
  - `counterexample`: models and diagnostics from the latest run;
  - `cached_result`: the latest known verdicts, with when and how they were
    established and whether the sources changed since;
  - `fragility`: opt-in, exact captured-query replay with conservative
    per-function scores and explicit unavailable attribution.

  Calls can be cancelled. Results are kept per project under
  `<cache>/mcp`.
- `sail verify --output json`: one schema-v1 JSON document on stdout
  (`docs/output-schema.md`, ADR 0014). It has per-function verdicts with tier
  and provenance, and per-obligation results with stable identities, effort,
  cache sources and counterexample models. It also carries Verus's
  diagnostics as data. stderr and the exit code are unchanged.
- `sail-z3`: with `SAIL_PROVENANCE_DIR` set, a cached session records how many
  replies the cache served (ADR 0014).
- `sail status [--json]`: the daemon's versions, uptime, cache root, log,
  disk and memory tiers, write queue and counters. Exits 4 (`SAIL0401`)
  when no daemon is listening (ADR 0015).
- `sail cache stats|verify [--remove]|gc --max-bytes N|clear --yes`, on the
  daemon's cache root or `--cache DIR` (ADR 0015).
- Daemon: an in-memory tier in front of the disk tier
  (`--memory-bytes`, `SAIL_DAEMON_MEMORY_BYTES`, default 256 MiB). `PUT`s
  are written behind, through a bounded queue drained on shutdown. The
  daemon stops after 30 minutes without connections
  (`--idle-timeout`, `SAIL_DAEMON_IDLE_TIMEOUT`), logs to
  `<cache root>/daemon.log`, stops cleanly on SIGINT, SIGTERM and SIGHUP,
  and removes its socket on exit.
- Daemon protocol: an `INFO` operation; `STATS` reports `memory_hits` and
  `dropped_puts`. The protocol version is unchanged (ADR 0015).
- `sail watch [ARGS...]`: re-runs `sail verify` as sources change. Edits
  cancel the run in flight and restart it once they settle.
- `sail fragility`: opt-in fragility measurement. Runs `cargo verus verify`
  once through `sail-z3` in pass-through with tracing, then re-runs every
  captured solver session under N configurations of the same pinned Z3
  (reseeds, and optionally semantics-preserving assertion shuffles), and
  reports per-check answer and effort distributions, the share of the
  rlimit used, stability classes and scores (`--json` for the full
  report; `--output json` also works). Partial selections run
  `cargo verus focus`. It changes no verdict and never touches the cache
  (ADR 0018). The MCP `fragility` tool now runs it.
- `sail-bench fragility`: the fragility census over corpus units, written
  to `bench/results/fragility-census-*.json` and rendered by
  `sail-bench report` (ADR 0018).
- `sail verify`: runs `cargo verus verify` with the same arguments, through
  `sail-z3` and the cache daemon (started on demand).
- `sail-bench warm` and `sail-bench edit`: the warm (no change) and
  single-function body and specification edit workloads, each run against a
  fresh `sail serve` with conformance checked on every sail run. Edits come
  from `corpus/edits.toml`. `sail-bench report` renders both (ADR 0012).
- Daemon protocol: a `STATS` operation reporting the daemon's counters
  (ADR 0012).
- `sail serve`: the daemon, serving a local disk cache over a Unix socket.
  `sail-z3` with `SAIL_DAEMON_SOCKET` set serves replies from the cache and
  starts the pinned Z3 only on a miss, replaying the whole session prefix
  (ADR 0011).
- `SAIL_DAEMON_TIMEOUT_MS`: the shim's daemon client timeout (default
  10,000 ms).
- `sail-z3` in cached mode exits when its solver dies, as pass-through does,
  instead of waiting for stdin to close. A reply cut short by the solver's
  death is never stored. Fault-injection tests: `docs/fault-injection.md`.
- Workspace skeleton, CI fast tier and AI-authorship guard.
- `sail-z3`: a pass-through Z3 shim for Verus (`VERUS_Z3_PATH`), with an
  optional trace tap (`SAIL_TRACE_DIR`).
- `cargo xtask fetch-verus`: installs the pinned Verus release.
- `sail-bench profile|seeds|history`: query-time profile, seed stability and
  history-dependence analyses over shim traces.
- `sail-conformance`: `cargo-verus` corpus units (with Verus dependencies
  patched to the pinned source in a scratch copy), project requirements
  (skipped and reported when unavailable), and the standard-tier corpus.
- Add isolated native temporal jobs through a pinned D.I.V.E. library:
  exhaustive finite checking, admitted temporal properties, sampled simulation
  and complete-trace validation. Authenticate worker bytes and request identity,
  enforce parent deadlines and cancellation, retain native evidence alongside
  reversible admitted ITF values, and refuse unsupported host capabilities.
  This developer API does not change Verus commands or introduce a TLC backend.
- Add `sail runtime capabilities` and `sail runtime execute` for versioned raw
  SMT batches and incremental transcripts through Sail's bundled pinned Z3.
  Complete solver evidence is attributed and cached separately from Verus;
  unknown, timeout, cancellation and malformed responses remain explicit.
