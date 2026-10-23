from templates import resolve_members
from agora.catalog import COUNCIL_BY_ID
"""Independent backend review acceptance cases, all scratch DB/fake providers."""
import asyncio
import json

import pytest

from agora.outcomes import MemberOutcome, TERMINAL_STATUSES
from tests.test_run_states import run


@pytest.mark.parametrize("terminal", ["cancelled", "failed", "partial", "completed"])
def test_terminal_commit_closes_all_running_members(fake_client, terminal):
    from tests.conftest import runtime as app
    app.store.db_begin_session("atomic-finalize", "q")
    rid = app.store.db_save_member_outcome("atomic-finalize", 1,
        MemberOutcome("sage", "The Sage", "running", "durable prefix"))
    app.store.db_finalize_session("atomic-finalize", terminal)
    session = app.store.db_get_session("atomic-finalize")
    assert session["responses"][0]["status"] != "running"
    assert session["responses"][0]["text"] == "durable prefix"
    if terminal == "completed":
        assert session["status"] == "partial"  # Never certify a stranded child.
    # A late cleanup cannot overwrite the terminal snapshot or add another row.
    before = app.store.db_get_session("atomic-finalize")
    app.store.db_save_member_outcome("atomic-finalize", 1,
        MemberOutcome("sage", "The Sage", "completed", "late answer"), rid)
    app.store.db_save_member_outcome("atomic-finalize", 1,
        MemberOutcome("arbiter", "The Arbiter", "running", "late insert"))
    assert app.store.db_get_session("atomic-finalize") == before


@pytest.mark.parametrize("terminal", sorted(TERMINAL_STATUSES))
def test_startup_repairs_historical_stranded_children(fake_client, terminal):
    from tests.conftest import runtime as app
    app.store.db_begin_session("old-stranded", "q")
    app.store.db_save_member_outcome("old-stranded", 1,
        MemberOutcome("sage", "The Sage", "running", "old prefix"))
    conn = app.store.get_conn()
    conn.execute("UPDATE sessions SET status=? WHERE id='old-stranded'", (terminal,))
    conn.commit()
    conn.close()
    app.store.recover_interrupted_sessions()
    session = app.store.db_get_session("old-stranded")
    assert session["status"] == terminal
    assert session["responses"][0]["status"] != "running"
    assert session["responses"][0]["text"] == "old prefix"
    if terminal == "legacy_unverified":
        assert session["responses"][0]["status"] == "legacy_unverified"
        assert session["responses"][0]["answer_kind"] == "unverified"


async def test_cancel_during_outer_cleanup_still_finalizes(fake_client, monkeypatch):
    from tests.conftest import runtime as app
    entered = asyncio.Event()

    class SuspendedCleanup:
        async def aclose(self):
            entered.set()
            await asyncio.Event().wait()

    async def events(*args):
        outcome = args[-1]
        app.store.db_save_member_outcome(outcome.session_id, 1,
            MemberOutcome("sage", "The Sage", "running", "cleanup prefix"))
        outcome.active_member = SuspendedCleanup()
        yield 'id: 1\ndata: {"type":"session"}\n\n'

    monkeypatch.setattr(app, "_council_events", events)
    task = asyncio.create_task(run("cleanup-cancel"))
    await asyncio.wait_for(entered.wait(), 2)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    session = app.store.db_get_session("cleanup-cancel")
    assert session["status"] == "cancelled"
    assert session["responses"][0]["status"] == "cancelled"
    assert session["responses"][0]["text"] == "cleanup prefix"


@pytest.mark.parametrize("template,budget,expected", [
    (None, 1, "failed"), (None, 8, "partial"), ("research", 1, "partial"),
])
async def test_full_budget_skip_run_is_not_success(fake_client, parse_sse,
                                                  template, budget, expected):
    from tests.conftest import runtime as app
    overrides = {m["id"]: m for m in resolve_members(template)} if template else None
    chunks = await run("budget-review", max_session_tokens=budget,
                       template_id=template, member_overrides=overrides)
    session = app.store.db_get_session("budget-review")
    assert session["status"] == parse_sse(chunks)[-1]["status"] == expected
    assert any(r["status"] == "skipped" for r in session["responses"])
    assert not any(r["status"] == "running" for r in session["responses"])
    assert all(not r["text"] and r["answer_kind"] == "no_visible_answer"
               for r in session["responses"] if r["status"] == "skipped")
    assert bool(any(r["text"].strip() for r in session["responses"])) == (expected == "partial")


@pytest.mark.parametrize("force_all", [False, True])
async def test_classifier_fallback_is_explicitly_partial(fake_client, force_all):
    from tests.conftest import runtime as app
    fake_client.chat.completions.fail_models[COUNCIL_BY_ID["herald"]["model"]] = RuntimeError("private classifier fault")
    await run("classifier-fallback", force_all=force_all)
    session = app.store.db_get_session("classifier-fallback")
    assert all(r["status"] == "completed" for r in session["responses"])
    assert session["status"] == "partial" and session["error_code"] == "classifier_unavailable"
    assert "private classifier fault" not in json.dumps(session)
    assert session["metric_status"] == "not_requested"


async def test_requested_vote_skip_never_calls_or_fails_voting(fake_client, monkeypatch, parse_sse):
    from tests.conftest import runtime as app
    original = fake_client.chat.completions.create

    async def create(**kwargs):
        if "ranking" in json.dumps(kwargs.get("messages")).lower():
            raise AssertionError("skip_vote must never call a voter")
        return await original(**kwargs)

    monkeypatch.setattr(fake_client.chat.completions, "create", create)
    events = parse_sse(await run("requested-skip", skip_vote=True, skip_round2=False))
    assert app.store.db_get_session("requested-skip")["status"] == "completed"
    assert not any(e["type"].startswith("vote") or e["type"] == "voting_start" for e in events)


async def test_background_admits_once_with_full_options(fake_client, monkeypatch):
    from tests.conftest import runtime as app
    original = app.store.db_begin_session
    admissions = []

    def admit(*args, **kwargs):
        admissions.append(kwargs)
        return original(*args, **kwargs)

    monkeypatch.setattr(app.store, 'db_begin_session', admit)
    await app._run_async_council("single-admission", "q", skip_round2=True,
                                 skip_vote=True, max_session_tokens=123)
    session = app.store.db_get_session("single-admission")
    assert len(admissions) == 1
    assert session["options"]["max_session_tokens"] == 123
    assert session["options"]["image_present"] is False


async def test_round2_budget_skips_preserve_the_round(fake_client, parse_sse):
    from tests.conftest import runtime as app
    events = parse_sse(await run("budget-r2", max_session_tokens=22,
                                skip_round2=False, skip_vote=True))
    session = app.store.db_get_session("budget-r2")
    assert session["status"] == "partial"
    skipped = [e for e in events if e["type"] == "skip" and e.get("phase") != "vote"]
    assert skipped and all(e.get("round") == 2 for e in skipped)
    assert all(r["status"] == "skipped" for r in session["responses"] if r["round"] == 2)


async def test_unchanged_sse_chunks_do_not_checkpoint_run(fake_client, monkeypatch):
    from tests.conftest import runtime as app
    fake_client.chat.completions.stream_text = " ".join(["word"] * 200)
    original = app.store.db_checkpoint_run
    writes = []

    def checkpoint(outcome):
        writes.append((outcome.intent, tuple(outcome.route), outcome.total_tokens, outcome.metric_status))
        return original(outcome)

    monkeypatch.setattr(app.store, 'db_checkpoint_run', checkpoint)
    await run("checkpoint-granularity")
    session = app.store.db_get_session("checkpoint-granularity")
    assert session["status"] == "completed"
    assert len(writes) <= len(session["responses"]) + 3
    assert len(writes) == len(set(writes))
    assert all(r["text"].count("word") == 200 for r in session["responses"])
