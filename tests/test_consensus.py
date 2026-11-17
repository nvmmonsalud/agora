from agora.service import JUDGE_MAX_TOKENS
from agora.service import JUDGE_MODEL
"""P1: the vote panel must measure CONSENSUS, not crown a self-vote.

Live data that motivated this: 7 real votes, 6 of them self-votes, and a
3-way tie "won" by whichever key the dict yielded first. A council where
everyone nominates themselves cannot tell you whether it agreed.
"""
import json


# The ids the Herald may route to, mirroring the member list written into
# CLASSIFIER_PROMPT. `herald` is deliberately absent: it classifies, judges and never
# contributes an answer, which is what makes it usable as the convergence judge.
ROUTE_MEMBER_IDS = {"scholar", "seer", "sage", "moderator", "arbiter"}


async def _run(session_id, question="q", force_all=False, skip_round2=False,
               skip_vote=False, **kwargs):
    from tests.conftest import runtime as app

    chunks = [c async for c in app.stream_council(
        question=question, force_all=force_all, skip_round2=skip_round2,
        skip_vote=skip_vote, session_id=session_id, **kwargs)]
    return chunks, session_id


def _events(parse_sse, chunks):
    return parse_sse(chunks)


def _tally(parse_sse, chunks):
    return [e for e in parse_sse(chunks) if e["type"] == "voting_tally"][0]


# ---------------------------------------------------------------- self-votes

async def test_no_member_can_vote_for_itself(fake_client, parse_sse):
    """The prompt used to explicitly permit it, and 6 of 7 live votes were self."""
    from tests.conftest import runtime as app

    fake_client.chat.completions.vote_ranking = ["sage", "moderator", "arbiter"]
    chunks, sid = await _run("c-self")

    votes = app.store.db_get_votes(sid)
    assert votes, "expected votes to be recorded"
    for v in votes:
        assert v["voter_id"] != v["voted_for_id"], (
            f"{v['voter_id']} voted for itself"
        )


async def test_self_listed_first_in_a_ranking_is_skipped(fake_client):
    """A model that ranks itself first must have that entry dropped, not honoured."""
    from tests.conftest import runtime as app

    fake_client.chat.completions.vote_ranking = ["sage", "moderator", "arbiter"]
    chunks, sid = await _run("c-self-first")

    by_voter = {v["voter_id"]: v["voted_for_id"] for v in app.store.db_get_votes(sid)}
    assert by_voter != {}
    assert by_voter.get("sage") == "moderator", "sage's self-vote was honoured"


# ------------------------------------------------------------- valid targets

async def test_ranking_is_filtered_to_members_who_spoke(fake_client, parse_sse):
    """A member absent from the round-1 transcript must not appear anywhere."""
    from tests.conftest import runtime as app

    # "seer" is not in this route at all.
    fake_client.chat.completions.vote_ranking = ["seer", "arbiter", "sage"]
    chunks, sid = await _run("c-filter")

    tally = _tally(parse_sse, chunks)
    assert "seer" not in json.dumps(tally)
    for v in app.store.db_get_votes(sid):
        assert v["voted_for_id"] != "seer"


# ------------------------------------------------------------- tally shape

async def test_tally_reports_plurality_borda_and_matrix(fake_client, parse_sse):
    from tests.conftest import runtime as app

    fake_client.chat.completions.vote_ranking = ["arbiter", "sage", "moderator"]
    chunks, sid = await _run("c-tally")
    tally = _tally(parse_sse, chunks)

    assert tally["plurality"] == {"arbiter": 2}
    assert tally["leader"] == "arbiter"
    assert tally["consensus"] == "clear"
    assert tally["n_voters"] == 2
    # the full ranking matrix, so the panel can show who endorsed whom
    assert tally["matrix"]["sage"][0] == "arbiter"
    assert tally["matrix"]["moderator"][0] == "arbiter"
    assert tally["borda"]["arbiter"] > 0


async def test_a_tie_is_reported_as_no_consensus(fake_client, parse_sse):
    """A fake 🏆 on a 1-1 split is worse than admitting there was no agreement."""
    from tests.conftest import runtime as app

    fake_client.chat.completions.vote_ranking = ["sage", "moderator", "arbiter"]
    chunks, sid = await _run("c-tie")
    tally = _tally(parse_sse, chunks)

    assert tally["consensus"] == "split"
    assert tally["leader"] is None, "a tie must not be dressed up as a winner"
    assert set(tally["plurality"].values()) == {1}


async def test_vote_rows_persist_the_full_ranking(fake_client):
    from tests.conftest import runtime as app

    fake_client.chat.completions.vote_ranking = ["arbiter", "sage", "moderator"]
    chunks, sid = await _run("c-rank-store")

    row = app.store.db_get_votes(sid)[0]
    ranking = json.loads(row["ranking"])
    assert isinstance(ranking, list) and ranking
    assert ranking[0] == "arbiter"


# -------------------------------------------------- convergence measurement

async def test_convergence_judge_emits_and_persists(fake_client, parse_sse):
    """The pitch differentiator: a single model cannot report this."""
    from tests.conftest import runtime as app

    fake_client.chat.completions.consensus_json = json.dumps({
        "agreement_before": 38,
        "agreement_after": 81,
        "fault_line": "whether remote work kills serendipity",
    })
    chunks, sid = await _run("c-converge")
    events = [e for e in parse_sse(chunks) if e["type"] == "consensus"]

    assert len(events) == 1
    assert events[0]["agreement_before"] == 38
    assert events[0]["agreement_after"] == 81
    assert "serendipity" in events[0]["fault_line"]

    sess = app.store.db_get_session(sid)
    assert sess["agreement_before"] == 38
    assert sess["agreement_after"] == 81
    assert "serendipity" in sess["fault_line"]


async def test_judge_sees_both_rounds(fake_client):
    from tests.conftest import runtime as app

    chunks, sid = await _run("c-judge-input")
    blob = json.dumps([c.get("messages") for c in fake_client.chat.completions.calls])
    assert "agreement_before" in blob
    assert "round-1" in blob.lower() or "ROUND 1" in blob


async def test_single_round_run_reports_no_convergence(fake_client, parse_sse):
    """Nothing to converge if round 2 never ran."""
    chunks, sid = await _run("c-single", skip_round2=True)
    types = [e["type"] for e in parse_sse(chunks)]
    assert "consensus" not in types


async def test_malformed_judge_output_degrades_gracefully(fake_client, parse_sse):
    from tests.conftest import runtime as app

    fake_client.chat.completions.consensus_json = "not json at all {"
    chunks, sid = await _run("c-bad-judge")
    events = parse_sse(chunks)

    assert not [e for e in events if e["type"] == "consensus"]
    assert not [e for e in events if e["type"] == "error"], "judge failure is not fatal"
    # and the deliberation itself still completed
    assert [e for e in events if e["type"] == "done"]
    assert app.store.db_get_session(sid)["responses"]


async def _assert_score_rejected(fake_client, parse_sse, session_id, payload):
    """A judge reply that is not two finite numbers must degrade to 'unmeasured'.

    ``json.loads`` accepts NaN/Infinity and ``isinstance(True, int)`` is True, so the old
    check ran ``int(max(0, min(100, v)))`` on the garbage: NaN and Infinity became 100,
    -Infinity became 0, and True became 1 — invented agreement persisted as a measurement.
    """
    from tests.conftest import runtime as app

    fake_client.chat.completions.consensus_json = payload
    chunks, sid = await _run(session_id)
    events = parse_sse(chunks)

    assert not [e for e in events if e["type"] == "consensus"], payload
    assert [e for e in events if e["type"] == "metric_unavailable"], payload
    assert [e for e in events if e["type"] == "done"], "judge failure is not fatal"
    session = app.store.db_get_session(sid)
    assert (session["agreement_before"], session["agreement_after"]) == (None, None)
    assert session["fault_line"] is None
    assert session["metric_status"] == "unavailable"


async def test_nan_judge_scores_are_not_a_measurement(fake_client, parse_sse):
    await _assert_score_rejected(
        fake_client, parse_sse, "c-nan-judge",
        '{"agreement_before": NaN, "agreement_after": NaN, "fault_line": "x"}',
    )


async def test_infinite_judge_scores_are_not_a_measurement(fake_client, parse_sse):
    await _assert_score_rejected(
        fake_client, parse_sse, "c-inf-judge",
        '{"agreement_before": Infinity, "agreement_after": -Infinity, "fault_line": "x"}',
    )


async def test_boolean_judge_scores_are_not_a_measurement(fake_client, parse_sse):
    await _assert_score_rejected(
        fake_client, parse_sse, "c-bool-judge",
        '{"agreement_before": true, "agreement_after": false, "fault_line": "x"}',
    )


async def test_null_judge_scores_are_not_a_measurement(fake_client, parse_sse):
    await _assert_score_rejected(
        fake_client, parse_sse, "c-null-judge",
        '{"agreement_before": null, "agreement_after": 55, "fault_line": "x"}',
    )


async def test_string_judge_scores_are_not_a_measurement(fake_client, parse_sse):
    await _assert_score_rejected(
        fake_client, parse_sse, "c-string-judge",
        '{"agreement_before": "40", "agreement_after": "60", "fault_line": "x"}',
    )


async def test_out_of_range_finite_judge_scores_still_clamp(fake_client, parse_sse):
    """The type gate is not a bounds gate: a real number outside 0-100 still clamps."""
    from tests.conftest import runtime as app

    fake_client.chat.completions.consensus_json = json.dumps({
        "agreement_before": -5, "agreement_after": 150, "fault_line": "clamped",
    })
    chunks, sid = await _run("c-clamp-judge")

    events = [e for e in parse_sse(chunks) if e["type"] == "consensus"]
    assert len(events) == 1
    assert events[0]["agreement_before"] == 0
    assert events[0]["agreement_after"] == 100
    session = app.store.db_get_session(sid)
    assert (session["agreement_before"], session["agreement_after"]) == (0, 100)


def test_extract_json_object_handles_prose_and_fences():
    from tests.conftest import runtime as app

    assert app.extract_json_object('blah {"a": 1} trailing')["a"] == 1
    assert app.extract_json_object('```json\n{"b": 2}\n```')["b"] == 2
    assert app.extract_json_object('{"nested": {"x": 1}}')["nested"]["x"] == 1
    assert app.extract_json_object("no json at all") is None
    assert app.extract_json_object("") is None


def test_judge_budget_survives_a_reasoning_model():
    """MEASURED against the live API, not guessed.

    At max_tokens=300 gpt-oss:20b-cloud spends everything on chain-of-thought and
    returns content='' with finish_reason='length', so judge_convergence() silently
    produced nothing and the convergence panel never appeared. 3000 works.
    """
    from tests.conftest import runtime as app
    from agora.catalog import COUNCIL_BY_ID

    assert JUDGE_MAX_TOKENS >= 2000, "too small: the reasoning starves the answer"
    # The judge must be the one council model that never answers, or it would be
    # scoring its own contribution. Asserted against the roster rather than a vendor
    # id: model identity is policy and changes, the herald-is-the-judge rule does not.
    assert JUDGE_MODEL == COUNCIL_BY_ID["herald"]["model"]
    assert "herald" not in ROUTE_MEMBER_IDS


async def test_judge_recovers_an_answer_from_reasoning_only_output(
        fake_client, parse_sse):
    """Regression for the exact live failure: empty content, JSON in reasoning."""
    from tests.conftest import runtime as app

    fake_client.chat.completions.judge_reasoning_only = True
    fake_client.chat.completions.consensus_json = json.dumps({
        "agreement_before": 31, "agreement_after": 66, "fault_line": "ff",
    })
    chunks, sid = await _run("c-reason-only")

    events = [e for e in parse_sse(chunks) if e["type"] == "consensus"]
    assert events, "an empty content field must not lose the measurement"
    assert events[0]["agreement_after"] == 66


async def test_skipped_voting_means_no_vote_panel(fake_client, parse_sse):
    chunks, sid = await _run("c-novote", skip_vote=True)
    types = [e["type"] for e in parse_sse(chunks)]
    assert "voting_tally" not in types
