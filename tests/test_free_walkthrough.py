import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from openai import AsyncOpenAI

from agora.free_walkthrough import ROSTER, free_request, walkthrough_roster, zero_price
from agora.llm import PreflightRefusal
from agora.provenance import request_snapshot


@pytest.mark.parametrize("pricing", [
    None, {}, {"prompt": "0"}, {"prompt": "0", "completion": "0.001"},
    {"prompt": "0", "completion": "0", "request": "1"},
    {"prompt": "NaN", "completion": "0"},
])
def test_absent_or_nonzero_price_is_refused(pricing):
    assert not zero_price(pricing)


@pytest.mark.asyncio
async def test_exact_free_route_reaches_sdk_wire_and_snapshot():
    provider, model = ROSTER["herald"]
    def receive(request):
        if request.method == "GET":
            return httpx.Response(200, json={"data": [{"id": model, "pricing": {
                "prompt": "0", "completion": "0.00"}}]})
        payload = json.loads(request.content)
        assert payload["model"] == model
        assert payload["max_tokens"] == 8000
        assert payload["provider"] == {"max_price": {"prompt": 0, "completion": 0},
                                       "allow_fallbacks": False}
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

    async with AsyncOpenAI(api_key="fixture", base_url="https://fixture.invalid/v1",  # pragma: allowlist secret (mock transport)
                           http_client=httpx.AsyncClient(transport=httpx.MockTransport(receive))) as client:
        kwargs = await free_request(client, provider, {
            "model": model, "max_tokens": 2000, "messages": [{"role": "user", "content": "test"}]})
        snapshot, _ = request_snapshot(kwargs)
        assert json.loads(snapshot)["provider"] == kwargs["extra_body"]["provider"]
        reply = await client.chat.completions.create(**kwargs)
        assert reply.choices[0].message.content == "ok"


@pytest.mark.asyncio
async def test_unknown_model_or_provider_cannot_fall_back():
    client = SimpleNamespace(models=SimpleNamespace(list=AsyncMock()))
    with pytest.raises(ValueError, match="outside"):
        await free_request(client, "nous", {"model": ROSTER["herald"][1]})
    client.models.list.assert_not_awaited()


@pytest.mark.asyncio
async def test_nous_uses_static_app_tag_and_requires_current_zero_price():
    provider, model = ROSTER["seer"]
    catalog_item = SimpleNamespace(id=model, pricing={"prompt": "0.0", "completion": "0"})
    client = SimpleNamespace(models=SimpleNamespace(list=AsyncMock(
        return_value=SimpleNamespace(data=[catalog_item]))))
    request = {"model": model, "messages": []}
    approved = await free_request(client, provider, request)
    assert approved["extra_body"] == {"tags": ["user=agora"]}
    assert json.loads(request_snapshot(approved)[0])["tags"] == ["user=agora"]
    catalog_item.pricing["completion"] = "1"
    with pytest.raises(PreflightRefusal) as refused:
        await free_request(client, provider, request)
    assert refused.value.code == "free_model_nonzero_price"


@pytest.mark.parametrize("outcome, expected_code", [
    ("unlisted", "free_model_unlisted"),
    ("missing_pricing", "free_pricing_unverified"),
    ("paid", "free_model_nonzero_price"),
    ("auth", "free_catalog_authentication"),
    ("rate", "free_catalog_rate_limited"),
    ("offline", "free_catalog_unavailable"),
    ("timeout", "preflight_deadline"),
])
def test_refusal_is_attributed_and_persists_without_inference(tmp_path, outcome, expected_code):
    from agora.application import create_app
    from agora.config import Settings
    from agora.service import Runtime
    from tests.conftest import FakeClient, authorized_client

    async def model_catalog():
        import asyncio
        if outcome == "timeout":
            await asyncio.Event().wait()
        if outcome in {"auth", "rate", "offline"}:
            error = RuntimeError("private catalog exception")
            error.status_code = {"auth": 401, "rate": 429, "offline": 503}[outcome]
            raise error
        pricing = {
            "missing_pricing": None,
            "paid": {"prompt": "0", "completion": "0.1"},
        }.get(outcome)
        return SimpleNamespace(data=[] if outcome == "unlisted" else [
            SimpleNamespace(id=model, pricing=pricing) for _, model in ROSTER.values()
        ])

    fake = FakeClient()
    fake.models = SimpleNamespace(list=model_catalog)
    runtime = Runtime(
        Settings(db_path=tmp_path / "refusals.db", call_timeout=0.025),
        client=fake, request_policy=free_request, profile="free_walkthrough",
        roster=walkthrough_roster(),
    )
    with authorized_client(create_app(runtime=runtime)) as client:
        response = client.post("/api/council", json={
            "question": "A dry run", "skip_round2": True, "skip_vote": True,
        })
        events = [json.loads(line.removeprefix("data: ")) for line in response.text.splitlines()
                  if line.startswith("data: ")]
        terminal = next(event for event in events if event["type"] == "session_end")
        sid = terminal["session_id"]
        data = client.get(f"/api/sessions/{sid}").json()
        record = client.get(f"/sessions/{sid}/record").text

    participation = data["participation"]
    assert terminal["participation"] == participation
    assert participation["profile"]["execution"] == "injected_client"
    assert participation["mode"] == "foreground"
    assert participation["attempt_capture_known"]
    assert participation["attempts"] == []
    assert data["usage"]["calls"] == 0 and fake.chat.completions.calls == []
    assert {row["code"] for row in participation["refusals"]} == {expected_code}
    assert {row["phase"] for row in participation["refusals"]} == {"classifier", "round1"}
    assert {row["provider"] for row in participation["refusals"]} == {"openrouter"}
    assert {row["submitted_attempts"] for row in participation["refusals"]} == {0}
    assert all(row["status"] == "failed" for row in participation["contributions"])
    assert "Inference skipped" in record and "Dissent unassessed" in record
    assert "private catalog exception" not in response.text + record


def test_walkthrough_roster_does_not_mutate_standard_council(tmp_path):
    from agora.config import Settings
    from agora.service import Runtime

    settings = Settings(db_path=tmp_path / "rosters.db")
    standard = Runtime(settings)
    walkthrough = Runtime(settings, profile="free_walkthrough", roster=walkthrough_roster())
    assert standard.members["seer"]["vision"]
    assert not walkthrough.members["seer"]["vision"]
    assert not Runtime(settings).text_only
    assert walkthrough.text_only
    assert {row["id"]: (row["provider"], row["model"]) for row in walkthrough.roster_view()} == ROSTER
