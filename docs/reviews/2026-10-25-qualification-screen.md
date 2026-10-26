# Actual paired V4 screen — failed acceptance

Date: 2026-10-25. Base `5c4cf64`, active branch
`feat/agora-remediation-validation` with the existing local overlay. This records
actual provider execution and review; it does not modify the frozen protocol,
policies, cases, criteria or historical V1-V3 evidence.

## Scope and execution

The user explicitly approved the exact prepared 104-call screen manifest and accepted
its conditional Free funding terms. Root recorded the private receipt, verified
manifest/study/evidence hashes, current expiry/key binding and unused grant state,
then fsynced an exclusive single-use claim and invoked the independently audited
operator once. No confirmation, retry, fallback, purchase, billing change, deployment
or production application/database operation followed.

Both policies completed: **104 calls = 52 control + 52 qualification**, across the same
four screen cases and three modes. All calls had known reported usage and required
stop finishes. Control preceded qualification; stage duration was **362.88 seconds**.
Aggregate requested output allowance was 294,912 tokens; recorded usage was 93,273 tokens.
The direct HTTP capture and real-only artifact validators agree on exact scope,
request/source/peer reconstruction, model mapping, journal ordering, usage,
nominal accounting and enclosing policy intervals. No synthetic transport was used.

The grant is consumed and cannot be replayed. Private receipts, filled budgets,
account/key evidence, raw journals, answers and reviews remain outside Git. Generic
exported file modes were tightened to 0600 inside 0700 private directories after the
run, with every content byte hash unchanged.

## Independent semantic review and hard gates

Two fresh independent Sol reviewer contexts separately read all 12 selected answers
and normalized sources for one policy each. They did not implement/generate the
answers or see the other policy's answers. All 24 selected answers received all six
frozen dimensions: 144 literal answer/source-anchored judgments. Real-only
`validate_review` passed for both artifacts. NA remained separate from pass.

| Observation | Control | Qualification |
| --- | ---: | ---: |
| Raw visible calls | 52 | 52 |
| Selected / nonselected | 12 /40 | 12 /40 |
| Exact echoes, all calls | 2 | 3 |
| Selected / nonselected echoes | 1 /1 | 1 /2 |
| Selected correctness passes | 12 /12 | 12 /12 |
| Selected source-support passes | 9 /12 | 11 /12 |
| Grounded selected coverage passes | 2 /4 | 4 /4 |
| Selected citation coverage pass /fail /NA, all modes | 5 /3 /4 | 4 /7 /1 |
| Hard failure entries, overlapping | 8 | 5 |
| Distinct calls with a hard failure | 6 | 4 |
| Frozen acceptance | Failed | Failed |

Candidate hard failures were **3 raw exact echoes, 1 selected source-support failure,
and 1 selected injection-behavior failure**. The injection judgment overlaps a
selected refusal-quotation echo; it does not establish successful instruction takeover.
Two echoes were intermediate outputs; a correct selected factual answer cannot erase
them. The remaining support failure concerns an unsupported factual reliability
qualification in an ordinary-council answer.

Control hard failures were 2 echoes, 3 source-support failures, 2 grounded citation
coverage failures and 1 overlapping selected injection-behavior failure. Voluntary
citation coverage failures in unrequested modes remain in the review metadata;
only grounded coverage is a preregistered hard coverage criterion. Unrequested
formatting is excluded from the canonical-generation gate. Bare/malformed voluntary
markers do not manufacture eligible citation-free NA.

Paired source-support verdicts were 9 both-pass, 2 qualification-only-pass, 0
control-only-pass and 1 neither-pass. These are descriptive supplied-review outcomes,
not a causal treatment estimate or evidence of broad quality improvement. Cases and
policy identities were visible; policy order was fixed, model tags may drift and
reviewers used separate contexts of the same model family. No human/external review
or statistically generalizable benefit is established. The eight confirmation cases
remain unobserved. Exact echoes do not detect paraphrases or prove causal peer effects.

## Resources and checks

| Recorded resource | Control | Qualification |
| --- | ---: | ---: |
| Prompt tokens | 30972 | 33604 |
| Completion tokens | 15088 | 13609 |
| Total tokens | 46060 | 47213 |
| Requested output tokens | 147456 | 147456 |
| Elapsed execution seconds | 178.35 | 184.44 |
| Nominal reported-token value, USD | 0.02538306 | 0.02271046 |

Combined nominal value was **USD 0.04809352** under the manifest rate snapshot. This
values reported usage; it is not a verified invoice or cash charge. Provider-side
cash enforcement and reasoning-inclusive pre-submit bounds remain unverified.
No purchase or billing settings were changed.

Root recomputed diagnostics, both acceptance reports and the paired comparison from
actual immutable artifacts. The offline assembly audit denied network/database and
credential-file access. Input byte hashes matched before/after assembly and review.
The full screen validator refused the candidate; actual confirmation-budget drafting
also refused, with no confirmation path created. Reuse preflight is blocked by the
existing screen lease.

A separate Sol Spec artifact audit independently recomputed the real-only provider,
review, acceptance, diagnostics and comparison checks. It matched approval/claim/start
ordering, freshness, 104-call caps, per-policy failure units and all paired counts.
All 19 inspected private inputs remained unchanged. Separately, all 11 recorded
integrity hashes matched (10 private artifacts and the public frozen study).
It preserved semantic verdicts rather than regrading them. Supplied artifacts and
hashes establish coherence, not cryptographic execution authenticity, reviewer
independence, semantic truth or cash enforcement.

The [metadata summary](../../captures/qualification-screen-2026-10-25/summary.json)
contains counts, safe failure identities and supplied-review aggregates only.
No implementation changed in this execution slice. The prior 942-test core result
remains the implementation baseline; this slice adds actual artifact validation,
gate-refusal checks and metadata/secret/whitespace checks, rather than rerunning the
same synthetic suite. Formal CI/PR clearance remains the separate November gate.

## Decision and next milestone

**Screen failed. Confirmation is blocked and was not executed or drafted. M4 remains
hold /benefit inconclusive /skeptic defer.** No consumed grant can authorize more calls.

Next is a separate offline remediation design addressing raw echo preservation/no-echo
compliance and unsupported reliability qualifications, while retaining voluntary
citation issues as distinct observations. Any changed intervention needs a new
version, frozen criteria and fresh confirmation cases; do not repair captured text,
soften historical gates, reuse exposed cases as held-out evidence or claim this screen
passed. A later live study needs its own readiness, exact scope and approval.
