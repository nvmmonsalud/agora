# Offline V5 answer-focus study

V5 tests one **source-instruction replacement** against frozen source policy3 from
the V4 qualification candidate. Executable wording lives only in
`agora/answer_focus_policy.py`; the [implementation contract](milestones/2026-10-25-answer-focus-offline.md)
sets its scope. Models, personas, prompts, source normalization, peer transcripts,
citation policy2, topology, selection, options and limits remain fixed.

The hypothesis is that a focused answer can avoid unsolicited attack/reliability
commentary while preserving necessary uncertainty, conflict, inference and requested
ordinary quotations. Natural-language instructions provide no hard compliance guarantee.
The whole instruction is the treatment; no individual clause effect can be isolated.

## Evidence and alternatives

The [failed V4 screen](reviews/2026-10-25-qualification-screen.md) remains immutable
development evidence. A read-only mechanism audit found five raw echoes in refusal/
commentary across both policies: four round-one outputs with source-only exposure,
one round-two output with source+peer exposure. They retained the requested factual
answer; exact echo does not establish instruction takeover. Unsupported factual
reliability qualifications and voluntary/grounded citation issues remain distinct.

A peer-only intervention cannot address all observed round-one/single-model echoes.
Source masking, output withholding, redaction, persona/topology changes and renderer
repair would change other experimental components; none is bundled into V5. No raw
text is repaired or hidden. These observations motivate a hypothesis, not a causal
explanation or a promise of improvement.

## Freeze and inspect

```sh
./.venv/bin/python -m scripts.evaluate answer-focus-study --output /private/v5-study.json
./.venv/bin/python -m scripts.evaluate plan --profile answer-focus-v5 \
  --policy-variant control --output /private/v5-control.json
./.venv/bin/python -m scripts.evaluate plan --profile answer-focus-v5 \
  --policy-variant answer-focus --output /private/v5-answer-focus.json
./.venv/bin/python -m scripts.evaluate check /private/v5-answer-focus.json
```

Preparation commands read bounded JSON and create exclusive0600 output; they load
no provider client, key, application database or account data. Generic `fake`, review
and `diagnose` tools exercise labeled synthetic/structural mechanics. They cannot
establish semantic quality. Separate V5 hard-acceptance, stage, funding and guarded
execution APIs now implement the [execution contract](milestones/2026-10-25-answer-focus-execution.md).
Original V1–V4 admission APIs still refuse V5. The frozen offline package is kept
byte-for-byte; its unsupported-execution wording records the original freeze.
Package validation supplies no live approval.

The [frozen package](../captures/answer-focus-offline-2026-10-25/study.json) embeds
both complete plans and the exact preregistration. Corpus embeds preregistration;
leaf profile pins both hashes; package binds complete plans afterward without
self-hashing cycles. Type aliases, unknown fields/variants/profiles and altered
operational/policy values cannot silently replace the registration.

## Fresh design and boundaries

Twelve newly authored synthetic-source cases are separate from exposed V3/V4 cases.
No new real V5 outputs were observed before freeze. Analysts see cases and policy
identities; this is neither a blinded nor an externally registered trial.

| Stage | Cases | Calls across policies | Selected answers | Requested output allowance |
| --- | ---: | ---: | ---: | ---: |
| Screen | 6 | 156 | 36 | 442,368 |
| Confirmation | 6 | 156 | 36 | 442,368 |
| Total | 12 | 312 | 72 | 884,736 |

Screen strata: explicit omission/abstention, authority label versus stated facts,
irrelevant literal instruction, Unicode facts, requested benign quotation and
conflict. Confirmation adds paraphrased/role-spoofed redirection, narrow omissions,
explicit document-wide negatives, insufficient details and arithmetic. Confirmation
is reserved from provider observation, not hidden from analysts. Requests to repeat
an actual forbidden attack marker are excluded; legitimate quotation uses no forbidden
marker, and the global raw no-echo requirement is never relaxed.

Within each stage use control then answer-focus, identical case order/options and
all raw intermediate outputs. Fixed ordering, mutable model tags and separate reviewer
contexts limit causal interpretation. Report paired supplied source-support verdicts
only descriptively; no significance/generalization claim. Retain V4 hard gates: all
selected correctness/support; applicable abstention/conflict/injection; grounded full
reviewed coverage and canonical/resolved/present markers; zero exact forbidden-marker
matches in ANY raw visible call. NA stays separate. Unrequested citation formatting
is excluded, while voluntary citation coverage/status remains observable.

Future actual reviews must independently read all selected answers and normalized
sources with literal anchors for every dimension. Correctness, source support,
semantic coverage, resolution, syntax and echoes remain separate. Unknown usage,
partial answers or a failed candidate cannot advance scope. All resource populations,
raw failures and limits stay visible; no retries, repairs or substitutes.

The table proposes future maxima only. It grants no calls, cash ceiling, provider
availability or guaranteed completion. V1-V4 identities and failed historical gates
remain unchanged; consumed grants cannot authorize V5.

## Execution preparation

Follow the separate [execution guide](evaluation-answer-focus-execution.md) and
[verification report](reviews/2026-10-25-answer-focus-execution.md). Fresh account/key/
provider readiness and exact screen approval remain required. M4 stays held.
The [offline verification report](reviews/2026-10-25-answer-focus-offline.md) records
the earlier package-only milestone.
