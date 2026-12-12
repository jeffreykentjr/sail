# Kani batch benchmark validation

Status: the native corpus, isolated history fixture, Linux pre-push
and macOS host gates passed on the composed candidate.

## Scope

The benchmark code at `a8aec9e2` was composed with the experimental Kani
reuse candidate as `ec6f3d9c`. The test ran on a native Linux
`c7i.4xlarge` in `us-east-2a` on 2026-11-29. The direct driver uses
stock Kani 0.68.0. The Sail CLI uses the pinned fork release
`sail-kani-0.68.0-2`. The runner verifies the tool pins and retains native
streams, exports, actual lockfiles and per-sample reports.

| Command | Corpus scope | Native results |
|---|---|---|
| Cold | run-modes | 2 pairs at 18 harnesses and 364 checks per pair. Zero replays in both Sail samples. |
| Warm | arrayvec-pilot | Seed and 3 measured pairs at 9 harnesses and 1,817 checks per pair. All three measured Sail calls replayed closure receipts in 0.082 s or less. |
| Edit | arrayvec-pilot | Seed and 2 measured pairs at 9 harnesses and 1,817 checks per pair. Each edit replayed all 9 exact CBMC results. |
| History replay | x86_64 | Seed and 1 measured commit. The measured commit matched 34 harnesses and 6,023 checks with 34 exact CBMC replays. |
| CI rerun | arrayvec-pilot | 1 fresh stock run completed. The Sail row reserves the signed CI measurement. |
| History fixture | Two commits with untracked locks | Both generated-lock and frozen-lock suites passed their seed and measured pair. Each frozen lock matched the corresponding generated lock byte-for-byte. |

The full native archive is `2026-11-29-kani-bench-ec6f3d9c-final-raw.tar.gz`,
SHA-256 `a77f5d17cc24f49987503f50e9f007853046bc30403127222f582a7d01c6588b`.
It contains both arms, the generated and frozen lockfiles and the executable
checks for the result summaries.

The independent functional reviews exercised recorded s2n exports
(40 harnesses, 28,647 checks), check ID, ordinary description and
ordinary source path changes, tracked and untracked history locks,
identical arm options and retained timings on refusal. All 23 focused
Kani tests passed on the final benchmark feature source.

The full native Linux pre-push on `ec6f3d9c` passed the workspace
gate, all 55 pinned-solver tests, all end-to-end phases and fast PR
conformance. Each Verus arm returned 33 of 33 Same with zero unstable,
different or infrastructure results. The archive is
`2026-11-29-kani-bench-ec6f3d9c-prepush.tar.gz`, SHA-256
`7c64c39b33aa832c751095ad9913679e2f62aaaf9356b96ce72ddf81d963f11c`.
The final feature commit adds this record and the guide link to the
independently reviewed benchmark source.

The same `ec6f3d9c` source passed `ci/run.py host` on an Apple M4 EC2
Mac in `us-east-2a` (macOS 26.7.3, build `25G342`). Serial nextest
reported 1,575 passed and 59 skipped. This covers the macOS workspace
build, lint and non-solver tests. Archive
`2026-11-29-kani-bench-ec6f3d9c-mac.tar.gz`, SHA-256
`ae7f966ee934c10298b1d4221c2aec4338de213eddac5459b091f7d76c6e855c`.

## Standalone on the patched main baseline

Native `c791f4bb9b34ba16cc4afb14e48b98ddd8320c2d` added the same
benchmark commands to the patched dependency baseline. It passed the
workspace gate (1,602 passed, 59 skipped), 55 pinned-solver tests, every
end-to-end phase, and Verus fast PR conformance (33 Same in each of
four arms). The compiled sources and gate entrypoints agree with the
standalone feature branch after #844. The benchmark's changed Rust
files are byte-identical to the earlier macOS-tested composition.

The first standalone workload startup stopped before timing because the
CI-image host lacked Cargo. The pre-push passed separately. Archive
SHA-256 `f0d992091e160acfdbce3eebf3ea72521e4b839e831f57c8d29f37ef9898a80b`.
After installing Rust 1.99.0, a retry stopped before timing because the
CI container owned the target directory. Archive SHA-256
`fb92a3263e6e18d66c2d4315770bbb8dabef48599ed29ffcf5df8483511ad736`.

The successful retry used a private target subdirectory on the same
native c7i.4xlarge in us-east-1d. All measured pairs matched and reported
zero CBMC replays. Both generated and frozen lock fixtures passed, and
the stock CI control completed. These timings cover the pre-reuse CLI
baseline.

| Workload | Harnesses / checks per measured pair | Stock median | Sail median |
|---|---:|---:|---:|
| Cold run-modes, 2 pairs | 18 / 364 | 0.65 s | 0.87 s |
| Warm arrayvec, 3 pairs | 9 / 1,817 | 4.91 s | 5.23 s |
| Edited arrayvec, 2 pairs | 9 / 1,817 | 5.66 s | 5.69 s |
| x86_64 history, 1 measured pair | 34 / 6,023 | 26.44 s | 20.42 s |

The standalone workload archive contains native streams, locks and pair
records. SHA-256
`d0a72141cca75eaa8fac2e820e7fed97efb127538fa380422977cf61f72c1e71`.

## Earlier attempts

| Candidate | Result | Archive SHA-256 |
|---|---|---|
| `5c3d1eb0` | Native launch stopped before build because the host lacked the pinned Rust toolchain. | `ce0f7b656d3d183558ff4bd0e391990f30bf269bfd48f80178670cf7f28154f0` |
| `65b84484` | The native startup script retried installation in an already populated runtime destination and stopped before build. | `7bc05f9d0f4d71198fb7c8f0e41060134208e3ec4a8df8961a68d9e94d2d3577` |
| `65b84484`, retry | Native arrayvec refused the generated `--unwind` argument. Kani requires a harness selector with that flag. The candidate uses Kani's batch defaults and harness attributes. | `160a7bc79fab93c89a2611ca0b1b78c3ecc597bcfac8818aaf25f7d1f1f85b2a` |
| `ec6f3d9c`, initial | All corpus rows passed. The fixture reused an earlier checkout's Git remote and could not fetch the new fixture commit. | `2019cc829f4c3c5f692d8edcea3281608791cbebac7b97bac928dc4180fff3a2` |

The first macOS launch stopped before the host gate because the detached
shell could not attach to a console. The successful gate ran over SSH
from a persistent local service. The raw macOS archive retains the
first launch error.

The independent review controls are archived as
`2026-11-29-kani-bench-functional-reviews.tar.gz`, SHA-256
`c48e678ddc12aba5f37e7b0d6a8af192457cf1a005c12d7c0635b994e5c28b33`. Raw evidence is kept outside the repository.
