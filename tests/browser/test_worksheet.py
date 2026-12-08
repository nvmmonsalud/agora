"""Source-linked worksheet editing in the disposable local browser application."""
import os
from pathlib import Path

import pytest

from tests.browser.conftest import open_council
from tests.test_worksheet import seed


@pytest.mark.parametrize("width", [375, 1440])
def test_reader_worksheet_edit_reopen_passage_and_export(browser_page, width):
    probe = browser_page
    page = probe.page
    page.set_viewport_size({"width": width, "height": 1000})
    open_council(probe)
    seed(probe.app.runtime.store)
    page.goto(probe.app.url + "/?session=worksheet")
    page.locator("#worksheet-link").click()
    page.wait_for_url("**/sessions/worksheet/worksheet")
    page.locator("#worksheet-add").click()
    row = page.locator(".worksheet-row")
    row.locator('[data-field="kind"]').select_option("value")
    row.locator('[data-field="label"]').fill("Cash price")
    row.locator('[data-field="statement"]').fill("USD 410m <script>window.worksheetPwned=1</script>")
    row.locator('[data-field="source_id"]').select_option(index=1)
    row.locator('[data-field="end_line"]').fill("2")
    row.locator('[data-field="qualification"]').fill("Closing adjustments apply.")
    row.locator('[data-field="review_status"]').select_option("qualified")
    page.locator("#worksheet-decision").fill("Verify adjustments before deciding.")
    page.locator("#worksheet-save").click()
    page.wait_for_function("() => document.getElementById('worksheet-status').textContent.includes('Saved revision 1')")
    assert "Subject to closing adjustments." in row.locator(".worksheet-passage").inner_text()
    page.reload()
    page.wait_for_function("() => document.getElementById('worksheet-status').textContent.includes('Revision 1')")
    row = page.locator(".worksheet-row")
    assert row.locator('[data-field="label"]').input_value() == "Cash price"
    assert row.locator('[data-field="review_status"]').input_value() == "qualified"
    assert page.locator("#worksheet-decision").input_value() == "Verify adjustments before deciding."
    assert page.evaluate("window.worksheetPwned") is None
    with page.expect_download() as download:
        page.get_by_role("link", name="Export worksheet Markdown").click()
    text = Path(download.value.path()).read_text()
    assert "USD 410m" in text and "Reader review: qualified" in text
    row.locator(".worksheet-passage a").click()
    page.wait_for_url("**/sources/**")
    assert "Subject to closing adjustments." in page.locator("main").inner_text()
    assert probe.errors == [] and probe.external == []
    assert page.evaluate("window.__cspViolations") == []
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    page.go_back()
    page.wait_for_selector(".worksheet-row")
    directory = os.getenv("AGORA_WORKSHEET_SCREENSHOT_DIR")
    if directory:
        target = Path(directory)
        target.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(target / (f"worksheet-{width}.png")), full_page=True)


def test_reader_conflict_preserves_unsaved_edits(browser_page):
    probe = browser_page
    page = probe.page
    open_council(probe)
    seed(probe.app.runtime.store, sources=False)
    page.goto(probe.app.url + "/sessions/worksheet/worksheet")
    page.locator("#worksheet-add").click()
    page.locator('[data-field="label"]').fill("Draft note")
    page.locator('[data-field="statement"]').fill("My unsaved claim")
    page.locator("#worksheet-decision").fill("My local decision")
    capability = probe.context.request.get(probe.app.url + "/api/local-capability", headers={"X-Agora-Bootstrap": "1"}).json()["token"]
    saved = probe.context.request.put(probe.app.url + "/api/sessions/worksheet/worksheet", headers={"X-Agora-Capability": capability}, data={"version": 0, "decision": "Other tab", "rows": []})
    assert saved.status == 200
    page.locator("#worksheet-save").click()
    page.wait_for_function("() => document.getElementById('worksheet-status').textContent.includes('Copy them before reopening')")
    assert page.locator('[data-field="statement"]').input_value() == "My unsaved claim"
    assert page.locator("#worksheet-decision").input_value() == "My local decision"
    assert page.locator("#worksheet-save").is_enabled()
    assert probe.context.request.get(probe.app.url + "/api/sessions/worksheet/worksheet").json()["decision"] == "Other tab"
    assert probe.errors == [] and probe.external == []
    assert page.evaluate("window.__cspViolations") == []
