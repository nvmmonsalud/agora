from agora.catalog import COUNCIL_BY_ID
"""End-to-end orchestration smoke tests, run entirely against the fake client.

These are the tests that make every later change provable: a full deliberation
runs in milliseconds with no network, no free-tier burn, and no real database.
"""
import sqlite3


def _orphan_count():
    from tests.conftest import runtime as app
    conn = app.store.get_conn()
    try:
        return conn.execute(
            "SELECT COUNT(*) FROM responses r "
            "LEFT JOIN sessions s ON s.id = r.session_id WHERE s.id IS NULL"
        ).fetchone()[0]
    finally:
        conn.close()


async def test_single_round_deliberation_streams_and_persists(fake_client, parse_sse):
    from tests.conftest import runtime as app

    chunks = [c async for c in app.stream_council(
        question="What is 2+2?",
        force_all=False,
        skip_round2=True,
        skip_vote=True,
        session_id="sess-smoke",
    )]
    events = parse_sse(chunks)
    types = [e["type"] for e in events]

    # --- protocol shape ---
    assert "session" in types and "classify" in types
    assert "start" in types and "delta" in types and "done" in types
    for raw in chunks:
        if "data:" in raw:
            assert raw.startswith("id: "), "every data event must carry an SSE id"

    # --- the seam was really exercised, no network ---
    assert len(fake_client.chat.completions.calls) > 0

    # --- persistence ---
    conn = app.store.get_conn()
    try:
        n_sessions = conn.execute(
            "SELECT COUNT(*) FROM sessions WHERE id='sess-smoke'").fetchone()[0]
        n_responses = conn.execute(
            "SELECT COUNT(*) FROM responses WHERE session_id='sess-smoke'").fetchone()[0]
    finally:
        conn.close()

    assert n_sessions == 1
    assert n_responses == len([t for t in types if t == "done"])
    assert _orphan_count() == 0

    # the session row is finished, not left half-written by db_begin_session
    session = app.store.db_get_session("sess-smoke")
    assert session["intent"] == "test intent"
    assert session["route"]
    assert session["elapsed_total"] > 0


async def test_every_done_event_carries_round_and_member(fake_client, parse_sse):
    from tests.conftest import runtime as app

    chunks = [c async for c in app.stream_council(
        question="q", force_all=True, skip_round2=True, skip_vote=True,
        session_id="sess-rounds",
    )]
    done = [e for e in parse_sse(chunks) if e["type"] == "done"]

    assert len(done) == 5, "force_all routes the five speaking members"
    for evt in done:
        assert evt["member"] in COUNCIL_BY_ID
        assert evt["round"] == 1
        assert "elapsed" in evt and "tokens" in evt
        # private underscore-prefixed keys must never reach the wire
        assert not [k for k in evt if k.startswith("_")]


async def test_aborted_stream_leaves_no_orphan_rows(fake_client):
    """The FK safety net: hanging up mid-deliberation must not orphan anything."""
    from tests.conftest import runtime as app

    gen = app.stream_council(
        question="abort me", force_all=True, skip_round2=False, skip_vote=False,
        session_id="sess-abort",
    )
    seen = 0
    async for _chunk in gen:
        seen += 1
        if seen >= 6:          # client disconnects mid-stream
            break
    await gen.aclose()

    conn = app.store.get_conn()
    try:
        n_sessions = conn.execute(
            "SELECT COUNT(*) FROM sessions WHERE id='sess-abort'").fetchone()[0]
    finally:
        conn.close()

    assert n_sessions == 1, "the session row must exist from the first instant"
    assert _orphan_count() == 0


async def test_classifier_route_is_honoured(fake_client, parse_sse):
    from tests.conftest import runtime as app

    fake_client.chat.completions.route = ["sage", "arbiter"]
    chunks = [c async for c in app.stream_council(
        question="q", force_all=False, skip_round2=True, skip_vote=True,
        session_id="sess-route",
    )]
    events = parse_sse(chunks)

    classify = [e for e in events if e["type"] == "classify"][0]
    assert classify["route"] == ["sage", "arbiter"]

    spoke = {e["member"] for e in events if e["type"] == "done"}
    assert spoke == {"sage", "arbiter"}, "unrouted members must not be called"


async def test_voting_phase_records_votes(fake_client, parse_sse):
    from tests.conftest import runtime as app

    fake_client.chat.completions.vote_ranking = ["arbiter", "sage", "moderator"]
    chunks = [c async for c in app.stream_council(
        question="q", force_all=False, skip_round2=True, skip_vote=False,
        session_id="sess-vote",
    )]
    events = parse_sse(chunks)
    types = [e["type"] for e in events]

    assert "voting_start" in types
    assert "vote_done" in types
    assert "voting_tally" in types

    votes = app.store.db_get_votes("sess-vote")
    assert votes and all(v["voted_for_id"] == "arbiter" for v in votes)
    assert _orphan_count() == 0
