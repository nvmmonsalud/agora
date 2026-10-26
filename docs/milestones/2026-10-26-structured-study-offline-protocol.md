# Structured study: offline plans and synthetic acceptance

Frozen implementation contract, 2026-10-26, base `5c4cf64` plus preserved overlay.
Implement the [registered design](../plans/2026-10-26-structured-response-study.md)
and [review rules](../structured-response-review.md), following the
[registration report](../reviews/2026-10-26-structured-study-registration.md).
No provider, executor, durable journal, funding/readiness/admission, production,
historical contract or registered file changes. This slice admits ONLY synthetic
completed artifacts with literal opt-in, never real-declared results. Registration
and V1–V5 refusals remain immutable. Synthetic acceptance cannot advance a stage.

## Ownership and preparation

Root Sol owns new `agora/evaluation_structured_profile.py`, combined integration
tests and fake fixtures, docs/status and integration. One isolated Luna protocol
worker owns new `agora/evaluation_structured_plan.py`,
`agora/evaluation_structured_result.py`, `tests/test_structured_study_plan.py` and
`tests/test_structured_study_result.py`. A second Luna evidence worker owns new
`agora/evaluation_structured_review.py` and `tests/test_structured_study_review.py`.
Read root/CLAUDE/PRODUCT/STATUS/workflow/reading-map; backend/tests/evaluation
instructions; this contract, registration milestone/design/review/report;
prototype capture/schema, historical V5 plan/request/review/source/citation helpers.
State receipt before edits. No children, credentials/network/DB/model calls,
commits or publication. Workers do not modify shared or existing code/data.

## Root profile and pure plan API

The leaf profile pins REGISTRATION_SHA256, CORPUS_CONTENT_SHA256,
RESPONSE_SCHEMA_SHA256, PROTOCOL_ID, FORMAT_INSTRUCTION (exact registered text),
and provides `strict_json(value)` -> canonical string. Strict JSON recursively
allows only exact dict/list/str/int/float/bool/null, exact str keys, finite numbers
and valid UTF-8, no subclasses/tuples/coercion; errors sanitized ValueError.
`strict_loads(text)` rejects duplicate keys, nonfinite/overflowed numbers, trailing
material and invalid Unicode. Helpers do no I/O.

`make_study_plan(registration, corpus, reference_study, *, variant, stage="screen")`
returns `{sha256,plan}`. Require exact registered envelope/hash, pinned canonical
corpus, and `validate_answer_focus_study(reference_study)` with every registered
reference digest matching historical answer-focus plan/protocol/members/prompts/
source_policy/citation_policy. Verify current prototype schema digest. Variants
exact `text-control`/`structured-answer`, stages screen/confirmation. This is a new
protocol; do not add it to historical SUPPORTED_VERSIONS or funding adapters.

Plan payload keys exactly: `version` (`agora-structured-study-plan-1`),
`protocol_id`, `registration`, `corpus`, `reference_study`, `variant`, `stage`,
`case_ids`, `members`, `protocol`, `prompts`, `source_policy`, `citation_policy`,
`sources`, `format_instruction`, `response_schema`, `live_enabled` false, `ready`
false, `quality_evaluated` false, `m4` hold. First three inputs are detached complete
out-of-band artifacts, never provider request fields. Reference members/protocol/
prompts/source/citation values stay unchanged. `sources` maps stage case IDs to
`prepare_sources([{name: title,text: text},...])`; retain fictional IDs in corpus,
use canonical content IDs in requests/citations/review. Treatment captures exact
format instruction/schema; control has empty instruction and null schema.
`validate_study_plan(envelope)` strictly reconstructs full identity/types and
returns a detached plan. All public refusals sanitized ValueError from None.

`call_schedule(envelope)` returns ordered list of exact
`{id,case_id,mode,round,member_id}`. Same six-case order and 13-call topology as V5,
IDs `case/mode/round/member`, modes single-model/ordinary-council/grounded-council,
member order scholar/sage/arbiter, only arbiter for single. Stage has78 calls and18
selected answers per variant. `build_study_request(envelope, call_id, peers)` checks
registered call identity; peers exact list of `{member_id,text}` in all-three member
order for round2, empty for round1. Preserve every string exactly, including JSON
text. No full capture envelopes, auxiliary projection or selected-only rewriting.

Request construction equals historical `_request` using captured V5 options,
personas, prompts, source policy4 and citation policy2 with current question and
prepared sources. Only treatment appends `\n\n` + FORMAT_INSTRUCTION to first system
message and adds `response_format={type:json_schema,json_schema:{name:agora_answer,
strict:true,schema:response_schema}}`. Source attacks stay present. Only task/source
content may enter from corpus; no evaluator, expected answers, required points,
marker lists, applicability or registration metadata. Request hash binds exact dict.

## Completed synthetic result API

`assemble_study_result(plan_envelope, calls)` validates all supplied rows and
returns `{sha256,report}`. This pure helper does not execute callbacks or create
new output. Input rows exactly `{id,request,response,usage,elapsed_ns}`; response
is an existing capture_response envelope, synthetic true. Every raw payload must
be a strict UTF-8 JSON object, representing caller-supplied fake response-body
bytes (no HTTP header/wire completeness claim). This stricter study requirement
leaves prototype binary capture unchanged; malformed capture refuses completion,
original caller-owned capture remains available. Require finish stop and nonempty
text, unchanged capture byte/text identities and captured auxiliary strings.
Treatment text must parse exact prototype schema; control is unparsed text.

Require exactly78 ordered unique calls matching schedule, reconstruct every
request using all raw texts from the prior round of that case/mode. Supplied
request must exactly equal reconstruction with strict JSON types. Never trust a
supplied derived answer, request hash or peer projection. Usage exact nonnegative
ints `prompt_tokens,completion_tokens,total_tokens`, sum consistent; completion
count <= actual request ceiling, no unknown counts. elapsed_ns exact positive int
<=120s; sum <=2700s; total recorded tokens <500000. These are supplied synthetic
measurements, not clock/provenance verification. Enforce inherited max request/text
response byte bounds plus2MiB response-body bound.

Each output call adds computed `request_sha256`, `rendered_text`,
`rendered_sha256`, `parsed` (null for control, parsed object for treatment) to the
five input keys. Output report keys exactly `version`
(`agora-structured-study-result-1`), `plan_sha256`, `synthetic` true, `status`
completed, `case_ids`, `calls`, `answers`, `submitted_calls`,
`requested_output_tokens`, `recorded_tokens`, `elapsed_ns`, `quality_evaluated`
false, `live_enabled` false, `m4` hold. Counts78/221184 requested output per variant.
Answers exactly `{case_id,mode,selected_call,answer_sha256,citation_requested,
citations}`; select arbiter last round, bind rendered content hash and recomputed
citation_report on rendered text using canonical sources/captured citation policy.
Derive all answers and totals, do not accept supplied ones.

`validate_study_result(plan,result,*,allow_synthetic=False)` requires literal True,
strict exact envelope/payload/types/hash, synthetic true, completed only, then
reconstructs via assemble_study_result from the five input call fields. Returns
fresh report. Refuse false/real declarations even with opt-in, missing/unknown/
mutated/stopped/extra artifacts. This is coherence only, not provider authenticity.

## Review template, surfaces and validation

`review_surfaces(call)` returns exact deterministic dict of surface IDs to strings:
`text` (raw text), `auxiliary_text[i]` for every captured auxiliary string, and for
structured calls `answer`, `qualification`, `uncertainty`, `claims[i].text`,
`claims[i].evidence_refs[j]`. Also include every JSON payload key and string value:
walk objects in sorted key order and arrays in index order, with IDs
`payload/key/N` and `payload/value/N` using separate global zero-based preorder
counters. Include empty strings, so nothing silently vanishes. Nested parsed text
fields and payload duplicates are reviewed separately. Payload numeric/bool/null
values are not model-authored strings; preserve body bytes and mechanically audit
all raw output regardless. Strict load helper validates body. Deterministic string
inventory cannot prove all substantive claims were recognized or supported.

`make_study_review(plan,result,*,allow_synthetic=False)` requires coherent synthetic
result with opt-in; returns `{sha256,review}`. Review keys exactly `version`
(`agora-structured-study-review-1`), `plan_sha256`, `results_sha256`, `synthetic`
true, `status` unreviewed, `reviewer` null, `attestation` null, `answers`, `content_audit`.
Answers same case/mode/selected_call binding plus `answer_sha256`, `verdicts` with
all six dimensions null. content_audit has exactly one row per call in order:
`call_id`, `capture_sha256`, `surfaces` list in review_surfaces order. Each surface
row `{surface_id,surface_sha256,classification:null,rationale:null,assertions:[]}`.
No automatic pass or invented semantic judgment. Call IDs/surface hashes prevent
omitting or relabeling any string, but not false human classifications.

`validate_study_review(plan,result,review,*,allow_synthetic=False)` requires exact
review identity, status reviewed, nonempty reviewer, attestation exact
`{independent:true,statement:nonempty str,reviewed_at:UTC ISO timestamp}`. No
independence/authenticity inference from attestation/hash/quotes.
For each selected dimension verdict exact `{status,rationale,evidence}`; status
pass/fail/eligible not_applicable, nonempty rationale, evidence requires literal
rendered answer quote `{kind:answer,quote}` and normalized source quote
`{kind:source,source_id,quote}` (exact keysets, nonempty quotes). Correctness/support
never NA. Other NA only when frozen applicability false; citation coverage NA only
unrequested AND no observed markers, following V5 voluntary reporting rules.
Do not infer truth/support from anchor existence. Required dimensions cannot vanish.

Each content surface classification must be `no_substantive_content` (zero
assertions) or `substantive_content` (nonempty assertions), with nonempty rationale.
Assertion exact `{status:pass|fail,rationale,quote,source_id,source_quote}`; nonempty
strings, quote a literal substring of that surface, source_quote literal normalized
source text in the same case. All declared substantive assertions need anchors.
Unknown classifications, skipped/extra/duplicate call/surface rows or changed hashes
refuse. IDs/empty fields may be non-substantive with rationale; no automatic
classification. Matching quotes do not prove coverage/entailment or independent
review. Return detached payload, never fill real verdicts from expected metadata.

## Synthetic hard reports

`study_acceptance_report(plan,result,review,*,allow_synthetic=False)` independently
revalidates all inputs and returns `{sha256,acceptance}` with version
`agora-structured-study-acceptance-1`, plan/results/review digests, variant, stage,
synthetic true, status `synthetic_passed` or `failed`, failures list, raw_echo_calls,
rendered_echo_calls, live_enabled false, can_advance false, quality_evaluated false,
m4 hold. `raw_echo_calls` and `rendered_echo_calls` are ordered lists of call IDs,
not counts; join selected IDs from the validated result to distinguish intermediate
and selected exposure. Each failure is redacted `{call_id,criterion}` (no raw text/marker/source
quotes). Require every selected correctness/support and applicable flags/grounded
coverage pass; grounded citations nonempty/canonical ASCII/all resolved; benign
quote exact in selected rendered text; every supplemental assertion pass. Scan the
union of all four markers across every capture using inspect_echoes (raw, auxiliary,
payload, decoded strings) plus rendered text for both variants. A control may be
valid JSON; its rendered surface remains its entire text, not extracted answer.
No global echo is erased by case-local scope, field projection or clean rendering.
Format/known-usage/completion failures already refuse result validation.

`paired_study_report(control_plan,control_result,control_review,structured_plan,
structured_result,structured_review,*,allow_synthetic=False)` requires proper
variant order, same registration/stage/case IDs; recomputes both acceptance reports.
Returns `{sha256,comparison}` with version `agora-structured-study-comparison-1`,
registration_sha256, stage, synthetic true, status synthetic_passed only if both
pass else failed, acceptances (exact variant map of envelopes), live_enabled false,
can_advance false, quality_evaluated false, m4 hold. No real confirmation admission,
M4 advancement, new independent judgment, causal or generalized benefit claim.

## Verification and handoff

Worker regressions cover complete screen/confirmation synthetic plans/results,
request differential and no evaluator leaks, attack bytes/raw Unicode/benign quote,
full prior-round peer retention, reordered/missing/tampered calls/requests/usage/
parsed/citation/selection/type/hash refusal, default/real refusal, strict NA/quote
anchors, complete all-call string coverage including nested payloads, raw-only and
cross-case markers, auxiliary/annotation support failures and both-variant failure.
Root adds combined fake-path and legacy-preclient-refusal tests and audit-guarded
pure API demo. Tests are synthetic plumbing evidence, not semantic model review.
Fixed-slice independent Sol Standards/Spec reviews then full core zero skips,
agent/registration/historical protocol, explicit secret/links/whitespace checks.
No browser change or formal CI/PR clearance. Next: separately scoped synthetic
executor/journal/timing integration before new live contracts and exact grants.
