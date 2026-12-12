# vstd compiler-boundary replacement

| Gate | Current state |
|---|---|
| Implementation | Candidate adjacent release-bundle Serve activation; actual Mac staged first-use components and full Linux regression qualification pass; bounded Cargo-1.98 first-use component improves; complete public-interaction acceptance pending; explicit Record/LOCAL/alternate modes remain research-only |
| Native prerequisites | Every native compiler executes normally; current-run successful provenance and actual linked bytes required |
| Reuse scope | Pinned, nonprimary vstd library only; no native units or Cargo fingerprints |
| Identity | Literal flags, actual runtime/sysroot/solver bytes, linked libraries/VIR, official source/feature closure and environment |
| Provenance | Complete successful proof required; typed origin and actual establishing invocation survive receipt reuse |
| Native performance | Historical direct-observation source `6ea94c8d`: median 39.840 s versus 9.336 s over three pairs; not a final schema-12 or release-performance result |
| Compiler-input boundary | Final-source functional probes retain real native and verified-input certificates under the closed source/feature policy; earlier native source/transitive controls keep their recorded source scope |
| Literal query comparison | Two separate cold controls match all 366 literal input streams / 2,061 checks each; this is not reuse or stock acceptance |
| Portable functionality | Linux `83128ad0` and the earlier Mac component pass changed Cargo/project/install roots. The guarded Mac successor passes changed physical Rustup/sysroot roots, full Record → Serve → unchanged and both negative comparisons. A separate native-only successor passes all twelve consumer pairs; the original enclosing cohort stays FAIL |
| Default regression gates | 7d82994 candidate (`a12beb53`, runtime `9c0ca7e7`): native Linux gate (811 tests), solver, all end-to-end phases plus extra and the PR conformance subset (33/33 same in every arm) pass; full FAST/STANDARD conformance pending. The previous `426d8b0` candidate passed Mac host clippy and 779 tests and full FAST/STANDARD. Earlier `83128ad0` full Linux results retain their original source scope |
| Selection | Candidate release activation is not yet platform-qualified or selected; v1 remains quarantined |

## Verus 7d82994 bundle on runtime `f8589ed4`

Linux x86-64 bundle for runtime `7d829946…-81186034d2e137a2` (fork
`f8589ed4`, R3, manifest `576558fc…`), recorded by `ci/local.py release` at
`4d933e8e` (candidate/r3-runtime `3d8185cd` plus the #271 toolchain fix,
cherry-picked) on native EC2 c7i.8xlarge (us-east-1, Ubuntu 24.04, lane `r3l`).
Proof identity `0391f755…`, bundle manifest `200874fd…`. Status:
**recorded; diagnostic identity passes on every probe with and without
`rust-src`; first use, shape and admission witnesses pass; release selection
is the owner's.**

- **Paths.** `libvstd.vir` (sha256 `7f43cc19…`) has 9,611 `/rustc/58cf8f9c…`
  standard-library spans, 148,645 `/rustc-dev/` vstd spans and no local
  `rust-src`, `/opt/rustup` or home path. The other bundle members contain no
  host path either.
- **Byte comparison.** The probes and host of the
  [`64baccbb` record](#verus-7d82994-bundle-on-runtime-64baccbb), stock
  `cargo verus verify` against the staged `sail verify`: stdout, exit codes
  and diagnostics are identical in all nine cases. With `rust-src` the four
  plain probes replay the shipped proof (`SAIL3132`) and the
  `--expand-errors` probe misses on the extra flag; without it every probe
  notes `SAIL3137`. The two extension impls print stock's
  `verifier.rs:113:17` and stock's path. The only raw byte difference is the
  order of Cargo's parallel progress lines on a cold build.
- **Native shapes.** 25 `native-output-established` records across 14
  packages (tuples sha256 `d0de178a…`); `actual_retained_native_shapes`
  passes on them. They differ from the `64baccbb` tuples only in the
  recording's temporary directory names.
- **Native admission witness.** `scripts/admission-witness.py` on the same
  stage: all five cases pass with equal original and candidate exit, stdout
  and stderr. `official-default` establishes native-output provenance;
  `official` and `official-custom-cfg` are refused as unsupported tuples
  (exit 0 and 101); `foreign` and `modified` are refused (exit 101).
- **First use (README path).** Four alternating paired rounds. All eight
  Sail runs replayed the shipped proof (`SAIL3132`); no `SAIL3136` or
  `SAIL3137`.

  | Median new + verify | Stock | Sail | Speedup |
  |---|---:|---:|---:|
  | First project | 31.495 s | 13.880 s | 2.27× |
  | Second new project, same home | 31.330 s | 13.691 s | 2.29× |

  Sail's spread is 13.691–14.070 s for the first project. Rust installation
  is not included. This is one consumer host.
- **macOS.** Apple-silicon bundle for runtime `7d829946…-e9b69a75ea390499`
  (manifest `67589de3…`), staged by `scripts/release.sh stage` from
  candidate/r3-runtime `3d8185cd` with PR #271's notices change on an EC2
  mac-m4.metal (us-east-1d, macOS 27.0), in a fresh Rustup home with default
  1.99.0 and pinned 1.99.1 minimal with `rust-src`. The 1.99.1 component set
  was the same before staging, after it, and after the consumer runs below.
  Proof identity `ca0d4988…`, bundle manifest `67f10f7e…`. `libvstd.vir` has
  9,627 `/rustc/58cf8f9c…` spans and no local or home path; the boundary
  trace has 25 `native-output-established` records. A fresh `sail new`
  project in that home replays the shipped proof (`SAIL3132`, outcome
  `served`). The probes of the
  [`64baccbb` record](#verus-7d82994-bundle-on-runtime-64baccbb) ran against
  this stage in the same home: stdout, exit code (101) and diagnostics are
  identical to stock in all nine cases, and progress lines match as a set.
  With `rust-src` the four plain probes replay the shipped proof and the
  `--expand-errors` probe misses; without it every probe notes `SAIL3137`.
  The extension impls print the same `verifier.rs:113:17` line as stock in
  both states. On macOS, `CARGO_HOME` and the project must be under physical
  paths: under `/tmp` (a symbolic link to `/private/tmp`) native provenance
  is refused and the proof misses for any bundle. The shapes witness passes
  on the recording's boundary trace (25 records across 14 packages,
  `actual_retained_native_shapes`, tuples sha256 `270a7e47…`). The
  admission witness passes all five cases on the A → B → A stage (same home
  and proof identity, bundle manifest `f5ba3290…`; evidence `rr3-mac.tgz`,
  see the [macOS revert record](instant-revert.md#macos-qualification-on-runtime-f8589ed4)). Evidence:
  `r3-bundle-probes.tgz` sha256
  `0370168596f63fecfaaec266bb9631061719ef9bd61efe1147a7b780ac8d2d34`.

Raw evidence: `r3l-evidence.tgz` sha256
`6594bd503f8fb56725b05628cc9cc11b4758eb1add2b7d8faa823b2b6d89137e`.

Attempts:

- `1ae17585`, 2026-10-20, FAIL: the shipped proof was never served (first
  use 33.191 s against stock 31.373 s; outputs equal stock). The release's
  notices check had installed the fork's `rustc-dev`, `llvm-tools` and
  `rustfmt` into the verifier toolchain before recording, so the proof's
  compiler identity (`bbe3d350…`) matched no minimal toolchain (fixed by
  #271). Evidence `run1-1ae17585.tgz` sha256
  `44d97390d748aec7cbaea535378af8f05870438a66c383064c7331aa2257abb8`.
- `3d8185cd`, 2026-10-20, macOS, FAIL: the same notices-check cause added
  `rustc-dev`, `llvm-tools` and `rustfmt` to the release home's 1.99.1 (proof
  identity `99efc080…`); in a minimal home the proof had no plan (no
  `SAIL3132`). Fixed by PR #271; evidence in `r3-bundle-probes.tgz`.

## Verus 7d82994 bundle on runtime `64baccbb`

Linux x86-64 bundle for runtime `7d829946…-5fcf72e8d6cc0786` (fork
`64baccbb`, manifest `cd78756b…`), recorded by `ci/local.py release` at
`08134b6e` on native EC2 c7i.8xlarge (us-east-1, Ubuntu 24.04, lane `rq2`).
`08134b6e` differs from `92f7ed6b` only in documentation and the `SAIL3137`
note's wording. Proof identity `54c15f1d…`, bundle manifest `b7bf2445…`.
Status: **recorded; diagnostic identity passes on every probe with and
without `rust-src`; first use and shape witness pass; release selection is
the owner's.**

- **Paths.** `libvstd.vir` (sha256 `ad5b9b2a…`) has 9,611 `/rustc/58cf8f9c…`
  standard-library spans, 148,645 `/rustc-dev/` vstd spans and no local
  `rust-src`, `/opt/rustup` or home path. The other bundle members contain no
  host path either.
- **Byte comparison.** The five probes of the
  [earlier record](#verus-7d82994-bundle-and-standard-library-paths-vi-0031)
  ran on a user-like host (rustup in `~/.rustup`, default 1.99.0, pinned
  1.99.1, fresh `CARGO_HOME` and Sail cache), stock `cargo verus verify`
  against the staged `sail verify`. Stdout, exit codes and diagnostics are
  identical in every case. The two extension impls print stock's
  `verifier.rs:113:17` and stock's path:

  | Probe | With `rust-src` | Without |
  |---|---|---|
  | `DisplaySpecImpl for &'a S`, `DebugSpecImpl for &'a mut S` | Same, shipped proof served (`SAIL3132`) | Same (`SAIL3137`) |
  | `external_type_specification` of `PhantomPinned` | Same, served | Same |
  | vstd lemma, std op, `unwrap` and index preconditions | Same, served | Same |
  | The same with `--expand-errors` | Same (the bundle misses on the extra flag) | Same |

  The only raw byte difference is the order of Cargo's parallel progress
  lines on a cold build; they match as a set.
- **Native shapes.** The recording's boundary trace has 25
  `native-output-established` records across 14 packages (tuples sha256
  `bdfc36d2…`); `actual_retained_native_shapes` passes on them.
- **Native admission witness.** `scripts/admission-witness.py` on a release
  staged at `92f7ed6b` (native EC2 c7i.4xlarge, us-east-1, lane `adm2`): all
  five cases pass with equal original and candidate exit, stdout and stderr.
  `official-default` establishes native-output provenance. `official` and
  `official-custom-cfg` are refused as unsupported tuples (exit 0 and 101).
  `foreign` is refused as an unkeyed unit and `modified` as a foreign source
  (exit 101). Evidence `adm2.tgz` sha256
  `61a9bcb17d29e862ab528cd933ea618a8e31dcf95f804dc2cc03a6d8b1b49cde`.
- **First use (README path).** Four alternating paired rounds on `rq2`, the
  protocol of the earlier record. Every Sail first verification replayed the
  shipped proof (`SAIL3132`); no `SAIL3136` or `SAIL3137`.

  | Median new + verify | Stock | Sail | Speedup |
  |---|---:|---:|---:|
  | First project | 31.338 s | 16.244 s | 1.93× |
  | Second new project, same home | 31.076 s | 15.770 s | 1.97× |

  Sail's spread is 16.230–16.256 s for the first project. The second project
  still gains nothing over the first (ADR 0053). Rust installation is not
  included. This is one consumer host.

- **macOS.** Apple-silicon bundle for runtime `7d829946…-7faa35e5238b9bfc`,
  recorded by `ci/run.py release` at `4e4b34f5` on an EC2 mac-m4.metal
  (us-east-1d, macOS 27.0) in a Rustup home composed like the CI image's
  (default 1.99.0; pinned 1.99.1 minimal with `rust-src`). Proof identity
  `cb4f272f…`, bundle manifest `eeb2309b…`. `libvstd.vir` has 0 local and
  9,627 `/rustc/58cf8f9c…` spans, no bundle member names a home-directory
  path, and the boundary trace has 25 `native-output-established` records.
  Three alternating paired rounds, each with a fresh `HOME` and `CARGO_HOME`
  and freshly unpacked trees, timed stock `cargo +1.99.1 verus verify` and
  the staged `sail verify` on one five-function `cargo verus new --lib`
  project (creation untimed); all 30 samples exit 0. Medians: first project
  17.62 → 10.19 s (1.73×), second new project 16.59 → 9.29 s (1.79×),
  `git worktree` of the first 16.83 → 9.23 s (1.82×), one added function
  0.44 → 0.70 s and an unchanged rerun 0.17 → 0.30 s (Sail slower).

  The four probes above ran on the same host against this staged release, in
  a Rustup home with default 1.99.0 and pinned 1.99.1, each in a fresh
  project, `CARGO_HOME` and Sail cache. Stdout, exit code (101 everywhere)
  and stderr without Cargo's `Compiling`/`Checking` lines are identical to
  stock in all nine runs, and the progress lines match as a set:

  | Probe | With `rust-src` | Without (`SAIL3137`; stock on 1.99.0) |
  |---|---|---|
  | Extension impls (2) | Same; shipped hit (`SAIL3132`); both arms print the fallback `verifier.rs:113` line naming the local `rustlib/src/rust/library/core/src/fmt/mod.rs:2871:9` | Same; both name `/rustc/58cf8f9c…/library/core/src/fmt/mod.rs:2871:9` |
  | `external_type_specification` | Same; shipped hit | Same |
  | Lemma and std preconditions | Same; shipped hit | — |
  | The same with `--expand-errors` | Same (bundle miss: recorded without the flag) | Same |

  The shapes witness passes on this recording's trace (25 records across 14
  packages, `actual_retained_native_shapes`, tuples sha256 `327ed60b…`). The
  five-case admission witness was not run on macOS: its runner captures the
  compiler invocation with `strace`, which macOS lacks. Evidence:
  `d17-mac64.tgz` sha256
  `f0c9acaf94495d1e3ec2e8148b9d651c89a1d5e9e71a48f7040fb8012938baa4`
  (recording, trace, timings); `probes-mac64.tgz`
  `dbe94247893e6cd354fef802e9edf75b9858c1d863b056e5fabb5678d90d5944`
  (probe streams).

Raw evidence: `rq2-evidence.tgz` sha256
`6daeee5f03f6ef2741fcc51b235091c29f010e5daabca283cee5cdb0c6f15f70`
(recording, bundle, trace, probe streams, first-use and revert rows); driver
`rq-all.sh` `7c76ac1e…`, log `ae23979e…`, with `bench.py` `b612732f…`,
`analyze.py` `c1578803…` and `compare.sh` `c613ed9d…`.

## Verus 7d82994 bundle and standard-library paths (VI-0031)

Linux x86-64 bundle for runtime `7d829946…-4ed2dee08bc877ae` (fork `9c0ca7e7`),
recorded by `ci/local.py release` (recorder as at `7b9416d7`, Cargo 1.99.1
with `rust-src`) on native EC2 hosts in us-east-1: c7i.4xlarge `d17` and
c7i.8xlarge `rq1`, both Ubuntu 24.04. Both recordings give proof identity
`4c0b33fa…` and bundle manifest `bab28a85…`. Status: **recorded; first use
measured; diagnostic identity FAILS on one reachable diagnostic class (below);
not accepted.**

- **Host path.** With `rust-src` installed, rustc names standard-library
  files by their local copy, and Verus writes those names into exported VIR
  ([VI-0031](../verus-issues/VI-0031-rust-src-std-paths.md)). The first
  recording's `libvstd.vir` held 9,611 spans under the recording container's
  `/opt/rustup/toolchains/1.99.1-…/lib/rustlib/src/rust`. The recorder now
  remaps the `rust-src` root to `/rustc/<rustc commit>` for the vstd unit, so
  `libvstd.vir` (sha256 `3a62facc…`) has 0 local and 9,611 `/rustc/58cf8f9c…`
  spans, as the Verus release's own `vstd.vir` does. No other bundle member
  names a host path.
- **Where those spans can surface.** vstd's VIR packs spans as positions in
  vstd's own source files; standard-library positions have no recorded file,
  so no consumer can resolve them. A label on such a span prints Verus's
  fallback line `[rust_verify/src/verifier.rs:<line>:17] &sp.as_string =
  "<path>"` with the string recorded at export. One reachable trigger is an
  extension impl without a matching standard-library impl, such as
  `impl<'a> DisplaySpecImpl for &'a S` (or `DebugSpecImpl for &'a mut S`):
  Verus's "must have a matching impl" error labels core's
  `impl<T: Display> Display for &T`.
- **Byte comparison.** A user-like host was used (rustup in `~/.rustup`,
  default 1.99.0, pinned 1.99.1, fresh `CARGO_HOME` and Sail cache). Stock
  `cargo verus verify` and the staged `sail verify` were run on five probes:
  the two extension impls; the VI-0031 `external_type_specification` of
  `PhantomPinned`; failing vstd lemma preconditions
  (`lemma_fundamental_div_mod`, `lemma_mul_strict_inequality`) with std op,
  `unwrap` and indexing preconditions; and the same with `--expand-errors`.
  Stdout and exit codes match everywhere. Cargo's parallel progress lines
  change order but match as a set. Diagnostics:

  | Probe | With `rust-src` (shipped hit, `SAIL3132`) | Without (`SAIL3137`) |
  |---|---|---|
  | Extension impls (2) | **Different**: stock names `~/.rustup/…/library/core/src/fmt/mod.rs:2871:9`, Sail `/rustc/58cf8f9c…/library/core/src/fmt/mod.rs:2871:9`; fallback line `verifier.rs:113` vs `117` | **Different**: same path; fallback line `verifier.rs:113` vs `117` |
  | `external_type_specification`, lemma and std preconditions | Same | Same |
  | The same with `--expand-errors` | Same (the bundle misses: it was recorded without the flag) | Same |

  Two defects follow. The bundle's recorded `/rustc/` string cannot match a
  stock build on a machine with `rust-src`, which is every machine the bundle
  serves, because serving requires `rust-src`. Separately, Sail's fork moves
  upstream's `dbg!` from line 113 to 117 of `rust_verify/src/verifier.rs`,
  so this fallback differs from stock with or without the bundle.
- **Fork fix (runtime `64baccbb`).** Fork `64baccbb` restores stock's `dbg!`
  line and adds `SAIL_VIR_SPAN_REMAP`, which Sail sets whenever it serves
  prebuilt VIR: `/rustc/<rustc commit>/` maps to the verifier toolchain's
  `rust-src` copy when installed, and the virtual rustc-dev base to the
  user's registry directory, so imported span strings read as a local
  build's ([VI-0031](../verus-issues/VI-0031-rust-src-std-paths.md)). On a
  native EC2 c7i.8xlarge (us-east-1), a staged Sail with that runtime and a
  bundle recorded on it gave stdout, stderr and exit codes identical to stock
  `cargo verus verify` on the two extension impls and on a passing and a
  failing probe, with `rust-src` (vstd served) and without; only the order
  of Cargo's parallel `Compiling` lines on a cold build differed. Both sides
  print `(#8091)`. That staging bundle was a check, not this record's
  bundle: the bundle above was recorded on the `9c0ca7e7` runtime and must
  be re-recorded, and these comparisons repeated, on the pinned `64baccbb`
  runtime.
- **Native shapes.** The `d17` recording's boundary trace has 25
  `native-output-established` records across 14 packages (tuples sha256
  `5731dc08…`). `boundary-witness shapes` passes on them, and shapes derived
  from them equal `native_shapes.json` exactly.
- **Native admission witness.** `scripts/admission-witness.py` traces one
  recording run and replays Cargo's genuine `verus_builtin` invocation, as
  Sail's compiler proxy received it, through `boundary-witness admission`'s
  test. All five cases pass on `rq1`, and every case's original and
  candidate exit, stdout and stderr are equal:
  - `official-default`: observation and native-output provenance established;
  - `official` (`--force-warn missing_docs`): refused as an unsupported tuple,
    exit 0;
  - `official-custom-cfg` (`verus_keep_ghost`, `verus_verify_core`): refused
    as an unsupported tuple, exit 101;
  - `foreign`: refused as an unkeyed unit, exit 101;
  - `modified`: refused as a foreign source, exit 101.
- **Witness capture without a system tracer.** The runner first captured the
  invocation with `strace`, which macOS lacks. It now reads it from Sail's
  own boundary trace. The `native-output-established` record carries the
  proxy's arguments and its tool-read environment, with credential-like
  values withheld. Rerun on native EC2 c7i.4xlarge (us-east-1, lane `adm3`)
  from `2b60da7c` plus that change, with runtime `9c0ca7e7`: all five cases
  pass with the same verdicts, refusal reasons and exit codes as the
  `strace` run above. Evidence `adm3.tgz` sha256
  `a9e760dac8567ec348e021366356983445300f81c83bd134779c9f36efd59c62`.
- **First use (README path).** On `rq1`, four alternating paired rounds,
  each with a fresh `CARGO_HOME` (registry downloads in both arms) and Sail
  cache, default toolchain 1.99.0 and pinned 1.99.1 with `rust-src`. Stock
  ran `cargo verus new --lib` and `cargo verus verify` under the toolchain
  Sail selects; Sail ran `sail new --lib` and `sail verify`. Every Sail first
  verification replayed the shipped proof (`SAIL3132`, one verifier
  invocation, no `SAIL3136` or `SAIL3137`).

  | Median new + verify | Stock | Sail | Speedup |
  |---|---:|---:|---:|
  | First project | 30.377 s | 15.348 s | 1.98× |
  | Second new project, same home | 30.227 s | 15.019 s | 2.01× |

  The second project gains nothing over the first: native dependencies
  compile again (the dependency store stays quarantined, ADR 0053). Rust
  installation is not included. This is one consumer host.
- **macOS.** Apple-silicon bundle for runtime `7d829946…-8f917633f244b095`
  (fork `9c0ca7e7`), recorded by `ci/run.py release` at `a12beb53` on an EC2
  mac-m4.metal (us-east-1d, macOS 27.0) in a Rustup home composed like the
  CI image's (default 1.99.0; pinned 1.99.1 minimal with `rust-src`). Proof
  identity `0ad080a5…`, bundle manifest `651a0058…`. `libvstd.vir` (sha256
  `9f4de340…`) has 0 local and 9,627 `/rustc/58cf8f9c…` spans, and no bundle
  member names a home-directory path. The boundary trace has 25
  `native-output-established` records. A fresh home with its rustup at
  another physical root replayed the shipped proof (`SAIL3132`, origin
  `release`, one verifier invocation). Three alternating paired rounds, each
  with a fresh `HOME` and `CARGO_HOME` and freshly unpacked stock and Sail
  trees, timed stock `cargo +1.99.1 verus verify` and `sail verify` on the
  same five-function `cargo verus new --lib` project (creation untimed); all
  30 samples exit 0:

  | Median verification | Stock | Sail | Speedup |
  |---|---:|---:|---:|
  | First project | 17.30 s | 10.18 s | 1.70× |
  | Second new project, same home | 16.35 s | 9.22 s | 1.77× |
  | `git worktree` of the first | 16.45 s | 9.41 s | 1.75× |
  | One added function | 0.43 s | 0.69 s | 0.63× |
  | Unchanged rerun | 0.17 s | 0.30 s | 0.56× |

  Without the bundle the same Sail tree takes 19.56 s for the first project
  and 16.01 s for the second. Not run on macOS: the diagnostic probes above,
  whose extension-impl difference follows from the same recorded `/rustc/`
  strings and the fork's `verifier.rs` line; `boundary-witness shapes`; and
  the admission witness. Evidence: `d17-mac-evidence.tgz` sha256
  `654c93912e5c5958e15efbfc938bf3c6d805fb4b4027175123613d1e756d0b86`
  (recording, trace, first serve); `mac-ship-bench.tgz`
  `74c55bd5224697a13e82d879f17a26726cafb5a38642adc420e3e0cfeb0fb068`
  (timings); harness `bench-mac.py` `78b19879…`.

Raw evidence stays outside the repository: `d17-evidence.tgz` sha256
`1ef81a243dcda6476daedb53209fe42034d54249e339b1140e9cf6fd74cad5d5`
(recordings, trace, first comparisons); `adm1.tgz`
`84d0ea5c85b110b263556453610ad25d618ac19c75c04288dd952598ba89447a`
(admission witness); `rq1-bench.tgz`
`75e937d0cecc509990088610f751041e8ac9f105b88aad371e636d2685785c0d` (probes,
first use, revert). Harness scripts outside the repository: `bench.py`
`b612732f…`, `analyze.py` `c1578803…`, `compare.sh` `c613ed9d…`.

## Current composed release candidate

The latest distinct Linux consumer (R5, native c7i.4xlarge, us-east-1) passes
first-use, public diagnostic/index controls and fresh native-input checks.
All nine rotated rows use Cargo `1.98.1`, genuine native compilation, full stock
function/scalar/schema comparisons, Current and the exact release origin.
Median setup + new + lock + verification falls from 37.318 s to 14.768 s
(2.527×; stock 32.534 s). Candidate rows include each actual 5,741,168-byte
official `rust-src` download, installation and complete validation. Common
minimal Rust installation takes 8.884 s separately; adding it to both totals
gives 46.202 → 23.652 s (1.953×). The nine roots share one consumer host;
this does not qualify multiple machines or newer caller Cargo versions.

All 36 ordinary Vest calls also pass, retaining the existing qualified
`alloc/std` profile and safe proof-bundle misses. Edit medians overlap:
30.008 s before and 30.168 s with the candidate, so no Vest edit gain is claimed.

The complete consumer cohort remains **FAIL** solely because its new default-
profile coexistence gate requires requested-target instant revert. The existing
automatic profile admits only public `alloc/std`, whose Vest checks pass above;
public `alloc/default/std` was research-only before this candidate. B, returned A2 and
unchanged A3 all match stock functions, totals, schema and provenance, but A2
invokes the requested verifier once (0.904 s) instead of restoring A1's proof;
A3 then reuses A2 with zero verifier invocations (0.205 s). The run-wide
`shipped_plan.is_none()` condition suppresses retained planning for A1, and
the automatic profile filter also excludes the default profile. Extending this
scope requires explicit shipped-proof/native provenance coexistence; removing
one condition alone is insufficient. The original reuse assertion remains mandatory.

Complete source/runtime/product guards and all 1,519 captured file bodies,
sizes and modes pass. Capture SHA-256:
`4ef382e8679d45ec14fbd8fe2c5fdabc44bf70433c2710597049338d357cae8b`.
The first-use gain and Vest regression results qualify this source component;
they do not qualify the pending coexistence fix or complete release selection.

The coexistence successor passes independent source review and fourteen focused
Mac controls, including actual PID/run/key/read-document binding and indexed
release unit/output mutation refusals. Its additional native late-guard case
requires genuine first-Serve authority; compiling it is not a native pass. The
bundled and unbundled default-profile cycles, first-use gain and existing Vest
profile still require qualification on the final matching runtime.

Earlier consumer failures remain indexed:

- R2, 2026-10-18: nine valid timing rows; literal negative compares cold stock
  dependency progress with warm Sail progress. Full stderr differs by fifteen
  progress lines; no normalization. Capture
  `039fbdaffed81cb8966b41cd139f6692e08130c6c008b1e199688ce405cf215f`.
- R3, 2026-10-18: public negative controls pass; final tree equality fails after
  the index-recreation fixture changes its mode. Capture
  `21e304a1830f53f70bf5cef3daeeea50c6086d3232e443911fec7c9903d80478`.
- R4, 2026-10-18: first-use/native passing checkpoint, then a control reader's
  1 MiB bound rejects the 7,235,552-byte status. Both capture attempts refuse a
  busy shared transfer lock; primary/Vest results and full raw evidence are lost.
  R4 does not qualify those gates. R5 corrects only the reader projection and
  bounded lock retry; all product, oracle and workload bytes remain unchanged.

The Cargo-pinned producer correction is causally qualified: actual Record with
helper `d751d1b1` produces the exact previous consumer unit key, arguments,
environment and extern hashes, without normalization. Public new, fresh stock
(1,871 vstd functions plus the requested function), schema/scalar, 25 native
records across all 14 official packages, strict package/unpack and final guards
pass. Actual package SHA-256:
`fe04490ca0b007b003951b5287e7ac83dd86b89932e5b921d03e8fda9cc07b89`;
complete 184-member producer capture:
`cee4f6183ce025e999aaddd46357c101368ec10d44063cc45a02c4bdbf6cc9cc`.
An earlier producer preflight failed because its reused image lacked `rust-src`;
that failure remains retained. The successor installs the official prerequisite
before Record within the original stage cap.

Full native regression qualification also passes on `356b7d0f`, with the exact
Sail/shim/checker bodies used by this producer: workspace gate (790 tests), the
original 35 solver tests, every end-to-end phase plus extra, PR, full FAST and
STANDARD, release controls and final source/runtime/product guards. Each of four
FAST arms has 147 Same / 3,450 functions; each STANDARD arm has 159 Same / 12,726
functions. There are zero differences, unstable units, infrastructure errors or
skips. Resource-limit-only drift remains visible: 12 units per FAST arm and 18
per STANDARD arm. The 9,786-member capture has SHA-256
`52244187b66fe6924ad3fa10ba934eac987f9ed1df9204f87edf49a2c874ca21`;
independent complete audit:
`e88a03ab73ea428bd52cd661c0bad955feb290fd0e50133bf2f225acf6c70b9b`.
These regression checks qualify their compiled source scope; the later Python
factory correction is qualified by the actual producer above.

The minimal-profile Mac endpoint also passes. A separate Rustup installation
contains only the pinned compiler, Cargo, host standard library and `rust-src`.
The actual factory records a new bundle, and its indexed 40,851,004-byte archive
(SHA-256 `2b703d54ab9b1ae4d03727b73d92175b23d89211f24f610c5d3604f3f652a1df`)
passes public first-use smoke from a different physical Rustup/sysroot, Cargo,
project and installation root. The first report is Current, with the exact
release origin, one requested-target verifier invocation and no local target
reuse; an edit and bundled repair also pass. A genuinely fresh stock build
matches all 1,871 vstd functions and the factory's one requested function,
verification totals and report schemas. The served vstd report retains those
same verdicts, totals and schema validity. Result SHA-256:
`c7edf510b0b1eec98451884aadb1a5b18e96d7a6f42f2530627988f32dd3ab68`.

This endpoint uses the `f7c540f4` binaries and `1363e634` release recipe, with
unchanged compiled admission policy. It establishes minimal-profile Mac
correctness on this machine, not Mac performance or a clean-machine install.
Its initial local comparison incorrectly demanded equality of entire factory
and served report objects, including intentionally lazy obligation attribution
and relocated solver paths; that failed assertion remains in the result index.
The successful comparison uses the existing exact function, scalar, schema and
release-origin checks. Linux clean-consumer performance is recorded above;
shipped-mode A/B/A coexistence remains failed.

The first distinct Linux consumer remains FAIL, capture SHA-256
`a6d5c5ea511a2f313705f4ae72af810ee2ea6a80b93f6863f9142b80fdd086b4`.
Its candidate verifies correctly but misses the release bundle: the factory's
vstd invocation lacks the consumer's unexpected-cfg lint/check flags, yielding
a different exact unit key. Final source, package and runtime guards pass;
the generic "release index or unit changed" refusal does not establish index
corruption. Retained producer identity records Cargo 1.99.0, whereas the minimal
consumer uses 1.98.1. The factory now explicitly selects the runtime's validated
Cargo toolchain; the successful causal requalification is recorded above. Mock producer controls
require 1.98.1 even with an inherited 1.99.0 builder selection, and strict archive
controls require the owned lockfile's portable mode before indexing. No argument
is ignored and no key or admission check changes.

Source `356b7d0f` uses products built from `f7c540f4`: all compiled Rust,
Cargo and admission-policy files are identical. The four subsequent changed
files contain documentation, canonical physical-path handling in release smoke,
and the separation of two external compiler-witness entrypoints from the
ordinary solver test inventory. Those witnesses still require their original
external inputs; `ci/run.py boundary-witness admission|shapes` runs them locally.
The pinned-Z3 solver inventory retains all 35 original tests.

The Mac evidence is a composition of retained successful components, not a
successful enclosing run. It binds one actual 40,849,036-byte archive, SHA-256
`f6c706ef8bcc522734b72780f6450c1ec3190e1a7d2ee93712704dd6b1354cff`,
to the normal pinned `e536` runtime and final stripped binaries. All 25 indexed
files have checked contents and modes. The components establish:

- Fresh product builds, all 779 enabled Mac host tests and clippy, actual
  factory recording, complete proof/index packaging and strict public smoke.
- Public first use after changing physical Rustup/sysroot, Cargo, project and
  installation roots: Current, all 1,872 stock function comparisons, one fresh
  requested-target verifier invocation, no local target reuse and the exact
  shipped release origin.
- Unchanged runs with intact, missing and corrupt adjacent indexes: no verifier
  invocation and both retained targets preserve their establishing origins.
  The corresponding failing JSON and text runs match stock diagnostics; the
  text stdout/stderr comparisons are literal.
- A separate native-only successor: 25 fresh native output records covering
  all 14 official packages, checked certificate bodies, and an actual
  same-path compiler replacement which both stock and Sail reject with the
  required diagnostic and no native publication.

The composite index SHA-256 is
`2b3d6019f35b3a86236ad1f87be95fd34f07d41a09121555d20d3382b8d3e276`;
the independent archive/raw-stream/component audit is
`d4c41f01592a7d876fa723eef68547b1b6f197ff862a2f2343573cbdb6a31b95`.
The native-only successful result is
`47d24b30b09f4e556d9df01a8a9cdbd154a47241fbfe7cc977b3c1b5b104f8fa`.
Every contributing component retains final source/runtime guards and owned
process cleanup. Earlier producer-negative and twelve-pair ABI results retain
their earlier source scope. These Mac checks establish correctness components,
not fresh-machine installation cost or a performance gain.

All six enclosing Mac failures remain failed in the composite index:

| Source / date | Result SHA-256 | Failure scope |
|---|---|---|
| `f7c540f4` / 2026-10-18 | `64e560683a71f3a0ac6bf13efe9ddbe68f506d9051d1ba961edc4d4486a4bfba` | Host tests: an assertion matched the canonical private temporary path; a separate mock deadline failed with initiating cause unknown |
| `f7c540f4` / 2026-10-18 | `c0d9f864c46f9637f81df22ca47b148667e87575dea079b7b96db3dd51516905` | Strict smoke rejected SAFE_MISS through the `/tmp` alias; physical-path correction is in `f50862a6` |
| `f50862a6` / 2026-10-18 | `b4b1bee0743e0e14b0a380aae69ac2687e2dad97950b5f7afaefcfc2d49fd9cc` | External observer attempted to unpack into a nonempty directory |
| `f50862a6` / 2026-10-18 | `c68608447275112eb35c766107d2fc20bb443f54930a31ec85d356db6faa46bc` | External diagnostic fixture expected the factory crate name in a public-consumer diagnostic |
| `f50862a6` / 2026-10-18 | `ac91d6391af06e032e754470f39f43718ed58d609b0728c3b8d9025dd575654d` | External observer lacked a retained factory sidecar after successful first Serve |
| `356b7d0f` / 2026-10-18 | `61f94f58773e75ab1b77194df9f134cc393aeb9e4ca94fb2dafb401db2c8813e` | External native donor observer expected the local-reuse flag instead of the release origin |

Full Linux regression qualification and the distinct producer/consumer performance
gate are separate requirements; the latter currently has valid timing components
and a failed enclosing public-interaction attempt. In particular, default selection must also retain
the actual A/B/A and Vest checks after shipped Serve; earlier retained-mode
speedups do not qualify the shipped mode.

The native Linux attempts retain these failed capture archives. No later
success changes their outcome:

| Source / date | Capture SHA-256 | Failure scope |
|---|---|---|
| `f7c540f4` / 2026-10-18 | `e19b61b7adcca63cc9c98ad0d5d9aba2d21eab55229c1b980f05daadfe7b2448` | Unreadable-member fixture ran as root, invalidating its permission premise; subsequent test containers use UID 1000 |
| `f7c540f4` / 2026-10-18 | `bbed764086e58f2a9b591acc3eb4f73df95318d53aaa26fded0146ad9c242ae0` | Added operator preflight tried to read a root-only runtime manifest as UID 1000 before tests using their own runtime fixtures |
| `f50862a6` / 2026-10-18 | `349c5d3ffe3f26a721e0e5170b9fc643e6c144ddf681592d3020f964ae38cde0` | Workspace gate passed; solver inventory passed its original 35 tests but also selected two new external witnesses without their required inputs; `356b7d0f` supplies their separate local entrypoint |

## Packaging prerequisite and first-Serve source correction

A separate packaging-only successor on `c4b1644f` checks the complete pinned
`rust-src` component before factory recording and proof-bundle release smoke.
It derives the toolchain from the admitted runtime, checks the installed source
manifest against the exact regular-file set, and retains a hashed source
inventory. This is prerequisite evidence; it neither changes nor replaces
compiler-source keys/certificates or native admission. Ordinary minimal installs
without a qualified proof bundle are unchanged.

The strict first-use smoke additionally requires the indexed bundle's actual
release origin and one fresh requested-target invocation. A successful full
verification with no release origin (SAFE_MISS) now fails this smoke. Owned
Python controls pass for component completeness/missing/extra/alias/content
inventory, exact origin and SAFE_MISS/warm/store/foreign-origin refusals; the
existing member/report/producer and parent-cancellation controls also pass with
compiler/runtime doubles. No actual runtime, compiler or network operation was
used by these controls. Real release first use and useful gain on both platforms
remain unqualified; fresh setup must include the Rust-source component's
download/verification time and bytes as described in the
[release guide](../releasing.md#proof-bundle-prerequisites-and-first-use).

## Release activation candidate

The source candidate extends stage/package/smoke around the existing schema12
format. It records using the actual staged stripped binaries, installs only after
complete Current, binds all release members, and configures normal serving from
the adjacent bundle through one owned per-run plan. The adapter, source-base
mapping and `sail new` lock path are included; changing `plan()` alone would leave
native observation disabled. A family chooses either shipped or retained
provenance, never both. No existing key codec, source policy or byte check changes.

The preceding unindexed activation draft passed 56 focused shipped/adapter tests
and the full Mac host gate (744 enabled tests and clippy). Those checks do not
qualify this release-index successor. Normal new-target Serve now additionally
requires the exact adjacent release index and its complete proof member set.
Per-run admission binds the exact bytes deserialized for serving; its metadata is
excluded from all proof/native option keys. Missing or damaged indexes fall back
to genuine verification. Cheap diagnostic naming remains separate from this
authority so already-restored source paths can still be resolved.

The release-index Rust source passed the full Mac host gate: clippy and all 749
enabled tests, with 35 skipped, on source diff `3f0e0896` (committed as `96295377`).
The actual result SHA-256 is
`56dc18e6e7977907b2939c3ec89332a6525768ac79b4238827610ee235ad7c31`.
Earlier attempts remain failed or incomplete: a test-only borrow compile error,
clippy findings, and fixed deadline/free-space interruptions were not relabelled.

A later owned-parent SIGTERM control reproduced a detached recorder command,
nested child and socket server surviving the original helper. The helper now
turns SIGTERM into `KeyboardInterrupt`, allowing the same bounded nested cleanup
to reap all three and remove its owned scratch. Actual mock-process controls and
the unchanged Current/Historical/output-cap/member/archive controls pass; these
use compiler/runtime doubles and do not establish native release acceptance.
The original leak control and its exact cleanup remain retained externally.
The recorder also exposes exact scratch metadata for bounded accounting and
retains a complete, content-once certificate/skipped-record index before removing
scratch. Actual small controls cover both certificate directories, deduplication,
missing and oversized inputs, aliases and unreadable subtrees; a missing
certificate after an otherwise successful mock record removes the installed
proof/index and still reaps its server. Admitted certificate bodies also survive a
later missing-kind or scan refusal. A separate scratch-exit interruption control
proves that failure after provisional publication removes the proof/index and
records failure after cleanup. An initial certificate-copy attempt
refused after its own read updated access time; an owned-file control isolated
that change. Content, inode, mode, size, mtime and ctime checks remain strict;
read-induced access time is not an input. The failed attempt remains indexed
externally; none of these mocks is a staged-platform qualification.

The first actual Mac stage on `34bea2fa` failed before archive/consumer work;
its initiating cause remains unknown after an outer size-observer error and
interrupted cleanup. A separate factory-only diagnostic retained the complete
factory evidence: Cargo finished and individual compilers succeeded, but the CLI
returned Unknown with `SAIL3134` at the recording lock copy, with no target
results. That error previously named only the source even if the destination
parent was absent. Copy errors now report both paths and their diagnostic
presence; the factory also records the existing native-boundary trace. These
changes do not create missing outputs or relax recording/Current admission.
The failed result SHA-256 values are `ff57a516f8c056c66bb2f22f23612480f71291353a1a0629e09464f08698f4f4`
and `ca9b8cc9526d83db644b1ab0dbb1ac1aa2564c4c5d202d9a33baa7fb7b538fb5`.

The exact `25a89d0b` diagnostic (result SHA-256
`7daecf17e9884d9a7e0ce42843fc8b1c3dee4c878c129a964aa53b3185da1379`)
retains the source lock present and destination parent absent. Its existing trace
shows the native parser rejecting Cargo's ordinary `--warn`/`--allow`/`--deny`
flags in seven dependency libraries, including all three direct vstd inputs.
Those missing producer records make vstd provenance refuse; individual compiler
success does not qualify recording. The parser correction recognizes only the
compiler's lint-level spellings and lint-name grammar. Every original argument
remains in the existing key; unknown options, foreign source/lookup/backend
paths, native bytes, compiler reads and complete graph provenance stay checked.
The exact parser successor `38943cf5` passed its three selected native
parser/shape/key tests, release clippy and actual product/checker builds. Its
separate real Mac factory passed with Current, all 1,872 functions, two verifier
invocations, schema-12 unit and complete release index. Result SHA-256:
`2f4edbcdcd3f5dde5a1b3c9e1d2da83d76474e2064092c6b5c5a4d641f6f6200`.

The subsequent whole archive attempt failed in an external observer that rejected
macOS's native `/tmp` alias; product staging, packaging and unpacking had passed.
A known-system-alias-only observer successor passed those steps and public
archive smoke, then established a genuinely separate physical Rustup root and
created a public new project. Stock correctly refused `--locked`: the
`new_project_lockfile` provider had no CLI caller, and the generated project had
no lock. That is a missing product integration, not a proof-admission refusal.
The correction calls the existing accepted-bundle provider before moving only
that newly generated private project, preserves a generator's existing lock,
and reports stable `SAIL0132` I/O failures with staging cleanup. Real first-use,
stock comparisons and the warm-index matrix remain unrun on this correction.
The two whole failures remain indexed by result SHA-256:
`a2b4a08efa07bc4f1e3e7e169b64130581966ec0586369911145255e725db944`
and `8f26ef3121ad8d2a015decf6fb18e50a3042d1760648bc25386abe933fb1cf6a`.

The new-project lock wire on `b296e2d6` passed both selected CLI filesystem
units, release clippy and actual product builds. The next whole Mac cohort
passed actual stripped factory, archive/public smoke, changed physical Rustup
selection, public creation of the admitted lock, genuine stock and the
secondary-span negative prerequisite. First Serve was Current with all 1,872
function entries and complete stock function/scalar/diagnostic comparisons,
but verified twice and served no release origin: strict SAFE_MISS, whole FAIL.
The source cause is the compiler child's ordinary admission deriving `deps`
from its cached hardlink/copy executable name instead of the bound runtime.
The candidate correction derives only the normal runtime's `engine/<variant>`
release root and checks the current alias's fresh bytes/mode/size against the
same index's `bin/sail`; proof keys and source/proof checks are unchanged.
Result SHA-256: `c05ce84cfefccc28e4f914201f3bf2f33dd97806820e67d4de1918e817ac00a0`.
The complete 48-path/37-unique diagnostic census exceeded its 256 MiB body cap
at 359,735,466 bytes; bodies were not retained. Factory certificates and all
CLI/comparison results remain, and all final guards and owned cleanup passed.
The archive and unit artifact bodies were deleted by that failed cohort, so
no later acceptance may claim to consume that unavailable archive.

The alias fix on `c4b1644f` passes its six selected release-admission filesystem
tests, release clippy and product builds. Its next actual whole Mac cohort still
fails safely: factory, archive/public smoke, changed Rustup selection, public
lock creation, genuine stock and all first-Serve function/scalar/diagnostic
comparisons pass, but release origin is absent. Factory and consumer keyed
arguments/environment are identical; builtin metadata is byte-identical.
The macro dylibs differ. Their consumer bodies contain 71 and 61 literal
changed-Rustup standard-library source paths. This is a concrete relocation
hazard, not complete byte-difference attribution: factory macro bodies were
certificate-only. Whole-result SHA-256:
`c726e3e5f99ad4f3e5e7797de00da325220a4f76a0b578727defea4321204544`.
Complete metadata capture (1,092 paths, 26,591,430 unique bytes) and selected
compiler capture (63 paths, 360,549,453 unique bytes), all final guards and owned
cleanup pass. The actual archive remains retained. Warm index cases are unrun.
The compiler-source prefix successor is source-only: no new build, actual
two-root diagnostic control or whole acceptance is claimed.

The shipped profile's exact `alloc/default/std` authority differs from ordinary
retained restoration's Linux public `alloc/std` authority. A shipped plan
suppresses the entire retained plan, including the requested target. A release
consumer must measure/check A/B/A plus the existing Vest profile after shipped
Serve; the 2.5-second returned-A result is not transferred across these modes.
Source naming is enabled by an adjacent bundle even if no shipped plan admits;
that interaction remains a native acceptance gate, not dual-provider authority.

Linux gates, real archive first-use on both platforms and changed Rustup/sysroot
roots remain pending. Acceptance must
also remove/change the index after a successful Serve, then check unchanged and
failing requested runs against stock, including secondary vstd source spans. Previously collected component results and
whole capture failures keep their original source and scope. No speed or release
acceptance claim follows from this source change.

## Current portable functional qualification

On native Linux, final source `83128ad0` records two genuine verifier invocations,
then serves the moved-root vstd with one requested-target invocation, then reuses
both original proofs unchanged with zero verifier invocations. Every step is
Current and has all 1,872 expected function entries, matching stock through six
unchanged function/diagnostic comparisons. Schema 12, actual fresh runtime/native
bytes, original shipped proof origin and restored dep-info in the new root are
retained. Physical Cargo, project and installation roots change; the Linux host
and Rustup root remain the same. Native targeted archive SHA-256:
`3f42ea4f70bbeee125e1bf4b67b7cacd3e5e26612a13fe401c5a9bd846287af2`.

The Mac functional component independently passes the same Record/Serve/unchanged
outcomes and six stock comparisons with 1,872 function entries. Its enclosing
probe still fails a 128 MiB diagnostic-capture bound; the separately admitted
functional component does not erase that failure. The later complete Linux
cohort is a separate run. The [paired integration record](proof-reuse-integration.md)
binds final default gates and the distinct earlier source qualifications.

These results do not qualify release packaging, a fresh machine, a changed
Rustup root or ordinary default vstd replacement. #161 remains open. The
following earlier checkpoints preserve their original evidence and limitations.

## Earlier portable prerequisite source names

Portable Record/Serve now passes the existing registry-to-virtual source mapping
to each freshly compiled admitted native prerequisite as well as the recording
vstd invocation. The native key binds the added options using the existing
physical-root substitution; the compiler receives the literal mapping. The
successful compiler observation still requires actual local source bytes and
checksums, not a virtual filename. Machine-local mode adds no remap, and
user-supplied remap flags remain unsupported for native provenance. No saved VIR,
library or solver input is rewritten.

The preceding changed-root Mac probe refused recording because vstd VIR retained
the physical registry name. A bounded genuine `e5365c05` export reproduction
isolated 366 imported `verus_builtin` definition-span names. Remapping only the
vstd consumer left all 366 unchanged. Freshly compiling builtin with the mapping,
then exporting the same vstd source, reduced physical registry occurrences to
zero (139,078 virtual occurrences became 139,444). Both native compiles and both
exports succeeded; actual runtime files were unchanged. These `--no-verify`
controls establish filename behavior only, not proof reuse or portable first-use
acceptance. Record/Serve still needs a successful changed-root whole-project
probe, source authority and exact native-byte checks; default selection remains
unqualified.

The external native/export result SHA-256 is
`380b37f97acdcc56694373d7adf8294a2e23fe5349e42f49785f1fcf6cea4d21`;
the actual remapped native SourceMap/local-byte audit is
`c5f91cbdbd9f444bb64d7123cb72ca3fbf411f017d913d10c649769ba472abbb`.
All 37 shipped-boundary unit tests and workspace all-target clippy pass on Mac;
this is not a full host or native integration gate for the source successor.

Earlier attempts remain failures: the first Mac probe stopped on an unsupported
stock-reader field, and its corrected successor refused registry-bearing VIR
before any Serve invocation. Neither establishes a portable hit or safe miss.

The `e723ce47` source successor (2026-10-18) was held before any whole probe:
review found that broad variable-family value mapping could equate changed
unknown observations, and restored dep-info could retain the recording shim
path. The exact-value and dep-info source corrections above address that finding;
portable execution acceptance remains pending.

## Earlier portable observed compiler environment

The changed-root Mac probe now records a complete verified bundle and returns
Current in both roots, with all 1,872 function verdicts and diagnostics matching
stock through four unchanged core comparisons. It safely misses at Serve: the
stored compiler input certificate retained Cargo-Verus's recording-root package
identifier in environment names and the recording installation's shim pathname.
All three direct native artifact hashes and the complete lookup key were equal.

The prospective successor maps only the current invocation's exact known
Cargo-Verus package-qualified environment names, including its name, version and
manifest-origin identifier. The source policy, literal compiler arguments,
features and package source tree remain independently bound. Name collisions
refuse, and unknown environment names and values remain literal. Record/Serve
also binds the configured shim's complete fresh bytes in the key and maps only
that exact observed `VERUS_Z3_PATH` to a dedicated token. Another shim pathname,
changed shim bytes (including restored mtime), unknown observations, incomplete
source evidence or an old schema still miss. Solver-byte and final Currentness
checks remain required; machine-local mode adds no portable shim binding.
This is source preparation, not a portable hit or default selection.
The source-review successor uses an exact allowlist of Cargo path-valued
observations (`CARGO_MANIFEST_DIR`, `CARGO_MANIFEST_PATH`,
`CARGO_RUSTC_CURRENT_DIR`, `CARGO_TARGET_TMPDIR`, `OUT_DIR`). Unknown observed
values remain literal under every prefix, including `VERUS_`, `RUST`, `Z3_`,
`VARGO_` and `CARGO_PKG_`. Same-key regressions check that changed unknown values
refuse through the production stored-certificate validator.

Dep-info environment comments now use the same mapping in both directions.
Unknown comments remain byte-for-byte literal; known names and path values use
the pinned rustc escaping for backslash, newline and carriage return. Unset and
empty values, line order and final line endings are retained. Duplicate names,
ambiguous mapped names, reserved-name literals and unsupported escape grammar
refuse. Machine-local dep-info follows its original path. Old schemas 10 and 11
entries are refused. A real file stage/restore test checks that the restored dependency
file names the consumer shim rather than the recording shim.

A later source audit reproduced a reserved-value collision in source `64224d1d`:
with the same lookup key, its production stored-certificate validator accepted
literal `@@sail-target@@/opaque` observations as changed physical consumer paths
for `CARGO_RUSTC_CURRENT_DIR` and `OUT_DIR`. This is a source-level synthetic
certificate regression, not a demonstrated incorrect verification. Portable
encoding now refuses any known path value that already impersonates an encoded
token, in both compiler observations and dep-info. Unknown values remain literal
and machine-local mapping is unchanged. Schema 12 rejects earlier bundles.
The frozen `64224d1d` source and all failed probe records remain unchanged; no
whole-probe or body build was run from that source.

All 39 shipped-boundary tests and workspace all-target clippy pass on Mac.
These include production stored-certificate validation, foreign SourceMap
refusal, both name-collision directions and a same-size shim mutation with its
mtime restored. A separate replay reads the actual recorded 128 source entries
in each phase and the complete observed environment. Its consumer environment
is reconstructed from retained command/root identities; the failed capture did
not preserve the consumer's raw phase document. This is source validation, not
a successful whole changed-root Serve or unchanged-run freshness acceptance.

The enclosing probe remains FAIL because the optional compiler diagnostic
capture exceeded its unchanged 128 MiB limit. Its unconditional finalizer reaped
both owned daemons, checked source/runtime/body inventories and removed owned
scratch. The earlier Historical attempt is also retained: its hand-renamed
fixture lockfile was rewritten by Cargo's targeted clean between the content
snapshot and metadata-stamp bracket. A Cargo-only control reproduced both exact
hashes; the new fixture uses Cargo's emitted lock before stock and Record, with
all complete package tables and resolved metadata unchanged. Sail's Currentness
comparison was not changed.

External actual-result audit SHA-256:
`f55eed20c7fbc9270814484fa976dc747f31bc1dc5e5b769a92fcc0a8186c4f9`.
The lock-order cause audit is
`9fb4aa1008a039d0d19bb235a4ffa896037d81622648739abf7f5570afe1d580`.

## Product boundary

`SAIL_SHIPPED_RECORD` records an experimental bundle; `SAIL_SHIPPED_DEPS`
serves one. `SAIL_VSTD_BOUNDARY_LOCAL` instead uses a separate machine-local
bundle bound to both literal and canonical registry roots. All require the
research flag. Local mode never remaps VIR or source paths. Schema 11 and the
bundle kind reject old all-unit bundles. Focused, engine and loader-variable
setups use the ordinary compiler path. Changed, missing or unsupported inputs
miss safely. No ordinary CLI, runtime pin or release asset is selected here.

The source policy admits 15 exact official packages, 662 archive file hashes
and their exact feature sets, excluding external macro providers and patches.
Each archive SHA-256 matches the retained resolution; source files are checked
directly, independently of mutable Cargo checksum sidecars. Native observations
bind the actual Verus launcher and embedded compiler driver, initially absent
declared outputs, generated inputs and successful current-run dependencies.
Cargo can pipeline a dependent after metadata emission, so observations require
completed producer provenance at completion, with a two-second arrival bound.
The compiler always runs; metadata readiness never establishes success.

Native graph capture also waits up to two seconds for directories to disappear
from an owned dependency lookup directory. Actual compiler work uses metadata,
codegen and archive scratch directories with different names; none is admitted.
It scans directory entries before copying; a failed first full capture permits
only one additional capture within that same wait deadline, including when a
transient is already gone before the failure is inspected. Every capture
retains the complete original membership, file-shape,
path and byte checks. No directory is ignored: aliases and special files refuse
immediately, and all persistent directories time out. Slow or
continuously changing builds can still refuse reuse. The new real-filesystem
controls are source tests pending execution; this is not native qualification.

## Actual native result

On native c7i.4xlarge in us-east-1, Sail source `6ea94c8d` and experimental
fork `0fe2bfb3` completed all ten application cases. Rust is 1.99.0 for Sail
and 1.98.1 for Verus. The actual Sail binaries are reused from the unchanged
source's passing Linux host gate (686 tests, 35 skipped, clippy). The new fork
build verifies vstd (2,060 checks, zero errors), passes all 15 compiler library
tests and produces a genuine normal release-style runtime. Its archive SHA-256
is `9444987774f0548f75508983843f8aea000ccf734999d8b032d6fa5ee44f06b5`.
No default runtime pin changes.

Independent physical projects use identical manifest, lock and source bytes
with separate targets and proof caches. These are Sail-with-boundary-reuse
versus Sail-without-boundary-reuse measurements, not a stock comparison.

| Round | Without boundary reuse | Fresh project with boundary reuse |
|---|---:|---:|
| 1 | 39.988 s | 9.413 s |
| 2 | 39.840 s | 9.125 s |
| 3 | 38.442 s | 9.336 s |

The initial fill takes 41.561 s. Every fresh project compiles native
prerequisites and verifies the requested target; only vstd is reused, with the
actual fill invocation retained. Its completed compiler document binds 128
loaded source hashes/sizes in each of the separate GHOST and EXEC phases, with
no extra tracked files. Both source sets are checked against the independent
archive policy. Replacing the same private native `cc` path fails with Cargo
101 in 1.808 s, before any verifier invocation.

All three pairs have equal function-verdict multisets (one requested function
and 1,871 vstd entries), complete targets and empty diagnostics. Reused vstd
has unavailable per-obligation detail rather than invented attribution logs;
this is not full structured-output parity.

The two separate cold trace controls use the original shim through a
capture-only adapter with daemon reuse disabled. Each retains all 366 paired
sessions, 2,061 checks and 34,957,056 input bytes. Every recorded raw
input/reply/metadata digest and complete child status is independently checked;
input SHA-256 multiplicities match exactly, without filtering or rewriting.
These controls establish repeatability on the simple unchanged project, not
whole-corpus parity or the absence of skipped verification in the reuse path.

The enclosing screen remains **FAIL**: after all ten outcomes and trace checks,
a redundant final binary-retention step tries to recreate an existing directory.
The actual original binaries had already been retained before application work;
final source checks still complete on all 597 Sail and 1,480 fork tracked paths.
No timing or compiler case is repeated to replace that outcome. Complete raw
archive SHA-256:
`209bac00f8777be98ca5cb69d2e06666709746206cd8fca6ff93b283e6e32487`;
application summary:
`9f5842469485868958b094cfb4a33a01b0980879af575cb17579e979ab63e0a4`;
literal control comparison:
`f9f24a2986e797d7f2ffa268958e1c275df7aceaa6e36090e5243b9f491fedc2`.
Full stock verdict/diagnostic parity, source/artifact mutation refusal, complete
macro/compiler input qualification and both-platform runtime delivery remain
required before default selection.

The earlier `50b116bb` prototype measured 37.871 s versus 8.954 s (4.23×), but
its trace collector captured nothing because the CLI set its own trace directory.
That original enclosing failure remains failed; summary SHA-256:
`eee54507754ad10346efbff41858bb5475c2f75d7f2ce25eedaf0194fd0a556d`.

## Compiler-read source checksums

The pinned compiler is Rust commit `48a229ceaefd4985c50990b14116b6d856af0985`.
Its [SourceFile constructor](https://github.com/rust-lang/rust/blob/48a229ceaefd4985c50990b14116b6d856af0985/compiler/rustc_span/src/lib.rs)
hashes the loaded bytes before BOM/CRLF normalization and retains that checksum.
Its [dep-info writer](https://github.com/rust-lang/rust/blob/48a229ceaefd4985c50990b14116b6d856af0985/compiler/rustc_interface/src/passes.rs)
emits the retained checksum and original size for local source-map files.
Cargo already requests BLAKE3 checksums; this change does not alter compiler
arguments. Independent expected BLAKE3/size constants for 137 admitted vstd
archive files are generated from the separately SHA-256-validated archive,
using an offline generation tool, with no new product dependency.

The dep-info-only revision requires every listed compiler source to be an admitted vstd
Rust file with exactly one matching compiler checksum and size. Missing,
foreign, duplicate, malformed and differently hashed inputs refuse publication.
Restoring a source file after the compiler read cannot restore its retained
source-map checksum, but dep-info does not reliably identify that origin. The existing whole-source SHA-256 and file-set checks
remain separate checks.

The dep-info-only check is additive, not a complete input boundary. The driver
runs distinct GHOST verification and EXEC compilation passes, and later dep-info
can describe the EXEC read rather than the proof input. Rustc separately reopens extra tracked
proc-macro, PGO and debugger files at dep-info emission; those checksums are
not evidence of their earlier reads. The prototype must not generalize this
source-map argument to arbitrary macro inputs, external artifacts or mapped
native libraries. Complete native qualification, source mutation controls,
macro/compiler builtin/span/diagnostic audit, full verdict and diagnostic parity,
and both-platform checks remain required before selection. Exported VIR alone
is not a complete proof-input key because Verus prunes private bodies.

## Direct compiler observation prototype

The successor fork records source-map hashes and original sizes separately from
both actual compiler passes, retaining them in memory until successful GHOST
verification and EXEC compilation complete. Missing, failed or duplicate phases
latch refusal. Only then can it write one bounded completion document. With no
experimental request it returns without recording; the observation is not a
proof verdict or a substitute for successful child exit and complete verification.

The Sail consumer creates a fresh private request, binds the actual spawned
compiler PID and key/run nonce, and requires both phases' admitted source hashes.
Any extra tracked file refuses publication. Both phases' tracked environment
values must match the actual invocation; their union also binds subsequent reuse,
so an EXEC-only dep-info file cannot erase a GHOST-only declared input. Schema 7
rejects older entries lacking this evidence. The native prototype above builds
and exercises this API; complete runtime qualification and selection remain open.

The `1d0f1907` dep-info-only native screen passed its host gate (683 tests,
35 skipped, plus clippy) and repeated three fresh-project pairs: median
41.431 s without boundary reuse versus 9.887 s with reuse (4.19×). The same-path
native compiler replacement still failed before verification. The enclosing
trace-control gate failed again with no captured input files. Source inspection
shows the cached shim returns before its observation tap, so setting the tap's
directory alone does not qualify that capture. Raw summary SHA-256:
`03a227b0cf3bbc291a91724a4bc5a5347e36f1f306dbe71283e89cfa89cb0731`; neither failed trace attempt is reported as query parity.
The actual Sail and original shim binaries from this screen are also retained.

Inspection of all three earlier `50b116bb` pairs finds equal function-verdict
multisets (1 user function and 1,871 vstd entries) and empty diagnostics. Reused
vstd has unavailable per-obligation detail; its baseline JSON run recorded that
detail. This is an explicit detail limitation, not full structured-output parity.
The new consumer does not invent the absent attribution logs.

The first Mac source check of the direct-observation consumer stopped at clippy
on a string-extension check and two expanded functions' lengths. No tests ran.
The source now uses the explicit path extension and extracted publication/cache
validation helpers; the original failed check remains retained.

## Prior attempts

All entries below are on 2026-10-17; failed or interrupted attempts remain failed.
Raw compiler streams, source packets, keyed observations and results are retained
outside the repository. No unit fixture establishes real-project acceptance.

- Initial source: 15 native tests passed; workspace lint failed on documentation.
- `930dfea8`: native compile failed on environment-pair types; application unrun.
- `930dfea8` corrected: 17 Mac tests passed; workspace compile found missing origin field.
- `05c4377e`: portable fill refused registry-bearing VIR; fresh attempt missed; changed native compiler failed before verification.
- `dcc2bb9e`: unrestricted local hit 8.456 s versus 37.892 s, one sample; arbitrary first-fill macros remained admitted, so unqualified.
- `b3f23535`: native provenance refused the presumed sysroot compiler identity; fill missed, later cases unrun.
- `67c7d0ea`: Mac clippy and 669/670 tests passed; error-code registry failed. Documentation correction passed its targeted check.
- `67c7d0ea`: native transitive provenance refused; fill missed, later cases unrun.
- `a9856b8f`: native records demonstrated Cargo pipelining; fill missed, later cases unrun.
- `def9c258`: native provenance reached proc-macro compilation but refused ordinary `-C prefer-dynamic`; fill missed. Complete Mac host check passed 671 tests, 35 skipped, plus clippy.
- `991d134d` fork / `6ea94c8d` Sail: Linux host gate and normal verifier build pass, but a compiler library test uses an obsolete source-name constructor; application unrun. Test-only `0fe2bfb3` corrects the pinned API.
- `0fe2bfb3` fork / `6ea94c8d` Sail: all ten application outcomes and literal controls complete; enclosing final retention fails as recorded above.
- `50b116bb`: native lint and 24 focused tests passed; three actual reuse pairs completed; enclosing trace-collection gate failed as described above. Mac lint, 24 focused tests and receipt-origin test passed.

The corrected direct-observation consumer passes the complete Mac host gate:
clippy and all 675 enabled tests, 35 skipped, with unchanged source and an owned
private target removed afterward. This qualifies source compilation and tests,
not complete runtime or default-mode acceptance; the separate native screen
above covers the experimental fork API and actual reuse.

Independent source review finds an extra diagnostic on damaged-entry fallback:
the prototype prints `SAIL3133` before running the real compiler. The successor
removes that output path and keeps refusal reasons in the optional trace.
Its 19 focused Mac boundary tests and all-target `sail-verus` clippy pass,
including damaged libraries, malformed destinations and unreadable manifests
with preserved refusal reasons and no installed outputs. Actual byte-for-byte
fallback output remains a native qualification gate.

The same review finds no additional steady-state input omission within the
closed official machine-local source/feature model. It does not attest native
artifacts' mapped bytes: before/after pathname hashes alone cannot exclude a
different macro library being consumed and then restored. A targeted actual
consumption control remains required; unrestricted hostile local cache writers
are outside the trusted machine-local cache model. This is an unresolved
qualification boundary, not a demonstrated wrong verdict or a default-mode
acceptance claim. Portable recording and serving remain separately unqualified.


## Private native inputs: implementation, native qualification pending

The native substitution control in [#222](https://github.com/Chelis-Lang/sail/issues/222)
uses Sail fixture `c0cb340b` (product `5bd9ca39`) and the genuine `0fe2bfb3`
runtime. Clean A completes with 1,871 vstd function records. Replacing the
builtin-macro output after keying and restoring A after the child exits produces
a different vstd metadata/VIR pair under the same schema-7 key. The vstd child
exits zero and publishes complete separate compiler-read phases; the unchanged
requested project then fails to import vstd with E0463. The complete units and
all artifact digests verify. The raw archive is
`5ee394306cac9f9c11f9e90deb8ff8a1010ea5eb61e9aa62c123dac83ae1dd39`.

The extra proof-canary assertion did not fire: the fixture instrumented
`verus_keep_ghost`, while this source uses the ordinary `verus` entry. That
control remains failed, and no clean consumer or wrong-verdict claim follows.
Independent review treats the controlled metadata failure as sufficient reason
for protective copies and a differential repeat, not as successful canary or
replay qualification. The preceding coordination attempt stopped before input
mutation on the actual Unix argument encoding; archive
`45ce80508a452fe9f267516c60c04222458347c35acc2f58dcb0e4c70ed00fca`.

The successor copies exactly the three admitted direct native artifacts into a
fresh owner-only per-invocation directory, checks their bytes against successful
producer provenance, and gives the actual compiler those private paths. It keeps
basenames, source paths and all other compiler arguments. Copies survive through
publication and are removed with the call. Original source/provenance rechecks
remain; copy failures decline the cache silently. Schema 8 rejects earlier
unsnapshotted records. Additional externs, adjacent VIR and foreign native
metadata graphs remain refused.

The actual Linux macro libraries import only libgcc, libc and the ELF loader,
with no target-library dynamic dependencies or search paths; builtin has no
non-sysroot dependencies. This closes the recorded three-input shape, not
arbitrary native graphs. macOS loader coverage, protected substitution, literal
output/query parity and full native acceptance remain pending. The earlier
4.27× measurement does not qualify this successor's performance.

The private-copy successor passes 32 focused boundary tests and all-target
`sail-verus` clippy on macOS. These include original-path substitution, private
copy damage, missing input binding, symlink refusal and rejection of the older
schema without placing outputs. They are source checks, not native acceptance.


### Protected native comparison: pass

Source `361a5cf7`, with coordination-only fixture `b8be218c`, and old fixture
`c0cb340b` were built genuinely on one c7i.4xlarge in us-east-1 with the retained
`0fe2bfb3` runtime. All five control outcomes meet their expectations:

- Old clean A completes with 1,871 vstd functions.
- Correcting the old control's ordinary `verus` entry produces the actual B
  marker and a 1,872nd vstd proof function. It still publishes under A's key,
  and the unchanged requested project fails with E0463 after A is restored.
- New clean A and the protected substitution both complete and remain current,
  with 1,871 vstd functions and identical per-function verdicts and diagnostics.
  The protected compiler's three actual private input files have the same bytes
  as A; B's marker and proof function are absent.
- A fresh consumer reuses that protected entry as machine-local evidence and
  completes the project with the original verdicts and establishing run.

Every one of the 366 literal cold solver input streams matches, including
multiplicity, between old clean A, new clean A and protected substitution.
The original native input hashes match across all four pre-substitution arms.
All retained unit payload hashes verify. Source checks pass on 603 new and 599
old tracked paths; both pairs of compiled binaries and the runtime remain
unchanged. The stored dep-info names no private native-copy paths in this shape;
ordinary unchanged-run acceptance remains separate. The native host is terminated.

Raw archive SHA-256:
`42628f6a3636ae78a29cef28381add07d74755d67a8288ec9b633f3382317c88`.
Independent retained component review:
`73dcad690bd07e51369bcb24081efd923f9f80c75ad913300d96b9fb37c2322f`.
This qualifies the controlled Linux input-consumption fix, not whole-corpus,
macOS runtime, performance or default-mode acceptance. The earlier failed
canary and argument-format attempts above remain failed.

- `88a30630` complete Mac host run: clippy passes; 686 tests pass and one
  fails because the removed corruption warning remains in the active error-code
  registry. The successor removes that unused registry entry and records its
  retirement in the changelog; the registry check remains strict.

## Native producer consumption: successor, unqualified

The schema-8 private-copy implementation at `ef918024` completes three native
fresh-project pairs on c7i.4xlarge in us-east-1: without reuse
38.462449 / 38.296493 / 38.229097 s; with reuse
9.349908 / 9.368559 / 9.307884 s. Medians are 38.296493 s and 9.349908 s
(4.096×). The fill takes 39.521885 s; an unchanged same-project run takes
1.171538 s with every receipt reused. All pairs have matching complete current
function verdicts and empty diagnostics, retaining the actual establishing run.
These compare experimental Sail with and without boundary reuse, not stock.
The same source completes the native workspace gate (698 tests plus doctests),
solver tests (35), all local E2E phases plus extra, PR conformance (33 units),
FAST (147 units / 3,450 functions) and STANDARD (159 units / 12,726 functions).
Every corpus tier passes in pass-through, fill, warm and engine modes with zero
Different, Unstable, infrastructure errors or skipped projects. STANDARD records
one resource-limit drift unit in each arm, with no verdict difference. Tracked
source checks pass after every step and the final worktree is clean.

These regression gates use the selected cc7 runtime and unchanged stock oracle;
the paired experimental performance control alone uses observer fork `0fe2bfb3`.
They do not qualify the observer runtime over the corpus or supersede the native
producer gaps below. The final raw archive is
`157f4084b6774190dc8af7bf431a05843051fc7ea33b0205947bad64131e352c`.
The schema-9 successor remains independently unqualified and disabled by default.

A subsequent combined source review finds two remaining producer boundaries:
a native source or transitive native library can be replaced during compilation
and restored before endpoint checks. This is distinct from the passing direct
vstd input-substitution control. Schema 9 requires the new native compiler
protocol from fork `067d0d7c`, independently copied complete native dependency
graphs and qualified current-run producer records. It remains disabled by
default; the preceding measurements do not qualify this successor.

The pinned Rust compiler API witness compiles the exact observer modules and
ordinary callback wrapper, with only the unrelated source-base configurator
stubbed. Four module tests pass. Four actual compiler controls show unchanged
unobserved/observed library bytes, retained source B checksums after restoration
to A, actual child-PID binding, and no completed document after a failed compile.
A separate actual `include_str!` control shows README in both source-map and
extra-tracked-file inventories with its retained checksum. Three equivalent
Rust feature-cfg spellings really select the same branch; admission now refuses
noncanonical spellings instead of ignoring them. These are API/source controls,
not a genuine full-fork build or real-project acceptance.

Failed source attempts remain visible: the first API witness build omitted
`rustc_private` and its dependent launch was unrun; the first expanded consumer
clippy run failed the test-length lint; an all-tests-in-one-process Mac run
passed 227 tests but the interrupted-engine fallback test returned ENOENT with
unknown cause. That exact fallback test passes separately under both original
and short temporary paths. The complete Mac host gate then passes clippy and all 693 enabled tests,
with 35 skipped, using short `TMPDIR`. The isolated failure's cause remains
unknown; no check or expected output was weakened. The retained source-check
index SHA-256 is `b9526835096e8facffb6c5840b8ff04df7fdaa4a646c9f2a727cde4db73fd6f9`.
Full runtime/native mutation controls, default parity and both-platform runtime
qualification remain open.

Independent combined source review finds no additional unsafe-serving issue.
It finds a fail-closed arrival race: recapture can discover an rlib after its
producer's metadata record appears but before the library record is written.
The final inventory now gets its own bounded record-arrival wait before body
validation, without repeatedly hashing libraries. The successor's complete
Mac host rerun passes clippy and all 693 enabled tests, with 35 skipped.
Final source-check index SHA-256: `5e7770398583b2d7660ef5b51fbc4a33ccee35ec8dc0d032d92727f073e58747`.

### Genuine Mac runtime and initial integration

Fork `067d0d7c` now has a genuine normal aarch64-apple-darwin build: all
17 compiler library tests pass and vstd verifies 2,060 checks with zero errors.
The runtime archive SHA-256 is
`3509fedca54c04c585f12773c01a4c600f19254fa5d04ad6f8618b1b255c9a1d`.
The first build attempt stopped before compilation because a nested checkout
inherited Sail's Cargo workspace. An independent clone outside that workspace
builds without source changes. No Mac performance claim follows.

The first actual Mac integration completes ordinary verification but publishes
no cache entry. Its cache path uses `/tmp`, a system alias: the graph boundary
intentionally requires canonical owned target paths and refuses those lookups.
The test setup now uses `/private/tmp`; the guard is unchanged. The actual
native builtin command also uses Cargo's ordinary macOS
`-C split-debuginfo=unpacked`. Native admission now accepts only the compiler's
`off`, `packed` and `unpacked` enum values, retaining the literal option in the
key and rejecting other values. No compiler option is added or rewritten.
The original run remains FAIL; fresh-consumer and unchanged controls are unrun
in that attempt. Full Mac host checks on the flag-admission successor pass
clippy and all 693 enabled tests, with 35 skipped. Build/first-integration index
SHA-256: `c8d66561601000eadf72e2b1411871afd01a3eaa60d6d2996e13365156b38c0d`.

The canonical-path Mac successor still completes ordinary verification but
misses publication: ten actual native completion documents establish nineteen
outputs, while one native graph capture refuses and three later macro units
lack completed graph producers. The first capture's cause remains unknown.
The optional research trace now records a bounded directory inventory on graph
capture refusal, without changing admission or ignoring any entry. The original
miss remains failed; fresh-consumer and unchanged controls are unrun.

An intervening copied-executable launch exits with SIGKILL before any compiler
work. Both copies have identical bytes and pass on-disk signature verification;
the build-cache original and an atomic new-inode copy launch successfully.
This is retained separately and does not qualify the integration. Failed-control
index SHA-256: `7121900c124784c5632f2f754ab441c1ccd816f9b9bc81a38359cf551b42c05b`.

The diagnostic successor `2d264485` identifies a real temporary `rmeta` directory
at refusal. The metadata-only wait at `e304d162` passes all 697 enabled Mac host
tests (35 skipped), but its actual compiler control still misses publication:
the refused graph also contains temporary `rustc` and archive directories.
Both integration attempts remain FAIL; their fresh-consumer and unchanged
controls are unrun. The generalized wait leaves full graph admission unchanged.
Its first Mac test build at `cbf8c71d` fails because the pinned rustix has no
`mkfifoat`; the FIFO test now uses the existing host-utility pattern on both
platforms. This build failure provides no runtime qualification.

The portable successor at `e8b0399f` passes all 697 enabled Mac host tests and
publishes a real vstd unit with 1,872 function verdicts after 24 native output
records. Collection then fails while copying an IPC socket; this does not
qualify the unrun fresh-consumer or unchanged steps. A separate continuation
uses that exact retained fill, but its fresh consumer misses: a transient
first capture refuses and the freshly compiled macro bodies also differ.
The bounded retry successor passes eight graph filesystem tests and all 698
enabled Mac host tests (35 skipped). Its Linux acceptance is separate.

The retained Mac load commands expose the absolute target path in
`LC_ID_DYLIB`; [VI-0026](../verus-issues/VI-0026-macos-native-install-name.md)
records a minimal pinned-compiler reproduction and the stable install-name
control. The experimental Mac successor `8423f803` binds the additional compiler
tokens and still compares full native artifact bytes. Its actual public fill,
fresh consumer, unchanged and loader checks pass with genuine fork `067d0d7c`.
Each returns the same 1,872 function verdicts, also matching the earlier `067`
fill without the install-name option. The fresh consumer reports machine-local
reuse with the actual fill's establishing invocation; the unchanged run reuses
every target receipt. Both complete native macro bodies are byte-identical
between the two projects. Runtime and executable inventories remain unchanged;
all 699 enabled Mac host tests and clippy pass, with 35 tests skipped.
Acceptance-index SHA-256:
`f43a196eb76f343c3f7a182307fff14e960e21ac3cc9e486fcbf2fa1d53cbebb`.
This is a positive public-API, native-input and loader control, not stock
conformance, an adversarial mutation check, default selection or a Mac timing
claim. Linux qualification remains separate.

### Linux schema-9 controls and remaining runtime qualification

Exact Sail `3c151304` and its fixture-only derivative `842e86fe` run against
retained observer-runtime bytes from fork `067d0d7c` on a native
c7i.4xlarge (16 CPUs), us-east-1. Selected-cc7 workspace checks pass 709 tests
plus two doctests (35 skipped), solver checks pass 35 tests, and all local
E2E phases plus extra pass. These regression checks do not qualify the observer
runtime's corpus behavior. Their retained archive is
`e11d2de4fb1869d1f9e2e6c763486da188b5ce7f9c34d150df18d83683775d58`.

The eight-call experimental cost screen retains every sample. Baseline
fresh-project times are 35.889799 / 35.720165 / 36.214330 seconds; reuse times
are 10.083949 / 9.969854 / 10.327060 seconds. Median time falls from
35.889799 to 10.083949 seconds (3.559×). Fill takes 38.935973 seconds and the
unchanged run takes 1.328956 seconds. Every call is Current with the same
1,872 complete function verdicts and diagnostics; fresh consumers retain the
actual fill's establishing run. This compares opt-in experimental Sail with
and without boundary reuse, not stock or default-mode performance.

The actual native-source A→B→A control records the compiler's B source reads,
rejects the producer, and returns Historical with zero committed receipts and
zero published units. The later remaining-only transitive A→B→A control passes
in 68.764 seconds: the native child and actual CLI root exit zero, three
successful opens use the private A graph and none use the mutated public B
paths. All 366 complete literal solver-input stream multiplicities and every
function verdict and diagnostic match the retained clean-A control. All 5,271
regular per-thread trace files (16,444,939 bytes) are retained and checked under
the prospectively declared 8,192-file / 64 MiB bounds. Its owned daemon starts
outside tracing and is reaped; the trace adapter is restored. Final checks pass
for all three Sail source maps, all fourteen original runtime-package members
and all four retained Sail binaries. The final raw archive is
`b969e8cfdf773eaaa8b3a6ec0e0aa4ca7e3cee55f165dc843c24e4c50099e235`;
independent full-member and semantic review is
`358bc6422217f3c6d6dd92029642d9326bbad6e935b8c136f097cebfed4b7000`.

The enclosing run remains **FAIL**. After the control passes, the real corpus
entry rejects the packaged runtime with `SAIL3120`, missing required
`build_seconds`. Python archive installation had accepted its minimal manifest;
Rust `Installed::at` requires the complete normal build manifest. FAST executes
no corpus cases and STANDARD is unrun. No old timing or manifest field is
invented to repair this record. The original fork postbuild source guard also
remains failed/unproven: it ran from `source/` rather than the repository root.
The genuine compiler/vstd build is scoped evidence, not a successful final
source guard or a qualified installable runtime.

The next supplier combines the reviewed binder/test-isolation and compiler
observation sources at fork `e5365c05`. Source review establishes an exact
production union, not runtime acceptance. A genuine normal build must retain
its actual complete manifest, matching vstd/exports and correct-root source
checks, then pass the actual Rust runtime admission before corpus execution.
Same-source full RVT, determinism, four-arm FAST/STANDARD/DEEP and matching Mac
runtime/delivery gates remain required for final selection. Completed component
CI, cost and mutation controls keep their original source/runtime scope; no
combined result, public pin or default enablement follows from them.

Failed native attempts remain indexed without replacing their scope:

- 2026-10-17, fork `067d0d7c`: build succeeds, enclosing final source guard FAIL
  from the wrong cwd; archive `e02f0eeed94a21a700cb6a1af901e261d97eaa7446f824d1526337cd01b8948c`.
- 2026-10-17, Sail `3c151304`: selected-runtime CI passes, later host build FAIL
  from a Docker-owned conventional target; archive `e11d2de4fb1869d1f9e2e6c763486da188b5ce7f9c34d150df18d83683775d58`.
- 2026-10-17, Sail `3c151304`: cost and source controls pass, enclosing
  transitive-control timeout FAIL (cause unknown); 5,281 trace files also exceed
  its frozen 4,096-file bound. Archive `f91ba8386558649b8af7efc0992b99a88498057671e96be6a3c5cdfb8572c7c7`.
- 2026-10-17, Sail `3c151304`: remaining transitive control PASS, enclosing
  corpus-startup manifest FAIL; archive `b969e8cfdf773eaaa8b3a6ec0e0aa4ca7e3cee55f165dc843c24e4c50099e235`.

The [source integration](proof-reuse-integration.md) preserves this path as a
separate default-off experiment. Enabling both research switches refuses with
`SAIL3135`; no integrated native acceptance is inferred from this record.

The portable compiler-source candidate also checks its current sysroot from
native driver processes. Its standalone verifier version query now clears
only `__VERUS_DRIVER_VIA_CARGO__` on that metadata subprocess; the actual
native compiler keeps Cargo mode and every original argument. The original
admission witness incorrectly resolved the outer plan in native mode and
failed before native admission (result
`2e2b96d18c5c17445ecb5829081f04d247b4c7d14403c7affdd60a27ea2b9cd6`).
The later corrected outer-plan/native-child witness exercises this scoped
query repair; its actual acceptance and limits are recorded below.
The next witness also exposed the candidate's use of the registry-crate
64 MiB source bound for the complete 71,933,732-byte pinned rust-src tree;
it refused before native admission (result
`d386b44c1055fbfc12412ccbeb9867928ca21b59da75a829e3a2c90fcda9ab0b`).
The compiler-source domain now has its own 128 MiB bound with the unchanged
16,384-file limit and full fresh file inventory. Registry admission retains
its original 64 MiB bound. The actual native admission gate and diagnostic
counterexample are recorded below.


### Portable native diagnostic eligibility candidate

The real outer-plan/native-child witness now reaches actual compiler
observation with the unchanged official closure. Its default builtin case
passes admission, exact original/candidate streams and the successful native
output plus SourceMap certificate checks. Foreign and modified-source cases
refuse before added options and retain literal original diagnostics. The whole
witness nevertheless **fails**: an unchanged official builtin invocation with
`--cap-lints allow --force-warn missing_docs` is admitted and emits different
registry paths in its warning diagnostics. Result SHA-256:
`1dea107f0d84bd7b274e87d7d41fb3bb417d9a30cb6c8b5ba413f1393bb1d7d7`.
This is a source-qualified counterexample to the existing registry remap, not
proof that the compiler-source remap alone caused it. The earlier direct-flag
failure remains separate; no diagnostic is normalized or suppressed.

A candidate successor restricts portable native option binding to the
recorded pinned-package Cargo shapes. It requires capped lint reporting,
known lint spellings, official feature admission and recorded non-feature cfg,
check-cfg, codegen and driver-role shapes. Forced warnings, custom cfgs and
unsupported tuples refuse before added options, observation directories or
provenance, then compile through the existing original-argument fallback.
The table comes from 25 successful native output observations across fourteen
packages; it is an eligibility restriction, not a substitute for fresh source,
private graph, runtime, compiler-read or output checks. The complete original
arguments remain keyed. Machine-local behavior is unchanged.

Portable planning and source naming also decline unsupported global Rustflag
selectors in the environment, Cargo build/target/env configuration or inline
`--config`/`-Z` contexts. Benign ordinary warm naming remains separate from
bundle admission. The prospective witness retains the old foreign, modified,
default and forced-warning cases and adds a custom-cfg case.

That exact successor passes the five-case Mac witness with genuine e536 Verus
and Rust 1.98.1. Its freshly compiled Sail test artifact also passes the three
focused guard controls and the actual Rust predicate over all 25 retained
Cargo tuples, including prettyplease's recorded check-cfg multiplicities.
The official default compiles successfully and establishes the checked native
output and actual SourceMap certificate. Both unchanged official unsafe
invocations still pass source admission but refuse compiler observation before
added options: forced warnings retain all 440,844 stderr bytes and exit zero;
the custom cfg retains all 717,616 stderr bytes and exit 101. Foreign and
modified sources refuse too. All five preserve the complete original exit,
stdout and stderr. Fresh source/runtime/toolchain/shim guards and owned child
cleanup pass. Result SHA-256:
`e72fc30a53a7df226b4ea575578e197aaba7ead28e63a516c11b5b5c1b8ab628`;
raw audit SHA-256:
`1d895ab72801b2e446004f2271590fedd1b9a704717432afef56ada87095b22a`.
The tested production/test patch is
`6013e25c474f97705d5aebf5f3ff594cd80a2ca65f6d00b518746acce9c21412`
on `c4b1644f`; the retained actual test binary is
`1ad50aa700106bfcc16024d1f1cf7c0f8594bd9b21fcae7460575b00ac5a1502`.

This qualifies these native admission/refusal and diagnostic controls only.
The default output is an rmeta, not a portable native macro library; no
`ld -S` option is integrated. Whole-host/lint validation, staged release
first-use, portable dylib identity and performance remain pending. The earlier
admitted-warning and direct-flag failures are not reclassified.


A further candidate adds the constructed Mac native proc-macro
link option `-C link-arg=-Wl,-S` after the guarded admission above. The earlier
tiny producer-only direct-compiler matrix passed library identity and all
unmodified-consumer diagnostic cases, but did not establish the real closed
Sail/native producer chain. The candidate therefore remains unqualified until
an actual two-root Record/Serve run retains both roots' native libraries,
complete source-read certificates, exact full verdict/diagnostic comparisons,
and release-origin/Current/unchanged provenance. The admitted-warning failure
and older composed diagnostic failures remain indexed; no consumer remap or
comparison relaxation follows from the direct-compiler result.

### Guarded changed-Rustup Mac components

On 2026-10-18, `c4b1644f` plus product patch SHA-256
`1e0d2b4896dbabaaea1fe8ed3a2a1402a6ee6167d739c167c8190b9444104a39`
passes the actual same-Mac changed-root Record → Serve → unchanged components.
Cargo, project, installation, Rustup and sysroot paths differ physically. The
three successful Current reports retain 1,872 functions each; verifier
invocations are two, one and zero. Serve and unchanged retain the exact shipped
release identity. All six positive stock comparisons pass. Both roots' negative
JSON/full raw-child diagnostic comparisons and literal public text comparisons
also pass. Direct native artifact bytes and complete compiler-source tree hashes
match across roots. This establishes functional portability components, not
fresh-machine or first-use performance acceptance.

The enclosing full cohort remains **FAIL** after 199.34 seconds. Only two of
twelve required native-consumer pairs pass: its purported public macro panic
input emits an ordinary `unexpected token` error in both actors, so the strict
genuine-panic prerequisite refuses. The remaining ten pairs are unqualified;
identical syntax errors do not qualify panic/backtrace behavior. No threshold,
diagnostic comparison or deadline is relaxed. Final source/runtime/product
guards, complete metadata/compiler capture and owned-child cleanup pass.

Result SHA-256:
`d63c77fd30b07235c8af4ce8beedb42fd4e89000608767f0fbccbdbd878efa42`.
An independent retained-component audit verifies all 703 metadata paths
(615 distinct bodies, 21,693,796 bytes), all 71 compiler paths (61 distinct bodies,
228,150,451 bytes), both literal negative streams and three Current reports:
`6b39e8237e81e997f7315e988b70b61b605603af2bac7b2a06a84844fa143941`.
Raw evidence is outside git under
`shipped-proof-release-activation-plan-2026-10-18/compiler-source-paths/guarded-debug-map-source/full-cohort-02/`.

Earlier attempts remain failed: the original full cohort stopped at a mismatched
raw-child/public-diagnostic comparison layer; focused A01 lost Cargo's inherited
jobserver descriptors, A02 refused disk admission before compiler work, and A03
joined the compiler child's exit 1 as though it were outer Cargo exit 101. The
corrected retained A03 comparison passes independently; its enclosing failure
remains. None of those attempts qualifies the complete native matrix.

The current-main composition preserves the independently qualified scheduling
and output changes while restoring the release path. Its retained-plan condition
keeps both receipt-coverage and shipped-plan exclusions. This source composition
and the prerequisite/strict-origin packaging successor require their own complete
platform gates and release first-use qualification; default eligibility remains
held and v1 remains quarantined.

The distinct native-only successor corrects the fixture using the admitted public
`verus_keep_ghost!` macro's `open(crate) spec const` branch, which genuinely panics.
All twelve original/candidate pairs pass: A/B × successful compile, panic and
standard-library diagnostic × `RUST_BACKTRACE` unset/1. All 24 compiler calls retain
exact exit status and complete stdout/stderr; every panic pair meets the unchanged
genuine-panic prerequisite. It uses independently copied original/candidate macro
bodies and producer provenance retained from the full cohort, without rebuilding
Sail, its comparison core or the macro libraries. Source/runtime/product guards,
complete capture and cleanup pass in 47.53 seconds. This is native-consumer
qualification, not a new whole Record/Serve run or first-use performance result.
The original full cohort's failure remains.

Native result SHA-256:
`c4ae9009265124016bccf1dc2302d3ce0b37d53e39bae7e1b9cffad1f06a0ca5`.
Independent audit verifies all twelve pair streams/statuses and four actual panic
prerequisites, 103 metadata paths and four compiler-artifact paths:
`6393a43bd892fb50a5959c56fdf9cc3884cd2d6b9b0ba842dbf6efa1b0197f3b`.
The raw directory is the sibling `native-matrix-03/`. Current-main composition,
complete platform gates, public staged-archive first use and useful measured
first-use gains remain pending.
