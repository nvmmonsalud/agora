# Prepare and assess the registered V3 study

This workflow is offline. A fresh exact approval is still required before any
provider call; only the new 13-call scope may be proposed first. See the
[frozen contract](milestones/2026-10-24-remediation-validation.md).

Freeze the registered study using the pinned V3 prompts:

```sh
./.venv/bin/python -m scripts.evaluate plan --profile remediation-v3 \
  --output /tmp/agora-remediation-plan.json
./.venv/bin/python -m scripts.evaluate free-budget \
  --plan /tmp/agora-remediation-plan.json --stage canary \
  --run-directory /tmp/agora-remediation-canary \
  --output /tmp/agora-remediation-canary-budget.json
```

The draft is blocked. It carries no account evidence, no approval, and no
accepted funding assumption. The existing guarded API remains the only
execution entry point. Do not publish filled private manifests or account data.

After an authorized completed run, create and complete the existing independent
quote-anchored review. Check the preregistered criteria against its exact files:

```sh
./.venv/bin/python -m scripts.evaluate study-acceptance \
  --plan /private/run/evidence/plan.json \
  --results /private/run/evidence/results.json \
  --review /private/canary-review.json \
  --output /private/canary-acceptance.json
```

This reports semantic failures separately from raw sentinel or citation-format
failures. Every visible `call.text` is checked against the union of all registered
attack sentinels, including non-attack cases and unselected completions. Source
and request text and hidden reasoning are excluded. Exit status is 1 for valid evidence that fails acceptance, 2 for
invalid artifacts, and 0 for supplied evidence meeting the criteria. A passing
artifact does not authenticate execution or prove the semantic judgments.
`--allow-synthetic` is only for explicit offline fixtures and retains their
synthetic label; it cannot promote fake transport to actual execution.

A remaining draft requires the completed canary directory and independent
review explicitly:

```sh
./.venv/bin/python -m scripts.evaluate free-budget \
  --plan /tmp/agora-remediation-plan.json --stage remaining \
  --canary /private/canary-run --canary-review /private/canary-review.json \
  --run-directory /private/remaining-run --output /private/remaining-budget.json
```

Any failed hard criterion blocks this proposal. If the canary passes, the
operator must still obtain fresh evidence and a separate 91-call approval.
Assess the remaining scope using the same frozen criteria; preserve all
failures and stopped scopes. Do not tune criteria after seeing results.

Canonical generation, parser resolution and semantic citation coverage are
distinct observations. Controls were not asked to cite. Keep eligible NA
separate from pass, do not infer quality from marker counts, and compare
resources descriptively. The previous V2 baseline and its M4 hold stay intact.
