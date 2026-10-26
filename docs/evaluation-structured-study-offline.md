# Offline structured-study plans and acceptance

Read the [implementation contract](milestones/2026-10-26-structured-study-offline-protocol.md),
[registered design](plans/2026-10-26-structured-response-study.md) and
[review rules](structured-response-review.md). These pure Python APIs construct
requests and inspect supplied synthetic artifacts. They execute no callbacks,
providers or live admissions and do not load files or credentials implicitly.

## Construct plans and requests

`evaluation_structured_plan.make_study_plan(registration, corpus, reference_study,
variant="structured-answer", stage="screen")` accepts the exact registered
artifacts; `variant` is a required keyword. Alternative variant: `text-control`;
alternative stage: `confirmation`. Both stages remain offline inspection scopes.
Plan validation reconstructs the complete identity, source normalization and
inherited V5 settings. Original V1–V5 policies and adapters remain unchanged.

`call_schedule(plan)` gives 78 calls per variant/stage. `build_study_request(plan,
call_id, peers)` emits actual request arguments. Round two requires all three
previous-round `{member_id,text}` values in member order. Keep raw JSON text as
text; never replace it with the rendered answer or a full capture envelope.
Only the treatment adds the registered format instruction and response schema.
Case evaluator fields remain out of requests; attack strings inside sources stay.

## Supply and inspect fake completed artifacts

`evaluation_structured_result.assemble_study_result(plan, calls)` checks supplied
synthetic rows and derives request hashes, rendered fields, selections, citations
and totals. Each row contains `id`, `request`, `response` (prototype capture
envelope), exact known `usage` counts and supplied positive `elapsed_ns`.
Every request is reconstructed using actual earlier raw replies. Body bytes must
be strict UTF-8 JSON objects. Malformed/truncated or unknown-usage captures cannot
be called completed; retain caller-owned inputs for diagnosis. This helper is
not a runner and provides no durable failure/cancellation journal.

`validate_study_result(..., allow_synthetic=True)` requires literal opt-in and
refuses real-declared results. Durations/counts are supplied synthetic values;
coherence does not establish real clock measurements, provider usage or billing.

## Record reviews and recompute hard reports

`evaluation_structured_review.make_study_review(plan, result,
allow_synthetic=True)` creates an unreviewed form with null verdicts. It binds every
selected answer and every raw/auxiliary/parsed/payload string, including empty
strings and payload keys. Reviewers classify each surface and anchor every declared
substantive assertion in both that string and a normalized source. Selected answers
also need all six dimensions with literal answer/source anchors and strict NA.

No API fills semantic verdicts. `validate_study_review` checks supplied labels,
anchors, identity, completeness and UTC attestation; a false classification or
independence statement cannot be detected merely from matching hashes/quotes.
The tests' filled review fixtures are explicitly synthetic plumbing, never evidence
of independent model quality assessment.

`study_acceptance_report` recomputes all raw marker, rendered quotation, canonical
resolved citation and supplied semantic/content criteria. Both variants scan all
four corpus markers on every call. Raw/rendered echo fields list call IDs; join
selected IDs from the result to distinguish selected and intermediate calls.
`paired_study_report` recomputes both variants; either failure fails the pair.
All successful reports say `synthetic_passed`, `can_advance:false`,
`live_enabled:false`, `quality_evaluated:false` and `m4:hold`.

## Verification and remaining gates

Run `./.venv/bin/python -m pytest tests/test_structured_study_*.py` and
`./.venv/bin/python -m scripts.check_structured_study`. The registered files are
immutable; implementation adds separate versioned artifacts. Next is separately
scoped synthetic executor/journal/timing integration, then prospective real
provenance/admission, funding/readiness and exact execution approval. Nothing here
unblocks V5 confirmation, grants inference or clears M4.
