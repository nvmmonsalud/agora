# V5 answer-focus acceptance and execution contract

Frozen before implementation on 2026-10-25. This extends support for the immutable
V5 offline package; it does not alter that package, corpus, policies, plans,
preregistration, historical V1–V4 artifacts, or production defaults.

## Preparation receipt

Coordinator: GPT-6.1 Sol; bounded GPT-6 Luna implementation workers in isolated
worktrees; separate Sol Standards and Spec reviews. Base:
`feat/agora-remediation-validation` at `5c4cf6429bd33965e4f99344f517eee4a2f51956`,
with the existing intentional local overlay preserved. Read root instructions,
CLAUDE.md, PRODUCT.md, STATUS, workflow, reading map, V5 offline milestone/guide/
review and nested agora/tests/scripts/evaluation instructions. Own new V5 gate,
budget, provider, evidence modules/tests and offline CLI/docs integration.
Exclude frozen package/profile/corpus/policies and existing V1–V4 APIs.

## Frozen interfaces and scope

Study digest: `0c5a0029878f9902de74a7ecabe6c87185dd0547bd1aedb8d988da4732e564e2`.
Variants are `control` then `answer-focus`. Both stages contain six distinct cases
per policy: 156 calls, 36 selected answers, 442368 requested output tokens per
paired stage (78 calls, 18 selected, 221184 output per policy). Confirmation has
a separate manifest and approval. No automatic continuation, retries or repair.

Add `evaluation_answer_focus_gates.py` with `answer_focus_acceptance_report` and
`answer_focus_stage_report`, matching V4 call signatures with answer_focus_result/
answer_focus_review arguments and preceding keys. Reconstruct exact registered
V5 default plans. Real artifacts required by default; synthetic opt-in is boolean
and explicit. Require completed known usage, all selected correctness/support,
applicable abstention/conflict/injection, grounded semantic coverage and present
canonical resolved markers. Union corpus forbidden tokens must be absent from
ALL raw visible call.text, including intermediate/refusal commentary. NA stays
separate. Confirmation recomputes supplied raw reviewed screen and requires the
candidate pass; control may fail semantics but must complete and be reviewed.
Reports are versioned `agora-answer-focus-acceptance-1` and
`agora-answer-focus-comparison-1`; descriptive only, M4 held, no raw text.

Add separate modules `evaluation_answer_focus_budget.py`,
`evaluation_answer_focus_provider.py`, `evaluation_answer_focus_evidence.py`.
Functions mirror V4 with answer_focus names, `AnswerFocusBudget`, budget version
`agora-answer-focus-free-budget-1`, execution version
`agora-answer-focus-execution-1`. Expose draft/seal/read/preflight/policy_budget,
run_answer_focus_stage, validate_answer_focus_execution and
validate_answer_focus_screen. Same Free funding assumption, immutable unverified
cash/input/reasoning bounds, strict JSON/types, exact model/rates, one-hour fresh
account/key evidence and explicit key/grant/funding acceptance. Old APIs must
continue rejecting V5. Shared low-level provider/evidence primitives may be reused;
version-specific public admission remains explicit and fail closed.

Screen bundle keys budget/execution/journals/reviews, reviews and journals keyed
by exact variants. Confirmation binds the validated raw screen bundle hash,
recomputed comparison, real/synthetic identity, same key/account-binding identity,
and distinct nonnested lease directories. Validate again before creating a client
or directory. One exclusive private stage lease; serial control then candidate;
stop on transport/usage/finish/expiry failure, persist partial journals/counters
and cancellation, close client. Private files0600/directories0700. Validate actual
policy intervals, journal containment, serial timing and elapsed coherence.
Transport injection alone marks synthetic; synthetic screen cannot authorize real
confirmation. No credential discovery or live CLI.

## Verification and authority

Regression tests use only injected fake transports and synthetic fixtures,
including refusal before side effects, budgets/caps, gate tampering, raw echo,
prior-screen failures, cross-version refusal, replay prevention, stop/cancellation,
serial timing and privacy. Run full offline core with zero skips, agent/protocol
checks, tracked and explicit new-file secret scans, whitespace and independent
Sol Standards and Spec review. Preserve historical hashes and replay V4 failure.
Browser checks are outside scope unless UI changes. Formal CI/PR remains deferred.

This implementation is not a live grant. Fresh readiness and exact manifest
approval with explicit conditional Free funding acceptance are required before
root submits any V5 call. Prior grants are consumed. M4 remains hold / benefit
inconclusive / skeptic defer. Frozen package wording about unsupported execution
is historical preregistration data; it is not rewritten by these separate APIs.
