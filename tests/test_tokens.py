from agora.catalog import COUNCIL_BY_ID
"""Real token accounting + resilience contracts for call_member().

The probe against Ollama Cloud confirmed the endpoint DOES return a final
`choices: []` chunk carrying `usage` when `stream_options={"include_usage": true}`
is set. That chunk used to be dropped by `if not chunk.choices: continue`, and
"tokens" was really a count of streaming chunks.
"""
import pytest


async def _collect(agen):
    return [event async for event in agen]


async def test_tokens_come_from_usage_not_chunk_count(fake_client):
    """Two content chunks arrive, but usage says 42 -> report 42."""
    from tests.conftest import runtime as app

    fake_client.chat.completions.stream_tokens = 42
    member = COUNCIL_BY_ID["sage"]
    events = await _collect(app.call_member(member, [{"role": "user", "content": "hi"}]))

    done = [e for e in events if e["type"] == "done"]
    assert len(done) == 1
    assert done[0]["tokens"] == 42, (
        f"expected usage-derived 42, got {done[0]['tokens']} "
        "(2 would mean the chunk counter is still in use)"
    )
    assert done[0]["tokens_estimated"] is False


async def test_usage_is_requested_from_the_provider(fake_client):
    """The provider must actually be asked for usage — path A of the probe."""
    from tests.conftest import runtime as app

    member = COUNCIL_BY_ID["sage"]
    await _collect(app.call_member(member, [{"role": "user", "content": "hi"}]))

    kwargs = fake_client.chat.completions.calls[-1]
    assert kwargs.get("stream_options") == {"include_usage": True}


async def test_tokens_are_estimated_when_provider_sends_no_usage(fake_client):
    """Fallback path: ~4 chars per token, never zero."""
    from tests.conftest import runtime as app

    fake_client.chat.completions.stream_tokens = None      # no usage chunk
    fake_client.chat.completions.stream_text = "a" * 400   # 400 chars -> ~100
    member = COUNCIL_BY_ID["sage"]
    events = await _collect(app.call_member(member, [{"role": "user", "content": "hi"}]))

    done = [e for e in events if e["type"] == "done"][0]
    assert done["tokens_estimated"] is True
    assert done["tokens"] == 100
    assert app.estimate_tokens("") == 1, "estimate must never return 0"


async def test_reasoning_only_response_is_explicitly_not_an_answer(fake_client):
    """A model can spend its whole budget on reasoning with no visible answer."""
    from tests.conftest import runtime as app

    fake_client.chat.completions.stream_text = ""
    fake_client.chat.completions.reasoning_text = "step one, step two"
    member = COUNCIL_BY_ID["sage"]
    events = await _collect(app.call_member(member, [{"role": "user", "content": "hi"}]))

    assert not [event for event in events if event["type"] == "done"]
    ended = [event for event in events if event["type"] == "member_end"][0]
    assert ended["status"] == "no_answer"
    assert ended["answer_kind"] == "no_visible_answer"
    assert not ended["text"].strip()
    assert ended["reasoning_tokens"] > 0
    assert ended["_outcome"].text == ended["text"]


async def test_retries_on_429_then_succeeds(fake_client, fast_retry):
    """Free tier allows 1 concurrent request, so 429 is the normal failure."""
    from tests.conftest import runtime as app

    fake_client.chat.completions.fail_times = 1
    member = COUNCIL_BY_ID["sage"]
    events = await _collect(app.call_member(member, [{"role": "user", "content": "hi"}]))
    types = [e["type"] for e in events]

    assert "waiting" in types, "a rate-limited retry must announce itself"
    waiting = [e for e in events if e["type"] == "waiting"][0]
    assert waiting["reason"] == "rate_limited"
    assert waiting["attempt"] == 1
    assert "error" not in types
    assert [e for e in events if e["type"] == "done"], "must recover and finish"


async def test_gives_up_after_max_attempts_with_an_error_event(fake_client, fast_retry):
    from tests.conftest import runtime as app

    fake_client.chat.completions.fail_times = 99
    member = COUNCIL_BY_ID["sage"]
    events = await _collect(app.call_member(member, [{"role": "user", "content": "hi"}]))

    errors = [e for e in events if e["type"] == "error"]
    assert errors, "an unrecoverable failure must surface as an error event"
    assert "429" in errors[0]["error"] or "Boom" in errors[0]["error"]
    assert not [e for e in events if e["type"] == "done"]


async def test_non_retryable_status_fails_immediately(fake_client, fast_retry):
    """A 400 means a bad request — retrying wastes quota."""
    from tests.conftest import runtime as app

    class BadRequest(Exception):
        status_code = 400

    calls = {"n": 0}

    async def _boom(**kwargs):
        calls["n"] += 1
        raise BadRequest("nope")

    fake_client.chat.completions.create = _boom
    member = COUNCIL_BY_ID["sage"]
    events = await _collect(app.call_member(member, [{"role": "user", "content": "hi"}]))

    assert calls["n"] == 1, "must not retry a non-retryable status"
    assert [e for e in events if e["type"] == "error"]


async def test_retryable_tunables_are_module_scope(fake_client):
    """Tests shrink the backoff, so these must not be hardcoded in the function."""
    from tests.conftest import runtime as app

    assert app.RETRY_BASE_DELAY > 0
    assert app.RETRY_ATTEMPTS >= 2
    assert {429, 500, 502, 503, 504} <= app.RETRYABLE_STATUS
