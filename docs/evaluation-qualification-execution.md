# Paired qualification execution preparation

The [execution contract](milestones/2026-10-25-qualification-execution.md) adds a
separate guarded Python API for the frozen [qualification study](evaluation-qualification.md).
The original paid and Free APIs still refuse V4. Production policies, V1-V3 identities,
raw historical evidence and M4 hold are unchanged. Implementation is not a live grant.

## Offline commands

```sh
./.venv/bin/python -m scripts.evaluate qualification-budget \
  --study captures/qualification-candidate-2026-10-25/study.json \
  --stage screen --run-directory /private/new-screen \
  --output /private/screen-budget.json
./.venv/bin/python -m scripts.evaluate qualification-preflight \
  --study captures/qualification-candidate-2026-10-25/study.json \
  --budget /private/screen-budget.json
```

These commands inspect only explicitly named bounded JSON inputs. They do not read
keys, inspect an account, construct a provider client or perform inference. Outputs
are exclusive 0600 JSON. Drafts are blocked; declarations and seal hashes are neither
proof nor approval. Filled budgets, account/key evidence and raw journals stay private.

A screen grant covers exactly **104 calls and 294,912 requested output tokens** across
both policies: control52 then qualification52. Confirmation is a separate grant for
**208 calls and 589,824 requested output tokens**: control104 then qualification104.
Both retain the registered models/options, serial execution, provider-default reasoning,
required stop, zero retries and existing byte/time/retrospective usage limits. Requests,
actual input/hidden reasoning, latency and cash are not equalized or guaranteed bounded.

## Readiness and approval

The exact paired manifest binds the frozen study, both plans, stage IDs, child quotas,
endpoint, model mapping and nominal rates, canonical new stage path, UTC expiry,
account/key binding, evidence references and the fixed conditional Free funding
assumption. Fresh observations must establish Free mode, zero purchased balance,
auto-reload off, starter access and nominal rates. Verification must precede execution,
expire within an hour and remain fresh through both policies. The explicit supplied
key must match its bound hash; no ambient credentials are discovered.

Approval must identify the concrete manifest digest, stage and maximum calls, and
explicitly accept the conditional funding assumption. No additional cash is expected
under that prepaid interpretation; provider-side fallback/overdraft behavior, an actual
cash hard cap and reasoning-inclusive pre-submit token bounds are unverified. Nominal
reported-token usage is not a verified bill. No purchase, subscription or billing
change is permitted. Never set verification flags to make a blocked draft appear ready.

## Trusted Python execution boundary

`run_qualification_stage(study,budget,approval_sha256=...,funding_assumption_accepted=...,
api_key=...,transport=None,screen_evidence=None)` is in
`agora/evaluation_qualification_provider.py`. There is no live CLI command.
Only the root operator invokes direct transport after the exact fresh grant. A supplied
test transport makes the whole stage synthetic and cannot satisfy a direct live prior.
The API validates all gates before the stage lease or HTTP client. A single exclusive
0700 stage directory consumes the grant across both policies. Existing or raced paths
refuse; failed/stopped/cancelled stages cannot be resumed, replayed or retried.

Every child request uses the shared Free transport's fsynced submission record before
HTTP. Private journals retain raw replies, including failed answers and known/unknown
usage. Results never silently substitute a success. Any transport/finish/usage failure
stops; an incomplete control prevents qualification starting. Cancellation closes the
client and retains private partial journals and a stopped stage summary. Successful
responses and original evidence are exported unchanged. The sealed execution record
binds paired counts, results, stage and per-policy intervals through finalization/client
close; completed intervals must enclose reported durations and remain serial.

## Completed evidence and confirmation

`validate_qualification_execution` checks both complete provider journals/results,
exact scope, funding/key/plan bindings, usage/nominal accounting, synthetic labels,
paired caps and policy timing. It establishes supplied artifact coherence, never
execution authenticity, reviewer independence, semantic truth or funding certainty.

The screen bundle has exactly `budget`, `execution`, `journals`, `reviews`.
`journals` and `reviews` each map `control` and `qualification` to their raw respective
artifacts. Every selected answer receives an independent quote-anchored review.
`validate_qualification_screen` recomputes both transport evidence and the frozen
stage acceptance. Control semantic failures remain visible; the candidate must pass
all hard screen criteria. Raw all-call echoes, selected grounded syntax/resolution and
semantic support/coverage remain separate.

A confirmation draft requires the entire valid screen bundle; use explicit
`--screen-evidence` (bounded JSON) and `--allow-synthetic` only for mechanics. It binds
both the bundle hash and recomputed comparison hash, plus a strict synthetic label.
Execution repeats validation, requires matching current/prior synthetic labels, stable
key/account-binding identity, distinct non-nested stage paths, fresh current readiness
and a separate exact confirmation grant. A claimed prior status/digest is insufficient.
Old V3 grants are consumed. No stage result clears M4 or authorizes a skeptic experiment.

See the [implementation review](reviews/2026-10-25-qualification-execution.md) for
actual checks and the latest concrete readiness boundary.
