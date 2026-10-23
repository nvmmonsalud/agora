"""Fixed-code diagnostics; never serialize exception text, prompts or settings."""
import logging
import uuid

from starlette.responses import JSONResponse

_LOG = logging.getLogger("agora")
_CODES = frozenset({"request_failed", "judge_unavailable", "notification_unavailable", "cleanup_failed"})


def diagnostic(code: str) -> str:
    if code not in _CODES:
        code = "request_failed"
    reference = uuid.uuid4().hex[:12]
    _LOG.warning("Agora %s (reference %s)", code, reference)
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
        except Exception:
            reference = diagnostic("request_failed")
            if not started:
                await JSONResponse(
                    {"error": "Request failed", "reference": reference}, status_code=500,
                    headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                             "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY"},
                )(scope, receive, send)
            elif not completed:
                await send({"type": "http.response.body", "body": b"", "more_body": False})
