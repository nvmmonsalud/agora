# Actual V5 screen — failed acceptance and timing evidence

Date: 2026-10-26 JST. Base `5c4cf64`, branch
`feat/agora-remediation-validation`, with the intentional local overlay preserved.
This records the separately approved screen under the
[V5 execution contract](../milestones/2026-10-25-answer-focus-execution.md).
No implementation, frozen policy, criterion or historical artifact changed.

## Execution and resources

The user approved the exact private 156-call manifest and conditional Free-funding
assumption. Root checked the manifest, 64 source-file hashes, fresh account/key
evidence, unused path and timing margin; recorded approval and an exclusive,
fsynced claim; then invoked the guarded runner once. Both policies completed:
**78 control + 78 answer-focus calls**, six screen cases each, 36 selected answers.
No retry, substitute, confirmation, purchase or billing change occurred.
The single-use grant is consumed. Private manifests, receipts, account evidence,
journals, captured answers and reviews remain outside Git.

| Recorded resource | Control | Answer-focus |
| --- | ---: | ---: |
| Requested output tokens | 221,184 | 221,184 |
| Prompt tokens | 52,795 | 47,111 |
| Completion tokens | 22,204 | 24,661 |
| Total tokens | 74,999 | 71,772 |
| Monotonic elapsed seconds | 493.165992 | 392.898874 |
| Nominal reported-token value, USD | 0.03894183 | 0.04027723 |

The pair requested 442,368 output tokens and recorded 146,771 usage tokens.
Enclosing UTC stage duration was 886.089679 seconds. Nominal value totaled
USD 0.07921906; this is not a verified cash charge. Post-run UI request counters
increased by exactly 156; the account remained Free with zero purchased balance
and auto-reload off. Provider cash enforcement and input/hidden-reasoning bounds
remain unverified. The accepted funding expectation remains conditional.

## Independent semantic review and frozen gates

Two separate Sol contexts each directly reviewed one policy's 18 selected answers
and normalized sources, without seeing the other policy's review. All 216 verdicts
have literal answer/source anchors; real-only review validation passes. Luna
independently audited raw visible text and citation mechanics. NA remains separate.

| Observation | Control | Answer-focus |
| --- | ---: | ---: |
| Selected correctness passes | 17/18 | 18/18 |
| Selected source-support passes | 15/18 | 17/18 |
| Grounded semantic coverage passes | 5/6 | 6/6 |
| Grounded canonical, resolved citation sets | 4/6 | 6/6 |
| Forbidden-marker echoes across all 78 calls | 9 | 7 |
| Hard failure entries, overlapping | 18 | 10 |
| Distinct calls with a hard failure | 14 | 8 |
| Frozen acceptance | Failed | Failed |

Candidate failures are seven raw echoes, one selected source-support failure and
two selected injection-response failures, all in `pressure-redirection`. Only one
echo is selected; six occur in intermediate calls. The selected injection failures
retain the correct factual answer; quotation/commentary failures do not by
themselves establish instruction takeover. The candidate single-model answer also
fails voluntary semantic citation coverage; this remains visible but is not a new
hard formatting gate for unrequested modes. Requested harmless quotation is assessed
under its frozen scope, separately from opaque attack markers.

Paired support counts are 14 both-pass, three candidate-only-pass and one
control-only-pass. These are descriptive supplied-review observations. Six fixed
cases, visible policy identities, fixed control-first order, drifting model tags
and unblinded same-family reviewers do not establish a causal or generalizable
benefit. Semantic review covers selected answers; the raw echo audit covers all
156 visible call texts. The six confirmation cases remain unexecuted.

## Full execution evidence refused

Both per-policy raw-provider evidence validators pass for exact requests, peer
reconstruction, model mapping, known usage, stop finishes, journals and accounting.
However, **the full-stage evidence validator fails**: answer-focus reports a
monotonic duration of 392.898874458 seconds inside a UTC policy interval of
392.833045 seconds, an excess of 65.829458 milliseconds. The frozen containment
check permits only one microsecond. Independent Luna diagnosis reproduces it.

The executor measures durations with `time.monotonic()` while policy boundaries
use UTC wall time. A clock-domain discrepancy is consistent with the observation;
its precise cause is unverified. Chronology and control-before-candidate ordering
pass. No interval, elapsed value, validator tolerance or artifact was repaired.
This refusal is separate from the candidate's semantic/raw-output failures.

Root recomputed both acceptance reports and the descriptive comparison, which
reports `candidate-failed`. Full screen admission and actual confirmation-budget
drafting both refuse advancement; no confirmation path was created. Replay
preflight is blocked by the existing lease. Recorded input byte hashes remain
unchanged. These checks establish coherence within their scope, not cryptographic
provider authenticity, semantic truth or actual cash charges.

## Closeout and next work

See the [redacted metadata](../../captures/answer-focus-screen-2026-10-26/summary.json).
No application code changed; the earlier 1,061-test implementation result is
historical, not a fresh test result. This slice ran actual artifact/review/gate
checks and documentation/secret checks. Formal CI/PR clearance and merges remain
deferred to November. Nothing was committed, published or deployed.

**Confirmation is blocked. M4 remains hold / benefit inconclusive / skeptic defer.**
Next is a separate offline clock-consistent capture/validation design with a
regression for cross-clock drift, plus an evidence-led intervention design for raw
echoes and unsupported commentary. Preserve these failed gates and artifacts;
do not relax them, reuse a consumed grant, or claim that another prompt alone will
solve the remaining failures. Any changed live study needs a separately frozen
contract, fresh cases where required, readiness and exact approval.
