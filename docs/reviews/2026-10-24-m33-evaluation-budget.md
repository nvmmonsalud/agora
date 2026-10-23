# M3.3 budget/preflight implementation review

Dependency base: `3722026e85362cc5f9e1bf17eb2a9ae404c05aa2`, the merge of #9
into `feat/agora-source-citations`. At implementation start `main` was `a26fa1e`
and did not contain #9. The new PR targets `main` and carries that reviewed
foundation plus this slice; no merge or deployment is performed here.

Spec: [Budgeted provider adapter](../milestones/2026-10-24-evaluation-budget.md).

## Delivered

- Offline `budget`/`preflight` CLI, strict typed digest-bound manifests, blocked
  account/credit/model/counter/reasoning/expiry gates, zero implicit key/account
  access. Draft proposes at most $1 existing usage credits and zero purchases.
- Exact planned-to-wire model mapping, integer nano-USD reservations before
  serialized non-streaming HTTP, uncached-rate usage reconciliation, unknown
  billing held as reservations and an explicit allowance-overrun state.
- Exclusive private approved run directory; fsynced call journal before provider
  submission, outcome journal before releasing reservation, auth/error redaction,
  no retries or redirects and environment proxies disabled.
- Explicit trusted Python API requiring the exact approved ready budget digest,
  model-specific input counters and an explicit key. No live CLI or production
  counters are delivered; confirmation references are operator attestations,
  not independent proofs or signatures.
- Ordered scoped results/budgets: canary 13 calls plus disjoint remaining scope
  91 calls, separately approved. No replay/resume/continuation automation.
- Harness refusal events correctly count zero submissions. Wire evidence,
  budget summaries and unscored semantic review templates remain available.

## Validation

- Core regression suite: **638 passed**, zero skips, including 47 budget tests.
- Chromium: **16 passed**, zero skips, fake local providers only.
- Focused budget/harness/foundation suite: **93 passed**.
- Eight-case corpus checker passed, with zero model runs/quality evaluation.
- Tracked secret scan, compile and diff checks passed. AGENTS.md unchanged.
- Offline CLI generated a one-case canary draft and preflight: **blocked**, zero
  model calls/account access. Public prices/tags were read for the draft snapshot;
  no account/authenticated endpoints or inference probes were used.
- No live inference, Telegram sends, purchases, subscription changes, live DB
  writes, migrations, merges or deployments.

Commands: `python -m pytest --ignore=tests/browser`, `python -m pytest tests/browser`,
`python -m scripts.check_evaluation`, `python -m scripts.evaluate budget/preflight`.
Compact evidence: [acceptance.json](../../captures/m33-budget-2026-10-24/acceptance.json).
Remote CI is verified separately at publication.

## Standards

Independent review found no actionable documented-standard violations or material
heuristic findings. Reviewed digest approvals, exclusive paths, serialization,
durable reservations/reconciliation, credential redaction and provider exception
handling. Independently ran 88 budget/harness tests successfully.

## Spec

Independent review found no missing/incorrect requirements or scope creep.
Reviewed blocked account gates, exact counter identities, scope binding,
reservation timing, uncertain billing, wire evidence and pre-submission counts.
Independently ran all 93 focused tests successfully with fake HTTP/counters.

Remaining findings: Standards **0**; Spec **0**.

## Remaining gates

No verified production tokenizer/counter or private account confirmation exists.
The public compatibility docs list `max_tokens` but do not establish that it
limits all billable reasoning for these models; execution requires evidence for
that contract. Preflight cannot prove the truth of operator attestations.

Confirm account pricing/credits and current model/rate access, validate actual
chat-template token accounting and reasoning billing, then approve an exact
canary budget digest. A provider violating the verified contracts can exceed the
application allowance; there is no unconditional provider-side spending cap.
The 100,000-token retrospective experiment stop can also end the scope early.
After the canary, inspect its evidence before approving the remaining cases and
conducting independent semantic review. No model-quality claim is established.
