# Agora repository instructions

Agora is a single-process, loopback-only FastAPI/SSE application with SQLite.

## Read before implementation

Read-only discovery is allowed to establish scope. Before editing or running
application/evaluation commands:
1. Establish cwd, branch, HEAD, task base and worktree status. Do not assume the
   current worktree contains the newest implementation or that a feature is merged.
2. Read `PRODUCT.md`, `docs/STATUS.md`, `docs/agents/workflow.md` and the applicable
   entry in `docs/agents/reading-map.md`.
3. Read the governing milestone, latest relevant review, and all nested
   `AGENTS.md` files governing intended edits (including tests and scripts).
4. State a short preparation record: base, sources read, contract/versions, owned
   files, verification and unresolved dependencies. Then proceed within scope;
   this record is not an extra approval request.

Root sessions must explicitly read descendant instructions before touching those
paths. Referenced documents and CLAUDE.md are not automatically loaded by Codex.
Current code establishes implementation; milestones establish acceptance. Resolve
conflicts explicitly rather than silently rewriting historical contracts.

## Agents and integration

GPT-6.1 Sol coordinates and reviews integration; bounded GPT-6 Luna workers implement.
Use the project roles in `.codex/agents/` for substantial independent tasks; small,
tightly coupled changes may stay in one session. Typically use the coordinator
plus at most two workers. Give each task its base/worktree, required reading,
allowed files, interfaces, acceptance checks and action limits. Workers do not
spawn children unless assigned. Isolate concurrent edits in worktrees, freeze
shared contracts, integrate dependencies in order and assign shared files one owner.
The coordinator alone integrates and controls publication, subject to user authority.
For substantial changes use separate Standards and Spec local review sessions on
a fixed diff. Semantic answer review is independent of implementation and generation.
Formal CI/PR review is separately gated; skipped/deferred checks never count as pass.

## Source ownership

Read `agora/AGENTS.md` for the canonical backend module map. `app.py` is only the
ASGI entry point/localhost launcher. `agora/ui.py` and `agora/static/` own the UI.
`templates.py` defines curated councils; keep model/member/template IDs stable.
`notify.py` is opt-in Telegram delivery; `verify_models.py` intentionally calls
providers and must never be used as an offline check. `evaluation/` contains frozen
corpora. `scripts/evaluate.py` exposes offline preparation, inspection and review.

## Commands and verification

Use uv; the existing venv has no pip. No separate build, formatter or linter.

```sh
uv venv .venv
uv pip install --python .venv/bin/python -r requirements.txt -r requirements-dev.txt
./.venv/bin/python -m scripts.check_agents
./.venv/bin/python -m pytest --ignore=tests/browser
./.venv/bin/python -m scripts.check_evaluation
uv pip install --python .venv/bin/python -r requirements-browser.txt
./.venv/bin/python -m playwright install chromium
./.venv/bin/python -m pytest tests/browser
./.venv/bin/python scripts/check_security.py
```

Launch only when needed: `./.venv/bin/python app.py` at `http://127.0.0.1:8765`.
Tests inject fake providers and disposable Stores; preserve the setup in
`tests/conftest.py`. Node is required for JS checks; do not accept silent skips.
Add behavior regressions for code changes. Record actual commands, results and
limits; historical reports do not prove fresh CI, live quality or migration.

## Durable boundaries

Never commit secrets, private account evidence, filled execution manifests, raw
provider journals, `agora.db` or backups. Credentials load only during explicit
startup, in this order: the real process environment, then the repository's own
`.env`, then `~/.hermes/.env` as a fallback for the operator's machine; do not read
them for tests. `.env` and `.env.*` stay gitignored — `.env.example` is the only
committed template and may contain variable names but never values.
Keep loopback Host/Origin/capability checks, strict schemas,
Markdown sanitization, link validation, CSP and safe diagnostics intact.
No live inference, Telegram sends, billing changes, live DB migration, public
exposure, merge or deployment follows from ordinary implementation authority.
Live execution needs a fresh exact scope/digest grant; consumed grants never recur.
Preserve paid versus conditional Free accounting and all historical V1/V2 evidence.
V3 remains explicitly selected. Original paid/Free APIs refuse V4; its separate paired
runner requires a fresh exact stage grant, funding acceptance and current readiness.
Offline preparation never grants execution. Production keeps legacy policies.
V5 answer-focus has separate versioned acceptance, paired funding/execution and
evidence APIs. Original paid/Free/V4 APIs still refuse V5. Read its execution
contract before use; fresh readiness, exact stage approval and explicit conditional
Free funding acceptance are required. Frozen offline package wording remains
historical preregistration data; it does not grant execution.
M4 remains held until an independent evidence-based decision changes it. Consensus and resolved
citations do not establish truth, source support or semantic coverage.

## Style and handoff

Use four spaces, snake_case functions, PascalCase classes, UPPER_CASE constants,
and nearby Python/JS conventions. Conventional commits include `feat(ui):`,
`chore(ui):`, `docs:`. Do not commit or publish without task authority. PR handoffs
explain behavior, issues, checks and UI screenshots when relevant. Report changed,
verified, failed/skipped/deferred/unrun and remaining gates separately.
