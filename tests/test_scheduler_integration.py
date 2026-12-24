from starlette.responses import StreamingResponse
"""HTTP admission and persisted outcomes exercise the real scheduler seams."""
import asyncio

import pytest

from tests.conftest import _Chunk, authorized_client


@pytest.mark.parametrize("path,payload", [
    ("/api/council", {"question": "q"}),
    ("/api/council/from-template", {"question": "q", "template": "research"}),
    ("/api/council/async", {"question": "q"}),
])
def test_all_launch_routes_reject_full_queue_before_side_effects(fake_client, monkeypatch, path, payload):
    from tests.conftest import runtime as app
    from agora.runner import SessionScheduler

    scheduler = SessionScheduler(max_active=1, max_queued=0)
    occupied = scheduler.reserve("occupied")
    monkeypatch.setattr(app, "SCHEDULER", scheduler)
    try:
        with authorized_client(app.app) as client:
            response = client.post(path, json=payload)
        assert response.status_code == 429
        assert response.json()["error_code"] == "queue_full"
        assert response.headers["retry-after"]
        assert app.store.db_list_sessions() == []
        assert fake_client.chat.completions.calls == []
    finally:
        occupied.release()


async def test_overall_deadline_preserves_prefix_and_releases_admission(fake_client, monkeypatch, parse_sse):
    from tests.conftest import runtime as app
    from agora.runner import SessionScheduler

    scheduler = SessionScheduler(max_active=1, max_queued=0)
    monkeypatch.setattr(app, "SCHEDULER", scheduler)
    # The first chunk must be saved before this expires. Reaching it takes a median of about
    # 25 ms on a fast machine, so 0.05 s left a hosted runner almost no headroom and the run
    # ended "failed" with nothing saved. The stream then stalls forever, so a wider budget
    # costs only its own length.
    monkeypatch.setattr(app, "SESSION_TIMEOUT", 0.5)
    monkeypatch.setattr(app, "CALL_TIMEOUT", 5)
    original = fake_client.chat.completions.create
    closed = []

    async def stalled():
        try:
            yield _Chunk(content="saved prefix")
            await asyncio.Event().wait()
        finally:
            closed.append(True)

    async def create(**kwargs):
        return stalled() if kwargs.get("stream") else await original(**kwargs)

    monkeypatch.setattr(fake_client.chat.completions, "create", create)
    chunks = [chunk async for chunk in app.stream_council(
        "q", False, True, True, session_id="deadline-prefix")]
    session = app.store.db_get_session("deadline-prefix")
    assert session["status"] == "partial"
    assert session["error_code"] == "deadline_exceeded"
    assert session["responses"][0]["text"] == "saved prefix"
    assert parse_sse(chunks)[-1]["error_code"] == "deadline_exceeded"
    assert closed
    scheduler.reserve("next").release()


async def test_queued_run_deadline_never_calls_provider(fake_client, monkeypatch, parse_sse):
    from tests.conftest import runtime as app
    from agora.runner import SessionScheduler

    scheduler = SessionScheduler(max_active=1, max_queued=1)
    occupied = scheduler.reserve("occupied")
    monkeypatch.setattr(app, "SCHEDULER", scheduler)
    monkeypatch.setattr(app, "SESSION_TIMEOUT", 0.02)
    try:
        chunks = [chunk async for chunk in app.stream_council(
            "q", False, True, True, session_id="queue-deadline")]
        assert app.store.db_get_session("queue-deadline")["status"] == "failed"
        assert parse_sse(chunks)[-1]["error_code"] == "deadline_exceeded"
        assert fake_client.chat.completions.calls == []
        scheduler.reserve("replacement").release()
    finally:
        occupied.release()


async def test_two_real_runs_share_provider_permit_through_stream_close(fake_client, monkeypatch):
    from tests.conftest import runtime as app
    from agora.runner import ProviderLimiter, SessionScheduler

    monkeypatch.setattr(app, "SCHEDULER", SessionScheduler(max_active=2, max_queued=1))
    limiter = ProviderLimiter()
    monkeypatch.setattr(app, "PROVIDER_PERMIT_FACTORY", limiter.slot)
    original = fake_client.chat.completions.create
    entered, finish = asyncio.Event(), asyncio.Event()
    active = maximum = 0
    first = True

    async def create(**kwargs):
        nonlocal active, maximum, first
        active += 1
        maximum = max(maximum, active)
        response = await original(**kwargs)
        if not kwargs.get("stream"):
            active -= 1
            return response
        hold = first
        first = False

        async def stream():
            nonlocal active
            try:
                if hold:
                    entered.set()
                    await finish.wait()
                async for chunk in response:
                    yield chunk
            finally:
                await response.aclose()
                active -= 1
        return stream()

    monkeypatch.setattr(fake_client.chat.completions, "create", create)

    async def consume(sid):
        return [c async for c in app.stream_council("q", False, True, True, session_id=sid)]

    one = asyncio.create_task(consume("mixed-one"))
    await asyncio.wait_for(entered.wait(), 1)
    two = asyncio.create_task(consume("mixed-two"))
    try:
        await asyncio.sleep(0.02)
        assert maximum == active == 1
    finally:
        finish.set()
        await asyncio.gather(one, two)
    assert maximum == 1 and active == 0
    assert all(app.store.db_get_session(sid)["status"] == "completed" for sid in ("mixed-one", "mixed-two"))


async def test_background_cancelled_before_start_releases_reservation(fake_client, monkeypatch):
    from tests.conftest import runtime as app
    from agora.runner import SessionScheduler

    scheduler = SessionScheduler(max_active=1, max_queued=0)
    monkeypatch.setattr(app, "SCHEDULER", scheduler)
    ticket = app._reserve_session("never-started")
    app.store.db_begin_session("never-started", "q", status="queued")
    job = asyncio.create_task(app._run_async_council("never-started", "q", _admission=ticket))
    app.ASYNC_TASKS["never-started"] = {"task": job, "admission": ticket}
    job.add_done_callback(lambda task: app._background_finished("never-started", task))
    job.cancel()
    with pytest.raises(asyncio.CancelledError):
        await job
    await asyncio.sleep(0)
    assert "never-started" not in app.ASYNC_TASKS
    assert app.store.db_get_session("never-started")["status"] == "cancelled"
    scheduler.reserve("replacement").release()


def test_background_setup_failure_releases_admission(fake_client, monkeypatch):
    from tests.conftest import runtime as app
    from agora.runner import SessionScheduler

    scheduler = SessionScheduler(max_active=1, max_queued=0)
    monkeypatch.setattr(app, "SCHEDULER", scheduler)
    def fail(*args, **kwargs):
        raise RuntimeError("scratch database unavailable")
    monkeypatch.setattr(app.store, 'db_begin_session', fail)
    with authorized_client(app.app) as client:
        response = client.post("/api/council/async", json={"question": "q"})
        assert response.status_code == 500
        assert response.json()["error"] == "Request failed"
        assert "scratch database unavailable" not in response.text
    scheduler.reserve("replacement").release()


async def test_response_disconnected_before_body_start_releases_admission(fake_client, monkeypatch):
    from tests.conftest import runtime as app
    from agora.runner import SessionScheduler

    scheduler = SessionScheduler(max_active=1, max_queued=0)
    monkeypatch.setattr(app, "SCHEDULER", scheduler)
    response = app.foreground_response("q", False, True, True)
    async def cancelled_response(*args):
        raise asyncio.CancelledError()
    monkeypatch.setattr(StreamingResponse, "__call__", cancelled_response)
    with pytest.raises(asyncio.CancelledError):
        await response({}, None, None)
    scheduler.reserve("replacement").release()
    assert fake_client.chat.completions.calls == []


async def test_slow_connected_reader_cannot_hold_provider_past_deadline(fake_client, monkeypatch, parse_sse):
    from tests.conftest import runtime as app
    from agora.runner import ProviderLimiter, SessionScheduler

    scheduler, limiter = SessionScheduler(max_active=1, max_queued=0), ProviderLimiter()
    monkeypatch.setattr(app, "SCHEDULER", scheduler)
    monkeypatch.setattr(app, "PROVIDER_PERMIT_FACTORY", limiter.slot)
    monkeypatch.setattr(app, "SESSION_TIMEOUT", .05)
    monkeypatch.setattr(app, "HEARTBEAT_INTERVAL", .005)
    original = fake_client.chat.completions.create
    closed = []

    async def stream():
        try:
            for _ in range(100):
                yield _Chunk(content="prefix ")
            await asyncio.Event().wait()
        finally:
            closed.append(True)

    async def create(**kwargs):
        return stream() if kwargs.get("stream") else await original(**kwargs)

    monkeypatch.setattr(fake_client.chat.completions, "create", create)
    response = app.foreground_response("q", False, True, True)
    events = response.body_iterator
    sid = response.admission.session_id
    try:
        async for event in events:
            if any(e["type"] == "delta" for e in parse_sse([event])):
                break
        # Remain connected but stop reading: the bounded transport queue fills.
        await asyncio.sleep(.12)
        session = app.store.db_get_session(sid)
        assert session["status"] == "partial"
        assert session["error_code"] == "deadline_exceeded"
        assert closed
        async with limiter.slot(deadline=asyncio.get_running_loop().time() + .1):
            pass
        scheduler.reserve("replacement").release()
        terminal = [e async for e in events]
        assert parse_sse(terminal)[-1]["error_code"] == "deadline_exceeded"
    finally:
        await events.aclose()
    assert not [task for task in asyncio.all_tasks() if task.get_name() == "agora-sse-producer" and not task.done()]
