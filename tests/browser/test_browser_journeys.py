"""Real Chromium exercises served assets, CSP, rendering and request lifecycle."""
import base64
import io
import os
from pathlib import Path

from PIL import Image

from tests.browser.conftest import open_council


def test_local_assets_bootstrap_and_secondary_pages(browser_page):
    probe = browser_page
    response = open_council(probe)
    page = probe.page
    assert "script-src 'self'" in response.headers["content-security-policy"]
    assert page.locator('script:not([src])').count() == 0
    assert page.locator('script[src^="/static/"]').count() >= 2
    assert page.evaluate("window.__cspViolations") == []
    assert probe.errors == [] and probe.external == []
    for path in ("/sessions", "/stats"):
        result = page.goto(probe.app.url + path)
        assert result.status == 200
        assert page.locator("h1").is_visible()
        assert page.evaluate("window.__cspViolations") == []
    open_council(probe)
    screenshot = os.getenv("AGORA_BROWSER_SCREENSHOT")
    if screenshot:
        page.screenshot(path=screenshot, full_page=True)


def test_foreground_curated_council_persists_and_replays(browser_page):
    probe = browser_page
    open_council(probe)
    page = probe.page
    page.locator("#template").select_option("research")
    page.locator("#q").fill("Compare the two alternatives")
    page.locator("#skipR2").click()
    page.wait_for_function("() => window._sessionEndSeen === true")
    sid = page.evaluate("window._currentSessionId")
    assert sid
    session = page.evaluate("sid => agoraFetch('/api/sessions/'+sid).then(r=>r.json())", sid)
    assert session["template_id"] == "research"
    assert session["status"] == "completed"
    assert session["usage"]["calls"] > 0
    assert session["provenance"]["status"] == "captured"
    assert all(call["request_sha256"] for call in session["usage"]["ledger"])
    assert page.locator("#go").is_enabled()
    assert "calls" in page.locator("#footprint").inner_text()
    page.goto(probe.app.url + "/?session=" + sid)
    page.wait_for_function("() => document.getElementById('phase').textContent.includes('(background)')")
    assert page.locator("#export-link").get_attribute("href").endswith("/export.md")
    assert probe.errors == [] and probe.external == []


def test_background_run_survives_closing_observer(browser_page):
    probe = browser_page
    open_council(probe)
    page = probe.page
    page.locator("#bgRun").check()
    page.locator("#q").fill("A background deliberation")
    page.locator("#skipR2").click()
    page.wait_for_function("() => Boolean(window._currentSessionId)")
    sid = page.evaluate("window._currentSessionId")
    page.close()
    restored = probe.context.new_page()
    restored.goto(probe.app.url + "/?session=" + sid)
    restored.wait_for_function("() => document.getElementById('phase').textContent.includes('(background)')", timeout=15000)
    assert "complete" in restored.locator("#phase").inner_text()
    assert restored.locator("#go").is_enabled()
    assert probe.external == []


def test_malicious_markdown_cannot_execute_or_fetch_images(browser_page):
    probe = browser_page
    probe.app.fake.chat.completions.stream_text = (
        '<img src="https://privacy.invalid/pixel" onerror="window.__injected=1">'
        '<script>window.__injected=2</script> '
        '[unsafe](javascript:alert(1)) ![remote](https://privacy.invalid/markdown.png) '
        '[safe](https://example.com/docs)'
    )
    open_council(probe)
    page = probe.page
    page.evaluate("window.__injected=0")
    page.locator("#q").fill("Render malicious fixture safely")
    page.locator("#skipR2").click()
    page.wait_for_function("() => window._sessionEndSeen === true")
    assert page.evaluate("window.__injected") == 0
    assert page.locator('.card .body img, .card .body script, .card .body iframe').count() == 0
    assert page.locator('.card .body a[href^="javascript:"]').count() == 0
    safe = page.locator('.card .body a[href="https://example.com/docs"]').first
    assert "noopener" in safe.get_attribute("rel")
    assert probe.external == [] and probe.errors == []
    # Browser-enforced CSP is independently observable, beyond sanitizer output.
    page.evaluate("""() => {
      const script=document.createElement('script');
      script.textContent='window.__injected=3';document.body.appendChild(script);
      const image=document.createElement('img');image.src='https://privacy.invalid/csp.png';
      document.body.appendChild(image);
    }""")
    page.wait_for_function("() => window.__cspViolations.length >= 2")
    assert page.evaluate("window.__injected") == 0
    assert probe.external == []


def test_upload_preview_works_under_csp(browser_page):
    probe = browser_page
    open_council(probe)
    output = io.BytesIO()
    Image.new("RGB", (3, 2), "blue").save(output, format="PNG")
    probe.page.locator("#img").set_input_files({"name": "safe.png", "mimeType": "image/png", "buffer": output.getvalue()})
    probe.page.wait_for_function("() => Boolean(window._imageDataUrl)")
    assert probe.page.locator("#imgPreview").get_attribute("src").startswith("data:image/png;base64,")
    assert probe.page.evaluate("document.getElementById('imgPreview').naturalWidth") == 3
    assert probe.page.evaluate("window.__cspViolations") == []
    assert probe.external == [] and probe.errors == []


def test_queue_rejection_restores_browser_controls(browser_page):
    probe = browser_page
    from agora.runner import SessionScheduler
    probe.app.runtime.SCHEDULER = SessionScheduler(max_active=1, max_queued=0)
    ticket = probe.app.runtime.SCHEDULER.reserve("occupied")
    try:
        open_council(probe)
        probe.page.locator("#q").fill("Queue full fixture")
        probe.page.locator("#skipR2").click()
        probe.page.wait_for_function("() => document.getElementById('phase').textContent === 'request rejected'")
        assert probe.page.locator("#go").is_enabled()
        assert "queue" in probe.page.locator("#footprint").inner_text().lower()
    finally:
        ticket.release()


def test_history_search_form_and_pagination_work_under_csp(browser_page):
    probe = browser_page
    open_council(probe)
    for sid, question in [('first', 'needle alpha'), ('second', 'needle beta'), ('third', 'other')]:
        probe.app.runtime.store.db_begin_session(sid, question)
    page = probe.page
    page.goto(probe.app.url + '/sessions?limit=1')
    page.locator('input[name="q"]').fill('needle')
    page.get_by_role('button', name='Search', exact=True).click()
    page.wait_for_url('**/sessions?*q=needle*')
    assert '2 matching sessions' in page.locator('body').inner_text()
    assert page.locator('td.q').count() == 1
    before = page.locator('td.q').inner_text()
    page.get_by_role('link', name='Next', exact=True).click()
    page.wait_for_url('**offset=1')
    assert page.locator('td.q').inner_text() != before
    assert page.get_by_role('link', name='Previous', exact=True).is_visible()
    if os.getenv("AGORA_HISTORY_SCREENSHOT"):
        page.screenshot(path=os.environ["AGORA_HISTORY_SCREENSHOT"], full_page=True)
    assert page.evaluate('window.__cspViolations') == []
    assert probe.errors == [] and probe.external == []
