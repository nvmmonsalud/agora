"""Self-hosted browser assets and streaming-safe response policy.

Inline styles remain allowed for existing dynamic layout; inline scripts,
handlers, remote assets, framing, embedding and external connections are denied.
"""
from pathlib import Path

from fastapi import FastAPI, HTTPException
from starlette.responses import FileResponse

STATIC_ROOT = Path(__file__).with_name("static")
# Deliberately explicit: metadata, source maps, directories and arbitrary paths
# are not public even when files are later added to this directory.
PUBLIC_ASSETS = frozenset({
    "agora.js", "records.js", "worksheet.js", "worksheet.css", "agora.css", "pages.css", "marked-18.1.1.js",
    "purify-3.5.1.min.js", "highlight-11.12.0.min.js",
    "highlight-github-dark-11.12.0.min.css",
})
PUBLIC_ASSET_PATHS = frozenset("/static/" + name for name in PUBLIC_ASSETS)
CSP = (
    "default-src 'none'; script-src 'self'; script-src-attr 'none'; "
    "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
    "connect-src 'self'; font-src 'self'; object-src 'none'; "
    "base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
)


class BrowserPolicyMiddleware:
    """Pure ASGI wrapper: headers only, never buffers SSE or downloads."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        async def secured_send(message):
            if message["type"] == "http.response.start":
                headers = [(k, v) for k, v in message.get("headers", [])
                           if k.lower() != b"content-security-policy"]
                headers += [(b"content-security-policy", CSP.encode("ascii"))]
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, secured_send)


def install_browser(app: FastAPI) -> None:
    """Register local assets and policy once during application construction."""
    @app.get("/static/{asset_name}", include_in_schema=False)
    async def browser_asset(asset_name: str):
        if asset_name not in PUBLIC_ASSETS:
            raise HTTPException(404, "asset not found")
        media_type = "text/javascript" if asset_name.endswith(".js") else "text/css"
        return FileResponse(STATIC_ROOT / asset_name, media_type=media_type)

    app.add_middleware(BrowserPolicyMiddleware)
