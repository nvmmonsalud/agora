import asyncio

import pytest

from agora.runner import ProviderLimiter, heartbeat_events, overall_deadline


async def test_stalled_provider_emits_heartbeat_and_disconnect_closes_source():
    limiter = ProviderLimiter()
    closed = asyncio.Event()

    async def source():
        async with limiter.slot():
            try:
                yield "data: started\n\n"
                await asyncio.Event().wait()
            finally:
                closed.set()

    events = heartbeat_events(source(), interval=0.01)
    assert await anext(events) == "data: started\n\n"
    assert await anext(events) == ": heartbeat\n\n"
    assert await anext(events) == ": heartbeat\n\n"
    await events.aclose()
    assert closed.is_set()
    async with limiter.slot(deadline=asyncio.get_running_loop().time() + 0.1):
        pass


async def test_heartbeat_producer_is_bounded_when_consumer_pauses():
    produced = 0
    closed = asyncio.Event()

    async def source():
        nonlocal produced
        try:
            for n in range(100):
                produced += 1
                yield str(n)
        finally:
            closed.set()

    events = heartbeat_events(source(), interval=0.01, max_queue=2)
    assert await anext(events) == "0"
    await asyncio.sleep(0.01)
    assert produced <= 4  # delivered + queue capacity + producer's pending put
    await events.aclose()
    assert closed.is_set()


async def test_partial_stream_error_is_preserved_and_not_restarted():
    attempts = 0

    async def source():
        nonlocal attempts
        attempts += 1
        yield "data: partial\n\n"
        raise RuntimeError("stream dropped")

    events = heartbeat_events(source(), interval=0.01)
    assert await anext(events) == "data: partial\n\n"
    with pytest.raises(RuntimeError, match="stream dropped"):
        await anext(events)
    assert attempts == 1


async def test_foreground_disconnect_does_not_cancel_independent_background():
    finish = asyncio.Event()
    completed = asyncio.Event()

    async def background():
        await finish.wait()
        completed.set()

    task = asyncio.create_task(background())

    async def foreground():
        yield "ready"
        await asyncio.Event().wait()

    events = heartbeat_events(foreground(), interval=0.01)
    assert await anext(events) == "ready"
    await events.aclose()
    assert not task.done()
    finish.set()
    await task
    assert completed.is_set()


async def test_overall_timeout_cancels_work_and_runs_cleanup():
    cleaned = asyncio.Event()
    with pytest.raises(TimeoutError):
        async with overall_deadline(seconds=0.01):
            try:
                await asyncio.Event().wait()
            finally:
                cleaned.set()
    assert cleaned.is_set()
