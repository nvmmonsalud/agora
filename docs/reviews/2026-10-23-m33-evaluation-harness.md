# M3.3 offline evaluation harness — implementation review

Base: M3.2 `389889b7225ddcbd66437814b9b74813e84f8a06` (PR #8).
Scope: the first slice of [M3.3](../milestones/2026-10-23-grounded-evaluation.md).
This branch depends on #8; it does not merge either PR or execute models.

## Delivered

- Frozen, content-addressed comparison plans: corpus, sources, models, prompts,
  source/citation policies, generation options and experimental protocol.
- Single Arbiter versus fixed two-round Scholar/Sage/Arbiter councils; grounded
  control differs only in citation instructions. Final answer selection is fixed
  before execution. Routing, voting, moderation, judge and skeptic are disabled.
- Equal aggregate requested output ceilings (3072 tokens/arm), with unequal call
  counts, input sizes and per-answer capacities disclosed. Eight cases, 104 calls,
  73,728 requested output tokens at most; zero retries.
- Injected async completion seam, per-call and batch timeouts, byte bounds,
  recorded-token stop and first-problem fail-stop. Missing usage remains explicit.
  Completed evidence is retained; later calls are `not_run` with no fabricated
  request. Exceptions do not export arbitrary SDK error strings.
- JSON requests/responses/hashes, CSV metrics and evidence-bound review templates.
  Mechanical citation checks run on every arm; semantic verdicts stay empty.
  Private new evidence directory, exclusive plan creation, CSV formula escaping.
- Plan/check/fake CLI only. No live provider adapter, secret loading, SQLite
  operations or product behavior changes. Shared fixture validation now resides
  in `agora/evaluation_corpus.py`; old checker imports remain compatible.

## Validation

- Core: **591 passed**, no skips, including 41 new harness tests.
- Chromium: **16 passed**, no skips. Initial sandbox setup failed at localhost
  bind; rerun with disposable loopback test servers passed.
- Corpus checker: eight cases passed, `model_runs: 0`, no quality score.
- Complete fake CLI/API path: 104 synthetic calls, 2080 synthetic usage tokens,
  exact requests and selected answers captured; JSON/CSV/review exports exercised.
- Tracked secret scan, compile checks and diff whitespace checks passed.
- No live provider calls, Telegram sends or live database writes. AGENTS.md stays
  unchanged. The existing Starlette/AnyIO deprecation warning remains.

Commands: `python -m pytest --ignore=tests/browser`,
`python -m pytest tests/browser`, `python -m scripts.check_evaluation` and the
plan/check/fake commands in [evaluation/README.md](../../evaluation/README.md).
Compact local acceptance evidence: [acceptance.json](../../captures/m33-evaluation-2026-10-23/acceptance.json).
Remote checks are verified separately at publication.

## Standards

Independent review found no actionable documented-standard violations or
heuristic findings against AGENTS.md and CLAUDE.md. Request/response bounds,
usage gaps, source boundaries, exception redaction, private/exclusive outputs
and CSV escaping were reviewed. Independently ran 39 harness tests successfully.

## Spec

Independent review found no missing/incorrect requirements or scope creep in
the offline slice. Checked plan freezing, control equality, predetermined answer
selection, failure stops, private exports and unscored semantic review templates.
Independently ran 44 harness/foundation tests successfully. Final recheck ran
46 tests and confirmed the additional JSON-type tamper defense: explicit digest
validation rejects Python equality aliases such as `0` and `False`.

Remaining findings: Standards **0**; Spec **0**.

## Remaining gates

This is experimental protocol infrastructure, not evidence that real councils
improve answers or resist injection, and not a production-scheduler test. Hashes
identify content, not authenticity. Byte limits do not bound input tokens or
spend; a recorded token stop can overshoot on its final call.

Next: approve exact provider/model availability, token accounting and a concrete
provider-specific dollar ceiling before adding/running a live adapter. Collect
bounded model results, then independently review correctness, source support,
citation coverage, abstention, conflict handling and injection behavior. No
semantic model evaluation or skeptic experiment has run in this slice.
