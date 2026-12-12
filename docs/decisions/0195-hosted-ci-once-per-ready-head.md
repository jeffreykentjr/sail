# 0195: Hosted CI once per merge-ready head

- **Status:** accepted
- **Date:** 2026-11-30

## Context

The project has no funding left and must stay inside GitHub's free tier. The
owner wants hosted CI to run once per merge-ready head, with no
`workflow_dispatch` fan-outs, and long or acceptance-style work on AWS native
hosts (ADR 0038, ADR 0191).

Measured on 2026-11-30 with read-only `gh api` calls:

- Billing. The repository has been public since 2026-10-28 and every job runs on
  a standard hosted runner (`ubuntu-latest`, `ubuntu-24.04`; one `macos-15`
  validation branch). November: 29,962 Linux minutes, 10 macOS minutes and
  3,190 GB-hours of storage, all discounted to $0. October, mostly private:
  $318 net. The current monetary exposure is zero while the repository stays
  public on standard runners. GHCR shows no billed Packages usage.
- Usage, 2026-10-31 to 2026-11-30: 474 workflow runs and about 30,100 job
  minutes. Pull requests took 19,875, pushes to `main` 9,731 and manual `ci`
  dispatches 461. The nine end-to-end phases took 16,710 (55%), then the
  workspace gate 3,265, conformance 2,303, solver tests 1,970 and the
  end-to-end build 1,843.
- 32 of the 153 pull requests opened in that window changed only `docs/`,
  `book/` or top-level Markdown, yet ran every job.
- Branch protection is strict, and every change is squash-merged, so the tree
  pushed to `main` is the tree the PR run already tested. The push run
  re-verified it; its only unique effect was saving the rust-cache entries
  PR runs restore. Those keys change with `Cargo.lock`, the toolchain and the
  CI image; rust-cache restores the newest entry with a matching prefix when
  the exact key is missing. 18 of 144 merges in the window changed
  `Cargo.lock` and one changed the image.
- Actions caches are at the 10 GB repository limit (17 entries), where GitHub
  evicts rather than bills.

## Decision

`.github/workflows/ci.yml`:

1. **Draft PRs run nothing.** Every job is skipped for a draft, including
   `CI completion`, so a draft push sends no failure notification (owner,
   2026-12-08). GitHub does not merge a draft. `ready_for_review` triggers the full run.
2. **Documentation-only PRs** (`ci/change-scope.py`: every changed path under
   `docs/`, `book/` or a top-level `*.md`) run the authorship check, image,
   workspace gate (which includes link checks and the benchmarks page), book
   and workflow lint. Solver tests, conformance, the end-to-end build and
   phases and the GitHub Action jobs are skipped. `End to end` and `CI
   completion` run and accept the skips only for this scope, and only when
   every skipped job was skipped (`ci/check-e2e.py`, `ci/check-completion.py`,
   tested by `ci/test-completion.py`). Any other path, including `skills/`,
   crate READMEs, workflows and an empty diff, is full scope. A scope that
   cannot be computed fails the authorship job and with it `CI completion`.
3. **Pushes to `main`** run only when `Cargo.lock`, `rust-toolchain.toml`,
   `.cargo/`, the corpus pins, `ci/Dockerfile`, `engine/verus/` or these
   workflows change, and then only the cache-saving jobs (image, workspace
   gate, solver tests, end-to-end build, conformance). The release-branch push
   trigger and `ci.yml`'s `workflow_dispatch` are removed.
4. **Concurrency** cancels superseded runs on every ref, `main` included.

The required check names, their contents and the full-scope behaviour are
unchanged. No check is weakened: what a documentation-only change skips cannot
read the files it changes, and the gate that does read them still runs.

Left as they are: the release workflows (`attest-release`, `publish-crates`)
need GitHub's OIDC and run once per release; `ci-cache-walkthrough` tests the
GitHub Action's caches, so it can only run on hosted runners, and it is
already triggered only by a push to its validation branch or by hand.

## Consequences

Estimated from the window above, before any change in how often agents push:
pushes to `main` drop from about 9,700 minutes to about 550 (25 qualifying
merges at the cache jobs' 22 minutes), manual dispatches from 461 to none,
and documentation-only PRs save about 50 minutes per run (about 3,300).
Together that is roughly 45% of hosted usage. Draft PRs remove the remaining
cost of iterating on hosted CI.

Agents must open PRs as drafts while iterating and mark them ready once the
local gate passes. A push to `main` that changes ordinary source no longer
re-runs CI; the strict up-to-date rule is what makes that safe, so relaxing
branch protection must restore the push run. If PR runs start rebuilding
dependencies for long, check that the rust-cache entries on `main` are still
being refreshed.
