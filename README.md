# 🏛️ Agora — a council of independent models

Agora is a local deliberation platform. You ask a question; a **council of six
independent models** answers it, a moderator isolates the sharpest point of
disagreement, the council debates that point in a second round, and an arbiter
writes the verdict.

Every deliberation is measured: members **rank each other's answers**, and a
neutral judge scores **how much the council agreed before and after the second
round**. That measurement is the thing a single model answering alone cannot
produce.

Served with FastAPI + Server-Sent Events, persisted to SQLite, streamed into a
single-page UI.

---

## The council

| | Member | Provider | Model | Role |
|---|---|---|---|---|
| ⚡ | **The Herald** | OpenRouter | `nvidia/nemotron-3.5-lightning:free` | Classifies the question and routes it. **Never answers** — so it also judges convergence. |
| 🔍 | **The Scholar** | OpenRouter | `nvidia/nemotron-3-ultra-550b-a55b:free` | Long-context research and synthesis |
| 👁️ | **The Seer** | Nous Portal | `ornith/ornith-1.5-122b:free` | Vision, code, creative and visual thinking |
| 🧠 | **The Sage** | Nous Portal | `reflection/beam-1.0-501b-a23b:free` | Deep reasoning, math, careful analysis |
| 🎭 | **The Moderator** | Nous Portal | `poolside/laguna-s-2.1:free` | Finds the fault line, asks the follow-up |
| 👑 | **The Arbiter** | OpenRouter | `nvidia/nemotron-3.5-super-vl:free` | Final synthesis, citing who said what |

Six members, but five voices — the Herald only routes. The Arbiter is always
routed regardless of classification.

Every model above is on a provider's **free tier** (advertised price zero). The roster
deliberately spans two providers: both returned `429`s under ordinary load when
measured, so one provider's bad minute should not take the council down. Provider and
model are declared per member in `agora/catalog.py`; the endpoints and keys live in
`agora/config.py`.

**Curated councils.** Five ready-made councils swap the personas for a domain:
`code-review`, `essay-grade`, `trip-plan`, `decision-help`, `research`. They reuse
the same six model tags and override names, emoji, roles and system prompts. Pick
one from the dropdown; the cards re-skin accordingly.

The workspace has one **Run analysis** action. Open **Run options** to include
all members, skip round two, or skip the council vote before starting. Completed
sessions lead with the **Council answer**, source passages and unresolved dissent;
member responses and technical voting details are expandable. Consensus does
not establish truth, and resolved citations do not establish claim support.

**Stop run** ends foreground observation and requests cancellation through the
existing disconnect behavior; the browser does not confirm a durable server
outcome. **Stop watching** leaves background work running. Reopen it from Sessions
to inspect its stored status and results.

## Quick start

```bash
cd ~/Projects/lab/agora
./.venv/bin/python app.py
# → http://127.0.0.1:8765
```

Agora reads its keys from a `.env` in the repository root. Create it from the
committed template:

```bash
cp .env.example .env && chmod 600 .env
```

Every line in the template is commented out on purpose — uncomment only the keys you
are providing. An uncommented `NAME=` with an empty value still counts as "set", and
would shadow a populated value from the fallback store with an empty string.

Startup loads, highest precedence first: the real process environment, then this
repo's `.env`, then `~/.hermes/.env` as a machine-level fallback. Two keys are
required — `NOUS_API_KEY` for `https://inference-api.nousresearch.com/v1` and
`OPENROUTER_API_KEY` for `https://openrouter.ai/api/v1`. Startup refuses, naming the
missing variable, if a provider the roster needs has no key — a council missing a
third of its members is a misconfiguration, not a degraded mode. The Nous Portal key
must be a **static API key** from `portal.nousresearch.com → API Keys`; Portal accepts
bearer auth only and mints no long-lived app credential through OAuth.

`.env` is gitignored and must stay that way. `.env.example` is the only dotenv file in
version control, and it holds variable names with no values.

**The venv has no pip** — it was created with `uv`. Install anything with
`uv pip install --python .venv/bin/python <package>`.

## Local security boundary (M1.1)

Install the pinned runtime requirements before launching:
`uv pip install --python .venv/bin/python -r requirements.txt` (includes Pillow).
Open `http://127.0.0.1:8765/` first: the browser bootstraps a random per-process
capability using a same-origin, non-simple request. Nothing is stored in URLs,
localStorage or source files. An HttpOnly, SameSite=Strict session cookie permits
read-only history/stats/export navigation; **writes require the capability header**.
Cookies are not port-scoped: do not assume another local process is untrusted or
that this cookie isolates users. Browsers omitting Fetch Metadata still face
Origin/header checks and the same-origin policy. Use canonical API paths without
trailing slashes; the UI deliberately refuses redirects rather than forwarding a
capability to a redirected target.

- Only exact `127.0.0.1`, `localhost` or `[::1]` Hosts at the configured port are
  accepted. Browser Origin must match the request's loopback origin exactly;
  foreign/null Origins and cross-origin Fetch Metadata are rejected. No CORS.
- `AGORA_PORT` changes the loopback port and its allowlist together (default 8765).
  For `uvicorn app:app --port N`, also set `AGORA_PORT=N`; a mismatch fails closed.
  `python app.py` still binds **127.0.0.1**, not a public interface. Do not place
  this behind a proxy/tunnel or expose it to a LAN. **This is not multi-user auth.**
- CLI/local processes are trusted. Bootstrap with `GET /api/local-capability`
  and `X-Agora-Bootstrap: 1`; retain the returned `token` only in memory and send
  it as `X-Agora-Capability` on subsequent requests. Don't print or persist it.
- Restart revokes previous launch capabilities. The UI retries a boundary-denied
  request once after rebootstrap; unrelated 403s are not retried.
- JSON objects only: booleans/integers/strings are strict; unknown fields and
  conflicting `template`/`template_id` aliases are rejected. Missing/blank
  questions now return **422**, not the older 400. Unknown template IDs remain 400.
- Raw write bodies: **7,100,000 bytes**, including chunked requests. Question:
  **10,000 characters**; vote reason: **2,000**; budget: integer **0–1,000,000**
  (0 means no user token threshold; admission and time limits still apply).
- Images: single-frame **PNG/JPEG/WebP** only; **5 MiB** before and after
  normalization, **16 million pixels**, and **8,192 px** per dimension. Strict
  base64, MIME/format verification and full pixel decoding apply both to upload
  and to direct images on all three council routes. Re-encoding strips metadata
  and appended content; JPEG/WebP can be recompressed. `size_bytes` is the exact
  length of the decoded **returned normalized image**. SVG/GIF/animation are refused.
- Errors: malformed JSON/duplicate keys **400**; Host **400**; Origin/capability
  **403**; body/image size **413**; media type **415**; payload/image shape **422**.
  Public `/health` no longer discloses the DB path. API docs UI is disabled.

Browser asset/CSP and notification privacy hardening are implemented locally in
M1.6 below. Usage accounting and bounded scheduling are covered by M1.4–M1.5,
and voting invariants by M1.3.

### Durable outcomes and background mode (M1.2)

**Background** now submits both auto-routed and curated councils to
`POST /api/council/async`. The selected template is persisted, along with run
options. The browser stores only the session ID in `?session=<id>`; reopening
polls the same run and does not queue another model job. This restores observation,
not execution resume. A restart marks unfinished work **interrupted**, not complete.

The same durable state drives foreground terminal SSE, background polling,
Session JSON, history and Markdown export:

| State | Meaning |
|---|---|
| `queued` / `running` | Admitted / executing; not a successful result yet |
| `completed` | Required stages for the selected mode returned their expected outcomes |
| `partial` | Usable visible text remains, but a member, requested vote or metric stage is missing/failed |
| `failed` | No usable visible answer; reasoning alone is not a final answer |
| `cancelled` | Work was cancelled or the foreground client disconnected |
| `interrupted` | Previous process ended with queued/running work; no automatic retry |
| `legacy_unverified` | Historical result whose success cannot be retrospectively certified |

Only the persisted `session_end` event can confirm a foreground terminal outcome.
EOF alone is not success. Each member has its own status/answer kind; visible
prefixes survive errors, cancellation and crash recovery without duplicate response
rows. `answer_kind` describes availability; status and finish reason say whether
a visible prefix completed. Classifier fallback remains partial in auto/force-all
modes; curated templates bypass classification. Requested skip flags are not failures. Reasoning remains diagnostic, never promoted to verified answer text.
Convergence has separate `available`, `unavailable` or `not_requested` labeling;
an unavailable requested metric makes an otherwise usable run partial.

Partial and legacy exports work with missing duration/usage, explicitly labeled
**unavailable**. Null is not an observed zero. Counts remain **recorded subtotals**,
not a billing guarantee: unknown spend and output-only estimates remain explicit. Vote/tally
parity is covered by M1.3. Background notifications are default-off. Explicitly enabled notices contain only
a generic terminal status; notification outcomes are recorded separately.

On launch, additive migration preserves old values and labels old outcomes
unverified. Before upgrading a live database, stop the old server and use SQLite's
`Connection.backup` or `VACUUM INTO`, not a bare copy of a WAL-active database.
Backup/restore and migration were exercised on an old-schema **scratch** copy;
no live database migration was performed during verification. M1.2 evidence is in
[`captures/m1-2-outcomes-2026-10-04`](captures/m1-2-outcomes-2026-10-04).

### Usage, budgets and scheduling (M1.4–M1.5)

All classifier, member, voter and judge calls use `agora/llm.py`. Usage is recorded
before output parsing, including empty/invalid responses, retries, failures and
cancellation. Session JSON exposes an attempt ledger with session, phase, member,
model, provider hostname, outcome and usage source. Provider-reported usage,
output/reasoning character estimates, unknown usage and legacy unattributed rows
stay distinguishable. The UI uses ledger call counts and labels estimated/unknown
usage. Existing database rows are preserved by additive migration.

`max_session_tokens` is a **soft threshold**: once known recorded spend reaches
it, no further provider attempt starts, including the judge. An in-flight call can
overshoot; missing provider usage and output-only estimates cannot establish a
maximum bill. Zero disables this user threshold, not scheduler limits.

All three launch routes share bounded admission: by default **2 active sessions
and 4 waiting sessions**, with **one provider call at a time** across them. A full
queue returns **429** with `Retry-After`, before creating a session or model task.
Waiting position is available in SSE/background polling. The provider permit is
held through stream consumption and bounded close (up to one second cleanup
grace); retries release it during
backoff, honor numeric `Retry-After`, add jitter and stop at the call deadline.
SDK automatic retries are disabled. Partial streams are never silently restarted.

| Environment variable | Default | Meaning |
|---|---|---|
| `AGORA_MAX_ACTIVE` | `2` | Admitted sessions |
| `AGORA_MAX_QUEUED` | `4` | Waiting sessions; zero disables waiting |
| `AGORA_CALL_TIMEOUT` | `180` | Seconds including provider wait/retries/streaming |
| `AGORA_SESSION_TIMEOUT` | `900` | Seconds including session queue time |
| `AGORA_HEARTBEAT_INTERVAL` | `10` | Seconds between SSE comments while idle |

Timeouts preserve visible prefixes and persist partial/failed terminal outcomes.
Closing a foreground connection cancels its run and frees admission/provider
resources; background jobs continue independently. Finished background task
handles are removed immediately; stored outcomes remain available in SQLite.
Restart still marks unfinished work interrupted. `Last-Event-ID` replay is
unsupported: foreground launch routes reject that header; inspect a stored session instead.

Offline CI requires Python and Node checks without skipped tests. These changes
have local fake-provider/temporary-database and Node behavior coverage; they do
not establish live provider connectivity or actual browser/network behavior.

### Browser privacy and module ownership (M1.6)

The UI loads only local, exact-version Marked, DOMPurify and Highlight.js assets.
`agora/static/vendor-manifest.json` records upstream archives, integrity hashes,
licenses and file checksums; its lockfile is audited with npm. CSP is enforced:
self-only scripts/connections, no inline scripts or event handlers, no framing or
objects. Existing inline **styles** remain permitted for layout; this is a known
residual, not unrestricted script execution. Model Markdown is sanitized, media
and images are removed, and links are restricted to safe HTTP(S)/fragment URLs.
User-uploaded normalized image previews continue to work locally under CSP.

Notifications require `AGORA_TELEGRAM_ENABLED=1` plus `TELEGRAM_BOT_TOKEN` and
`TELEGRAM_HOME_CHANNEL`. They send fixed plaintext terminal-state messages only.
`notification_status` distinguishes disabled, sent and unavailable outcomes from
the council's result. Historical notification outcomes remain unverified.
Unexpected errors use safe diagnostic codes/reference IDs without raw provider
exceptions, keys, prompts or database paths. The intentional live model probe
loads configuration only when executed and never prints key fragments or answers.

Questions, normalized uploads and deliberation context go to the configured cloud
provider during real runs; Telegram receives only an opted-in generic status.
SQLite retains questions and visible model outputs locally until you remove or
archive the database; there is no automatic retention expiry. Keep it private.

| Module | Responsibility |
|---|---|
| `app.py` | Thin localhost launcher and ASGI export |
| `agora/application.py`, `config.py` | Factory, explicit settings, startup/shutdown |
| `agora/routes.py` | HTTP handlers and response adaptation |
| `agora/service.py` | Injected Runtime, council orchestration and task ownership |
| `agora/storage.py` | Store, SQLite operations and additive migrations |
| `agora/llm.py`, `runner.py` | Provider policy, admission, deadlines and SSE transport |
| `agora/security.py`, `browser.py`, `diagnostics.py` | Local trust boundary, assets/CSP and safe errors |
| `agora/ui.py`, `agora/static/` | HTML views and canonical browser JavaScript/CSS |

Importing `app` does not load credentials, open SQLite, construct provider clients
or exit. The lifespan initializes and recovers the Store and closes owned resources.
Tests inject a Runtime with a fake client and disposable Store; each application
owns its scheduler, provider limiter and task registry. UI changes belong in the
static files; no test-only inline script copy exists.

### Explainable decision records (M2.1–M2.2)

New admissions freeze model tags/system prompts, template overrides, orchestration
prompts, normalized options, SDK version, policy settings and hashes of the
question/uploaded image. Each submitted provider attempt records its actual
message/request parameters and SHA256, including retry inputs. Auth fields are
excluded; uploaded image bytes are replaced by a digest. Prompt/message text is
retained locally and included in authorized exports, so treat decision exports as
private. Hashes identify content; they are not signatures or a promise that a
provider's model alias refers to immutable weights.

Session JSON and Markdown exports expose provenance. Historical runs remain
`unavailable`; malformed, unsupported or mismatched records are explicitly labelled.
A later catalog/template change does not rewrite stored records. Image hashes
identify admitted content without retaining pixels; they cannot recreate an image.

`/sessions` now offers Search, State and Council filters plus Previous/Next links.
The capability-protected `GET /api/sessions?q=...&status=...&template_id=...&limit=25&offset=0`
returns items, total, limit, offset, has_more and truncated. Search matches literal
question/intent/answer substrings (`%`/`_` are not wildcards); pages sort by creation
time then ID. Bounds: query 200 characters, limit 1–100, offset 0–100000. Refine the
query when the offset cap is reached. Forms submit only to this origin under CSP.

The repository launcher disables access logging to keep search phrases out of
request logs. For an external CLI launcher use
`uvicorn app:app --host 127.0.0.1 --port 8765 --no-access-log` (set `AGORA_PORT` for
another port). Search terms may still appear in your browser history. Retention
and deletion controls, and dedicated evidence/dissent views remain M2 follow-ups;
this release does not delete or reclassify existing history.

## How a deliberation runs

```
POST /api/council   →   Server-Sent Events
  │
  ├─ Herald      classify → {intent, route}. Free tier is small, so irrelevant members are skipped.
  ├─ Round 1     each routed member answers independently, streamed live
  ├─ Arbiter R1  synthesises round 1, citing members
  ├─ Voting      each member RANKS the others best-first — never itself
  ├─ Moderator   reads all voices → 2-3 sentence synthesis + ONE follow-up question
  ├─ Round 2     members answer the follow-up, now seeing each other's answers
  ├─ Arbiter R2  final decisive synthesis over both rounds
  └─ Judge       scores agreement after round 1 vs round 2 + names the fault line
```

Roughly 30s for a two-call question, 45–75s for a three-member council, and 3–4
minutes for a full five-member two-round debate. The Arbiter cold-starts in
65–130s; the UI shows a live timer so that reads as work rather than as a hang.

### Voting is peer ranking, not a popularity contest

Each eligible round-1 speaker (except the synthesizing Arbiter) returns a bounded
ordered ranking of the *other* eligible answers, best first. A candidate needs a
**completed, visible, nonblank round-1 answer**; failed, no-answer, partial, skipped,
non-speaker and historical-unverified answers are not certified. Partial text
remains in the transcript/export but is deliberately not votable.

### Canonical ballot contract (M1.3)

- The candidate set and selected template names freeze once, after round 1.
  Every voter sees every candidate, **including Arbiter**, with the same
  **300-character visible-answer excerpt**. This is bounded context, not a claim
  that truncated excerpts capture the entire answer.
- Ranking JSON must have valid types: at most **32 IDs**, each **1–64 characters**,
  and a string reason of at most **2,000 characters**. Unknown/conflicting fields
  are rejected. Historical single-choice `{voted_for, reason}` model output is
  explicitly accepted; values are not coerced into strings or lists.
- Stable de-duplication and self/unknown/ineligible filtering happen server-side.
  Invalid or empty normalized ballots are not counted as valid voters. Safe
  invalid/unavailable labels and the canonical absent-voter caveat remain visible
  on live/replay/export, without rendering raw model diagnostics.
- SSE, replay `/votes`, session `vote_summary`/`vote_tally`, Markdown canonical
  ballot JSON, and the browser UI share one aggregate. With N frozen candidates,
  zero-based rank r earns N−r points; the scale never shrinks to mentioned IDs.
- A first-choice tie has **no leader**; zero valid peer ballots has **no winner**.
  Template-named human buttons offer only eligible answers.
- Your authorized human vote is one **transactionally replaceable** ballot. It
  appears separately as `human_vote` and never changes peer plurality, points,
  matrix, leader, consensus or valid-voter count. Late vote callbacks cannot
  overwrite a newer displayed session.
- Additive ballot versioning preserves historical duplicate rows as version 0.
  They appear as `legacy_votes`/**unverified**, not a guessed candidate set or
  certified aggregate. New human voting on uncertifiable history returns 409;
  missing sessions return 404 and ineligible nominations return 422.
- `skip_vote` skips peer requests, not candidate certification. A stored run still
  exposes its eligible set and empty peer measurement; authorized human feedback
  is possible once that set exists. No model calls are added for human feedback.

Evidence and reproducible fake-provider HTTP/Chrome journeys:
[`captures/m1-3-voting-2026-10-04`](captures/m1-3-voting-2026-10-04).
No live migration, model call or Telegram send was performed for this package.

The panel shows:

- **first-choice nominations** (plurality) and rank-aggregate (Borda) points
- the full **who-endorsed-whom matrix**
- and when first choices tie, **"No clear consensus — N-way split"** rather than a
  trophy. A council that split 1-1-1 did not agree, and saying so is more useful
  than picking a winner.

Self-nominations are excluded because they measure nothing: in the pre-fix data,
**6 of 7 votes were members voting for themselves.**

### Convergence — the measurement

After round 2, the Herald (the one member that never contributes an answer, so it
cannot judge its own work) reads both rounds and returns an agreement score plus
the main fault line. The two rounds are compared and the movement is reported.

> **Honest framing:** the direction of movement is the signal. The absolute 0–100
> number is a single judge's estimate and is **not calibrated across models**
> (measured on identical input, `gemma4:31b` returned 20→10 while
> `nemotron-3-super` returned 20→50) **nor across councils** (the same question
> scored 0→80 with three members and 90→100 with six). Read the arrow, not the
> decimal.

### Background runs

Tick **⏱️ Background** to queue a deliberation instead of holding the page open.
The request returns a session id immediately, the UI polls every 4 seconds, and
when it finishes the whole deliberation is reconstructed from storage — cards,
voting panel and convergence panel. Telegram is **off by default**, even when
shared credentials exist. `AGORA_TELEGRAM_ENABLED=1` explicitly enables generic
terminal-status notices without question, answer, session ID, URL or path.

This is the honest answer to "why would I wait four minutes": you don't.

## Demo script (measured, not illustrative)

> 📋 **Presenting this? See [`DEMO.md`](DEMO.md)** — a step-by-step walkthrough with
> pre-flight checks, the narration for each phase, what to point at, the three
> questions you'll be asked with answers, and a fallback table for when something
> misbehaves on stage.

Eleven runs across six council configurations characterise the convergence metric.
The highlights:

| Council | Question | Agreement R1 → R2 |
|---|---|---|
| `essay-grade` (3) | microservices or monolith? | **0 → 80** · converged |
| `research` (3) | microservices or monolith? | **100 → 20** · diverged |
| `essay-grade` (3) | AI code without human review? | **100 → 100** · *(control)* |
| full council (6) | microservices or monolith? | **90 → 100** · converged |

All eleven runs completed with **zero errors** and **zero self-votes** in the
ranking matrix. Full matrix, fault lines and measured timings: [`DEMO.md`](DEMO.md).

> ⚠️ **The arc does not transfer between councils.** The same microservices
> question is `0 → 80` on `essay-grade` and **`100 → 20` (diverges)** on
> `research`. Because `research` scores the *control* question `100 → 100`, that
> divergence is question-driven, not a council artifact.

> ⚠️ **Pick a question–council PAIR, not just a question.** The same
> microservices question moved **0 → 80** with the three-member council and
> **90 → 100** with the full council. The arc depends on who is in the room, so
> verify it in the exact configuration you intend to demo.

The third row is the one that matters: it is the **control**. It shows the metric
reports *no* movement when the council already agrees, so "converged" is a
finding rather than a default. Without it, a sceptic is right to ask whether the
number means anything at all.

Suggested demo: the **microservices/monolith** question on `essay-grade` — a real
business decision with a dramatic arc — with the hotdog question as a memorable
follow-up. Quote the control run when someone asks how you know the measurement
discriminates.

## Endpoints

| Method | Route | Description |
|---|---|---|
| GET | `/` | Council UI (live streaming panels) |
| POST | `/api/council` | SSE stream of a deliberation |
| POST | `/api/council/from-template` | SSE stream using a curated council |
| POST | `/api/council/async` | Queue a background deliberation, returns a session id |
| GET | `/api/council/async/{id}` | Poll a background deliberation |
| GET | `/api/templates` | The curated council catalogue |
| POST | `/api/upload` | Accept an image, return a data URL for the Seer |
| POST | `/api/sessions/{id}/vote` | Replace the separate human vote for an eligible answer |
| GET | `/api/sessions/{id}/votes` | Votes + the consensus aggregate (same numbers as the live stream) |
| GET | `/api/sessions/{id}` | Session JSON |
| GET | `/api/sessions/{id}/export.md` | Markdown export with attribution |
| GET | `/sessions` | Session browser (HTML) |
| GET | `/stats` | Per-member and per-model dashboards (HTML) |
| GET | `/api/stats` | Per-member stats (JSON) |
| GET | `/api/quota` | Per-model call/token totals for today |
| GET | `/health` | Liveness check |

## Request shape

```json
{
  "question": "Should AGI be regulated by a global body?",
  "force_all": false,          // skip routing, call every member
  "skip_round2": false,        // single-round mode
  "skip_vote": false,          // disable peer ranking
  "max_session_tokens": 0,     // 0 = unlimited; soft cap, checked before each call
  "image_data_url": null,      // data URL; forces the Seer into the route
  "template_id": null          // curated council id (from-template endpoint)
}
```

## Data model

```sql
sessions   (id, question, intent, route, created_at, elapsed_total, total_tokens,
            agreement_before, agreement_after, fault_line, notification_status)
responses  (id, session_id, member_id, member_name, round, text, elapsed,
            tokens, reasoning_tokens, tokens_estimated)
votes      (id, session_id, voter_id, voted_for_id, reason, created_at, ranking)
usage      (id, session_id, phase, member_id, model, provider, attempt,
            outcome, usage_source, prompt_tokens, completion_tokens, total_tokens,
            day, tokens, created_at, started_at, finished_at)
```

Foreign keys are **enforced** (`foreign_keys=ON` on every connection), and the
session row is created the moment a stream opens, so a client that disconnects
mid-deliberation leaves a valid session rather than orphaned responses.

## What the numbers mean

- **Tokens are real.** Usage is requested from the provider
  (`stream_options={"include_usage": true}`) and read from the trailing chunk that
  carries it. Where the provider reports nothing, counts are estimated at ~4
  chars/token and flagged.
- **`tokens_estimated`** distinguishes unobserved response usage, including
  historical chunk-count rows and current output-only estimates. `db_stats` **excludes** them from token sums and reports how
  many there are, instead of averaging two different scales together.
- **`/api/quota`** reports recorded daily call/token subtotals, not complete
  every-call billing or a guarantee the next request will avoid 429. Failed or
  invalid parse calls are recorded for new runs. Legacy usage remains unattributed;
  unknown usage is not an observed zero. Session budgets remain soft thresholds.

## Tests

```bash
uv pip install --python .venv/bin/python -r requirements.txt -r requirements-dev.txt
./.venv/bin/python -m pytest --ignore=tests/browser -o addopts='' -q
uv pip install --python .venv/bin/python -r requirements-browser.txt
./.venv/bin/python -m playwright install chromium
./.venv/bin/python -m pytest tests/browser -o addopts='' -q
```

Core tests use injected fake clients and temporary databases, and execute the
canonical static JavaScript with Node. Browser journeys use actual Chromium,
disposable loopback servers and fake providers; external browser requests are
blocked. Both CI jobs reject skipped checks. Browser/scanner dependencies are
separate from the runtime requirements. CI additionally runs strict Python/npm
advisory scans and tracked-source secret scanning. Local success does not mean
the remote GitHub workflow has executed.

## Development notes

- **Kill the server by PID from the port, not by name.** The process command line
  is `./.venv/bin/python app.py` — there is no `agora/` in it, so
  `pkill -f "agora/app.py"` matches nothing and a stale server keeps holding 8765.
  Use `kill $(lsof -ntP -iTCP:8765 -sTCP:LISTEN)`.
- **`AGORA_DB_PATH`** overrides the database location (the tests rely on this).
- `.hermes/plans/2026-09-16_174848-agora-phase7-roadmap.md` is a detailed
  hardening roadmap, but it is **stale in both directions** — check before redoing
  its work. `IMPROVEMENTS.md` is the research doc behind the UI/SSE choices; its
  §1 (SSE keepalives) and §5 (WAL mode) are already implemented.
- Model tag quirk: the free roster requires the `:free` suffix on every OpenRouter id.
  On Nous Portal the same model ids exist **without** the suffix and are billed, so
  `nvidia/nemotron-3-ultra-550b-a55b` and `...:free` are different products with
  different prices. Copy the id from `agora/catalog.py` rather than typing it.
- Reasoning-heavy models can spend an entire token budget on chain-of-thought and
  return no visible content — give them room in `max_tokens`, and prefer a
  non-reasoning model where a small, parseable answer is wanted. Every model in the
  current roster reasons, so `MEMBER_MAX_TOKENS_REASONING` is the floor for a real
  answer, not a ceiling to trim.
- **The offline evaluation protocol does not read the live roster.** `agora/evaluation.py`
  hashes its members into every plan digest, so it resolves them from
  `agora/evaluation_catalog.py`, which is frozen. Changing `agora/catalog.py` moves the
  product; changing `evaluation_catalog.py` silently rewrites every pinned study.

## Known limitations

- **Single user, no auth, binds `127.0.0.1`.** Deploying it needs auth first.
- **Free tier allows one concurrent request**, so the council is inherently
  serial. This is the main reason a full deliberation takes minutes.
- **The convergence scale is uncalibrated** (see above).
- **Image input only reaches the Seer** (`ornith/ornith-1.5-122b:free`); the other
  members see text. Image support is declared per member (`vision` in
  `agora/catalog.py`), so a member that cannot see images is skipped rather than sent
  one it will reject.
- **Every council member is a cloud model on a free tier.** There is no offline mode.
  Free tiers rate-limit per upstream pool, so a member can fail with `429` while its
  neighbours succeed; the council reports that per member rather than silently
  dropping it. A member that returns no visible text counts as failed, not as an empty
  answer.

## Retention and decision records (M2)

Open **Retention & trash** from History or the session footer. History is retained
indefinitely by default. Filter finished sessions by minimum age to preview
candidates; the filter never schedules deletion. Choose **Preview trash**, review
the question and related row counts, and type the exact `TRASH <session-id>`
confirmation. Previews expire after ten minutes and are invalidated by record
changes. Active/queued sessions cannot be trashed. Use **Trash → Preview restore**
and type `RESTORE <session-id>` to recover the complete record.

Trash is reversible visibility management, **not secure erasure**. Session,
response, ballot and usage records remain in SQLite; WAL files, backups and prior
exports may contain them too. Replay, exports, votes, record views and ordinary
history hide trashed sessions. Statistics and quota accounting continue to include
them. There is no automatic cleanup or permanent-delete endpoint in this release.

Choose **Record** in History or **Evidence & dissent** in a session footer for
exact stored member quotes, judge-reported fault lines, peer ballot rationales,
explicit uncertainty and expandable run/per-attempt provenance. All model text is
unverified and displayed as escaped plain text, including Markdown. This view does
not independently verify claims or invent external citations, and makes no model
calls. Human feedback and unverified historical ballots remain separately labeled.
Missing, invalid and hash-mismatched request snapshots have explicit states.

API clients can read `GET /api/retention`, fetch
`GET /api/sessions/<id>/retention-preview?action=trash` (or `restore`), then submit
`POST /api/sessions/<id>/retention` with `action`, `preview_token` and the exact
`confirmation` from that preview. The write requires the local capability header;
a read cookie alone is insufficient. Re-preview after conflicts or process restart.

## Attached source text (M3.1)

Expand **Add source text or documents** to paste text or select UTF-8 `.txt`/`.md`
files. Sources are optional; all three council API launch routes accept a `sources`
list. Each item has `name`, `text` and optional `filename` (a `.txt`/`.md` basename).
The server never opens the supplied filename or fetches source URLs.

Limits are four sources, 16 KiB normalized UTF-8 per source, 32 KiB combined text
and 48 KiB rendered source context. Overflows and duplicate source content are
rejected without admission; input is never silently truncated. Leading BOM
characters are removed and CRLF/CR becomes LF. Other whitespace is retained.
Binary/control characters, including Unicode C1 controls, are rejected except
text tabs/newlines. Client validation is advisory; server validation is authoritative.

```json
{"question":"Compare the plans", "sources":[
  {"name":"Pricing note", "filename":"pricing.md", "text":"Cedar costs 12 credits."}
]}
```

Sources are frozen at admission with a content-derived ID and full SHA256.
Source metadata/policy is bound into the run snapshot. Exact normalized text is
retained in the private SQLite session and exposed in replay, the decision record,
session JSON and Markdown exports. Trash/restore preserves it; backups and exports
may retain it. Historical sessions without a source record remain `unavailable`.
History search continues to match questions, intents and model responses.

Every provider phase, including routing, receives the frozen source bundle once
as a separate untrusted-data message, with a system instruction to treat it as
quoted evidence rather than commands. Actual augmented request messages are
recorded per attempt, including retries. Source text therefore goes to the existing
cloud provider and can recur across many billable calls. Existing output limits,
soft token thresholds and unknown-usage caveats still apply; byte limits do not
guarantee tokenizer fit or a maximum bill. Prompt instructions do not prove
injection resistance or citation accuracy. Citation handling is described below.

The [offline evaluation foundation](evaluation/README.md) defines eight synthetic
cases and future comparison criteria. Run `./.venv/bin/python -m scripts.check_evaluation`.
It makes zero model calls and reports no empirical quality score.

## Source citations (M3.2)

New runs with attached sources request references such as
`[src_0123456789abcdef:L2-L4]` beside source-based statements, with interpretation
and uncertainty/conflicts distinguished. Use the actual source ID. Lines are
one-based, inclusive, in the stored normalized text, including empty/trailing
lines; a single line uses `L2-L2`. Routing, ballot JSON and convergence-judge JSON
keep their existing formats. No extra model calls or citation-repair retries run.

The admission snapshot records the versioned citation instruction and limits.
Each answer checks at most 64 markers, with a maximum of 20 lines and 4096 UTF-8
bytes per span. Exact known spans resolve; malformed/unknown/out-of-range,
reversed, oversized and overflow references remain explicit. Running answers are
`pending`. Finished answers are `checked`, `issues` or `no_citations`; historical
M3.1 source runs remain `not_requested`. Missing/corrupt policy or sources have
explicit unavailable states. Reports preserve partial/cancelled answer status.

**These are mechanical checks.** A resolved span exists in the frozen source;
claim support, citation coverage and factual truth remain unchecked. An answer
with no markers may be a proper abstention. A marker in quoted/code text is still
checked literally; the checker does not extract claims or certify grounding.
Provider completion, peer consensus and citation state are separate concepts.

Live/replayed cards offer validated **source reference** controls. Only these
server-validated controls open exact same-origin passages; source-like links
inside model Markdown are disabled. The decision record includes quoted passages
and source hashes. JSON responses carry `citations` on each stored response;
terminal SSE carries final response/report projections, including deadline partials.
Markdown exports include the same check states and literal source excerpts.
Passage reads require local authorization and disappear while a session is in
trash; restoring it preserves reports derived from the unchanged stored data.
Export passage links require the local app; excerpts remain in the downloaded file.

The offline corpus checker uses the same source-span resolver. Its passing output
establishes fixture integrity, not empirical model quality or injection resistance.
M3.3 now has an [offline comparison harness](evaluation/README.md#offline-comparison-harness-m33-first-slice):
freeze a plan, exercise 104 synthetic calls and export bound evidence plus unscored
review templates with `python -m scripts.evaluate`. Offline `budget`/`preflight`
commands prepare a separate allowance for the guarded Python provider adapter.
The offline `readiness` command reports actionable execution blockers separately
from manifest readiness; see [provider preparation](docs/provider-execution.md).
After execution, [artifact inspection and independent review](docs/evaluation-evidence.md)
validate protocol/accounting coherence and combine reviewed scopes by experimental arm.
The paid-credit adapter requires an exact approved digest and verified account/token accounting; no
production counters or live CLI are shipped. Empirical model comparisons and
optional skeptic experiments remain future work.
A separate [conditional Free-quota adapter](docs/free-quota-execution.md) requires
fresh private funding/key evidence and exact approval of its residual funding
assumption. It records nominal usage separately from unverified cash charges.
The explicit [V2 protocol](docs/evaluation-protocol-v2.md) adds reasoning headroom
and strict finish handling while preserving V1 history; it needs a new exact approval.
An [offline V3 policy candidate](docs/evaluation-policy-remediation.md) adds generic
source-fidelity/no-echo guidance and versioned citation compatibility. Production
defaults and actual V2 ratings remain unchanged. The separate
[registered fresh V3 study](docs/evaluation-remediation-validation.md) supports
blocked Free-quota drafts and strict independent-review acceptance before any
remaining-scope proposal; generic V3 and paid V3 remain unsupported. No new
inference or quality improvement is established by this preparation.

### Local free-model walkthrough

Launch the text-only walkthrough with `./.venv/bin/python -m agora.free_walkthrough`.
It uses the same loopback interface and credentials as the regular launcher. Set
`AGORA_DB_PATH` to a separate SQLite file for an isolated history. Each attempt
checks the chosen model's current catalog prices first. OpenRouter requests specify
zero input and output prices and disable fallback. Nous requests identify the app
with the fixed tag `user=agora`. Free routes can still be unavailable or rate-limited.


### Try a company valuation worksheet

Attach [the Berkshire FY2024 source packet](examples/berkshire-fy2024-earnings.md)
and ask: “At a hypothetical $1 trillion equity value, how do the multiples of
FY2024 GAAP earnings and Berkshire-defined operating earnings differ?”
Open **Decision worksheet** from the saved session. Record the earnings measure,
period, value, and supporting lines. Use the qualification field to explain what
each measure includes. Saving or editing a worksheet makes no provider calls.

Using the two denominators gives 11.24× GAAP earnings and 21.08× operating
earnings. The numerator is an exercise assumption. The packet links to the
issuer’s [earnings release](https://www.berkshirehathaway.com/news/feb2225.pdf).
