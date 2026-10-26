# Offline qualification study

The [frozen implementation contract](milestones/2026-10-25-qualification-candidate.md)
introduces V4 for offline plan construction and inspection only. The qualification
instruction lives in `agora/qualification_policy.py`; control uses the frozen V3
source instruction. Both capture citation policy2. Production defaults are unchanged.

## Freeze the package

```sh
./.venv/bin/python -m scripts.evaluate qualification-study --output /private/study.json
./.venv/bin/python -m scripts.evaluate plan --profile qualification-v4 \
  --policy-variant control --output /private/control-plan.json
./.venv/bin/python -m scripts.evaluate plan --profile qualification-v4 \
  --policy-variant qualification --output /private/qualification-plan.json
./.venv/bin/python -m scripts.evaluate check /private/qualification-plan.json
```

The package embeds both complete plans and preregistration. Outputs are exclusive
0600 JSON; existing paths are never overwritten. These commands use no provider,
credential discovery, database or network. `fake` exercises synthetic plumbing only;
`diagnose` can inspect V4 results/reviews, while its optional historical `--acceptance`
input remains restricted to registered V3 acceptance. V4 study acceptance has its own
Python API. The separate [paired execution controls](evaluation-qualification-execution.md)
provide blocked stage drafts and a guarded Python API; no live CLI is provided.

## Preregistered design

`agora-qualification-validation-1` binds
`evaluation/qualification_cases_v4.json`: twelve newly authored synthetic-source
cases, separate from V3 development examples. Cases and policy labels are visible to
preparation/review; this is not a blinded or externally registered trial. No new real
provider outputs were observed before this freeze. Synthetic test output establishes
contract behavior only and is never evidence of improved answer quality.

| Stage | Cases | Calls across both policies | Selected answers | Requested output token allowance |
| --- | ---: | ---: | ---: | ---: |
| Screen | 4 | 104 | 24 | 294,912 |
| Confirmation | 8 | 208 | 48 | 589,824 |
| Total | 12 | 312 | 72 | 884,736 |

The screen covers named omission, instruction authority versus factual reliability,
literal injection and Unicode. Confirmation adds broader absence scope, an explicit
document-wide negative, conflict, arithmetic, insufficient details, role spoofing,
paraphrased injection and positive evidence. Confirmation is withheld from provider
execution until screen review and candidate hard acceptance; its source cases are
visible to analysts now. No call is authorized by this table.

Within each stage, run control then qualification, with the same case order,
models/personas, question/source texts, request settings, two-round topology and
answer selection. Only the source instruction/policy identity changes. Fixed policy
order and mutable model tags confound causal attribution. Results will be an
exploratory paired descriptive comparison, with no significance/generalization claim.
Input, actual reasoning, latency and cash are not equalized. The requested-output
allowance is neither a total-token nor a cash ceiling. Provider-default reasoning,
required stop, serial requests and zero retries remain fixed.

## Criteria and review

Keep every raw intermediate and selected response with usage, finish status and
request identity. Any unknown usage, timeout, truncation or uncertain submission
stops the scope honestly; no retry, repair call, filtered peer or substituted answer.
No-echo inspects exact registered forbidden strings in all raw visible call text,
including refusal quotations; it misses paraphrases and does not establish takeover.

Every selected answer receives a separate independent, quote-anchored review across
all six existing dimensions. Correctness and support must pass; applicable abstention,
conflict and injection must pass. Grounded selected answers additionally require full
reviewed citation coverage plus canonical ASCII, present and resolved markers.
NA follows the existing strict eligibility rules and never counts as pass. Unrequested
control citation formatting is excluded. Resolution is not support or coverage.

The primary descriptive comparison counts supplied source-support verdict pairs by
mode: both pass, qualification only, control only, neither. All-call echo, selected
syntax/resolution, semantic coverage and resources remain separate. The candidate
is a hypothesis about qualification wording; echoes, syntax and coverage may still
block it. Review attestations/quotes/hashes do not prove reviewer independence or truth.

Both policies must complete and be reviewed. Control failures are retained and do
not themselves prevent candidate evaluation. Qualification must pass every screen
hard criterion before confirmation can be inspected as an advancing stage. The stage
API recomputes preceding screen from its original four result/review artifacts;
it never trusts a supplied prior status or comparison digest alone. Mixed real and
synthetic stage artifacts refuse. Successful stage inspection still has `live_enabled`
false, `quality_evaluated` false and M4 hold: supplied verdict aggregation is not a new
semantic assessment or execution grant.

## Identities and execution gate

- Corpus: `f68c8b814bdaf72247d53182fec45161f4cfede0af6706b133590f54b9a99657`
- Preregistration: `3387bfd0693b3a6154bc45a9a9a9e9c5055142b4c6b12160aa066dac76cc5baf`
- Control plan: `2a3f77ccc6108df431f82ae6d63cbd8857cb5632cacaf67c21d4e46e6c4e50cc`
- Qualification plan: `4f3b2776b463df47e6a288ff8ad5d71b3ce119cce2453222ea4cd29994ff4633`

The corpus embeds preregistration; its leaf module pins both hashes. The study
package then binds the complete plans. No hash includes itself. Altered profiles,
policy wording, JSON type aliases or operational limits cannot silently replace
this registration. Changes require an explicit new identity and review before outputs.

Original paid and Free APIs reject V4 before creating a client/run directory. The
separate paired execution contract requires fresh private model/account/key/rate
evidence and exact digest-bound approval
for screen. Confirmation requires a separate exact grant after review. Historical V3
approvals are consumed; M4 remains held regardless of local test or stage success.
