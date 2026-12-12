# Agent skill validation

Status: local package/task checks and all six required PR checks passed;
canonical package merged in PR #640 at `ec052397`.
Date: 1 November 2026.

## Scope

The canonical `sail-verification` package, its documentation and a lightweight
package-relative-link check are new. No verifier, solver, cache or result
semantics change. This is documentation/diagnostic tooling under ADR 0087;
standard/deep corpus runs and new performance measurements are not required.

## Package and cold readings

The package validates with the skill frontmatter validator and is discovered
and copied by `skills` CLI 1.7.4 into clean local and public-GitHub temporary
projects. Every remotely installed package file matched source. Its references
and MIT license travel inside the package. Package snapshot SHA-256:
`6058172373ce53cebe4bf9acc4e75c8fb90c94b5cb466cf0016b356e51b5e5a8`.

Independent fresh Bedrock technical and devrel readings assessed commands,
release capabilities, currentness, solver products and first-use instructions.
The completed technical reading found no contradictions. Accepted findings
clarified service overrides, Verus-only currentness and capability-based
standalone selection. Suggestions to add repeated maturity warnings or treat
skill version 1.0.0 as the Sail binary version were rejected. Skill and runtime
versions are separate. One truncated technical call was excluded; its completed
replacement supplies the technical reading. Raw requests, responses and
accepted/rejected dispositions stay outside the repository.

A separate metadata-only activation probe selected four relevant Verus/SMT
tasks and declined four unrelated tasks. This checks a few activation decisions,
not triggering behavior across clients.

Tessl CLI 0.119.0 also installed the published `jeffreykent/sail-verification`
plugin 1.0.2 into a clean temporary project. Skill and both references matched
source byte for byte. The canonical license text also matched, under
`LICENSE.md`: Tessl omits the extensionless filename. The registry wrapper adds
metadata and this license alias, with no separate skill instructions.

## Bounded task comparison

Eight fresh response-generation calls compared the prior website skill with
the new package on four prompts. The model generated artifacts and commands;
it did not execute tools. Relevant artifacts were then run against actual Sail
on a native Linux c7i.4xlarge host in us-east-1. Runtime source: a939b802;
workspace version 0.1.0, pinned fork 0ad405eb and Z3 4.16.0. The CI image's
validated prebuilt engine was explicitly selected for the source-build tests.

| Task | Prior website skill | New package |
| --- | --- | --- |
| Fix a Verus implementation while preserving its contract | Corrected function verified, complete requested target, Current | Same result |
| Interpret old, selected-function and Current-but-failed results | Refused to claim the whole target verified | Same, with explicit scope/verdict/currentness separation |
| Produce one model query and one named unsat-core query | Returned a wrapper explicitly described as a placeholder; actual Sail rejected it with SAIL6101/exit 2 | Actual Sail returned sat/model and unsat/core, exit 0; both second-call cache_hit values were true |
| Existing standalone file on a main build reporting 0.1.0 | Incorrectly required creating a Cargo project | Inspected help and selected direct file verification; actual call passed Current/complete |

This is a small qualitative comparison, not an agent success-rate or speed
benchmark. The raw SMT schema improvement and standalone distinction are
observed in these examples only. Native output manifest SHA-256:
`7b8df6404f3e9ace95dbbde1f94ccf345e294976be62ef6a8d293f7248f20ef3`.

## Gates

Two native `ci/local.py gate` runs passed during preparation. The final run
included the package-relative-link regression test, fmt, strict Clippy, 1,303
nextest tests, doctests, rustdoc, layering, dependency policy and generated
benchmark-page freshness. The documented commands and model-generated artifacts
were exercised separately as described above. No new network/model/browser
integration tests enter CI. All six required checks passed on PR #640, including
solver tests, ten end-to-end phases and fast conformance. Distribution-status
updates reuse this identical-code native gate evidence; no runtime or checker
source changed in the status update.

## Failed or incomplete attempts

- a939b802, 1 November: one final technical model call reached its token limit;
  excluded from completed-review evidence and replaced by a fresh bounded call.
- a939b802, 1 November: a source-build setup probe lacked SAIL_VERUS_BUILD and
  correctly reported its engine missing; subsequent actual task runs explicitly
  selected the CI image's validated engine and passed.

## Post-release distribution refresh

On 4 November 2026, the already-merged consumer package at
`d8e6c3407d8194a6c39f25353364fe0eba52ea7e` was exported unchanged for the
published Sail 0.2.0 workflows. Skill metadata stays at `1.0.0`; registry
wrapper versions are independent. No skill instructions, runtime or validation
checks changed in this distribution update.

| Installation source | Version / client | Result |
| --- | --- | --- |
| Public GitHub | `skills` 1.7.4 | Clean project install; all four files match canonical bytes |
| ClawHub | Skill 1.0.0 / CLI 0.25.0 | Owner-authorized upload became public; ordinary and anonymous owner-scoped installs passed, without bypassing scans; all four files match |
| Tessl | Wrapper 1.0.3 / CLI 0.119.0 | Publication moderation passed; clean strict install matches instructions, both references and license text under `LICENSE.md` |
| Agent Skill Hub | Snapshot 2026.11.04 / `skhub` 0.14.1 | Source commit, manifest blob hashes and sizes match; clean snapshot install retains all four files |
| LobeHub | Registry 1.0.1 / official SDK 0.46.1 | Anonymous public import became available; downloaded ZIP contains exactly the four canonical files, all byte-identical; installing CLI not tested |

The public Skillstore refresh was accepted and entered review (service-created
PR #4080). The live
skills.rest form reported successful submission, with indexing within 24 hours.
Neither acknowledgement establishes publication of the refreshed files.
SkillRouter owner pairing completed, and the service accepted `Chelis-Lang/sail`
with state `queued`; publication awaits its next crawl. LobeHub's public SDK
import succeeded without credentials. Its owner-login route required a separate
GitHub connection, which the owner rejected; that attempt was stopped and GitHub
remains disconnected. No request was sent through the Turnstile-gated web form.
Skill.Fish reports an existing queue entry and returns 403 on search. Current
Agent Skills CLI marketplace search still exposes the canonical skill path;
skills.sh owner-filtered search returns no result. Account and eligibility
blockers for the other checked channels are in
[the distribution record](../agent-skill-distribution.md).

These are real registry/install checks on the local Linux workstation, not
native performance measurements or a new runtime qualification. The unchanged
Rust/checker source reuses the completed native release gate documented in
[stable-candidate validation](stable-candidate.md); Markdown links and the
existing skill-link regression are checked locally for this update. The
original cold readings and realistic task comparison above retain their stated
scope. Installation fidelity does not measure adoption or agent task success.

Raw registry replies, form outcomes, source manifest and installed-file hashes
remain outside the repository. Installed-file manifest SHA-256:
`c695d8299ee935b630194a5ae4b27be476b14fa9c6f4452df11d0b62f5e7ef12`.
Evidence-index SHA-256:
`15ff865eaa72b50c583c180a37ede391ae929a2bc5edca65996fae79dfb9e41a`.

Bounded failed checks at `d8e6c340`, 4 November: the first Skillstore refresh
used the wrong URL field and returned 400, corrected before the accepted
submission; Skill.Fish search returned 403; anonymous SkillHub.club upload
returned 401 and created no skill. These failures are not publication evidence.
