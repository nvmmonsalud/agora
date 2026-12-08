"""M1.1 boundaries: real ASGI requests; fake models + disposable DB only."""
import base64
import io
import json

import pytest
from fastapi.testclient import TestClient

LOCAL = "http://127.0.0.1:8765"
RUNS = ["/api/council", "/api/council/from-template", "/api/council/async"]


@pytest.fixture
def raw_client(fake_client):
    from tests.conftest import runtime as app
    with TestClient(app.app, base_url=LOCAL) as client:
        yield client


def authorize(client):
    response = client.get("/api/local-capability", headers={"X-Agora-Bootstrap": "1"})
    assert response.status_code == 200
    return {"X-Agora-Capability": response.json()["token"]}


def image_data(fmt="PNG", size=(2, 2)):
    from PIL import Image
    output = io.BytesIO()
    Image.new("RGB", size, "white").save(output, format=fmt)
    return base64.b64encode(output.getvalue()).decode()


@pytest.mark.parametrize("host", ["evil.example:8765", "127.0.0.1.evil:8765", "localhost.evil:8765", "localhost:9999", "localhost.", "[::ffff:127.0.0.1]:8765"])
def test_host_boundary(raw_client, fake_client, host):
    response = raw_client.post("/api/council", headers={"Host": host}, json={"question": "q"})
    assert response.status_code == 400
    assert not fake_client.chat.completions.calls
    private = raw_client.get("/api/stats", headers=authorize(raw_client))
    assert private.status_code == 200
    assert private.json()["total_sessions"] == 0


@pytest.mark.parametrize("base", [LOCAL, "http://localhost:8765", "http://[::1]:8765"])
def test_loopback_bootstrap(fake_client, base):
    from tests.conftest import runtime as app
    # Starlette TestClient splits IPv6 netloc incorrectly; use httpx's ASGI
    # transport for real IPv6 Host/Origin construction, without bypassing guards.
    import asyncio
    import httpx
    async def check():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app.app), base_url=base) as client:
            bootstrap = await client.get("/api/local-capability", headers={"X-Agora-Bootstrap": "1", "Origin": base})
            assert bootstrap.status_code == 200
            response = await client.get("/api/quota", headers={"X-Agora-Capability": bootstrap.json()["token"]})
            assert response.status_code == 200
            assert response.headers["cache-control"] == "no-store"
    asyncio.run(check())


@pytest.mark.parametrize("origin", ["https://evil.example", "null", "http://localhost:9999", "http://127.0.0.1:8765.evil"])
def test_origin_blocks_even_with_valid_capability(raw_client, fake_client, origin):
    headers = authorize(raw_client) | {"Origin": origin}
    response = raw_client.post("/api/council/async", headers=headers, json={"question": "q"})
    assert response.status_code == 403
    assert not fake_client.chat.completions.calls
    private = raw_client.get("/api/stats", headers=authorize(raw_client))
    assert private.status_code == 200
    assert private.json()["total_sessions"] == 0


@pytest.mark.parametrize("path", RUNS + ["/api/upload", "/api/sessions/some-id/vote"])
def test_writes_need_header_not_ambient_cookie(raw_client, fake_client, path):
    authorize(raw_client)  # establish the read cookie, but no header
    response = raw_client.post(path, json={"question": "q"})
    assert response.status_code == 403
    assert not fake_client.chat.completions.calls
    private = raw_client.get("/api/stats", headers=authorize(raw_client))
    assert private.status_code == 200
    assert private.json()["total_sessions"] == 0


@pytest.mark.parametrize("path", ["/api/quota", "/api/stats", "/api/sessions/id", "/api/sessions/id/votes", "/api/sessions/id/export.md", "/api/council/async/id", "/sessions", "/stats"])
def test_private_reads_need_capability(raw_client, path):
    assert raw_client.get(path).status_code == 403


def test_bootstrap_is_not_a_simple_cross_origin_request(raw_client):
    assert raw_client.get("/api/local-capability").status_code == 403
    assert raw_client.get("/api/local-capability", headers={"X-Agora-Bootstrap": "1", "Sec-Fetch-Site": "cross-site"}).status_code == 403
    response = raw_client.get("/api/local-capability", headers={"X-Agora-Bootstrap": "1", "Origin": LOCAL, "Sec-Fetch-Site": "same-origin"})
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert "httponly" in response.headers["set-cookie"].lower()
    assert "samesite=strict" in response.headers["set-cookie"].lower()
    assert "access-control-allow-origin" not in response.headers
    assert "token" not in raw_client.get("/").text.lower() or response.json()["token"] not in raw_client.get("/").text
    assert raw_client.options("/api/council", headers={"Origin": "https://evil.example", "Access-Control-Request-Headers": "X-Agora-Capability"}).status_code == 403


def test_bad_token_cannot_fall_back_to_read_cookie(raw_client):
    authorize(raw_client)
    assert raw_client.get("/api/quota", headers={"X-Agora-Capability": "wrong"}).status_code == 403
    assert raw_client.get("/api/quota").status_code == 200


@pytest.mark.parametrize("path", RUNS + ["/api/upload", "/api/sessions/id/vote"])
@pytest.mark.parametrize("payload", [None, [], "q", 5])
def test_non_object_json_is_422(raw_client, fake_client, path, payload):
    headers = authorize(raw_client) | {"Content-Type": "application/json"}
    assert raw_client.post(path, headers=headers, content=json.dumps(payload)).status_code == 422
    assert not fake_client.chat.completions.calls
    private = raw_client.get("/api/stats", headers=authorize(raw_client))
    assert private.status_code == 200
    assert private.json()["total_sessions"] == 0


@pytest.mark.parametrize("path", RUNS)
@pytest.mark.parametrize("change", [{"question": 42}, {"question": []}, {"force_all": "false"}, {"skip_vote": 1}, {"max_session_tokens": "100"}, {"max_session_tokens": True}, {"max_session_tokens": -1}, {"max_session_tokens": 1_000_001}, {"question": "x" * 20_001}, {"question": "  "}, {"unknown": "ignored before"}, {"template": 42}, {"template": "research", "template_id": "debate"}])
def test_strict_council_shapes(raw_client, fake_client, path, change):
    body = {"question": "q", "template": "research"} | change
    response = raw_client.post(path, headers=authorize(raw_client), json=body)
    assert response.status_code == 422
    assert not fake_client.chat.completions.calls
    private = raw_client.get("/api/stats", headers=authorize(raw_client))
    assert private.status_code == 200
    assert private.json()["total_sessions"] == 0


def test_bad_json_and_content_type(raw_client):
    headers = authorize(raw_client)
    assert raw_client.post("/api/council", headers=headers | {"Content-Type": "application/json"}, content="{").status_code == 400
    assert raw_client.post("/api/council", headers=headers | {"Content-Type": "application/json"}, content='{"question":"q","question":"other"}').status_code == 400
    assert raw_client.post("/api/council", headers=headers | {"Content-Type": "text/plain"}, content='{"question":"q"}').status_code == 415


@pytest.mark.parametrize("path", RUNS + ["/api/upload"])
@pytest.mark.parametrize("data_url,expected", [("data:image/png;base64,!!!", 422), ("data:image/svg+xml;base64,PHN2Zy8+", 415), ("data:image/png;base64,aGVsbG8=", 422), ("https://example.com/a.png", 422)])
def test_image_rejections_on_every_entry(raw_client, fake_client, path, data_url, expected):
    body = {"question": "q", "template": "research", "image_data_url": data_url}
    if path == "/api/upload":
        mime = data_url.split(";")[0].removeprefix("data:") if data_url.startswith("data:") else "image/png"
        body = {"filename": "x", "mime": mime, "data_base64": data_url.split(",")[-1]}
    assert raw_client.post(path, headers=authorize(raw_client), json=body).status_code == expected
    assert not fake_client.chat.completions.calls
    private = raw_client.get("/api/stats", headers=authorize(raw_client))
    assert private.status_code == 200
    assert private.json()["total_sessions"] == 0


@pytest.mark.parametrize("fmt,mime", [("PNG", "image/png"), ("JPEG", "image/jpeg"), ("WEBP", "image/webp")])
def test_valid_images_and_exact_decoded_length(raw_client, fmt, mime):
    b64 = image_data(fmt)
    response = raw_client.post("/api/upload", headers=authorize(raw_client), json={"filename": "small", "mime": mime, "data_base64": b64})
    assert response.status_code == 200
    canonical = response.json()["data_url"]
    assert canonical.startswith(f"data:{mime};base64,")
    decoded = base64.b64decode(canonical.split(",", 1)[1], validate=True)
    assert response.json()["size_bytes"] == len(decoded)
    from PIL import Image
    with Image.open(io.BytesIO(decoded)) as image:
        assert image.size == (2, 2)
        image.load()


def test_image_limits_and_mime_mismatch(raw_client, monkeypatch):
    import agora.security as security
    headers = authorize(raw_client)
    response = raw_client.post("/api/upload", headers=headers, json={"mime": "image/jpeg", "data_base64": image_data()})
    assert response.status_code == 422
    monkeypatch.setattr(security, "MAX_IMAGE_PIXELS", 3)
    assert raw_client.post("/api/upload", headers=headers, json={"mime": "image/png", "data_base64": image_data()}).status_code == 413
    monkeypatch.setattr(security, "MAX_IMAGE_BYTES", 20)
    assert raw_client.post("/api/upload", headers=headers, json={"mime": "image/png", "data_base64": image_data()}).status_code == 413


@pytest.mark.parametrize("path", RUNS)
def test_valid_direct_image_is_normalized_before_model(raw_client, fake_client, path):
    response = raw_client.post(path, headers=authorize(raw_client), json={"question": "q", "template_id": "research", "skip_round2": True, "skip_vote": True, "image_data_url": "data:image/png;base64," + image_data()})
    assert response.status_code == 200


@pytest.mark.parametrize("body", [{"voted_for_id": 1}, {"voted_for_id": "sage", "reason": []}, {"voted_for_id": "sage", "reason": "r" * 2001}])
def test_strict_vote(raw_client, body):
    assert raw_client.post("/api/sessions/id/vote", headers=authorize(raw_client), json=body).status_code == 422


def test_chunked_body_limit_before_handler(raw_client, fake_client, monkeypatch):
    import agora.security as security
    monkeypatch.setattr(security, "MAX_BODY_BYTES", 128)
    headers = authorize(raw_client) | {"Content-Type": "application/json"}
    # No Content-Length: enforcement must count bytes actually received.
    response = raw_client.post("/api/council", headers=headers, content=iter([b'{"question":"', b"x" * 129, b'"}']))
    assert response.status_code == 413
    assert not fake_client.chat.completions.calls
    private = raw_client.get("/api/stats", headers=authorize(raw_client))
    assert private.status_code == 200
    assert private.json()["total_sessions"] == 0
    assert raw_client.post("/api/council", headers=headers | {"Content-Length": "129"}, content=b"{}").status_code == 413


def test_duplicate_security_headers_rejected(raw_client):
    response = raw_client.get("/", headers=[("Host", "127.0.0.1:8765"), ("Host", "evil.example")])
    assert response.status_code == 400


def test_public_health_and_shell_still_work(raw_client):
    assert raw_client.get("/").status_code == 200
    response = raw_client.get("/health")
    assert response.status_code == 200
    assert "db_path" not in response.json()
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize("path", RUNS + ["/api/upload"])
@pytest.mark.parametrize("limit", ["bytes", "pixels", "dimensions"])
def test_image_size_limits_cannot_be_bypassed(raw_client, fake_client, monkeypatch, path, limit):
    import agora.security as security
    setting = {"bytes": "MAX_IMAGE_BYTES", "pixels": "MAX_IMAGE_PIXELS", "dimensions": "MAX_IMAGE_DIMENSION"}[limit]
    monkeypatch.setattr(security, setting, 1)
    b64 = image_data()
    body = {"question": "q", "template": "research", "image_data_url": "data:image/png;base64," + b64}
    if path == "/api/upload":
        body = {"mime": "image/png", "data_base64": b64}
    assert raw_client.post(path, headers=authorize(raw_client), json=body).status_code == 413
    assert not fake_client.chat.completions.calls
    private = raw_client.get("/api/stats", headers=authorize(raw_client))
    assert private.status_code == 200
    assert private.json()["total_sessions"] == 0


def test_images_are_sanitized_not_just_magic_bytes(raw_client):
    from PIL import Image, PngImagePlugin
    stream = io.BytesIO()
    metadata = PngImagePlugin.PngInfo()
    metadata.add_text("untrusted", "private marker")
    Image.new("RGBA", (2, 2), (0, 100, 200, 127)).save(stream, format="PNG", pnginfo=metadata)
    payload = base64.b64encode(stream.getvalue() + b"<script>trailing marker</script>").decode()
    response = raw_client.post("/api/upload", headers=authorize(raw_client), json={"mime": "image/png", "data_base64": payload})
    assert response.status_code == 200
    pixels = base64.b64decode(response.json()["data_url"].split(",", 1)[1])
    assert b"private marker" not in pixels and b"trailing marker" not in pixels
    with Image.open(io.BytesIO(pixels)) as image:
        assert image.getpixel((0, 0)) == (0, 100, 200, 127)


def test_corrupt_pixels_and_animated_images_rejected(raw_client):
    from PIL import Image
    headers = authorize(raw_client)
    truncated = base64.b64encode(base64.b64decode(image_data())[:40]).decode()
    assert raw_client.post("/api/upload", headers=headers, json={"mime": "image/png", "data_base64": truncated}).status_code == 422
    stream = io.BytesIO()
    Image.new("RGB", (2, 2), "white").save(stream, format="PNG", save_all=True, append_images=[Image.new("RGB", (2, 2), "black")])
    animated = base64.b64encode(stream.getvalue()).decode()
    assert raw_client.post("/api/upload", headers=headers, json={"mime": "image/png", "data_base64": animated}).status_code == 422


def test_duplicate_origin_and_token_headers_denied(raw_client):
    token = authorize(raw_client)["X-Agora-Capability"]
    assert raw_client.get("/api/quota", headers=[("Origin", LOCAL), ("Origin", "null"), ("X-Agora-Capability", token)]).status_code == 403
    assert raw_client.get("/api/quota", headers=[("X-Agora-Capability", token), ("X-Agora-Capability", token)]).status_code == 403


def test_extreme_length_header_is_not_a_500(raw_client):
    headers = authorize(raw_client) | {"Content-Type": "application/json", "Content-Length": "9" * 5000}
    assert raw_client.post("/api/council", headers=headers, content="{}").status_code == 413


def test_chunked_asgi_stops_receiving_at_limit(raw_client, fake_client, monkeypatch):
    import asyncio
    from tests.conftest import runtime as app
    import agora.security as security
    monkeypatch.setattr(security, "MAX_BODY_BYTES", 20)
    token = authorize(raw_client)["X-Agora-Capability"]
    events = []
    read = []
    async def receive():
        read.append(1)
        return {"type": "http.request", "body": b"x" * 11, "more_body": True}
    async def send(message):
        events.append(message)
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST",
             "scheme": "http", "path": "/api/council", "raw_path": b"/api/council", "query_string": b"",
             "root_path": "", "server": ("127.0.0.1", 8765), "client": ("127.0.0.1", 1234),
             "headers": [(b"host", b"127.0.0.1:8765"), (b"content-type", b"application/json"),
                         (b"x-agora-capability", token.encode())]}
    asyncio.run(app.app(scope, receive, send))
    assert events[0]["status"] == 413
    assert len(read) == 2
    assert not fake_client.chat.completions.calls
    private = raw_client.get("/api/stats", headers=authorize(raw_client))
    assert private.status_code == 200
    assert private.json()["total_sessions"] == 0


def test_rejections_leave_no_run_or_usage_state(raw_client, fake_client):
    from tests.conftest import runtime as app
    before = set(app.ASYNC_TASKS)
    headers = authorize(raw_client)
    response = raw_client.post("/api/council/async", headers=headers, json={"question": "q", "force_all": "false"})
    assert response.status_code == 422
    assert set(app.ASYNC_TASKS) == before
    assert app.store.db_list_sessions() == []
    assert app.store.db_quota_today()["total_calls"] == 0
    assert fake_client.chat.completions.calls == []

@pytest.mark.parametrize("path", RUNS)
def test_unknown_template_rejected_on_all_entry_paths(raw_client, fake_client, path):
    headers = authorize(raw_client)
    before = raw_client.get("/api/stats", headers=headers).json()["total_sessions"]
    response = raw_client.post(path, headers=headers, json={"question": "q", "template_id": "no-such-council"})
    assert response.status_code == 400
    assert "no-such-council" in response.json()["error"]
    assert raw_client.get("/api/stats", headers=headers).json()["total_sessions"] == before
    assert fake_client.chat.completions.calls == []


@pytest.mark.parametrize("path", RUNS)
def test_question_limit_is_10000_chars(raw_client, fake_client, path):
    headers = authorize(raw_client)
    before = raw_client.get("/api/stats", headers=headers).json()["total_sessions"]
    response = raw_client.post(path, headers=headers, json={"question": "q" * 10001, "template_id": "research"})
    assert response.status_code == 422
    assert raw_client.get("/api/stats", headers=headers).json()["total_sessions"] == before
    assert fake_client.chat.completions.calls == []


@pytest.mark.parametrize("path", RUNS + ["/api/upload"])
def test_text_only_walkthrough_refuses_images_before_admission(raw_client, fake_client, monkeypatch, path):
    monkeypatch.setattr(raw_client.app.state, "text_only", True, raising=False)
    assert 'id="imgBtn" disabled' in raw_client.get("/").text
    b64 = image_data()
    if path == "/api/upload":
        body = {"filename": "x.png", "mime": "image/png", "data_base64": b64}
    else:
        body = {"question": "q", "template": "research", "image_data_url": "data:image/png;base64," + b64}
    response = raw_client.post(path, headers=authorize(raw_client), json=body)
    assert response.status_code == 422
    assert not fake_client.chat.completions.calls
