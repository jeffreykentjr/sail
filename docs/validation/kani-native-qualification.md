# Native Kani release qualification

**Status: Linux x86-64 passes every correctness item; macOS arm64 passes
the fast tier and fault arm.** Sail gives the same verdicts as stock Kani 0.68.0 on
every qualified project. It is much faster whenever it can reuse earlier
work, and 1–5% slower on a first run with nothing to reuse (more on
projects that finish in a second or two). The backend remains experimental
and unadvertised.

## What Sail speeds up, and what it costs

Native Linux, `-j 8`. Each cell is the Sail median divided by the stock
median; below 1 is faster than stock.

| Project | stock (s) | cold | seed | warm unchanged | edit | miss |
|---|---:|---:|---:|---:|---:|---:|
| arrayvec | 6.37 | 1.04 | 1.06 | 0.02 (54×) | 0.41 (2.4×) | 1.06 |
| run-modes | 0.96 | 1.13 | 1.33 | 0.13 (7.9×) | — | — |
| lading_throttle | 19.46 | 1.01 | 1.02 | 0.19 (5.3×) | — | — |
| x86_64 | 34.16 | 0.99 | 0.97 | 0.06 (18×) | — | — |
| s2n-quic-core | 345.75 | — | 1.13 | 0.05 (19×) | 0.33 (3.0×), 60-commit history | 1.00 |
| Firecracker | 741.30 | — | 1.02 | 0.06 (18×) | — | — |

The s2n-quic-core edit history replays 60 real first-parent commits on a
kept target:

| Commits | stock median (s) | Sail median (s) | sum Sail / sum stock |
|---|---:|---:|---:|
| all 60 | 838.6 | 22.8 | 0.33 (3.0× faster) |
| 43 with store replay | 844.4 | 20.1 | 0.06 (17.1× faster) |
| 17 full misses | 831.8 | 844.0 | 1.05 |

The 17 full misses touched code every harness depends on, so nothing could
be replayed. Mean wall time over the history is 338.8 s against 1011.6 s.

- **Cold** is `--no-store --no-receipts` on a fresh target. **Seed** is the
  default first run on a fresh target and empty cache; it writes the store
  and receipts. **Warm unchanged** reruns the same request (for s2n-quic-core
  and Firecracker, the rerun right after each seed). **Edit** is a
  `sail-bench edit` comment edit (arrayvec) or the history above. **Miss** is
  a kept target with a fresh comment edit and an emptied CBMC store each
  round. A dash means the row was not measured.
- **Where it wins.** Receipts return an unchanged arrayvec or run-modes run in
  0.10 s at every worker count (7.9–167× faster). On the other projects only
  the CBMC result store applies, and warm runs are 16–19× faster (3.4–5.3× on
  lading_throttle, whose driver and compile dominate).
- **Cold overhead.** On projects of 6 s or more a cold run is 1–5% slower
  than stock (x86_64 j8 was 1% faster). run-modes, which takes 1–3.5 s, is
  13–20% slower: a fixed cost of 0.13–0.55 s. A seed run adds the store and
  receipt writes: 2–12% on the small projects, 16–33% on run-modes, 4–13% on
  s2n-quic-core and 2–8% on Firecracker.
- **Proc-macro limit.** lading_throttle, x86_64, s2n-quic-core and
  Firecracker build proc macros whose reads Sail cannot authenticate, so
  every run refuses a receipt (`not_stored`, `SAIL6361`). There all reuse
  comes from the store, and a warm run still runs the driver and compiler,
  which is why it costs 1.7–223 s rather than 0.1 s. Lifting this is planned
  for a later release ([known issue](../known-issues.md#experimental-kani)).

### Cold overhead after #859 and #860

The tables above were measured at `cd27d8593`. Two later changes cut the
fixed per-run cost. Each was measured against its own base and stock in
the same rounds on a quiet c7i.metal-24xl; overhead is against stock.

| Change | Row | before | after |
|---|---|---:|---:|
| #859: fixed cold-start cost (6 alternating rounds, means) | run-modes j1 | +17.4% | +14.4% |
| | arrayvec j1 | +3.8% | +3.2% |
| | arrayvec j8 | +5.6% | +3.8% |
| #860: seeded CBMC start (8 rotated rounds, medians) | run-modes j1 | +18.1% | +9.0% |
| | arrayvec j1 | +3.5% | +2.7% |
| | arrayvec j8 | +4.0% | +3.9% |

#859 saves about 105 ms per run (stage walk on threads, early delegation
probe, pidfd wake, no fsync of the ordering hint). #860 starts each CBMC
process from a seed already in its cgroup leaf, saving about 12 ms per CBMC
process (211 ms on run-modes j1). Verdicts matched stock in every sample.
#859 was folded into #860.

## Gates

| Gate | Result |
|---|---|
| Warm unchanged ≤ 1 s | **Pass where receipts apply**: arrayvec 0.102 s and run-modes 0.101 s at j1, j4 and j8. Not met on the four proc-macro projects |
| Miss overhead ≤ 5% (receipts on against `--no-receipts`, store emptied in both) | **Pass**: +1.10% arrayvec j8, −0.04% s2n-quic-core j8 |
| Miss against stock | arrayvec j8 5.7% slower; s2n-quic-core j8 0.2% faster |
| Per-check equality with stock | **Pass** on every correctness item below |

## Correctness

| Item | Head | Result |
|---|---|---|
| Fast tier conformance, 3 rounds, j8 | `cd27d8593`; `52b073ec5` | 234/234 Same; again 234/234 with the seeded start on and with `SAIL_KANI_SPAWNER=0` |
| Fault arm, 1536M and 2048M | `cd27d8593`; `52b073ec5` | 7/7 and 7/7; 7/7 in both spawner modes, every real cbmc in a seed leaf |
| Limitations corpus | `cd27d8593` | 12/12 Same |
| Live harness timeout (`--harness-timeout 3s` hog) | `cd27d8593` | 6/6 Same; Timeout no-claim ×3 in both arms |
| No-g++ host (run-modes `solver_minisat`) | `cd27d8593` | 18/18 equal to stock, 0 leftover processes |
| Delegated-cgroup supervision tests | `cd27d8593`; `52b073ec5` | `kani_supervise` 20/20 and `sail-kani` 46/46, none skipped; then 24/24, and 25/25 with fault injection |
| Real `sail verify`, run-modes | `cd27d8593` | expected 12/4/1/1; 0 leftovers over 76 records |
| `ci/local.py gate` / `solver` / `e2e` | `cd27d8593`; `52b073ec5` | 1717 passed / 56/56 / all phases plus extra; then 1731 / 56/56 / all phases plus extra |
| MCP agent loop, 3 rounds | `cd27d8593` | 18/18 steps with and without g++. Median ms with g++: cold 444, unchanged 63, edit 384, revert 63 |
| Two-crate harness identity | `e0d1f5952` | `SAIL6314` naming both crates; 4 verdicts equal to stock |
| Manifest unwind | `cd27d8593` | verdicts equal stock; an edited manifest runs fresh, a reverted one replays with the matching bound |
| Standard: s2n-codec, s2n-quic-core, s2n-quic-platform (3 rounds, 2 stock runs) | `b39719bac` | 198 + 120 + 18 = 336 Same; no unwitnessed fields |
| Standard: Firecracker (3 rounds, 2 stock runs, j4) | `b39719bac` | 41 harnesses, 123/123 Same, 346,980 checks |
| s2n-quic-core 60-commit history replay (j8, store and receipts) | `b39719bac` | 60/60 commits, 2,400 harnesses, 1,729,321 checks equal to stock; 1,705 CBMC results replayed; 0 refused |
| Post-replay receipt probe (unchanged, harness-less member edit, restore) | `b39719bac` | 40 `bounded_success` each; store replayed 40; receipt `not_stored` (`SAIL6361`), so no stale receipt can replay |

**Why the older heads stand.** `b39719bac` to `cd27d8593` changes no
receipt or store source (`crates/sail-kani/src/receipts*` and
`supervise/store.rs`); it adds the orphan reap, harness identity, unwind
derivation and timeout label, which the `cd27d8593` rows re-exercise.
`e0d1f5952` changes only the single-harness name-collision path. From
`cd27d8593` to the final head, receipts gain only a threaded prefetch of the
supervisor digest (#859; the same bytes are hashed) and the store accepts
the macOS containment constant; key bytes are unchanged and pinned by
fixtures. #860's `52b073ec5` is the seeded start; its head adds a changelog
edit, a conformance environment pass-through and docs.

The replay's stock arm reuses the archived S4 stock arm (`direct.tar.gz`,
sha256 `fe100e74…d478b`): same Kani pin, the same 61 frozen lockfiles and
the same workspace path.

## Environment

Runtime `sail-kani-0.68.0-2`; oracle stock Kani 0.68.0 with CBMC 6.11.0.
Native Ubuntu 24.04 x86-64 on EC2 with `CARGO_INCREMENTAL` and
`CARGO_TARGET_DIR` unset in both arms. Performance ran on quiet
c7i.metal-24xl hosts (us-east-2, us-west-2) with SMT and turbo off, 2.4 GHz
fixed, jobs pinned to CPUs 0–15 and memory node 0; all 270 cold, seed and
warm samples had zero steal. Every build was byte-identical across hosts
(`sail` `313a4324…`). Each row has 3 rounds with arm order rotated; 233
paired parity lines passed and none mismatched.

Ratios to stock at each worker count:

| Project | Workers | stock (s) | cold | seed | warm unchanged |
|---|---:|---:|---:|---:|---:|
| arrayvec | 1 / 4 / 8 | 17.96 / 6.61 / 6.37 | 1.03 / 1.05 / 1.04 | 1.04 / 1.12 / 1.06 | 0.01 / 0.02 / 0.02 |
| run-modes | 1 / 4 / 8 | 3.50 / 1.26 / 0.96 | 1.16 / 1.20 / 1.13 | 1.16 / 1.22 / 1.33 | 0.03 / 0.10 / 0.13 |
| lading_throttle | 1 / 4 / 8 | 41.65 / 19.67 / 19.46 | 1.02 / 1.02 / 1.01 | 1.02 / 1.03 / 1.02 | 0.30 / 0.27 / 0.19 |
| x86_64 | 1 / 4 / 8 | 167.65 / 48.37 / 34.16 | 1.01 / 1.05 / 0.99 | 1.01 / 1.04 / 0.97 | 0.06 / 0.06 / 0.06 |
| s2n-quic-core | 1 / 4 / 8 | 1377.48 / 488.52 / 345.75 | — | 1.04 / 1.06 / 1.13 | 0.06 / 0.05 / 0.05 |
| Firecracker | 1 / 4 / 8 | 3558.10 / 1271.99 / 741.30 | — | 1.05 / 1.08 / 1.02 | 0.06 / 0.05 / 0.06 |

## macOS arm64

The macOS supervision of [ADR 0196](../decisions/0196-macos-kani-supervision.md)
passes its tests on an EC2 Mac (`mac-m4.metal`, us-east-2). The pinned
`sail-kani-0.68.0-4` bundle installs and authenticates. At `-j 8`, 3 rounds,
the fast tier is Same on all four projects: arrayvec 27, run-modes 54,
lading_throttle 51 and x86_64 102. The fault arm passes its six macOS cases
(the memory-cap case needs `systemd-run`).

Wall seconds at `-j 8`, one `-4` pair per row, with the ratio to stock:

| Project | Arm | stock | Sail | Sail / stock |
|---|---|---:|---:|---:|
| arrayvec | cold | 4.01 | 3.87 | 0.97 |
| arrayvec | seed | 4.08 | 3.89 | 0.95 |
| arrayvec | warm unchanged | 3.62 | 0.06 | 0.02 |
| run-modes | cold | 0.92 | 1.24 | 1.35 |
| run-modes | seed | 0.88 | 1.32 | 1.50 |
| run-modes | warm unchanged | 0.83 | 0.08 | 0.10 |

The three-pair medians on the `-3` bundle, built from the same fork source,
agree: arrayvec cold 0.95 and warm 0.02, run-modes cold 1.17 and seed 1.33.
The s2n-quic-core replay, the two-crate workspace, determinism and an
Xcode-only install remain open on macOS. See the [macOS record](kani-macos.md).

## Raw evidence (outside the repository)

| Archive | SHA-256 |
|---|---|
| fast tier, fault arms, limitations, hog, no-g++ repro (`cd27d8593`) | `21ada1daa97023736c59166af7fd9b988637e3771d3fc163c2c2cc81abccd923` |
| gate and solver logs (`cd27d8593`) | `0da36a1accf6673ef14991cd145c4b649e88bbaf16f926291a1e2b593fd75331` |
| e2e logs (`cd27d8593`) | `993539756a849b26c102ca5ee6e12916dc6bd60acb93ce9ab18e7138cb41e340` |
| MCP loop, identity, manifest unwind (`cd27d8593`) | `ef3dd85d20e6cafbdc0590d6b2da9b4d064d8f16f84a745a50dd5cf915895337` |
| `SAIL6314` recheck (`e0d1f5952`) | `7fca0f0612e59352b38857e4a6609c50ccf15907fd9524efc23221acb052952a` |
| s2n standard corpus | `b358b21f6bd8a235d4a0b8dd9d78ccccefb23b4004cab48b73b70c9aa3df6b0d` |
| Firecracker standard corpus | `11d0052820093945f52e6da92f1ad4f0fa78692c5c138e062b0e644e9152d6f6` |
| history replay, Sail arm and receipt probe | `4f84e5955f09bee644bbb3512bbd620a7164ad1c5668b6b84b9c38ad9ffd9d13` |
| history replay judgement | `150bb4e5f4616c3647d6997f73bfc781add08df25deedf144a0275f3a722cf98` |
| performance scripts, times, parity and quiet-host logs (`cd27d8593`) | `673612e922401857aecfa1c3263bcd31951ebb33bf227cc258dcbe0c1c84049f` |
| #860 seeded-start cold rounds | `bbc27a3ca206f68920b03469fdf1d58394b405cba256841257b3b3b18e360a32` |

## Earlier and failed attempts

- `92e0f2f87`, 2026-11-29: W10 warm matrix, 18/18 rows Sail ≤ stock; superseded by the `cd27d8593` rows (report `8246c097…`).
- `92e0f2f87`, 2026-11-29: standard corpus 459 Same, 28 fault controls; superseded by `b39719bac` (archive `43227a2d…`).
- `92e0f2f87`, 2026-11-29: Firecracker j1 warm seed stopped by the shared-deadline watchdog; rerun with its own deadline (archive `0d9a12b8…`).
- 2026-11-29: first macOS S9 preflight stopped before connecting (duplicate instance ID fields); zero pairs.
- `b39719bac`, 2026-11-30: no-g++ host refused every harness (`SAIL6340`, exited orphan counted as a leftover); fixed in `cd27d8593`.
- `b39719bac`, 2026-11-30: harness-timeout hog gave 3 Different (Crash instead of Timeout); fixed in `cd27d8593`.
- `cd27d8593`, 2026-11-30: `--workspace --harness` of a shared name gave `SAIL6340` instead of `SAIL6314`; fixed in `e0d1f5952`.
- `cd27d8593`, 2026-11-30: first small-row warm pass exited 2 with `SAIL6321` on all 24 runs (the bench harness shared one stock stage between Sail caches); rerun with a per-arm cache.
- 2026-11-30: lost coordinator after a local crash; the remote lanes completed and were collected.
