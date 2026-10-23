"""Scheduling invariants with controlled local workers; no provider calls."""
import asyncio

import pytest

from agora.runner import ProviderLimiter, QueueFull, SessionScheduler


def test_admission_is_bounded_before_worker_starts():
    scheduler = SessionScheduler(max_active=1, max_queued=2)
    foreground = scheduler.reserve("foreground")
    background = scheduler.reserve("background")
    template = scheduler.reserve("template")
    assert [t.position for t in (foreground, background, template)] == [0, 1, 2]
    with pytest.raises(QueueFull):
        scheduler.reserve("overflow")
    background.release()
    assert template.position == 1
    foreground.release()
    assert template.position == 0
    template.release()
    template.release()
    scheduler.reserve("replacement").release()


async def test_mixed_workers_share_provider_limit_and_fifo_admission():
    scheduler = SessionScheduler(max_active=2, max_queued=2)
    provider = ProviderLimiter(limit=1)
    tickets = [scheduler.reserve(kind) for kind in ("foreground", "background", "template")]
    first_started = asyncio.Event()
    finish_first = asyncio.Event()
    calls = []
    active = 0
    maximum = 0

    async def worker(ticket):
        nonlocal active, maximum
        async with ticket:
            async with provider.slot():
                active += 1
                maximum = max(maximum, active)
                calls.append(ticket.session_id)
                if ticket.session_id == "foreground":
                    first_started.set()
                    await finish_first.wait()
                await asyncio.sleep(0)
                active -= 1

    tasks = [asyncio.create_task(worker(ticket)) for ticket in tickets]
    await first_started.wait()
    assert calls == ["foreground"]
    assert tickets[2].position == 1
    finish_first.set()
    await asyncio.gather(*tasks)
    assert maximum == 1
    assert calls == ["foreground", "background", "template"]


async def test_cancel_queued_session_advances_next_without_leaking_capacity():
    scheduler = SessionScheduler(max_active=1, max_queued=2)
    active = scheduler.reserve("active")
    cancelled = scheduler.reserve("cancelled")
    following = scheduler.reserve("following")
    task = asyncio.create_task(cancelled.wait())
    await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert following.position == 1
    active.release()
    async with following:
        pass
    scheduler.reserve("new").release()


async def test_provider_timeout_waiting_and_running_releases_permits():
    limiter = ProviderLimiter()
    async with limiter.slot():
        with pytest.raises(TimeoutError):
            async with limiter.slot(deadline=asyncio.get_running_loop().time() + 0.01):
                pytest.fail("Queued provider call must not start")
    with pytest.raises(TimeoutError):
        async with limiter.slot(deadline=asyncio.get_running_loop().time() + 0.01):
            await asyncio.Event().wait()
    async with limiter.slot():
        pass


def test_scheduler_and_provider_can_be_reused_across_event_loops():
    scheduler = SessionScheduler()
    provider = ProviderLimiter()

    async def exercise():
        first, second = scheduler.reserve("first"), scheduler.reserve("second")
        waiter = asyncio.create_task(second.wait())
        await asyncio.sleep(0)
        first.release()
        await waiter
        second.release()
        async with provider.slot():
            pass

    asyncio.run(exercise())
    asyncio.run(exercise())
