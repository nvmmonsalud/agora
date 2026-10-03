"""The UI lives inside a Python string, so a broken template literal breaks the
whole app with every Python test still green. Parse it with node instead.

Skipped automatically if node is unavailable — this is a safety net, not a
build dependency.
"""
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

NODE = shutil.which("node")


def _inline_script() -> str:
    """Pull the app's own <script> body out of the served HTML."""
    import app

    blocks = re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", app.HTML, re.S)
    assert blocks, "no inline <script> block found in the served HTML"
    return max(blocks, key=len)


def test_inline_script_exists_and_is_large():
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
