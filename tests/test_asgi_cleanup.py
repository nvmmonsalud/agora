"""Real StreamingResponse cancellation must drain provider accounting first."""
import asyncio

import pytest

from tests.conftest import _Chunk
from agora.runner import ProviderLimiter, SessionScheduler


@pytest.mark.parametrize("cleanup_delay", [0, .005])
async def test_asgi23_disconnect_waits_for_usage_and_provider_cleanup(fake_client, monkeypatch, cleanup_delay):
    from tests.conftest import runtime as app

    limiter = ProviderLimiter()
    monkeypatch.setattr(app, "SCHEDULER", SessionScheduler(1, 0))
    monkeypatch.setattr(app, "PROVIDER_PERMIT_FACTORY", limiter.slot)
    original = fake_client.chat.completions.create
    closed = asyncio.Event()
    disconnected = asyncio.Event()

    async def stream():
        try:
            yield _Chunk(content="prefix")
            await asyncio.Event().wait()
        finally:
            await asyncio.sleep(cleanup_delay)
            closed.set()

    async def create(**kwargs):
        if kwargs.get("stream"):
            return stream()
        return await original(**kwargs)

    fake_client.chat.completions.create = create

    async def send(message):
        if b"prefix" in message.get("body", b""):
            disconnected.set()

    async def receive():
        await disconnected.wait()
        return {"type": "http.disconnect"}

    response = app.foreground_response("q", False, True, True)
    await asyncio.wait_for(response({"type": "http", "asgi": {"spec_version": "2.3"}}, receive, send), 1)
    session = app.store.db_get_session(app.store.db_list_sessions()[0]["id"])
    assert closed.is_set()
    assert session["status"] == "cancelled"
    assert session["total_tokens"] == session["usage"]["total_tokens"] == 8
    assert session["usage"]["calls"] == 2
    assert not limiter.scheduler._active and not limiter.scheduler._waiting
    assert not app.SCHEDULER._active and not app.SCHEDULER._waiting
    snapshot = session["usage"]
    await asyncio.sleep(.02)
    assert app.store.db_get_session(session["id"])["usage"] == snapshot
    assert not [task for task in asyncio.all_tasks() if task is not asyncio.current_task() and task.get_name() == "agora-sse-producer"]
