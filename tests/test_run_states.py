from templates import resolve_members
from agora.catalog import COUNCIL_BY_ID
from agora.catalog import COUNCIL
"""M1.2: persisted outcomes, not EOF or a response row, determine success."""
import asyncio
import json
import sqlite3

import pytest

from tests.conftest import _Chunk, authorized_client


async def run(sid, **kwargs):
    from tests.conftest import runtime as app
    return [chunk async for chunk in app.stream_council(
        "q", kwargs.pop("force_all", False), kwargs.pop("skip_round2", True),
        kwargs.pop("skip_vote", True), session_id=sid, **kwargs)]


async def test_success_persists_terminal_before_emitting(fake_client, parse_sse):
    from tests.conftest import runtime as app
    observed = []
    async for chunk in app.stream_council("q", False, True, True, session_id="success"):
        for event in parse_sse([chunk]):
            if event["type"] == "session_end":
                persisted = app.store.db_get_session("success")
                assert persisted["status"] == event["status"] == "completed"
                assert persisted["finished_at"] is not None
                observed.append(event)
    assert len(observed) == 1
    session = app.store.db_get_session("success")
    assert all(r["status"] == "completed" and r["answer_kind"] == "visible"
               for r in session["responses"])
    assert session["metric_status"] == "not_requested"


async def test_member_failure_is_partial_not_complete(fake_client, fast_retry, parse_sse):
    from tests.conftest import runtime as app
    fake_client.chat.completions.fail_models[COUNCIL_BY_ID["sage"]["model"]] = RuntimeError("sensitive provider detail")
    events = parse_sse(await run("partial"))
    session = app.store.db_get_session("partial")
    assert session["status"] == "partial"
    assert session["finished_at"] is not None
    assert any(r["member_id"] == "sage" and r["status"] == "failed"
               for r in session["responses"])
    assert not any(e["type"] == "done" and e.get("member") == "sage" for e in events)
    assert "sensitive provider detail" not in json.dumps(events)
    assert events[-1]["type"] == "session_end"
    assert events[-1]["status"] == "partial"


async def test_all_members_failed_is_failed(fake_client, fast_retry, parse_sse):
    from tests.conftest import runtime as app
    fake_client.chat.completions.fail_models = {
        member["model"]: RuntimeError("private fault") for member in COUNCIL
        if member["id"] != "herald"}
    events = parse_sse(await run("failed"))
    assert app.store.db_get_session("failed")["status"] == "failed"
    assert events[-1]["status"] == "failed"
    assert not any(e["type"] == "done" for e in events)


async def test_reasoning_only_is_explicit_no_visible_answer(fake_client, parse_sse):
    from tests.conftest import runtime as app
    fake_client.chat.completions.stream_text = ""
    fake_client.chat.completions.reasoning_text = "private reasoning is not an answer"
    events = parse_sse(await run("no-answer"))
    session = app.store.db_get_session("no-answer")
    assert session["status"] == "failed"
    assert all(not r["text"].strip() and r["status"] == "no_answer"
               and r["answer_kind"] == "no_visible_answer" for r in session["responses"])
    assert not any(e["type"] == "done" for e in events)


async def test_failure_mid_stream_saves_partial_text_once(fake_client, monkeypatch, parse_sse):
    from tests.conftest import runtime as app
    real_create = fake_client.chat.completions.create
    closed = []

    async def broken():
        try:
            yield _Chunk(content="visible prefix")
            raise RuntimeError("private stream fault")
        finally:
            closed.append(True)

    async def create(**kwargs):
        if kwargs.get("stream"):
            return broken()
        return await real_create(**kwargs)

    monkeypatch.setattr(fake_client.chat.completions, "create", create)
    events = parse_sse(await run("mid-fault"))
    session = app.store.db_get_session("mid-fault")
    assert session["status"] == "partial"
    assert len(session["responses"]) == len(session["route"])
    assert all(r["text"] == "visible prefix" and r["status"] == "partial"
               for r in session["responses"])
    assert len(closed) == len(session["responses"])
    assert all(e["type"] != "done" for e in events)


async def test_generator_close_cancels_and_preserves_current_text(fake_client, parse_sse):
    from tests.conftest import runtime as app
    gen = app.stream_council("q", False, True, True, session_id="closed")
    async for chunk in gen:
        if any(e["type"] == "delta" for e in parse_sse([chunk])):
            break
    await gen.aclose()
    session = app.store.db_get_session("closed")
    assert session["status"] == "cancelled"
    assert session["finished_at"] is not None
    assert len(session["responses"]) == 1
    assert session["responses"][0]["status"] == "cancelled"
    assert session["responses"][0]["text"].strip()


async def test_task_cancellation_is_not_success(fake_client, monkeypatch):
    from tests.conftest import runtime as app
    real_create = fake_client.chat.completions.create
    entered = asyncio.Event()

    async def blocking():
        yield _Chunk(content="before cancel")
        entered.set()
        await asyncio.Event().wait()

    async def create(**kwargs):
        if kwargs.get("stream"):
            return blocking()
        return await real_create(**kwargs)

    monkeypatch.setattr(fake_client.chat.completions, "create", create)
    task = asyncio.create_task(app._run_async_council("cancel-task", "q", skip_round2=True, skip_vote=True))
    await asyncio.wait_for(entered.wait(), 2)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    session = app.store.db_get_session("cancel-task")
    assert session["status"] == "cancelled"
    assert session["responses"][0]["text"] == "before cancel"
    assert session["responses"][0]["status"] == "cancelled"


async def test_judge_failure_is_unavailable_not_fabricated(fake_client, monkeypatch, parse_sse):
    from tests.conftest import runtime as app

    async def unavailable(*args):
        return None

    monkeypatch.setattr(app, "judge_convergence", unavailable)
    events = parse_sse(await run("no-metric", skip_round2=False))
    session = app.store.db_get_session("no-metric")
    assert session["status"] == "partial"
    assert session["metric_status"] == "unavailable"
    assert session["agreement_before"] is None
    assert session["agreement_after"] is None
    assert any(e["type"] == "metric_unavailable" for e in events)


def test_restart_recovery_never_certifies_legacy_rows(fake_client, monkeypatch, tmp_path):
    from tests.conftest import runtime as app
    monkeypatch.setattr(app.store, 'DB_PATH', str(tmp_path / "legacy.db"))
    conn = sqlite3.connect(app.store.DB_PATH)
    conn.execute("CREATE TABLE sessions (id TEXT PRIMARY KEY, question TEXT NOT NULL, intent TEXT, route TEXT, created_at REAL NOT NULL, elapsed_total REAL, total_tokens INTEGER, agreement_before REAL, agreement_after REAL, fault_line TEXT)")
    conn.execute("INSERT INTO sessions (id,question,created_at,elapsed_total,total_tokens) VALUES ('old-done','q',1,3,5),('old-open','q',1,NULL,NULL)")
    conn.commit()
    conn.close()
    app.store.db_init()
    app.store.db_init()  # additive, idempotent migration
    app.store.db_begin_session("stale", "q", mode="background")
    app.store.recover_interrupted_sessions()
    for sid in ("old-done", "old-open"):
        assert app.store.db_get_session(sid)["status"] == "legacy_unverified"
    assert app.store.db_get_session("stale")["status"] == "interrupted"
    with authorized_client(app.app) as client:
        assert client.get("/api/council/async/stale").json()["status"] == "interrupted"
        assert client.get("/api/council/async/old-done").json()["status"] == "legacy_unverified"


def test_queued_run_is_durable_before_job_runs(fake_client, monkeypatch):
    from tests.conftest import runtime as app

    async def hold(*args, **kwargs):
        await asyncio.Event().wait()

    monkeypatch.setattr(app, "_run_async_council", hold)
    with authorized_client(app.app) as client:
        body = client.post("/api/council/async", json={"question": "q", "template_id": "research", "skip_round2": True, "skip_vote": True}).json()
        session = app.store.db_get_session(body["session_id"])
        assert session["status"] == "queued"
        assert session["template_id"] == "research"
        assert session["mode"] == "background"
        assert session["options"]["skip_round2"] is True
        assert client.get(body["poll_url"]).json()["status"] == "queued"
    assert app.store.db_get_session(body["session_id"])["status"] == "cancelled"


@pytest.mark.parametrize("elapsed,tokens", [(None, None), (0, 0), (2.5, 10)])
def test_partial_and_legacy_exports_never_format_nulls(fake_client, elapsed, tokens):
    from tests.conftest import runtime as app
    app.store.db_save_session("legacy-export", "<script>hi</script>", "", [], elapsed, tokens)
    with authorized_client(app.app) as client:
        response = client.get("/api/sessions/legacy-export/export.md")
    assert response.status_code == 200
    markdown = response.text
    assert "legacy_unverified" in markdown
    assert "unavailable" in markdown.lower()
    if elapsed is None:
        assert "Time: unavailable" in markdown
    if tokens is None:
        assert "Tokens: unavailable" in markdown


@pytest.mark.parametrize("force_all,skip_round2,skip_vote,template_id", [
    (False, True, True, None), (False, False, False, None),
    (True, False, False, None), (False, True, True, "research"),
    (False, False, False, "research"),
])
async def test_successful_selected_modes_are_verified(fake_client, parse_sse,
                                                     force_all, skip_round2, skip_vote, template_id):
    from tests.conftest import runtime as app
    overrides = None
    if template_id:
        overrides = {member["id"]: member for member in resolve_members(template_id)}
    chunks = await run("selected-mode", force_all=force_all,
                       skip_round2=skip_round2, skip_vote=skip_vote,
                       member_overrides=overrides, template_id=template_id)
    session = app.store.db_get_session("selected-mode")
    assert session["status"] == "completed"
    assert session["template_id"] == template_id
    assert session["options"]["skip_round2"] == skip_round2
    assert session["metric_status"] == ("not_requested" if skip_round2 else "available")
    assert parse_sse(chunks)[-1]["status"] == "completed"


async def test_notification_observes_persisted_partial_state(fake_client, monkeypatch):
    from tests.conftest import runtime as app
    fake_client.chat.completions.fail_models[COUNCIL_BY_ID["sage"]["model"]] = RuntimeError("private provider fault")
    sent = []

    def fake_send(message):
        session = app.store.db_get_session("notify-partial")
        sent.append((message, session["status"], session["finished_at"]))
        return True

    monkeypatch.setattr(app, "_telegram_send", fake_send)
    await app._run_async_council("notify-partial", "private prompt marker", skip_round2=True, skip_vote=True)
    assert len(sent) == 1
    assert sent[0][1] == "partial" and sent[0][2] is not None
    assert "session partial." in sent[0][0]
    assert "private prompt marker" not in sent[0][0]
    assert "notify-partial" not in sent[0][0]
    assert " done" not in sent[0][0] and "private provider fault" not in sent[0][0]


async def test_terminal_outcome_is_immutable(fake_client):
    from tests.conftest import runtime as app
    app.store.db_begin_session("immutable", "q", status="queued")
    app.store.db_finalize_session("immutable", "cancelled", error_code="cancelled")
    original = app.store.db_get_session("immutable")
    app.store.db_finalize_session("immutable", "completed")
    assert app.store.db_get_session("immutable") == original
    with pytest.raises(ValueError, match="not queued"):
        app.store.db_start_session("immutable")


async def test_checkpoint_survives_restart_and_partial_export(fake_client, parse_sse):
    from tests.conftest import runtime as app
    gen = app.stream_council("q", False, True, True, session_id="checkpoint")
    async for chunk in gen:
        if any(event["type"] == "delta" for event in parse_sse([chunk])):
            break
    before = app.store.db_get_session("checkpoint")
    assert before["status"] == "running"
    assert before["responses"][0]["status"] == "running"
    text = before["responses"][0]["text"]
    assert text.strip()
    # Simulate the post-crash recovery transaction, then close the obsolete
    # generator. Finalization must not recertify a recovered terminal row.
    app.store.recover_interrupted_sessions()
    await gen.aclose()
    session = app.store.db_get_session("checkpoint")
    assert session["status"] == "interrupted"
    assert session["responses"][0]["text"] == text
    with authorized_client(app.app) as client:
        export = client.get("/api/sessions/checkpoint/export.md")
    assert export.status_code == 200
    assert "interrupted" in export.text and text in export.text
    assert "Time: unavailable" in export.text


async def test_length_limited_visible_output_is_partial(fake_client, monkeypatch):
    from tests.conftest import runtime as app
    real_create = fake_client.chat.completions.create

    async def truncated():
        chunk = _Chunk(content="unfinished visible answer")
        chunk.choices[0].finish_reason = "length"
        yield chunk

    async def create(**kwargs):
        return truncated() if kwargs.get("stream") else await real_create(**kwargs)

    monkeypatch.setattr(fake_client.chat.completions, "create", create)
    await run("length-limited")
    session = app.store.db_get_session("length-limited")
    assert session["status"] == "partial"
    assert all(row["status"] == "partial" and row["finish_reason"] == "length"
               and row["error_code"] == "output_truncated" for row in session["responses"])


def test_sqlite_backup_restore_then_migrate_scratch_copy(fake_client, monkeypatch, tmp_path):
    from tests.conftest import runtime as app
    original = sqlite3.connect(tmp_path / "original.db")
    original.execute("PRAGMA journal_mode=WAL")
    original.execute("CREATE TABLE sessions (id TEXT PRIMARY KEY,question TEXT NOT NULL,intent TEXT,route TEXT,created_at REAL NOT NULL,elapsed_total REAL,total_tokens INTEGER,agreement_before REAL,agreement_after REAL,fault_line TEXT)")
    original.execute("INSERT INTO sessions (id,question,created_at,elapsed_total,total_tokens) VALUES ('historical','q',1,4,7)")
    original.commit()
    backup = sqlite3.connect(tmp_path / "backup.db")
    original.backup(backup)  # handles committed WAL content; never shutil.copy
    restored_path = tmp_path / "restored.db"
    restored = sqlite3.connect(restored_path)
    backup.backup(restored)
    restored.close()
    backup.close()
    monkeypatch.setattr(app.store, 'DB_PATH', str(restored_path))
    app.store.db_init()
    historical = app.store.db_get_session("historical")
    assert historical["status"] == "legacy_unverified"
    assert historical["elapsed_total"] == 4 and historical["total_tokens"] == 7
    assert "status" not in {row[1] for row in original.execute("PRAGMA table_info(sessions)")}
    assert original.execute("SELECT elapsed_total,total_tokens FROM sessions").fetchone() == (4, 7)
    original.close()


def test_history_shows_durable_outcome_and_missing_values(fake_client):
    from tests.conftest import runtime as app
    with authorized_client(app.app) as client:
        app.store.db_begin_session("history-record", "<script>q</script>", status="queued")
        response = client.get("/sessions")
    assert response.status_code == 200
    assert "<td>queued</td>" in response.text
    assert "unavailable" in response.text
    assert "?session=history-record" in response.text
    assert "<script>q</script>" not in response.text
    assert "&lt;script&gt;q&lt;/script&gt;" in response.text
