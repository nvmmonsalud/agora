# Agora — Ollama Cloud Council 🏛️

A deliberation platform powered by **6 free Ollama Cloud models**. Each council member has a distinct personality and specialty; they argue, synthesize, and produce a final answer — all without leaving your laptop.

## The Council

| Emoji | Name | Model | Role |
|---|---|---|---|
| ⚡ | **The Herald** | `gpt-oss:20b-cloud` | Classifies queries, routes to relevant members |
| 🔍 | **The Scholar** | `nemotron-3-nano:30b-cloud` | Long-context (1M tokens), research synthesis |
| 👁️ | **The Seer** | `gemma4:31b` | Vision, code, creative & visual thinking |
| 🧠 | **The Sage** | `gpt-oss:120b-cloud` | Deep logical reasoning, math, careful analysis |
| 🎭 | **The Moderator** | `nemotron-3-super` | Multi-agent orchestration, follow-ups |
| 👑 | **The Arbiter** | `nemotron-3-ultra` | Final synthesis (550B / 55B active) |

## Setup

```bash
cd ~/Projects/lab/agora
# Key already saved to ~/.hermes/.env
./.venv/bin/python app.py
# → http://127.0.0.1:8765
```

The Ollama Cloud API key is loaded from `~/.hermes/.env` automatically.

## Endpoints

| Route | Description |
|---|---|
| `GET /` | Main council UI (live streaming panels) |
| `POST /api/council` | SSE stream of the deliberation |
| `GET /health` | Sanity check |
| `GET /stats` | Per-member call/token/latency dashboard |
| `GET /sessions` | List all past sessions (HTML) |
| `GET /api/sessions/{id}` | Session JSON |
| `GET /api/sessions/{id}/export.md` | Markdown export with attribution |
| `GET /api/stats` | JSON stats for scripts |

## Request Shape

```json
{
  "question": "Your query here",
  "force_all": false,    // skip routing, call everyone
  "skip_round2": false   // single-round mode
}
```

## How It Works

### Phase 1 — Sequential deliberation
All 6 members respond in turn. ~80 seconds for "What makes a good council?".

### Phase 2 — Smart orchestration
**Herald** (gpt-oss-20b) classifies the query and routes only relevant members. Skipped members aren't called → saves free-tier quota. Tested routing:
- `compare MoE vs dense transformers` → `sage, arbiter`
- `show me a diagram of attention` → `seer, arbiter`
- `summarize the history of Rome` → `scholar, arbiter`

### Phase 3 — Multi-round debate
- **Round 1:** Members respond independently
- **Arbiter R1** synthesizes round 1
- **Round 2:** Moderator reads all voices, picks the sharpest point of disagreement, asks ONE follow-up question
- Members answer the follow-up, seeing each other's voices
- **Arbiter R2** writes the final, decisive synthesis citing all members

### Phase 4 — Production polish
- SQLite session persistence (`agora.db`)
- Markdown export with attribution
- HTML stats dashboard
- HTML sessions browser
- Per-member metrics (calls, tokens, reasoning tokens, avg latency)
- Reasoning-channel surfacing (CoT shown as "💭" inline in UI)

## Data Model

```sql
CREATE TABLE sessions (
    id TEXT PRIMARY KEY,
    question TEXT NOT NULL,
    intent TEXT,
    route TEXT,
    created_at REAL NOT NULL,
    elapsed_total REAL,
    total_tokens INTEGER
);

CREATE TABLE responses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    member_id TEXT NOT NULL,
    member_name TEXT NOT NULL,
    round INTEGER NOT NULL,
    text TEXT NOT NULL,
    elapsed REAL,
    tokens INTEGER,
    reasoning_tokens INTEGER
);
```

## Cost & Limits (Free Tier)

- **Concurrency:** 1 model at a time → forced sequential, but framed as "deliberation pacing"
- **Usage resets:** every 5h (session) + every 7d (weekly)
- **Usage level per model:** gpt-oss:20b is level 1 (light), nemotron-3-ultra is "High Usage"
- **No card required**, no training on your data

## Discovered Truths

- **Tag inconsistency:** `nemotron-3-super` and `nemotron-3-ultra` have **no `-cloud` suffix**. All others do.
- **Reasoning-heavy models** (nemotron-3-super/ultra) emit CoT via `reasoning` deltas — they need higher `max_tokens` (1200) to leave room for visible content after reasoning.
- **Cold start on nemotron-3-ultra:** ~60-130s for first call, ~65s for subsequent. Factor into timeout budgets.
- **Sequential = feature:** the deliberative pacing enhances UX. Each member gets spotlight time.
- **nemotron-3-nano:30b is FAST** for its size (often <2s).

## Phases

- [x] **Phase 1** — Sequential 6-member deliberation (SSE streaming)
- [x] **Phase 2** — Herald classifier routes only relevant members
- [x] **Phase 3** — Two-round debate with follow-up questions
- [x] **Phase 4** — SQLite persistence + markdown export + stats dashboard
- [x] **Phase 5** — Image upload (gemma4 vision), token budget enforcement, member voting

## Phase 5 Features

### 🖼️ Image Upload
- **UI:** Click "🖼️ Add Image" → select file → preview appears in classify panel
- **API:** `POST /api/upload` accepts `{filename, data_base64, mime}`, returns `{data_url}`
- **Council endpoint:** Pass `image_data_url` in body. Automatically added to route if missing Seer.
- **Vision:** Only `gemma4:31b` receives the image (others skip it). Image injected as OpenAI multi-content format.

### 💰 Token Budget
- **UI:** Set "Token budget" input (0 = unlimited)
- **API:** Pass `max_session_tokens` in `/api/council` body
- **Behavior:** Tracks `tokens_used` across all member calls. When limit hit, yields `"type":"skip"` events for remaining members (round 1, R2, voting all respected)
- **Use case:** Cap session cost when exploring; protect free-tier quota

### 🗳️ Member Voting
- **Auto-vote:** Each council member (after responding in round 1) gets asked to vote for the BEST response from all members, with a 1-sentence reason
- **Human vote:** UI shows vote buttons after deliberation. `POST /api/sessions/{id}/vote` with `{voted_for_id, reason}`
- **Tally:** `GET /api/sessions/{id}/votes` returns all votes + counts
- **UI:** Live vote panel shows each member's vote + reasoning + tally + winner badge
- **Skip:** Pass `skip_vote: true` to disable auto-voting

## Files

```
agora/
├── .venv/           (38 MB — fastapi, openai, dotenv, sse-starlette, httpx, uvicorn)
├── app.py           (35 KB — Phase 4 backend)
├── verify_models.py (3 KB — connectivity probe, 6/6 passed)
├── notify.py        (1 KB — Telegram ping helper)
├── agora.db         (SQLite, auto-created on first run)
└── README.md        (this file)
```

## Tested Queries

1. `Should AGI be regulated by a global body, and if so, how?` — multi-faceted, 2 rounds, ~220s
2. `Compare MoE vs dense transformers` — reasoning, 1 round, ~85s
3. `Why is the sky blue?` — simple, 1 round, ~30s
4. `What makes a good AI agent?` — multi-faceted, 2 rounds, ~222s

## Next Steps (optional)

- Deploy: Vercel FE + Render BE (matches PanelIQ pattern)
- Wire image upload for the Seer's vision capability
- Add WebSocket fallback for clients behind strict proxies
- Token-budget enforcement per session
- Member voting (each ranks the others' answers)
