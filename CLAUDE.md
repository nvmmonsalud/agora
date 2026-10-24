# CLAUDE.md

Repository style and safety guidance: @AGENTS.md. That guide predates the module
extraction; use the current source map below and README for current file owners.

## Commands

```bash
./.venv/bin/python app.py
uv pip install --python .venv/bin/python -r requirements.txt -r requirements-dev.txt
./.venv/bin/python -m pytest --ignore=tests/browser
uv pip install --python .venv/bin/python -r requirements-browser.txt
./.venv/bin/python -m playwright install chromium
./.venv/bin/python -m pytest tests/browser
```

Node is required for JavaScript behavior/syntax checks. CI rejects skipped tests.
`verify_models.py` intentionally makes real provider calls only when executed;
never run it as an offline check. Never send live Telegram notices during tests.

## Ownership and lifecycle

- `agora/evaluation.py` owns the offline M3.3 experiment protocol and evidence;
  `evaluation_corpus.py` validates fixtures; `scripts/evaluate.py` exposes only
  offline preparation, inspection and review commands. `evaluation_budget.py` owns blocked
  drafts and offline gates; `evaluation_provider.py` owns the guarded, explicit
  Python provider API and read-only execution dependency inspection. No live CLI,
  key loading, verified production counters or
  semantic grading is delivered. Tests use fake counters/HTTP transports only.
- `evaluation_evidence.py` validates completed protocol/provider artifacts and
  historical accounting coherence; hashes and transport declarations are not
  authenticity or production-account verification.
- `evaluation_review.py` validates independent quote-anchored review artifacts,
  combines the three experimental arms, and gates skeptic planning/M4 decisions
  on reviewed baseline evidence. It does not generate semantic verdicts.
- `evaluation_free_budget.py`/`evaluation_free_provider.py` implement the separate
  conditional included-Free-quota contract. `evaluation_free_evidence.py`
  validates its journal and preceding canary review. Nominal usage is not a
  verified cash bill; private funding/key evidence and exact scope approval are
  caller inputs. Keep the paid adapter's accounting gates unchanged.
- Evaluation protocol V1 remains the default historical contract. Explicit V2
  plans/budgets add output headroom and require a `stop` finish; sanitized
  `evaluation_failures.py` carries known usage from failed answers without
  creating successful completions or selecting partial/hidden-reasoning text.
- Explicit V3 is an offline policy candidate using leaf `remediation_policies.py`;
  production source/citation defaults stay legacy. Citation policy V2 preserves
  raw markers/hashes and reports noncanonical wrappers without asserting coverage
  or compliance. Only the exact fresh corpus/profile registered in
  `evaluation_validation_profile.py` supports FreeBudgetV3; generic V3 and paid
  V3 remain refused. `evaluation_validation.py` checks independently reviewed
  hard criteria plus raw no-echo/canonical-marker requirements before any V3
  remaining draft or execution. No new inference without a fresh exact grant.

- `app.py` exports `create_app` and the ASGI app, and launches localhost Uvicorn.
- `agora/application.py` composes the app. Explicit Settings/Runtime/Store injection
  avoids credential, network, database and exit effects during import.
- `agora/config.py` loads environment/dotenv only during explicit launch/startup.
- `agora/storage.py` owns SQLite, additive migration, outcomes, ballots and usage.
- `agora/retention.py` owns manual trash policy and signed-preview validation;
  retention SQL and atomic visibility/version updates remain in Store.
- `agora/records.py` owns evidence/retention routes and escaped record views;
  `agora/static/records.js` owns preview/confirm/restore browser controls.
- `agora/service.py` owns one Runtime's council orchestration, client, tasks,
  scheduler and provider permit. Patch canonical Runtime/Store seams in tests.
- `agora/routes.py` translates HTTP to domain calls; preserve status contracts.
- `agora/llm.py` owns retry/deadline/usage/budget policy across every phase.
- `agora/runner.py` owns bounded admission, provider permits and SSE transport.
- `agora/ui.py` owns HTML; `agora/static/agora.js` and CSS are canonical UI sources.
- `agora/browser.py` owns the exact public static allowlist and enforced CSP.
- `agora/security.py` owns strict local capability/request/image validation.
- `agora/citations.py` owns the versioned mechanical reference resolver; use it
  for terminal events, stored projections, exports and passage views. Never equate
  resolved references with claim support, coverage or factual truth.
- `agora/sources.py` owns bounded text-source validation, canonical identity and
  the untrusted-data prompt boundary. Store owns private source persistence.
- `evaluation/source_cases.json` and `scripts/check_evaluation.py` are offline
  fixture contracts, not model-quality scores or permission for live batches.
- `agora/diagnostics.py` redacts unexpected failures; never log raw provider errors.

Lifespan initializes and recovers the Store, starts only owned provider clients and
closes owned resources. Keep the server single-process and loopback-only.
Foreground disconnect cancels; background work is independent. Restart labels
unfinished work interrupted rather than resuming it.

## Behavioral contracts

Keep model/template IDs stable, canonical ballot eligibility/aggregation shared,
partial outcomes honest, soft budgets explicit, usage uncertainty visible and
notification outcomes separate from run outcomes. Telegram defaults off even if
shared credentials exist; explicit opt-in permits only generic terminal status.
Sanitize model Markdown and validate links. Vendor updates require version,
license/checksum manifest, dependency audit and actual Chromium CSP tests.

## Verification

Tests inject fake providers and disposable databases before work starts. Browser
tests block external requests. Review `docs/plans`, `docs/milestones` and current
implementation notes under `docs/reviews`; historical measurements are not live
provider, database migration, CI execution or deployment evidence.
