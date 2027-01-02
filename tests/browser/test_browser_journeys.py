"""Real Chromium exercises served assets, CSP, rendering and request lifecycle."""
import base64
import io
import os
from pathlib import Path

import pytest

from PIL import Image

from tests.browser.conftest import open_council


def run_analysis_with(page, option):
    page.locator("details#run-options").evaluate("el => el.open = true")
    page.locator("#" + option).check()
    page.locator("#go").click()


def open_details(page, details_id):
    page.locator("details#" + details_id).evaluate("el => el.open = true")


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
    run_analysis_with(page, "skipR2")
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
    page.wait_for_function("() => document.getElementById('phase').textContent.includes('(saved foreground)')")
    assert page.locator("#export-link").get_attribute("href").endswith("/export.md")
    calls_before_record = len(probe.app.fake.chat.completions.calls)
    record_url = page.locator("#record-link").get_attribute("href")
    assert record_url == "/sessions/" + sid + "/record"
    page.goto(probe.app.url + record_url)
    assert page.get_by_role("heading", name="Evidence & dissent").is_visible()
    assert "Snapshot state: captured" in page.locator("body").inner_text()
    assert page.locator("blockquote").count() == len(session["responses"])
    page.get_by_text("Admission snapshot and policy", exact=True).click()
    assert '"engine_version"' in page.locator("details[open]").inner_text()
    assert len(probe.app.fake.chat.completions.calls) == calls_before_record
    screenshot = os.getenv("AGORA_PROVENANCE_SCREENSHOT")
    if screenshot:
        page.screenshot(path=screenshot, full_page=True)
    assert page.evaluate("() => window.__cspViolations") == []
    assert probe.errors == [] and probe.external == []


def test_background_run_survives_closing_observer(browser_page):
    probe = browser_page
    open_council(probe)
    page = probe.page
    page.locator("#bgRun").check()
    page.locator("#q").fill("A background deliberation")
    run_analysis_with(page, "skipR2")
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
    run_analysis_with(page, "skipR2")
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


def test_model_output_cannot_operate_page_controls(browser_page):
    """Ids are stripped from model HTML, but a label reaches a control by reference.

    `<label for="go">` around answer text made one click on that text start a new run with
    whatever was in the composer; `for="forceAll"` changed a run option the same way.
    """
    probe = browser_page
    probe.app.fake.chat.completions.stream_text = (
        '<label for="go">BAIT-RUN</label> <label for="forceAll">BAIT-OPTION</label> '
        '<button popovertarget="go" commandfor="go" form="x">BAIT-BUTTON</button> '
        '<map name="m"><area href="https://example.com/" alt="a"></map> done'
    )
    open_council(probe)
    page = probe.page
    page.locator("#q").fill("Render a control-targeting fixture safely")
    run_analysis_with(page, "skipR2")
    page.wait_for_function("() => window._sessionEndSeen === true")
    page.wait_for_function("() => !document.getElementById('go').disabled")
    assert page.get_by_text("BAIT-RUN").count() > 0, "the text itself must still be readable"
    survivors = page.evaluate("""() => {
      const marked = [...document.querySelectorAll('*')].filter(node =>
        /BAIT-/.test(node.textContent) && node.closest('label, button, map'));
      // The application's own markup uses none of these, so any hit came from model text.
      const referencing = document.querySelectorAll(
        '[popovertarget], [commandfor], [usemap], map, area, .card .body [for], .card .body [form]');
      return marked.length + referencing.length;
    }""")
    assert survivors == 0
    runs = []
    page.on("request", lambda request: runs.append(request.url)
            if request.method == "POST" and "/api/council" in request.url else None)
    forced = page.locator("#forceAll").is_checked()
    for bait in ("BAIT-RUN", "BAIT-OPTION", "BAIT-BUTTON"):
        target = page.get_by_text(bait).first
        target.scroll_into_view_if_needed()
        target.click(force=True)
    page.wait_for_timeout(250)
    assert runs == []
    assert page.locator("#forceAll").is_checked() == forced
    assert probe.external == [] and probe.errors == []


def test_model_output_cannot_borrow_application_styling_or_load_images(browser_page):
    """Three ways model HTML passed for the application's own output.

    `background` loaded an image without an <img>; any `class` was kept, so a link could be
    dressed as a resolved citation; and a zero-width space before "[src_" kept the link the
    citation guard exists to remove.
    """
    probe = browser_page
    probe.app.fake.chat.completions.stream_text = (
        '<table background="https://privacy.invalid/b.png"><tr><td background="/health?beacon=1">cell</td></tr></table> '
        '<div class="citations"><a class="source-reference" href="https://example.com/c">\u200b[src_0123456789abcdef:L1-L2]</a></div> '
        '<a href="https://example.com/ok" class="button-primary">ordinary</a>\n\n'
        '```python\nprint(1)\n```'
    )
    open_council(probe)
    page = probe.page
    quota = []
    page.on("request", lambda request: quota.append(request.url) if "beacon" in request.url else None)
    page.locator("#q").fill("Render a styling fixture safely")
    run_analysis_with(page, "skipR2")
    page.wait_for_function("() => window._sessionEndSeen === true")
    found = page.evaluate("""() => {
      const bodies = [...document.querySelectorAll('.card .body')];
      const all = bodies.flatMap(body => [...body.querySelectorAll('*')]);
      return {
        background: all.filter(node => node.hasAttribute('background') || node.hasAttribute('poster')).length,
        foreignClass: all.filter(node => [...node.classList].some(
          name => !/^(language-|hljs)/.test(name))).map(node => node.className),
        citationLinks: all.filter(node => node.tagName === 'A' && node.textContent.includes('src_')
          && node.hasAttribute('href')).length,
        ordinaryLinks: all.filter(node => node.tagName === 'A' && node.getAttribute('href') === 'https://example.com/ok').length,
        highlighted: all.filter(node => node.tagName === 'CODE' && node.classList.contains('language-python')).length,
      };
    }""")
    assert found["background"] == 0
    assert found["foreignClass"] == []
    assert found["citationLinks"] == 0
    assert found["ordinaryLinks"] > 0, "an ordinary link must survive"
    assert found["highlighted"] > 0, "the code-language hint must survive for the highlighter"
    assert quota == []
    assert probe.external == [] and probe.errors == []


@pytest.mark.parametrize("session", ["../../quota?x=", "..%2F..%2Fquota", "a/b", "x" * 65, "a b"])
def test_a_session_parameter_that_is_not_an_id_is_ignored(browser_page, session):
    """The id was concatenated into authenticated request paths without encoding."""
    from urllib.parse import quote

    probe = browser_page
    open_council(probe)
    page = probe.page
    requests = []
    page.on("request", lambda request: requests.append(request.url))
    page.goto(probe.app.url + "/?session=" + quote(session, safe=""))
    page.wait_for_function("() => typeof agoraFetch === 'function'")
    page.wait_for_timeout(300)
    assert not [url for url in requests if "/api/quota" in url or "/api/council/async/" in url
                or "/api/sessions/" in url], requests
    assert "loading session" not in page.locator("#phase").inner_text()
    assert page.locator("#go").is_enabled()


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
        run_analysis_with(probe.page, "skipR2")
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


def test_retention_preview_cancel_trash_restore_and_record(browser_page):
    """Real browser verifies explicit recovery controls without touching live history."""
    from contextlib import closing
    probe = browser_page
    open_council(probe)
    store = probe.app.runtime.store
    sid = "browser-retention"
    store.db_begin_session(sid, "Should we retain this synthetic decision?")
    store.db_save_response(sid, "sage", "Sage", 1, "Exact quote <script>window.bad=1</script>", 1, 4, 0)
    with closing(store.get_conn()) as conn, conn:
        conn.execute("UPDATE sessions SET status='completed' WHERE id=?", (sid,))
    page = probe.page
    page.goto(probe.app.url + "/sessions")
    page.get_by_role("link", name="Record", exact=True).click()
    page.get_by_role("heading", name="Evidence & dissent").wait_for()
    assert page.locator("blockquote").inner_text() == "Exact quote <script>window.bad=1</script>"
    assert page.evaluate("() => window.bad") is None
    assert page.locator("#response-1").count() == 1
    page.get_by_role("link", name="Retention & trash").click()
    page.get_by_role("button", name="Preview trash").click()
    page.locator("#retention-preview:not([hidden])").wait_for()
    assert store.db_get_session(sid) is not None
    if os.getenv("AGORA_RETENTION_SCREENSHOT"):
        page.screenshot(path=os.environ["AGORA_RETENTION_SCREENSHOT"], full_page=True)
    page.get_by_role("button", name="Cancel", exact=True).click()
    assert page.locator("#retention-preview").is_hidden()
    assert store.db_get_session(sid) is not None
    page.get_by_role("button", name="Preview trash").click()
    page.locator("#retention-preview:not([hidden])").wait_for()
    page.locator("#retention-confirmation").fill("yes")
    page.get_by_role("button", name="Confirm change").click()
    assert "exact confirmation" in page.locator("#retention-status").inner_text()
    assert store.db_get_session(sid) is not None
    page.locator("#retention-confirmation").fill("TRASH " + sid)
    page.get_by_role("button", name="Confirm change").click()
    page.wait_for_function("() => !document.querySelector('button[data-retention-id]')")
    assert store.db_get_session(sid) is None
    page.get_by_role("link", name="Trash", exact=True).click()
    page.get_by_role("button", name="Preview restore").click()
    page.locator("#retention-preview:not([hidden])").wait_for()
    page.locator("#retention-confirmation").fill("RESTORE " + sid)
    page.get_by_role("button", name="Confirm change").click()
    page.wait_for_function("() => !document.querySelector('button[data-retention-id]')")
    assert store.db_get_session(sid)["responses"][0]["text"].startswith("Exact quote")
    page.goto(probe.app.url + "/sessions/" + sid + "/record")
    if os.getenv("AGORA_RECORD_SCREENSHOT"):
        page.screenshot(path=os.environ["AGORA_RECORD_SCREENSHOT"], full_page=True)
    assert not probe.errors and not probe.external
    assert page.evaluate("() => window.__cspViolations") == []
    assert probe.app.fake.chat.completions.calls == []


def test_pasted_and_file_sources_persist_replay_and_render_safely(browser_page):
    probe = browser_page
    open_council(probe)
    page = probe.page
    page.locator("#source-inputs summary").click()
    page.locator("#source-name").fill("Pasted brief")
    page.locator("#source-text").fill("\ufeff\ufeffSOURCE_PASTED: Cedar has eight seats.")
    page.locator("#source-files").set_input_files({"name":"notes.md", "mimeType":"text/markdown", "buffer":b"\xef\xbb\xbf\xef\xbb\xbfSOURCE_FILE: Willow has five seats.\r\n<script>window.sourcePwned=1</script>"})
    page.locator("#template").select_option("research")
    page.locator("#q").fill("Compare source plans")
    run_analysis_with(page, "skipR2")
    page.wait_for_function("() => window._sessionEndSeen === true")
    sid = page.evaluate("() => window._currentSessionId")
    data = probe.app.runtime.store.db_get_session(sid)
    assert data["status"] == "completed" and len(data["sources"]) == 2
    assert data["sources"][1]["filename"] == "notes.md"
    assert "\r" not in data["sources"][1]["text"]
    assert all(not source["text"].startswith("\ufeff") for source in data["sources"])
    for call in data["usage"]["ledger"]:
        assert sum("SOURCE_FILE:" in str(message["content"]) for message in call["request"]["messages"]) == 1
    page.goto(probe.app.url + "/?session=" + sid)
    page.wait_for_function("() => !document.getElementById('source-run').hidden")
    assert data["sources"][0]["id"] in page.locator("#source-run-items").inner_text()
    assert page.locator("#source-run script").count() == 0
    assert page.evaluate("() => window.sourcePwned") is None
    page.goto(probe.app.url + "/sessions/" + sid + "/record")
    assert page.get_by_role("heading", name="Attached sources").is_visible()
    assert data["sources"][0]["sha256"] in page.locator("body").inner_text()
    if os.getenv("AGORA_SOURCES_SCREENSHOT"):
        page.screenshot(path=os.environ["AGORA_SOURCES_SCREENSHOT"], full_page=True)
    assert not probe.external and not probe.errors
    assert page.evaluate("() => window.__cspViolations") == []


def test_pdf_source_requires_preview_and_confirmation_before_run(browser_page):
    from tests.test_pdf_import import _minimal_pdf

    probe = browser_page
    open_council(probe)
    page = probe.page
    page.locator("#source-inputs summary").click()
    page.locator("#pdf-source-file").set_input_files({
        "name": "filing.pdf",
        "mimeType": "application/pdf",
        "buffer": _minimal_pdf(["Registrar filing content", "Second page content"]),
    })
    page.get_by_role("button", name="Preview PDF").click()
    page.locator("#pdf-preview:not([hidden])").wait_for()
    preview_text = page.locator("#pdf-preview-text").input_value()
    assert "[page 1]" in preview_text and "[page 2]" in preview_text
    assert "Registrar filing content" in preview_text
    # What the operator is told about the text they are reviewing, visible beside it.
    claim = page.locator("#pdf-preview-claim")
    assert claim.is_visible()
    assert "not a guarantee of what the page shows" in claim.inner_text()
    assert page.locator("#pdf-preview-text").get_attribute("aria-describedby") == "pdf-preview-claim"
    if os.getenv("AGORA_PDF_PREVIEW_SCREENSHOT"):
        page.locator("#source-inputs").screenshot(path=os.environ["AGORA_PDF_PREVIEW_SCREENSHOT"])
    page.locator("#q").fill("Summarize the filing")
    page.locator("#go").click()
    page.wait_for_function("() => document.getElementById('phase').textContent === 'sources rejected'")
    assert "confirm" in page.locator("#source-status").inner_text().lower()
    assert probe.app.runtime.store.db_list_sessions() == []
    assert probe.app.fake.chat.completions.calls == []

    page.get_by_role("button", name="Use extracted text").click()
    assert page.locator("#pdf-source-file").input_value() == ""
    assert page.locator("#pdf-preview").is_hidden()
    assert page.locator("#pdf-preview-text").input_value() == ""
    assert "original PDF bytes were discarded" in page.locator("#pdf-preview-summary").inner_text()
    run_analysis_with(page, "skipR2")
    page.wait_for_function("() => window._sessionEndSeen === true")
    session_id = page.evaluate("() => window._currentSessionId")
    session = probe.app.runtime.store.db_get_session(session_id)
    assert session["status"] == "completed"
    assert len(session["sources"]) == 1
    assert session["sources"][0]["name"] == "filing.pdf"
    assert session["sources"][0]["filename"] == "filing.txt"
    assert "[page 2]" in session["sources"][0]["text"]
    assert b"%PDF-" not in session["sources"][0]["text"].encode("utf-8")
    assert not probe.errors and not probe.external
    assert page.evaluate("() => window.__cspViolations") == []


def test_bad_source_file_is_rejected_before_launch_and_controls_recover(browser_page):
    probe = browser_page
    open_council(probe)
    page = probe.page
    page.locator("#source-inputs summary").click()
    page.locator("#source-files").set_input_files({"name":"invalid.txt", "mimeType":"text/plain", "buffer":b"\xff\xfe\x00"})
    page.locator("#go").click()
    page.wait_for_function("() => document.getElementById('phase').textContent === 'sources rejected'")
    assert "UTF-8" in page.locator("#source-status").inner_text()
    assert page.locator("#go").is_enabled()
    assert probe.app.runtime.store.db_list_sessions() == []
    assert probe.app.fake.chat.completions.calls == []
    page.get_by_role("button", name="Clear sources").click()
    assert page.locator("#source-files").input_value() == ""
    page.locator("#source-text").fill("invalid\u0085control")
    page.locator("#go").click()
    page.wait_for_function("() => document.getElementById('source-status').textContent.includes('control characters')")
    assert probe.app.runtime.store.db_list_sessions() == []
    assert probe.app.fake.chat.completions.calls == []
    assert not probe.external and not probe.errors


def test_background_source_record_survives_observer_close(browser_page):
    probe = browser_page
    open_council(probe)
    page = probe.page
    page.locator("#source-inputs summary").click()
    page.locator("#source-text").fill("BACKGROUND_SOURCE: Cedar costs 12 credits.")
    page.locator("#bgRun").check()
    run_analysis_with(page, "skipR2")
    page.wait_for_function("() => Boolean(window._currentSessionId)")
    sid = page.evaluate("() => window._currentSessionId")
    page.close()
    restored = probe.context.new_page()
    restored.goto(probe.app.url + "/?session=" + sid)
    restored.wait_for_function("() => !document.getElementById('source-run').hidden")
    assert "BACKGROUND_SOURCE" in restored.locator("#source-run-items pre").text_content()
    assert probe.app.runtime.store.db_get_session(sid)["source_status"] == "captured"
    assert not probe.external


@pytest.mark.parametrize("background", [False, True])
def test_citation_reports_replay_and_open_exact_private_passages(
    browser_page, background
):
    from agora.sources import prepare_sources

    probe = browser_page
    source = prepare_sources(
        [
            {
                "name": "Notes <script>",
                "text": "Price: 12 credits.\n<img src=https://privacy.invalid/pixel onerror=window.pwn=1>",
            }
        ]
    )[0]
    marker = f"[{source['id']}:L1-L2]"
    probe.app.fake.chat.completions.stream_text = (
        "Source-based statement: Price is 12 credits. "
        + marker
        + "\nInvalid [src_0000000000000000:L1-L1]\nInterpretation: candidate plan.\nUncertainty: other terms unknown."
    )
    open_council(probe)
    page = probe.page
    page.locator("#source-inputs summary").click()
    page.locator("#source-name").fill(source["name"])
    page.locator("#source-text").fill(source["text"])
    page.locator("#template").select_option("research")
    if background:
        page.locator("#bgRun").check()
    page.locator("#q").fill("Compare the quoted price")
    run_analysis_with(page, "skipR2")
    page.wait_for_function(
        "() => document.getElementById('citations-scholar').textContent.includes('Citation check: issues')"
    )
    if not background:
        page.wait_for_function("() => window._sessionEndSeen === true")
    open_details(page, "member-details")
    sid = page.evaluate("() => window._currentSessionId")
    citation_box = page.locator("#citations-scholar")
    assert citation_box.locator("a").count() == 1
    assert "1 resolved · 1 invalid" in citation_box.inner_text()
    assert "Claim support and coverage unchecked" in citation_box.inner_text()
    live_href = citation_box.locator("a").get_attribute("href")
    # Exported source text/quotes remain literal Markdown code blocks.
    unsafe_export_images = page.evaluate(
        """async sid => {
      const text = await (await agoraFetch('/api/sessions/' + sid + '/export.md')).text();
      return new DOMParser().parseFromString(marked.parse(text), 'text/html').querySelectorAll('img').length;
    }""",
        sid,
    )
    assert unsafe_export_images == 0
    stored = probe.app.runtime.store.db_get_session(sid)
    assert stored["responses"][0]["citations"]["status"] == "issues"
    if not background and os.getenv("AGORA_CITATION_SCREENSHOT"):
        page.screenshot(path=os.environ["AGORA_CITATION_SCREENSHOT"], full_page=True)
    page.goto(probe.app.url + "/?session=" + sid)
    page.wait_for_function(
        "() => document.getElementById('citations-scholar').textContent.includes('Citation check: issues')"
    )
    open_details(page, "member-details")
    assert page.locator("#citations-scholar a").get_attribute("href") == live_href
    page.locator("#citations-scholar a").click()
    page.get_by_role("heading", name="Source passage", exact=True).wait_for()
    assert page.locator(".source-lines li").count() == 2
    assert (
        page.locator(".source-lines li").nth(1).inner_text()
        == source["text"].split("\n")[1]
    )
    assert page.locator(".source-lines img").count() == 0
    assert page.evaluate("() => window.pwn") is None
    assert (
        "claim support and factual truth are unchecked"
        in page.locator("body").inner_text()
    )
    if not background and os.getenv("AGORA_PASSAGE_SCREENSHOT"):
        page.screenshot(path=os.environ["AGORA_PASSAGE_SCREENSHOT"], full_page=True)
    page.get_by_role("link", name="Full source in decision record").click()
    assert page.locator("a.source-reference").first.get_attribute("href") == live_href
    assert "Invalid reference: unknown_source" in page.locator("body").inner_text()
    assert not probe.errors and not probe.external
    assert page.evaluate("() => window.__cspViolations") == []


def test_model_authored_citation_links_cannot_replace_validated_controls(browser_page):
    probe = browser_page
    probe.app.fake.chat.completions.stream_text = "[src_0000000000000000:L1-L1](https://privacy.invalid/fake) [generic](https://example.com/docs)"
    open_council(probe)
    page = probe.page
    page.locator("#template").select_option("research")
    run_analysis_with(page, "skipR2")
    page.wait_for_function("() => window._sessionEndSeen === true")
    assert page.locator('.card .body a[href*="privacy.invalid"]').count() == 0
    assert page.locator('.card .body a[href="https://example.com/docs"]').count() > 0
    assert page.locator(".citations .source-reference").count() == 0
    assert not probe.external and not probe.errors


def test_deadline_updates_live_partial_citation_badge_from_terminal_projection(
    browser_page,
):
    import asyncio
    from agora.sources import prepare_sources
    from tests.conftest import _Chunk

    probe = browser_page
    source = prepare_sources([{"name": "Note", "text": "Retained evidence."}])[0]
    original = probe.app.fake.chat.completions.create

    async def stalled():
        yield _Chunk(content=f"Retained [{source['id']}:L1-L1]")
        await asyncio.Event().wait()

    async def create(**kwargs):
        return stalled() if kwargs.get("stream") else await original(**kwargs)

    probe.app.fake.chat.completions.create = create
    probe.app.runtime.SESSION_TIMEOUT = 0.4
    probe.app.runtime.HEARTBEAT_INTERVAL = 0.02
    open_council(probe)
    page = probe.page
    page.locator("#source-inputs summary").click()
    page.locator("#source-text").fill(source["text"])
    page.locator("#template").select_option("research")
    run_analysis_with(page, "skipR2")
    page.wait_for_function("() => window._sessionEndSeen === true")
    open_details(page, "member-details")
    assert "Citation check: checked" in page.locator("#citations-scholar").inner_text()
    assert "cancelled" in page.locator("#status-scholar").text_content()
    assert "Retained" in page.locator("#body-scholar").inner_text()
    assert page.locator("#citations-scholar a").count() == 1
    sid = page.evaluate("() => window._currentSessionId")
    page.goto(probe.app.url + "/?session=" + sid)
    page.wait_for_function(
        "() => document.getElementById('citations-scholar').textContent.includes('Citation check: checked')"
    )
    assert page.locator("#citations-scholar a").count() == 1
    assert not probe.errors and not probe.external


def test_skipped_round2_keeps_round1_answer_and_matching_references(browser_page):
    from agora.sources import prepare_sources

    probe = browser_page
    source = prepare_sources([{"name": "Note", "text": "Retained evidence."}])[0]
    probe.app.fake.chat.completions.stream_text = (
        f"Round one evidence [{source['id']}:L1-L1]"
    )
    open_council(probe)
    page = probe.page
    page.locator("#source-inputs summary").click()
    page.locator("#source-text").fill(source["text"])
    page.locator("#budget").fill("25")
    # 7 classifier + 3*5 round1 + 5 moderator reaches 27; round2 is skipped.
    run_analysis_with(page, "skipVote")
    page.wait_for_function("() => window._sessionEndSeen === true")
    open_details(page, "member-details")
    sid = page.evaluate("() => window._currentSessionId")
    saved = probe.app.runtime.store.db_get_session(sid)
    assert any(r["round"] == 2 and r["status"] == "skipped" for r in saved["responses"])
    assert "Round one evidence" in page.locator("#body-sage").inner_text()
    assert page.locator("#citations-sage a").count() == 1
    page.goto(probe.app.url + "/?session=" + sid)
    page.wait_for_function(
        "() => document.getElementById('citations-sage').textContent.includes('Citation check: checked')"
    )
    open_details(page, "member-details")
    assert "Round one evidence" in page.locator("#body-sage").inner_text()
    assert page.locator("#citations-sage a").count() == 1
