# Milestone M1 — Trusted Local Deliberation

**Current local update 2026-10-22:** M1.6 browser assets/CSP, opt-in generic
notifications, safe diagnostics and CI scanning are implemented alongside backend
module extraction on `feat/agora-hardening-modules`. Actual local Chromium/fake
provider journeys pass. Prior dated status paragraphs below are historical.
No live provider/Telegram request, live database migration, remote CI execution,
push, merge or deployment is established by this local implementation.


Created 2026-10-04 JST. **M1.1–M1.2 merged through PR #1 at `0f92322b619cfb3fe315f4995edda1f811c85ab2` and freshly smoke-tested. M1.3 implemented and review findings reconciled on `fix/agora-m1-3-ballot-parity`: 336 tests, 49 HTTP checks, 24 actual Chrome checks. See the M1.3 implementation report; shipping authorized, with fresh merged-main verification required. M1.4–M1.6 not started. No deployment or live migration.**

**Local update 2026-10-22:** route de-duplication, M1.4 call/usage/budget policy,
and M1.5 bounded scheduling/deadlines/heartbeat integration are implemented on
`feat/agora-reliability-integration` with offline regression coverage. The dated
status below is historical. M1.6 remains outstanding; no live database migration,
provider calls, GitHub CI execution, push, merge or deployment is established by
this local implementation. See README for current limits and behavior.

Baseline: `599c4e6`, 93 passing offline tests. Local artifact on `docs/agora-review-2026-10-04`; no GitHub milestone, issue, due date or assignee was created.

## Outcome

A local user can launch, observe, interrupt, revisit and export a council deliberation without unauthorized browser writes, uncontrolled provider contention, false success labels, or contradictory spend/voting numbers.

**Recommendation:** complete this milestone before adding more councils, documents, providers or public sharing. Agora already has enough features for a compelling demo; its next investment should make the existing story dependable.

## Work packages

| ID | Work | Review findings | Depends on | Acceptance |
|---|---|---|---|---|
| M1.1 | Browser trust boundary and strict request/image guards | S01, S02, S03 | Baseline | Host/Origin/media type/capability checks; invalid payloads → 4xx; bounded body/decoded image/pixels on every entry route |
| M1.2 | Durable run/member outcomes, safe export and background dispatch | C01, C02, C05 | M1.1 | Correct async URL; persisted completed/partial/failed/interrupted/cancelled states; partial export works; no false successful notifications |
| M1.3 | Canonical ballot eligibility and tally replay | C03 | M1.2 | Non-speakers excluded; duplicate/self/unknown rankings dropped; every candidate's answer reaches voters; exact SSE/replay/export parity; one replaceable human vote |
| M1.4 | Every-call usage ledger and phase-wide soft budget | C04 | M1.2 | Invalid/empty/failed-parse calls counted; uncertainty retained; session/ledger/UI reconcile; exhausted budget prevents another call including judge |
| M1.5 | Bounded scheduler, deadlines and stream/client recovery | S02, C06 | M1.2, M1.4 | Mixed foreground/background runs respect provider concurrency; queue bounds; terminal states; timed heartbeats; controls restored on errors; task handles expire |
| M1.6 | Browser asset/privacy hardening and release checks | S04, S05, A01 | M1.1–M1.5 | Audited immutable JS, tested CSP, opt-in generic notifications, safe diagnostics, behavioral browser tests, docs/CI synchronized |

A small provider/storage seam may be extracted to centralize policy. Large-scale modularization is not required to pass M1. Each work package is a separate reviewable change; implementation waits for user approval.

## Release gates

- [ ] Existing 93 tests remain green (unless a behavior assertion demonstrably encodes an existing bug, in which case replace it with a stricter regression).
- [ ] Every S01–S05 and C01–C06 finding has a regression test or explicitly documented residual; no unresolved High findings.
- [ ] Foreign/null browser Origin and arbitrary Host are rejected before model/DB side effects.
- [ ] Invalid/oversized bodies and image bypasses fail with the specified 4xx responses.
- [ ] Both background modes, foreground errors, partial transcript/export and restart recovery pass offline browser/integration tests.
- [ ] Peer-candidate/ballot/tally and usage/session/UI parity pass under empty/invalid/erroring model outputs.
- [ ] Provider concurrency, queue saturation, deadline, cancellation and heartbeat timing are tested using fake providers and controlled clocks.
- [ ] Python and pinned browser dependency advisories plus secret scanning are reviewed in CI. No silently skipped coverage/scanner steps.
- [ ] Migration tested against an old-schema scratch DB; live-data backup/restore procedure is documented and exercised on a copy.
- [ ] No prompts, key fragments, filesystem paths or raw provider credentials appear in default diagnostics/notifications.
- [ ] README/DEMO describe current state, exact measurement caveats, budget limitations and unsupported resume honestly.
- [ ] User reviews the branch/diff before merge or deployment. Any live provider smoke is separately authorized and quota-bounded.

## NOT in scope

Public deployment/auth for teams; multi-user billing; RAG/vector infrastructure; autonomous tools; new provider speed claims; full event sourcing; Redis/Celery/microservices; automatic deletion of live history; a full frontend rewrite.

## Next milestones (ordered, unscheduled)

**M2 — Explainable Decision Records.** Persist judge/model/prompt/template provenance, searchable/paginated history, manual retention/delete controls and evidence/dissent views. Gate: deterministic provenance/export fixtures and clear privacy semantics.

**M3 — Grounded Council Workflows.** Bounded text/document attachment, source references, skeptic/Gadfly experiments and a council-vs-single-model evaluation set. Gate: citation and prompt-injection evals, bounded context/spend, measured product benefit. Document attachment comes before RAG.

**M4 — Resilient Hybrid Council.** Capability-aware local/cloud registry, per-provider scheduling, resumable session event subscription and optional adaptive rounds. Gate: measured latency/quality/cost, restart/reconnect integration tests and no duplicate paid work.

**M5 — Private Shared Pilot (decision-gated).** Authentication, per-user ownership, revocable sharing, data retention, deployment/proxy setup. Only schedule after an explicit product/hosting decision. No public pilot on the current unauthenticated API.

## References

- [Evidence-backed review](../reviews/2026-10-04-codebase-review.md)
- [Test-first implementation draft](../plans/2026-10-04-trusted-local-deliberation.md)
- Historical `.hermes/plans/2026-09-16_174848-agora-phase7-roadmap.md` is superseded for sequencing, not deleted.
