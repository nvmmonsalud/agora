# Energy M&A study: later real-execution scope

Status: **scope proposal only.** No adapter, transport, credential path, execution
manifest, grant or approval exists, and nothing here authorizes a provider call. The
offline package it follows is recorded in the
[verification record](../reviews/2026-10-28-energy-ma-offline-study.md) and documented in the
[API guide](../evaluation-energy-ma-offline.md); its modules refuse real declarations on
purpose, and generated fake evidence is not real evidence.

## Why this document exists

The offline study is complete: registration, citation-fair requests, supplied-review
validation, descriptive reporting and a fake-only durable runner. What it cannot do is
say anything about a real model, because it never touches one. Turning it into real
evidence requires a different kind of work — transport, provenance, funding and
authority — and that work has to be scoped before it is written, not discovered inside
a runner that already holds a key.

Two of the five work packages below are prerequisite engineering. Two are records that
must exist before dispatch. The last one is a gate that only a qualifying real screen
can open. Nothing in the list can be skipped by a green synthetic run.

## Fixed design ceilings, carried forward

These numbers come from the frozen plan and the [proposal](2026-10-28-energy-ma-benefit-study-proposal.md).
They are **design ceilings**, not spending approval, and they do not become a budget
until an owner accepts funding terms and a manifest binds them to a digest.

| Quantity | Screen | Confirmation |
| --- | --- | --- |
| Packets | 6 | 6 |
| Submissions per stage | 42 | 42 |
| Requested output tokens per stage | 147,456 | 147,456 |
| Selected answers per stage | 12 | 12 |
| Per-call deadline | 120 s | 120 s |
| Stage window | 5,400 s | 5,400 s |
| Recorded-token stop | 500,000, retrospective | 500,000, retrospective |

Single-arm calls carry a 12,288-token ceiling; council calls carry six 2,048-token
ceilings per packet. Requested allowances are not verified reasoning-token, input-token
or cash caps. Arm order is counterbalanced and fixed in the registered plan.

## W1 — Real provenance and evidence namespace

Deliverable: a separate real-evidence namespace that cannot be produced by the
synthetic modules and cannot be relabelled into existence.

- Freeze the exact endpoint, the logical-to-wire model mapping, the response and
  auxiliary capture contract, and the accounting fields **after** a fresh
  compatibility check. The draft values in `evaluation_budget.py` — endpoint
  `https://ollama.com/v1`, the 2026-10-24 price/model snapshot — are draft evidence
  for planning, never verified account facts. Copying them forward unverified is the
  defect this package exists to prevent.
- Real declarations must be refused by every existing synthetic validator, including
  the executor, the inspector and the review path. Each refusal needs its own test;
  one flag checked in one module is not a namespace.
- The real path needs its own journal schema, because the fake one binds timing and
  usage fields the transport has not yet produced.

Acceptance: a test that relabels fake captures as real is refused; a test that the
real path refuses a plan whose registration digest is not the frozen one; a test that
the synthetic runner still refuses a real plan after the new modules exist.

## W2 — Guarded transport, grants and journals

Deliverable: a send path that is expensive to misuse by construction.

- Durable single-use grants, one per stage, bound to the exact manifest digest, plan,
  stage, funding mode and expiry. A consumed grant never recurs; a re-run needs a new
  one.
- Recheck expiry **immediately before send, after journal persistence** — the
  historical failure mode here was a clock-domain inconsistency that refused a whole
  stage, so the ordering is part of the contract rather than an implementation detail.
- Persist the submission intent durably before the call and the raw outcome before
  parsing or any next dispatch, as the fake runner already does. Unknown usage,
  partial outcomes, cancellation, timeout and disk failure keep distinct states.
- No retry, repair, fallback, judge or automatic continuation. A transport that raised
  is never retried, and a stopped stage produces no further dispatch.

Acceptance: fault-injected tests for expiry-after-persist, disk failure at intent and
at outcome, cancellation during a secondary clock error, and a duplicate-submission
attempt against a consumed grant. Each must refuse or stop without a second paid call.

## W3 — Funding accounting, kept separate

Deliverable: accounting that cannot be confused between the two funding modes.

- Verified paid-credit accounting and conditional Free funding stay separate paths with
  separate contracts, budgets and durable submissions.
- The owner must accept exact funding terms in writing before dispatch. A token stop or
  an included-quota assumption is **not** a verified cash cap, and the manifest says so.
- Credentials load only from the configured environment at explicit startup. Tests never
  load them, and no account or billing evidence is read to prove readiness.

Acceptance: a test that a Free-mode manifest cannot dispatch on the paid path and the
reverse; a test that an unaccepted funding record refuses preflight; a test that no
credential is read on the offline path.

## W4 — Readiness record and exact screen manifest

Deliverable: a concrete, digest-bound package for owner approval — the artifact the
approval is actually given against.

- A current readiness record: provider reachability, model identity, price basis, and
  the exact limits above, each with the time it was measured. Stale readiness is not
  readiness.
- An exact six-packet screen manifest: 42 submissions, 147,456 requested output tokens,
  120 s per call, 5,400 s stage window, retrospective 500,000 recorded-token stop, all
  bound to one digest.
- The package is presented for approval **before** dispatch and is not an approval by
  existing. Until it is approved and a grant is issued, the figures remain design
  ceilings.

Acceptance: a test that a manifest whose digest does not match the grant is refused; a
test that an unreadiness or expired readiness record refuses preflight.

## W5 — Real review, then a separate confirmation gate

Deliverable: judgement about real answers, performed by a reviewer, not by a resolver.

- Review the actual screen answers and their sources independently, using the supplied
  quote-anchored review path. Citation location checks remain mechanical; semantic
  support remains a reviewer's verdict.
- Validate real journals and timing, including whether per-packet intervals are
  complete enough to report operational latency at all.
- A qualifying real screen can only *support preparation* of a separate 42-call
  confirmation package with its own fresh readiness and exact approval. A screen result
  never authorizes its own confirmation, and neither stage authorizes a third run.

Acceptance: a screen outcome that fails to qualify produces no confirmation package; a
confirmation attempt without its own grant is refused.

## What this changes in the product

Nothing user-visible. The council, the UI, the legacy source/citation defaults and the
production paths are untouched by every package above; this study stays a separate
registered evaluation until its evidence says something worth acting on. M4 stays held.
The M5 deferral stands, and adopting this study as M5's evidence route still requires an
explicit superseding decision rather than a green result here.

## Explicitly out of scope

News acquisition, scraping, feed scheduling, alerting or delivery; monitoring
automation; multi-user access, sharing or authentication; any live database migration,
deployment, tunnel or public exposure; and any adapter, key, filled manifest or grant
created in this repository before W1–W4 are reviewed and the owner approves funding.

## Decisions still owned by the user

1. Which regions, subsectors and cadence matter — this fixes packet relevance before
   anything is frozen.
2. Whether the proposed benefit threshold (six complete council briefs per stage, at
   least two joint wins over the single model, no unsupported council assertion) and
   the latency target represent useful benefit rather than an academic one.
3. What price is acceptable for a stage, which selects the funding mode in W3.
4. Whether the interested person actually asks to operate Agora, which is separate from
   agreeing it looks useful.

Until 1–3 return, packet scope and the ceilings above stay provisional. Until 4
returns, this is a study nobody has requested, however well it passes.
