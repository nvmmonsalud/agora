# Milestone M4 — Resilient Hybrid Council (offline slices)

Created 2026-10-27. Branch `feat/agora-m4-registry`, base `bb40602`.
Governing decision: **M4 hold / benefit inconclusive / skeptic defer**
(`docs/plans/2026-10-24-milestones-2-5.md:70`, `docs/STATUS.md:31`).

## What "proceeding with M4" can and cannot mean

The M2–M5 plan keeps two unchecked items after the decision was recorded:

> Implement the approved M4 slices: capability-aware local/cloud registry, provider
> scheduling, resumable observation without duplicate paid work, and optional adaptive
> rounds only when justified by measured evidence.
> Verify restart/reconnect behavior and measured latency/quality/cost limits.

The first is engineering that can be built and tested offline. The second contains
"measured" three times, which is the gate itself, and the gate is not moved by this
milestone.

This milestone therefore does exactly three things and refuses three others.

**In scope.** Standalone, pure, offline modules for the M4 slices; deterministic tests
with fake providers and controlled clocks; a written account of what each slice would
need before it could be wired into the production council.

**Out of scope, explicitly.**

- Flipping the hold. A milestone document is not an evidence decision, and the V3 study
  that produced the hold failed on sentinel echoes, canonical generation, grounded
  coverage and source support. Nothing here changes those findings.
- Wiring any M4 module into `service.py`, `runner.py` or the production council. They
  stay standalone until the gate passes, which is how every `evaluation_*` module in
  this repository already behaves.
- Adaptive rounds. The plan conditions them on measured evidence, and there is none.
- Any live inference, credential load, budget action or `ready: true` flag.

## Work packages

| ID | Work | Depends on | Acceptance |
| --- | --- | --- | --- |
| M4.1 | Capability-aware local/cloud registry: frozen capability and tier vocabulary, strict provider/model schema, deterministic ranking, integer-micro cost estimation | — | Every refusal and every ranking rule is proven load-bearing by deletion; no client, service, storage or credential import; `describe()` stays bounded |
| M4.2 | Per-provider scheduling: bounded admission per provider, queue depth, deadline and cancellation, using fake providers and controlled clocks | M4.1 | No provider exceeds its concurrency; a deadline cancels without a partial durable outcome; queue saturation refuses rather than blocking |
| M4.3 | Resumable observation without duplicate paid work: durable event position, reconnect resumes from the last observed event, and a re-delivered event never causes a second paid call | M4.2 | A simulated disconnect/reconnect produces exactly one paid submission per distinct event, proven by counting fake transport calls |
| M4.4 | Adaptive rounds | M4.1–M4.3 **and measured evidence** | Not started, and not startable, until a measured comparison exists. Recorded here so its absence is a decision rather than an oversight |

M4.1 is implemented at `agora/registry.py` with `tests/test_registry.py`. M4.2 and M4.3
were built in parallel by two workers against the frozen
[event contract](../plans/2026-10-27-m4-event-contract.md) and land as
`agora/scheduling.py` and `agora/resumable.py`. Because each worker could only verify its
own half, the coordinator added `tests/test_m4_integration.py`, which drives the real
scheduler and feeds the real stream to the real consumer: every produced event validates
at the boundary, all three kinds flow through, and a stale cursor, a replay from zero or a
cursor past the tail adds no transport call.

**Reconciliation with production.** `agora/runner.py` already owns a session-level
scheduler (`SessionScheduler`/`Admission`: bounded active and queued runs, asyncio
wakeups, per-session queue positions). M4.2 is not a replacement for it and must not become
one: the two differ in unit (provider versus session), mechanism (caller-driven `now_ns`
versus futures) and purpose (routing plus expiry plus an audit stream versus async
admission). The
[reconciliation record](../plans/2026-10-27-m4-scheduler-reconciliation.md) fixes the shape
as *composition* — M4.2 is policy, `SessionScheduler` stays the runtime — and lists the
four preconditions any wiring slice must satisfy, including one capacity counter rather
than two and expiry being reported to a waiting client.

M4.4 is not started and is not startable under the current decision.

Independent verification of the parallel work, done by the coordinator rather than taken
from the workers' reports: both suites re-run from a clean tree (109 and 105 cases), and
two deletions of the coordinator's own choosing — the ledger's duplicate-key
short-circuit and the scheduler's concurrency cap — are caught by the integration tests,
not only by the module's own suite.

## Acceptance for this milestone's first slice

- `agora/registry.py` imports no HTTP client, provider SDK, application module, storage
  seam or credential loader, and importing it performs no I/O.
- The frozen vocabulary cannot be extended silently: an unknown capability, tier or field
  is refused with a generic message that never echoes the offending value.
- Ranking is a total order — preferred tier, then total token cost, then provider id, then
  model name — so two runs over a reordered registry agree.
- Cost is integer micro-units with an explicit round-up rule; money never becomes a float.
- An empty candidate set is an answer, not an error; `require_selection` is the explicit
  refusal.
- All gates green: core suite without skips, agent/evaluation/security checks, JUnit
  verification.

## Known limits

M4.1 decides nothing about quality. It can rank candidates by declared capabilities and
declared cost, and declared values are not measured ones: a provider that claims
`reasoning` and performs badly is indistinguishable from one that does not, to this module.
That gap is precisely what the hold is about, so no latency, quality or cost claim may be
made from a registry that validates.
