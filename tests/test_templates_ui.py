"""P3: the curated council templates are fully built but unreachable from the UI.

`/api/templates` and `/api/council/from-template` have existed since Phase 6 with
zero client callers — the only template session in the live database came from a
hand-written curl. For a demo, "here are 5 domain councils" is a stronger story
than "one generic council", and the work is already done.
"""
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

CURATED = {"code-review", "essay-grade", "trip-plan", "decision-help", "research"}


def _js() -> str:
    """Read the exact local script referenced by the served page."""
    from agora.browser import STATIC_ROOT
    from agora.ui import HTML

    assert '<script src="/static/agora.js" defer></script>' in HTML
    return (STATIC_ROOT / "agora.js").read_text(encoding="utf-8")



def test_template_catalogue_endpoint_lists_the_curated_councils(fake_client):
    from tests.conftest import authorized_client

    from tests.conftest import api

    with authorized_client(api) as client:
        r = client.get("/api/templates")

    assert r.status_code == 200
    templates = r.json()["templates"]
    assert CURATED <= {t["id"] for t in templates}
    for t in templates:
        assert t["name"] and t["emoji"] and t["description"]
        assert t["members"], f"{t['id']} has no members"


def test_catalogue_ships_persona_details_for_the_picker(fake_client):
    """The picker re-skins cards on selection, so it needs names/emoji/roles —
    sending only ids would force a second round-trip or a silent no-op."""
    from tests.conftest import authorized_client

    from tests.conftest import api

    with authorized_client(api) as client:
        templates = client.get("/api/templates").json()["templates"]

    for t in templates:
        for m in t["members"]:
            assert set(m) >= {"id", "name", "emoji", "role"}, (t["id"], m)
            assert all(m.values()), (t["id"], m)


def test_picker_re_skins_cards_on_selection():
    import re

    from tests.test_client_js import _inline_script
    js = _inline_script()
    assert "function applyCouncilSkin(" in js
    assert "applyCouncilSkin(t" in js, "change handler must apply the skin"
    assert "applyCouncilSkin(null)" in js, "reset must restore the base council"


def test_template_picker_is_in_the_served_ui():
    from agora.ui import HTML

    assert 'id="template"' in HTML, "no template selector in the UI"
    assert "template-desc" in HTML, "no place to describe the chosen template"


def test_client_loads_the_template_catalogue():
    js = _js()
    assert "/api/templates" in js, "the UI never fetches the catalogue"


def test_client_routes_template_runs_to_the_template_endpoint():
    js = _js()
    assert "/api/council/from-template" in js, (
        "choosing a template must not silently fall back to /api/council"
    )
    assert "template_id" in js or "template:" in js or "template," in js


def test_template_choice_preserves_the_other_options():
    """A template run must still honour skip-vote / skip-R2 / budget."""
    js = _js()
    body_block = js[js.find("from-template") - 1500: js.find("from-template") + 500]
    for key in ("skip_vote", "skip_round2", "max_session_tokens"):
        assert key in body_block, f"{key} would be dropped on a template run"


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_client_js_still_parses_with_the_picker():
    js = _js()
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as fh:
        fh.write(js)
        path = fh.name
    try:
        proc = subprocess.run(["node", "--check", path], capture_output=True,
                              text=True, timeout=30)
    finally:
        Path(path).unlink(missing_ok=True)
    assert proc.returncode == 0, proc.stderr
