# Local reliability implementation — 2026-10-22

Branch: `feat/agora-reliability-integration`. Base: `8e862d964098f74e17665c587e48662f17379472`.

## Delivered

- Classifier routes are validated and deduplicated in order before execution.
- All model phases use one provider gateway: bounded retry/deadline policy,
  SDK retries disabled, permit held through streaming and bounded close.
- An additive attempt ledger attributes usage to session, phase, member, model
  and provider hostname before parsing. Unknown, estimated and legacy usage
  remain explicit; soft thresholds gate every subsequent attempt, including judge.
- All three launch routes share bounded admission. Defaults: two active sessions,
  four waiting, one active provider call. Full queues reject before work admission.
- Foreground SSE has a bounded producer, periodic heartbeats and an absolute run
  deadline covering queue time and slow connected readers. Background runs remain
  independent. Completion immediately evicts task handles; SQLite owns outcomes.
- Cancellation-resistant bounded cleanup settles usage before terminal persistence.
  Partial prefixes survive timeouts and disconnects. Replay headers are explicitly
  unsupported; historical calls are unavailable rather than presented as zero.
- UI uses ledger counts and uncertainty labels; statistics label reasoning chunks
  correctly. Basic offline GitHub Actions CI requires Python and Node with no skips.

## Verification

`./.venv/bin/python -m pytest -o addopts='' -q --junitxml=/private/tmp/agora-reliability-tests.xml`

**384 passed, zero failed/errors/skipped, 12.33 seconds.** One existing dependency
warning: Starlette TestClient uses a deprecated AnyIO BlockingPortal alias.
`git diff --check` passed. Python module compilation passed with the project venv.

Regressions cover invalid ballots/classifier/judge accounting, exhausted budget,
retry attempts, unknown spend, old-schema backup/migration, queue saturation on
all routes, concurrent sessions, per-call/session deadlines, partial prefixes,
pre-start cancellation, setup failure, periodic heartbeat/backpressure, real ASGI
2.3 disconnect cleanup, released permits and Node execution of UI recovery/replay.

Independent read-only standards and spec reviews reproduced additional cancellation
and backpressure bugs during integration. Their new regressions pass, and both
reviewers reported no remaining confirmed blockers within the reviewed scope.

## Limits and remaining work

All tests used fake providers, temporary SQLite databases and Node DOM stubs.
No live provider call, Telegram send, live database migration, actual browser
journey, GitHub CI run, push, merge or deployment was performed. Budgets remain
soft thresholds; unknown/provider billing cannot be bounded exactly by estimates.
The server remains single-process and localhost-only. M1.6 browser assets/CSP,
notification privacy, advisory/secret scanning and actual browser CI remain open.
`AGENTS.md` was preserved unchanged. Isolated worker worktrees remain available
under `/private/tmp/agora-{route-dedup,usage-budget,scheduling}` for inspection.
