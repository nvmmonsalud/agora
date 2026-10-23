from agora.catalog import COUNCIL_BY_ID
"""Accounting happens before semantic parsing and gates every later call."""
import asyncio
import json
from types import SimpleNamespace

import pytest

from tests.conftest import _Resp, _Chunk


async def collect(**options):
    from tests.conftest import runtime as app
    return [chunk async for chunk in app.stream_council(
        question="q", force_all=False, skip_round2=options.pop("skip_round2", True),
        skip_vote=options.pop("skip_vote", False), session_id="budget-run", **options)]


@pytest.mark.parametrize("content", ["not JSON", "", '{"ranking":42}'])
async def test_invalid_votes_are_counted_before_parsing(fake_client, content):
    from tests.conftest import runtime as app
    original = fake_client.chat.completions.create

    async def create(**kwargs):
        if not kwargs.get("stream") and "ranking" in json.dumps(kwargs["messages"]).lower():
            return _Resp(content, usage_total=19)
        return await original(**kwargs)

    fake_client.chat.completions.create = create
    await collect()
    session = app.store.db_get_session("budget-run")
    votes = [row for row in session["usage"]["ledger"] if row["phase"] == "vote"]
    assert len(votes) == 2
    assert sum(row["total_tokens"] for row in votes) == 38
    assert session["total_tokens"] == session["usage"]["total_tokens"] == app.store.db_quota_today()["total_tokens"]


async def test_invalid_classifier_usage_survives_fallback(fake_client):
    from tests.conftest import runtime as app
    original = fake_client.chat.completions.create

    async def create(**kwargs):
        if not kwargs.get("stream"):
            return _Resp("bad JSON", usage_total=60)
        return await original(**kwargs)

    fake_client.chat.completions.create = create
    await collect(skip_vote=True, max_session_tokens=50)
    session = app.store.db_get_session("budget-run")
    assert len(fake_client.chat.completions.calls) == 0
    assert session["total_tokens"] == 60
    assert session["usage"]["ledger"][0]["phase"] == "classifier"


async def test_invalid_judge_usage_is_in_session_total(fake_client):
    from tests.conftest import runtime as app
    original = fake_client.chat.completions.create

    async def create(**kwargs):
        if "agreement_before" in json.dumps(kwargs["messages"]):
            return _Resp("invalid metric", usage_total=37)
        return await original(**kwargs)

    fake_client.chat.completions.create = create
    await collect(skip_round2=False, skip_vote=True)
    session = app.store.db_get_session("budget-run")
    assert session["metric_status"] == "unavailable"
    assert session["usage"]["ledger"][-1]["total_tokens"] == 37
    assert session["total_tokens"] == session["usage"]["total_tokens"]


async def test_exhausted_budget_does_not_start_judge(fake_client):
    from tests.conftest import runtime as app
    # Classifier 7 + six streamed calls at 5 = 37, then judge is forbidden.
    await collect(skip_round2=False, skip_vote=True, max_session_tokens=37)
    session = app.store.db_get_session("budget-run")
    assert session["total_tokens"] == 37
    assert not any(row["phase"] == "judge" for row in session["usage"]["ledger"])
    assert session["metric_status"] == "unavailable"


async def test_retry_attempts_record_unknown_usage_without_double_count(fake_client, fast_retry):
    from tests.conftest import runtime as app
    fake_client.chat.completions.fail_times = 1
    await collect(skip_vote=True)
    session = app.store.db_get_session("budget-run")
    rows = session["usage"]["ledger"]
    assert len(rows) == len(fake_client.chat.completions.calls)
    failed = [row for row in rows if row["outcome"] == "failed"]
    assert len(failed) == 1
    assert failed[0]["usage_source"] == "unknown" and failed[0]["total_tokens"] is None
    assert session["usage"]["unknown_calls"] == 1
    assert session["total_tokens"] == session["usage"]["total_tokens"]


async def test_cancelled_stream_accounts_and_releases_permit(fake_client, monkeypatch):
    from tests.conftest import runtime as app
    from contextlib import asynccontextmanager
    held = []
    closed = []

    @asynccontextmanager
    async def slot():
        held.append(True)
        try:
            yield
        finally:
            held.pop()

    async def stream():
        try:
            yield _Chunk(content="partial answer")
            await asyncio.Event().wait()
        finally:
            closed.append(True)

    async def create(**kwargs):
        return stream()

    monkeypatch.setattr(app, "PROVIDER_PERMIT_FACTORY", slot)
    fake_client.chat.completions.create = create
    generator = app.call_member(COUNCIL_BY_ID["sage"], [])
    await anext(generator)  # start
    assert (await anext(generator))["type"] == "delta"
    assert held
    await generator.aclose()
    assert not held and closed
    conn = app.store.get_conn()
    try:
        row = conn.execute("SELECT * FROM usage").fetchone()
    finally:
        conn.close()
    assert row["outcome"] == "cancelled"
    assert row["usage_source"] == "estimated"
    assert row["total_tokens"] > 0


async def test_nonstream_call_deadline_accounts_unknown_attempt(fake_client, monkeypatch):
    from tests.conftest import runtime as app

    async def create(**kwargs):
        await asyncio.Event().wait()

    fake_client.chat.completions.create = create
    monkeypatch.setattr(app, "CALL_TIMEOUT", .01)
    result = await app.classify("q")
    assert result["error_code"] == "classifier_unavailable"
    conn = app.store.get_conn()
    try:
        row = conn.execute("SELECT * FROM usage").fetchone()
    finally:
        conn.close()
    assert row["usage_source"] == "unknown"
    assert row["total_tokens"] is None


def test_legacy_usage_remains_unattributed(fake_client):
    from tests.conftest import runtime as app
    app.store.db_record_usage("legacy-model", 42)
    conn = app.store.get_conn()
    try:
        row = conn.execute("SELECT * FROM usage").fetchone()
    finally:
        conn.close()
    assert row["usage_source"] == "legacy_unattributed"
    assert row["session_id"] is None and row["total_tokens"] is None
    assert app.store.db_quota_today()["total_tokens"] == 42


async def test_gateway_deadline_never_cancels_suspended_consumer():
    from agora.llm import CallGateway, CallResult

    async def stream():
        yield _Chunk(content="answer")
        await asyncio.Event().wait()

    async def create(**kwargs):
        return stream()

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    rows = []
    gateway = CallGateway(lambda: client, rows.append, timeout=.01)
    events = gateway.events(CallResult(), model="fake", stream=True)
    await anext(events)
    # A timeout context held across yield would cancel this consumer sleep.
    await asyncio.sleep(.025)
    with pytest.raises(TimeoutError):
        await anext(events)
    assert rows[0]["outcome"] == "timed_out"


async def test_gateway_bounds_stalled_close_and_releases_permit():
    from agora.llm import CallGateway, CallResult
    from contextlib import asynccontextmanager
    held = []
    closed = []

    class Stream:
        def __aiter__(self):
            return self

        async def __anext__(self):
            await asyncio.Event().wait()

        async def close(self):
            try:
                await asyncio.Event().wait()
            finally:
                closed.append(True)

    async def create(**kwargs):
        return Stream()

    @asynccontextmanager
    async def permit():
        held.append(True)
        try:
            yield
        finally:
            held.pop()

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    rows = []
    gateway = CallGateway(lambda: client, rows.append, permit_factory=permit,
                          timeout=.01, cleanup_timeout=.01)
    events = gateway.events(CallResult(), model="fake", stream=True)
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(anext(events), .2)
    assert not held and closed
    assert rows[0]["outcome"] == "timed_out"


def test_usage_migration_preserves_legacy_row_on_scratch_copy(fake_client, tmp_path, monkeypatch):
    import sqlite3
    from tests.conftest import runtime as app

    source = sqlite3.connect(tmp_path / "legacy.db")
    source.execute("CREATE TABLE usage (id INTEGER PRIMARY KEY AUTOINCREMENT, model TEXT NOT NULL, day TEXT NOT NULL, tokens INTEGER NOT NULL DEFAULT 0, created_at REAL NOT NULL)")
    source.execute("INSERT INTO usage (model,day,tokens,created_at) VALUES ('legacy','2026-10-01',42,1)")
    source.commit()
    scratch_path = tmp_path / "migrated.db"
    with sqlite3.connect(scratch_path) as scratch:
        source.backup(scratch)
    monkeypatch.setattr(app.store, 'DB_PATH', scratch_path)
    app.store.db_init()
    app.store.db_init()  # Migration is idempotent.
    conn = app.store.get_conn()
    try:
        row = dict(conn.execute("SELECT * FROM usage").fetchone())
    finally:
        conn.close()
    assert row["tokens"] == 42 and row["model"] == "legacy"
    assert row["session_id"] is None and row["total_tokens"] is None
    assert row["usage_source"] == "legacy_unattributed"
    assert source.execute("SELECT tokens FROM usage").fetchone()[0] == 42
    assert "session_id" not in {row[1] for row in source.execute("PRAGMA table_info(usage)")}
    source.close()
