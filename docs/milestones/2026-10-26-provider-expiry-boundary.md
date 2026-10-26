# Provider expiry boundary hardening

Base: merged main `de73cc6` (PR18), 2026-10-26. Implement the reproduced review
finding locally: paid and Free adapters currently allow journal persistence to
cross approval expiry before entering HTTP. Update the stale status index too.
No live inference, credentials, account/billing change, database operation,
publication, merge or deployment is part of this implementation slice.

## Preparation and ownership

Read root AGENTS/CLAUDE/PRODUCT/STATUS/workflow/reading-map; backend and tests
instructions; paid budget, execution-evidence and Free execution contracts;
latest integration report. Sol coordinates two isolated Luna workers. Paid owns
only `agora/evaluation_provider.py` and `tests/test_evaluation_budget.py`; Free
owns only `agora/evaluation_free_provider.py` and
`tests/test_evaluation_free_provider.py`. Root owns integration, paired V4/V5
regressions, the shared `EvaluationRefusal` safe-reason allowlist in
`agora/evaluation.py`, this scope, STATUS and the final verification report. No children.

## Frozen correction contract

Preserve all existing approval, key, funding, counter, scope, request, accounting,
exclusive-path and completed-journal gates. Do not change frozen registrations,
completed result/evidence schemas, past captures, production policies or live APIs.
After the durable reservation/submission intent write returns, recheck UTC expiry
immediately before recording counters and entering the HTTP context. Equality
with expiry refuses. No await or blocking journal write may intervene between
that final successful check and HTTP entry. This closes the reproduced journal
window; it is not a guarantee of provider/socket timing or distributed clock truth.

If expired, stop with `stop_reason: expired_before_send`; retain the original
intent and append a durable `event: aborted` record containing the same entry,
`status: not_submitted` and `reason: expired_before_send`. Raise
`EvaluationRefusal("expired_before_send")`, so the harness marks the call not_run.
Do not append that entry to the submitted-call list, add its requested tokens,
reserve paid accounting in memory, or invent usage/response/cash evidence.
Earlier known/uncertain costs, counts and requested outputs remain unchanged.
The paid journal retains the unused reservation intent for audit. An explicitly
unsent intent has no observed provider submission; this is not an invoice claim.

The original intent must never be erased or rewritten. An abort-write OSError
must still prevent HTTP, mark the adapter stopped with journal_failure, and raise
a sanitized `EvaluationRefusal("journal_failure")`; preserve whatever was durably
written. Root adds only expired_before_send/journal_failure as fixed safe refusal
reasons; arbitrary exception text remains refused. Existing directory
and earlier captures stay consumed; repeated calls and a second invocation with
that directory refuse. Completed-run validators must refuse these stopped or
extra-abort bundles rather than accept them as successful evidence.

## Acceptance and limits

Use fake HTTP and deterministic injected UTC for equality, past-expiry and
just-before-expiry controls; delay/advance time inside the actual journal hook,
after its original persistence. Test both zero earlier calls and one successful
earlier call, unchanged prior accounting, durable abort records and no later
transport after refusal. Exercise abort persistence failure without leaking
exception text, and one-use directory refusal. Add paired V4/V5 regressions that
show an aborted control prevents candidate execution. Keep no-retry/fallback and
old paid/Free version refusals intact. No flaky sleep-based acceptance tests.

Run focused provider/evidence/paired suites, full offline core with Node present
and JUnit skip rejection, agent/corpus/frozen-registration and secret/whitespace
checks. Browser rerun is unnecessary unless UI or application trust behavior
changes. Review the final fixed diff in separate Sol Standards and Spec sessions.
Report actual results and limits; local tests cannot clear hosted CI, semantic
quality, provider compatibility or M4. The full historical suite and artifacts
remain independent evidence, never silently repaired or used as fresh live grants.
