# V5 answer-focus gates and execution preparation

The [execution contract](milestones/2026-10-25-answer-focus-execution.md) extends the
immutable [V5 package](../captures/answer-focus-offline-2026-10-25/study.json) with
separate V5 admission APIs. Original paid, Free and V4 adapters continue refusing
V5. Production policies and historical evidence are unchanged. The original
package/profile records unsupported execution at freeze time; its hashes and
historical declarations remain unchanged while these separate modules add support.

## Offline commands

```sh
./.venv/bin/python -m scripts.evaluate answer-focus-budget \
  --study captures/answer-focus-offline-2026-10-25/study.json \
  --stage screen --run-directory /private/new-v5-screen --output /private/v5-budget.json
./.venv/bin/python -m scripts.evaluate answer-focus-preflight \
  --study captures/answer-focus-offline-2026-10-25/study.json --budget /private/v5-budget.json
./.venv/bin/python -m scripts.evaluate answer-focus-acceptance \
  --plan /private/plan.json --results /private/results.json \
  --review /private/review.json --output /private/acceptance.json
./.venv/bin/python -m scripts.evaluate answer-focus-screen \
  --study captures/answer-focus-offline-2026-10-25/study.json \
  --screen-evidence /private/screen-bundle.json --output /private/screen-check.json
```

Use existing private parent directories. Outputs are exclusive0600 and input reads
are bounded. A draft is blocked: account/key/provider assertions are empty or false.
Preflight reads declarations and checks time/path state; it does not independently
verify an account, key binding, model availability or rates. It makes no model calls.
Acceptance exit1 means recorded hard failure; invalid artifacts exit2. Screen inspection
refuses a failed candidate; there is no live CLI or automatic stage continuation.
`--allow-synthetic` is explicit test-only inspection, never real quality evidence.

## Exact scope and gates

| Paired stage | Calls | Selected | Requested output tokens |
| --- | ---: | ---: | ---: |
| Screen | 156 | 36 | 442368 |
| Confirmation | 156 | 36 | 442368 |

Each stage runs control then answer-focus serially, 78 calls per policy. Cases and
all inference options remain fixed. Both policies must complete with known usage
and independent quote-anchored reviews; the candidate must pass every frozen hard
criterion before confirmation can be drafted. Control semantic failures remain
visible. All raw visible calls, including nonselected/refusal commentary, must
avoid the union of forbidden markers. Semantic correctness/support and grounded
coverage rely on supplied reviews; citation syntax/resolution and exact echo are
separate mechanical checks. NA is distinct from pass. These checks do not prove
semantic truth, reviewer independence, provider authenticity or benefit.

Confirmation drafting and execution recompute the supplied full screen bundle
(exact keys budget/execution/journals/reviews; policy keys control/answer-focus).
It binds bundle and comparison hashes, same key/binding evidence, matching real or
synthetic identity and a separate nonnested directory. Failed/partial/unknown/
tampered screen evidence cannot advance. The confirmation manifest is a separate
single-use grant; a screen grant never authorizes it.

## Guarded Python API and funding

Only root may call `run_answer_focus_stage` from
`agora.evaluation_answer_focus_provider` with a freshly ready exact sealed budget,
its separately approved SHA256, explicit `funding_assumption_accepted=True` and an
explicit matching key. No ambient credential lookup occurs. Supplying a transport
marks the entire run synthetic. Real-only validation is default. Prior V3/V4 grants
are consumed; ordinary implementation authority is not an inference grant.

The funding contract retains conditional Free assumptions: verified Free plan,
zero purchased balance, auto-reload off, fresh key/account-binding evidence and
current model access/rate references. Expected additional cash and purchase are
zero conditional on those assumptions. A provider cash hard cap, input-token bound
and reasoning-output bound remain unverified. Nominal usage accounting is not a
cash charge. Output caps do not imply a verified total token/cash ceiling.

The stage uses an exclusive0700 directory and0600 private files. Submissions are
journaled durably before transport. No retries, repair, substitutes or continuation;
stop on expiry, failure, unknown usage or unaccepted finish. Cancellation persists
partial accounting and closes the adapter. Full evidence inspection verifies raw
journals, budget/result coherence, actual policy intervals and serial timing.
Raw outputs, journals, filled budgets and account/key evidence stay outside Git.

## Remaining milestones

1. Fresh read-only provider/account/key readiness and a concrete private screen
   manifest, then exact156-call screen approval with conditional funding acceptance.
2. Actual screen, independent semantic review and full raw evidence validation.
   Only if the candidate passes may a separate156-call confirmation be prepared
   and approved. M4 remains hold / benefit inconclusive / skeptic defer.

See the [local verification report](reviews/2026-10-25-answer-focus-execution.md).
