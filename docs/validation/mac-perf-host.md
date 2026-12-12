# macOS performance-host helper and workspace host gate

On 2026-11-29, standalone source `2a5eecff` passed
`NEXTEST_TEST_THREADS=1 ci/run.py host` on an EC2 `mac-m4.metal` in
`us-east-2a` with arm64 macOS 26.7.3 (25G342), Rust 1.99.0 and
nextest 0.9.143. Workspace Clippy passed with warnings denied. All 1,558
selected tests passed and the existing profile skipped 59. The host used
SSH without a logged-in console session, with Developer mode disabled and
system assessments enabled. The run kept the original test assertions
and timeouts.

An alternate SSH configuration path containing a space worked against the
live Mac for `sync`, `run` and `ssh`. The 24 Linux host-helper tests
passed, including argument preservation for a spaced config path. The
Mac host gate exercises Kani code portability. Running the experimental
Kani backend against its pinned toolchain requires Linux x86-64.

| Attempt on 2026-11-29 | Result |
|---|---|
| `824da5fb`, C1 precursor | Mac Clippy failed on platform-only unused code in the Kani CLI and conformance modules. |
| `b92d49cd`, C1 precursor | Mac Clippy failed on the remaining unused conformance items. |
| `e156fdc1`, C1 candidate, default threads | 19 tests failed, including daemon handshakes, CLI jobs and temporal workers. |
| `fdd3383e`, C1 candidate, default threads | 16 tests failed with similar symptoms. An isolated temporal worker test passed. |
| `2a5eecff`, two threads | 1,557 passed. The queued-writes daemon test timed out during the synthetic solver handshake. |
| `2a5eecff`, isolated daemon test twice | Both attempts timed out waiting for daemon readiness. Three direct launches of the same binary bound a socket in 30–32 ms. The cause of the test delays is unconfirmed. |
| `2a5eecff`, one thread | Full Mac host gate passed. |

Raw logs and control scripts are retained in
`2026-11-29-mac-perf-host.tar.gz` (215,318 bytes), SHA-256
`15bda4badf20da6bac35e66215041e9a8a93512123796233c72871dc07c7d13a`.
