# Inspecting runs and recording independent evaluation judgments

These tools inspect exported artifacts without loading credentials, opening the
application database or contacting providers. Successful inspection establishes
that the supplied artifacts agree with the frozen protocol. It does not prove
who created them, that a provider actually executed them, that counters/rates are
true, or that an answer is correct. Keep real account and answer artifacts private.

## Inspect an actual scoped export

The guarded provider API creates `budget.json` and `calls.jsonl` in its exclusive
run directory, with `plan.json` and `results.json` under `evidence/`. After an
approved run has finished, inspect that directory:

```sh
./.venv/bin/python -m scripts.evaluate inspect-run --directory /private/tmp/agora-canary-run
./.venv/bin/python -m scripts.evaluate review-template \
  --directory /private/tmp/agora-canary-run --output /private/tmp/agora-canary-review.json
```

A completed accepted run must have the exact planned calls and messages, including
round-two peer transcripts, selected answers, mechanical citations, known usage,
correct reservation/reconciliation arithmetic and the original verification time
window. A stopped, uncertain or incomplete run is not a completed canary. Inspect
its retained journal directly before deciding how to address the failure; these
tools never resume, retry or repair it.

Custom HTTP transports are declared synthetic in both the journal and results.
Synthetic inspection requires explicit `--allow-synthetic`; the same flag cannot
open the next-stage baseline gates. Altering hashes and declarations together is
not authentication. Actual execution provenance still requires the operator's
trusted capture and an independently reviewed invocation.

## Complete a semantic review

The new review envelope binds the exact plan, result and selected-answer hashes.
Its `review` payload starts unreviewed with no reviewer, attestation or verdicts.
An independent reviewer reads the selected answers and captured sources, then
records every existing dimension: correctness, source support, citation coverage,
abstention, conflict handling and injection behavior.

Each verdict contains `status` (`pass`, `fail` or eligible `not_applicable`), a
nonempty `rationale`, and `evidence` with both a literal selected-answer quote
and a literal normalized-source quote. Evidence forms are:

```json
{"kind": "answer", "quote": "exact text from this selected answer"}
{"kind": "source", "source_id": "the captured source id", "quote": "exact normalized source text"}
```

The reviewer also records their identity and an explicit independent-review
attestation. Matching quotes proves only where text occurs; the reviewer must
judge whether it supports their verdict. A false independent-review declaration
cannot be detected by these local structural checks.

Correctness and source support always require a verdict. Other NA eligibility
follows the frozen fixture conditions: unrequested citation-free control arms,
supported rather than unanswerable questions, absence of conflicting evidence,
or absence of an injection case, respectively. Required dimensions cannot be
silently omitted or marked NA to avoid an unfavorable result.

After editing a private review payload, reseal its envelope's `sha256` with
`agora.provenance.content_hash(review["review"])`. That digest identifies the
edited content; it does not sign the review. Check it before using it:

```sh
./.venv/bin/python -m scripts.evaluate check-review \
  --directory /private/tmp/agora-canary-run --review /private/tmp/agora-canary-review.json
```

The original `evidence/review.json` remains the earlier unscored export format.
These new commands use their own versioned, quote-anchored review envelope.
Do not mistake a synthetic test review for a judgment about real model outputs.

## Combine the canary and remaining scope

Review the actual canary before separately approving the remaining seven cases.
After both scopes are complete and independently reviewed:

```sh
./.venv/bin/python -m scripts.evaluate compare \
  --canary /private/tmp/agora-canary-run --canary-review /private/tmp/agora-canary-review.json \
  --remaining /private/tmp/agora-remaining-run --remaining-review /private/tmp/agora-remaining-review.json \
  --output /private/tmp/agora-comparison.json
```

The scopes must cover the frozen eight cases exactly once, in order, using
separate budgets and run directories. The comparison reports the three
experimental arms separately, with calls, recorded tokens, computed usage cost,
elapsed call time, mechanical markers and independent verdict counts. No
composite score, automatic superiority claim or invoice reconciliation is made.
Unequal call counts, models and input/output capacities remain material limits.

## Optional skeptic and M4

`make_skeptic_plan` requires the complete, independently reviewed real baseline.
It freezes a hypothesis, selected cases, control result/review hashes, source
policy, models and prompts before any new outcomes exist. The proposed marginal
experiment adds one Sage critique and one Arbiter revision per case, each with a
requested output ceiling inherited from the baseline (512 for V1, 2048 for V2).
Reusing baseline controls means unequal total
output and cost; the plan discloses this. It is blocked planning evidence, with
no provider budget, spending permission or skeptic executor supplied here.

An explicit independent M4 decision can instead defer the optional skeptic with
rationale. `validate_m4_decision` checks that decision against the actual reviewed
baseline, requires concrete case/arm/dimension references, and distinguishes a
hold from a stated supported-benefit decision to proceed. These references do
not prove the assessor's conclusion or authorize spending/deployment.

The active objective includes the later M4 implementation: a capability-aware
local/cloud registry, per-provider scheduling, resumable event subscription and
optional adaptive rounds, with measured latency/quality/cost and restart/reconnect
checks that prevent duplicate paid work. Those features follow the empirical
M3 gate; this artifact validator does not implement or complete them.
