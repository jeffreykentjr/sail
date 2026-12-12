# Release-candidate validation

**Current release** [Sail 0.4.2](https://github.com/jeffreykentjr/sail/releases/tag/v0.4.2) was published on 2026-12-10 from
`a47caaf0c1f7a9cc3f79b0540cd89f4bb9753bd7`. Both native archives are attested, and all 17
matching crates are available on crates.io.

## 0.4.2 release

The Linux x86-64 archive was built on native EC2 in us-east-1. The macOS
arm64 archive was built on the EC2 mac2.metal host in eu-west-1. Both used
the exact merged source of [PR 882](https://github.com/jeffreykentjr/sail/pull/882), which includes
[PR 880](https://github.com/jeffreykentjr/sail/pull/880). The staged package index, first-use proof
bundle and bundled engine were checked again after unpacking.

| Archive | Bytes | SHA-256 |
|---|---:|---|
| `sail-0.4.2-aarch64-apple-darwin.tar.gz` | 74,294,954 | `8dd61533805cf5a279d722dcad8b6cd4d2aa38f960793892eebeddd27fdb41af` |
| `sail-0.4.2-x86_64-unknown-linux-gnu.tar.gz` | 78,306,795 | `aae2a01c9bed4e848468a759f88c5ec42d8354e4a6df100bf3f0f5c1abf29c83` |

- On fresh Ubuntu, 0.4.1 reproduced both Linux Kani compiler failures in
  a user namespace. The release verified both fixtures with and without
  the namespace, reused the eligible result and found each deliberately
  false assertion. Native Kani conformance matched 78 harnesses over
  three rounds. All seven native fault controls passed, including the
  delegated memory cap. See the [Kani qualification](kani-linux-c-driver.md).
- Native Linux and macOS served the shipped vstd proof across all four
  archive selections with a populated engine cache. The two false library
  edits exited 101 and the restored source exited 0, retaining the original
  establishing proof in all three runs. The larger private project was
  unavailable. Fedora's different native macro bytes produced a diagnosed
  cold verification. See the [Verus qualification](verus-dependency-reuse-881.md).
- The full native Linux workspace, solver and end-to-end gates passed.
  The Apple silicon host gate passed all 1,743 tests, including a daemon
  test that needed one retry. Nextest also flagged an open output handle
  in the passing MCP comparison test. A prior single-thread libtest run timed out
  in the portfolio guard. The passing run used default libtest thread
  selection for that test, preserving every assertion and timeout.
  [All required hosted checks passed](https://github.com/jeffreykentjr/sail/actions/runs/48438218499).
- All four deep corpus arms agreed on 159 units and
  13,166 functions each. The two optional Singular projects
  were skipped. All 205 mutants and both reverts for each of four
  catalogues matched stock. The fork test-suite controls and stock oracle
  passed on the final commit. The full fast and standard suites also passed.
- The [attestation workflow](https://github.com/jeffreykentjr/sail/actions/runs/48470169703) signed both draft
  archives. Downloaded assets matched the native copies. Both attestations
  and the installer's required-attestation path passed before publication.
- The [publication workflow](https://github.com/jeffreykentjr/sail/actions/runs/48470376216) uploaded all 17
  packages. The downloaded package archives matched the public registry
  checksums, and repackaging the tagged source reproduced all 17. A fresh
  `cargo +1.99.1 install sail-solve --version 0.4.2 --locked` on Linux and
  macOS installed all four binaries. The installed CLI passed the Kani
  positive and counterexample controls and the Verus failing-edit sequence
  using the released engine.

## 0.4.1 release


Sail 0.4.1 is 0.4.0 at the repository's new address, `jeffreykentjr/sail`,
with no runtime changes. Both archives were built from `ffea052d`. Linux was
built on a local x86-64 host inside the CI image
`sail-ci:6c19f5c8d397b61c-core`. macOS was built on EC2 mac2.metal
(eu-west-1, macOS 27.2.1) with the pinned Sail toolchain and the verifier's
minimal `1.99.1` plus `rust-src`; no US region had Mac capacity.
`scripts/release.sh package` assembled the four assets on the Mac, and
`THIRD-PARTY-NOTICES` was current on both platforms. Before the version PR
(#876), `ci/run.py gate` passed in the CI image, `ci/run.py host` passed on
the Mac (clippy clean, 1740 tests, none failed) and
`publish-crates.py --dry-run` passed for 17 packages.

| Archive | Bytes | SHA-256 |
|---|---:|---|
| `sail-0.4.1-x86_64-unknown-linux-gnu.tar.gz` | 78,282,056 | `9eff4c6696f15f8633a4c3272e7b1b301820ef64dca2a77c20e7cf3434ddc8cc` |
| `sail-0.4.1-aarch64-apple-darwin.tar.gz` | 74,271,881 | `e8922ad27339ed9c150ebdba13f5d8ead8472480e5065b8464a4f5745dff9cfa` |

- Both staged trees pass the stage self-check: `sail --version` and `sail mcp`
  report `0.4.1`, and `sail engine status` selects the bundled engine.
- `scripts/release-smoke.sh` passes on both: Linux in a fresh Ubuntu 24.04
  container and macOS in a fresh directory, each with only rustup, `1.99.1`
  and `rust-src` and no `cargo-verus`. Both serve the shipped vstd proof on
  the first verify and accept `repair-check` through the bundled engine.
- [Attestation run 48135490912](https://github.com/jeffreykentjr/sail/actions/runs/48135490912)
  passes against the draft, and
  `gh attestation verify --repo jeffreykentjr/sail` succeeds for both
  archives. The draft's downloaded assets match these checksums.
- The candidate's `scripts/install.py --version 0.4.1 --require-attestation`
  and the action's install step with its default version install the Linux
  archive from the draft and report `sail 0.4.1`. The same installer
  installs 0.4.0, which the installer tagged `v0.4.0` now refuses
  (`SAIL4215`: its attestation check names only `Chelis-Lang/sail`).
- Immediately before publication, the release assets matched these
  checksums, and `gh attestation verify` succeeded for both archives again.
- [Crate publication run 48139629772](https://github.com/jeffreykentjr/sail/actions/runs/48139629772)
  passes from the tag. All seventeen packages are on crates.io at 0.4.1.
  `cargo +1.99.1 install sail-solve --version 0.4.1 --locked`, run into a
  fresh root with an empty Cargo home and a minimal environment, resolves
  `dive-api` and `dive-ir` 0.2.0 from crates.io and installs `sail`,
  `sail-kani-supervise`, `sail-runtime-worker` and `sail-solve-z3`. The
  installed `sail --version` prints `sail 0.4.1`.
- D.I.V.E. is unchanged at 0.2.0.

## 0.4.0 release

Both archives were built from `1f5301bf`. Linux was built on a native
release-lane host (c7i.8xlarge, us-east-2) inside the CI image
`sail-ci:6c19f5c8d397b61c-core`. macOS was built on EC2 mac-m4.metal
(us-east-2) with the pinned Sail toolchain and the verifier's minimal `1.99.1`
plus `rust-src`. `scripts/release.sh package` assembled the four assets on the
Mac, and `THIRD-PARTY-NOTICES` was current on both platforms. Before the
version PR (#862), `ci/local.py gate` passed on a native host and
`publish-crates.py --dry-run` passed for 17 packages.

| Archive | Bytes | SHA-256 |
|---|---:|---|
| `sail-0.4.0-x86_64-unknown-linux-gnu.tar.gz` | 78,265,026 | `73055f18b7e7350749386f609567e9b21b9e652ca400d558133b350d76d9727a` |
| `sail-0.4.0-aarch64-apple-darwin.tar.gz` | 74,239,428 | `15662e2fadefd8ffb55d30d28ca66bb61d8a41c468b6e39d86c286cf8c8f96d5` |

- Both staged trees pass the stage self-check: `sail --version` and `sail mcp`
  report `0.4.0`, and `sail engine status` selects the bundled engine.
- `scripts/release-smoke.sh` passes on both, with only rustup, `1.99.1` and
  `rust-src` available and no `cargo-verus`.
- `sail engine install --backend kani` authenticates `sail-kani-0.68.0-2`
  (Linux) and `sail-kani-0.68.0-4` (macOS).
- On each platform, a one-harness project returns `bounded_success` on its first
  run (Linux 7.34 s, macOS 9.47 s) and replays its receipt on an unchanged rerun
  (0.05 s, 0.06 s).
- `ci/run.py host` on the Mac at `1f5301bf`: clippy is clean and 15 tests fail.
  All 15 are non-Kani and are the host-environment set recorded in
  [macOS Kani validation](kani-macos.md).
- [Attestation run 46575923955](https://github.com/Chelis-Lang/sail/actions/runs/46575923955)
  passes against the draft, and `gh attestation verify` succeeds for both
  archives.
- Kani qualification is in [native Kani qualification](kani-native-qualification.md)
  and [macOS Kani validation](kani-macos.md).
- Immediately before publication, the downloaded release assets matched these
  checksums, and `gh attestation verify` succeeded for both archives again.
- [Crate publication run 46662259559](https://github.com/Chelis-Lang/sail/actions/runs/46662259559)
  passes from the tag. All seventeen packages are on crates.io at 0.4.0.
  `cargo install sail-solve --version 0.4.0 --locked`, run into a fresh root
  with an empty Cargo home and a minimal environment, resolves `dive-api` and
  `dive-ir` 0.2.0 from crates.io and installs `sail`, `sail-kani-supervise`,
  `sail-runtime-worker` and `sail-solve-z3`. The installed `sail --version`
  prints `sail 0.4.0`.
- The release body comes from the notes as revised after the candidate
  (#864). The archives and their source commit are unchanged.
- D.I.V.E. is unchanged at 0.2.0.

## 0.3.1 release

Both archives were built from `f01027f6`: Linux on a native release-lane host
(c7i.4xlarge) inside the CI image `sail-ci:6c19f5c8d397b61c-core`, macOS on EC2
mac-m4.metal (macOS 27.2.1) with the pinned Sail toolchain and the verifier's
minimal `1.99.1` plus `rust-src`. No mac-m4.metal capacity was available in
us-east-1, so the Mac host ran in us-east-2. `scripts/release.sh package`
assembled the four assets on the Mac, and `THIRD-PARTY-NOTICES` was current.

| Archive | SHA-256 |
|---|---|
| `sail-0.3.1-x86_64-unknown-linux-gnu.tar.gz` | `ab1fbb2dde49681bb8ecfd24f2f4f62e03df68567712ab893f0445fb61f18128` |
| `sail-0.3.1-aarch64-apple-darwin.tar.gz` | `fbc2a8e3ab17d9197f2c23a2acf9f2c85e280433591f6cb09a9802fd18ad5fa5` |

- `scripts/release-smoke.sh` passes on both archives: Linux on a fresh
  release-smoke host with only rustup, `1.99.1` and `rust-src`; macOS in a
  fresh directory with only that toolchain on `PATH` and no `cargo-verus`.
  Both select the bundled runtime, verify the new and edited project and
  accept `repair-check` through the bundled engine; `sail --version` prints
  `sail 0.3.1`.
- [Attestation run 46147389724](https://github.com/Chelis-Lang/sail/actions/runs/46147389724)
  passes; `gh attestation verify` succeeds for both archives, checked again
  immediately before publication.
- [Crate publication run 46149474384](https://github.com/Chelis-Lang/sail/actions/runs/46149474384)
  passes from the tag; all seventeen packages are on crates.io at 0.3.1,
  with `sail-kani` new.
  `cargo install sail-solve --version 0.3.1 --locked` into a fresh root with an
  empty Cargo home and a minimal environment resolves `dive-api` and `dive-ir`
  0.2.0 from crates.io, and the installed `sail --version` prints
  `sail 0.3.1`.
- D.I.V.E.'s `check-release-docs.py` is clean for 0.2.0 with Sail 0.3.1 before the tag.
- S7, Sail with D.I.V.E. 0.2.0 against standard TLC:
  [Sail record](sail-dive-0.2-vs-tlc.md) and D.I.V.E.'s
  [`2026-11-27-release-s7-sail-vs-tlc-5bb88063.json`](https://github.com/Chelis-Lang/dive/blob/main/conformance/reports/perf/2026-11-27-release-s7-sail-vs-tlc-5bb88063.json).
  The release notes quote this first run. The S7 rerun on the release commit,
  [`2026-11-28-release-s7-sail-vs-tlc-f01027f6.json`](https://github.com/Chelis-Lang/dive/blob/main/conformance/reports/perf/2026-11-28-release-s7-sail-vs-tlc-f01027f6.json),
  is within 4 % on every figure (MCLamportMutex 1.3x in both), with no
  disagreements. Both ran on a fresh c7i.8xlarge in us-east-1.

## 0.3.0 release

`scripts/release.sh 0.3.0` built both platforms from `e85e3d2b`: Linux on a
native release host inside the CI image, macOS with a separate Rustup home
holding the pinned Sail toolchain and the verifier's minimal `1.99.1` plus
`rust-src`. A first attempt stopped before upload because the default Mac
toolchain had extra components; the factory refused it as designed.

| Archive | SHA-256 |
|---|---|
| `sail-0.3.0-x86_64-unknown-linux-gnu.tar.gz` | `257fc181b118950292e0c7fcc23e61d0531dce9c95191ab50f695e595e7d251a` |
| `sail-0.3.0-aarch64-apple-darwin.tar.gz` | `cac2ba73defbb6ca46c68efbc09e84725a467ecf1993d8e8cbf7edb47aaaf51f` |

- `scripts/release-smoke.sh` passes on both archives: Linux on a fresh
  release-lane host with only rustup, `1.99.1` and `rust-src`; macOS in a fresh
  directory with only that toolchain on `PATH` and no `cargo-verus`.
- [Attestation run 44551940890](https://github.com/Chelis-Lang/sail/actions/runs/44551940890)
  passes; `gh attestation verify` succeeds for both archives.
- [Crate publication run 44552821347](https://github.com/Chelis-Lang/sail/actions/runs/44552821347)
  passes from the tag; all sixteen packages are on crates.io at 0.3.0, with
  `sail-dive` new.

## 0.2.0 release

[Attestation run 41829722273](https://github.com/Chelis-Lang/sail/actions/runs/41829722273)
passes on the tagged source. Both uploaded draft archives match the qualified
bytes and independently verify before publication. The
[crate publication workflow](https://github.com/Chelis-Lang/sail/actions/runs/41830064285)
passes from that exact tag/commit; all eighteen public package archives and
VCS identities match the approved merged-source packages in
[PR #661](https://github.com/Chelis-Lang/sail/pull/661).

Archive builds retain their actual `e6adf3c0` identity. Final source `3d7782bf`
changes only documentation and separately qualified dev/test dependency-debug
settings relative to that build; release inputs are identical. See the
[release notes](../release-notes/0.2.0.md) and [performance](../performance.md)
for user-visible scope and remaining first/full-path, tiny-edit and Mac Anvil
limitations. The [0.2.0 record](stable-candidate.md) holds exact archive hashes
and the separate native published-consumer results.

## 0.1.0 release

The 0.1.0 archives were rebuilt from `b56889f1` with the rc.7 procedure,
then attested (workflow run 40796280564) and verified before the release was
published. Both platforms passed `release-smoke.sh` and the install walkthrough.
The Linux walkthrough ran under umask 002 and served the shipped vstd proof on
the first verify (10.9 s, against 29.5 s for rc.7 with #591).

| Asset | Bytes | SHA-256 |
|---|---:|---|
| `sail-0.1.0-x86_64-unknown-linux-gnu.tar.gz` | 56,852,091 | `99bccf151ad0ea426ed781af798204496a96d90ad69153116ace0d91bf9a5588` |
| `sail-0.1.0-aarch64-apple-darwin.tar.gz` | 58,217,950 | `169b8c0e2a08348315acea9270d537a9b34cb89fc5563b0c9851aca5ea697d30` |

## rc.7 candidate

Candidate source `8797ccd4` (on main), fork runtime `47fb3be6` (Verus
0.2026.10.18.7d82994, Rust 1.99.1), CI image `sail-ci:587662778c7e8f88-core`.
Its Rust sources equal `1415ff47`; the later commits change only docs, README
and third-party notices. All runs are from 2026-10-28.

| Asset | Bytes | SHA-256 |
|---|---:|---|
| `sail-0.1.0-rc.7-x86_64-unknown-linux-gnu.tar.gz` | 56,853,649 | `d950044aa1a7a5b865f52d441ac4e539119b7ebead7b8a5e828486ab4a7a773b` |
| `sail-0.1.0-rc.7-aarch64-apple-darwin.tar.gz` | 58,217,800 | `59cce7c3c5342c3f16bf052a9ed1870d8579d3f8b2e90a4579326ca1af10da21` |

Bundled engine manifests: Linux `d6096d5b…e44b`, macOS `ea6853a8…9996`.
The rc.7 draft (deleted after 0.1.0 shipped) targeted `8797ccd4`. Workflow run 40762232461 of
`attest-release.yml` attested both archives, and
`gh attestation verify --repo Chelis-Lang/sail` passes for each.

## Gates

Linux gates ran on native EC2 c7i.8xlarge, us-east-1, one lane per row
(ADR 0038). macOS ran on EC2 mac-m4.metal, us-east-1c, macOS 27.0 (26A428).

| Gate | Result |
|---|---|
| `ci/local.py gate` | Pass: `1209 tests run: 1209 passed, 54 skipped`; fmt, clippy, doctests, rustdoc, `layering ok (20 crates, 3 extension crates)`, deny, benchmarks page |
| `ci/local.py solver` | Pass: `51 tests run: 51 passed, 1212 skipped`, fault injection included |
| `ci/local.py e2e`, every phase plus `extra` | Pass: identical to `cargo verus verify` (exit 101; 20,247 cache entries); managed acceptance; `claude-code: listed 18 sail tools on protocol 2026-07-28`; real repair CLI/MCP acceptance |
| `ci/local.py conformance fast pr` | Pass: every arm 33 same, 0 unstable, 0 different, 0 infra errors; 311 functions; engine 32 focused |
| `ci/local.py conformance fast` | Pass: every arm 147 same, 0 unstable, 0 different, 0 infra errors; 3,451 functions; engine 146 focused |
| `ci/local.py conformance standard` | Pass: every arm 159 same, 0 unstable, 0 different, 0 infra errors; 13,166 functions; anvil same in every arm; HumanEval mutants 21 of 21 same, 0 false verified |
| `ci/local.py conformance deep` | Pass: every arm 159 same, 0 unstable, 0 different, 0 infra errors; 13,166 functions; the two Singular projects skipped (binary releases do not support Singular). Four one-round mutation cohorts below |
| `ci/local.py deep-rvt` and `deep-rvt cache` | Pass: every fork arm (direct, cache-fill, cache-warm) 4,902 tests, 4,902 same, 0 unstable, 0 different; all 4,839 nonignored tests pass. Stock control: 0 different; 3 and 4 unstable `output_json` tests (allowed, ADR 0042) and the two known `cargo::cargo_new_*` source-build failures (VI-0018) |
| `scripts/verus-determinism.py --runs 3` | Pass: `320 of 320 deterministic over 3 runs` (fast tier direct inputs) |
| `ci/run.py host` on macOS | Pass: clippy clean; `1198 tests run: 1198 passed, 54 skipped` |
| Release build and packaging | Pass on both platforms: `THIRD-PARTY-NOTICES is current`; self-check selected the bundled engine; proof record and verify passed; `sail --version` prints `sail 0.1.0-rc.7` |
| `scripts/release-smoke.sh` on each archive | Pass on both: bundled runtime selected, release proof served, edited verification, repair accepted through the bundled engine |
| Install and README walkthrough | Pass on both with empty Rust homes and `install.py --version 0.1.0-rc.7 --install-toolchain`: attestation verified, `sail new`, first verify, edit, revert and two unchanged runs. Linux under umask `002` refused the shipped proof (#591, below). MCP `tools/list` reports 18 tools and version `0.1.0-rc.7`, checked with direct JSON-RPC (the real Claude Code client listed 18 tools in the e2e gate) |

Deep-tier mutation cohorts, one round each (Comparisons, Same, Unstable,
Different, False verified, Infra):

| Cohort | Mutants | Result | Loop speedup |
|---|---:|---|---:|
| CapybaraKV | 53 | 56, 56, 0, 0, 0, 0 | 1.99× |
| HumanEval | 52 | 55, 55, 0, 0, 0, 0 | 2.78× |
| IronKV | 48 | 51, 51, 0, 0, 0, 0 | 1.42× |
| Vest | 52 | 55, 55, 0, 0, 0, 0; one accepted divergence (VI-0003) | 1.13× |

Every ordinary and forced revert got the original's own answers, with one
daemon per round. These speedups come from a host that ran only the deep tier.

## Findings

- [#591](https://github.com/Chelis-Lang/sail/issues/591): `scripts/install.py`
  created directories with the caller's umask. Under Ubuntu's default `002`
  they were 0775 against the indexed 0755, so the shipped vstd proof was
  refused with a `SAIL3138` note that blamed the toolchain or Verus, and the
  first Linux verify took 29.5 s instead of serving the proof. Verdicts were
  correct. macOS (umask 022), `release-smoke.sh` and plain `tar` extraction
  were unaffected. Fixed on main by #593 (`f7970dea`), after the candidate
  commit; the archives do not contain the installer.
- macOS Vest revert outliers: two of six performance rounds missed the fast
  revert path (about 12 s instead of 1.1 s, still faster than stock's 22 s).
  Not diagnosed; see [performance](../performance.md).

## Evidence

Raw logs are kept outside the repository, in the evidence bucket under
`experiments/2026-10-28/rc7/`:

| Archive | Contents | SHA-256 |
|---|---|---|
| `rcgate-logs.tgz` | gate, solver, e2e, and the failed first attempt | `3edeba31f712a10b9cf31cdcacbb16f6990a63baf9ca32a3d1e2fc0dfd363148` |
| `rcconf-logs.tgz` | fast pr, fast and standard conformance | `4cef2765f1f946fd3364fb0a586d7fb1dfc9d7eb993ef49655ed7013f46a2dfa` |
| `rcdeep-evidence.tgz` | deep conformance and mutation cohorts | `a6e912b69f1076a685d398ef9caafff4983d2d63bd5c366d715f4fd95eb7fcf6` |
| `rcrvt-raw.tar.gz` | deep-rvt, deep-rvt cache, determinism | `20c08bdec96a47bdee5abe6cabe7688b0a9264e2d418de0c7f48bc9c7aac4220` |
| `rc7-logs.tgz` | release build, packaging, attestation, smoke, walkthroughs, macOS host gate | `d54678e21173cc290ae95e188dc1639ec962edf93d4c1ae9ae13b22d6c6b6125` |

Limits: the deep tier's exit code was not captured (every step ran under
`set -euo pipefail` and every arm reported). The determinism solver captures
were not kept. The macOS host gate reused a build of `1415ff47`, whose Rust
sources equal the candidate's.

## Failed or interrupted attempts

- `8797ccd4`, 2026-10-28, Linux gate attempt 1: one test failed
  (`test_complete_runner_rejects_build_script_created_during_stock_calls`,
  `fatal: not a git repository`). Cause: the host tree was synced from a
  worktree whose `.git` pointer file names a local gitdir. Rerun with real
  history at the candidate commit passed.

## Earlier candidates

None of these qualify rc.7. Their records are in this file's git history.

- rc.6 (`release/0.1.0` source; Rust, Cargo and runtime inputs equal main
  `63420678`), 2026-10-23: functional qualification passed on both
  platforms ([matrix](release-matrix.md)); performance not accepted. Private
  draft, superseded.
- rc.6 first build, fork `f8589ed4`, 2026-10-23: macOS HumanEval mutation
  cohort had three functional disagreements (#337). Superseded.
- rc.5, `eecaf731`, 2026-10-15: macOS asset omitted vstd's stdout summary
  after dependency-store seeding (#184); input-coverage limit #187. Draft,
  never accepted.
- rc.4, `f85eebc3`, 2026-10-15: revalidation of #125. Superseded.
- rc.3, `48ed4f83`, 2026-10-15: first candidate on Sail's own Verus (ADR
  0043). Superseded.
- rc.2, `84694471`, 2026-10-14: revalidation of rc.1's findings. Draft deleted.
- rc.1, `e00ac7b2`, 2026-10-14: first candidate; walkthrough findings fixed
  in rc.2.
