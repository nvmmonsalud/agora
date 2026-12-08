"""Actual browser journeys against a disposable loopback-only fake-provider app."""
import os
from pathlib import Path
import socket
import threading
import time
from types import SimpleNamespace

import pytest
import uvicorn

from tests.conftest import FakeClient


@pytest.fixture
def live_agora(tmp_path, request):
    from agora.application import create_app
    from agora.config import Settings
    from agora.service import Runtime

    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(128)
    port = listener.getsockname()[1]
    fake = FakeClient()
    config = {}
    if getattr(request, "param", None) == "free_walkthrough":
        from agora.free_walkthrough import free_request, walkthrough_roster
        from unittest.mock import AsyncMock

        fake.models = SimpleNamespace(list=AsyncMock(return_value=SimpleNamespace(data=[])))
        config = {"profile": "free_walkthrough", "roster": walkthrough_roster(),
                  "request_policy": free_request}
    runtime = Runtime(Settings(db_path=tmp_path / "browser.db", api_key="browser-fake-key", port=port),
                      client=fake, notification_sender=lambda *_: False, **config)
    api = create_app(runtime=runtime)
    server = uvicorn.Server(uvicorn.Config(api, host="127.0.0.1", port=port, log_level="error", timeout_graceful_shutdown=2))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    thread.start()
    deadline = time.monotonic() + 5
    while not server.started and thread.is_alive() and time.monotonic() < deadline:
        time.sleep(.01)
    assert server.started, "Disposable browser server failed to start"
    try:
        yield SimpleNamespace(url=f"http://127.0.0.1:{port}", runtime=runtime, fake=fake)
    finally:
        server.should_exit = True
        thread.join(timeout=5)
        listener.close()
        assert not thread.is_alive(), "Disposable browser server did not stop"


@pytest.fixture
def browser_page(live_agora):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        pytest.fail("Install requirements-browser.txt to run actual browser checks")
    with sync_playwright() as playwright:
        options = {"headless": True}
        if os.getenv("PLAYWRIGHT_CHROMIUM_EXECUTABLE"):
            options["executable_path"] = os.environ["PLAYWRIGHT_CHROMIUM_EXECUTABLE"]
        browser = playwright.chromium.launch(**options)
        context = browser.new_context(viewport={"width": 1440, "height": 1000}, service_workers="block")
        external, errors = [], []
        def route(request_route):
            url = request_route.request.url
            if url.startswith(live_agora.url + "/") or url.startswith(("data:", "blob:")):
                request_route.continue_()
            else:
                external.append(url)
                request_route.abort()
        context.route("**/*", route)
        context.add_init_script("""
          window.__cspViolations = [];
          document.addEventListener('securitypolicyviolation', e => {
            window.__cspViolations.push({directive:e.effectiveDirective, blocked:e.blockedURI});
          });
        """)
        page = context.new_page()
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        try:
            yield SimpleNamespace(page=page, context=context, external=external,
                                  errors=errors, app=live_agora)
        finally:
            context.close()
            browser.close()


def open_council(probe):
    response = probe.page.goto(probe.app.url + "/")
    assert response and response.status == 200
    assert response.headers.get("content-security-policy"), "CSP must be enforced"
    probe.page.wait_for_function("() => typeof agoraFetch === 'function' && Boolean(window._templateMap.research)")
    return response
