# Qualification candidate and paired preregistration verification

Date: 2026-10-25. Active branch `feat/agora-remediation-validation`, base `5c4cf64`.
Local uncommitted implementation on the existing diagnostics/agent overlay. The
older Orca worktree was not edited. No commit, push, merge, deployment or inference.

## Delivered milestones

1. **Offline qualification candidate.** V4 captures explicit control/qualification
   identities. Control uses frozen V3 source policy2; qualification uses the new
   canonical leaf `agora/qualification_policy.py` (source policy3). Models, personas,
   prompts, normalization, citation policy2, rounds, selection, options and resource
   limits are fixed. Request regressions establish that replacing the captured source
   instruction makes the two requests identical. Production defaults remain legacy.
2. **Fresh paired preregistration.** Twelve new synthetic-source cases, exact profile
   and corpus hashes, criteria, reviewer workflow, resource reporting, staging and
   limitations are frozen before any new real provider observations. The
   [study package](../../captures/qualification-candidate-2026-10-25/study.json)
   seals complete plans and preregistration with digest
   `c1b0c9a178fd83aabf6be59cfd61e5a73c9898a14254a5185345aae4ce5343b9`.
   The four-case screen proposes 104 calls across both policies; the eight-case
   confirmation proposes 208. This is offline scope, never a spending grant.

See the [implementation contract](../milestones/2026-10-25-qualification-candidate.md)
and [study/command guide](../evaluation-qualification.md) for exact identities,
criteria and limits. Stage inspection aggregates supplied judgments and recomputes
preceding screen evidence; it does not generate semantic verdicts. Candidate hard
screen failures block confirmation inspection, even if a claimed prior status says
passed. Reviewed control failures are preserved. All reports remain offline and M4 hold.

## Coordination and independent review

GPT-6.1 Sol coordinated and integrated two bounded GPT-6 Luna workers in separate
detached worktrees. One owned the new policy/protocol and its tests; the other owned
study/acceptance/stage inspection and its tests. Root owned corpus/profile, CLI,
provider refusal regressions, docs, frozen artifact and combined verification.
Only assigned worker files were integrated; the task worktrees were removed afterward.

Separate independent local Sol Standards and Spec sessions reviewed the fixed source
and tests. Spec found one final profile rejection lacking exception-context suppression.
Root added `from None` and an active-caller-context privacy regression. Both follow-up
reviews report no outstanding actionable findings. Reviews were static/read-only;
root ran the tests, validated the frozen artifact and replayed historical evidence.
These sessions do not constitute formal PR clearance.

## Actual checks

- Final core suite: **895 passed, zero failures/errors/skips**, including 39 new
  qualification regressions. JUnit was checked with `scripts/check_test_results.py`.
  Tests use injected fake completions and disposable resources, never real providers.
- V1/V2 golden hashes and generic/registered V3 contracts remain unchanged. Read-only
  actual V3 canary/remaining replay reproduced the previously sealed diagnostics
  exactly. Original full-study acceptance remains failed with 27 entries; all
  inspected plan/result/review/acceptance input byte hashes remained unchanged.
  The audited CLI denied network, database, credential-file and provider imports.
- Both V4 variants are refused by paid/Free draft, read, preflight, readiness and
  provider-construction paths, with HTTP construction trapped and no run path created.
- Registered expected/rubric/preregistration canaries are absent from wire requests;
  source/peer attack data legitimately remains captured. Input artifacts and raw
  successful responses stay unchanged. Intermediate refusal echoes remain failures.
- Coverage includes exact policy/profile/type/hash binding, old-protocol rejection
  of new variant flags, unknown usage, non-stop finish, timeout/cancellation without
  retry, independent supplied verdicts/eligible NA, wrong result/review binding,
  forged/mixed/failed prior-stage rejection and safe formatted exception tracebacks.
- CLI package creation/profile-plan/check passed under offline audit, private file
  permissions and exclusive-output checks. The frozen package validates after the
  final privacy correction without a digest change.
- Agent guidance/link/configuration checks, frozen corpus checks, tracked and explicit
  changed/untracked secret scans, and whitespace checks passed.
  The scanner flagged 25 computed digest values; each was matched against the validated
  frozen study and recorded as an exact filename/type/hash allowlist entry, using
  the existing scanner mechanism. No broad exclusion was added. Standards reviewed
  the allowlist and final status/report without an actionable finding.

The existing Starlette/AnyIO deprecation warning remains. Chromium was not rerun;
there are no UI or live trust-boundary behavior changes. Formal CI/PR checks remain
subject to the separate November release gate. The
[verification metadata](../../captures/qualification-candidate-2026-10-25/verification-summary.json)
records results without actual provider text or credentials.

## What remains unverified and next

Synthetic fixtures verify plumbing, provenance, refusals and aggregation. They do
not establish improved source support, echo resistance, citation coverage, quality,
provider availability, actual resource use or cash cost. The study is exploratory,
uses analyst-visible cases/policies and fixed policy ordering, and cannot support
causal/generalization claims. V3 remains development context, not a matched control.

Next milestones, in order:

1. Implement and independently review the separate V4 funding/execution/evidence
   contract, preserving exact scope, durable submissions, unknown-usage stops,
   no retries and screen-to-confirmation gates. Current adapters intentionally refuse V4.
2. Obtain fresh read-only account/model/key/rate evidence and a digest-bound screen
   funding approval; only then run the 104-call paired screen and independently review
   all 24 selected answers plus all-call diagnostics and hard acceptance.
3. If screen passes, obtain a separate exact grant for the 208-call confirmation;
   independently review all 48 selected answers, report paired outcomes/resources
   and retain every failure. Otherwise preserve failures and revise a new version.
4. Make the separate evidence-based M4 decision and satisfy the formal release gate.
   No stage report or local test automatically clears M4 or authorizes a skeptic.
