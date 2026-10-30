from agora.catalog import COUNCIL_BY_ID
"""Orchestration correctness: round 2, template persona names, vote eligibility.

Round 2 has never persisted a single row in the live database — every recorded
session was a single-round run — so the two-round path is unproven. These tests
exercise it end-to-end against the fake client.
"""
import sqlite3


def _round_rows(session_id, member_id=None):
    from tests.conftest import runtime as app
    conn = app.store.get_conn()
    try:
        sql = "SELECT round, member_id, member_name FROM responses WHERE session_id=?"
        args = [session_id]
        if member_id:
            sql += " AND member_id=?"
            args.append(member_id)
        return [dict(r) for r in conn.execute(sql, args)]
    finally:
        conn.close()


async def _run(session_id, question="q", force_all=False, skip_round2=False,
               skip_vote=True, **kwargs):
    """Run a deliberation against the fake client; return (chunks, session_id)."""
    from tests.conftest import runtime as app

    chunks = [c async for c in app.stream_council(
        question=question, force_all=force_all, skip_round2=skip_round2,
        skip_vote=skip_vote, session_id=session_id, **kwargs)]
    return chunks, session_id


async def test_round_two_actually_runs_and_persists(fake_client, parse_sse):
    """The headline feature. If this fails, 'multi-round debate' is a claim,
    not a capability."""
    chunks, sid = await _run(session_id="sess-r2")
    events = parse_sse(chunks)

    assert "round" in [e["type"] for e in events], "no round-2 marker was emitted"
    assert [e for e in events if e["type"] == "round"][0]["round"] == 2

    rounds = {r["round"] for r in _round_rows(sid)}
    assert rounds == {1, 2}, f"expected persisted rounds 1 and 2, got {rounds}"


async def test_moderator_is_recorded_once_in_round_two(fake_client):
    """H1: the synthesis is saved with member_id=moderator, then the round-2
    loop iterated over round1_members — which includes moderator — writing a
    second round-2 row for the same member under its override name."""
    chunks, sid = await _run(session_id="sess-mod")
    rows = _round_rows(sid, "moderator")

    r2 = [r for r in rows if r["round"] == 2]
    assert len(r2) == 1, (
        f"moderator has {len(r2)} round-2 rows; expected exactly 1 "
        f"(rows: {rows})"
    )
    assert len([r for r in rows if r["round"] == 1]) == 1


async def test_round_two_includes_the_other_members(fake_client):
    """Excluding the moderator from round 2 must not exclude everyone else."""
    chunks, sid = await _run(session_id="sess-r2b")
    speakers_r2 = {r["member_id"] for r in _round_rows(sid) if r["round"] == 2}
    assert "sage" in speakers_r2, "routed members must still answer the follow-up"


async def test_template_names_reach_every_prompt(fake_client, parse_sse):
    """H2: three voice-block builders used COUNCIL_BY_ID[mid]['name'], so in
    template mode the Moderator/Arbiter read the *base* persona names."""
    from tests.conftest import runtime as app

    overrides = {
        "sage": {"id": "sage", "name": "The Pragmatist", "emoji": "🔧",
                 "role": "tradeoffs", "system": "you are pragmatic"},
        "moderator": {"id": "moderator", "name": "The Chair", "emoji": "🪑",
                      "role": "chairs", "system": "you chair"},
    }
    chunks = [c async for c in app.stream_council(
        question="q", force_all=False, skip_round2=False, skip_vote=False,
        member_overrides=overrides, session_id="sess-names",
    )]
    blob = "\n".join(str(c.get("messages")) for c in fake_client.chat.completions.calls)

    assert "The Pragmatist" in blob, "override name never reached any prompt"
    assert "The Chair" in blob, "moderator override name never reached any prompt"
    # the base names must not be used for overridden members anywhere
    assert "The Sage" not in blob, "base persona name leaked into a prompt"


async def test_template_names_appear_in_the_vote_prompt(fake_client):
    from tests.conftest import runtime as app

    overrides = {"sage": {"id": "sage", "name": "The Pragmatist",
                          "system": "you are pragmatic"}}
    await _run(skip_vote=False, member_overrides=overrides, session_id="sess-vn")
    blob = "\n".join(str(c.get("messages")) for c in fake_client.chat.completions.calls)
    assert "The Pragmatist" in blob


async def test_arbiter_is_not_votable_when_it_never_spoke(fake_client, parse_sse, fast_retry):
    """M9: valid_ids always contained 'arbiter', so a member could vote for an
    arbiter that produced no round-1 text — a winner who never appeared."""
    from tests.conftest import runtime as app

    class Boom(Exception):
        status_code = 429

    fake_client.chat.completions.fail_models = {
        COUNCIL_BY_ID["arbiter"]["model"]: Boom("down")
    }
    fake_client.chat.completions.vote_ranking = ["arbiter"]

    chunks, sid = await _run(skip_vote=False, session_id="sess-vote-hole")
    events = parse_sse(chunks)

    assert [e for e in events if e["type"] == "error"], "arbiter was supposed to fail"
    votes = app.store.db_get_votes(sid)
    assert not [v for v in votes if v["voted_for_id"] == "arbiter"], (
        "a member voted for an arbiter that produced no round-1 answer"
    )
    assert [e for e in events if e["type"] == "vote_invalid"], (
        "the invalid vote should be reported, not silently dropped"
    )


async def test_votes_still_work_when_arbiter_did_speak(fake_client):
    from tests.conftest import runtime as app

    fake_client.chat.completions.vote_ranking = ["arbiter"]
    chunks, sid = await _run(skip_vote=False, session_id="sess-vote-ok")
    votes = app.store.db_get_votes(sid)
    assert votes and all(v["voted_for_id"] == "arbiter" for v in votes)


async def test_template_names_are_persisted_on_the_rows(fake_client):
    """The synthesised rows hardcoded the base names, so a template run stored
    "The Moderator" while the user was looking at "The Chair"."""
    from tests.conftest import runtime as app

    overrides = {
        "sage": {"id": "sage", "name": "The Pragmatist", "system": "x"},
        "moderator": {"id": "moderator", "name": "The Chair", "system": "y"},
    }
    chunks, sid = await _run(session_id="sess-names-db", member_overrides=overrides)

    conn = app.store.get_conn()
    try:
        names = {row[0] for row in conn.execute(
            "SELECT member_name FROM responses WHERE session_id = ?", (sid,))}
    finally:
        conn.close()

    assert "The Chair" in names
    assert "The Pragmatist" in names
    assert "The Moderator" not in names, "base persona name was persisted"
    assert "The Sage" not in names


async def test_no_orphan_rows_across_a_two_round_run(fake_client):
    from tests.conftest import runtime as app

    chunks, sid = await _run(session_id="sess-orph2")
    conn = app.store.get_conn()
    try:
        orphans = conn.execute(
            "SELECT COUNT(*) FROM responses r LEFT JOIN sessions s "
            "ON s.id = r.session_id WHERE s.id IS NULL").fetchone()[0]
    finally:
        conn.close()
    assert orphans == 0
