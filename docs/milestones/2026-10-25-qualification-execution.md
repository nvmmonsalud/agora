# Paired qualification execution controls

Successor to the frozen offline qualification contract and user-authorized next
milestones. Implement/test locally; no inference, automatic credential discovery, billing,
live DB, publication or M4 change. New live use still needs exact fresh digest-bound
approval of the concrete scope and conditional Free funding assumption. No old grant.
The root may reuse the user's existing explicit read-only verification authorization
to check the previously configured key against the known read-only account identity
endpoint and visible browser account. Workers never read credentials; raw key material
is never printed or saved. Read-only authorization is not an inference grant.
Keep frozen study digest `c1b0c9a178fd83aabf6be59cfd61e5a73c9898a14254a5185345aae4ce5343b9`
and V1-V3 plans/results/reviews/journals/acceptance unchanged. The existing paid and
Free APIs keep refusing V4. New APIs explicitly own paired V4 stages.

## Paired budget (Luna controls worker)

New `agora/evaluation_qualification_budget.py`, no provider/SDK/network/credentials.
Exports `QualificationBudget`, `draft_qualification_budget(study,run_directory,
*,stage="screen",screen_evidence=None,allow_synthetic=False,now=None)`,
`seal_qualification_budget(payload)`, `read_qualification_budget(study,envelope)`,
`qualification_preflight(study,envelope,*,now=None)`,
`policy_budget(study,envelope,variant)` returning an independent SimpleNamespace view.
All public errors sanitized ValueError from None, strict JSON types including literals.

Seal `{sha256,budget}` version `agora-qualification-free-budget-1`. Strict schema:
- study_sha256, preregistration_sha256, plan_sha256 map exactly control/qualification;
  stage screen|confirmation, exact ordered case_ids from study, canonical absolute
  new run_directory, max_calls104|208 and max_requested_output_tokens294912|589824,
  expires_at UTC. Bind the exact registered/default-limit frozen study, not any new
  reconstructed plan after a policy/model change. No altered profile/digest permitted.
- Endpoint, account_mode, all account/key/model/rate verification fields, immutable
  funding literals and FUNDING_ASSUMPTION are identical to the existing Free contract.
  Reuse StrictModel/FreeModelBudget and leaf constants, not old live budget dispatch.
  No inherited canary fields. Drafts have false verification, empty refs, null hashes,
  one-hour expiry, fixed nominal model mapping/rate snapshot from DRAFT_MODELS. Those
  snapshots are not current availability/rate claims. No cash/token bound fabrication.
- screen_evidence_sha256, screen_comparison_sha256 and screen_synthetic nullable.
  Screen requires null. Confirmation stores strict bool screen_synthetic derived from
  the validated prior; preflight exposes this label. Direct execution refuses true.
  Confirmation requires both exact hashes, and drafting requires a supplied actual
  screen bundle validated by new `validate_qualification_screen` below, including
  completed journals and independent reviews/candidate hard pass. Synthetic allowed
  only explicitly and labeled in returned checks; draft does not approve live use.
- funding fields: free_plan_verified, zero_purchased_balance_verified,
  auto_reload_off_verified, account_evidence_reference, account_evidence_sha256,
  verified_at, key_account_binding_verified, key_sha256,
  key_binding_evidence_reference, key_binding_evidence_sha256,
  additional_purchase_nusd=0, expected_additional_cash_nusd=0,
  provider_cash_hard_cap_verified=False, input_token_bound_verified=False,
  reasoning_output_bound_verified=False,
  approval_requires_explicit_funding_assumption_acceptance=True, funding_assumption,
  models map FreeModelBudget. Exact same semantics as original Free contract.

read validates canonical payload/model normalization and envelope hashes, exact
registration, stages/calls/output bounds, mapping/rates, path and timestamps. It never
creates files or reads account evidence. `policy_budget` selects one frozen plan,
child path `<run_directory>/<variant>`, half paired call/output limits; shares the
validated common funding/key/expiry/model fields. It is an internal adapter view,
not a separately sealed/granted budget. Variant must be exact control|qualification.
Preflight returns ready, blockers, study_sha256, budget_sha256, stage, case_ids,
max_calls/max_requested_output_tokens and explicit conditional funding/unknown limits.
Requires verified<=now<expiry<=verified+1hour, all account/key/model/rate evidence
refs/hashes and truth flags. Existing stage path blocks; absent parent blocks.
No assumption of proof from declarations, and no cash hard cap assertion.

## Shared transport seam (root only)

Extract `FreeQuotaOllama._initialize(envelope,budget_envelope,budget,*,api_key,transport)`
from existing constructor after all old gate/key checks. This method owns the same
exclusive child directory, 0600 budget/journal, fsync-before-request, HTTP client,
no-retry calls/usage/finish/cancel behavior as before. Constructor still performs its
unchanged historical guards then calls helper. New paired runner calls helper only
after its own stronger stage guards. Preserve old journal/accounting schemas/bytes.

## Paired evidence (Luna evidence worker)

Minimal refactor old `evaluation_free_evidence.py`: public old validator delegates
to private `_validate_free_provider_evidence(...,allow_synthetic=False,
budget_reader=read_free_budget,preflight_check=free_preflight)`; use those callbacks
only where existing reader/preflight called. Keep old acceptance/output/schema and
all behavior unchanged. This lets new wrapper use the same checked funding/transport
journal shape with new paired budget view. No SDK import or monkeypatching globals.

New `agora/evaluation_qualification_evidence.py` exports:
- `validate_qualification_execution(study,budget,execution,journals,*,allow_synthetic=False)`.
  Requires exact sealed execution shape described below, completed both variants,
  same synthetic label, exact stage/caseIDs/result/plan/budget identities. Reuses
  common Free evidence validator with callbacks selecting `policy_budget` and paired
  preflight, allowing only the existing-run-path blocker when retrospectively checked.
  Journal pair is exact dict control/qualification lists. Validate UTC control end /
  qualification start ordering. Summary is metadata only, no raw replies or refs.
  Unknown/stopped/incomplete evidence is retained but refuses completed validation.
- `validate_qualification_screen(study,screen_evidence,*,allow_synthetic=False)`:
  bundle EXACT keys budget,execution,journals,reviews (reviews map control,
  qualification). Read screen budget, validate execution, run qualification_stage_report
  screen with its exact results/reviews, require candidate-passed; control semantic
  failure is permitted but all its provider calls/reviews are completed and retained.
  Return `{screen_evidence_sha256:content_hash(bundle),screen_comparison_sha256,
  synthetic,...safe metadata}`. No trust in supplied status/hash/attestation alone.

Runtime confirmation must compare recomputed bundle/comparison hashes to manifest,
require prior screen directory distinct and not nested with new stage path, preserve
account/key identity (same key hash and key/account-binding evidence hash) across both
stages, allowing a refreshed account-observation hash, and reject synthetic screen for direct live
transport. Synthetic is admitted only via supplied test transport, never from caller
label. Paid generic and old Free V4 refusal remain tested.

## Paired runner (root)

New `agora/evaluation_qualification_provider.py`:
`run_qualification_stage(study,budget,*,approval_sha256,
funding_assumption_accepted=False,api_key,transport=None,screen_evidence=None)`.
No CLI live command. Reconstruct study/read exactbudget, validate prior stage if needed,
preflight, exact budget digest and explicit funding acceptance, nonblank key and SHA
binding BEFORE creating stage path/client. Screen rejects prior evidence. A fresh
exclusive0700 stage path is the single-use lease for BOTH variants; existing path or
race refuses with zero calls. Store paired budget and study0600. Parent availability
and exclusive mkdir remain authoritative. Never resume, retry, fallback or purchase.

Run control then qualification serially, each via injected execute_plan and shared
adapter initialization with child view, exporting original evidence/known accounting
and final journal. Stop paired scope on any failed/incomplete/unknown-usage control;
do not start candidate. A failed candidate is retained. Cancellation propagates only
after persisting summary/partial stage metadata and closing clients; no later calls.
Same key, mapping, endpoint, nominal rates and grant cover both policies. Each child
has half paired caps; aggregate actual submissions/requested outputs are checked.
Per-call expiry and fail-stop behavior reuse existing adapter. Stage success means
completed transport, not semantic success/permission for confirmation.

Return sealed `{sha256,execution}` with exact keys in execution:
version `agora-qualification-execution-1`, study_sha256, budget_sha256, stage,
screen_synthetic (copied from manifest),
policy_intervals exact map control/qualification with started_at/finished_at UTC
(null if not started), measured around each policy through journal finalization and
client close; completed control finish <= qualification interval start,
synthetic (transport provided), status completed|stopped, results exact map control/
qualification (result envelope or null), submitted_calls, requested_output_tokens,
started_at, finished_at (UTC), quality_evaluated false, m4 hold.
Write execution.json0600 exclusively at root in finally, including partial results
and counts on errors/cancellation. Earlier partial journals/raw responses remain
private. Does not claim content hashes prove actual execution or a verified bill.

## Ownership, CLI and exit

Worker controls owns only new budget module + tests/test_evaluation_qualification_budget.py.
Worker evidence owns only old evidence callback extraction + new evidence module +
tests/test_evaluation_qualification_evidence.py. Root owns shared transport extraction,
paired runner/tests, CLI, docs, integration, review and preparation capture. Dependencies
are frozen above; workers isolated snapshots of5c4cf64 plus current intentional overlay.

Root offline CLI: `qualification-budget --study S --stage screen|confirmation
--run-directory D --output O [--screen-evidence E] [--allow-synthetic]` and
`qualification-preflight --study S --budget B`. Only named bounded JSON reads,
exclusive0600 output; no SDK/client imports in draft/preflight path and no readiness
claim from draft. Prepare actual blocked screen draft privately, never fill evidence
or accept funding on user's behalf. Public capture only non-sensitive readiness
metadata; no private paths/key hashes/account evidence/budgets in Git.

Verify blocked/forged/stale/mixed-stage/type/key/scope/expired guards before client/path,
104+208 synthetic transport pipeline and quote-anchored supplied reviews, one-attempt
journals/fsync/order, faults/unknown usage/timeouts/cancel/crash/reuse, no continuation,
all quotas/resource sums, evidence tampering/prior forgery and historical golden/replay.
Focused then full offline core; separate independent Sol Standards/Spec review and
corrections, secret/whitespace/agent checks. No Chromium unless UI/trust-boundary behavior
changes. Formal release gate remains November. Stop at concrete readiness/approval
boundary after completing all authorized implementation/preparation; no inference.
