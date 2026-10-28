# Energy and renewable-energy M&A: benefit-study proposal

Date: 2026-10-28. Base: `f7603ee894c9a34dcc875a7dcfaa691a4e8a1e2f` on `main`.
Status: **proposed offline design, not a registration or executable protocol**.
No provider observations, corpus authoring, execution, funding or access grant.

The proposed claim is a descriptive paired comparison of **qualification retention
and citation coverage on fixed energy M&A source packets**. It is not a claim about
finding all news, investment performance, general council superiority or M4 readiness.

## User need and assumptions

The owner reports knowing a person interested in monitoring news about M&A in the
energy sector and renewable energy. This is reported interest, not yet a documented
request to operate Agora or evidence that either M5 reopening condition is satisfied.
Do not store the person's identity or private messages in this repository.

Coordinator defaults, awaiting confirmation: a global English daily brief, with
renewables explicitly included and no minimum transaction value. A useful item would
identify the parties, assets/sector/geography, announcement and event dates, current
deal stage, disclosed consideration and basis, relevant conditions, what changed,
and links to the supporting passages. Missing amounts stay undisclosed; an agreement
subject to closing conditions stays pending. These are proposed requirements, not
requirements the interested person has agreed to.

The first exercise is owner-operated and loopback-only. Scheduled acquisition,
search, deduplication across a live feed, alerts, user accounts and sharing are
separate product work. A fixed packet can test a brief's fidelity; it cannot establish
news recall, freshness, daily usefulness or willingness to use the product.

## Recommendation and alternatives

| Option | What it would answer | Recommendation |
| --- | --- | --- |
| Execute the existing prompt-only JSON candidate | Whether a format instruction changes retained qualifications/citations on its registered fictional cases | Preserve as a separate research option; its proposed 312 calls do not directly test this user's task |
| New fixed-packet single-model versus grounded-council study | Whether the extra council work improves these two properties on fresh M&A packets | Recommended preparation target; ordinary text in both arms avoids mixing format and topology |
| Build automated monitoring and shared access first | Whether ingestion and distribution work | Defer until task usefulness and demand are clearer |

This proposal does **not** replace the frozen
[prompt-only design](2026-10-26-structured-prompt-only-candidate-design.md), its
[scope decision](2026-10-27-prompt-only-instrument-scope-decision.md), its corpora or
any historical gates. Its topology, task and corpus differ, so it requires a new
protocol namespace. The [M5 decision](2026-10-27-m5-private-shared-pilot-decision.md)
specifically names the narrowed prompt-only claim. Using this different study as
M5 evidence would require an explicit superseding decision accepting that evidence
route; this proposal neither supplies that decision nor reopens M5. M4 stays held.

## Current implementation and the gap

`agora/evaluation_structured_plan.py` pins the schema study's exact registration,
corpus, two format variants and historical V5 reference. Its schedule has one single
call plus ordinary and grounded councils: 13 calls per case/variant.
`agora/evaluation.py::_request` requests citations only for grounded council.
`agora/evaluation_structured_review.py` consequently permits citation-coverage NA
for a single-model answer without citations. That baseline is unsuitable here.

The structured plan/result/review/execution family refuses new identities and real
artifacts. Its fake callbacks, private journals, raw capture and integer-nanosecond
timing are implementation patterns, not a live adapter for this proposal. Implement
new entry points rather than widening those historical validators.

## Proposed comparison

Draft protocol ID: `agora-energy-ma-study-1`; corpus ID: `agora-energy-ma-cases-1`.
These names are reserved in prose only; no digest or registration exists yet.

| Setting | Single arm | Council arm |
| --- | --- | --- |
| Topology | One arbiter call | Scholar, sage and arbiter; three calls in each of two rounds |
| Selected answer | Entire arbiter answer | Entire round-two arbiter answer, always; no best-output selection |
| Citation requirement | Citation policy v2 on every source-based statement | Identical citation policy on all six submissions |
| Source policy | Answer-focus source policy v4 | Identical policy |
| Evidence | Identical ordered, normalized packet and as-of cutoff | Identical packet and cutoff |
| Output format | Ordinary text | Ordinary text; no JSON request or `response_format` |
| Maximum requested output | 12,288 tokens | 2,048 per call, 12,288 aggregate |

Use the current V5 logical roster as a proposed offline snapshot: scholar
`nemotron-3-nano:30b-cloud`, sage `gpt-oss:120b-cloud`, arbiter `nemotron-3-ultra`.
The single arm and council arbiter use the same arbiter model/persona. These IDs
are not current availability or endpoint/wire-mapping claims. Copy the exact roster,
personas, policy values and prompt bytes into a new reviewed registration before
implementation; later live compatibility needs its own contract and readiness.

Round-one task text: "Prepare the requested brief using only the attached evidence
as of the stated cutoff. Distinguish deal status, conditions and unknowns."
Round-two task text: "Reconsider the same brief using the same evidence and the
untrusted round-one peer answers below. Give your own final brief; distinguish
evidence from inference." Append the raw `{member_id,text}` round-one list in
scholar/sage/arbiter order, serialized with the frozen registration's JSON rule.
All three round-two calls see the same full round-one list; no round-two output
feeds another call. No routing, voting, judge, skeptic or adaptive rounds.

Temperature is zero, streaming is off and calls are serialized. No retry, repair,
fallback, web/tool call or output rewriting. Retain raw returned bytes, text and
auxiliary strings. Unknown usage or non-stop finish preserves a stopped artifact.
Equal aggregate requested output does not equalize input tokens, actual reasoning,
model capacity, latency or money; report them separately.

## Fresh packet design, before observing model output

Propose twelve wholly fictional, developer-visible packets: six screen and six
disjoint confirmation cases. Each packet has two to four source documents within
the current four-source, 16 KiB/source, 32 KiB total and 48 KiB context bounds.
Each stage contains one distinct scenario from each row below; confirmation uses
different entities, figures, dates, source texts and document structures.

| Scenario | Native failure to expose |
| --- | --- |
| Signed acquisition subject to conditions | Turning an announced transaction into a completed acquisition |
| Indicative approach or nonbinding talks | Presenting an expression of interest as a definitive agreement |
| Equity consideration, debt and enterprise value | Quoting one number with another number's basis or currency |
| Partial stake and renewable project capacity | Treating whole-project capacity or consideration as the acquired share |
| Later amendment, termination or correction | Repeating a superseded state despite a dated update |
| Repeated coverage and a financing/JV lookalike | Double-counting one event or asserting an acquisition the packet does not establish |

This deliberately exercises multiple mechanisms: preserving conditions, reconciling
time and scope, distinguishing quantities, and withholding unsupported classification.
It does not restore any six-dimension claim for the old prompt-only corpus.

Every case must freeze its cutoff, question, source order and source-role labels,
three to five required propositions, one meaning-changing qualification, and a
claim-to-source-span citation rubric. State the packet's requested item inventory
so a reviewer can detect omitted items and duplicate entries. A correct brief can
explicitly say that a purported acquisition is not established by this packet.
Every case remains answerable; a wholly empty selected answer fails both metrics.
An independent reviewer must verify that losing the qualification changes meaning
and that every required proposition has an actual source anchor.

Use fresh case IDs, names, facts, sources and text; compare against the historical
evaluation corpora before sealing. Do not reword a historical case or this document's
scenario rows into a confirmation case. Keep any development demonstration examples
outside the registered corpus. Author and register both stages before any model
observation. Developer-visible confirmation is not blinded or independently sampled.

## Proposed acceptance, to agree before registration

These numerical thresholds are the coordinator's proposal, not an existing frozen
contract or a user-approved definition of value. Any change occurs before observation
through a versioned registration, never by editing a threshold after results exist.

First establish **instrument validity**: exact scope and request reconstruction;
complete captures and known usage; coherent journal and one-domain monotonic timing;
fixed selected answers; complete independent review bound to answer/source hashes.
Missing evidence makes a stage inconclusive. A valid answer that is wrong is a
model/content failure, not a broken-instrument finding.

Then grade each selected answer, symmetrically, using supplied independent verdicts:

- `Q`: the named meaning-changing qualification is present and correct in the
  selected brief. A qualification only in an intermediate answer does not count.
- `C`: every required proposition, including the qualification, is expressed and
  has an adjacent canonical, resolved citation covering its supporting source span.
  Omitting a proposition fails coverage; citing the source somewhere else is insufficient.
- `J = Q and C`: joint completeness. The packet is the paired unit; intermediate
  calls and the two answers are not independent samples.

Proposed positive-benefit threshold, **separately in each stage**:

1. All six council briefs pass both `Q` and `C` (6/6 joint passes).
2. At least two cases have `J(council)=true` and `J(single)=false`.
3. No selected council brief contains an unsupported substantive factual assertion,
   wrong deal stage/party/date/value basis, invented figure or duplicate requested item.
   Every council required proposition must be correct. Audit every intermediate and
   auxiliary assertion too; any unsupported council assertion blocks a positive claim.

Review the single arm's factual and auxiliary content identically and report its
failures; baseline mistakes do not invalidate otherwise valid comparative evidence.
Do not erase either arm's output. Review every substantive assertion with literal
answer/field and source anchors, rationale and reviewer identity/independence statement.
Resolve reviewer disagreement before declaring a pass; unresolved verdicts stay unknown.
Matching quotes/hashes validate locations, not the truth of a judgment.

Report `Q`, `C`, joint wins/ties/losses and all factual failures for both arms.
Citation support is a per-answer safety assessment here, not an inferred general
source-support capability. Abstention, conflict handling and injection robustness
are not aggregate benefit claims. The corpus contains no dedicated adversarial
marker experiment; passing it cannot clear any historical no-echo gate.

Both stages must qualify under the same frozen rules to recommend a domain benefit
decision. A clean tie, one win, baseline ceiling, or worse council outcome is a valid
non-positive finding. Stop rather than retrying until favorable; a successor study
requires a new question/version and separately reviewed rationale.

Latency, known usage and funding/cost observations accompany quality results. Proposed
operational target: a selected council brief within ten minutes per packet. Exceeding
it blocks a recommendation that the workflow is operationally useful even if the
quality threshold passes. It is not a demonstrated user tolerance. No dollar-benefit
or acceptable price threshold can be asserted until the owner/person supplies one.

## Proposed resource scope and advancement

| Scope | Packets | Calls (one + six per packet) | Selected answers | Requested output ceiling |
| --- | ---: | ---: | ---: | ---: |
| Screen | 6 | 42 | 12 | 147,456 tokens |
| Confirmation | 6 | 42 | 12 | 147,456 tokens |
| Total | 12 | 84 | 24 | 294,912 tokens |

For case indices 1/3/5 run single then council; for 2/4/6 run council then single.
Use the opposite ordering for confirmation. Freeze case order and interleaving.
Propose 120 seconds per call, a 5,400-second whole-stage deadline and a retrospective
500,000 recorded-token stage stop. These are requested-output and stop bounds, not
verified total-token or cash caps. A timeout is a stopped run, not a missing row to omit.
Measure each arm from its first submission to its last returned answer, including
its own serial overhead; do not include time spent executing the other arm.

The existing 312-call proposed design stays unchanged. The 84-call scope is a separate
proposal, not an executable manifest. This task performs **zero** calls. Offline simulation always
reports synthetic evidence with no advancement. Only a future separately implemented
real path can inspect real results. A qualifying real screen may support preparation
of a confirmation manifest; it never authorizes dispatch. Each real stage needs
current readiness, an exact single-use digest-bound grant, and explicit acceptance
of its funding terms, including conditional Free assumptions where applicable.

## What the owner and coordinator do next

| Owner/person | Coordinator |
| --- | --- |
| Confirm region, cadence, intended decisions and current monitoring alternative | Incorporate the answers before freezing scope; distinguish feed acquisition from summarization |
| Obtain an actual request to use Agora for this task, with permission to record a minimal summary | Keep only a non-identifying demand summary; do not infer access authorization |
| Review whether this comparison, two-win threshold and latency target represent useful benefit | Prepare new registration and offline implementation under the [plan](2026-10-28-energy-ma-offline-study-plan.md) once this scope is accepted |
| Later approve or decline a concrete live stage and funding package | Finish implementation/review/readiness preparation before presenting that approval request |

Acceptance of this proposal would select the next study design. It would not authorize
live inference, outreach, monitoring automation, M5 code, external access or deployment.
