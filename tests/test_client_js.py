"""Check the canonical self-hosted client script and its rendering contracts.

Node parses the exact asset referenced by served HTML. Behavioral tests execute
that same asset with fake providers; actual DOM sanitizer checks run in browser.
"""
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

NODE = shutil.which("node")


def _inline_script() -> str:
    """Read the exact local script referenced by the served page."""
    import app
    from agora.browser import STATIC_ROOT

    assert '<script src="/static/agora.js" defer></script>' in app.HTML
    return (STATIC_ROOT / "agora.js").read_text(encoding="utf-8")



def test_shipped_script_exists_and_is_large():
    js = _inline_script()
    assert len(js) > 2000, "the client script looks truncated"
    assert "</script>" not in js, "an unbalanced </script> would break the page"


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_client_javascript_parses():
    js = _inline_script()

    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as fh:
        fh.write(js)
        path = fh.name
    try:
        proc = subprocess.run([NODE, "--check", path],
                              capture_output=True, text=True, timeout=30)
    finally:
        Path(path).unlink(missing_ok=True)

    assert proc.returncode == 0, f"client JS has a syntax error:\n{proc.stderr}"


def test_client_escapes_model_output_in_the_vote_panel():
    """Model output must never reach innerHTML unescaped.

    Note: textContent assignments are safe and deliberately NOT flagged — the
    check is per-line against innerHTML only, so `textContent = ...${evt.reason}`
    is fine while `innerHTML = ...${evt.reason}` is not.
    """
    js = _inline_script()

    assert "function esc(" in js
    assert "esc(nameOf(" in js, "vote panel should render names via esc()"
    assert "esc(evt.fault_line)" in js

    tainted = ("evt.reason", "evt.error", "evt.fault_line", "evt.text", "evt.raw")
    for line in js.splitlines():
        if "innerHTML" not in line:
            continue
        for field in tainted:
            if "${" + field + "}" in line:
                assert "esc(" in line, (
                    f"unescaped model output written via innerHTML: {line.strip()}"
                )


# --------------------------------------------------------------- liveness

def test_client_renders_the_rate_limit_waiting_event():
    """The backend has always emitted `waiting`; the client silently dropped it,
    so a 429 retry looked identical to a hang."""
    js = _inline_script()
    assert 'evt.type === "waiting"' in js
    assert "rate-limited" in js
    assert "retry_in" in js


def test_client_shows_a_live_elapsed_timer():
    """A static 'speaking...' across a 130s arbiter cold start reads as broken."""
    js = _inline_script()
    assert "setInterval(" in js
    assert "working" in js
    assert "cold start" in js


def test_client_records_and_shows_time_to_first_token():
    js = _inline_script()
    assert "TTFT" in js


def test_client_shows_a_phase_indicator():
    import app

    assert 'id="phase"' in app.HTML
    js = _inline_script()
    assert "function setPhase(" in js
    for phase in ("classifying", "round 1", "voting", "round 2", "synthesis"):
        assert phase in js, f"phase label missing: {phase}"


def test_timer_state_is_cleared_between_runs():
    js = _inline_script()
    assert "delete STARTED_AT" in js or "STARTED_AT = {}" in js


def test_convergence_panel_is_honest_about_the_scale():
    """A single judge's absolute 0-100 score is uncalibrated; only the direction
    is defensible. The UI must not oversell the number."""
    js = _inline_script()
    for label in ("converged", "diverged", "little movement"):
        assert label in js, f"missing verdict label: {label}"
    assert "DIRECTION" in js or "direction" in js
    assert "not calibrated" in js


def test_finished_cards_stay_legible():
    """`.card` is opacity 0.4 until it goes active; removing `active` on done
    therefore faded every completed card, so a finished run looked washed out."""
    import app

    from agora.browser import STATIC_ROOT
    assert ".card.done" in (STATIC_ROOT / "agora.css").read_text()
    js = _inline_script()
    assert 'classList.add("done")' in js


def test_markdown_is_sanitized_when_replaying_a_stored_session():
    """A background run's text comes back from SQLite and must go through the
    same sanitizer as the streamed path."""
    js = _inline_script()
    assert "renderMarkdown(r.text)" in js
    assert "DOMPurify.sanitize(marked.parse(text" in js


def test_client_shows_a_session_footprint():
    """What the deliberation cost, in the units the free tier meters."""
    import app

    assert 'id="footprint"' in app.HTML
    js = _inline_script()
    assert "/api/quota" in js
    assert "_sessTokens" in js and "_sessCalls" in js


def test_client_has_a_convergence_panel():
    import app

    assert 'id="consensus-panel"' in app.HTML
    js = _inline_script()
    assert 'evt.type === "consensus"' in js
    assert "agreement_before" in js and "agreement_after" in js


def test_client_handles_the_new_tally_shape():
    js = _inline_script()
    for key in ("plurality", "matrix", "borda", "n_voters"):
        assert key in js, f"tally renderer ignores {key}"
    assert "No clear consensus" in js, "ties must be surfaced, not hidden"
