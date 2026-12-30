# Backend and evaluation modules

Read root instructions and the task reading-map entry first. This is the shared
module map for Codex and Claude; file assignments do not authorize live execution.

- `application.py`: create_app/lifespan composition with injected Settings/Runtime/Store.
- `scheduling.py`: standalone deterministic scheduler for the M4 slices: bounded queue,
  per-provider concurrency from the registry, caller-supplied `now_ns` and the frozen
  event stream. Expiry precedes admission. Never reads a clock, sleeps or spawns a
  thread; not wired into `service.py`/`runner.py`.
- `resumable.py`: standalone consumer of that event stream plus an idempotency-keyed
  paid-submission ledger. Reconnect may not cause a second paid call; a transport that
  raised is never retried. Lineage/transport count is the observable, and neither module
  measures latency, quality or cost or advances M4.
- `registry.py`: standalone capability-aware provider registry for the M4 slices:
  frozen capability/tier vocabulary, strict provider/model schema, deterministic
  ranking and integer-micro cost estimates. Pure and unwired; no client, storage,
  credential or scheduling path, and a validating registry is not measured quality
  or M4 clearance.
- `config.py`: explicit startup environment/dotenv loading; no import-time secrets.
- `service.py`: per-Runtime orchestration, client, tasks, scheduler/provider permit.
- `routes.py`: HTTP translation and stable status contracts.
- `llm.py`: retry, deadline, usage and soft-budget policy across every phase.
- `runner.py`: bounded admission, permits, deadlines, SSE/heartbeat transport.
- `outcomes.py` / `voting.py`: canonical durable outcomes and ballot aggregation.
- `storage.py`: SQLite, additive migration, sources, ballots, usage and atomic updates.
- `provenance.py`: immutable admission snapshots and request/content identities.
- `retention.py`: manual recoverable trash and signed previews; SQL stays in Store.
- `records.py`: evidence/retention routes and escaped record views.
- `worksheet.py`: reader decisions, source-linked fields, review declarations and Markdown export.
- `ui.py` / `static/`: canonical HTML, JavaScript and CSS (read static instructions).
- `browser.py`: exact public asset allowlist and enforced CSP.
- `security.py`: loopback capability boundary, strict schemas and image validation.
- `diagnostics.py`: redacted errors; no raw provider exception strings.
- `sources.py`: bounded normalized source identity and untrusted-instruction boundary.
- `pdf.py`: bounded PDF import. The parent parses nothing: `pdf_structure.py` validates raw
  bytes, `pdf_worker.py` reads with pypdf and `pdf_second_worker.py` reads again with PDFium,
  each in a disposable limited process, and a disagreement is a refusal.
- `citations.py`: versioned mechanical resolver shared across live/stored/export views.
- `evaluation.py` / `evaluation_corpus.py`: frozen protocol and fixture validation.
- `evaluation_catalog.py`: the frozen roster the evaluation protocol hashes into its
  plans (scholar/sage/arbiter as they were when V1-V5 were frozen). Deliberately
  separate from `catalog.py`: the product roster may change, this one may not, because
  a change here silently rewrites every pinned plan digest.
- `remediation_policies.py` / `evaluation_validation_profile.py`: leaf policy values
  and exact preregistration; no source/citation import cycle or expected-answer leaks.
- `evaluation_budget.py` / `evaluation_provider.py`: paid drafts, readiness and
  guarded explicit Python API; no implicit keys or weakening paid accounting.
- `evaluation_free_budget.py` / `evaluation_free_provider.py`: distinct conditional
  Free funding contract, exact grants, durable submissions; no verified cash cap.
- `evaluation_failures.py`: sanitized known failed-answer usage, never fake success.
- `evaluation_timing.py`: standalone versioned monotonic capture/validation for
  prospective integration; UTC samples are diagnostics. The synthetic-only timed
  runner uses it; live admission and historical timing checks stay unchanged.
- `evaluation_timed_runner.py` / `evaluation_timed_evidence.py`: synthetic-only
  callback execution, durable timing journals and explicit-opt-in inspection.
  No provider/key/funding path or real stage admission; callbacks are trusted code,
  not a sandbox. Preserve all raw outputs and historical V5 refusals.
- `evaluation_structured.py` / `evaluation_structured_runner.py`: standalone
  synthetic capture, strict response schema, raw/rendered echo diagnostics and
  in-memory fake callback sequencing. Preserve bytes, text and complete raw peers;
  parsed shape is not semantic success or study admission. No live adapter.
- `evaluation_structured_profile.py` / `evaluation_structured_plan.py` /
  `evaluation_structured_result.py` / `evaluation_structured_review.py`: separate
  registered-study offline plans, exact raw-text peer reconstruction, synthetic
  completed artifacts and complete string-review/acceptance reports. Real-declared
  results refuse; literal synthetic opt-in never grants stage or M4 advancement.
  No executor, provider, funding, durable journal or live admission path.
- `evaluation_structured_execution.py` /
  `evaluation_structured_execution_evidence.py`: synthetic paired callbacks with
  private fsynced raw capture journals, integer-nanosecond timing and explicit
  completed-artifact inspection. No provider/funding/live path; returned bytes
  precede parsing, failures stop, and simulation never grants stage advancement.
- `evaluation_evidence.py` / `evaluation_free_evidence.py`: artifact/journal coherence.
- `evaluation_energy_ma_profile.py` / `evaluation_energy_ma_plan.py`: separate frozen
  fictional Energy M&A registration, citation-fair requests and fixed stage schedule.
  Read `docs/milestones/2026-10-28-energy-ma-offline-study.md` before changes.
- `evaluation_energy_ma_result.py` / `evaluation_energy_ma_review.py`: synthetic-only
  capture reconstruction, supplied quote-anchored review and descriptive Q/C/J reports.
  Source/citation location checks never supply semantic verdicts or stage authority.
- `evaluation_energy_ma_execution.py` / `evaluation_energy_ma_evidence.py`: fake-only
  durable runner and journal/monotonic inspection. No live adapter, credentials or
  funding path; real declarations refuse and every advancement flag remains false.
- `evaluation_review.py`: quote-anchored review validation, descriptive comparison,
  skeptic planning and separate M4 decision checks; no automatic semantic verdicts.
- `evaluation_validation.py`: registered-study hard acceptance, raw no-echo and
  canonical marker checks before remaining drafts and again before execution.
- `evaluation_diagnostics.py`: pure completed-artifact observations; no raw text,
  automatic semantic judgments, historical gate changes or execution authority.
- `qualification_policy.py` / `evaluation_qualification_profile.py` /
  `evaluation_qualification.py`: offline V4 treatment, fresh paired preregistration,
  supplied-review acceptance and stage inspection; both live funding adapters refuse V4.
- `evaluation_qualification_budget.py` / `evaluation_qualification_provider.py` /
  `evaluation_qualification_evidence.py`: separate paired stage budgets, explicit
  guarded execution and raw-journal/prior-screen checks. Original adapters still
  refuse V4; only root may supply exact grants and keys after fresh readiness.
- `answer_focus_policy.py` / `evaluation_answer_focus_profile.py` /
  `evaluation_answer_focus.py`: offline V5 replacement instruction, fresh six+six
  preregistration and immutable package validation. Its historical package flags
  remain false. Separate `evaluation_answer_focus_gates.py` and
  `evaluation_answer_focus_{budget,provider,evidence}.py` supply V5-specific gates
  and guarded paired execution; original adapters still refuse V5. Read the
  V5 execution contract and obtain fresh exact root authority before inference.

Keep startup/recovery/shutdown owned by lifespan; import does not create clients,
read credentials or open the live DB. Foreground disconnect cancels; background
observation does not. Restart marks unfinished work interrupted, never resumed.
Preserve partial outcomes, selected-answer status, voting parity, unknown usage,
soft-budget limits and notification outcomes independently of run outcomes.
V1 stays default; V2 and historical evidence stay valid. Only the exact registered
V3 profile permits FreeBudgetV3; generic/paid V3 are refused. Production source
and citation defaults stay legacy. A parser accepting a wrapper is not canonical
generation or improved semantic coverage. Use canonical Runtime/Store test seams.
