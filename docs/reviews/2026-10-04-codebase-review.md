# Agora codebase and security review

Reviewed 2026-10-04 JST. Full local snapshot at `599c4e6eb9ca0110995550830f0886e937c42c73`, not a recent-commit diff. At discovery, `main` was clean and matched freshly fetched `origin/main` (divergence `0 / 0`). Line references below refer to that snapshot.

## Verdict

**Good experimental foundation; not ready for public exposure or claims of dependable run/measurement integrity.** Keep the single-process FastAPI + SQLite design. Fix the local browser trust boundary, workload admission, run status, voting, and accounting before expanding the product.

**No confirmed Critical finding under the documented single-user, loopback-only deployment. Six High and six Medium findings follow.** High correctness findings threaten Agora's principal product promise: a deliberation whose transcript and measurements can be trusted. Public deployment without authentication and authorization is a release blocker, not evidence that this loopback app is currently internet-exposed.

## What was actually verified

| Check | Result | Limits |
|---|---|---|
| `./.venv/bin/python -m pytest -o addopts='' -q` | **93 passed, 1 warning in 1.80s** | Fake models and test DB; includes Node syntax check, not browser journey coverage |
| `uv pip check --python .venv/bin/python` | All **31** installed packages compatible | Compatibility does not imply safety |
| `uvx pip-audit --no-deps --disable-pip -r requirements.txt -r requirements-dev.txt -s osv -f json` | **31 packages, 0 known advisories, 0 skipped** | Exact pinned manifest versions; no new dependency resolution; no JS/CDN scan |
| Same audit with `-s pypi` | **31 packages, 0 known advisories, 0 skipped** | PyPI cache warnings occurred; queries completed successfully |
| `detect-secrets scan --no-verify` over all 28 tracked files | Three hits, all the same deliberate dummy test key | Triaged against `tests/conftest.py:27`, `tests/test_harness.py:13`, old plan:228; not a history-wide secret audit |
| Bandit on four executable Python files | Three Low `except: pass` warnings; one Medium `urlopen` warning | `notify.py` URL has a fixed HTTPS Telegram prefix, so B310 is not an arbitrary-scheme exploit |
| Isolated Python/TestClient probes | **18 recorded observations** | Scratch DB, fake models, dotenv loading disabled, Telegram replaced by no-op |
| Node VM probes of the actual `convene` function | **4 recorded cases** | Function-level execution with mocked DOM/network, not a real browser |
| Additional Borda-parity probe | Live Arbiter points **4**, stored replay **2** | Same scratch session, sparse/erroring peer ballots |

Evidence is retained under `captures/review-2026-10-04/`. No live model calls, Telegram sends, deployment actions, or live database probes were performed. A clean advisory scan is **not** a clean application-security audit. No current exploitable dependency CVE or active secret leak was established.

## Threat model

- Agora intentionally binds `127.0.0.1:8765` and has no user login (`app.py:2635`, README known limitations).
- A hostile website visited while Agora runs, a malicious/pasted question, and any local process able to reach the listener are relevant threats.
- Browser same-origin policy prevents ordinary cross-origin reads. It does not necessarily prevent writes. Modern browser local-network permissions/private-network protections can block particular drive-by paths; they are not an application control.
- DNS rebinding is a conditional exposure: Host acceptance is reproduced, but an end-to-end DNS/browser attack was not attempted. Reachability, browser policy, and attacker DNS behavior matter.
- Questions and responses are sent to a cloud provider and stored locally. Agreement is not correctness, and the judge's estimate is not calibrated confidence.

## 🔴 Critical

**None confirmed in the current local threat model.** Do not bind to `0.0.0.0`, publish a tunnel, or deploy publicly until authentication, ownership authorization, HTTPS, deployment limits, and proxy behavior have been designed and tested.

## 🟡 High

### S01 — Localhost API accepts hostile browser origins and arbitrary Host values

**Locations:** `app.py:459`, `1623`, `1672`, `2534`, `2552`, `2575`, `2635`.

```python
app = FastAPI(title="Agora — Ollama Cloud Council")
body = await request.json()  # POST handlers ignore Content-Type/Origin
uvicorn.run(app, host="127.0.0.1", port=8765)
```

**Reproduced:** `Host: attacker.example:8765` on `/health` returns 200. A POST with `Origin: https://attacker.example` and `Content-Type: text/plain` starts `/api/council`, returns SSE, and makes **four fake model calls**. A similarly shaped vote request writes a ballot. No permissive CORS header is needed to cause these side effects.

**Impact:** quota burn and unwanted session/vote writes through a browser able to reach loopback. Missing Host validation also leaves a conditional DNS-rebinding path to transcript reads and API actions.

**Fix:** exact local Host allowlist; reject foreign and `null` browser Origins on state-changing routes; enforce JSON media type; issue a random per-launch local capability/CSRF token, required on state-changing requests. Protect transcript access with the capability when a local client stronger than browser-only protection is needed. CORS is not a replacement. CLI requests with no Origin need an explicit policy, preferably a capability header. Do not store tokens in URLs or logs.

**Regression:** hostile Host → 400; foreign/null Origin → 403 before any DB/model write; text/plain JSON → 415; allowed local browser and authenticated CLI paths work.

### S02 — Workload and request admission are unbounded

**Locations:** `app.py:382`, `396–399`, `1696–1714`, `2552–2559`, `2195–2196`.

```python
ASYNC_TASKS[session_id]["task"] = asyncio.create_task(_run_async_council(...))
question = body.get("question", "").strip()
max_session_tokens = int(body.get("max_session_tokens", 0) or 0)
```

No server concurrency limit or queue limit protects the documented single-request provider tier. Finished task entries never expire; `bytes_buf` retains an unused copy of the entire SSE stream. Question/body size is unbounded; upload size is checked only after the full JSON body is materialized.

**Reproduced validation failures:** malformed JSON, an array body, a null question, and an invalid budget each return 500. Resource-exhaustion load was deliberately not run.

**Fix:** one shared bounded admission queue for foreground/template/background runs; serialize provider calls, not merely each session's loop; stream-read body limit before parsing; shared strict Pydantic request models; bounded questions/images/budgets; deadlines; completed-task eviction and removal of unused buffering. Return 4xx/429/503 instead of spawning unlimited work.

**Regression:** all bad shapes produce deterministic 4xx; oversized/chunked body rejected before materialization; queue full produces 429 + Retry-After; mixed foreground/background requests never exceed configured provider concurrency; completed handles are pruned without deleting stored results.

### C01 — Background mode in the UI calls a streaming endpoint

**Locations:** `app.py:879–905`.

```javascript
let endpoint = "/api/council";
if (templateSelect.value) endpoint = "/api/council/from-template";
if (document.getElementById("bgRun").checked) {
  const start = await (await fetch(endpoint, { /* ... */ })).json();
}
```

The background branch never selects `/api/council/async`. It parses an SSE response as JSON. Node execution reproduced the wrong URL for both auto-routed and curated councils. The fake response returned an error object; real SSE JSON parsing will fail, potentially after work has already run.

**Fix:** explicitly select `/api/council/async` in background mode, retain `template_id`, check response status, and await polling with cleanup. Add bounded polling failures and session-ID recovery.

**Regression:** both background modes POST the async route, begin polling its ID, and reconstruct completed results. Exercise this as a browser journey, not only a source-string assertion.

### C02 — Failed/interrupted work is represented as successful completion

**Locations:** `app.py:431–434`, `1729–1749`, `2035–2055`, `2229–2234`, `1334–1347`, `1520–1521`.

```python
except Exception as e:
    yield {"type": "error", "member": member["id"], "error": str(e)}
# Falls through to unconditional done
# Poll fallback: any session row in DB -> status completed
```

**Reproduced:** a stream raising after a partial chunk emits `error` then `done`, persists partial text as an ordinary response, and lets the UI overwrite its error with done. When every fake provider call fails, `_run_async_council` still records `completed` with zero responses. A session created but not finalized polls as completed after memory loss. Exporting that row returns 500 because formatting `None` totals/duration fails.

**Fix:** persisted session/member outcomes; explicit `completed`, `partial`, `failed`, `interrupted`, `cancelled` semantics. Preserve partial text and spend without labeling it complete. Emit a terminal session result and use it for background status and notifications. Export incomplete history with an explicit state label, not fabricated zero-cost completion.

**Regression:** initial failure, partial stream failure, all-members-fail, judge-only failure, user cancellation, and restart during execution produce distinct expected states; partial export works; UI never overwrites an error with unqualified success.

### C03 — Peer-ranking measurements are not internally consistent

**Locations:** `app.py:2237`, `2288–2294`, `2344–2352`, `2075–2094`, `2614–2617`.

```python
valid_ids = sorted(round1_voices.keys())
ranked = [cid for cid in raw if cid in valid_ids and cid != voter["id"]]
valid = sorted({cid for ranked in rankings.values() for cid in ranked} | set(rankings))
```

Four problems affect the core metric:
1. Duplicate candidates are not removed. Repeated IDs earn extra Borda points; the probe stored `['arbiter', 'arbiter']` and inflated totals.
2. Failed/empty non-Arbiter voices remain dictionary keys and therefore eligible, despite the README promise that members with no text are excluded.
3. Arbiter is eligible when it spoke, but its answer is omitted from the voters' `vote_voices_block`. Voters rank a candidate whose answer was not provided.
4. Live tally uses the full eligible set; replay rebuilds the set from ballots/voters. A member nobody ranked can disappear and change the score scale. **Reproduced live 4 vs replay 2** for the same Arbiter ballot.

**Fix:** persist one eligible-candidate set; nonempty successful/explicitly eligible partial answers only; include every eligible answer in each voting prompt; stable deduplication and schema validation of ballots; use the identical aggregate inputs in SSE, JSON, export, and replay.

**Regression:** duplicate/self/unknown/empty candidates filtered; Arbiter text is in prompt if eligible; sparse and failed ballots preserve exact live/replay equality.

### C04 — Usage accounting drops calls; budget does not govern every phase

**Locations:** `app.py:1815–1834`, `2326–2337`, `2361–2365`, `2509–2513`.

```python
if not vote_text:
    yield ...
    continue  # skips usage accounting
except json.JSONDecodeError:
    yield ...
    continue  # also skips usage accounting
if round2_voices:
    consensus = await judge_convergence(...)  # no budget check
```

**Reproduced:** invalid vote completions consumed **60 fake usage tokens** across the run, but the session and ledger reported **22**. With budget 32, the judge started after accumulated usage reached 32, ending at 39. The documented soft cap allows one in-flight call to overshoot; starting another call after exhaustion is a separate bug.

Classifier and judge can also record usage in the ledger yet return no session usage on parsing failure. Fallback estimates lack prompt/reasoning accounting and are not appropriate for billing. Frontend footprints sum response/member events, omitting router/voting/judge calls.

**Fix:** a common LLM-call record with session, phase, outcome, observed/estimated usage; record usage before parsing and regardless of semantic success; all phases use one budget guard. Preserve unknown usage as unknown/estimated, not zero. Use stored totals for UI footprints. Keep the soft-limit caveat and do not claim a hard provider-token guarantee.

**Regression:** valid/invalid/empty completions, failed measurement parsing, unknown usage, partial stream and retries; ledger/session/UI reconciliation; no additional call after a known exhausted budget.

## 🔧 Medium

### S03 — Image validation is bypassable and does not validate image bytes

**Locations:** `app.py:2534–2547`, `1629`, `1677`, `2558`, `1965–1974`.

**Reproduced:** `/api/upload` accepts `mime: text/html` and `data_base64: not!base64` with 200, returning a data URL. Every council route also accepts arbitrary `image_data_url`, bypassing the upload check entirely.

**Fix:** one validator for all entry paths; strict base64 decoding; decoded-size and pixel/dimension ceilings; limited raster MIME types with verified bytes and optional safe re-encoding; reject remote URLs/SVG unless explicitly designed. Filename remains metadata, not a filesystem path.

**Tests:** malformed encoding, claimed-vs-real MIME mismatch, direct data-URL bypass, oversized bytes/pixels, valid PNG/JPEG/WebP. This is **not confirmed browser XSS or server SSRF**: current preview is an `<img>` and Agora forwards URLs to the model provider rather than fetching them locally.

### S04 — Executable browser dependencies drift outside the dependency audit

**Locations:** `app.py:467–470`, `724–729`, `1127`, `1327`.

```html
<script src="https://cdn.jsdelivr.net/npm/marked/marked.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/dompurify@3/dist/purify.min.js"></script>
```

No exact pin for marked, only major pin for DOMPurify; no integrity attributes or CSP. The sanitizer itself depends on mutable remote executable content. Python advisory results say nothing about these scripts.

**Fix:** vendor audited exact releases with provenance/checksums, or exact pin + SRI; move script code out of inline HTML to support a restrictive CSP, initially report-only while compatibility is tested. Keep sanitization on both live and replay paths. Block unexpected external image/resource loads from model Markdown or make them explicit opt-in.

**Tests:** JS dependency advisory gate and integrity verification; actual malicious Markdown fixtures in a browser; offline asset loading; CSP behavior. No current sanitizer bypass or specific vulnerable JS release was demonstrated.

### S05 — Privacy and operational diagnostics need safer defaults

**Locations:** `app.py:35`, `437–454`, `1447`, `2007–2009`; `notify.py:17`, `20–24`, `30–31`; `verify_models.py:22`.

Background completion automatically includes question text in Telegram when shared Hermes credentials exist. Telegram uses raw Markdown. Missing credentials log the message/question to stderr; provider errors may be reflected to users. Health leaks the absolute DB path; the connectivity probe prints part of the API key.

**Fix:** explicit Agora notification opt-in; generic notifications by default, prompt preview only by consent; plain-text Telegram or escaped formatting; redact public errors/logs; remove paths and key fragments. Document cloud transmission and retention; local restrictive DB/file permissions. Prompt injection remains a **model-integrity risk**, not arbitrary-code execution: bound and label untrusted context, validate routes/rankings/scores, add adversarial evals, and never treat delimiters as a security guarantee.

**Tests:** captured notification payload excludes prompts by default; hostile Markdown stays literal; diagnostics contain no key/path fragments; notification failure cannot turn a successful session into a failed run.

### C05 — Reasoning-only fallback is lost between provider and persistence

**Locations:** `app.py:2041–2054`, `2227–2234`, `2265–2272`, `2412–2419`, `2457–2464`, `2495–2502`.

`call_member` recovers reasoning into `_full_text`, but orchestration persists only accumulated `delta` text and strips private fields from SSE. **Reproduced:** thinking events contained fallback text, yet all stored answers were whitespace. The member helper's fallback test does not prove full-pipeline recovery.

**Fix:** explicit outcome containing visible answer, optional reasoning summary, and finish reason; use that canonical result in persistence. Prefer retrying a reasoning-heavy completion with an appropriate output budget or label no visible answer. Do not silently promote raw chain-of-thought to a vetted final answer.

**Tests:** reasoning-only completion through the orchestrator and export/replay; no empty candidate falsely eligible; visible-content and no-content states differ.

### C06 — Streaming/retry/client error handling is incomplete

**Locations:** `app.py:908–928`, `1080–1094`, `1251–1255`, `1277–1279`, `1999–2017`, `2148–2155`, `2240`, `2524`.

Node probes show foreground network failure leaves controls disabled, and an HTTP 400 is labeled complete. Most budget skip events have no UI handler. Poll errors retry indefinitely. Heartbeats are stage markers, not periodic during long provider waits. `Last-Event-ID` is only logged, with no replay. Classify/vote/judge lack the same application retry policy as member creation; SDK retry behavior may still apply, so this is not a claim of zero retries at every layer.

**Fix:** HTTP checks and try/catch/finally; bounded polling and explicit terminal events; generic skip/partial/error UI; periodic timed heartbeat independent of model chunks; one retry/deadline policy accounting for SDK retries. Document resume as unsupported until producer and reconnecting client are both implemented. Do not blindly retry mid-stream calls that already emitted content.

**Tests:** network/HTTP/malformed SSE/EOF failure, every skip phase, stalled fake model plus timed heartbeat, cancellation cleanup, retry exhaustion; reconnect must not create an accidental second paid run.

### A01 — One large module and shallow frontend tests conceal cross-layer defects

**Locations:** `app.py` (2,635 lines), `tests/test_client_js.py:27–69`, `75–119`, `132–162`, `AGENTS.md:19–23`.

The same file changes for storage, provider policy, prompts, routes, and UI. Request parsing and member-result handling are repeated. Frontend tests mostly assert source strings/syntax, which passed while background dispatch was broken. Import-time credential loading/client creation/DB migrations complicate isolation and reuse.

**Fix:** establish canonical requests, call outcomes and persisted session state first; extract storage/provider/orchestration/UI one seam at a time, preserving `python app.py`. Use real and fake adapters at the provider seam. Add behavioral browser tests and repository CI/advisory/secret gates. No framework rewrite, microservices, Redis, or numerical coverage promise is justified now.

**Tests:** imports without live side effects, all old contracts still pass, fake-provider browser journeys and migration tests. Remove unused `bytes_buf`, SSE string parsing and dead template `route` variable as part of scoped follow-ups.

## Standards axis

AGENTS.md documents the current single-file structure, so file size is a **possible divergent-change smell**, not a violated module-size rule. The proposed seams earn their keep by consolidating policy now repeated across routes/phases. Stable council IDs/model tags, offline testing, four-space style, output escaping and localhost binding should be preserved. No formatter exists, so stylistic churn is not a priority.

## Spec/documentation axis

Current README promises background runs, exclusion of no-text answers, equivalent live/replay votes, every-call accounting, and valid disconnected session history. C01–C05 show partial or incorrect behavior against those claims. README says 91 tests while execution found 93; its schema omits `tokens_estimated`. The old Phase-7 plan is historical context, not the current spec. Git, tests, WAL/FKs/indexes, token usage-chunk handling, duplicate-Moderator prevention, safe Markdown, and TTFT/rate-limit display already exist and should not be rebuilt.

## Recommended improvements and future features

| Order | Feature | Value | Prerequisites / risks |
|---|---|---|---|
| 1 | Judge/model/prompt provenance + evaluation fixtures | Makes a measured result reproducible and inspectable | Correct accounting/outcomes first; agreement is still not accuracy |
| 2 | Search, pagination, retention/delete controls | Makes accumulated deliberations usable and gives privacy control | Additive SQLite/FTS tests; delete only after explicit user action |
| 3 | Bounded document attachment with source references | Turns long-context council members into a practical spec/policy advisor | Cloud/privacy disclosure, context budgets, injection and citation evals; not merely one huge prompt |
| 4 | Skeptic/Gadfly council plus evidence/dissent view | Tests whether consensus hides errors and sharpens Agora's differentiator | Compare against control cases; no unsupported accuracy claim |
| 5 | Hybrid local/cloud provider registry | May reduce cloud contention and improve privacy choice | Per-provider concurrency, capabilities and measured latency; local inference is not guaranteed faster |
| 6 | Durable event replay + reconnecting client | Survives transient disconnects without duplicate work | Stable job state + bounded retention; not full event-sourcing architecture |
| 7 | Adaptive rounds and stop policies | Spend more only where useful | Budget correctness, adversarial evals; moderator saying DONE is not proof of truth |
| Later | Dedicated Telegram bot, PDF, RAG, teams/share links | New distribution/workflows | Separate bot token; do not steal Hermes polling token. Auth/ownership before sharing. RAG only after real document demand |

**Next milestone:** [Trusted Local Deliberation](../milestones/2026-10-04-trusted-local-deliberation.md). **Execution draft:** [Implementation plan](../plans/2026-10-04-trusted-local-deliberation.md). These are local review artifacts, not GitHub milestones or implementation approval.
