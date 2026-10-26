# Offline diagnostics implementation and verification

Date: 2026-10-25. Base `5c4cf64`, branch `feat/agora-remediation-validation`.
Local uncommitted implementation; the older Orca worktree remains unchanged.

## Delivered

Implemented slice A of the [candidate proposal](../plans/2026-10-25-evaluation-v4-offline-candidate.md)
against the [frozen contract](../milestones/2026-10-25-offline-evaluation-diagnostics.md):
pure `diagnose_result`, metadata-only sealed reports and the offline `diagnose`
CLI. See the [command guide](../evaluation-diagnostics.md). The coordinator
integrated one bounded Luna worker's module/tests from an isolated worktree;
the coordinator owns CLI integration, archive replay and combined validation.

Completed known-usage artifacts are required. Synthetic evidence requires explicit
opt-in. Supplied reviews are validated; supplied acceptance must exactly match
canonical recomputation. Missing judgments stay unknown. A valid failed historical
study produces diagnostics successfully without becoming a passing study.
Input artifacts are preserved; output is exclusive 0600 JSON and contains no raw
answer/source/request text, forbidden tokens, citation strings or review rationale.

## Verification evidence

- Focused module and CLI regression: 18 tests passed.
- Final full offline core: 856 tests passed, zero skipped; JUnit verified with
  `scripts/check_test_results.py`. Node checks executed as part of the suite.
- Archived actual V3 canary and remaining scopes replayed through the CLI with
  audit hooks denying network, database, credential-file and provider/runtime imports.
  Both completed; every inspected input byte hash remained unchanged.
- Replay reproduced 104 calls / 24 selected answers, 18 echoes (3 selected,
  15 nonselected), mode counts 2/9/7 and round counts 12/6. Acceptance reproduced
  27 criterion entries, 23 distinct calls, 9 case/arm groups and 5 cases.
  The [metadata summary](../../captures/offline-diagnostics-2026-10-25/summary.json)
  records exposure counts and criterion breakdowns without private text.
- Agent configuration/link checks, frozen evaluation corpus checks, tracked secret
  scan and an explicit scan of all 41 changed/untracked files passed. Tracked and
  untracked whitespace checks passed.

Separate independent local Sol Standards and Spec reviews completed. Standards
identified an exception-context privacy leak; the sanitized API error now suppresses
the underlying exception chain, and a malformed-source traceback regression verifies
private input stays out. Follow-up review closed that finding. Additional regressions
cover selected echoes, eligible NA, legacy citation counts, wrong-result bindings,
and malformed/unsupported artifacts. Both final reviews report no actionable findings.
These were independent static reviews; test execution and actual archive replay
were performed by the coordinator.

The suite emitted the existing Starlette/AnyIO deprecation warning.
Chromium journeys were not rerun: this slice changes no UI or live trust-boundary
behavior. Formal CI/PR clearance remains deferred to the November release gate.

## Remaining boundary

No provider calls, live database operations, semantic regrading, policy changes,
commit, publication or deployment occurred. V1/V2/V3 contracts and historical
acceptance remain intact. M4 remains hold / benefit inconclusive / skeptic defer.
The qualification-only candidate is the next separate offline slice; protocol V4
remains unsupported and the candidate is neither implemented nor preregistered.
Exact-match diagnostics miss paraphrases and do not establish causality, support,
coverage, provider execution or reviewer independence.
