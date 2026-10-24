"""M1.2: behavioral client tests for outcome-aware background dispatch.

The UI lives in the canonical self-hosted ``agora/static/agora.js``, so source assertions alone
cannot prove the background path dispatches correctly — the Phase-6 client
posted template runs to the foreground endpoint and treated stream EOF as
success while every source assertion stayed green.

These tests EXECUTE the real shipped script inside Node's ``vm`` with a
stubbed DOM, virtual timers and a scripted fake API (no network, no models,
no credentials). Each test is one scenario from ``tests/node/ui_behavior.js``
and fails loudly with the collected evidence when the UI misbehaves.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

NODE = shutil.which("node")
ROOT = Path(__file__).resolve().parents[1]
HARNESS = ROOT / "tests" / "node" / "ui_behavior.js"

requires_node = pytest.mark.skipif(NODE is None, reason="node not installed")


def _inline_script() -> str:
    """Read the exact local script referenced by the served page."""
    import app
    from agora.browser import STATIC_ROOT

    assert '<script src="/static/agora.js" defer></script>' in app.HTML
    return (STATIC_ROOT / "agora.js").read_text(encoding="utf-8")



@pytest.fixture(scope="module")
def ui_script(tmp_path_factory):
    if NODE is None:
        pytest.skip("node not installed")
    assert HARNESS.exists(), f"behavior harness missing: {HARNESS}"
    path = tmp_path_factory.mktemp("m12-ui") / "agora-ui.js"
    path.write_text(_inline_script(), encoding="utf-8")
    return path


def _run_scenario(name: str, script_path: Path) -> dict:
    assert NODE is not None
    proc = subprocess.run(
        [NODE, str(HARNESS), str(script_path), name],
        capture_output=True, text=True, timeout=90,
        cwd=str(ROOT),
    )
    payload = None
    for line in proc.stdout.splitlines():
        line = line.strip()
        if line.startswith("{") and '"scenarios"' in line:
            payload = json.loads(line)
    assert payload, (
        f"harness produced no result for {name}\n"
        f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
    )
    return payload["scenarios"][0]


def _assert_scenario(name: str, script_path: Path) -> dict:
    result = _run_scenario(name, script_path)
    failures = result.get("failures") or []
    evidence = json.dumps(result.get("evidence") or {}, indent=2, default=str)
    assert result.get("passed"), (
        f"{name} failed:\n  - " + "\n  - ".join(failures) + f"\nevidence:\n{evidence}"
    )
    return result


# ------------------------------------------------------- background dispatch

@requires_node
def test_background_default_posts_to_the_async_endpoint(ui_script):
    """Auto-routed background runs must queue via /api/council/async — not by
    streaming /api/council and hoping."""
    result = _assert_scenario("bg_default_dispatch", ui_script)
    post = result["evidence"]["posts"][0]
    assert post["path"] == "/api/council/async"
    assert "template_id" not in post["body"]


@requires_node
def test_background_template_carries_template_id_to_async(ui_script):
    """A curated council in background mode must travel as body.template_id on
    /api/council/async, never to the foreground from-template endpoint."""
    result = _assert_scenario("bg_template_dispatch", ui_script)
    post = result["evidence"]["posts"][0]
    assert post["path"] == "/api/council/async"
    assert post["body"]["template_id"] == "research"


# ------------------------------------------------------- status-aware polling

@requires_node
def test_background_queued_running_completed_render(ui_script):
    result = _assert_scenario("bg_queued_running_completed", ui_script)
    log = result["evidence"]["phaseLog"]
    assert any(p.startswith("background · queued") for p in log)
    assert any(p.startswith("background · running") for p in log)
    assert result["evidence"]["phase"] == "complete (background)"


@requires_node
def test_background_partial_is_rendered_honestly(ui_script):
    result = _assert_scenario("bg_partial_honest", ui_script)
    assert result["evidence"]["phase"] == "partial (background)"
    assert result["evidence"]["exportLink"].endswith("/export.md")


@requires_node
def test_background_failed_surfaces_error_and_keeps_session_link(ui_script):
    result = _assert_scenario("bg_failed_honest", ui_script)
    assert result["evidence"]["phase"] == "failed (background)"
    assert "provider_unreachable" in result["evidence"]["footprint"]
    assert result["evidence"]["sessionLink"].endswith("/bg123abc")


@requires_node
def test_background_queue_http_error_restores_controls(ui_script):
    _assert_scenario("bg_queue_http_error", ui_script)


@requires_node
def test_poll_http_failure_is_bounded_and_recovers(ui_script):
    result = _assert_scenario("bg_poll_http_failure_bounded", ui_script)
    assert result["evidence"]["pollCount"] == 3
    assert result["evidence"]["phase"] == "background poll failed"


@requires_node
def test_unknown_poll_status_stops_polling(ui_script):
    result = _assert_scenario("bg_unknown_status_stops", ui_script)
    assert result["evidence"]["pollCount"] == 1


# ------------------------------------------------------ foreground outcomes

@requires_node
def test_foreground_eof_without_session_end_is_not_complete(ui_script):
    result = _assert_scenario("fg_eof_not_complete", ui_script)
    assert result["evidence"]["phase"] == "stream ended — no terminal status"


@requires_node
def test_foreground_session_end_sets_terminal_status(ui_script):
    result = _assert_scenario("fg_session_end_terminal", ui_script)
    assert result["evidence"]["phase"] == "partial"
    assert result["evidence"]["locationSearch"] == "?session=bg123abc"


@requires_node
def test_foreground_metric_unavailable_is_labeled(ui_script):
    result = _assert_scenario("fg_metric_unavailable_labeled", ui_script)
    assert "convergence metric unavailable" in result["evidence"]["footprint"]


@requires_node
def test_member_end_failure_is_rendered_honestly(ui_script):
    result = _assert_scenario("member_end_honest", ui_script)
    assert result["evidence"]["scholarStatus"] == "failed"
    assert "no visible answer" in result["evidence"]["scholarBody"]


# ------------------------------------------------------------- URL reopening

@requires_node
def test_background_reopens_from_session_url(ui_script):
    """?session=<id> alone must resume polling; the id is not a capability and
    must be the only thing history.replaceState ever writes."""
    result = _assert_scenario("reopen_from_url", ui_script)
    assert result["evidence"]["posts"] == []
    assert result["evidence"]["locationSearch"] == "?session=reopen42"
    assert result["evidence"]["sessionLink"].endswith("/reopen42")


@requires_node
@pytest.mark.parametrize("scenario", [
    "stale_observer_poll", "stale_observer_session", "stale_observer_votes",
    "reopen_blocks_duplicate_dispatch", "metric_fallback_survives_reset",
    "live_budget_skip_r1", "live_budget_skip_r2", "stale_foreground_quota",
    "checked_options_single_launch", "answer_replay_uses_arbiter_and_citations",
    "answer_unavailable_does_not_promote_peer_on_partial",
    "foreground_stop_during_source_read_does_not_post",
    "unsourced_terminal_keeps_completed_answer", "partial_run_preserves_completed_answer_status",
    "unsourced_skipped_round_retains_answer", "background_results_failure_visible",
])
def test_review_ui_regressions(ui_script, scenario):
    _assert_scenario(scenario, ui_script)


def test_client_terminal_status_vocabulary_matches_backend():
    from agora.outcomes import TERMINAL_STATUSES
    match = re.search(r"const TERMINAL_STATUSES = (\[.*?\]);", _inline_script(), re.S)
    assert match
    assert set(json.loads(match.group(1))) == set(TERMINAL_STATUSES)
