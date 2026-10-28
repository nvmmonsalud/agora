# Energy M&A study: offline implementation contract

Date: 2026-10-28. Base: `f7603ee894c9a34dcc875a7dcfaa691a4e8a1e2f` plus the preserved
five-document preparation overlay. Integration branch: `feat/agora-energy-ma-offline`.

The owner instructed: "Proceed on your side then I'll ask the person." This selects
the [proposal](../plans/2026-10-28-energy-ma-benefit-study-proposal.md) and
[implementation plan](../plans/2026-10-28-energy-ma-offline-study-plan.md) for offline
implementation with their proposed defaults. The proposal remains a historical
preparation document; the person's actual requirements and desire for access are
still unverified. This contract grants no provider execution, paid spend or sharing.

## Scope

Implement a separate `agora-energy-ma-study-1` family with twelve fresh fictional,
developer-visible packets, six screen and six confirmation. Compare one arbiter
call with a grounded council of three members over two rounds. Both arms receive
identical evidence/cutoff, source policy v4 and citation policy v2; all council
submissions request citations. Use ordinary text, raw round-one peers, deterministic
selection, counterbalanced arm ordering and no retries. Preserve original raw output.

Per packet: seven submissions, two selected answers, 24,576 requested output tokens
(12,288 single, six times 2,048 council). Each stage: 42 submissions, twelve selections,
147,456 requested output tokens. Both stages total 84 submissions and 294,912 requested
output tokens. These describe offline plan construction, not an executable live scope.
Limits: 120 seconds/call, 5,400 seconds/stage, retrospective 500,000 recorded tokens.

The selected single answer is its arbiter output; the council answer is always its
round-two arbiter output. The proposed logical models/personas and all source,
citation, prompt, source-order, grading and schedule values are frozen into a new
registration. No current endpoint support or wire-model mapping is claimed.

## Acceptance and evidence

Independent supplied review records qualification retention (`Q`), required-proposition
citation coverage (`C`) and `J = Q and C` for each selected answer. Every stage requires
six council joint passes and at least two joint wins over the single arm for a positive
descriptive finding. Unsupported council assertions, including intermediate/auxiliary
claims, block a positive finding. Review the baseline equally; its factual mistakes
remain comparative data, not invalid-instrument findings. A ten-minute council limit
is a separate proposed operational target. These are accepted offline criteria, not
demonstrated user tolerance, affordability or benefit.

Result and review identities must reconstruct complete requests, selections, raw
captures, usage, citations and literal answer/source anchors. Capture/journal/timing
failures refuse completion. No helper creates semantic pass judgments. Quote matches
and attestations do not prove support or independence. Synthetic fixture verdicts are
explicitly invented plumbing and cannot count as an actual semantic review.

Pure plan/result/review APIs and a fake-only durable runner are in scope. Its journals
use exclusive private directories/files and preserve raw outcomes before parsing.
One integer-nanosecond monotonic domain owns timing; UTC samples are diagnostic.
Stopped/partial artifacts remain available but cannot be passed off as completed.
Disk failure cannot promise persistence. Callbacks are trusted code, not a sandbox.

Every synthetic inspection needs literal opt-in and refuses real-declared artifacts.
Reports retain `can_advance: false`, `live_enabled: false`, `ready: false`,
`quality_evaluated: false`, and `m4: hold`, even when fake supplied verdicts pass.
No old funding or execution API is extended to recognize this new protocol.

### Shared artifact conventions

Case documents carry a fictional source ID, role, publication date and text; all
source metadata needed to interpret the packet and the case cutoff must reach
both arms identically. Evaluation fields and the expected item inventory stay out
of requests. Required propositions and the named qualification use unique exact
quotes in normalized named source text; the qualification names one required
proposition. Mechanical anchoring is not semantic support.

Completed call rows are exactly `{id, request, response, usage, elapsed_ns}`.
`response` uses the existing pure `capture_response` envelope: fake raw body bytes,
text, auxiliary strings and finish reason, with their hashes and explicit synthetic
label. This is generic capture reuse, not use of the old schema parser or result
acceptance. Body bytes must decode as a strict JSON object; review inventories its
string values/keys as well as returned text and auxiliary strings. Keep the full
capture, including strings that differ from the selected answer.

Known usage has exact nonnegative integer `prompt_tokens`, `completion_tokens` and
`total_tokens`, with the latter equal to their sum. Per-call requested output caps
and positive integer elapsed nanoseconds are checked against the registered limits.
A completed empty text answer is valid captured data that fails Q/C, not an excuse
to remove the case or fabricate an answer quote. Its review identifies the empty
field explicitly and anchors the omitted required information in source text.

The request builder checks peer shape/order and preserves supplied raw text; it
has no prior-capture input with which to authenticate that text. Result validation
reconstructs peers from earlier captured calls and checks the resulting request.
Likewise, supplied per-call durations are only a lower bound on arm duration: they
cannot establish the ten-minute target without the runner's full arm intervals,
including serial overhead. Evidence inspection derives those intervals separately.

Review forms start with null verdicts. Every selected required proposition and
qualification needs a supplied pass/fail decision and rationale with literal answer
and source anchors; absence uses an explicit missing/empty designation rather than
an invented quote. Each captured string is classified, and every declared factual
assertion needs its own verdict and anchors. Validators check complete inventories,
types, identities and anchor locations; they do not certify truthful classification,
entailment, coverage or reviewer independence. A supplied claim classification or
semantic grade can be wrong even when the structural validator accepts it.
For the all-call factual audit, a source anchor may explicitly identify the prepared
source's text or name field: role/publication metadata is supplied in that name.
Required-proposition/qualification anchors and canonical citation coverage remain
bound to the registered text spans; source metadata cannot replace them.

## Ownership, integration and verification

Root coordinates, owns this contract, guides/indexes, integration fixtures/reports and
final combined checks. Bounded Luna workers own the plan's protocol, evidence and
execution files in isolated worktrees. Freeze interfaces before dependent work;
root alone copies reviewed owned files into the integration branch. No worker commits,
publishes or spawns children. Preserve the existing dirty preparation overlay.

Read root/CLAUDE/PRODUCT/status/workflow/reading-map, the proposal/plan/preparation
review, this milestone and all governing backend/evaluation/scripts/tests instructions.
Use test-first behavior regressions and local fake providers/disposable stores. Retain
the common test setup. Node must run JavaScript checks in the full core suite.

Run focused new suites, new and historical registration checkers, full offline core
with JUnit skip rejection, agent/evaluation/security/whitespace checks and separate
local Standards and Spec reviews on the fixed integrated diff. The Spec review also
reads the actual twelve fictional cases for meaningful qualifications and grounded
rubrics. No UI change requires new browser journeys; report them unrun if not executed.
Hosted/formal checks are separate evidence and must not be described as passed here.

## Durable exclusions

Historical V1–V5, schema-study and prompt-only designs/corpora/digests/validators/gates
remain unchanged. This study's developer-visible fictional packets cannot establish
real news recall, freshness, investment performance or broad council capability.
Live news acquisition, scraping, delivery, production scheduling, credentials, billing,
live DB operations, provider calls, outreach, external access, deployment and M5
implementation are outside scope. Commits/publication require separate task authority.

M4 stays held. The M5 deferral remains in force; using this new task-specific study
as its evidence route requires a future explicit superseding decision. Real execution
would need separate route/provenance/admission/funding/evidence implementation,
current readiness and a fresh exact single-use grant for each stage. Fake success
does not authorize any part of that work or a confirmation run.
