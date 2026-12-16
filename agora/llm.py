"""One provider policy for all phases; usage is captured before interpretation.

Budgets are soft thresholds over recorded spend, not a maximum provider bill.
Absent provider usage is an output-only estimate or explicitly unknown.
"""

from agora.provenance import request_snapshot
from agora.sources import attach_context
import asyncio
import random
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass

import anyio


PREFLIGHT_MESSAGES = {
    "free_model_outside_roster": "Model is outside the free walkthrough roster",
    "free_catalog_authentication": "Provider refused access to its model catalog",
    "free_catalog_rate_limited": "Provider rate limited its model catalog",
    "free_catalog_unavailable": "Provider model catalog is unavailable",
    "free_model_unlisted": "Exact model is absent from the provider catalog",
    "free_pricing_unverified": "Zero pricing could not be verified",
    "free_model_nonzero_price": "Provider catalog lists a nonzero price",
    "preflight_deadline": "Pre-inference verification timed out",
    "preflight_unavailable": "Pre-inference verification failed",
}


class PreflightRefusal(ValueError):
    """A safe refusal of the pending attempt before calling inference."""

    def __init__(self, code):
        self.code = code
        super().__init__(PREFLIGHT_MESSAGES[code])


class BudgetExceeded(Exception):
    """No new provider attempt may start after the recorded soft threshold."""


@asynccontextmanager
async def no_permit():
    yield


# No single completion is within orders of magnitude of this. A larger report is a provider
# fault, and SQLite integers are 64-bit: an unbounded value failed the session's final write
# and, summed with another, broke every usage aggregate from then on.
MAX_REPORTED_TOKENS = 1_000_000_000


def usage_counts(response):
    """Provider-reported counts, or None for anything that is not a plausible count.

    None is recorded as unknown usage, which is what an implausible number is.
    """
    usage = getattr(response, "usage", None)
    values = {}
    for name in ("prompt_tokens", "completion_tokens", "total_tokens"):
        value = getattr(usage, name, None)
        values[name] = (
            value
            if isinstance(value, int) and not isinstance(value, bool)
            and 0 <= value <= MAX_REPORTED_TOKENS
            else None
        )
    return values


@dataclass
class CallResult:
    response: object = None
    total_tokens: int | None = None
    usage_source: str = "unknown"


class CallGateway:
    def __init__(
        self,
        client,
        record,
        *,
        permit_factory=no_permit,
        attempts=4,
        base_delay=2.0,
        retryable=(429, 500, 502, 503, 504),
        timeout=120.0,
        cleanup_timeout=1.0,
        budget_check=lambda: False,
        source_context="",
        answer_instruction="",
        request_policy=None,
        provider=None,
        record_refusal=lambda _code: None,
    ):
        self.client, self.record = client, record
        self.permit_factory = permit_factory
        self.attempts, self.base_delay = attempts, base_delay
        self.retryable, self.timeout = retryable, timeout
        self.budget_check = budget_check
        self.cleanup_timeout = cleanup_timeout
        self.source_context = source_context
        self.answer_instruction = answer_instruction
        self.request_policy = request_policy
        self.provider = provider
        self.record_refusal = record_refusal

    async def _await(self, awaitable, deadline):
        # Timeout scopes never span a yield into a consumer task.
        async with asyncio.timeout_at(deadline):
            return await awaitable

    @asynccontextmanager
    async def _slot(self, deadline):
        permit = self.permit_factory()
        await self._await(permit.__aenter__(), deadline)
        try:
            yield
        finally:
            await permit.__aexit__(None, None, None)

    async def events(self, result, **kwargs):
        """Yield raw chunks/retry notices; close and account even on cancellation.

        A retry is allowed only before stream acquisition. A broken stream is
        preserved, never transparently restarted. Every submitted attempt has
        one ledger row; budget/permit refusals have none.
        """
        deadline = asyncio.get_running_loop().time() + self.timeout
        for attempt in range(1, self.attempts + 1):
            stream = None
            counts = dict(prompt_tokens=None, completion_tokens=None, total_tokens=None)
            pieces = []
            started = None
            outcome = "failed"
            acquired = False
            try:
                async with self._slot(deadline):
                    if self.budget_check():
                        raise BudgetExceeded()
                    submitted_kwargs = attach_context(
                        kwargs, self.source_context, self.answer_instruction
                    )
                    client = self.client()
                    if self.request_policy is not None:
                        try:
                            submitted_kwargs = await self._await(
                                self.request_policy(client, self.provider, submitted_kwargs),
                                deadline,
                            )
                        except PreflightRefusal as exc:
                            self.record_refusal(exc.code)
                            raise
                        except TimeoutError:
                            code = "preflight_deadline"
                            self.record_refusal(code)
                            raise PreflightRefusal(code) from None
                        except Exception:
                            code = "preflight_unavailable"
                            self.record_refusal(code)
                            raise PreflightRefusal(code) from None
                    request_json, request_sha256 = request_snapshot(submitted_kwargs)
                    started = time.time()
                    try:
                        response = await self._await(
                            client.chat.completions.create(**submitted_kwargs),
                            deadline,
                        )
                        acquired = True
                        if kwargs.get("stream"):
                            stream = response
                            iterator = stream.__aiter__()
                            while True:
                                try:
                                    chunk = await self._await(anext(iterator), deadline)
                                except StopAsyncIteration:
                                    break
                                reported = usage_counts(chunk)
                                if reported["total_tokens"] is not None:
                                    counts = reported
                                for choice in getattr(chunk, "choices", ()):
                                    delta = getattr(choice, "delta", None)
                                    for attr in ("content", "reasoning"):
                                        value = getattr(delta, attr, None)
                                        if isinstance(value, str):
                                            pieces.append(value)
                                yield {"chunk": chunk}
                        else:
                            result.response = response
                            counts = usage_counts(response)
                            for choice in getattr(response, "choices", ()):
                                message = getattr(choice, "message", None)
                                for attr in ("content", "reasoning"):
                                    value = getattr(message, attr, None)
                                    if isinstance(value, str):
                                        pieces.append(value)
                        outcome = "completed"
                    except TimeoutError:
                        outcome = "timed_out"
                        raise
                    except (asyncio.CancelledError, GeneratorExit):
                        outcome = "cancelled"
                        raise
                    finally:
                        if stream is not None:
                            close = getattr(stream, "close", None) or getattr(
                                stream, "aclose", None
                            )
                            if close:
                                # Starlette disconnects cancel an AnyIO scope at
                                # every await. Shield the bounded close so usage
                                # reaches the ledger before session finalization.
                                with anyio.CancelScope(shield=True):
                                    try:
                                        await self._await(
                                            close(),
                                            asyncio.get_running_loop().time()
                                            + self.cleanup_timeout,
                                        )
                                    except Exception:
                                        pass
            except (asyncio.CancelledError, GeneratorExit):
                raise
            except Exception as exc:
                code = getattr(exc, "status_code", None)
                if acquired or code not in self.retryable or attempt == self.attempts:
                    raise
                delay = self.base_delay * (2 ** (attempt - 1))
                headers = getattr(getattr(exc, "response", None), "headers", {}) or {}
                try:
                    delay = max(delay, float(headers.get("retry-after", 0)))
                except (TypeError, ValueError):
                    pass
                # Deadline bounds both server-requested delays and jitter.
                delay += random.uniform(0, self.base_delay / 4)
                retry = {
                    "type": "waiting",
                    "attempt": attempt,
                    "retry_in": delay,
                    "reason": "rate_limited" if code == 429 else "transient",
                }
            else:
                return
            finally:
                if started is not None:
                    total = counts["total_tokens"]
                    source = "provider" if total is not None else "unknown"
                    output = "".join(pieces)
                    if total is None and output.strip():
                        total, source = max(1, len(output) // 4), "estimated"
                    result.total_tokens, result.usage_source = total, source
                    self.record(
                        dict(
                            attempt=attempt,
                            outcome=outcome,
                            request_json=request_json,
                            request_sha256=request_sha256,
                            started_at=started,
                            finished_at=time.time(),
                            **{**counts, "total_tokens": total},
                            usage_source=source,
                        )
                    )
            yield retry
            await self._await(asyncio.sleep(delay), deadline)

    async def complete(self, **kwargs):
        result = CallResult()
        async for _ in self.events(result, **kwargs):
            pass
        return result
