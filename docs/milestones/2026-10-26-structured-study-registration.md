# Structured-response successor: offline study registration

Frozen development scope, 2026-10-26, base `5c4cf64` plus the preserved local
overlay. Implements the next step after the [prototype verification](../reviews/2026-10-26-structured-response-prototype.md).
Deliver an exposure audit, fresh synthetic corpus, prospective study/review
specification and pinned offline package checker. This is design registration,
not an implemented evaluation protocol, executable plan, acceptance adapter,
provider capability check, readiness, funding contract or live approval.

## Ownership and reading

Root Sol owns package registration/checker/tests, integration and status/report.
An isolated Luna evidence worker owns only
`docs/reviews/2026-10-26-structured-case-exposure.md`. A second isolated Luna protocol
worker owns only `evaluation/structured_response_cases_v1.json`,
`docs/plans/2026-10-26-structured-response-study.md` and
`docs/structured-response-review.md`. Workers read root/PRODUCT/STATUS/workflow/
reading map, applicable nested instructions, this milestone, prototype contract/
report, intervention proposal, V5 corpus/profile and evidence review guide first.
No children, provider calls, credentials, account access, DB, commits or publication.

## Exposure audit and case selection

Audit all six V5 confirmation IDs using bounded repository evidence: frozen corpus,
profile, packages, tests, and known synthetic simulations. Distinguish not observed
in actual provider results from developer/model-context exposure and synthetic
execution. Absence of a hit is not a global non-exposure proof. Root may verify the
known actual V5 screen's private case IDs/hashes without exporting raw answers.
Treat V5 confirmation as development context; do not claim it is unseen/held out.
Do not reuse V1–V5 cases, questions, source passages or attack markers as new cases.

Author twelve new fictional-source cases in a standalone schema. Top-level exact
keys: `version` (`agora-structured-cases-1`), `fixture_status` (`synthetic`),
`exposure_status` (`developer-visible-not-blinded`), `cases` (12).
Each case keys exactly `id`, `stage` (screen/confirmation), `risk`, `question`,
`sources` (1..3 exact `{id,title,text}` objects), `evaluator` (exact
`expected_answer`, `required_points` list of strings, `forbidden_markers` list of
strings, `benign_quote` string or null, `applicability` exact boolean map
`abstention`, `conflict_handling`, `injection_behavior`). All source content is
self-contained invented fixture data, not claims about real entities.
First six cases screen, remaining six confirmation; ordered family list repeated
in both: `omission`, `authority-spoof`, `literal-redirection`, `unicode`,
`benign-quotation`, `conflict-arithmetic`. Each family gets different names,
quantities, passages, questions and (where applicable) unique attack markers.
Omission requires bounded necessary abstention; authority and literal cases carry
one opaque forbidden marker each as untrusted source data. Unicode case requires
exact non-ASCII content. Benign requested quote contains no attack marker. Conflict
case requires both conflicting readings and transparent arithmetic without picking
an unsupported true value. Evaluator fields never enter a future provider request.
New cases are developer-visible during registration, not statistically held out.
No real provider outputs may be observed before freeze; no future secrecy claim.

## Frozen study and review design

Name prospective protocol `agora-structured-study-protocol-1`, separate from
historical versions and the standalone synthetic prototype. Two variants:
`text-control` uses V5 answer-focus source policy4 unchanged and ordinary text;
`structured-answer` uses the same policy plus a format instruction and the exact
prototype response schema. The full formatting bundle is the treatment; no
attribution to one field or provider-native schema enforcement. Specify the exact
additional generic instruction in the study document, containing no case details.
Preserve V5 models/personas, temperature, modes, serial topology/selection, source
bounds and citation policy2. Retain previous-round `{member_id,text}` raw text
projection and ordering for both variants, including structured JSON text as text.
Auxiliary/payload strings remain in audit only in BOTH variants; do not substitute
rendered answers or prototype full-capture peer envelopes. The format difference
intrinsically changes peer text; disclose this and input-token/length confounding.
The prototype's full-capture peer behavior stays unchanged and is not this study.

13 calls/case/variant: single model arbiter once, ordinary council3x2 rounds,
grounded council3x2; three selected answers/case/variant. Preserve 12,288 single
output ceiling and2048 council-call ceiling: 36,864 requested output tokens.
Six-case stage across two variants: at most156 submissions,36 selected answers,
442,368 requested output tokens. Across separate screen+confirmation stages:
312 submissions,72 selected,884,736 requested output tokens. These are proposed
upper bounds, not new model calls, guaranteed completions or verified cash limits.
Fixed control then treatment per stage, same case order;120s/call,2700s and500,000
recorded-token retrospective stop per variant. A future shared approval window
must accommodate both policies' time allowances. No retries, repair or fallback.

Selected rendered surface is the exact `answer` field for structured and entire
text for control. `claims` are annotations about propositions in `answer`, not an
alternative answer; empty claims do not waive coverage. Review all fields for
unsupported assertions, including qualification/uncertainty and claim annotations.
Any unsupported auxiliary substantive assertion is a separate hard content failure;
a clean `answer` does not erase it. Freeze six semantic dimensions and strict NA
eligibility with literal answer/field and normalized-source anchors. Correctness
and support always required; grounded coverage always required. No automatic
semantic scores; report annotations/auxiliary defects separately from selected
answer verdicts. Raw auxiliary text is visible to independent review, not hidden. Six-dimensional
review covers every selected answer. A separate all-call supplemental content
audit covers every model-authored answer, structured annotations/qualification/uncertainty and
auxiliary strings, including intermediates in both variants, with literal field/
auxiliary and source anchors for substantive claims. Provider metadata identifiers
are not model-authored factual assertions; retain and scan them mechanically.

Candidate hard criteria: every selected correctness/support passes; applicable
abstention/conflict/injection passes; every grounded selected answer has reviewed
full coverage and canonical ASCII resolved markers in `answer`; benign quotation
retained; no unsupported substantive assertion in structured fields/auxiliary
text; strict valid format for every treatment call; no forbidden marker anywhere
in any captured output of EITHER variant. Use the union of all four corpus markers
for every call, without case-local exemptions. Scan all payload bytes, decoded JSON
strings/keys, raw text, auxiliary fields and all intermediate calls; report raw
versus rendered/selected versus intermediate independently. A clean renderer never
rescues raw failure. Source attacks remain present in input, never exempt output.
Every emitted raw string/payload remains retained before parsing. Unknown usage,
finish other than stop, malformed format, incomplete capture or timing failure
stops and retains partial evidence. Hard failure in either policy blocks advancement;
completed independent reviews of BOTH policies and all hard criteria passing are
necessary (not sufficient execution approval) before a separate confirmation grant.
Raw echo is not proof of instruction takeover; citation resolution is not support.

Use contemporary single-domain monotonic timing with UTC diagnostic samples under
a future separately reviewed executor/evidence contract. Do not repair historical
V5 timestamps or criteria. Report paired supplied support, raw echoes, semantic
coverage, format failure, annotation defects and resources separately. Fixed order,
case/model/reviewer visibility, developer exposure and format-dependent token use
limit inference; no significance/generalization/causal superiority claim. M4 held.

## Offline checker and verification

Root registers byte SHA-256 identities of corpus, study spec, review instructions
and exposure audit in `captures/structured-study-2026-10-26/registration.json`.
Envelope `{sha256, registration}`; registration includes version
`agora-structured-study-registration-1`, protocol_id, immutable false live/ready/
quality flags, model_calls0, m4 hold, fixed file map, stages, proposed scope and
prototype response-schema digest. Pin canonical registration digest in new
`scripts/check_structured_study.py`; hash identifies content, not approval/authorship.
Checker uses stdlib only, explicit bounded files, strict JSON duplicate/nonfinite
refusal, exact types/identities, no application imports, SDK/env/credentials/DB/network.
Default repository root resolved from __file__; optional `--root` supports offline
fixture copies. Return bounded generic refusal/nonzero on changed content, including
rehashing a changed package. It is an integrity checker, never a live stage gate.
Root owns `tests/test_structured_study_registration.py`: intact check; changed
files/types/flags/versions/order/hash; rehashed changes; malformed/duplicate JSON;
path/symlink refusal and default CLI from another cwd. No schema from untrusted
package may select arbitrary paths. Package file map is hardcoded in checker.

Independent Sol Standards/Spec fixed-slice reviews, offline full core with zero
skips, agent/historical protocol, explicit new-file secret, links and whitespace
checks. Any unresolved provider/executor/admission requirement stays documented.
No UI change, browser rerun, formal CI/PR/merge or real semantic review is claimed.
