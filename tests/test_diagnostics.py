"""No sensitive exception payload reaches HTTP or default diagnostics."""
from fastapi import FastAPI
from fastapi.testclient import TestClient

from agora.diagnostics import SafeErrorsMiddleware, diagnostic


def test_unexpected_error_has_safe_reference_without_sensitive_details(caplog):
    api = FastAPI()
    api.add_middleware(SafeErrorsMiddleware)
    @api.get("/private")
    async def fail():
        raise RuntimeError("private-key-marker /private/database/path prompt-marker")
    with TestClient(api) as client:
        response = client.get("/private")
    assert response.status_code == 500
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.json()["error"] == "Request failed"
    reference = response.json()["reference"]
    assert len(reference) == 12 and reference in caplog.text
    for private in ("private-key-marker", "/private/database/path", "prompt-marker"):
        assert private not in response.text and private not in caplog.text
    # The failure is locatable from the log alone: its class and the code that raised it.
    assert "RuntimeError at test_diagnostics.py:" in caplog.text
    assert " fail" in caplog.text
    assert "RuntimeError" not in response.text and "test_diagnostics" not in response.text


def test_error_origin_omits_message_locals_and_directories():
    from agora.diagnostics import _origin

    def raiser():
        held_value = "local-marker"
        raise ValueError(f"message-marker {held_value}")

    try:
        raiser()
    except ValueError as exc:
        origin = _origin(exc)
    assert origin.startswith("ValueError at test_diagnostics.py:")
    assert " raiser < test_diagnostics.py:" in origin
    for private in ("message-marker", "local-marker", "/"):
        assert private not in origin
    assert _origin(ValueError("never raised")) == "ValueError at unknown location"


def test_unknown_diagnostic_code_is_not_echoed(caplog):
    diagnostic("private-key-marker")
    assert "request_failed" in caplog.text
    assert "private-key-marker" not in caplog.text
