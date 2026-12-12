# Shared-cache signature dependency update

The required Workspace gate on Kani PR #842 rejected the locked
`curve25519-dalek` 4.1.3 after passing 1,638 tests. The same advisory check
refused the dependency on `main` (`05f77f71`). The dependency update in
[ADR 0194](../decisions/0194-patched-curve25519-for-cache-signatures.md)
selects `ed25519-dalek` 3.0.0 and `curve25519-dalek` 5.1.0 without changing
the existing gate or shared entry format. No corpus input changed.

| Scope | Evidence |
|---|---|
| Exact candidate | `d3c83ba37e9f9bac0c5cd8418bc1ca833ace27b2` |
| Independent focused review | 24 cache library tests, all 78 refinement checker controls, strict dependency gate, package manifest and exact resolver floor. An independent implementation reproduced the same signature for the existing v2 entry. The downstream consumer resolved 5.1.0 and refused a forced 5.0.0. Report SHA-256 `3dd0d659bb8964f8e49eb92bbbd4be27501d93365921fc8e3acf42a7076a1c33`. |
| Native Linux pre-push | x86-64 c7i.4xlarge in us-east-1, Rust 1.99.0. Workspace gate 1,594 passed. Solver suite 55 passed. Full local end-to-end and the Verus fast PR conformance subset passed. Archive SHA-256 `0b8260dab6d1b81e97a1cab06e2c1c43884e5e78817200e512ddcf6e3d3c1d73`. |
| Native Mac host gate | arm64 EC2 Mac in us-east-2, Rust 1.99.0. Clippy and 1,559 tests passed, 59 skipped. The checked `b041f457` uses identical Cargo manifests, lock, Rust sources and `ci/run.py`. The final candidate adds a Python refinement checker manifest digest that the host command does not invoke. Archive SHA-256 `dfa603bffff004d1fec7bc032ac68afa8e451253468ca2c2c4bcd7988d2a8817`. |
| Full local proofs, refinements and Verus conformance | Passed on the exact Linux candidate. All four fast arms matched 147 units each (3,451 functions). All four standard arms matched 159 units each (13,166 functions). Both tiers had zero unstable, different or infrastructure results. The original, all 18 standard mutants and both revert controls matched. Archive SHA-256 `82467e265262f50731b15f0a2816e0ec951765f73293aa0791b6974421fda2fb`. |

Earlier failed attempts are retained.

- `dee09528`, 2026-11-29, hosted Workspace refusal for RUSTSEC-2026-0620 after all tests passed. Raw job SHA-256 `c1ff34e8d609f2c804d8f9aa5563d25b2e1c713c066ceed7212ce80574ed163f`.
- `b041f457`, 2026-11-29, native Workspace checker controls detected the stale expected digest for the changed `sail-cache` manifest. The checker enforcement and controls are unchanged. Raw archive SHA-256 `72349ee384738ce7a62e995a1bc462c8016f42eff29e93968005cdf280ff5439`.
