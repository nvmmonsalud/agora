# Durable structured-study simulation

Read the [execution contract](milestones/2026-10-26-structured-study-execution-simulation.md)
and [offline protocol guide](evaluation-structured-study-offline.md). The new API
runs the registered paired plans only through caller-supplied fake callbacks.
It supplies no provider client, credential discovery, endpoint, live command,
funding or admission path. Callback code is trusted and is not sandboxed.

## Supply plans and fakes

Call `await run_structured_study(plans, run_directory, completions=callbacks)`
from `agora.evaluation_structured_execution`. Both dictionaries have exact keys
`text-control` and `structured-answer`; the plans must use the same registered
stage and case order. Each fake accepts a detached request and returns:

```python
{
    "raw_payload": b'{"message":{"content":"fake response text"}}',
    "text": "fake response text",
    "auxiliary_text": [],
    "finish_reason": "stop",
    "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
}
```

This illustrates the callback shape only; the structured variant's text must
match the exact answer schema. Both response bodies must be strict UTF-8 JSON
objects. Preserve all actual raw text, auxiliary strings and supplied body bytes.
Input attacks remain in source context; raw peers remain previous-round text.
Neither a rendered answer nor a full capture envelope replaces those peers.

`run_directory` is a canonical absolute PathLike/string whose parent exists.
The runner creates an exclusive0700 directory and0600 `plans.json`, `calls.jsonl`
and final `execution.json`. It never resumes or overwrites an existing run.
Submission intents and raw outcomes are fsynced before another call; raw outcome
persistence also precedes body/text parsing. Each variant gets its own120s/call,
2700s and500000-recorded-token limits. Intents are not provider cash charges.

## Stops and timing

Malformed capture/format, non-stop finish, unknown usage, callback error, timeout
or clock failure stops dispatch without retry/fallback. Returned captures and
known partial usage survive in the journal; the final artifact is stopped.
Cancellation persists the outcome and stopped metadata before propagating.
Bytes never returned by an in-flight callback are not claimed captured. Disk
write/fsync failure raises and cannot guarantee durability or report completion.

The separate timing version measures call and variant intervals with integer
nanoseconds in one domain; UTC samples are diagnostics and may jump. Test clocks
are injectable via `monotonic_ns`/`utc_now`. Existing timing versions and historical
V5 containment criteria remain unchanged. A completed simulation does not grade
model quality or grant confirmation, even when its scope is called confirmation.

## Inspect completed artifacts

Load files using `evaluation_structured_profile.strict_loads`, including every
JSONL line, to reject duplicate keys and malformed JSON. Then call
`validate_structured_execution(plans, execution, journal, allow_synthetic=True)`
from `agora.evaluation_structured_execution_evidence`. Default inspection refuses;
real-declared and stopped/partial artifacts also refuse. The checker binds every
request, raw capture, usage count, monotonic interval and result identity and
returns bounded counts. It performs no I/O or semantic review.

Review templates and synthetic hard reports remain separate APIs. Successful
inspection never establishes provider authenticity, transport completeness,
true usage/billing, source support or reviewer independence. Every authority flag
stays false, and M4 stays held.

Run `./.venv/bin/python -m pytest tests/test_structured_execution*.py` for fake
regressions. Future real provenance/admission, provider-format support, funding,
current readiness and fresh exact execution approval require a separate contract.
