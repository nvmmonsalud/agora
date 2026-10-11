# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Repository conventions (structure, style, commit prefixes, security rules) live in AGENTS.md and are imported here:

@AGENTS.md

## Commands

```bash
./.venv/bin/python app.py                                  # serve at http://127.0.0.1:8765 (AGORA_PORT overrides)
./.venv/bin/python -m pytest                               # full offline suite (pytest.ini: asyncio_mode=auto, -q)
./.venv/bin/python -m pytest tests/test_stream.py          # one module
./.venv/bin/python -m pytest tests/test_stream.py::test_x  # one test
uv pip install --python .venv/bin/python -r requirements.txt -r requirements-dev.txt
```

The venv was created by uv and has no pip. `tests/test_client_js.py` extracts the inline UI JavaScript and syntax-checks it with `node`; it skips silently when node is absent, so a broken quote in `app.py`'s `HTML` string can pass the suite without node installed. Never run `verify_models.py` casually: it spends real provider quota.

## Architecture

### Deliberation pipeline

`_council_events` in `app.py` is a single async generator that drives one run and yields raw SSE frames (`id: N\ndata: {json}\n\n`). The phases, in order:

1. **Classify.** The Herald (`classify`) returns `{intent, route}`. A template run skips this and routes to the template's override members. An attached image forces `seer` into the route, because it is the only vision model.
2. **Round 1.** Each routed member (excluding `herald` and `arbiter`) streams through `call_member` → `saved_member`. The Arbiter then writes an R1 synthesis.
3. **Voting.** Members with eligible R1 answers rank their peers. The candidate set is frozen from `db_vote_summary(...)["eligible_candidate_ids"]`. Ballots go through `agora/voting.normalize_ballot` and are tallied with `aggregate_rankings` (plurality + Borda).
4. **Round 2.** The Moderator identifies the fault line, members debate it, and the Arbiter writes the final verdict.
5. **Convergence.** `judge_convergence` scores agreement before and after round 2. It runs only when round 2 ran.

The same generator serves three entry points:
- `POST /api/council`: streaming.
- `/api/council/from-template`: passes `member_overrides`.
- `/api/council/async`: background task via `_run_async_council`, polled by session id.

A session-level `max_session_tokens` budget emits `skip` events instead of calling members once it is exhausted.

### Outcomes model (`agora/outcomes.py`)

- Every member call ends as a frozen `MemberOutcome`. Its `.event()` both builds the SSE payload and carries the outcome object under the `_outcome` key.
- `RunOutcome` accumulates members and `issues`. `terminal_status()` returns `failed` when no member produced text and `partial` when any issue or non-completed member exists.
- `TERMINAL_STATUSES` and the member/run status literals form a shared contract across DB rows, SSE events, the background status endpoint and the Markdown export.
- On startup, `recover_interrupted_sessions` marks unfinished runs `interrupted`. Runs are not resumed.

### Templates and overrides

`templates.py` councils never change model tags. An override (`name`, `emoji`, `role`, `system`) is merged over `COUNCIL_BY_ID[member_id]`. The `model` field always comes from `COUNCIL`. Use `_display_name(member_id, overrides)` wherever a member name reaches prompts, the DB or events. Template IDs are stable public identifiers.

### Persistence

- SQLite at `AGORA_DB_PATH`, defaulting to `./agora.db`. All access goes through the `db_*` functions in `app.py`.
- Tables: `sessions`, `responses`, `votes` and `usage`.
- Schema changes are **additive migrations** inside `db_init` (`ALTER TABLE ... ADD COLUMN` guarded by column checks). Follow that pattern; there is no migration framework.
- Legacy rows are deliberately labelled rather than reinterpreted:
  - `tokens_estimated` marks token counts that were estimated, not observed.
  - `ballot_version` 0 rows surface as `legacy_votes`/unverified.
  - `legacy_unverified` is the run status for historical sessions.

### Security boundary (`agora/security.py`)

- `configure_local_security` installs `LocalBoundaryMiddleware`, which enforces a Host/Origin allowlist for loopback and the configured port.
- The page bootstraps a per-process capability from `GET /api/local-capability`. Writes require that capability header. Read-only pages use a SameSite=Strict cookie.
- Request bodies are parsed with `parse_request(request, Schema)` against `StrictRequest` pydantic models, which reject unknown fields and use strict types.
- Status codes are part of the tested contract: 400 malformed/duplicate keys or bad Host, 403 Origin/capability, 413 size, 415 media type, 422 shape.
- Images go through `validate_image`, which normalizes them and enforces the PNG/JPEG/WebP and size/pixel limits.

### Tests

`tests/conftest.py` sets `AGORA_DB_PATH` to a temp dir **before** importing `app`. The `fake_client` fixture monkeypatches `app.client` with a scripted fake: the classifier route defaults to `("sage", "moderator", "arbiter")`, and the fake supports streaming deltas, reasoning and usage. An autouse fixture resets the DB and stubs Telegram. Use `authorized_client` for requests that must pass the capability check, `parse_sse` to decode streamed frames, and `fast_retry` to shrink retry backoff.

### Release evidence

`captures/<milestone>-<date>/` stores verification artifacts per milestone: pytest output, HTTP smoke scripts, browser journeys and audits. `docs/milestones`, `docs/plans` and `docs/reviews` hold milestone specs and reviews. The README's per-milestone sections (M1.1 security, M1.2 outcomes, M1.3 ballots) document the behavioral contracts the tests enforce. Read the relevant section before changing those areas.
