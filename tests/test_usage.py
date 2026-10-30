"""P4: per-model usage tracking, so a deliberation's cost is a measured number.

Tokens only became real in item 1. Before that, a "cost panel" would have been
summing a streaming-chunk counter, which is why this lands after the token fix
and not before it.
"""


def test_usage_table_is_additive(fake_client, tmp_db):
    from tests.conftest import runtime as app

    conn = app.store.get_conn()
    try:
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(usage)")}
    finally:
        conn.close()
    assert {"model", "day", "tokens", "created_at"} <= cols


def test_usage_accumulates_per_model(fake_client):
    from tests.conftest import runtime as app

    app.store.db_record_usage("gpt-oss:20b-cloud", 100)
    app.store.db_record_usage("gpt-oss:20b-cloud", 50)
    app.store.db_record_usage("nemotron-3-ultra", 900)

    quota = app.store.db_quota_today()
    by_model = {r["model"]: r for r in quota["by_model"]}
    assert by_model["gpt-oss:20b-cloud"]["calls"] == 2
    assert by_model["gpt-oss:20b-cloud"]["tokens"] == 150
    assert by_model["nemotron-3-ultra"]["calls"] == 1
    assert quota["total_calls"] == 3
    assert quota["total_tokens"] == 1050


def test_quota_endpoint(fake_client):
    from tests.conftest import authorized_client

    from tests.conftest import runtime

    api = runtime.app

    with authorized_client(api) as client:
        r = client.get("/api/quota")

    assert r.status_code == 200
    body = r.json()
    for key in ("day", "by_model", "total_calls", "total_tokens"):
        assert key in body


async def test_every_model_call_is_recorded(fake_client):
    """Exact call count, so a call site that forgets to record is caught.

    For route [sage, moderator, arbiter] with skip_vote:
      classify 1 + round-1 2 + arbiter R1 1 + moderator synthesis 1
      + round-2 1 + arbiter R2 1 + convergence judge 1 = 8
    """
    from tests.conftest import runtime as app

    chunks = [c async for c in app.stream_council(
        question="q", force_all=False, skip_round2=False, skip_vote=True,
        session_id="usage-1")]

    quota = app.store.db_quota_today()
    assert quota["total_calls"] == 8, f"expected 8 recorded calls, got {quota}"
    models = {r["model"] for r in quota["by_model"]}
    # Derived from the roster, not pinned to a vendor id: which model serves sage or
    # arbiter is policy, but every routed member plus classify/judge must be recorded.
    from agora.catalog import COUNCIL_BY_ID

    for member_id in ("sage", "moderator", "arbiter"):
        assert COUNCIL_BY_ID[member_id]["model"] in models, member_id
    assert COUNCIL_BY_ID["herald"]["model"] in models   # classify + judge


async def test_usage_totals_match_the_session_total(fake_client):
    """The quota ledger is the same scale as sessions.total_tokens now."""
    from tests.conftest import runtime as app

    chunks = [c async for c in app.stream_council(
        question="q", force_all=False, skip_round2=True, skip_vote=True,
        session_id="usage-2")]

    quota = app.store.db_quota_today()
    session = app.store.db_get_session("usage-2")
    assert quota["total_tokens"] == session["total_tokens"], (
        "the ledger and the session disagree; one of them is on a different scale"
    )


def test_stats_page_shows_today(fake_client):
    from tests.conftest import runtime as app

    app.store.db_record_usage("gemma4:31b", 42)
    from tests.conftest import authorized_client

    from tests.conftest import runtime

    api = runtime.app

    with authorized_client(api) as client:
        page = client.get("/stats").text

    assert "Today" in page
    assert "gemma4:31b" in page
