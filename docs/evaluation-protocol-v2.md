# Reasoning-aware evaluation protocol V2

V1 remains available for historical validation. Its default plan digest and stored
artifacts are unchanged. V2 is an explicit new experiment proposal; it does not
resume a stopped V1 scope or reuse unused attempts from an earlier approval.

The observed failure motivating V2 was an empty final answer when a thinking
model reached a small completion allowance. The source question was answerable;
more output headroom is an engineering response to that failure, not evidence
that V2 will complete, improve quality or avoid quota exhaustion.

| Resource or policy | V1 | V2 |
| --- | --- | --- |
| Single-model requested output | 3072 | 12288 |
| Each council call requested output | 512 | 2048 |
| Each arm's aggregate output per case | 3072 | 12288 |
| Canary requested output, 13 calls | 9216 | 36864 |
| Remaining requested output, 91 calls | 64512 | 258048 |
| Full eight-case requested output | 73728 | 294912 |
| Default per-call timeout | 30 seconds | 120 seconds |
| Default batch timeout | 600 seconds | 2700 seconds |
| Retrospective recorded-token stop | 100000 | 500000 |
| Finish handling | Earlier behavior retained | Exact `stop` required |

The cases, models, source boundary, three arms, two council rounds and final
Arbiter selection stay fixed. Ordinary and grounded arms continue to differ only
by citation instruction. Equal aggregate requested output does not equalize
input, actual reasoning, per-answer capacity, latency, cash or quality.

V2 keeps provider-default reasoning. Official
[OpenAI compatibility documentation](https://docs.ollama.com/api/openai-compatibility)
accepts reasoning controls but describes model-dependent behavior and fallback to
defaults. Checked [Nano](https://ollama.com/library/nemotron-3-nano) and
[Ultra](https://ollama.com/library/nemotron-3-ultra) materials do not establish
reliable cloud disablement for both exact identifiers. No thinking-off or
visible-output-only guarantee is assumed.

## Prepare V2 explicitly

```sh
./.venv/bin/python -m scripts.evaluate plan --protocol-version agora-evaluation-2 \
  --output /private/tmp/agora-v2-plan.json
./.venv/bin/python -m scripts.evaluate free-budget --plan /private/tmp/agora-v2-plan.json \
  --stage canary --run-directory /private/tmp/agora-v2-canary-run \
  --output /private/tmp/agora-v2-canary-budget.json
```

`make_plan(..., protocol_version=VERSION_V2)` is the equivalent Python API.
Unspecified version still means V1. V2 pairs with `agora-free-quota-budget-2`;
crossed V1/V2 plans and budgets are rejected. The paid-credit adapter remains
V1-only and retains its accounting requirements.

The Free-quota contract still requires fresh private funding/key evidence and
exact approval of its conditional funding assumption. The larger requested
output, longer wall-time limits and retrospective token stop must be part of the
new concrete approval. No new inference is authorized by creating this plan.
See [conditional Free execution](free-quota-execution.md).

## Finish failures and usage

V2 never selects a length-truncated fragment as a final answer. Empty content at
`length` stops as `empty_final_at_output_limit`; visible content at `length`
stops as `length_truncated_answer`; unknown finish states stop separately. The
private journal retains bounded provider evidence for diagnosis. Hidden reasoning
is not substituted for a visible answer.

When reported usage is valid but an answer fails, the submitted call remains
failed and its usage still contributes to recorded totals. Its final answer and
selection stay unavailable. Unknown usage remains a gap. This improves future
failed-run accounting without rewriting any historical result or implying that
recorded tokens equal an invoice or all billable hidden consumption.

## Approving the remaining scope

A complete independently reviewed V2 canary must precede the 91-call proposal.
Use its actual per-model timings and usage to explain remaining-scope resource
and cutoff risks. Two historical calls or nominal token rates cannot predict the
full experiment. Bounds can still stop the scope; there is no automatic retry,
resume or in-flight extension. A different plan or larger limit requires a new
reviewed proposal and exact approval.

The optional skeptic proposal inherits the baseline's council-call output
headroom. Free-baseline token-derived cost bounds remain unknown. Actual
independent semantic review and the later full M4 implementation remain separate
goal requirements; synthetic V2 tests satisfy neither.
