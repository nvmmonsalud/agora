# Answer workspace — 2026-10-24

Base: main `a26fa1e`; branch `feat/agora-answer-workspace`. This UI slice is
independent of the open evaluation-budget PR #10.

## Delivered

- Neutral light surfaces, readable system typography, persistent input labels,
  responsive controls, and shared navigation across the workspace and history,
  statistics, record, and retention pages.
- One **Run analysis** action; optional run modes are checkboxes. Accepted runs
  collapse source/settings disclosures without clearing their values. Inline
  validation and request failures preserve inputs and explain recovery.
- Council answer, source passages, mechanical citation checks, and disagreement
  precede member and process details. Unavailable Arbiter output never promotes
  another member's response. Earlier answers retain their matching references
  when round two is skipped.
- Foreground **Stop run** requests disconnect cancellation and states that the
  durable outcome is unconfirmed. Background **Stop watching** leaves the job
  running, including after reopening a queued/running session.
- Actual participant rosters, visible keyboard help, working member/voting
  shortcuts, and a focusable **Read council answer** destination.

## Verification

Final correction `3ae3db9`: **558 offline core tests** and **25 actual Chromium
journeys** passed with zero skips. Node syntax, Python compilation, diff checks,
the tracked-source secret scan, and the eight-case offline corpus check passed.
The corpus check submitted zero model calls and did not evaluate model quality.
The test environment reports one existing Starlette/AnyIO deprecation warning.
A concurrent duplicate core run hit the existing scheduler test's tight timing;
the final acceptance run passed all tests without backend or scheduler-test edits.
The first push-triggered CI browser run caught a test navigation race: an immediate
visibility check ran before the record heading was ready. An explicit wait for
the exact heading fixes the test without changing application behavior; the
focused Chromium journey passed again after that correction.

Fake providers and disposable loopback databases only. No live model calls,
Telegram messages, live database writes, merges, or deployments. AGENTS.md,
backend contracts, Markdown sanitization, and enforced CSP are unchanged.

Browser journeys cover sourced completion/replay, unavailable/partial output,
deadline citations, skipped rounds, foreground/background stopping, option
configuration without execution, error recovery, keyboard access, responsive
375/768/1440 layouts, and CSS 200% zoom. New answer journeys reject external
requests, page errors, and CSP violations; existing security journeys also verify
that malicious fixtures trigger the intended browser restrictions.

Screenshots: [desktop initial](../../preview/answer-workspace/initial-1440.png),
[desktop completed](../../preview/answer-workspace/completed-1440.png),
[mobile initial](../../preview/answer-workspace/initial-375.png), and
[mobile completed](../../preview/answer-workspace/completed-375.png).

Test reports are saved under `captures/answer-workspace-2026-10-24/`.

## Review

GPT-6.1 Sol orchestrated two GPT-6 Luna implementation workers. Separate
GPT-6.1 Sol Standards and Spec reviewers inspect the fixed-base implementation
diff from main `a26fa1e` to implementation `5a50738`.

### Standards

The answer summary conflated a partial session with a partial Arbiter answer,
discarding the selected response's exact outcome. Live and saved summaries also
duplicated that decision. The correction uses a shared answer/outcome projection.

### Spec

- Unsourced foreground terminal events omit citation projections; selecting the
  answer solely from that optional field incorrectly labeled ordinary answers
  unavailable. Track actual Arbiter rounds independently and reconcile supplied
  terminal projections when present.
- Exhausted background polling and saved-result loading failures need persistent
  inline feedback and an explicit unavailable result state.
- Evidence navigation must use the same tab, consistently with other page links.

The correction is pinned at `3ae3db9`. New regressions cover ordinary unsourced
completion, a partial run with a completed Arbiter answer, retained unsourced
round-one output after skipped voting/round two, and unavailable saved results.
Independent follow-up reviewers inspected `5a50738...3ae3db9` and the backend
event shapes, and each ran the four focused VM regressions. Standards confirmed
its one finding resolved; Spec confirmed all three resolved. Remaining actionable
findings: **Standards 0; Spec 0**. No implementation edits followed that review.

## Limits

This is an expert design and automated browser acceptance pass, not a user study
or a full assistive-technology audit. Citation resolution checks passage identity,
not claim support or truth. Live provider quality and the separately gated
evaluation budget remain outside this UI slice.
