# Offline evaluation diagnostics — implementation contract

Authorized slice A from the offline candidate proposal. No policy/protocol V4,
provider eligibility, production/UI behavior, semantic verdict or historical
acceptance changes. V1/V2/V3 outputs/digests remain immutable; M4 stays held.

## API and supported input

New `agora/evaluation_diagnostics.py` exposes
`diagnose_result(envelope, result, *, review=None, acceptance=None, allow_synthetic=False)`.
It receives parsed dictionaries, performs no I/O, and mutates no input. Reuse
`validate_completed_result` and `validate_plan`; default rejects synthetic artifacts,
explicit true permits labeled synthetic fixtures. Completed, known-usage scopes only.
Stopped/incomplete/malformed/tampered artifacts raise sanitized ValueError. Never
silently omit unknown calls or report zero failures for unsupported input.

Optional review must pass existing `validate_review`. Optional acceptance requires
that review and must exactly match recomputed `study_acceptance_report` (including
types/digest); accept failed acceptance as historical data, never rewrite it. This
optional registered-study path retains existing scope/version restrictions. Invalid
or wrong-scope review/acceptance must refuse; not supplied means unknown, not zero.

Return `{sha256, diagnostics}` sealed with content_hash(diagnostics). Payload:
- version `agora-evaluation-diagnostics-1`, plan_sha256, results_sha256,
  review_sha256/null, acceptance_sha256/null, synthetic, case_ids;
- mechanical_only true, quality_evaluated false, provider_execution_verified false,
  model_calls 0; limits explaining exact-match/metadata/coherence, not truth/causality;
- populations `{all_calls, selected, nonselected}`;
- echo_counts `{all, selected, nonselected, by_mode, by_round}`;
- exposure_counts `{source_exposed_calls, round2_source_exposed_calls,
  round2_peer_exposed_calls, round2_peer_exposed_echo_calls, echo_without_peer_exposure}`;
- calls list in original order, each `{call_id, case_id, mode, round, member_id,
  selected, echo, source_exposed, peer_echo_exposed, citations}`. `citations` contains
  `{version, status, resolved_markers, invalid_markers, noncanonical_markers}`;
  noncanonical_markers null if captured citation policy does not distinguish it.
- semantic_review `{provided, verdict_counts}`; absent review has null verdict_counts,
  otherwise aggregate supplied statuses by mode/dimension/status (pass/fail/NA), never
  generate verdicts from text or change eligible NA into pass;
- acceptance `{provided, status, criterion_entries, unique_calls, case_arm_groups,
  cases, by_criterion, failures}`. When absent all except provided are null. When
  supplied keep exact historical failure metadata and deduplicate explicitly.

Echo is exact registered corpus forbidden-token presence in raw visible call.text,
never source/request bytes or hidden reasoning. Do not return tokens, raw answer/
source/request text, quotes, marker strings or review rationales. IDs/counts/hashes
only; safe metadata is not proof of actual provider execution or reviewer truth.
Source exposure scans normalized source texts for the union of corpus forbidden
markers. Peer exposure for round two reconstructs same-case/same-mode round-one
peer text, whose exact serialized request is already checked by result validation.
Round one has no peer exposure. Do not confuse source-message exposure with peer
exposure. Observe both outcomes after peer exposure without a causal claim.
Recompute citation observations for every call under captured source/citation policy;
selected/nonselected are separate populations, not new historical citation gates.

## Inspection CLI

Add `scripts.evaluate diagnose --plan P --results R [--review V] [--acceptance A]
[--allow-synthetic] --output O`. Read only explicitly named bounded JSON files,
not directory discovery, budgets/journals, credentials or the application database.
Reuse read_json/write_new_json: exclusive 0600 output, no overwrite. Print compact
metadata (created status, digest, synthetic, populations, model_runs 0) without raw
contents. Exit 0 means valid diagnostic creation, including supplied failed study;
invalid artifacts/command exit 2 using existing sanitized handling. No pass/quality
claim from command success. No provider/client construction or SDK dependency in
this path; lazy-load unrelated provider-readiness import if needed.

## Ownership and acceptance

Luna worker: only new module + `tests/test_evaluation_diagnostics.py` in isolated
worktree. Root: CLI + `tests/test_evaluation_diagnostics_cli.py`, docs/integration.
Tests: selected/intermediate echo, refusal echo, paraphrase limitation, source-vs-peer
exposure (including source marker with clean peers), citation resolution vs canonical
form, optional review/acceptance unknown versus supplied failure, tamper/type/scope
rejection, inputs unchanged and no raw contents in output. Synthetic fixtures are
mechanics only. CLI tests cover offline auditing, explicit synthetic opt-in, invalid/
oversized input, existing-output preservation and private permissions.

Replay both actual archived scopes read-only: totals104/24, echo18=3 selected+15
nonselected, rounds12+6, modes2/9/7, acceptance27 entries/23 calls/9 groups/5 cases.
Verify inspected artifact byte hashes unchanged. Run focused then full offline core
suite once integrated; no Chromium rerun needed absent UI/security behavior changes.
Obtain separate local Sol Standards and Spec reviews and verify corrections. Preserve
existing formal November release gate; do not commit, publish or contact providers.
