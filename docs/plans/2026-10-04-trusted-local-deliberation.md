# Agora — Trusted Local Deliberation implementation plan

**Current local update 2026-10-22:** M1.6 browser assets/CSP, opt-in generic
notifications, safe diagnostics and CI scanning are implemented alongside backend
module extraction on `feat/agora-hardening-modules`. Actual local Chromium/fake
provider journeys pass. Prior dated status paragraphs below are historical.
No live provider/Telegram request, live database migration, remote CI execution,
push, merge or deployment is established by this local implementation.


Created 2026-10-04 JST. **M1.1–M1.2 merged through PR #1 at `0f92322b619cfb3fe315f4995edda1f811c85ab2` and freshly smoke-tested. M1.3 implemented and review findings reconciled on `fix/agora-m1-3-ballot-parity`: 336 tests, 49 HTTP checks, 24 actual Chrome checks. See the M1.3 implementation report; shipping authorized, with fresh merged-main verification required. M1.4–M1.6 not started. No deployment or live migration.**

**Local update 2026-10-22:** route de-duplication, M1.4 call/usage/budget policy,
and M1.5 bounded scheduling/deadlines/heartbeat integration are implemented on
`feat/agora-reliability-integration` with offline regression coverage. The dated
status below is historical. M1.6 remains outstanding; no live database migration,
provider calls, GitHub CI execution, push, merge or deployment is established by
this local implementation. See README for current limits and behavior.

Full review baseline `599c4e6eb9ca0110995550830f0886e937c42c73`; 93 tests pass. Companion [review](../reviews/2026-10-04-codebase-review.md) contains evidence and current line references; [milestone](../milestones/2026-10-04-trusted-local-deliberation.md) defines completion gates.

## 1. Scope and decisions proposed

- Keep one local FastAPI process, SQLite/WAL, existing council IDs/model tags/templates and `python app.py` launcher.
- Secure local browser access; this is not multi-user authentication. Public hosting remains blocked pending its own design.
- Persist lifecycle state and canonical results. A completed row is not proof that work succeeded.
- Use one provider-call policy for scheduling, budgets, retries, deadlines and usage, shared by classifier/member/voter/judge.
- Keep budgets honest: the current contract is a **soft** total-token threshold, not an exact maximum charge. Unknown/provider-reported usage may diverge from local estimates.
- Add real browser journeys against fake providers. Keep all default CI/tests offline, fake notification transport and isolated DB.
- Fix behavior before broad file moves. Extract only seams needed for shared policy; static UI extraction earns its keep by enabling immutable assets and CSP.

These are proposed decisions, not implementation approval. Initial suggested limits (10,000 question characters, 5 MiB decoded image, 20 megapixels, 8 queued runs, 1 active provider request, 20-second heartbeat) are starting configuration values to confirm against real usage. The request byte limit must account for JSON/base64 overhead; streamed receipt must stop at the limit even with no Content-Length.

## 2. What already exists / reuse

| Existing | Reuse |
|---|---|
| `get_conn`, WAL, busy timeout, FKs, indexes | Preserve settings on every connection; don't redo old roadmap setup |
| `db_begin_session` before child writes and upsert finalization | Extend with state/outcomes; keep FK-safe ordering |
| Real usage-only chunk handling and `tokens_estimated` | Keep, but store uncertainty/phase/session across all calls |
| FakeClient and isolated `AGORA_DB_PATH` fixtures | Extend to errors mid-stream, gates, clocks and restart fixtures |
| `aggregate_rankings` and self-vote filtering | Add invariant validation; use one persisted candidate set |
| Curated templates and `_display_name` | Keep stable IDs, names and model tags; persist selected template |
| Marked + DOMPurify for live/replay | Retain sanitizer, audit and pin actual assets; test hostile content behavior |
| SSE framing, background routes, export, timer UI | Fix dispatch/failure semantics; not greenfield features |

The historical Phase-7 plan has completed and stale tasks. Do not initialize git, redo usage-chunk counting, rebuild the offline harness, re-add indexes, or copy its old package versions/token assumptions.

## 3. Target execution and state model

```text
Browser / authorized local client
  -> Host + Origin + local capability checks
  -> streamed byte cap + media type + shared schema/image validation
  -> bounded admission queue -> create persisted session (queued)
  -> worker: session running
       -> provider gateway (concurrency + deadline + budget reservation)
       -> classify -> R1 -> Arbiter -> votes -> moderator -> R2 -> judge
       -> each call persists outcome + usage before semantic parsing
       -> member results and canonical eligible candidates persisted
  -> terminal session outcome persisted before terminal notification
  -> foreground SSE OR background polling reads the same state
  -> stored UI / JSON / Markdown export use same results/tally/spend
```

```text
queued -> running -> completed
   |         +----> partial / failed / cancelled
   +--------------> cancelled
startup: stale queued/running -> interrupted (not completed)
optional later: interrupted -> new explicitly requested retry run
```

**Semantics:** completed means required result stages produced their expected outcomes; partial retains usable answers with missing/failed stages; failed means no usable required result; judge failure gives a labeled unavailable metric, not fabricated convergence. Define required stages per selected run mode, so skipping round 2 by request is not itself a failure. Persist stage and metric status separately where needed.

Proposed additive schema:
- `sessions`: status, template_id, mode/options JSON, started_at, finished_at, error_code, eligible_candidate_ids, judge_model, prompt/template version.
- `responses`: status, finish_reason, answer_kind (visible/fallback/no-answer), optional redacted error code. Preserve partial text.
- `llm_calls`: session_id, phase, member/model/provider, attempt/outcome, timestamps, prompt/completion/total usage nullable, usage source/estimated flag. Record provider requests without successful JSON too. A failed request may have unknown billable usage.
- Human vote replacement: one human vote per local session identity, transactional upsert. Existing peer/human rows need explicit migration rules rather than indiscriminately adding a unique index over historical duplicates.

Legacy completed/unfinished rows need careful backfill. Non-null elapsed time identifies historical finalization, **not verified successful completion**. Mark legacy outcome as unverified where it cannot be inferred. Never rewrite historical estimated usage as observed.

## 4. Execution sequence

### Step 0 — Baseline and isolated branch

1. Fetch refs; inspect status/reflog for concurrent writers. Create a dedicated implementation branch/worktree from approved base, not this documentation branch by accident.
2. Run `./.venv/bin/python -m pytest -o addopts='' -q`, dependency compatibility and exact audit commands. Capture logs and tracked file baseline.
3. For any migration on live data later, use SQLite's backup API or `VACUUM INTO`, not a bare copy of a WAL-active database. Test restore on a scratch copy. No live migration during routine tests.
4. Extend fixtures so missing real provider credentials are fine and no notification/network can leak. Use TMPDIR under managed scratch.

**Deliverable:** measured baseline and failing regressions for the relevant next step. No wholesale clean-tree reset when work changes underneath the agent; stop and inspect.

### Step 1 / M1.1 — Guard all entry points

Files: `app.py` routes/app setup, proposed `agora/requests.py` and `agora/security.py`; `tests/test_request_validation.py`, `test_security.py`, `test_upload.py`.

- Exact Host allowlist (loopback/localhost with expected port and IPv6 handling; do not pass host:port strings blindly to middleware accepting hostname-only patterns).
- Deny foreign/null Origin on writes; explicit absent-Origin CLI policy plus local capability header. Establish capability without putting it in static files, URLs, reflected pages for arbitrary origins, or logs. Secure read access for confidential transcripts if included in this local policy.
- Require `application/json`, bound stream receipt before JSON decoding; deterministic 400 malformed JSON, 422 schema error, 413 bytes/dimensions, 415 media type, 403 access failure.
- Shared strict booleans/nonnegative budgets/known template/question model. Preserve intentional zero = no user soft cap locally, while server workload limits still apply. No `bool('false')` surprises.
- Single image validator reused by upload AND all council routes; strict decoding/MIME/byte/dimension checks. Reject unsupported remote URLs. Decoder work needs resource bounds.

**Exit:** invalid inputs cause zero calls and no session writes; valid local paths pass. Add tests before fixes, then run full suite.

### Step 2 / M1.2 — Canonical outcomes and working background UI

Files: result/state definitions, `app.py` member/orchestrator/async/poll/export/client; `tests/test_run_states.py`, `test_async.py`, `test_export.py`, `test_orchestrator.py`, browser suite.

- Introduce a typed call/member outcome used at every stream save site. Store visible/partial text once; don't recover private `_full_text` then discard it. Explicit no-visible-answer instead of presenting raw reasoning as verified final text.
- Persist state transitions, finalize in `try/finally`, handle cancellation explicitly (CancelledError is not an ordinary success), classify stale running sessions interrupted on startup.
- Terminal session event/status is authoritative. Stream EOF alone is not success. Notifications occur after terminal persistence and use its state.
- Correct background endpoint for both templates/default; status-aware polling; HTTP checks and controls cleanup; restore session link on reopen.
- Export partial/legacy rows without formatting None; include honest unavailable usage/duration/state markers.

**Exit:** partial failure, complete provider failure, cancel and restart never masquerade as success; successful existing modes remain correct; background browser journey works offline.

### Step 3 / M1.3 — Repair measurement invariants

Files: voting prompt/aggregate/store/replay/human vote; `tests/test_consensus.py`, `test_votes_parity.py`, `test_human_votes.py`.

- Construct/persist eligibility from actual answer outcomes and nonempty text. Decide and document whether partial answers are votable; default exclude failed/no-answer candidates.
- Every eligible candidate, including Arbiter, has content in every voter's prompt; keep truncation policy equal and explicit.
- Schema-validate returned rankings and reasons; stable de-duplication; filter self/unknown/ineligible candidates; bounded IDs/reason.
- Reuse persisted eligibility plus normalized ballots for live, replay, JSON and export. Empty eligible set → none, not a winner.
- Human buttons use template names and only eligible answerers. Replace a human vote transactionally; no repeated-click inflation.

**Exit:** regression for observed duplicate rankings and live 4/replay 2 now passes with equal scores; sparse/erroring ballots, ties, self votes and repeated clicks tested.

### Step 4 / M1.4 — Shared call gateway, every-call ledger and budget

Files: proposed `agora/llm.py` provider gateway, storage, orchestration, stats/footprints; `tests/test_usage.py`, `test_budget.py`, `test_tokens.py`.

- Inject a real or fake provider adapter; one interface owns request outcomes/retry/deadline/accounting across ALL phases. Avoid shallow pass-through modules leaving policy duplicated in callers.
- Capture usage before parsing content, including invalid JSON, empty outputs and judge/classifier failures. Record attempt outcomes and unknown spend explicitly.
- Attach session/phase/model to ledger entries; migrate/retain legacy unattributed usage separately. Sum only compatible units; don't relabel reasoning chunks as tokens.
- Check known spent budget before router and every later phase, including judge. Reserve estimated prompt + output allowance where useful, enforce max output allowance with provider request limits, reconcile afterwards.
- Explain overshoot/unknown usage. Exact total-cost enforcement cannot be promised by a chars/4 estimate; if strict budget is needed, require supported tokenizer/provider capabilities or stop conservatively.
- Drive footprints from session summary totals and call ledger, not only response events.

**Exit:** the invalid-vote 60-vs-22 probe reconciles; no judge call starts after exhausted known budget; UI/session/ledger totals agree within explicitly labeled uncertainty.

### Step 5 / M1.5 — Scheduling, deadlines, heartbeat and client recovery

Files: proposed `agora/runner.py`, provider gateway, SSE adapter, client; `tests/test_concurrency.py`, `test_stream.py`, `test_client_behaviors.py` and browser suite.

- Bounded session admission shared by all three launch routes. Register queue position; permit one active provider call for current shared credential. A semaphore alone is not a queue bound; a bound alone is not serialization.
- Hold provider permit until stream completion/close, release on cancellation/error, avoid deadlock when stages nest. Avoid putting unrelated storage/UI work under provider lock.
- One bounded retry policy aware of SDK retries, jitter/Retry-After, per-call and overall deadlines. Partial stream failures are not transparently restarted; preserve text and offer explicit retry.
- Periodic SSE heartbeat while awaiting slow model chunks using a bounded event queue/task adapter. Cancel producer/subscriber cleanly; no leaked tasks. Decide foreground disconnect cancels its run (recommended), background continues intentionally. Document this contract.
- All skip/failed/partial/cancelled/metric-unavailable events visible. HTTP/SSE errors and polling failure restore controls. Task handles/outcomes evicted after configured TTL; DB status remains authoritative.
- Remove `bytes_buf` and brittle SSE string-splitting. Mark Last-Event-ID unsupported; real replay is M4, not an implied feature.

**Exit:** mixed run concurrency obeys limit; queue-full and deadlines are visible; fake stalled provider sends heartbeat; disconnect frees permits; background survives browser close but startup marks interrupted work honestly.

### Step 6 / M1.6 — Asset/privacy hardening, tests and cleanup

Files: `notify.py`, `verify_models.py`, routes, proposed `agora/static/`, requirements/tooling/CI/README/DEMO.

- Vendor exact audited marked/DOMPurify/highlight.js with license/version/checksum records. Preserve served design; no gratuitous UI rewrite.
- Move inline JS/CSS into static assets; CSP report-only then enforce after malicious Markdown and asset tests. Include connect/img/style/frame policies, not script-src alone; external model-generated image fetches denied/opt-in. Sanitize HTML-only profile as appropriate and validate external link protocols.
- Notifications default off for Agora even if shared Hermes credentials exist; opt-in generic messages, no raw prompt preview. Plain text or escaped formatting; bounded size; fake transport tests. No new bot polling on Hermes' existing bot token.
- Remove DB paths/key fragments/raw sensitive errors from public diagnostics; correlation IDs for redacted logs; declare cloud/Telegram and retention behavior.
- Add pytest, Node and fake-provider browser journeys in CI with advisory and secret scanning. Require Node/browser checks instead of silently skipping them in CI.
- Minimal module extraction after contracts stabilize: storage, provider policy, runner/orchestrator, routes/static. Preserve launcher and avoid import-time DB/config/network side effects via application lifespan/factory. Test seams must follow the canonical owner.

**Exit:** every milestone gate passes; no new High residuals; docs reflect real tests, state, budgets and measurement caveats; user reviews diff before merge/deploy.

## 5. Test coverage map and failure handling

This is a gap map, not a measured coverage percentage. Current 93 tests cover many happy/error seams but not these end-to-end invariants.

```text
HTTP entry
 |- trusted local -> schema -> bounded queue              [existing partial coverage]
 |- hostile Host/Origin/no token -> deny                  [GAP -> integration]
 |- malformed/oversized/image bypass -> 4xx                [GAP -> unit + integration]
run
 |- provider success -> persisted completed                [existing; extend terminal state]
 |- no-content/invalid JSON -> counted, metric unavailable [GAP -> unit]
 |- stream dies -> persisted partial, no fake success      [GAP -> integration]
 |- cancellation/restart -> cancelled/interrupted          [GAP -> integration]
measurement
 |- candidate normalization -> ballots -> tally            [existing partial]
 |- sparse/duplicate/failed ballots -> exact replay        [GAP -> regression]
transport/UI
 |- background -> queue -> poll -> replay/export           [GAP -> browser E2E]
 |- HTTP/EOF/parse errors -> recover controls               [GAP -> browser E2E]
 |- slow model -> timed heartbeat; disconnect cleanup      [GAP -> integration]
assets/privacy
 |- hostile Markdown -> no execution/resource leakage     [GAP -> browser E2E]
 |- notifications/logs -> safe default payload              [GAP -> unit]
LLM behavior
 |- injected questions/evidence -> routing/score integrity [GAP -> EVAL, separate approval]
```

| Failure | Handling required | User-visible result | Verification |
|---|---|---|---|
| Bad request / hostile browser | Reject before work | Specific 4xx | TestClient + browser |
| Queue saturated / rate limit | Bounded wait/reject/retry | Queue/retry banner | Fake clock + concurrent jobs |
| Provider drops after chunks | Partial outcome + cleanup | Partial badge and export | Raising fake stream |
| All models fail | Failed terminal status | Clear failure, no successful notification | Fake failed provider |
| Invalid vote/judge JSON | Record usage + reject metric | Missing/invalid vote or metric unavailable | Unit + ledger equality |
| Restart mid-run | Persist interrupted marker | Recoverable interrupted history | Old/new app instances with same scratch DB |
| Unknown spend | Nullable estimated ledger | Uncertainty label, no billing claim | No-usage fake chunks |
| CDN/assets blocked | Self-host / safe error | Readable UI or explicit initialization failure | Browser network/CSP test |
| Notification rejected | Separate notification outcome | Run stays correct | Fake transport exceptions |
| Foreground fetch/poll error | finally cleanup / retry bounds | Usable controls and session link | Browser E2E |

A silent failure with neither handling nor regression coverage is an M1 blocker. Prompt/model changes need separate eval approval and a baseline; cloud evals consume quota and are not part of the offline audit.

## 6. Verification commands and rollback

Run after each work package:

```bash
./.venv/bin/python -m pytest -o addopts='' -q
uv pip check --python .venv/bin/python
uvx pip-audit --no-deps --disable-pip -r requirements.txt -r requirements-dev.txt -s osv
uvx pip-audit --no-deps --disable-pip -r requirements.txt -r requirements-dev.txt -s pypi
```

Add the chosen browser runner and pinned JS audit commands when tooling is introduced; do not invent a command before it exists. Parent or independent reviewer reruns behavior gates, not just child-agent summaries. A live smoke test is optional and must be explicitly authorized with a small quota cap.

Rollback is per focused commit on an isolated branch. Additive migrations should allow the previous app to read old fields while new fields remain; prove this on a copy. Restore a DB backup only after stopping the relevant process and preserving newer data. Never use blanket `git checkout .`, broad `pkill -f app.py`, or rollback commands that destroy unrelated agent work.

## 7. Parallelization and estimates

Until `app.py` ownership is separated, implement behavior steps sequentially. Review/test-spec work can run in parallel read-only. M1.3 and M1.4 may later use separate worktrees once state/provider seams are real; static asset/privacy work can branch independently only with clear file ownership. Parent reconciles and runs every gate; no autonomous merge/deploy.

Relative sizing: input/security **medium**; state/background **large**; voting **medium**; accounting/provider policy **large**; scheduler/transport **large**; assets/privacy/CI **medium**. These are complexity labels, not promised completion dates. No calendar due date, developer-day total or speedup is established without implementation feedback.

## 8. NOT in scope / deferred alternatives

- Full event sourcing: unnecessary for current fixes. Persist canonical state/results first; bounded events only when reconnect is funded.
- Redis/Celery/distributed workers: extra failure modes for a one-user local app; current scheduler is process-local by design. Multiple server processes require a new scheduler coordination design.
- Immediate wholesale modularization/frontend rewrite: masks defects and creates merge collisions; extract earning seams incrementally.
- Search/doc upload/skeptic/provider expansion: valuable but after M1. Do not call prompt-injected documents low risk.
- Public sharing/auth/hosting: separate approved product milestone; local capability is not tenant authorization.
- Measured quality/latency claims: require repeatable evals in the exact council/provider configuration. Agreement direction is not evidence of correctness.
