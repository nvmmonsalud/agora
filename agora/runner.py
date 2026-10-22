"""Bounded local scheduling and transport helpers, without provider or DB policy.

Reservations are synchronous so routes can reject saturation before returning a
stream or scheduling background work. Locks protect only bookkeeping; no lock
is held across application work. Futures belong to their waiting event loop,
so the scheduler may be reused by successive TestClients or asyncio.run calls.
"""
import asyncio
import anyio
from collections import deque
from contextlib import asynccontextmanager
import threading
from typing import AsyncIterator


class QueueFull(Exception):
    """There is no room for another active or waiting session."""


def _resolve(future):
    if not future.done():
        future.set_result(None)


class Admission:
    def __init__(self, scheduler, session_id):
        self.scheduler = scheduler
        self.session_id = session_id
        self._active = False
        self._released = False
        self._waiters = []

    @property
    def queue_position(self):
        """One-based waiting position; zero means admitted or released."""
        with self.scheduler._lock:
            if self._active or self._released:
                return 0
            return list(self.scheduler._waiting).index(self) + 1

    @property
    def position(self):
        return self.queue_position

    async def wait(self):
        loop = asyncio.get_running_loop()
        with self.scheduler._lock:
            if self._released:
                raise RuntimeError("Admission already released")
            if self._active:
                return self
            future = loop.create_future()
            self._waiters.append((loop, future))
        try:
            await future
            if self._released:
                raise RuntimeError("Admission released while waiting")
            return self
        except BaseException:
            self.release()
            raise

    def release(self):
        self.scheduler._release(self)

    async def __aenter__(self):
        return await self.wait()

    async def __aexit__(self, *exc):
        self.release()


class SessionScheduler:
    def __init__(self, max_active=1, max_queued=4):
        if max_active < 1 or (max_queued is not None and max_queued < 0):
            raise ValueError("Invalid scheduler capacity")
        self.max_active = max_active
        self.max_queued = max_queued
        self._lock = threading.Lock()
        self._active = set()
        self._waiting = deque()

    def reserve(self, session_id):
        with self._lock:
            admission = Admission(self, session_id)
            if len(self._active) < self.max_active:
                admission._active = True
                self._active.add(admission)
            elif self.max_queued is None or len(self._waiting) < self.max_queued:
                self._waiting.append(admission)
            else:
                raise QueueFull("Session queue is full; try again after a run finishes")
            return admission

    def _wake(self, admission):
        for loop, future in admission._waiters:
            if not loop.is_closed():
                try:
                    loop.call_soon_threadsafe(_resolve, future)
                except RuntimeError:
                    # A TestClient loop can finish between the check and wake.
                    if not loop.is_closed():
                        raise
        admission._waiters.clear()

    def _release(self, admission):
        with self._lock:
            if admission._released:
                return
            admission._released = True
            if admission._active:
                self._active.remove(admission)
                admission._active = False
            else:
                self._waiting.remove(admission)
            self._wake(admission)
            while self._waiting and len(self._active) < self.max_active:
                next_admission = self._waiting.popleft()
                next_admission._active = True
                self._active.add(next_admission)
                self._wake(next_admission)


class ProviderLimiter:
    """A permit covers create, consumption and close of a provider stream.

    Acquire once at the gateway; nested acquisitions are deliberately unsupported.
    Session scheduling uses a separate capacity and never holds this permit.
    """
    def __init__(self, limit=1):
        self.scheduler = SessionScheduler(max_active=limit, max_queued=None)

    @asynccontextmanager
    async def slot(self, deadline=None):
        admission = self.scheduler.reserve("provider")
        try:
            async with asyncio.timeout_at(deadline):
                await admission.wait()
                yield
        finally:
            admission.release()


PROVIDER_LIMITER = ProviderLimiter()


def provider_slot(deadline=None):
    return PROVIDER_LIMITER.slot(deadline=deadline)


@asynccontextmanager
async def overall_deadline(seconds=None):
    """Bound an entire run, including its queue and provider waiting time."""
    async with asyncio.timeout(seconds):
        yield


async def heartbeat_events(source: AsyncIterator[str], interval=10.0,
                           max_queue=8, heartbeat=": heartbeat\n\n",
                           deadline=None, terminal_on_timeout=None):
    """Yield periodic SSE comments even when a model has stopped sending data.

    The bounded producer applies backpressure. Closing a foreground subscriber
    cancels and awaits its producer, closing the source before returning. For
    background runs, persist independently and do not wrap that worker here.
    This is a transport adapter, not event replay or Last-Event-ID support.
    """
    if interval <= 0 or max_queue < 1:
        raise ValueError("Heartbeat interval and queue capacity must be positive")
    queue = asyncio.Queue(maxsize=max_queue)

    async def produce():
        timed_out, error = False, None
        try:
            # This coroutine owns the deadline, including backpressure waits.
            # No timeout context crosses a yield into the HTTP consumer.
            async with asyncio.timeout_at(deadline):
                async for event in source:
                    await queue.put(("event", event))
        except asyncio.CancelledError:
            raise
        except TimeoutError:
            timed_out = True
        except Exception as exc:
            error = exc
        finally:
            close = getattr(source, "aclose", None)
            if close is not None:
                with anyio.CancelScope(shield=True):
                    await close()
        # Resource cleanup and terminal persistence happen before waiting for
        # the subscriber again; a paused reader cannot retain provider permits.
        if timed_out:
            if terminal_on_timeout is not None:
                await queue.put(("event", terminal_on_timeout()))
            else:
                await queue.put(("error", TimeoutError("Stream deadline exceeded")))
        elif error is not None:
            await queue.put(("error", error))
        await queue.put(("done", None))

    producer = asyncio.create_task(produce(), name="agora-sse-producer")
    try:
        while True:
            try:
                kind, value = await asyncio.wait_for(queue.get(), timeout=interval)
            except TimeoutError:
                yield heartbeat
                continue
            if kind == "done":
                return
            if kind == "error":
                raise value
            yield value
    finally:
        producer.cancel()
        with anyio.CancelScope(shield=True):
            await asyncio.gather(producer, return_exceptions=True)
