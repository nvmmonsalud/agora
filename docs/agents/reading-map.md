# Agora agent reading map

Read root `AGENTS.md`, `CLAUDE.md`, `PRODUCT.md`, and
[the workflow](workflow.md) for every task. Instructions and ordinary linked
documents are not interchangeable: open the governing contract and all
applicable nested `AGENTS.md` files explicitly before work. Root sessions do
not imply that descendant instruction files have been read.

## Every task

Read, in this order:

1. `AGENTS.md`, `CLAUDE.md`, `PRODUCT.md`.
2. `docs/STATUS.md`, then `docs/agents/workflow.md` and this map.
3. The active milestone/plan and its latest implementation or decision review.
4. Each applicable nested `AGENTS.md` along the owned file paths.
5. Role-specific files below, plus tests and callers needed to understand the
   changed behavior.

Before editing, record branch, `HEAD`, base and worktree status; the contract
and instructions read; exact owned/excluded paths; offline checks; and open
dependencies. If an expected path is missing or the checkout differs from the
task brief, report it to the coordinator before editing.

## Role routes

| Role | Read first | Then follow code, tests, and nested instructions |
| --- | --- | --- |
| `agora_protocol` | `docs/milestones/2026-10-24-remediation-validation.md`, `docs/evaluation-policy-remediation.md`, `docs/evaluation-protocol-v2.md`, `docs/evaluation-remediation-validation.md` | `agora/evaluation.py`, `agora/evaluation_corpus.py`, `agora/evaluation_catalog.py` (the frozen member roster those plans hash — never the live `catalog.py`), `agora/evaluation_validation_profile.py`, `evaluation/remediation_cases_v3.json`, relevant `tests/test_evaluation*.py` and `tests/test_remediation_citations.py`; read `agora/AGENTS.md`, `evaluation/AGENTS.md`, and `tests/AGENTS.md` for those paths. |
| `agora_execution_controls` | `docs/evaluation-remediation-validation.md`, `docs/free-quota-execution.md`, `docs/milestones/2026-10-24-free-quota-execution.md`, `docs/milestones/2026-10-24-provider-readiness.md` | `agora/evaluation_budget.py`, `agora/evaluation_free_budget.py`, `agora/evaluation_provider.py`, `agora/evaluation_free_provider.py`, `agora/evaluation_validation.py`; `scripts/evaluate.py` and relevant budget/provider/readiness/V3 tests. For CLI scripts read root `AGENTS.md`, `scripts/AGENTS.md`, and the backend contract in `agora/AGENTS.md`. |
| `agora_evidence` | `docs/evaluation-evidence.md`, `docs/evaluation-remediation-validation.md`, `docs/reviews/2026-10-24-live-v2-baseline.md` | `agora/evaluation_evidence.py`, `agora/evaluation_free_evidence.py`, `agora/evaluation_review.py`, `agora/provenance.py`, `scripts/evaluate.py`, relevant evidence/review/validation tests. Follow root, `agora/`, `scripts/`, and `tests/` instructions for owned paths. |
| `agora_grounding` | `docs/milestones/2026-10-23-grounded-source-inputs.md`, `docs/milestones/2026-10-23-source-citations.md`, `docs/evaluation-policy-remediation.md`, `docs/milestones/2026-10-24-remediation-validation.md` | `agora/sources.py`, `agora/citations.py`, `agora/remediation_policies.py`, `agora/evaluation_validation.py`, relevant source/citation/remediation tests. Follow `agora/AGENTS.md` and `tests/AGENTS.md`. |
| `agora_runtime_records` | `docs/milestones/2026-10-23-explainable-decision-records.md`, `docs/milestones/2026-10-24-answer-workspace.md`, `docs/reviews/2026-10-24-answer-workspace.md` | `agora/application.py`, `agora/config.py`, `agora/storage.py`, `agora/records.py`, `agora/retention.py`, `agora/routes.py`, `agora/service.py`, `agora/runner.py`, `agora/outcomes.py`; relevant lifecycle, records, history, retention, and runner tests. Follow `agora/AGENTS.md` and `tests/AGENTS.md`. |
| `agora_ui` | `PRODUCT.md`, `DESIGN.md`, `docs/milestones/2026-10-24-answer-workspace.md`, `docs/reviews/2026-10-24-answer-workspace.md` | `agora/ui.py`, `agora/static/agora.js`, `agora/static/records.js`, `agora/static/agora.css`, `agora/static/pages.css`, `agora/browser.py`, relevant UI/browser tests. Follow `agora/AGENTS.md`, `agora/static/AGENTS.md`, `tests/AGENTS.md`, and `tests/browser/AGENTS.md`. |
| `agora_code_reviewer` | The task's preparation receipt, governing contract, complete proposed diff, and each applicable nested `AGENTS.md` | Inspect implementation and tests independently. Report findings by severity with path/line and concrete evidence; distinguish a finding from an unverified risk. Do not modify the worker's files while reviewing. |
| `agora_semantic_reviewer` | `docs/evaluation-evidence.md`, `docs/evaluation-remediation-validation.md`, exact plan/results/review schema for the study | Read actual captured selected-answer and normalized-source artifacts directly. Judge every frozen dimension with exact answer and source quote anchors; identify unsupported qualification, missing coverage, injection behavior, and eligible NA separately. Do not score from hashes, declarations, marker counts, generated summaries, or synthetic fixtures. |

## Independent local reviews

Sol's Standards review reads the task receipt, all applicable instructions,
`PRODUCT.md`, and the relevant security/behavior contracts, then checks the
diff and verification evidence. Sol's Spec review reads the frozen milestone,
protocol, acceptance criteria, and relevant implementation review before
checking the diff. Run these as two separate `agora_code_reviewer` sessions, each independent
of implementation. These are local independent reviews, not the formal PR
checks/reviews deferred to the November release gate.

## Current evaluation references

For remediation work, read the milestone above and
`docs/plans/2026-10-24-milestones-2-5.md` together with
`docs/reviews/2026-10-24-live-v2-baseline.md`. The milestone is the exact V3
contract; the plan describes broader unfinished work; the review records the
actual V2 evidence and M4 decision. The current boundaries are V1 historical
default, V2 frozen, V3 only for the exact registered fresh corpus under
conditional FreeBudgetV3, and M4 hold. Potential live validation is 13 calls,
independent review and acceptance, then a separate exact approval for 91 calls.
This reading map or any setup task grants no inference.

For offline diagnostics, read the
[diagnostics contract](../milestones/2026-10-25-offline-evaluation-diagnostics.md),
[command guide](../evaluation-diagnostics.md), and latest
[verification report](../reviews/2026-10-25-offline-evaluation-diagnostics.md).
The analyzer observes completed artifacts. For the separate offline V4 qualification
candidate, read the [frozen contract](../milestones/2026-10-25-qualification-candidate.md),
`evaluation/qualification_cases_v4.json`, `agora/evaluation_qualification_profile.py`,
and `agora/qualification_policy.py`. Original funding adapters refuse V4.
Follow the [study guide](../evaluation-qualification.md) and
[verification report](../reviews/2026-10-25-qualification-candidate.md) before the next slice.
For paired execution work, additionally read the
[execution contract](../milestones/2026-10-25-qualification-execution.md) and
[preparation guide](../evaluation-qualification-execution.md). The new separate
API is guarded; preparation is never a live grant.

After the failed V4 screen, read the [V5 answer-focus contract](../milestones/2026-10-25-answer-focus-offline.md),
[guide](../evaluation-answer-focus.md) and [verification report](../reviews/2026-10-25-answer-focus-offline.md).
Source files are `answer_focus_policy.py`, `evaluation_answer_focus_profile.py` and
`evaluation_answer_focus.py` under `agora/`, plus `evaluation/answer_focus_cases_v5.json`.
For V5 gates and guarded execution also read the
[execution contract](../milestones/2026-10-25-answer-focus-execution.md),
[execution guide](../evaluation-answer-focus-execution.md) and
[verification report](../reviews/2026-10-25-answer-focus-execution.md), then the
separate `evaluation_answer_focus_{gates,budget,provider,evidence}.py` modules and
their tests. Original APIs refuse V5; these separate controls grant no inference.

For details on instruction discovery and inherited subagent permissions, see
the official [AGENTS.md guidance](https://learn.chatgpt.com/docs/agent-configuration/agents-md)
and [subagents guidance](https://learn.chatgpt.com/docs/agent-configuration/subagents).

For prospective timing work after the failed V5 screen, read the
[timing contract](../milestones/2026-10-26-monotonic-evaluation-timing.md),
`agora/evaluation_timing.py` and its focused tests. The module is standalone and
does not replace V5 execution/evidence admission. Read the
[structured response proposal](../plans/2026-10-26-structured-response-intervention.md)
for the separate quality intervention design; it grants no live execution.

For the synthetic-only timed executor and evidence checker, read the
[integration contract](../milestones/2026-10-26-timed-evaluation-integration.md),
[guide](../evaluation-timed-simulation.md), new `evaluation_timed_runner.py` and
`evaluation_timed_evidence.py`, and their runner/evidence/integration tests.
Use injected fakes only; passing synthetic inspection never grants real admission.

For the standalone structured-response prototype, read its
[contract](../milestones/2026-10-26-structured-response-prototype.md),
[guide](../evaluation-structured-prototype.md), design proposal above and the
latest timed-integration review. New modules are `evaluation_structured.py` and
`evaluation_structured_runner.py`; use only injected fakes. Raw capture, parsing
and echo diagnostics are distinct from semantic review or live-stage admission.

For the prospective structured study registration, read the
[registration milestone](../milestones/2026-10-26-structured-study-registration.md),
[study design](../plans/2026-10-26-structured-response-study.md),
[review instructions](../structured-response-review.md) and
[case exposure audit](../reviews/2026-10-26-structured-case-exposure.md).
`evaluation/structured_response_cases_v1.json` is developer-visible synthetic data,
not an engine-supported corpus. `scripts/check_structured_study.py` checks only
the pinned offline design; no provider/execution/admission path is added.

For structured-study offline protocol implementation, read its
[contract](../milestones/2026-10-26-structured-study-offline-protocol.md),
[guide](../evaluation-structured-study-offline.md), frozen registration/design and
review rules above. New backend modules are `evaluation_structured_profile.py`,
`evaluation_structured_plan.py`, `evaluation_structured_result.py` and
`evaluation_structured_review.py`. These pure APIs refuse real-declared results,
require literal synthetic inspection opt-in and never grant stage admission.

For durable structured-study simulation, read the
[contract](../milestones/2026-10-26-structured-study-execution-simulation.md),
[guide](../evaluation-structured-study-simulation.md) and latest offline protocol
report. Modules are `evaluation_structured_execution.py` and
`evaluation_structured_execution_evidence.py`. Callbacks must be fakes; use strict
JSON loading and literal synthetic opt-in. This new timing version uses integer
nanoseconds; it does not replace historical timing or real execution admission.

Before prospective real structured execution work, read the
[assessment scope](../milestones/2026-10-26-structured-provider-assessment.md),
[compatibility decision](../reviews/2026-10-26-structured-provider-compatibility.md)
and [design-only real contract](../milestones/2026-10-26-structured-real-execution-contract.md).
The existing cloud route is documented unsupported for structured outputs; exact
model behavior remains unprobed. No model/endpoint/format fallback or live probe
is implied, and current synthetic-only APIs must continue refusing real artifacts.

For the next design-only route/treatment decision, read the
[feasibility proposal](../plans/2026-10-26-structured-route-treatment-feasibility.md)
and provider assessment above. It recommends a separate offline prompt-only
candidate design; it changes no registered protocol and grants no execution.

For the frozen prompt-only candidate design, read its
[scope](../milestones/2026-10-26-structured-prompt-only-candidate.md),
[design](../plans/2026-10-26-structured-prompt-only-candidate-design.md) and
[verification report](../reviews/2026-10-26-structured-prompt-only-candidate.md).
`captures/structured-prompt-only-2026-10-26/candidate.json` is the frozen package
and `scripts/check_structured_candidate.py` checks its digest, its pinned design and
scope documents, and the prose/package instruction equality. The package declares
fresh cases required, authors none and grants nothing; corpus identity must be
registered in a separate freeze before any observation.

For the twelve-case corpus freeze that follows the design, read the
[scope](../milestones/2026-10-26-prompt-only-corpus-freeze.md) and
[verification report](../reviews/2026-10-26-prompt-only-corpus-freeze.md), then the
frozen design's corpus block and gates, the frozen schema-study corpus and review
guide, and the blocked V5 corpus that must not be reused. The corpus lives at
`structured_prompt_only_cases_v1.json` under `evaluation/` and was bound by
`captures/structured-prompt-only-2026-10-26/corpus-freeze.json`, now historical: the
corpus is pinned as superseded history by the v2 checker, and the v1 registration is no
longer read by any script. `scripts/check_prompt_only_corpus.py` refuses unplanted
markers, a marker in an expected answer, an absent benign quotation, an implicit
applicability default and any reuse of V1 or V5 content. Authoring is not observing:
no case may be written or edited after seeing a model output, and the slice grants no
execution. A schema pass is not semantic validity; the case content still needs an
independent Spec review.

For the superseding answer-surface corpus, read the
[scope](../milestones/2026-10-27-prompt-only-answer-surface-corpus.md) and
[verification report](../reviews/2026-10-27-prompt-only-answer-surface-corpus.md),
then the superseded freeze's review. The corpus is
`structured_prompt_only_cases_v2.json` under `evaluation/`, bound by
`captures/structured-prompt-only-2026-10-26/corpus-freeze-v2.json`, which also pins
the superseded v1 corpus (raw bytes and content) and the five pre-registered grading
rules. The v1 *registration* is historical: no script validates it any more, so read it
as a record rather than a live contract. Every case must
carry three or more propositions and a qualification whose loss changes the answer;
whether a case can actually fail the treatment is a review judgement, not a schema
rule, so a green checker is not acceptance.

Before concluding anything from the prompt-only candidate's corpus, read the
[instrument scope decision](../plans/2026-10-27-prompt-only-instrument-scope-decision.md).
The candidate may claim a descriptive paired result on qualification retention and
citation coverage only; `source_support`, `abstention`, `conflict_handling` and
`injection_behavior` are recorded per case and must be reported as not measured. A
broader claim needs a design version where a risk family carries answer surface natively,
and a corpus with at least two distinct mechanisms.

For M4 (resilient hybrid council) work, read
`milestones/2026-10-27-resilient-hybrid-council.md` and the governing decision in
`plans/2026-10-24-milestones-2-5.md` first. M4.1-M4.3 are implemented as standalone modules
(`agora/registry.py`, `agora/scheduling.py`, `agora/resumable.py`) behind the frozen
event contract in `plans/2026-10-27-m4-event-contract.md`; none is wired into the
production council, and `tests/test_m4_integration.py` is the only place the producer and
consumer are exercised together. Building
an M4 slice never moves the hold: measured latency, quality and cost are the gate, and a
validating registry measures none of them.

For "what is the current state of `main`", read
`reviews/2026-10-27-main-integration-and-boot.md`: it lists the merges, the post-merge test
and checker results, the boot probe with the status codes it observed, and the limits
(no live inference, `M4` hold, demo walkthrough not exercised).

For "should we build M5 / expose Agora to anyone else", read
`plans/2026-10-27-m5-private-shared-pilot-decision.md` before writing code: it records the
deferral, its two reopening conditions, the five subsystem cost of a pilot and what a private
demo session is allowed to be.

For energy/renewable-energy M&A monitoring or a task-specific benefit study, read the
[proposal](../plans/2026-10-28-energy-ma-benefit-study-proposal.md),
[offline plan](../plans/2026-10-28-energy-ma-offline-study-plan.md) and
[preparation record](../reviews/2026-10-28-energy-ma-study-preparation.md).
They propose a new fixed-packet comparison with citation parity, not a live news feed
or an implementation of the frozen prompt-only candidate. User interest, proposed
acceptance, offline mechanics, execution grants and M5 reopening remain distinct.
For the subsequently selected offline implementation, also read its
[implementation contract](../milestones/2026-10-28-energy-ma-offline-study.md).
The owner authorized offline machinery using the proposed defaults; customer fit
and any real execution or access grant remain separate.
For the implemented pure APIs and fake runner, read the
[API guide](../evaluation-energy-ma-offline.md) and
[verification record](../reviews/2026-10-28-energy-ma-offline-study.md), then the
`evaluation_energy_ma_*.py` modules under `agora/` and their seven test suites.
Use fakes only; real provenance/admission/funding/readiness and exact grants remain
a separate work package, scoped in the
[real-execution scope proposal](../plans/2026-10-28-energy-ma-real-execution-scope.md)
— a proposal that adds no adapter, manifest, grant or approval.
Preserve the current registered corpus and historical studies.

