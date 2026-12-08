"""Answer-first journeys using only the disposable fake-provider application."""
import os
from pathlib import Path

import pytest

from tests.browser.conftest import open_council


def assert_local_page(probe):
    assert probe.errors == [] and probe.external == []
    assert probe.page.evaluate("window.__cspViolations") == []
    assert probe.page.evaluate(
        "document.documentElement.scrollWidth <= window.innerWidth + 1"
    ), "The viewport must not overflow horizontally"


def capture(page, name):
    directory = os.getenv("AGORA_ANSWER_SCREENSHOT_DIR")
    if directory:
        target = Path(directory)
        target.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(target / (name + ".png")), full_page=True)


@pytest.mark.parametrize("width", [375, 768, 1440])
def test_answer_first_workspace_responsive_sourced_completion(browser_page, width):
    from agora.sources import prepare_sources

    probe = browser_page
    page = probe.page
    page.set_viewport_size({"width": width, "height": 1000})
    open_council(probe)
    assert page.get_by_role("button", name="Run analysis", exact=True).is_visible()
    assert page.locator("#member-details").evaluate("el => !el.open")
    assert not page.locator("#answer-workspace").is_visible()
    assert page.locator("#participant-roster").inner_text().strip()
    assert page.locator("#grid .card:visible").count() == 0
    assert page.locator("a button").count() == 0
    assert page.locator('label[for="q"]').is_visible()
    assert page.locator('label[for="budget"]').is_visible()
    assert_local_page(probe)
    capture(page, f"initial-{width}")

    source = prepare_sources([{"name": "Planning brief", "text": "Cedar has eight seats."}])[0]
    probe.app.fake.chat.completions.stream_text = (
        f"Cedar offers eight seats [{source['id']}:L1-L1].\n\n"
        "Check the assumptions before choosing a plan."
    )
    page.locator("#source-inputs summary").click()
    page.locator("#source-name").fill(source["name"])
    page.locator("#source-text").fill(source["text"])
    page.locator("#template").select_option("research")
    assert page.locator("#participant-roster .participant").count() == 3
    page.locator("#council-runtime summary").click()
    assert page.locator("#council-models li").count() == 3
    assert "Injected client" in page.locator("#council-profile").inner_text()
    assert "nvidia/nemotron-3-ultra-550b-a55b:free" in page.locator("#council-models").inner_text()
    page.locator("#council-runtime summary").click()
    page.locator("#q").fill("Which plan fits the source brief?")
    page.locator("#go").click()
    page.wait_for_function("() => window._sessionEndSeen === true")
    assert page.locator("#answer-workspace").is_visible()
    assert "Cedar offers eight seats" in page.locator("#answer-content").inner_text()
    assert "Completed" in page.locator("#answer-status").inner_text()
    assert "test fault line" in page.locator("#answer-dissent").inner_text()
    assert "not factual truth" in page.locator("#answer-caveat").inner_text()
    assert "Claim support and coverage unchecked" in page.locator("#answer-citations").inner_text()
    assert page.locator("#answer-citations .source-reference").count() == 1
    assert page.locator("#source-run").is_visible()
    assert page.locator("#source-inputs").evaluate("el => !el.open")
    assert page.locator("#source-text").input_value() == source["text"]
    assert page.locator("#participant-roster .participant").count() == 3
    assert page.get_by_role("link", name="Read council answer", exact=True).is_visible()
    assert page.locator("#member-details").evaluate("el => !el.open")
    assert page.locator("#technical-details").evaluate("el => !el.open")
    assert page.evaluate("""() => document.getElementById('answer-workspace')
        .compareDocumentPosition(document.getElementById('member-details')) & Node.DOCUMENT_POSITION_FOLLOWING""")
    assert page.locator("#answer-content").evaluate("el => getComputedStyle(el).fontSize") == "16px"
    assert_local_page(probe)
    capture(page, f"completed-{width}")
    page.get_by_role("link", name="Read council answer", exact=True).click()
    assert page.locator("#answer-workspace").evaluate("el => el === document.activeElement")
    sid = page.evaluate("window._currentSessionId")
    page.goto(probe.app.url + "/?session=" + sid)
    page.wait_for_function("() => document.getElementById('answer-content').textContent.includes('Cedar offers')")
    assert page.locator("#answer-citations .source-reference").count() == 1
    assert "test fault line" in page.locator("#answer-dissent").inner_text()
    saved_roster = page.locator("#council-models").text_content()
    calls = len(probe.app.fake.chat.completions.calls)
    page.locator("#template").select_option("code-review")
    assert page.locator("#next-council").is_visible()
    assert page.locator("#next-council li").count() == 4
    assert "The Architect" in page.locator("#next-council").inner_text()
    assert page.locator("#council-models").text_content() == saved_roster
    assert len(probe.app.fake.chat.completions.calls) == calls
    assert_local_page(probe)


def test_options_do_not_launch_and_error_keeps_inputs_visible(browser_page):
    probe = browser_page
    page = probe.page
    open_council(probe)
    page.locator("#run-options summary").click()
    for option in ("forceAll", "skipR2", "skipVote"):
        page.locator("#" + option).check()
    assert probe.app.fake.chat.completions.calls == []
    assert probe.app.runtime.store.db_list_sessions() == []
    page.locator("#q").fill("")
    page.locator("#go").click()
    assert page.locator("#run-feedback").is_visible()
    assert "Enter a question" in page.locator("#run-feedback").inner_text()
    page.locator("#q").fill("Keep this question after a failure")
    page.locator("#budget").fill("1500")
    page.route("**/api/council", lambda route: route.fulfill(
        status=422, content_type="application/json", body='{"detail":"Test request rejected"}'
    ))
    page.locator("#go").click()
    page.wait_for_function("() => document.getElementById('run-feedback').textContent.includes('Test request rejected')")
    assert page.locator("#run-feedback").is_visible()
    assert page.locator("#q").input_value() == "Keep this question after a failure"
    assert page.locator("#budget").input_value() == "1500"
    assert all(page.locator("#" + option).is_checked() for option in ("forceAll", "skipR2", "skipVote"))
    assert page.locator("#go").is_enabled()
    assert probe.app.fake.chat.completions.calls == []
    assert_local_page(probe)


def test_question_shortcut_and_detail_shortcuts(browser_page):
    probe = browser_page
    page = probe.page
    open_council(probe)
    page.locator("#template").select_option("research")
    page.locator("#run-options summary").click()
    page.locator("#skipR2").check()
    page.locator("#q").fill("Run from the keyboard")
    page.locator("#q").press("Control+Enter")
    page.wait_for_function("() => window._sessionEndSeen === true")
    page.locator("#q").blur()
    page.locator("body").press("2")
    assert page.locator("#member-details").evaluate("el => el.open")
    assert page.locator("#card-scholar").evaluate("el => el === document.activeElement")
    page.locator("body").press("v")
    assert page.locator("#technical-details").evaluate("el => el.open")
    assert_local_page(probe)


def test_default_unsourced_run_keeps_completed_council_answer(browser_page):
    probe = browser_page
    page = probe.page
    open_council(probe)
    probe.app.fake.chat.completions.stream_text = "A useful council synthesis without sources."
    page.locator("#go").click()
    page.wait_for_function("() => window._sessionEndSeen === true")
    assert "useful council synthesis" in page.locator("#answer-content").inner_text()
    label = page.locator("#answer-status").inner_text()
    assert "Completed" in label and "answer completed" in label
    assert "unavailable" not in label
    assert page.locator("#record-link").get_attribute("target") is None
    page.locator("#record-link").click()
    page.get_by_role("heading", name="Evidence & dissent", exact=True).wait_for(state="visible")
    assert_local_page(probe)


def test_workspace_and_secondary_shells_at_two_hundred_percent_zoom(browser_page):
    probe = browser_page
    page = probe.page
    open_council(probe)
    for path in ("/", "/sessions", "/stats", "/retention"):
        page.goto(probe.app.url + path)
        page.evaluate("document.documentElement.style.zoom = '2'")
        assert page.locator("h1").is_visible()
        assert_local_page(probe)
    capture(page, "retention-zoom-200")


@pytest.mark.parametrize("background", [False, True])
def test_stop_observation_has_truthful_foreground_and_background_semantics(browser_page, background):
    import asyncio
    import threading
    import time
    from tests.conftest import _Chunk

    probe = browser_page
    page = probe.page
    release = threading.Event()
    original = probe.app.fake.chat.completions.create

    async def stalled_stream():
        yield _Chunk(content="Partial prefix while the provider is working.")
        while not release.is_set():
            await asyncio.sleep(0.02)

    async def create(**kwargs):
        return stalled_stream() if kwargs.get("stream") else await original(**kwargs)

    probe.app.fake.chat.completions.create = create
    try:
        open_council(probe)
        page.locator("#template").select_option("research")
        page.locator("#run-options summary").click()
        page.locator("#skipR2").check()
        page.locator("#bgRun").set_checked(background)
        page.locator("#go").click()
        page.wait_for_function("() => Boolean(window._currentSessionId)")
        sid = page.evaluate("window._currentSessionId")
        if background:
            # Reopening must still offer observation control when the composer
            # checkbox starts unchecked in the new page.
            page.goto(probe.app.url + "/?session=" + sid)
            page.get_by_role("button", name="Stop watching", exact=True).wait_for()
            assert not page.locator("#bgRun").is_checked()
        else:
            page.wait_for_function("() => document.getElementById('body-scholar').textContent.includes('Partial prefix')")
        page.locator("#stop-run").click()
        page.wait_for_function("() => !document.getElementById('go').disabled")
        feedback = page.locator("#run-feedback").inner_text()
        if background:
            assert "continues running" in feedback
            assert probe.app.runtime.store.db_get_session(sid)["status"] in ("queued", "running")
            release.set()
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline:
                if probe.app.runtime.store.db_get_session(sid)["status"] == "completed":
                    break
                time.sleep(0.02)
            assert probe.app.runtime.store.db_get_session(sid)["status"] == "completed"
            assert "continues running" in page.locator("#run-feedback").inner_text()
        else:
            assert "Cancellation requested" in feedback and "not confirmed" in feedback
            assert "complete" not in page.locator("#phase").inner_text()
            assert "Partial prefix" in page.locator("#body-scholar").text_content()
        assert_local_page(probe)
    finally:
        release.set()


@pytest.mark.parametrize("live_agora", ["free_walkthrough"], indirect=True)
def test_walkthrough_profile_refusals_and_text_only_control_survive_reopen(browser_page):
    probe = browser_page
    page = probe.page
    page.set_viewport_size({"width": 375, "height": 900})
    open_council(probe)
    image_button = page.get_by_role("button", name="Text-only council")
    assert image_button.is_disabled()
    page.locator("#council-runtime summary").click()
    assert "Free walkthrough" in page.locator("#council-profile").inner_text()
    assert "upstage/solar-mini-4-5:free" in page.locator("#council-models").inner_text()
    page.locator("#run-options summary").click()
    page.locator("#skipR2").check()
    page.locator("#skipVote").check()
    page.locator("#go").click()
    page.wait_for_function("() => window._sessionEndSeen === true")
    assert image_button.is_disabled()
    assert "0 inference attempts submitted to the injected client" in page.locator("#council-attempts").inner_text()
    assert "openrouter" in page.locator("#council-contributions").inner_text()
    assert "Inference skipped" in page.locator("#council-contributions").inner_text()
    assert "Dissent unassessed" in page.locator("#answer-dissent").inner_text()
    assert probe.app.fake.chat.completions.calls == []
    capture(page, "walkthrough-refusals-375")

    sid = page.evaluate("window._currentSessionId")
    page.goto(probe.app.url + "/?session=" + sid)
    page.wait_for_function("""() => document.getElementById('council-attempts')
        .textContent.includes('0 inference attempts')""")
    page.locator("#council-runtime summary").click()
    assert image_button.is_disabled()
    assert "foreground" in page.locator("#council-profile").inner_text()
    assert "Inference skipped" in page.locator("#council-contributions").inner_text()
    assert "Dissent unassessed" in page.locator("#answer-dissent").inner_text()
    assert_local_page(probe)
