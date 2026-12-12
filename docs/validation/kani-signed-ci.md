# Signed Kani CI receipt qualification

Status: open. The W8 gate is an unchanged pull-request rerun at least
20× faster on a fresh hosted GitHub runner, and that has not been
measured. The native fixed-layout transport passed on 2026-11-29 using a
trusted publication for the exact checkout on a separate reader boot.

This runner measures the signed transport directly, with one sample per
arm and a verifier stage already sealed on the reader. It does not cover
GitHub's cache service or a fresh runner's stage authentication.

The action restores the latest trusted publication of the pull request's
base branch (ADR 0190), so an ordinary pull-request rerun is eligible
whenever its closure matches that publication. `scripts/test-kani-cache-action.py`,
run by `ci/run.py gate`, checks the action helper's input validation,
protected-push gating, secret handling and the cache key and restore
prefixes in `action.yml`. These are local controls; the action has not
run on GitHub. The `cache-matched-key` output used by the restore step is
declared by the pinned `actions/cache/restore` revision `55cc8345`.


## Native result

Exact Sail `8828fd94de567906dfc3465fd7e68c481abc47e6` with the pinned
Sail Kani 0.68.0-2 and stock Kani 0.68.0 ran on separate c7i.2xlarge
hosts in us-east-2. Both prepared the authenticated stage and locked Cargo
inputs before timing. Reader receipt, kept-target and CBMC store state
were empty at entry. They used the same candidate binary and supervisor
bytes and the same canonical paths for this measured rerun.

| Gate | Result |
|---|---|
| Fresh fixed-layout reader | 5.44627808 s stock, 0.082329605 s signed, 66.15× against a 20× requirement |
| Exactness | Matching exit, nine harness dispositions and native checks, `receipt_shared` provenance and signer, original export and supervision digests |
| Tamper controls | Modified signature, manifest and capture blob each refused with SAIL6371 and completed live |
| Currentness controls | Changed source and project path each refused with SAIL6372 and completed live |
| Independent review | Approved exact source, 362 package tests and 30 fault-feature receipt tests, report SHA-256 `d0d8d825c48ab74a35e8ccecd1e6d4b2254225a167d4576b8c5ef5c67484cbc1` |

Writer archive SHA-256 `1da7a46f917a21c636540aa4622a0ff02df1ce3c1147dd3311fa449708d62ccb`.
Reader archive SHA-256 `550c5ad3912abc69dec68d0c7a50234b01af29758607eddac2e31609dfaff1e6`.
The native measurement covers an existing trusted publication on fixed
paths.

The standalone signed-CI branch at `230305eb` reused the measured
product code. Its native Linux pre-push on `c7i.8xlarge` in `us-east-2c`
passed 1,653 workspace tests, all 55 pinned-solver tests, every end-to-end
phase and fast Verus PR conformance. Archive SHA-256
`117a4da3773d4515b585075ba1a73c8ec6617730607a4f55c29636f6f739b27e`.

Earlier attempts retained on 2026-11-29.

- `758b7dd8`: reader runtime setup refused a non-private destination parent.
- `758b7dd8`: reader refused an inadmissible transferred public-key file
  mode. These two failures are retained in preliminary reader archive
  `4ad14d3afaddef6dd840485d168dd0f3dd0e890efb286b0cf3e47caff17acb32`.
- `758b7dd8`: after both transport corrections, a preliminary 72.99× result
  and five controls passed. The implementation still lacked the final
  solver-route admission fix. Its writer archive is
  `4d49d81b8bae8cf1e0164e8342d2829fb1031d00025688e484b49cc18e8e0606`.

## Reproduction

The gate in `scripts/qualify-kani-signed-ci.py` uses the pinned
`arrayvec-pilot` corpus checkout and the original stock Kani export
comparator used by [the batch benchmark](kani-bench-batch.md). Run on
separate native Linux x86-64 boots with identical canonical paths for the
Sail binary, its adjacent supervisor, the Sail cache, the prepared Cargo
home and the pinned project. The tool and source pins come from this
candidate and `corpus/kani-corpus.toml`. Each boot starts without a kept
target, local receipt or local CBMC store. Stock Kani always has a fresh
target.

Prepare the checkout at `CORPUS_CACHE/arrayvec-pilot` at its corpus commit,
independently fetch its locked dependencies into `CARGO_HOME` and install
the pinned runtimes. A verifier stage sealed on the same boot may be used.
If preparing it with a run over a separate throwaway package, discard that
package's target. The runner records whether the seal existed at entry.

Run the writer once with identical shared arguments on all boots.

```bash
shared=(--sail "$SAIL_BIN" --sail-cache "$SAIL_CACHE_DIR" \
        --corpus-cache "$CORPUS_CACHE" --cargo-home "$CARGO_HOME" \
        --host "$INSTANCE_TYPE $REGION")
python3 scripts/qualify-kani-signed-ci.py produce "${shared[@]}" --out "$WRITER_EVIDENCE"
```

Transfer only `receipt.bin`, `signer.pub` and `writer.json` from the writer.
Transfer the public key over the trusted control channel. On the reader,
keep it in a regular file owned by the account running Sail and run
`chmod 600 "$TRANSFER/signer.pub"` after copying. This also works when a
transfer tool does not preserve the writer's mode. Retain the raw writer
evidence independently. On the reader run the exact fixed-path CI
benchmark and confirm the signer and byte-exact original export and
supervision records.

```bash
python3 scripts/qualify-kani-signed-ci.py read "${shared[@]}" --out "$READER_EVIDENCE" \
    --bundle "$TRANSFER" --bench "$BENCH_BIN" --stock-runtime "$STOCK_KANI"
```

Start each refusal on a fresh layout and use a mode of `signature`,
`manifest`, `blob`, `source` or `path` with the same bundle.

```bash
python3 scripts/qualify-kani-signed-ci.py signature "${shared[@]}" \
    --bundle "$TRANSFER" --out "$REFUSAL_EVIDENCE"
```

Each refusal must give fresh per-harness provenance and finish live.
The fast arm must use signed provenance and strictly match the stock
batch exit, all outcomes and all native checks. The gate requires at least
20× fresh stock wall time divided by signed wall time. Record the
preparation, transfer, machine and tool pins separately. Timings start at
process launch after those preparations, and include Sail's normal stage
and closure checks. Keep raw logs and reports outside the repository.
