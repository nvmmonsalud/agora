# Energy M&A Offline Study Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use subagent-driven-development or
> executing-plans to implement this plan task-by-task, following Agora's Sol/Luna
> workflow and isolated worktrees for concurrent edits. This is a proposed future
> plan, not implementation or live execution authority.

**Goal:** Build independently reviewable offline mechanics for a fixed-packet,
citation-requested single-model versus grounded-council benefit study.

**Architecture:** A new protocol family owns registration, requests, results,
supplied review validation and fake-only execution. Historical validators retain
their exact identities and refusals; no production UI, scheduler or live adapter changes.

**Tech Stack:** Existing Python/uv environment, pytest, standard-library JSON/hash/file
mechanics and existing source/citation helpers; no new dependencies.

**Spec:** [Benefit-study proposal](2026-10-28-energy-ma-benefit-study-proposal.md).
Base: `f7603ee894c9a34dcc875a7dcfaa691a4e8a1e2f`. Status: proposed, not started.

## Global constraints

- Select/approve the proposed study scope and numerical criteria before implementing
  this plan. This document is not a substitute for that product decision.
- Use new `agora-energy-ma-*` identities. Preserve V1–V5, schema-study and prompt-only
  artifacts, hashes, validators, gates and refusal behavior.
- Two arms only, `single` and `council`; six screen/six confirmation packets; seven
  calls and two selected answers per packet; 42 calls/147,456 requested output tokens
  per stage. No ordinary-council arm or format treatment.
- Same arbiter model/persona, source packet/cutoff and citation instruction in both
  arms. All council submissions request citations. Keep raw peers, payload and text.
- No provider client, credential discovery, DB, HTTP service, Telegram, scraper or
  live admission in this implementation. Fake callbacks are trusted code, not a sandbox.
- Every offline report labels synthetic evidence, refuses real-declared evidence and
  keeps `can_advance`, `live_enabled`, `ready`, `quality_evaluated` false; `m4: hold`.
- No automatic semantic grading. Fixture verdicts are synthetic test data only.
- All following paths and interfaces are **proposed new files/APIs**, not commands
  or capabilities present in the current checkout. Do not import private helpers by
  widening an old protocol; use public pure helpers where appropriate.

## Review focus

1. Citation parity: the historical single-model path omits the citation instruction;
   a new baseline must include it and never allow coverage NA.
2. Temporal/value scope: publication time is not event time; equity, debt, total
   capacity and acquired share must remain distinct in rubrics and source anchors.
3. Leakage: expected answers, qualifications, citation targets and acceptance values
   remain evaluator-only even though plans embed the corpus.
4. Missing evidence: stopped/partial, unknown-usage, changed selection and forged
   review/capture identities refuse completion; factual errors remain reportable data.
5. Historical isolation: resealing a new corpus/plan cannot make an old validator
   accept it or make synthetic evidence advance a real stage.

## Task 1: Corpus and registration

**Files:** Create `evaluation/energy_ma_cases_v1.json`,
`captures/energy-ma-study-2026-10-28/registration.json`,
`agora/evaluation_energy_ma_profile.py`, `scripts/check_energy_ma_study.py`,
`tests/test_energy_ma_registration.py`. Root owns this proposal and shared indexes;
one protocol worker owns all Task 1 implementation files.

**Interfaces:**
`validate_registration(registration: dict, corpus: dict) -> dict` in the new profile
returns a detached validated registration. Invalid input raises bounded `ValueError`.
The registration pins protocol/corpus IDs, byte/content hashes, exact roster/personas,
prompts, source/citation policy snapshots, schedule, metrics and all resource bounds.
Use strict JSON-native finite types, duplicate-key refusal and bounded no-symlink reads
in the checker; the profile API itself is pure and has no file reads.

- [ ] Author twelve fresh, wholly fictional cases from the proposal's six mechanisms;
  each has a unique ID, stage, cutoff, question, ordered source documents, requested
  item inventory and evaluator-only required propositions/qualification/citation spans.
  Independently review meaning, answerability and span support before sealing.
- [ ] Write failing tests for `test_registration_roundtrip`,
  `test_changed_identity_and_resealed_policy_refuse`,
  `test_wrong_stage_count_refuses`, `test_unanchored_qualification_refuses`,
  `test_old_case_or_source_reuse_refuses`, and strict JSON/bounded-read failures.
  Assert exact 6/6, seven calls/packet, 42 calls/stage and 147,456 output tokens/stage.
- [ ] Run `.venv/bin/python -m pytest tests/test_energy_ma_registration.py -q`;
  confirm failure from missing new behavior, then implement the profile/checker.
- [ ] Re-run that suite and `.venv/bin/python -m scripts.check_energy_ma_study`.
  Require no skips and metadata saying design/offline only; refusal exits nonzero.
- [ ] Freeze the Task 1 diff for separate local Standards/Spec review before dependent
  workers consume it. Spec review reads all twelve cases, not only checker output.

## Task 2: Exact plans and citation-fair requests

**Files:** Create `agora/evaluation_energy_ma_plan.py`,
`tests/energy_ma_fixtures.py`, `tests/test_energy_ma_plan.py`.

**Interfaces:** `make_plan(registration: dict, corpus: dict, *, stage: str) -> dict`,
`validate_plan(envelope: dict) -> dict`, `call_schedule(envelope: dict) -> list[dict]`,
and `build_request(envelope: dict, call_id: str, peers: list[dict]) -> dict`.
Consume Task 1's validated registration. Plans use `{sha256, plan}` and carry the
detached registration/corpus plus derived normalized sources. Schedule rows identify
case, arm, round and member. Selected IDs are deterministic, not supplied by the caller.

- [ ] Write `test_schedule_has_exact_two_arms_and_counterbalanced_order`,
  `test_both_arms_request_identical_citations_and_sources`,
  `test_single_and_council_arbiter_have_same_persona_model`,
  `test_no_evaluator_metadata_in_any_request`,
  `test_round_two_requires_exact_full_ordered_raw_round_one_peers`, and
  `test_output_caps_and_no_schema_retry_or_tools`.
  Request comparison must inspect actual messages, including a unique evaluator-only
  sentinel, rather than merely comparing two stored policy hashes.
- [ ] Run `.venv/bin/python -m pytest tests/test_energy_ma_plan.py -q` and observe red;
  implement detached request reconstruction using `prepare_sources`, `source_context`
  and `attach_context`, explicitly attaching citation policy v2 in both arms.
- [ ] Re-run registration/plan tests without skips. Mutating either arm's citation
  instruction, cutoff, source order, model, cap or peer text must refuse reconstruction.

## Task 3: Results, independent review and descriptive benefit reports

**Files:** Create `agora/evaluation_energy_ma_result.py`,
`agora/evaluation_energy_ma_review.py`, `tests/test_energy_ma_result.py`,
`tests/test_energy_ma_review.py`. One evidence worker owns this task after Task 2.

**Interfaces:**
`assemble_result(plan: dict, calls: list[dict]) -> dict`,
`validate_result(plan: dict, result: dict, *, allow_synthetic: bool = False) -> dict`,
`make_review(plan: dict, result: dict, *, allow_synthetic: bool = False) -> dict`,
`benefit_report(plan: dict, result: dict, review: dict, *, allow_synthetic: bool = False) -> dict`.
Each supplied call includes exact reconstructed request, raw payload/text/auxiliary
capture, stop finish, known usage and positive elapsed nanoseconds. Derive selections,
hashes and mechanical citations; never accept caller-selected winners. The unfilled
review binds every selected answer, required proposition and all-call factual audit
surface, with null supplied verdicts, literal anchors, rationale and reviewer identity.

- [ ] Write result tests for raw preservation, wrong/missing/duplicate calls, reordered
  scope, unknown usage, wrong selection and real declarations. Write review tests for
  missing/mismatched anchors, stale hashes, unresolved verdicts and coverage NA refusal.
- [ ] Write `test_synthetic_six_joint_passes_two_wins`,
  `test_clean_tie_and_one_win_are_non_positive`,
  `test_intermediate_qualification_does_not_rescue_selected_answer`,
  `test_missing_proposition_or_wrong_citation_span_fails_coverage`,
  `test_council_factual_or_auxiliary_failure_blocks_positive`,
  `test_baseline_factual_error_is_data_not_instrument_invalidity`, and
  `test_latency_over_ten_minutes_blocks_operational_recommendation`.
  Assert paired case counts, per-arm Q/C/J counts and wins/ties/losses, with a separate
  instrument/content/operational outcome; synthetic reports always refuse advancement.
- [ ] Run `.venv/bin/python -m pytest tests/test_energy_ma_result.py tests/test_energy_ma_review.py -q`
  and observe red, implement, then require green without skips. Synthetic fixtures
  must never claim a real reviewer or real model-quality finding.

## Task 4: Fake-only durable execution and evidence reconstruction

**Files:** Create `agora/evaluation_energy_ma_execution.py`,
`agora/evaluation_energy_ma_evidence.py`, `tests/test_energy_ma_execution.py`,
`tests/test_energy_ma_evidence.py`, `tests/test_energy_ma_integration.py`.

**Interfaces:**
`async run_simulation(plan: dict, run_directory, *, completions: dict, monotonic_ns, utc_now) -> dict`
and `validate_execution(plan: dict, execution: dict, journal: list[dict], *, allow_synthetic: bool = False) -> dict`.
The two callbacks keyed `single`/`council` return capture dictionaries matching Task 3.
Use the registered schedule and raw peers, a new execution/timing identity and one
integer-nanosecond clock domain. Follow existing structured-execution private directory,
exclusive creation, permissions and fsync patterns without accepting that protocol's
plans or evidence. Real callbacks are outside this task's authorized scope.

- [ ] Write regressions for exact 42-call completed fake stage, raw outcome persistence
  before parsing, known partial usage, timeout/cancellation, UTC jumps, wrong clock
  domain, stage/token limits, mutated request/capture/journal identities, existing path
  refusal, symlinks, non-regular paths, disk-write failure and zero retry/extra dispatch.
- [ ] Run `.venv/bin/python -m pytest tests/test_energy_ma_execution.py tests/test_energy_ma_evidence.py tests/test_energy_ma_integration.py -q`
  and observe red, implement, then require green without skips. A stopped run retains
  evidence but refuses a complete benefit report; fsync failure cannot promise durability.
- [ ] Exercise screen and confirmation with labeled fake captures and verdicts in a
  temporary directory. Even a positive fake comparison must return synthetic metadata
  with `can_advance: false`; it cannot admit a real confirmation.

## Task 5: Integration handoff and later live prerequisites

- [ ] Re-read nested instructions, integrate dependent task diffs in order, and run
  the new checker and focused suites. Run historical structured/candidate/corpus
  checkers to verify their pinned artifacts remain valid and unchanged.
- [ ] Run `.venv/bin/python -m pytest --ignore=tests/browser --junitxml=<temporary-report> -o addopts= -q`
  with Node present, then `scripts/check_test_results.py` on that report. Run agent,
  evaluation, security and whitespace checks. Record actual counts and any failures;
  the placeholder report path is chosen outside the repository at execution time.
- [ ] Obtain separate local Standards/Spec reviews on the fixed integrated diff.
  Record their limits separately from hosted CI and real semantic review. Commit,
  PR publication, merge and deployment still need task authority.
- [ ] Report offline mechanics complete only when those checks pass. Provide a later
  real-execution scope proposal covering exact wire IDs/endpoint, transport capture,
  provider provenance, readiness, paid versus conditional Free funding, expiry recheck
  immediately before send, durable single-use grants and real evidence validation.
  Do not create a live adapter or filled execution manifest within this offline plan.

## Scope still owned by the user

Geography/cadence, the comparison's relevance, proposed numerical benefit and latency
criteria, acceptable price, and an actual request to operate Agora remain to confirm.
This plan fully specifies a proposed offline slice; it does not pretend those product
decisions or a future exact live approval already exist. Automated monitoring and M5
remain separate, and passing this new study cannot silently substitute for the
historical M5 decision's named evidence route.
