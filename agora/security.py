"""Local-only request boundary. Not multi-user authentication or a hosting mode.

A browser can bootstrap only with a non-simple request to an exact loopback
Host, with same-origin metadata (when present). No CORS is enabled. The random
per-process capability protects writes; an HttpOnly strict cookie permits
read-only navigation/exports. Local processes are intentionally trusted.
"""
import base64
import binascii
import io
import json
import secrets
import warnings
from http.cookies import CookieError, SimpleCookie
from typing import TypeVar

from fastapi import FastAPI, HTTPException, Request
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator
from starlette.responses import JSONResponse
from templates import TEMPLATES
from agora.browser import PUBLIC_ASSET_PATHS
from agora.voting import MAX_REASON_CHARS, MAX_MEMBER_ID_CHARS
from agora.sources import SourceInput, prepare_sources, MAX_SOURCES

MAX_BODY_BYTES = 7_100_000
MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_IMAGE_PIXELS = 16_000_000
MAX_IMAGE_DIMENSION = 8192
MAX_QUESTION_CHARS = 10_000
MAX_SESSION_TOKENS = 1_000_000
IMAGE_FORMATS = {"image/png": "PNG", "image/jpeg": "JPEG", "image/webp": "WEBP"}
COOKIE_NAME = "agora_local_read"
PUBLIC_PATHS = {"/", "/health", "/api/templates", "/api/local-capability"} | PUBLIC_ASSET_PATHS


def validate_image(data_url: str) -> tuple[str, int]:
    """Strict decoding and full single-frame verification, shared by all routes.

    Size and header dimensions are checked before pixel allocation. Only a
    canonical base64 encoding of a decoded PNG/JPEG/WebP is returned. Animated
    images and trailing polyglot content are deliberately not forwarded.
    """
    if "," not in data_url or not data_url.startswith("data:"):
        raise ValueError("image must be a base64 data URL")
    metadata, encoded = data_url.split(",", 1)
    if not metadata.endswith(";base64"):
        raise ValueError("image must use base64 encoding")
    mime = metadata[5:-7]
    if mime not in IMAGE_FORMATS:
        raise HTTPException(415, "supported images: PNG, JPEG, WebP")
    if len(encoded) > 4 * ((MAX_IMAGE_BYTES + 2) // 3):
        raise HTTPException(413, "image exceeds decoded byte limit")
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ValueError("invalid image base64") from exc
    if not raw:
        raise ValueError("empty image")
    if len(raw) > MAX_IMAGE_BYTES:
        raise HTTPException(413, "image exceeds decoded byte limit")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw)) as image:
                width, height = image.size
                if (width < 1 or height < 1 or width > MAX_IMAGE_DIMENSION
                        or height > MAX_IMAGE_DIMENSION or width * height > MAX_IMAGE_PIXELS):
                    raise HTTPException(413, "image exceeds dimension/pixel limit")
                if image.format != IMAGE_FORMATS[mime]:
                    raise ValueError("image MIME does not match decoded format")
                if getattr(image, "n_frames", 1) != 1:
                    raise ValueError("animated images are not supported")
                image.verify()
            # verify() checks structure; load() checks the compressed pixel data.
            with Image.open(io.BytesIO(raw)) as image:
                image.load()
                # Re-encode pixels: discard EXIF, appended bytes and other
                # untrusted metadata rather than handing them to the provider.
                clean = ImageOps.exif_transpose(image).convert("RGB" if mime == "image/jpeg" else "RGBA")
                output = io.BytesIO()
                clean.save(output, format=IMAGE_FORMATS[mime])
                normalized = output.getvalue()
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise HTTPException(413, "image exceeds safe decompression limit") from exc
    except (UnidentifiedImageError, OSError, SyntaxError) as exc:
        raise ValueError("image is corrupt or unsupported") from exc
    if len(normalized) > MAX_IMAGE_BYTES:
        raise HTTPException(413, "normalized image exceeds byte limit")
    return f"data:{mime};base64,{base64.b64encode(normalized).decode('ascii')}", len(normalized)


class StrictRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True)


class CouncilRequest(StrictRequest):
    question: str = Field(min_length=1, max_length=MAX_QUESTION_CHARS)
    force_all: bool = False
    skip_round2: bool = False
    skip_vote: bool = False
    max_session_tokens: int = Field(default=0, ge=0, le=MAX_SESSION_TOKENS)
    template: str | None = Field(default=None, max_length=64)
    template_id: str | None = Field(default=None, max_length=64)
    image_data_url: str | None = None
    sources: list[SourceInput] = Field(default_factory=list, max_length=MAX_SOURCES)

    @field_validator("image_data_url")
    @classmethod
    def safe_image(cls, value):
        if value is None:
            return None
        return validate_image(value)[0]

    @model_validator(mode="after")
    def consistent_aliases(self):
        prepare_sources(self.sources)
        if self.template and self.template_id and self.template != self.template_id:
            raise ValueError("template and template_id must agree")
        if self.template_key and not any(t["id"] == self.template_key for t in TEMPLATES):
            raise HTTPException(400, {"error": f"unknown template '{self.template_key}'",
                                      "available": [t["id"] for t in TEMPLATES]})
        return self

    @property
    def template_key(self):
        return self.template or self.template_id or ""


class VoteRequest(StrictRequest):
    voted_for_id: str = Field(min_length=1, max_length=MAX_MEMBER_ID_CHARS)
    reason: str = Field(default="", max_length=MAX_REASON_CHARS)


class UploadRequest(StrictRequest):
    filename: str = Field(default="image", min_length=1, max_length=255)
    mime: str = "image/png"
    data_base64: str = Field(min_length=1)

    def validated_image(self):
        data_url = self.data_base64
        if not data_url.startswith("data:"):
            data_url = f"data:{self.mime};base64,{data_url}"
        elif data_url.split(";", 1)[0] != f"data:{self.mime}":
            raise ValueError("upload MIME does not match data URL")
        return validate_image(data_url)


Schema = TypeVar("Schema", bound=BaseModel)


def _unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate JSON key")
        obj[key] = value
    return obj


def _invalid_constant(value):
    raise ValueError("non-finite JSON number")


async def parse_request(request: Request, schema: type[Schema]) -> Schema:
    """Bounded middleware runs first; omit raw payloads from validation errors."""
    try:
        data = json.loads(await request.body(), object_pairs_hook=_unique_object,
                          parse_constant=_invalid_constant)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise HTTPException(400, "invalid JSON") from exc
    try:
        body = schema.model_validate(data)
        state = request.app.state
        text_only = getattr(state, "text_only", False) or state.runtime.text_only
        if text_only and (isinstance(body, UploadRequest) or getattr(body, "image_data_url", None)):
            raise HTTPException(422, "This council accepts text sources only")
        return body
    except ValidationError as exc:
        errors = [{"loc": list(error["loc"]), "type": error["type"], "msg": error["msg"]}
                  for error in exc.errors(include_input=False, include_context=False)]
        raise HTTPException(422, errors) from exc


class LocalBoundaryMiddleware:
    """Pure ASGI guard: reject before parsing, task admission or DB/model calls.

    No BaseHTTPMiddleware: don't buffer the outgoing SSE stream. POST bodies
    are bounded here even when Content-Length is omitted or lies.
    """
    def __init__(self, app, *, port: int, token: str):
        self.app = app
        self.token = token
        self.port = port

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        # Deferred ASGI startup may resolve AGORA_PORT after middleware creation.
        # Read only trusted application settings; the request cannot choose a port.
        runtime = getattr(getattr(scope.get("app"), "state", None), "runtime", None)
        port = runtime.settings.port if runtime is not None else self.port
        hosts = {f"127.0.0.1:{port}", f"localhost:{port}", f"[::1]:{port}"}
        headers = {}
        for key, value in scope["headers"]:
            headers.setdefault(key.lower(), []).append(value.decode("latin-1"))
        host = headers.get(b"host", [])
        origin = headers.get(b"origin", [])
        site = headers.get(b"sec-fetch-site", [])
        supplied = headers.get(b"x-agora-capability", [])
        bootstrap = headers.get(b"x-agora-bootstrap", [])
        method, path = scope["method"], scope["path"]

        async def secured_send(message):
            if message["type"] == "http.response.start":
                out = list(message.get("headers", []))
                out.extend([(b"x-content-type-options", b"nosniff"),
                            (b"x-frame-options", b"DENY"),
                            (b"referrer-policy", b"no-referrer")])
                # Override old page/stream cache headers, never cache private data.
                message = {**message, "headers": [(k, v) for k, v in out
                           if k.lower() != b"cache-control"] + [(b"cache-control", b"no-store")]}
            await send(message)

        async def reject(status, message):
            await JSONResponse({"error": message}, status_code=status)(scope, receive, secured_send)

        if len(host) != 1 or host[0] not in hosts:
            await reject(400, "untrusted Host; use the configured loopback address")
            return
        expected_origin = f"{scope['scheme']}://{host[0]}"
        if origin and (len(origin) != 1 or origin[0] != expected_origin):
            await reject(403, "same-origin requests only")
            return
        # Same-site is insufficient: a different localhost port is not trusted.
        if site and (len(site) != 1 or site[0] not in {"same-origin", "none"}):
            await reject(403, "cross-origin browser request denied")
            return
        if path == "/api/local-capability" and (method != "GET" or bootstrap != ["1"]):
            await reject(403, "bootstrap requires X-Agora-Bootstrap: 1")
            return
        if method not in {"GET", "HEAD", "OPTIONS"} or path not in PUBLIC_PATHS:
            capability = supplied[0] if len(supplied) == 1 else ""
            # Header takes precedence; never let a bogus header fall back to cookie.
            if not supplied and method in {"GET", "HEAD"}:
                try:
                    cookie = SimpleCookie()
                    cookie.load("; ".join(headers.get(b"cookie", [])))
                    capability = cookie[COOKIE_NAME].value if COOKIE_NAME in cookie else ""
                except CookieError:
                    capability = ""
            if not capability or not secrets.compare_digest(capability.encode(), self.token.encode()):
                await reject(403, "local capability required; open / first or bootstrap the CLI")
                return
        if method not in {"GET", "HEAD", "OPTIONS"}:
            content_type = headers.get(b"content-type", [])
            if len(content_type) != 1 or content_type[0].split(";", 1)[0].strip().lower() != "application/json":
                await reject(415, "Content-Type must be application/json")
                return
            lengths = headers.get(b"content-length", [])
            if lengths and (len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdigit()):
                await reject(400, "invalid Content-Length")
                return
            if lengths and (len(lengths[0]) > len(str(MAX_BODY_BYTES)) or int(lengths[0]) > MAX_BODY_BYTES):
                await reject(413, "request body too large")
                return
            body = bytearray()
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                chunk = message.get("body", b"")
                if len(body) + len(chunk) > MAX_BODY_BYTES:
                    await reject(413, "request body too large")
                    return
                body.extend(chunk)
                if not message.get("more_body", False):
                    break
            consumed = False

            async def bounded_receive():
                nonlocal consumed
                if not consumed:
                    consumed = True
                    return {"type": "http.request", "body": bytes(body), "more_body": False}
                return await receive()

            await self.app(scope, bounded_receive, secured_send)
        else:
            await self.app(scope, receive, secured_send)


def configure_local_security(app: FastAPI, port: int):
    if not 1 <= port <= 65535:
        raise ValueError("AGORA_PORT must be a valid TCP port")
    token = secrets.token_urlsafe(32)
    app.state.local_capability = token
    app.add_middleware(LocalBoundaryMiddleware, port=port, token=token)
