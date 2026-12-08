"""Cross-feature smoke: fictional PDF to a reader-reviewed decision, without live inference."""
import json
import re
from pathlib import Path

from playwright.sync_api import expect

from agora.pdf import extract_pdf_text
from tests.browser.conftest import open_council
from tests.browser.test_answer_workspace import assert_local_page, capture
from tests.test_pdf_import import _minimal_pdf


def test_mica_ridge_pdf_answer_to_reviewed_worksheet(browser_page):
    probe = browser_page
    page = probe.page
    packet = json.loads((Path(__file__).resolve().parents[2] /
                         "evaluation/energy_ma_cases_v1.json").read_text())["cases"][0]
    assert packet["case_id"] == "ema-screen-01"
    pdf = _minimal_pdf([source["text"] for source in packet["sources"]])
    extracted = extract_pdf_text(pdf)
    lines = extracted["text"].splitlines()
    value_line = next(i for i, line in enumerate(lines, start=1) if "USD 120 million" in line)
    source_id = "src_" + extracted["text_sha256"][:16]
    probe.app.fake.chat.completions.stream_text = (
        f"The announced cash price is USD 410 million [{source_id}:L{value_line}-L{value_line}]."
    )

    open_council(probe)
    page.locator("#source-inputs summary").click()
    page.locator("#pdf-source-file").set_input_files({
        "name": "mica-ridge.pdf", "mimeType": "application/pdf", "buffer": pdf,
    })
    page.locator("#pdf-preview-button").click()
    expect(page.locator("#pdf-preview-text")).to_have_value(re.compile("USD 120 million"))
    assert not probe.app.fake.chat.completions.calls
    page.locator("#pdf-confirm-button").click()
    page.locator("#q").fill(packet["question"])
    page.locator("#run-options summary").click()
    page.locator("#skipR2").check()
    page.locator("#skipVote").check()
    page.locator("#go").click()
    page.wait_for_function("() => window._sessionEndSeen === true")
    expect(page.locator("#answer-content")).to_contain_text("410 million")
    expect(page.locator("#answer-citations .source-reference")).to_have_count(1)
    assert_local_page(probe)
    session_id = page.evaluate("window._currentSessionId")
    page.locator("#worksheet-link").click()
    expect(page).to_have_url(probe.app.url + f"/sessions/{session_id}/worksheet")
    page.locator("#worksheet-decision").fill("Keep cash consideration and enterprise value in separate tracker fields.")
    page.locator("#worksheet-add").click()
    page.locator("[data-field=label]").last.fill("Cash consideration")
    page.locator("[data-field=statement]").last.fill("USD 410 million")
    page.locator("[data-field=source_id]").last.select_option(source_id)
    page.locator("[data-field=start_line]").last.fill(str(value_line))
    page.locator("[data-field=end_line]").last.fill(str(value_line))
    page.locator("[data-field=qualification]").last.fill("The enterprise value includes project debt.")
    page.locator("[data-field=review_status]").last.select_option("supported")
    page.locator("#worksheet-save").click()
    expect(page.locator("#worksheet-status")).to_have_text(re.compile(r"^Saved revision 1\."))
    page.reload()
    expect(page.locator("[data-field=statement]").last).to_have_value("USD 410 million")
    expect(page.locator("[data-field=source_id]").last).to_have_value(source_id)
    expect(page.locator("[data-field=review_status]").last).to_have_value("supported")
    assert_local_page(probe)
    capture(page, "mica-ridge-decision-worksheet")
    export = probe.context.request.get(probe.app.url + f"/api/sessions/{session_id}/export.md")
    assert export.ok
    assert "Cash consideration" in export.text()
    assert "The enterprise value includes project debt." in export.text()
