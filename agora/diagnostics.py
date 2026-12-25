"""Fixed-code diagnostics; never serialize exception text, prompts or settings."""
import logging
import os
import traceback
import uuid

from starlette.responses import JSONResponse

_LOG = logging.getLogger("agora")
_CODES = frozenset({"request_failed", "judge_unavailable", "notification_unavailable", "cleanup_failed"})


_MAX_FRAMES = 6


def _origin(exc: BaseException) -> str:
    """Where an error was raised: its class name and code locations, never its message.

    An exception's text can carry a prompt, a key or a database path, and so can a frame's
    locals or source line. A class name, a file basename, a line number and a function name
    come from code, so they locate the failure without repeating what it was handling.
    """
    frames = traceback.extract_tb(exc.__traceback__)[-_MAX_FRAMES:]
    path = " < ".join(
        f"{os.path.basename(frame.filename)}:{frame.lineno} {frame.name}"
        for frame in reversed(frames)
    )
    return f"{type(exc).__name__} at {path or 'unknown location'}"


def diagnostic(code: str, exc: BaseException | None = None) -> str:
    if code not in _CODES:
        code = "request_failed"
    reference = uuid.uuid4().hex[:12]
    if exc is None:
        _LOG.warning("Agora %s (reference %s)", code, reference)
    else:
        _LOG.warning("Agora %s (reference %s): %s", code, reference, _origin(exc))
    return reference


class SafeErrorsMiddleware:
    """Translate unexpected HTTP errors before server traceback logging.

    Stream consumers still require a persisted terminal event; a truncated body
    is never promoted to success. Cancellation is a BaseException and propagates.
    """
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = completed = False

        async def track(message):
            nonlocal started, completed
            if message["type"] == "http.response.start":
                started = True
            elif message["type"] == "http.response.body" and not message.get("more_body", False):
                completed = True
            await send(message)

        try:
            await self.app(scope, receive, track)
        except Exception as exc:
            reference = diagnostic("request_failed", exc)
            if not started:
                await JSONResponse(
                    {"error": "Request failed", "reference": reference}, status_code=500,
                    headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                             "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY"},
                )(scope, receive, send)
            elif not completed:
                await send({"type": "http.response.body", "body": b"", "more_body": False})
