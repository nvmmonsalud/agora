# M3.3 — Versioned reasoning-aware output headroom

Dependency: PR #14 at `f8ecb37`. An actual V1 canary stopped after two attempts:
its selected single-model answer completed, then a council call exhausted its
512-token completion allowance with no visible final content. The stopped scope
is not a completed canary; its eleven unused attempts are not a retry allowance.
Do not commit the real outputs, private account evidence or private budgets.
Any V2 inference requires a fresh exact scope/digest/funding approval.

The active objective remains actual reviewed canary and remaining experiment,
then the optional skeptic decision and full M4 implementation after its evidence
gate. Offline acceptance of this slice does not complete that objective. Formal
PR reviews/CI remain deferred until November; run focused local checks only.

## Frozen protocol and historical compatibility (worker A)

`agora/evaluation.py` supports explicit `agora-evaluation-1` and
`agora-evaluation-2` plans. `make_plan(..., protocol_version=VERSION)` retains V1
as its default. `VERSION` stays V1; expose a named V2 constant. V1 envelopes must
regenerate byte-for-byte identically, including their existing default timeout
number types, protocol fields, limits and limitations. Validation must select
an exact supported protocol from the stored version and reject rehashed drift.
Never upgrade a stored V1 plan or rewrite an existing result.

V2 preserves the exact eight cases, source boundary, three arms, three members,
two council rounds, final Arbiter selection, fixed order and 13 calls per case.
Ordinary and grounded arms continue to differ only by the citation instruction.
Routing/voting/judging/skeptic/retries remain disabled.

V2 differs explicitly:

- Council calls request 2048 completion tokens each. The single Arbiter requests
  12288, equal to six council calls' aggregate requested allowance. Per case:
  36864 requested output; one-case canary 36864; seven-case remaining 258048;
  full eight-case experiment 294912. This equalizes requested output, not input,
  actual reasoning, capacity, latency, cash or quality.
- Freeze `reasoning_policy: provider-default` without adding speculative per-model
  off controls. Official compatibility docs support reasoning controls, but the
  checked model/cloud evidence does not establish reliable disablement for all
  three exact IDs. Do not claim thinking is disabled or visible-only ceilings.
- Freeze `finish_policy: require-stop`. V2 accepts a final answer only with exact
  `finish_reason: stop`; length exhaustion and unknown finish states stop rather
  than becoming selected answers. V1 retains its earlier finish handling.
- Default call timeout is 120 seconds, batch timeout 2700 seconds and retrospective
  recorded-token stop 500000. Existing configurable timeout ceilings remain 120
  and 3600 seconds. Request/answer byte bounds remain unchanged. These are
  explicit resource authorization/stop limits, not a prediction or completion
  guarantee. The prior two-call timing does not establish all models' latency.
  Inspect the actual V2 canary before approving the remaining scope; disclose
  projected duration/cutoff risk rather than silently extending a running batch.

The API may use `None` timeout defaults internally to select per-version defaults,
provided the resulting V1 default plan is exactly unchanged. `_request` derives
output limits from the validated plan; request fields otherwise remain unchanged.
Expose offline `plan --protocol-version` with explicit supported choices.

`evaluation_free_budget.py` adds `agora-free-quota-budget-2` paired strictly with
Plan V2. Preserve V1 schema/default/case/output validation and old saved budgets.
V2's output field ceiling allows the exact derived counts above; derive scope
maxima from the validated protocol, not old hardcoded 9216-per-case values.
All account/key/consent/expiry gates and immutable unknown disclosures remain.
`draft_free_budget` chooses the matching schema from the plan; sealed V1/V2
budgets must reject crossed protocol versions, tampered scopes/caps and JSON
aliases. The paid-credit budget remains V1-only; add an explicit refusal for an
unsupported V2 plan before path/client access rather than silently weakening its
caps, rates or counter contract.

Worker A owns `evaluation.py`, `evaluation_free_budget.py`, the narrow paid
budget version refusal in `evaluation_budget.py`, `scripts/evaluate.py` protocol
selection, and new `tests/test_evaluation_v2.py`. Worker B does not edit these.

## Failed-answer usage bridge and finish policy (worker B)

Create `agora/evaluation_failures.py` with `EvaluationAnswerFailure`: a sanitized
finite reason plus optional validated token counts exposed as `prompt_tokens`,
`completion_tokens`, `total_tokens`. No provider error strings, credentials or
reasoning text enter the exception. Reasons are finite constants for invalid
answer, empty final answer, empty final at output limit, length-truncated answer,
unexpected finish reason, response too large and reported output overrun. Invalid
or unknown counts remain unknown rather than becoming zero. Do not represent a
failed answer as a successful `Completion`.

In `evaluation_free_provider.py`, valid reported usage is durably retained and
nominally valued even when the final answer is invalid/truncated. For V2:

- `finish_reason: length` and no content => `empty_final_at_output_limit`.
- `finish_reason: length` and nonempty content => `length_truncated_answer`.
- A finish reason other than exact `stop` => `unexpected_finish_reason`.
- Empty content with stop => `empty_final_answer`.

Keep the existing V1 failure/finish behavior except accurate reporting of known
failed-call usage. Preserve the bounded full provider response in the private
journal for forensics; never insert partial/truncated text into selected answers
or display hidden reasoning as a final answer. Unknown usage, quotas, redirects,
errors and cancellation still stop, without retries. Add permitted max_tokens
from the validated plan version rather than one shared hardcoded set. The paid
provider implementation is unchanged.

Worker B owns `evaluation_failures.py`, `evaluation_free_provider.py`, and new
`tests/test_evaluation_answer_failures.py`. Its exception interface is frozen so
worker A can add the following harness handling in `evaluation.py`:

Catch `EvaluationAnswerFailure` before generic adapter errors. Validate and store
its known usage, increment recorded totals, set provider/synthetic usage source,
keep the submitted call failed, leave its final text/selected answer unavailable,
and store only the finite failure reason. If counts are unknown/invalid, retain
unknown usage and its gap. A failed submitted call remains counted as submitted;
pre-submission refusals remain zero calls. Historical stored V1 usage is never
reconciled by editing old artifacts.

## Integration acceptance (orchestrator)

Extend explicit Free manifest dispatch for budget V2; completed evidence must
reconstruct V1 or V2 requests and enforce the matching V2 finish policy. Actual
canary-review/remaining bindings require the same exact plan version/digest.
Free comparison/preregistration keeps nominal consumption separate from cash and
retains unknown input/reasoning cost bounds. Update docs with the new explicit
resource ceilings and preserve V1 historical documentation as such.

Use synthetic transports/fixtures only. Verify the historical V1 default digest,
V1/V2 plan and budget round trips, crossed versions and rehashed cap mutations,
request ceilings/aggregate parity, V2 length/empty/unknown finish stops with known
usage preserved, V1 finish compatibility, no partial selected answer, accurate
submitted/recorded/gap totals, unknown-usage behavior, and complete fake V2
13+91 scopes with independent review and inspection/comparison. No actual calls,
account reads, key reads, retries, approval reuse or code publication in workers.
