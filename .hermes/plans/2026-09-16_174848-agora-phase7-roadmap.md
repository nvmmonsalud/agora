# Agora Phase 7 — Harden, Refactor, Then Go Big

**Plan ID:** 2026-09-16_174848
**Workspace:** `~/Projects/lab/agora` (all commands assume this cwd unless stated)
**Author:** Hermes (plan mode)
**Audience:** an implementer with zero prior context on this codebase.

---

## Goal

Turn Agora from a working-but-fragile 1,646-line single-file prototype into a tested, modular, version-controlled platform — then ship the six features that make it actually pleasant to use daily.

---

## Current context / assumptions

### What Agora is
A local deliberation platform. You ask it a question; a "council" of six Ollama Cloud models answers in sequence, a Moderator extracts the sharpest disagreement, a second round happens, members vote on the best answer, and an Arbiter writes the verdict. Served with FastAPI + Server-Sent Events, persisted to SQLite, streamed into a single-page UI.

### The council (hardcoded in `app.py`)

| id | emoji | model tag | role |
|---|---|---|---|
| `herald` | ⚡ | `gpt-oss:20b-cloud` | classifies + routes |
| `scholar` | 🔍 | `nemotron-3-nano:30b-cloud` | long context |
| `seer` | 👁️ | `gemma4:31b` | vision + code |
| `sage` | 🧠 | `gpt-oss:120b-cloud` | deep reasoning |
| `moderator` | 🎭 | `nemotron-3-super` | synthesis |
| `arbiter` | 👑 | `nemotron-3-ultra` | final verdict |

Note the tag inconsistency — `nemotron-3-super` and `nemotron-3-ultra` have **no** `-cloud` suffix. This is correct and intentional; do not "fix" it.

### Files on disk right now

```
agora/
├── app.py            1646 lines / 70 KB — EVERYTHING (config, DB, HTML, CSS, JS, routes, orchestration)
├── templates.py       302 lines / 12 KB — Phase 6 council templates (code-review, essay-grade, ...)
├── notify.py           37 lines / 1 KB — Telegram sender
├── verify_models.py     — connectivity probe
├── IMPROVEMENTS.md    782 lines — research doc (SSE, marked.js, a11y, WAL, ...) with source URLs
├── README.md           — STALE: documents "Phase 4", claims app.py is 35 KB
├── agora.db            — live SQLite data (7 sessions / 18 responses / 4 votes)
├── agora.db-wal / -shm — WAL sidecar files
└── .venv/              — deps installed via `uv`
```

### Already done (do NOT redo these)
- SQLite WAL mode + `busy_timeout` + `synchronous=NORMAL` — `app.py` lines ~67-69. **`IMPROVEMENTS.md` §5 is complete.**
- SSE `id:` fields, `retry: 3000`, and `: heartbeat` comment lines — `app.py` line ~1252. **`IMPROVEMENTS.md` §1 is mostly complete.**
- Async background deliberation (`POST /api/council/async`, `GET /api/council/async/{id}`).
- Council template marketplace (`GET /api/templates`, `POST /api/council/from-template`).
- Token budget enforcement, image upload, member voting.

### Verified defects in the current revision

These are not guesses — each was read out of the live file.

1. **`tokens` is a lie.** `app.py:1198` does `token_count += 1` per *stream chunk*. It counts SSE deltas, not tokens. The voting path (`app.py:1392-1397`) meanwhile uses the *real* `resp.usage.total_tokens`. So `responses.tokens` and session totals are on two different scales, and `/stats` averages garbage. Example: a Scholar row recorded `tokens=1080, reasoning_tokens=71`.
2. **Moderator is recorded twice in round 2.** `app.py:~1478` saves the Moderator's synthesis as `round=2`, then `app.py:1494` loops `for member in round1_members:` — and `round1_members` *includes* `moderator` whenever it was routed — saving a second `round=2` row for the same member. Confirmed in live data.
3. **Template names are ignored in two prompts.** `app.py:1344`, `app.py:1371`, and `app.py:1469` build voice blocks with `COUNCIL_BY_ID[mid]['name']` instead of the template override name. In template mode the Moderator and Arbiter see "The Sage" when the user sees "The Pragmatist".
4. **Dead code.** `app.py:1310` is `for event in []:  # placeholder`.
5. **Unused imports.** `urllib.request` (line 18), `FileResponse` (line 25), `asyncio` (line 16, shadowed by the mid-file `import asyncio as _asyncio` at line 206), `traceback as _traceback` (line 207).
6. **`Last-Event-ID` support is cosmetic.** `app.py:1249-1250` reads the header and prints it to stderr. Nothing resumes.
7. **No retry on 429.** Free tier allows **1 concurrent request**. The only protection is `Retry-After: 3` on one response header. A 429 mid-deliberation surfaces as a raw `{"type":"error"}`.
8. **No tests. No git. No `requirements.txt`.** `git status` → `fatal: not a git repository`. `ls tests/` → not found.
9. **No indexes** on `responses(session_id)` or `votes(session_id)`.
10. **`/sessions` has no pagination or search** — `db_list_sessions(limit=50)`, no offset.

### Environment facts
- `OLLAMA_API_KEY` and Telegram creds live in `~/.hermes/.env` (loaded via `load_dotenv`). Never commit them.
- `BASE_URL` = `https://ollama.com/v1` (OpenAI-compatible).
- Arbiter (`nemotron-3-ultra`) cold start is **~65-130 s**. Everything else is 1-7 s.
- Free tier: 1 concurrent, resets every 5 h / 7 d.

### ⚠️ Assumption you must verify before trusting the baseline
During plan authoring, **the workspace mutated between two `ls` calls minutes apart**: a run showed 10 files with `app.py` at 53,672 bytes dated Sep 4, and minutes later 13 files with `app.py` at 70,486 bytes dated Sep 5 (plus `templates.py` and `IMPROVEMENTS.md` appearing). There is no git, so there is no way to prove which revision is canonical. The task list below starts by freezing whatever is on disk *now* as the baseline. If you find the file changing underneath you, stop and escalate — do not fight it.

---

## Architecture / proposed approach

Freeze the current bytes under git, build a pytest harness with a fake LLM client so the whole council can be exercised with zero network calls and zero free-tier burn, then fix correctness defects against that harness. Only once tests are green, decompose the monolith into an `agora/` package (`config`, `db`, `llm`, `orchestrator`, `api`) with the UI moved to real static files — keeping `app.py` as a working shim so the launch command never breaks. With that foundation, add six features in value order.

**Why this order:** every defect fix in Milestone B is a one-line-ish change that a test can pin forever. The refactor in Milestone C is mechanical *only if* the harness already exists to prove nothing broke. Doing C before B means refactoring bugs into a codebase with no safety net — that is how the moderator-duplicate bug happened in the first place.

---

## Milestone A — Safety net (do these first, ~30 min)

### A1. Freeze the workspace under git

**Why:** there is no version control and something else may be writing to this directory. Until this is done, every subsequent change is unrecoverable.

```bash
cd ~/Projects/lab/agora

cat > .gitignore <<'EOF'
.venv/
__pycache__/
*.py[cod]
.pytest_cache/
agora.db
agora.db-shm
agora.db-wal
.env
EOF

git init
git add -A
git commit -m "chore: baseline Agora Phase 6 (templates + async deliberation)"
```

**Verify:**
```bash
git log --oneline
```
Expected: exactly one commit, hash + the message above.
```bash
git status --short
```
Expected: **empty output**. If you see `agora.db` listed, your `.gitignore` didn't land — fix it before committing.

Record the baseline hash somewhere — you will need it to diff later:
```bash
git rev-parse HEAD | tee .baseline-commit
```

**Commit:** n/a (this *is* the commit).

---

### A2. Pin dependencies

**Why:** the venv was built ad-hoc with `uv pip install`; nothing records what's needed to rebuild it.

```bash
cd ~/Projects/lab/agora
uv pip install --python .venv/bin/python pytest pytest-asyncio
uv pip freeze --python .venv/bin/python > requirements.txt
wc -l requirements.txt && head -20 requirements.txt
```

Expected: a non-zero line count and a list containing `fastapi`, `uvicorn`, `openai`, `python-dotenv`, `httpx`, `pytest`, `pytest-asyncio`.

If `uv pip freeze` errors, fall back to `uv pip list --python .venv/bin/python --format requirements-txt > requirements.txt`.

**Verify:**
```bash
grep -c "pytest-asyncio" requirements.txt && grep -c "^fastapi" requirements.txt
```
Expected: `1` then `1`.

**Commit:** `chore: pin dependencies and add pytest`

---

### A3. Make the DB path injectable

**Why:** `app.py` computes `DB_PATH` at import time from `__file__`, so tests would scribble on the real `agora.db`. One seam fixes it.

In `app.py`, find this exact line:

```python
DB_PATH = Path(__file__).parent / "agora.db"
```

Replace it with:

```python
# Testability seam: tests set AGORA_DB_PATH to a temp file so the real DB is untouched.
DB_PATH = Path(os.getenv("AGORA_DB_PATH") or (Path(__file__).parent / "agora.db"))
```

**Verify:**
```bash
AGORA_DB_PATH=/tmp/agora-seam-check.db .venv/bin/python -c "import app; print(app.DB_PATH)"
```
Expected: `/tmp/agora-seam-check.db`
```bash
.venv/bin/python -c "import app; print(app.DB_PATH)"
```
Expected: `/Users/nvmmonsalud/Projects/lab/agora/agora.db`
```bash
rm -f /tmp/agora-seam-check.db /tmp/agora-seam-check.db-wal /tmp/agora-seam-check.db-shm
```

**Commit:** `test: make DB path injectable via AGORA_DB_PATH`

---

### A4. Build the test harness with a fake LLM client

**Why:** the council must be runnable end-to-end in tests without touching Ollama Cloud. Every later task depends on this.

**Create `pytest.ini`:**

```ini
[pytest]
asyncio_mode = auto
testpaths = tests
addopts = -q
```

**Create `tests/__init__.py`:** (empty file — `touch tests/__init__.py`)

**Create `tests/conftest.py`:**

```python
"""Shared test fixtures.

Guarantees:
  * no network calls: every test gets a fake LLM client
  * no real DB writes: AGORA_DB_PATH points at a temp dir
These env vars are set BEFORE `import app` so module-level code sees them.
"""
import os
import sys
import json
import tempfile
import pathlib
import pytest

# --- Must run before `import app` ---------------------------------------
_TMPDIR = tempfile.mkdtemp(prefix="agora-tests-")
os.environ["AGORA_DB_PATH"] = str(pathlib.Path(_TMPDIR) / "test.db")
os.environ["OLLAMA_API_KEY"] = "test-key-not-real"
os.environ["TELEGRAM_BOT_TOKEN"] = ""
os.environ["TELEGRAM_HOME_CHANNEL"] = ""

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
# ------------------------------------------------------------------------


# ---------- Fake Ollama Cloud client ----------

class _Usage:
    def __init__(self, total):
        self.total_tokens = total


class _Delta:
    def __init__(self, content=None, reasoning=None):
        self.content = content
        self.reasoning = reasoning


class _Choice:
    def __init__(self, delta):
        self.delta = delta


class _Chunk:
    """One streamed chunk. A chunk with only `usage` mimics the final
    usage-only chunk OpenAI emits when stream_options.include_usage is on."""
    def __init__(self, content=None, reasoning=None, usage=None):
        if content is None and reasoning is None:
            self.choices = []
        else:
            self.choices = [_Choice(_Delta(content, reasoning))]
        self.usage = usage


class _Message:
    def __init__(self, content, reasoning=""):
        self.content = content
        self.reasoning = reasoning


class _RespChoice:
    def __init__(self, content, reasoning=""):
        self.message = _Message(content, reasoning)


class _Resp:
    def __init__(self, content, reasoning="", usage_total=7):
        self.choices = [_RespChoice(content, reasoning)]
        self.usage = _Usage(usage_total)


async def _astream(text="ok done", usage_total=5, reasoning_text=None):
    """Yield a couple of content chunks then a usage-only chunk."""
    for word in text.split(" "):
        yield _Chunk(content=word + " ")
    if reasoning_text:
        yield _Chunk(reasoning=reasoning_text)
    yield _Chunk(usage=_Usage(usage_total))


class _Completions:
    """Records every create() call so tests can assert on the messages sent."""
    def __init__(self, route=("sage", "moderator", "arbiter"),
                 stream_tokens=5, fail_times=0):
        self.route = list(route)
        self.stream_tokens = stream_tokens
        self.fail_times = fail_times
        self.calls = []
        self._n = 0

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        if kwargs.get("stream"):
            self._n += 1
            if self._n <= self.fail_times:
                raise Boom()
            return _astream(usage_total=self.stream_tokens)
        # Non-streaming: used by classify() and the voting path.
        return _Resp(json.dumps({"intent": "test intent", "route": self.route}))


class Boom(Exception):
    """Stand-in for an OpenAI 429. Duck-typed via .status_code."""
    status_code = 429


class FakeClient:
    def __init__(self, **kwargs):
        self.chat = type("Chat", (), {"completions": _Completions(**kwargs)})()


@pytest.fixture()
def fake_client(monkeypatch):
    """Patch the module-global LLM client.

    NOTE: after Milestone C this line changes to
        import agora.llm as llm
        monkeypatch.setattr(llm, "client", fc)
    """
    import app
    fc = FakeClient()
    monkeypatch.setattr(app, "client", fc)
    return fc
```

**Create `tests/test_health.py`:**

```python
from fastapi.testclient import TestClient


def test_health_ok(fake_client):
    from app import app
    with TestClient(app) as client:
        r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["council_size"] == 6
```

**Verify:**
```bash
cd ~/Projects/lab/agora && .venv/bin/python -m pytest
```
Expected:
```
1 passed
```
and **no** `agora.db-wal` writes in the project dir (`ls agora.db*` shows only the pre-existing files, mtimes unchanged).

**Commit:** `test: add pytest harness with fake LLM client`

---

## Milestone B — Correctness (fix the lies before building on them)

### B1. Make token accounting real

**Why:** defect #1. Every stat, budget check, and cost estimate currently reads a chunk counter.

**Step 1 — probe whether Ollama Cloud accepts `stream_options`:**

```bash
cd ~/Projects/lab/agora
set -a; . ~/.hermes/.env; set +a
curl -s https://ollama.com/v1/chat/completions \
  -H "Authorization: Bearer $OLLAMA_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model":"gpt-oss:20b-cloud","stream":true,"stream_options":{"include_usage":true},
       "messages":[{"role":"user","content":"say hi"}]}' | tail -3
```

- **If you see a chunk containing `"usage":{...}`** → path A below.
- **If you get a 4xx / an error about `stream_options`** → path B below. Do not skip this probe; guessing wastes a debugging cycle.

**Step 2 — write the failing test. Create `tests/test_tokens.py`:**

```python
import pytest

import app as app_mod


async def _collect(agen):
    return [e async for e in agen]


async def test_tokens_come_from_usage_not_chunk_count(tmp_db, fake_client):
    """3 content chunks arrived, but usage says 42 -> we must report 42."""
    fake_client.chat.completions.stream_tokens = 42
    member = app_mod.COUNCIL_BY_ID["sage"]
    events = await _collect(
        app_mod.call_member(member, [{"role": "user", "content": "hi"}])
    )
    done = [e for e in events if e["type"] == "done"]
    assert len(done) == 1
    assert done[0]["tokens"] == 42, (
        f"expected usage-derived 42, got {done[0]['tokens']} "
        "(2 = chunk count, meaning usage was ignored)"
    )


def test_estimate_tokens_is_chars_over_four():
    assert app_mod.estimate_tokens("") == 1
    assert app_mod.estimate_tokens("a" * 400) == 100
```

**Step 3 — run it and watch it fail:**
```bash
.venv/bin/python -m pytest tests/test_tokens.py
```
Expected: `AttributeError: module 'app' has no attribute 'estimate_tokens'` (and the first test fails on `!= 42`).

**Step 4 — implement.**

Add near the top of `app.py`, right after the `client = AsyncOpenAI(...)` line:

```python
# Retry tunables live at module scope so tests can shrink them.
RETRY_BASE_DELAY = 2.0
RETRY_ATTEMPTS = 4
RETRYABLE_STATUS = {429, 500, 502, 503, 504}


def estimate_tokens(text: str) -> int:
    """Fallback when the provider does not return usage. ~4 chars per token."""
    return max(1, len(text) // 4)
```

Now rewrite the body of `call_member`. Replace everything from `yield {"type": "start", "member": member["id"]}` through the final `yield {...}` dict with:

```python
    yield {"type": "start", "member": member["id"]}
    t0 = time.time()
    text_chunks = []
    reasoning_chunks = []
    usage_tokens = None

    create_kwargs = dict(
        model=member["model"],
        messages=messages,
        max_tokens=max_tokens,
        temperature=0.7,
        stream=True,
    )
    if INCLUDE_USAGE:  # path A only; see probe in the plan
        create_kwargs["stream_options"] = {"include_usage": True}

    stream = None
    delay = RETRY_BASE_DELAY
    for attempt in range(1, RETRY_ATTEMPTS + 1):
        try:
            stream = await client.chat.completions.create(**create_kwargs)
            break
        except Exception as e:  # noqa: BLE001 - provider errors are polymorphic
            code = getattr(e, "status_code", None)
            if code not in RETRYABLE_STATUS or attempt == RETRY_ATTEMPTS:
                yield {
                    "type": "error",
                    "member": member["id"],
                    "error": f"{type(e).__name__}: {e}",
                }
                return
            yield {
                "type": "waiting",
                "member": member["id"],
                "attempt": attempt,
                "retry_in": delay,
                "reason": "rate_limited" if code == 429 else "transient",
            }
            await asyncio.sleep(delay)
            delay *= 2

    try:
        async for chunk in stream:
            if getattr(chunk, "usage", None):
                usage_tokens = chunk.usage.total_tokens
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            if getattr(delta, "content", None):
                text_chunks.append(delta.content)
                yield {"type": "delta", "member": member["id"], "text": delta.content}
            if getattr(delta, "reasoning", None):
                reasoning_chunks.append(delta.reasoning)
                yield {
                    "type": "thinking",
                    "member": member["id"],
                    "text": "💭 " + delta.reasoning,
                }
    except Exception as e:  # noqa: BLE001
        yield {"type": "error", "member": member["id"], "error": str(e)}

    elapsed = time.time() - t0
    full_text = "".join(text_chunks)
    reasoning_text = "".join(reasoning_chunks)
    if not text_chunks and reasoning_text:
        # Reasoning-only models can burn the whole budget on CoT. Surface it
        # rather than recording an empty answer.
        full_text = reasoning_text
    tokens = usage_tokens if usage_tokens is not None else estimate_tokens(full_text)
    yield {
        "type": "done",
        "member": member["id"],
        "elapsed": elapsed,
        "tokens": tokens,
        "tokens_estimated": usage_tokens is None,
        "reasoning_tokens": len(reasoning_chunks),
        "_full_text": full_text,
        "_member_name": member["name"],
    }
```

Note this task also implements **B4 (retry)** because the retry loop and the token loop live in the same function — splitting them would mean editing `call_member` twice. That's deliberate, not sloppy.

**Path A** (probe succeeded): add near the top of `app.py`:
```python
INCLUDE_USAGE = True
```
**Path B** (probe rejected it): add:
```python
INCLUDE_USAGE = False   # provider rejects stream_options; tokens are estimated
```
and in the same change, make the *voting* path consistent — in the voting block, replace
`tokens_used += resp.usage.total_tokens` and `total_tokens += resp.usage.total_tokens` with a single guarded accumulation:
```python
_real = getattr(getattr(resp, "usage", None), "total_tokens", None)
_used = _real if _real is not None else estimate_tokens(vote_text)
tokens_used += _used
total_tokens += _used
```

**Step 5 — run to green:**
```bash
.venv/bin/python -m pytest tests/test_tokens.py
```
Expected: `2 passed`.

**Step 6 — prove no regression:**
```bash
.venv/bin/python -m pytest
```
Expected: `3 passed`.

**Step 7 — backfill the historical garbage (optional but recommended):**
Existing rows have chunk-count `tokens`. Mark them so `/stats` can exclude them:
```bash
cd ~/Projects/lab/agora && sqlite3 agora.db \
  "ALTER TABLE responses ADD COLUMN tokens_estimated INTEGER DEFAULT 1;"
sqlite3 agora.db "SELECT COUNT(*) FROM responses WHERE tokens_estimated=1;"
```
Expected: the row count of pre-existing responses (18 in the baseline).

**Step 8 — live smoke (one real call, ~5 s):**
```bash
.venv/bin/python app.py &
sleep 3
curl -s -N --max-time 120 http://127.0.0.1:8765/api/council \
  -H "Content-Type: application/json" \
  -d '{"question":"What is 2+2?","skip_round2":true,"skip_vote":true}' | grep '"type"' | tail -5
pkill -f "app.py"
```
Expected: a `done` event whose `tokens` is now in the low tens/hundreds for a short answer (not ~2-8), and `tokens_estimated` present.

**Commit:** `fix: real token accounting via stream usage + 429 retry/backoff`

---

### B2. Stop recording the Moderator twice in round 2

**Why:** defect #2 — duplicate rows corrupt vote context and stats.

**Step 1 — failing test. Append to `tests/test_tokens.py` (or create `tests/test_orchestrator.py`):**

```python
import sqlite3


async def test_moderator_recorded_once_in_round_two(tmp_db, fake_client):
    """Round 2 must contain exactly ONE moderator row (the synthesis)."""
    events = [
        e async for e in app_mod.stream_council(
            question="Is consciousness computable?",
            force_all=False,
            skip_round2=False,
            skip_vote=True,
            session_id="sess-mod-check",
        )
    ]
    assert not [e for e in events if '"error"' in e], events[-5:]

    conn = sqlite3.connect(tmp_db)
    n = conn.execute(
        "SELECT COUNT(*) FROM responses "
        "WHERE session_id=? AND member_id='moderator' AND round=2",
        ("sess-mod-check",),
    ).fetchone()[0]
    conn.close()
    assert n == 1, f"moderator has {n} round-2 rows; expected exactly 1"
```

> `tmp_db` must be a fixture that creates the schema against the temp DB. Add to `tests/conftest.py`:
> ```python
> @pytest.fixture()
> def tmp_db():
>     import app
>     app.db_init()
>     return app.DB_PATH
> ```

**Step 2 — run and watch it fail:**
```bash
.venv/bin/python -m pytest tests/test_orchestrator.py -k moderator
```
Expected: `assert n == 1` fails with `moderator has 2 round-2 rows; expected exactly 1`.

**Step 3 — implement.**

In `app.py`, find:
```python
    round2_voices = {}
    for member in round1_members:
```
Replace with:
```python
    round2_voices = {}
    # The Moderator's round-2 contribution is the synthesis above. Excluding it
    # here prevents a duplicate round-2 row for the same member.
    r2_members = [m for m in round1_members if m["id"] != "moderator"]
    for member in r2_members:
```

**Step 4 — also fix template-aware names (defect #3).** Add this helper immediately above `stream_council`:

```python
def _display_name(member_id: str, overrides: dict) -> str:
    """Template-aware display name for a member id."""
    ov = overrides.get(member_id) or {}
    return ov.get("name") or COUNCIL_BY_ID[member_id]["name"]
```

Then replace the three offending expressions:

| Where | Old | New |
|---|---|---|
| Arbiter R1 voice block (`app.py:~1344`) | `f"- {COUNCIL_BY_ID[mid]['name']}: {voice}"` | `f"- {_display_name(mid, overrides)}: {voice}"` |
| Vote voice block (`app.py:~1371`) | `f"- {COUNCIL_BY_ID[mid]['name']} ({mid}): {voice[:300]}"` | `f"- {_display_name(mid, overrides)} ({mid}): {voice[:300]}"` |
| R2 `voices_block` (`app.py:~1469`) | `f"- {COUNCIL_BY_ID[mid]['name']} ({mid}): {voice}"` | `f"- {_display_name(mid, overrides)} ({mid}): {voice}"` |

**Step 5 — add a template-name regression test:**

```python
async def test_template_names_reach_member_prompts(tmp_db, fake_client):
    """In template mode the Moderator/Arbiter must see override names."""
    overrides = {"moderator": {"name": "The Chair", "system": "you chair"}}
    [e async for e in app_mod.stream_council(
        question="q", force_all=False, skip_round2=False, skip_vote=True,
        member_overrides=overrides, session_id="sess-name-check",
    )]
    blob = "\n".join(str(c.get("messages")) for c in fake_client.chat.completions.calls)
    assert "The Chair" in blob, "override name never reached a prompt"
```

**Step 6 — verify:**
```bash
.venv/bin/python -m pytest
```
Expected: `5 passed`.

**Commit:** `fix: moderator double-write in round 2; template-aware member names`

---

### B3. Delete dead code and the fake resume claim

**Why:** defects #4, #5, #6. Small, but this is the file a human has to read.

**Steps — apply each as a separate edit in `app.py`:**

1. Delete line `import urllib.request` (unused).
2. Delete line `import asyncio` **only if** B1 didn't reintroduce a use of bare `asyncio`. Check with `grep -n "asyncio\." app.py`. If B1's `await asyncio.sleep(delay)` is present, instead delete the redundant mid-file `import asyncio as _asyncio` and `import traceback as _traceback` (lines ~206-207) and keep the top-level import.
3. In the `from fastapi.responses import ...` line, remove `FileResponse`.
4. Delete the block:
```python
        for event in []:  # placeholder
            pass
```
5. Delete the cosmetic resume block in `stream_council`:
```python
    if last_event_id:
        print(f"[SSE reconnect] client sent Last-Event-ID: {last_event_id}", file=sys.stderr)
```
   Keep the `last_event_id` parameter (removing it would change the signature and break callers) but make the docstring honest:
```python
        last_event_id: accepted for forward compatibility; resume is NOT
            implemented yet (see Milestone E, "SSE resume").
```

**Verify:**
```bash
cd ~/Projects/lab/agora
.venv/bin/python -m pytest          # expected: 5 passed
.venv/bin/python -c "import app; print('imports clean')"   # expected: imports clean
grep -n "placeholder\|_traceback\|urllib.request\|FileResponse" app.py
```
Expected for the last command: **no output** (exit code 1).

**Commit:** `chore: remove dead code, unused imports, and fake resume claim`

---

### B4. Add the missing DB indexes

**Why:** defect #9 — `responses` and `votes` are scanned by `session_id` on every session view.

In `app.py`'s `db_init()`, before `conn.commit()`, add:

```python
    conn.execute("CREATE INDEX IF NOT EXISTS idx_responses_session ON responses(session_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_responses_round ON responses(session_id, round)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_votes_session ON votes(session_id)")
```

**Verify:**
```bash
cd ~/Projects/lab/agora && rm -f /tmp/agora-idx.db && \
AGORA_DB_PATH=/tmp/agora-idx.db .venv/bin/python -c "import app" && \
sqlite3 /tmp/agora-idx.db ".indexes responses"
```
Expected:
```
idx_responses_round
idx_responses_session
```

Apply to the live DB too:
```bash
sqlite3 agora.db "CREATE INDEX IF NOT EXISTS idx_responses_session ON responses(session_id);
CREATE INDEX IF NOT EXISTS idx_responses_round ON responses(session_id, round);
CREATE INDEX IF NOT EXISTS idx_votes_session ON votes(session_id);"
```

**Commit:** `perf: index session lookups on responses and votes`

---

## Milestone C — Decompose the monolith (tests must stay green throughout)

**Rule for this whole milestone:** after **every** task, run `.venv/bin/python -m pytest` and confirm the same pass count. If the count drops, `git checkout .` and retry the task. Never stack two extractions without a green run between them.

Target layout:

```
agora/
├── app.py                 # thin shim -> agora.api (launch command unchanged)
├── agora/
│   ├── __init__.py
│   ├── config.py          # COUNCIL, COUNCIL_BY_ID, prompts, tunables
│   ├── db.py              # all SQLite access
│   ├── llm.py             # client, estimate_tokens, call_member, classify, complete
│   ├── orchestrator.py    # stream_council, _display_name
│   ├── notify.py          # moved from root, with chunking
│   ├── templates.py       # moved from root
│   ├── api.py             # FastAPI app + all routes
│   └── static/
│       ├── index.html
│       ├── app.css
│       └── app.js
└── tests/
```

### C1. Extract `agora/db.py`

Move `DB_PATH`, `db_init`, `db_save_session`, `db_save_response`, `db_get_session`, `db_save_vote`, `db_get_votes`, `db_list_sessions`, `db_stats` into `agora/db.py`. Keep the same function names and signatures.

At the bottom of the moved code add a `get_conn()` helper and use it in every function:

```python
def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn
```

In `app.py`, replace the moved definitions with a re-export so nothing else breaks yet:

```python
from agora.db import (  # noqa: F401 - re-exported for backwards compatibility
    DB_PATH, db_init, db_save_session, db_save_response, db_get_session,
    db_save_vote, db_get_votes, db_list_sessions, db_stats,
)
```

**Verify:**
```bash
.venv/bin/python -m pytest        # same pass count as before
.venv/bin/python -c "import app; app.db_init(); print('db ok')"
```
Expected: pass count unchanged, then `db ok`.

**Commit:** `refactor: extract SQLite layer into agora/db.py`

---

### C2. Extract `agora/config.py`

Move `COUNCIL`, `COUNCIL_BY_ID`, `CLASSIFIER_PROMPT`, `MODERATOR_SYNTHESIS_PROMPT`, `VOTING_PROMPT`, `RETRY_BASE_DELAY`, `RETRY_ATTEMPTS`, `RETRYABLE_STATUS` into `agora/config.py`. Add a model registry so future work stops sprinkling model tags:

```python
MODEL_TAGS = {
    "fast": "gpt-oss:20b-cloud",
    "long_context": "nemotron-3-nano:30b-cloud",
    "vision": "gemma4:31b",
    "deep_reasoning": "gpt-oss:120b-cloud",
    "synthesis": "nemotron-3-super",
    "final": "nemotron-3-ultra",
}

REASONING_MODELS = {"nemotron-3-super", "nemotron-3-ultra", "nemotron-3-nano:30b-cloud"}
```

Re-export from `app.py`:
```python
from agora.config import (  # noqa: F401
    COUNCIL, COUNCIL_BY_ID, CLASSIFIER_PROMPT, MODERATOR_SYNTHESIS_PROMPT,
    VOTING_PROMPT, RETRY_BASE_DELAY, RETRY_ATTEMPTS, RETRYABLE_STATUS,
)
```

**Verify:** `.venv/bin/python -m pytest` → unchanged pass count. `git grep -n "nemotron-3-ultra" -- app.py` → no hits.

**Commit:** `refactor: extract council config and model registry`

---

### C3. Extract `agora/llm.py` — and repoint the test seam

Move `client`, `estimate_tokens`, `call_member`, `classify` into `agora/llm.py`. **Also add** a `complete()` helper and rewrite the voting block in the orchestrator to use it, so exactly one module owns the network client:

```python
async def complete(model: str, messages: list, max_tokens: int = 600,
                   temperature: float = 0.2):
    """Non-streaming completion. Returns (text, usage_total_or_None)."""
    resp = await client.chat.completions.create(
        model=model, messages=messages, max_tokens=max_tokens, temperature=temperature,
    )
    text = resp.choices[0].message.content or ""
    usage = getattr(getattr(resp, "usage", None), "total_tokens", None)
    return text.strip(), usage
```

In `app.py` replace the voting `client.chat.completions.create(...)` call with:
```python
vote_text, _used_total = await _llm.complete(
    model=voter["model"], messages=messages, max_tokens=600, temperature=0.2,
)
_used = _used_total if _used_total is not None else estimate_tokens(vote_text)
tokens_used += _used
total_tokens += _used
```

**Update the test seam** in `tests/conftest.py` — this is the one-line change flagged in A4:
```python
@pytest.fixture()
def fake_client(monkeypatch):
    import agora.llm as llm
    fc = FakeClient()
    monkeypatch.setattr(llm, "client", fc)
    return fc
```
And in `tests/test_tokens.py` / `tests/test_orchestrator.py`, change `import app as app_mod` **references**: `app_mod.call_member` → `agora.llm.call_member`, `app_mod.stream_council` → `agora.orchestrator.stream_council`, `app_mod.COUNCIL_BY_ID` → `agora.config.COUNCIL_BY_ID`, `app_mod.estimate_tokens` → `agora.llm.estimate_tokens`. Add the matching imports at the top of each test file.

**Verify:**
```bash
.venv/bin/python -m pytest        # same pass count
```
Expected: unchanged. If tests fail with `AttributeError: module 'app' has no attribute ...`, you missed a reference update.

**Commit:** `refactor: extract LLM client into agora/llm.py with a single seam`

---

### C4. Extract `agora/orchestrator.py`

Move `stream_council` and `_display_name` into `agora/orchestrator.py`, importing from `agora.config`, `agora.db`, `agora.llm`. Remove the re-export shims from `app.py` that nothing else uses yet — **except** keep `from agora.orchestrator import stream_council` until C5 lands, because the routes still live in `app.py`.

**Verify:**
```bash
.venv/bin/python -m pytest        # same pass count
wc -l app.py                      # should have dropped substantially (routes + UI only)
```

**Commit:** `refactor: extract deliberation orchestrator`

---

### C5. Extract routes, move the UI to static files, leave `app.py` as a shim

**Step 1 — pull the UI out of `app.py`.** The file currently holds three HTML blobs as Python strings: the main `HTML` constant (~line 293-760), `SESSIONS_HTML`, and `STATS_HTML`. Split each into real files:

- `agora/static/index.html` — the markup from `HTML`, with the `<style>...</style>` block replaced by
  `<link rel="stylesheet" href="/static/app.css">` and the `<script>...</script>` block replaced by
  `<script src="/static/app.js"></script>`.
- `agora/static/app.css` — the contents of the old `<style>` block, verbatim.
- `agora/static/app.js` — the contents of the old `<script>` block, verbatim.
- `agora/static/sessions.html` and `agora/static/stats.html` — `SESSIONS_HTML` / `STATS_HTML` verbatim, keeping their `{rows}` / `{total_sessions}` placeholders.

**Step 2 — create `agora/api.py`** with the FastAPI app and every route, loading HTML from disk:

```python
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, StreamingResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from agora import db
from agora.config import COUNCIL, COUNCIL_BY_ID
from agora.orchestrator import stream_council
from agora.templates import TEMPLATES, TEMPLATES_BY_ID, resolve_members

STATIC_DIR = Path(__file__).parent / "static"

app = FastAPI(title="Agora — Ollama Cloud Council")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


def _page(name: str) -> str:
    return (STATIC_DIR / name).read_text(encoding="utf-8")


@app.get("/", response_class=HTMLResponse)
async def root():
    return _page("index.html")
```

Then move the remaining route functions across unchanged, replacing `return HTML` with `return _page("index.html")`, and the sessions/stats pages with `_page("sessions.html")` / `_page("stats.html")`. Move `POST /api/upload` and the vote routes too.

**Step 3 — rewrite `app.py` as a shim:**

```python
"""Agora entrypoint.

The application now lives in the `agora` package; this shim preserves the
historical launch command:  python app.py
"""
from agora.api import app  # noqa: F401  (re-exported: uvicorn/TestClient target)

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("agora.api:app", host="127.0.0.1", port=8765, reload=False)
```

**Step 4 — update the tests** that import `from app import app` to `from agora.api import app`.

**Verify — tests:**
```bash
.venv/bin/python -m pytest
```
Expected: same pass count as Milestone B.

**Verify — the launch command still works:**
```bash
cd ~/Projects/lab/agora
.venv/bin/python app.py &
sleep 3
curl -s http://127.0.0.1:8765/health
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8765/
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8765/static/app.css
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8765/static/app.js
pkill -f "app.py"
```
Expected: `{"status":"ok","council_size":6,...}` then `200`, `200`, `200`.

**Verify — line counts:**
```bash
wc -l app.py agora/*.py agora/static/*
```
Expected: `app.py` under 20 lines; no `.py` file over ~500 lines.

**Commit:** `refactor: split routes and static UI out of app.py`

---

## Milestone D — The features worth actually building

Each task is independently shippable. Order is value-first; D1 is the single biggest UX win.

### D1. Render markdown (and stop showing raw `**asterisks**`)

**Why:** the council's whole output is markdown — tables, headers, code fences. The UI currently dumps it into a `white-space: pre-wrap` div. `IMPROVEMENTS.md` §3 already researched this.

**Step 1 — add pinned CDN assets to `agora/static/index.html`,** immediately before `</head>`:

```html
<link rel="stylesheet"
      href="https://cdn.jsdelivr.net/npm/highlight.js@11.9.0/styles/github-dark.min.css">
<script src="https://cdn.jsdelivr.net/npm/marked@12.0.2/marked.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/dompurify@3.1.5/dist/purify.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/highlight.js@11.9.0/lib/common.min.js"></script>
```

**Step 2 — add the renderer to `agora/static/app.js`:**

```js
// ---- Markdown rendering (D1) ----
const MD_BUFFERS = {};
const MD_TIMERS = {};

function renderMarkdown(id) {
  const raw = MD_BUFFERS[id] || "";
  if (!raw) return;
  const html = marked.parse(raw, { gfm: true, breaks: true });
  const clean = DOMPurify.sanitize(html, { ADD_ATTR: ["target", "rel"] });
  const el = cards[id].body;
  el.innerHTML = clean;
  el.querySelectorAll("pre code").forEach((b) => hljs.highlightElement(b));
  el.querySelectorAll("a").forEach((a) => {
    a.target = "_blank";
    a.rel = "noopener noreferrer";
  });
}

function scheduleRender(id) {
  clearTimeout(MD_TIMERS[id]);
  MD_TIMERS[id] = setTimeout(() => renderMarkdown(id), 100);
}
```

**Step 3 — route deltas through the buffer.** In the `evt.type === "delta"` branch, replace:
```js
    c.body.textContent += evt.text;
```
with:
```js
    MD_BUFFERS[evt.member] = (MD_BUFFERS[evt.member] || "") + evt.text;
    scheduleRender(evt.member);
```

**Step 4 — clear buffers on reset.** In `reset()`, inside the `Object.values(cards).forEach(...)` block, add:
```js
    delete MD_BUFFERS[c.id];
```

> **Note:** the existing code emits the member id as `evt.member`, and `cards` is keyed by member id — so `c` in the delta branch is already the right card. Keep that naming.

**Step 5 — verification.** Create `tests/test_static.py`:

```python
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "agora" / "static"


def test_index_loads_pinned_assets():
    html = (STATIC / "index.html").read_text()
    assert "/static/app.js" in html
    assert "/static/app.css" in html
    assert "marked@12.0.2" in html
    assert "dompurify@3.1.5" in html


def test_app_js_has_sanitized_markdown_pipeline():
    js = (STATIC / "app.js").read_text()
    assert "DOMPurify.sanitize" in js
    assert "marked.parse" in js
    assert "highlightElement" in js
    # sanitize must wrap the parse result, never innerHTML the raw html
    assert "innerHTML = html" not in js


def test_app_js_served_by_api(fake_client):
    from fastapi.testclient import TestClient
    from agora.api import app
    with TestClient(app) as c:
        r = c.get("/static/app.js")
    assert r.status_code == 200
    assert "renderMarkdown" in r.text
```

```bash
.venv/bin/python -m pytest tests/test_static.py
```
Expected: `3 passed`.

**Manual check (do this — it's the actual deliverable):** run `python app.py`, ask `Compare table vs div in HTML`, confirm you see a rendered markdown table with no literal `|` pipes, and a syntax-highlighted code block if the answer includes one.

**Commit:** `feat: sanitized markdown + syntax highlighting in council panels`

---

### D2. Honest progress: rate-limit banners, cold-start timers, TTFT

**Why:** the Arbiter cold-starts for ~65-130 s with a static "speaking..." label, and a 429 currently looks like a hang. B1 already emits `{"type":"waiting", ...}`; the UI ignores it.

**Step 1 — handle the `waiting` event in `agora/static/app.js`,** inside `handleEvent`:

```js
  if (evt.type === "waiting") {
    const c0 = cards[evt.member];
    if (c0) {
      c0.status.textContent =
        evt.reason === "rate_limited"
          ? `rate-limited · retry ${evt.retry_in}s`
          : `retrying in ${evt.retry_in}s`;
      c0.status.className = "status skip";
      c0.card.dataset.waiting = "1";
    }
    return;
  }
```

**Step 2 — add a live per-card elapsed timer.** At the top of `app.js`:

```js
const STARTED_AT = {};
setInterval(() => {
  Object.entries(STARTED_AT).forEach(([id, t0]) => {
    const c = cards[id];
    if (!c || c.status.dataset.done === "1") return;
    const secs = ((performance.now() - t0) / 1000).toFixed(0);
    if (secs > 8) {
      c.meta.textContent = `working… ${secs}s` +
        (secs > 30 ? " (cold start can take ~90s)" : "");
    }
  });
}, 1000);
```

In the `evt.type === "start"` branch add:
```js
    STARTED_AT[evt.member] = performance.now();
    c.status.dataset.done = "0";
```
In the `done` branch add:
```js
    c.status.dataset.done = "1";
```
And in `reset()` add `delete STARTED_AT[c.id];`.

**Step 3 — record time-to-first-token.** In the `delta` branch, before appending:
```js
    if (STARTED_AT[evt.member] && !cards[evt.member].dataset.ttft) {
      const ms = (performance.now() - STARTED_AT[evt.member]).toFixed(0);
      cards[evt.member].dataset.ttft = ms;
    }
```
and in the `done` branch extend the meta text:
```js
    const ttft = c.dataset.ttft ? ` · ${c.dataset.ttft}ms TTFT` : "";
    c.meta.textContent = `R${evt.round} · ${evt.elapsed.toFixed(1)}s · ${evt.tokens} tokens${ttft}`;
```

**Verify:**
```bash
.venv/bin/python -m pytest tests/test_static.py
grep -c "rate-limited" agora/static/app.js     # expected: 1
grep -c "TTFT" agora/static/app.js             # expected: >= 1
```

**Live check:** run the server, ask a question that routes to the Arbiter, confirm the card shows a ticking `working… Ns` counter during the cold start and a `NNNms TTFT` in the final meta line.

**Commit:** `feat: cold-start timer, TTFT, and rate-limit status in the UI`

---

### D3. Session search (FTS5) + pagination

**Why:** defect #10. 7 sessions today, hundreds soon. `db_stats()` on a linear scan is already the only way to find anything.

**Step 1 — failing test. Create `tests/test_search.py`:**

```python
import sqlite3
import pytest

import agora.db as db


def test_fts5_is_available():
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE VIRTUAL TABLE t USING fts5(x)")
    conn.close()


def test_search_finds_matching_session(tmp_db):
    db.db_init()
    conn = db.get_conn()
    for sid, q in [
        ("s1", "Is consciousness computable?"),
        ("s2", "Why is the sky blue?"),
        ("s3", "Should AGI be regulated?"),
    ]:
        conn.execute(
            "INSERT INTO sessions (id, question, intent, route, created_at,"
            " elapsed_total, total_tokens) VALUES (?,?,?,?,?,?,?)",
            (sid, q, "x", "[]", 1.0, 1.0, 1),
        )
    conn.commit()
    conn.close()

    hits = db.search_sessions("consciousness")
    assert [h["id"] for h in hits] == ["s1"]

    assert db.count_sessions() == 3
```

**Step 2 — run and watch it fail:**
```bash
.venv/bin/python -m pytest tests/test_search.py
```
Expected: `AttributeError: module 'agora.db' has no attribute 'search_sessions'`.

**Step 3 — implement in `agora/db.py`.** Inside `db_init()`, before `conn.commit()`, add:

```python
    # Full-text search over session questions (external-content FTS5).
    conn.execute(
        "CREATE VIRTUAL TABLE IF NOT EXISTS sessions_fts "
        "USING fts5(question, content='sessions', content_rowid='rowid')"
    )
    conn.execute(
        "CREATE TRIGGER IF NOT EXISTS sessions_ai AFTER INSERT ON sessions BEGIN "
        "  INSERT INTO sessions_fts(rowid, question) VALUES (new.rowid, new.question); "
        "END"
    )
    conn.execute(
        "CREATE TRIGGER IF NOT EXISTS sessions_ad AFTER DELETE ON sessions BEGIN "
        "  INSERT INTO sessions_fts(sessions_fts, rowid, question) "
        "  VALUES('delete', old.rowid, old.question); "
        "END"
    )
    conn.execute(
        "CREATE TRIGGER IF NOT EXISTS sessions_au AFTER UPDATE ON sessions BEGIN "
        "  INSERT INTO sessions_fts(sessions_fts, rowid, question) "
        "  VALUES('delete', old.rowid, old.question); "
        "  INSERT INTO sessions_fts(rowid, question) VALUES (new.rowid, new.question); "
        "END"
    )
    # Backfill rows that predate the FTS table.
    conn.execute(
        "INSERT INTO sessions_fts(rowid, question) "
        "SELECT rowid, question FROM sessions "
        "WHERE rowid NOT IN (SELECT rowid FROM sessions_fts)"
    )
```

Add the query functions:

```python
def count_sessions() -> int:
    conn = get_conn()
    try:
        return conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
    finally:
        conn.close()


def search_sessions(query: str, limit: int = 20, offset: int = 0) -> list:
    """FTS5 search. Falls back to LIKE when the query is not valid FTS syntax."""
    conn = get_conn()
    try:
        try:
            phrase = '"' + query.replace('"', '""') + '"'
            rows = conn.execute(
                "SELECT s.id, s.question, s.intent, s.created_at, s.elapsed_total,"
                " s.total_tokens "
                "FROM sessions_fts f JOIN sessions s ON s.rowid = f.rowid "
                "WHERE sessions_fts MATCH ? ORDER BY rank LIMIT ? OFFSET ?",
                (phrase, limit, offset),
            ).fetchall()
        except sqlite3.OperationalError:
            like = f"%{query}%"
            rows = conn.execute(
                "SELECT id, question, intent, created_at, elapsed_total, total_tokens "
                "FROM sessions WHERE question LIKE ? ORDER BY created_at DESC "
                "LIMIT ? OFFSET ?",
                (like, limit, offset),
            ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()
```

Also add an `offset` parameter to `db_list_sessions(limit=50, offset=0)` and an `ORDER BY created_at DESC`-consistent `LIMIT ? OFFSET ?`.

**Step 4 — add the endpoint in `agora/api.py`:**

```python
@app.get("/api/search")
async def api_search(q: str = "", limit: int = 20, offset: int = 0):
    limit = max(1, min(limit, 100))
    if not q.strip():
        return {"query": q, "total": db.count_sessions(), "results": []}
    results = db.search_sessions(q.strip(), limit=limit, offset=offset)
    return {"query": q, "count": len(results), "results": results}
```

**Step 5 — verify:**
```bash
.venv/bin/python -m pytest tests/test_search.py
```
Expected: `2 passed`.

```bash
.venv/bin/python app.py &
sleep 3
curl -s "http://127.0.0.1:8765/api/search?q=consciousness"
pkill -f "app.py"
```
Expected: JSON containing the `consciousness` session.

**Commit:** `feat: FTS5 session search with pagination`

---

### D4. Attach a document to the deliberation

**Why:** the Scholar's headline capability is a 1M-token context window and nothing ever feeds it a document. This is the cheapest high-value feature in the list — no new dependency, no new service.

**Step 1 — failing test. Create `tests/test_doc_attach.py`:**

```python
import json

import agora.orchestrator as orch

MARKER = "UNIQUE_MARKER_9f3a2b"


async def test_doc_text_reaches_member_prompts(tmp_db, fake_client):
    payload = MARKER + " " + ("lorem ipsum " * 50)
    [e async for e in orch.stream_council(
        question="Summarize the attached document.",
        force_all=False,
        skip_round2=True,
        skip_vote=True,
        doc_text=payload,
        session_id="sess-doc",
    )]
    sent = json.dumps([c.get("messages") for c in fake_client.chat.completions.calls])
    assert MARKER in sent, "attached document never reached any member prompt"
```

**Step 2 — run and watch it fail:**
```bash
.venv/bin/python -m pytest tests/test_doc_attach.py
```
Expected: `TypeError: stream_council() got an unexpected keyword argument 'doc_text'`.

**Step 3 — implement.** Add a cap constant to `agora/config.py`:

```python
MAX_DOC_CHARS = 200_000  # ~50k tokens; well inside nemotron-3-nano's 1M window
```

In `agora/orchestrator.py`, add `doc_text: Optional[str] = None` to the `stream_council` signature (after `max_session_tokens`). Then where round-1 messages are built, replace:

```python
        messages = [
            {"role": "system", "content": member["system"]},
            {"role": "user", "content": question},
        ]
```

with:

```python
        user_content = question
        if doc_text:
            doc = doc_text[:MAX_DOC_CHARS]
            truncation_note = (
                f"\n\n[document truncated to {MAX_DOC_CHARS} chars]"
                if len(doc_text) > MAX_DOC_CHARS
                else ""
            )
            user_content = (
                f"{question}\n\n"
                f"<document name=\"attachment\">\n{doc}\n</document>"
                f"{truncation_note}"
            )
        messages = [
            {"role": "system", "content": member["system"]},
            {"role": "user", "content": user_content},
        ]
```

Do the same for the round-2 member loop (reuse the same `user_content` variable by hoisting it above the loop).

In `agora/api.py`, accept `doc_text` in the `/api/council` body and thread it through:
```python
    doc_text = (body.get("doc_text") or "").strip() or None
```

**Step 4 — verify:**
```bash
.venv/bin/python -m pytest tests/test_doc_attach.py
```
Expected: `1 passed`.

```bash
.venv/bin/python -m pytest
```
Expected: all green (previous count + 1).

**Commit:** `feat: attach a document to a deliberation`

---

### D5. Ask the council from Telegram

**Why:** `notify.py` already exists and works. This turns Agora from "a page I have to open" into "a thing I text". Requires one manual credential check, so it ships as an opt-in module.

**Step 1 — move `notify.py` into the package with chunking.** Create `agora/notify.py` (adapted from the existing root file) adding a chunker, because Telegram rejects messages over 4096 chars:

```python
TELEGRAM_LIMIT = 4096


def chunk_message(text: str, limit: int = 4000) -> list:
    """Split into <=limit-char pieces, preferring paragraph boundaries."""
    if len(text) <= limit:
        return [text]
    chunks, current = [], ""
    for para in text.split("\n\n"):
        if len(current) + len(para) + 2 > limit:
            if current:
                chunks.append(current)
            current = para
        else:
            current = f"{current}\n\n{para}" if current else para
    if current:
        chunks.append(current)
    return chunks
```

**Step 2 — failing test. Create `tests/test_notify.py`:**

```python
from agora.notify import chunk_message


def test_short_message_is_one_chunk():
    assert chunk_message("hello") == ["hello"]


def test_long_message_is_split_under_limit():
    text = "\n\n".join(["x" * 300] * 30)          # 9000+ chars
    chunks = chunk_message(text)
    assert len(chunks) > 1
    assert all(len(c) <= 4000 for c in chunks)
    assert "".join(chunks).replace("\n\n", "") == text.replace("\n\n", "")
```

**Step 3 — run and watch it fail, then implement, then verify:**
```bash
.venv/bin/python -m pytest tests/test_notify.py     # fail: ModuleNotFoundError
# ... create agora/notify.py ...
.venv/bin/python -m pytest tests/test_notify.py     # expected: 2 passed
```

**Step 4 — create `agora/bot.py`:**

```python
"""Telegram front end: text the council, get the Arbiter's verdict back.

Run:  .venv/bin/python -m agora.bot
Requires TELEGRAM_BOT_TOKEN and TELEGRAM_ALLOWED_CHAT_ID in ~/.hermes/.env.
"""
import asyncio
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

from dotenv import load_dotenv

from agora.notify import chunk_message, send
from agora.orchestrator import stream_council

load_dotenv(Path.home() / ".hermes" / ".env")

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
ALLOWED = os.getenv("TELEGRAM_ALLOWED_CHAT_ID") or os.getenv("TELEGRAM_HOME_CHANNEL")
POLL_TIMEOUT = 50


def _api(method: str, **params):
    url = f"https://api.telegram.org/bot{TOKEN}/{method}"
    data = urllib.parse.urlencode(params).encode()
    with urllib.request.urlopen(url, data=data, timeout=POLL_TIMEOUT + 10) as r:
        return json.loads(r.read())


async def _collect_arbiter(question: str) -> str:
    """Run a deliberation, keep only the Arbiter's text."""
    buf = {}
    async for raw in stream_council(
        question=question, force_all=False, skip_round2=False, skip_vote=False
    ):
        if not raw.startswith("data: "):
            continue
        try:
            evt = json.loads(raw[6:].strip())
        except json.JSONDecodeError:
            continue
        if evt.get("type") == "delta" and evt.get("member") == "arbiter":
            buf["arbiter"] = buf.get("arbiter", "") + evt["text"]
    return buf.get("arbiter", "").strip() or "(the council returned no verdict)"


def main() -> int:
    if not TOKEN:
        print("TELEGRAM_BOT_TOKEN missing", file=sys.stderr)
        return 1
    print("Agora bot listening… (Ctrl-C to stop)", file=sys.stderr)
    offset = 0
    while True:
        try:
            upd = _api("getUpdates", offset=offset, timeout=POLL_TIMEOUT)
        except Exception as e:
            print(f"poll error: {e}", file=sys.stderr)
            time.sleep(5)
            continue
        for u in upd.get("result", []):
            offset = u["update_id"] + 1
            msg = u.get("message") or {}
            text = (msg.get("text") or "").strip()
            chat_id = (msg.get("chat") or {}).get("id")
            if not text or chat_id is None:
                continue
            if ALLOWED and str(chat_id) != str(ALLOWED):
                print(f"ignoring chat {chat_id}", file=sys.stderr)
                continue
            if text in {"/start", "/help"}:
                send("Ask me anything. The council will deliberate and I'll return the verdict.")
                continue
            send("🏛️ Convening the council… this can take 2-4 minutes.")
            verdict = asyncio.run(_collect_arbiter(text))
            for part in chunk_message(verdict):
                send(part)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

**Step 5 — verification.**
```bash
.venv/bin/python -m pytest tests/test_notify.py     # 2 passed
.venv/bin/python -c "import agora.bot; print('bot imports ok')"
```
Expected: `2 passed`, then `bot imports ok`.

**Manual E2E (requires a real token — mark as unverified until done):**
```bash
.venv/bin/python -m agora.bot
```
Send the bot "What is the capital of France?" and expect a "Convening the council…" ack followed by the Arbiter's verdict within ~4 min. **If you cannot test this, say so in the commit message rather than claiming it works.**

**Commit:** `feat: Telegram bot front end for the council`

---

### D6. Quota guard

**Why:** free tier is 1 concurrent with 5 h / 7 d resets. Today a 12-call deliberation can silently eat the window, and the next request just 429s. Track it and show it.

**Step 1 — failing test. Create `tests/test_quota.py`:**

```python
import agora.db as db


def test_usage_accumulates_per_model(tmp_db):
    db.db_init()
    db.record_usage("gpt-oss:20b-cloud", 100)
    db.record_usage("gpt-oss:20b-cloud", 50)
    db.record_usage("nemotron-3-ultra", 900)

    q = db.quota_today()
    by_model = {row["model"]: row for row in q["by_model"]}
    assert by_model["gpt-oss:20b-cloud"]["calls"] == 2
    assert by_model["gpt-oss:20b-cloud"]["tokens"] == 150
    assert by_model["nemotron-3-ultra"]["calls"] == 1
    assert q["total_calls"] == 3
```

**Step 2 — run and watch it fail:**
```bash
.venv/bin/python -m pytest tests/test_quota.py
```
Expected: `AttributeError: module 'agora.db' has no attribute 'record_usage'`.

**Step 3 — implement in `agora/db.py`.** In `db_init()` add:

```python
    conn.execute(
        "CREATE TABLE IF NOT EXISTS usage ("
        "  id INTEGER PRIMARY KEY AUTOINCREMENT,"
        "  model TEXT NOT NULL,"
        "  day TEXT NOT NULL,"          # YYYY-MM-DD local
        "  tokens INTEGER NOT NULL DEFAULT 0,"
        "  created_at REAL NOT NULL"
        ")"
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_usage_day ON usage(day, model)")
```

Add the functions:

```python
def record_usage(model: str, tokens: int) -> None:
    day = time.strftime("%Y-%m-%d")
    conn = get_conn()
    try:
        conn.execute(
            "INSERT INTO usage (model, day, tokens, created_at) VALUES (?,?,?,?)",
            (model, day, int(tokens), time.time()),
        )
        conn.commit()
    finally:
        conn.close()


def quota_today() -> dict:
    day = time.strftime("%Y-%m-%d")
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT model, COUNT(*) AS calls, COALESCE(SUM(tokens),0) AS tokens "
            "FROM usage WHERE day = ? GROUP BY model ORDER BY calls DESC",
            (day,),
        ).fetchall()
    finally:
        conn.close()
    by_model = [dict(r) for r in rows]
    return {
        "day": day,
        "by_model": by_model,
        "total_calls": sum(r["calls"] for r in by_model),
        "total_tokens": sum(r["tokens"] for r in by_model),
    }
```

**Step 4 — call `record_usage` on every completion.** In `agora/llm.py` inside `call_member`, right where the `done` dict is built, add:

```python
    from agora import db as _db
    _db.record_usage(member["model"], tokens)
```

Do the same in the round-1/round-2 save sites in `orchestrator.py` for the Arbiter/Moderator paths, and in the voting loop after `complete()`.

**Step 5 — expose it:**

```python
@app.get("/api/quota")
async def api_quota():
    return db.quota_today()
```

**Step 6 — verify:**
```bash
.venv/bin/python -m pytest tests/test_quota.py     # expected: 1 passed
.venv/bin/python -m pytest                          # expected: all green
.venv/bin/python app.py &
sleep 3 && curl -s http://127.0.0.1:8765/api/quota && pkill -f "app.py"
```
Expected: `{"day":"2026-09-16","by_model":[],"total_calls":0,"total_tokens":0}` on a fresh DB.

**Commit:** `feat: per-model usage tracking and /api/quota`

---

## Milestone E — Backlog (spec'd, not scheduled)

Do not start these until D1-D6 are merged. Each is deliberately left shorter than the tasks above; flesh out to the same standard before starting.

1. **SSE resume (real).** Add an in-memory ring buffer `{session_id: [(event_id, payload)]}` capped at ~2000 events; on reconnect with `Last-Event-ID`, replay `id > last_event_id` before continuing live. Only worth it once a client that auto-reconnects exists (the current client uses `fetch`, not `EventSource`, so nothing reconnects today). ~80 lines + one test.
2. **Convergence loop (rounds 3..N).** Replace the fixed two-round structure with: after each round, ask the Moderator "has consensus changed? if not, `DONE`" and stop early. Saves free-tier quota on easy questions. Add a `max_rounds` request param, default 2.
3. **Break the 1-concurrency ceiling.** Route a configurable subset of the council to local models (LM Studio / llama.cpp on `127.0.0.1`) or a second provider key so members can answer in parallel. Requires the `MODEL_TAGS` registry from C2 to become a per-member provider map. This is the single biggest latency win available (~4 min → ~90 s) and is the main reason to keep the registry.
4. **True RAG.** Chunk → embed → retrieve. Needs an embedding model; prefer a local one (`nomic-embed-text` via local Ollama) to avoid a new cloud dependency. Store vectors in SQLite via `sqlite-vec`. Requires D4 as the prerequisite.
5. **Deliberation flow graph.** `IMPROVEMENTS.md` §8 proposes a CSS state diagram: nodes = members, edges = citations detected in the Arbiter's text, colour = agreement. Pure frontend; pairs well with D2's per-card data.
6. **Export to PDF.** Render a session to PDF via headless Chromium (`playwright`). Depends on D1 (markdown → HTML).
7. **Multi-user + share links.** Read-only public session URLs with an opaque token. Needs auth + a hosting decision (see open questions).
8. **TTS verdict.** Read the Arbiter's answer aloud. Local Kokoro is already installed at `~/.venvs/kokoro` (see the `hyperframes tts` path in the environment notes); no cloud dependency.
9. **Deploy.** Dockerfile + `render.yaml` for the API, plus a Vercel static front end if the UI ever splits from the backend. Bind to `0.0.0.0`, add a `/health` check to the platform config, and remember the Arbiter's 130 s cold start will trip most default proxy timeouts — set them explicitly.
10. **"The Gadfly" adversarial member.** A seventh member whose only instruction is to attack whatever consensus formed, with no synthesis duties. Cheap to add via `templates.py`; gives the council a real dissent channel instead of polite agreement.
11. **README rewrite.** `README.md` documents Phase 4 with a 35 KB `app.py`. After Milestone C it is doubly wrong. Regenerate it from the actual file tree and endpoints.

---

## Tests / validation strategy

- **Every fix and feature follows the same loop:** write the failing test → run it and *read the failure* → implement minimally → run to green → commit. The failure message must be the one the plan predicts; if it isn't, stop and figure out why before implementing.
- **No network in tests, ever.** `tests/conftest.py` forces `OLLAMA_API_KEY=test-key-not-real` and patches the client seam. If a test hangs or takes >5 s, you have leaked a real call — fix the seam, don't add a timeout.
- **`tmp_db` for anything touching SQL.** Never let a test write to `agora.db`.
- **Full suite after every task:** `.venv/bin/python -m pytest`. The pass count is your regression signal:
  | After | Expected passes |
  |---|---|
  | A4 | 1 |
  | B1 | 3 |
  | B2 | 5 |
  | B3 | 5 |
  | B4 | 5 |
  | C1-C4 | 5 |
  | C5 | 5 |
  | D1 | 8 |
  | D2 | 8 |
  | D3 | 10 |
  | D4 | 11 |
  | D5 | 13 |
  | D6 | 14 |
- **Frontend verification is honest verification.** There is no JS test runner and adding one is not worth it (YAGNI). Frontend tasks are verified by (a) a Python test asserting the served asset contains the sanitizer/handler, and (b) an explicitly documented manual check. Do not claim a UI feature works off the back of a grep alone.
- **One real end-to-end call per milestone.** Free tier is scarce, so budget it: one live deliberation at the end of B, one at the end of C, one after D6. Follow the curl + `pkill` pattern from B1 Step 8.
- **Commit cadence:** one commit per task, sized as written. Never batch two tasks into one commit — the whole point is that `git bisect` works.

---

## Risks, tradeoffs, and open questions

### Risks

| # | Risk | Impact | Mitigation |
|---|---|---|---|
| R1 | **No version control + an external writer.** The workspace visibly changed mid-session (10 → 13 files, `app.py` 53 KB → 70 KB) with file mtimes that don't match the change time. | Every change is unrecoverable; two agents may clobber each other. | A1 freezes the bytes immediately; `.baseline-commit` records the hash. If files move again, stop and escalate rather than merging blindly. |
| R2 | **Refactoring a 1,646-line monolith with (initially) zero tests.** | Silent regressions in the orchestration path. | Milestone B *before* Milestone C; full suite between every extraction; `git checkout .` as the escape hatch. |
| R3 | **`stream_options={"include_usage": true}` may be rejected by Ollama Cloud.** | B1 blocks or produces 400s. | The probe in B1 Step 1 decides between path A and path B up front. Path B still fixes the bug (estimate + consistent accounting). |
| R4 | **Free tier = 1 concurrent.** The "council" is inherently serial; D2's UX only makes the wait tolerable, it doesn't remove it. | 2-4 min per multi-round deliberation; a bad experience for daily use. | Milestone E item 3 (local models / second provider) is the real fix. Until then, `skip_round2` and `max_session_tokens` are the escape valves. |
| R5 | **Model tags are hardcoded and tier-gated.** `nemotron-3-ultra` is "High Usage"; Ollama can re-tier or retire tags. | Whole council breaks at once on a provider-side change. | C2's `MODEL_TAGS` registry makes a swap a one-line change. Keep `verify_models.py` runnable as a pre-flight. |
| R6 | **Arbiter cold start ~65-130 s.** | Proxy/SSE timeouts, and users assuming it's hung. | D2 surfaces it. If deployed, set proxy read timeout > 300 s explicitly. |
| R7 | **Live DB has real data** (7 sessions, 18 responses, 4 votes). | A careless migration destroys history. | All Milestone B/C/D schema changes are additive (`ADD COLUMN`, `CREATE TABLE IF NOT EXISTS`, `CREATE INDEX`). No `DROP`, no type changes, no renames. Back up first: `cp agora.db agora.db.$(date +%s).bak`. |
| R8 | **Secrets in `~/.hermes/.env`.** | Leaking an API key into git history. | `.gitignore` covers `.env` from A1. Never `git add -f` it. Rotate if it ever lands. |
| R9 | **D5 (Telegram) cannot be verified without a real token.** | Shipping an untested path as "done". | The plan says so explicitly. Either test it manually and record it in the commit, or leave the feature behind a flag and state it is unverified. |

### Tradeoffs taken deliberately

- **Markdown via CDN (D1) rather than vendored.** Faster to ship, but the UI now depends on jsdelivr. If offline operation matters, vendor `marked`, `dompurify`, and `highlight.js` into `agora/static/vendor/` and drop the CDN links — pinning versions makes that swap mechanical.
- **FTS5 external-content table (D3) rather than a plain `LIKE`.** More schema, but it ranks results and scales past a few hundred sessions. The `LIKE` fallback keeps malformed queries from 500ing.
- **Per-member sequential retry (B1) rather than a session-level queue.** Simpler and keeps SSE simple, but a 429 in round 1 delays round 2 instead of reordering work. A real queue is Milestone E territory.
- **`estimate_tokens` as chars/4.** Wrong by maybe ±20% depending on language and tokenizer. Acceptable for a free-tier guard; not acceptable for billing. If billing ever matters, use the tokenizer for the specific model.
- **No `delegate_task`/Kanban orchestration for this plan.** It is a single coherent refactor with a strict ordering constraint and a shared test suite — parallelising it across agents would guarantee merge conflicts on `app.py`. Do it sequentially, or delegate *only* the independent Milestone D features after Milestone C has removed the monolith.

### Open questions (answer these before Milestone E)

1. **Deploy target?** Render is the established pattern in this environment for backend demos; Vercel for static. Confirm before writing a Dockerfile, since the Arbiter's 130 s cold start constrains the platform choice.
2. **Is the free tier permanent?** If a paid Ollama plan (or OpenCode Go) is available for Agora, R4 disappears and Milestone E item 3 becomes unnecessary.
3. **Should the council mix in local models?** The M5 Pro / LM Studio stack exists in this environment. Local members would break the 1-concurrency ceiling at zero marginal cost, which is the biggest available performance win.
4. **Single-user or multi-user?** Determines whether Milestone E item 7 needs real auth or just an opaque link token.
5. **Is the Telegram bot (D5) wanted, or is the web UI enough?** `notify.py` exists but nothing uses it today, which suggests the intent was there and stalled.
6. **What is the actual use case?** If Agora is a demo/experiment, stop after Milestone D and skip deployment entirely. If it is meant to be a daily driver, Milestone E item 3 (concurrency) is not optional.

---

## Suggested execution order (start here)

1. **A1** — git init + baseline commit. *Nothing else matters until this exists.*
2. **A2, A3, A4** — deps, DB seam, test harness. ~20 min, unlocks everything.
3. **B1** — the probe first, then the token fix. This is the bug that makes every other number in the app untrustworthy.
4. **B2** — moderator duplicate + template names.
5. **B3, B4** — cleanup + indexes. Quick.
6. **C1 → C5** — extract, testing green between each.
7. **D1** — markdown. Biggest visible win; you will immediately like the app more.
8. **D2 → D6** — in order.
9. **E** — pick by open-question answers.
