# Offline Energy M&A study

Read the [implementation contract](milestones/2026-10-28-energy-ma-offline-study.md)
and [benefit proposal](plans/2026-10-28-energy-ma-benefit-study-proposal.md).
This separate study uses twelve fictional, developer-visible source packets.
It compares a citation-requested single arbiter with a citation-requested grounded
council. It supplies no live adapter, news feed, account access or execution grant.

## Inspect the frozen design

```sh
./.venv/bin/python -m scripts.check_energy_ma_study
```

The checker reads only the new registration and corpus through bounded descriptor
reads. It verifies the pinned byte/content identities and structural constraints;
it neither generates answers nor establishes that a rubric is semantically correct.
Refusal exits nonzero with bounded diagnostics. Historical checkers remain separate.

The corpus is `evaluation/energy_ma_cases_v1.json`, registered by
`captures/energy-ma-study-2026-10-28/registration.json`. Its twelve packets cover
conditions, indicative approaches, value bases, partial stakes/capacity, updates and
financing/collaboration lookalikes. Screen and confirmation each have six packets.
An independent local Spec review read all twelve cases before this identity was
released to the plan implementation. This was case review, not model-answer evidence.

## Construct plans and requests

Explicit file inspection belongs to the checker; the backend plan APIs do no I/O:

```python
from scripts.check_energy_ma_study import load_inputs
from agora.evaluation_energy_ma_plan import make_plan, call_schedule, build_request

registration, corpus = load_inputs()
plan = make_plan(registration, corpus, stage="screen")
rows = call_schedule(plan)
request = build_request(plan, rows[0]["id"], [])
```

The alternative stage is `confirmation`; constructing it grants no admission.
Each plan has exactly 42 calls and twelve selected answers, with 147,456 requested
output tokens. The single arm gets one 12,288-token ceiling; the council gets six
2,048-token ceilings per packet. These are requested allowances, not verified
reasoning/input-token or cash caps. Arm order is counterbalanced and fixed.

Round two requires all three raw round-one `{member_id, text}` values in
scholar/sage/arbiter order. Preserve whitespace, JSON-looking text and all other raw
characters. The builder validates shape/order; result inspection later binds the
supplied strings to actual captured calls. Source roles/publication dates and cutoff
reach both arms; expected propositions, inventories and grades remain out of requests.

Every API reconstructs the registered identity rather than trusting a caller's new
hash. Plans contain full out-of-band evaluation data, so pass only the returned
request dictionary to a fake completion callback. This guide authorizes fakes only;
callbacks are trusted Python code and are not sandboxed by a plan flag.

## Inspect supplied fake results and reviews

`assemble_result(plan, calls)` in `agora.evaluation_energy_ma_result` constructs a
`{sha256, result}` envelope from exactly 42 ordered rows. Each row has `id`, `request`,
`response`, `usage` and `elapsed_ns`. `response` is the generic `capture_response`
envelope from `agora.evaluation_structured`, preserving raw fake body bytes, text,
auxiliary strings and finish reason. The body must be a strict UTF-8 JSON object;
ordinary answer text is not parsed as a structured answer. Unknown usage or a
non-stop finish refuses completion; a completed empty answer remains valid data.

`validate_result(plan, result, allow_synthetic=True)` reconstructs requests from the
earlier captured peers, derives fixed selections/citations and checks full identity.
The default refuses inspection. A real-declared artifact refuses even with opt-in.
These APIs inspect supplied data; failed captures remain caller-owned until a runner
persists them. They do not authenticate a provider, clock or billing statement.

`make_review(plan, result, allow_synthetic=True)` in `agora.evaluation_energy_ma_review`
creates an unreviewed `{sha256, review}` form. It contains null grades and reviewer
attestation, selected qualifications/required points and every captured string:
response text, auxiliary output, and recursively inventoried payload keys/values.
There is no production helper that fills semantic grades.

A completed supplied form must bind literal answer/source anchors, rationale and
reviewer identity/independence declaration. Missing/empty answers use explicit absence
markers; source anchors always quote actual evidence. Required-point passes need
local `citation_links`: a quoted excerpt inside the graded excerpt followed by an
adjacent canonical marker whose passage covers the registered text span. A marker
in an unrelated appendix cannot satisfy the point. Factual-audit anchors may name
the supplied source `text` or `name` field; source labels cannot replace required
textual citations. Complete audit classifications and assertions remain supplied
judgments; matching anchors cannot prove they are truthful or independent.

`validate_review(...)` checks that complete form. `benefit_report(...)` recomputes
per-case/per-arm Q/C/J, wins/ties/losses and supplied factual failures. Both require
literal `allow_synthetic=True`. Baseline errors remain comparison data. Positive
fake criteria still return `synthetic: true`, `can_advance: false`, `live_enabled:
false`, `ready: false`, `quality_evaluated: false` and `m4: hold`.

Operational timing is separate: each packet's six-call council sum is a supplied
lower bound. A lower bound above 600 seconds blocks the target; one at or below it
is `not_measured`, since it omits serial overhead. The stage aggregate is labeled
separately and is never compared with a per-packet target.

## Run and inspect a fake stage

`await run_simulation(plan, run_directory, completions=callbacks)` in
`agora.evaluation_energy_ma_execution` runs the fixed stage through two trusted
async callbacks, keyed `single` and `council`. A fake callback accepts the detached
request and returns exactly:

```python
{
    "raw_payload": b'{"text":"synthetic example"}',
    "text": "synthetic example",
    "auxiliary_text": [],
    "finish_reason": "stop",
    "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
}
```

This illustrates plumbing, not a supported answer or review. Use a new canonical
absolute directory under a temporary parent; the parent must exist. The runner
creates the directory exclusively (`0700`) and private files (`0600`): `plan.json`,
`calls.jsonl`, `execution.json`. It never resumes a prior run. Keep journals outside
Git; they contain full requests, captures and out-of-band evaluation data.

Each submission intent is fsynced before its callback. A raw outcome is fsynced
before parsing or later dispatch. Available raw bytes and known partial usage survive
malformed metadata and clock failures when persistence succeeds; invalid string
fields get explicit indicators rather than a fabricated normal answer. Normal
resource/validation stops write a stopped terminal artifact. Cancellation is
propagated after available stopped evidence is recorded. Disk/fsync failure raises
and cannot guarantee preservation. File existence or EOF does not prove completion.

`submitted_calls` counts durable schedule intents; `requested_output_tokens` counts
their requested caps even when a callback fails. Neither is a provider-charge count.
The 500,000 recorded-token stop precedes every later dispatch; the final completed
call may reach that limit exactly. No retry, repair or fallback follows a stop.

Load JSON/JSONL with the strict JSON helper, then call
`validate_execution(plan, execution, journal, allow_synthetic=True)` from
`agora.evaluation_energy_ma_evidence`. It reconstructs completed results from the
journal and checks request/capture/receipt usage, global monotonic order and copied
timing identities. Stopped/partial and real-declared artifacts refuse completion.
One integer-nanosecond domain supplies stage and per-packet arm intervals; UTC
observations are diagnostic and may jump. The summary gives fake arm intervals
including serial overhead, not real provider latency or a semantic grade.

The fake integration regression exercises both stages through execution, inspection,
supplied synthetic review and descriptive report. Run it without cloud models:

```sh
./.venv/bin/python -m pytest tests/test_energy_ma_integration.py
```

## Interpretation limits

The accepted offline criteria track qualification retention, citation coverage and
their joint outcome. A positive descriptive stage needs six council joint passes,
at least two joint wins over the single arm and no unsupported council assertion,
including intermediate/auxiliary content. Supplied semantic verdicts require
independent reading; matching quotes, citations and hashes do not establish truth.

Per-call supplied durations are only lower bounds on arm duration. The ten-minute
operational target needs complete arm intervals including serial overhead. No
acceptable dollar price or actual user tolerance has been established.

Fake success cannot advance a stage or establish benefit. M4 remains held, and M5
remains deferred under its existing decision. Selecting this different study as an
M5 evidence route would require an explicit superseding decision. Real news recall,
freshness, automated collection/delivery and actual willingness to use Agora remain
unmeasured.

## Later real-execution work package

This is a scope proposal for later work, not a filled manifest or approval request:

1. Implement a separate real provenance/evidence namespace. Freeze exact endpoint,
   logical-to-wire model mapping, response/auxiliary capture and accounting contract
   after fresh compatibility verification. Synthetic validators must continue refusing
   real declarations; a relabeled fake report is not real evidence.
2. Add guarded transport, durable single-use grants and submission/outcome journals.
   Recheck expiry immediately before send, including after journal persistence.
   Unknown usage, partial outcomes, cancellation, timeout and disk failure retain
   their distinct states; no retry, repair, fallback or automatic continuation.
3. Keep verified paid-credit accounting and conditional Free funding separate. The
   owner must accept the exact funding terms. A token stop or included-quota assumption
   is not a verified cash cap. Do not load credentials or account evidence for tests.
4. Prepare a current readiness record and an exact screen manifest for the six fixed
   screen packets: 42 submissions, 147,456 requested output tokens, 120 seconds/call,
   a 5,400-second stage window and retrospective 500,000 recorded-token stop. Bind
   all selected identities/limits to a digest and present the concrete package for
   owner approval before dispatch. These figures do not authorize calls now.
5. Independently review the actual screen answers and sources and validate real
   journals/timing. Only a qualifying real screen can support preparation of a
   separate 42-call confirmation package and fresh exact approval. Old grants and
   synthetic success never authorize it.

No part of that real path is provided by the offline modules. Customer fit, acceptable
price and M5's evidence-route decision remain separate from transport correctness.
