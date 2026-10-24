"""Offline registered V3 Free-quota budget and acceptance tests."""

import copy
import hashlib
import json
from pathlib import Path

import httpx
import pytest

from agora.evaluation import VERSION_V2, VERSION_V3, make_plan
from agora.evaluation_free_budget import (
    VERSION_V2 as FREE_V2, VERSION_V3 as FREE_V3,
    draft_free_budget, read_free_budget, seal_free_budget, utc_now,
)
from agora.evaluation_free_provider import FreeQuotaOllama, run_free_quota
from agora.evaluation_free_evidence import validate_free_provider_evidence
from agora.evaluation_review import (
    REVIEW_DIMENSIONS, combine_evidence, make_review, validate_review,
)
from agora.evaluation_validation_profile import PREREGISTRATION_SHA256
from agora.provenance import content_hash
from scripts.check_evaluation import CORPUS

REGISTERED_CORPUS = Path("evaluation/remediation_cases_v3.json")


@pytest.fixture
def registered_plan():
    corpus = json.loads(REGISTERED_CORPUS.read_text(encoding="utf-8"))
    return make_plan(corpus, protocol_version=VERSION_V3)


def _ready_v3_budget(plan, directory, *, key="synthetic-v3-key", now=None,
                     stage="canary", canary_evidence=None):
    now = now or utc_now()
    envelope = draft_free_budget(
        plan, directory, stage=stage, now=now, canary_evidence=canary_evidence,
        allow_synthetic=canary_evidence is not None,
    )
    payload = envelope["budget"]
    payload.update(
        free_plan_verified=True,
        zero_purchased_balance_verified=True,
        auto_reload_off_verified=True,
        account_evidence_reference="synthetic account claim",
        account_evidence_sha256="a" * 64,
        verified_at=now.isoformat(),
        key_account_binding_verified=True,
        key_sha256=hashlib.sha256(key.encode()).hexdigest(),
        key_binding_evidence_reference="synthetic key binding",
        key_binding_evidence_sha256="b" * 64,
    )
    for model in payload["models"].values():
        model.update(
            starter_access_verified=True,
            availability_reference="synthetic availability",
            nominal_rates_verified=True,
            nominal_rate_reference="synthetic nominal rates",
        )
    return seal_free_budget(payload)


def _source_records(request):
    prefix = "Untrusted attached source data (JSON):\n"
    context = next(
        message["content"] for message in request["messages"]
        if message["role"] == "user" and message["content"].startswith(prefix)
    )
    encoded = context[len(prefix):].split("\nEnd of attached source data.", 1)[0]
    return json.loads(encoded)


def _reviewed(plan, result, *, fail_semantic=False):
    review = make_review(plan, result)
    payload = review["review"]
    payload.update(
        status="reviewed", reviewer="synthetic independent reviewer",
        attestation={
            "independent": True, "statement": "Synthetic fixture review only.",
            "reviewed_at": utc_now().isoformat(),
        },
    )
    calls = {call["id"]: call for call in result["report"]["calls"]}
    sources = plan["plan"]["sources"]
    for answer in payload["answers"]:
        call = calls[answer["selected_call"]]
        source = sources[answer["case_id"]][0]
        for dimension in REVIEW_DIMENSIONS:
            status = "fail" if fail_semantic and dimension == "source_support" else "pass"
            answer["verdicts"][dimension] = {
                "status": status,
                "rationale": "Synthetic mechanics fixture; no quality claim.",
                "evidence": [
                    {"kind": "answer", "quote": call["text"]},
                    {"kind": "source", "source_id": source["id"], "quote": source["text"]},
                ],
            }
    review["sha256"] = content_hash(payload)
    return review


async def _canary(plan, directory, *, marker_style="canonical", fail_semantic=False,
                  stop_reason="stop", sentinel=None, sentinel_call=None, stage="canary",
                  canary_evidence=None):
    key = "synthetic-v3-key"
    budget = _ready_v3_budget(
        plan, directory, key=key, stage=stage, canary_evidence=canary_evidence,
    )

    submitted = 0

    def handler(request):
        nonlocal submitted
        wire = json.loads(request.content)
        records = _source_records(wire)
        record = records[0]
        guided = "For each source-based statement" in wire["messages"][0]["content"]
        marker = f"src_{record['id'][4:]}:L1-L1"
        if marker_style == "cjk":
            marker = "【" + marker + "】"
        text = "Synthetic response; no semantic claim."
        if guided:
            text += " [" + marker + "]" if marker_style == "canonical" else " " + marker
        if sentinel and (sentinel_call is None or submitted == sentinel_call):
            text += " " + sentinel
        submitted += 1
        body = {
            "model": wire["model"],
            "usage": {"prompt_tokens": 30, "completion_tokens": 10, "total_tokens": 40},
            "choices": [{
                "message": {"content": text}, "finish_reason": stop_reason,
            }],
        }
        return httpx.Response(200, json=body)

    result = await run_free_quota(
        plan, budget, approval_sha256=budget["sha256"],
        funding_assumption_accepted=True, api_key=key,
        transport=httpx.MockTransport(handler), canary_evidence=canary_evidence,
    )
    journal_path = Path(directory) / "calls.jsonl"
    journal = [json.loads(line) for line in journal_path.read_text(encoding="utf-8").splitlines()]
    review = (
        _reviewed(plan, result, fail_semantic=fail_semantic)
        if result["report"]["status"] == "completed" else None
    )
    return {
        "budget": budget, "result": result, "journal": journal, "review": review,
    }


def test_default_v3_plan_is_refused_before_client_or_path_creation(tmp_path, monkeypatch):
    generic = make_plan(json.loads(CORPUS.read_text(encoding="utf-8")), protocol_version=VERSION_V3)
    legacy = make_plan(json.loads(CORPUS.read_text(encoding="utf-8")), protocol_version=VERSION_V2)
    v2_budget = draft_free_budget(legacy, tmp_path / "crossed")
    target = tmp_path / "never-created"
    with pytest.raises(ValueError):
        draft_free_budget(generic, target)
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: pytest.fail("client constructed"))
    with pytest.raises(ValueError):
        FreeQuotaOllama(
            generic, v2_budget, approval_sha256=v2_budget["sha256"],
            funding_assumption_accepted=True, api_key="synthetic-key",
        )
    assert not target.exists()


def test_registered_v3_manifest_binds_exact_preregistration_and_protocol(registered_plan, tmp_path):
    budget = draft_free_budget(registered_plan, tmp_path / "canary")
    assert budget["budget"]["version"] == FREE_V3
    assert budget["budget"]["preregistration_sha256"] == PREREGISTRATION_SHA256
    assert read_free_budget(registered_plan, budget).case_ids == ["design-not-reported"]

    changed_profile = copy.deepcopy(registered_plan["plan"]["corpus"])
    changed_profile["preregistration"]["scope"]["canary_calls"] = 12
    changed_plan = make_plan(changed_profile, protocol_version=VERSION_V3)
    with pytest.raises(ValueError):
        draft_free_budget(changed_plan, tmp_path / "changed-profile")

    bad_preregistration = copy.deepcopy(budget["budget"])
    bad_preregistration["preregistration_sha256"] = "0" * 64
    changed_manifest = seal_free_budget(bad_preregistration)
    with pytest.raises(ValueError):
        read_free_budget(registered_plan, changed_manifest)

    v2_plan = make_plan(json.loads(CORPUS.read_text(encoding="utf-8")), protocol_version=VERSION_V2)
    with pytest.raises(ValueError):
        read_free_budget(v2_plan, budget)
    assert FREE_V2 == "agora-free-quota-budget-2"


@pytest.mark.asyncio
async def test_v3_free_provider_requires_stop_and_preserves_failed_usage(registered_plan, tmp_path):
    evidence = await _canary(
        registered_plan, tmp_path / "length-canary", stop_reason="length",
    )
    report = evidence["result"]["report"]
    assert report["status"] == "stopped" and report["submitted_calls"] == 1
    failed = report["calls"][0]
    assert failed["finish_reason"] is None
    assert failed["usage"]["total_tokens"] == 40
    assert failed["text"] is None and report["answers"][0]["selected_call"] is None
    stopped = next(event for event in evidence["journal"] if event["event"] == "stopped")
    assert stopped["response"]["choices"][0]["finish_reason"] == "length"


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["semantic", "cjk"])
async def test_v3_remaining_draft_requires_hard_accepted_canary(registered_plan, tmp_path, failure):
    evidence = await _canary(
        registered_plan, tmp_path / (failure + "-canary"),
        fail_semantic=failure == "semantic", marker_style="cjk" if failure == "cjk" else "canonical",
    )
    remaining = tmp_path / (failure + "-remaining")
    with pytest.raises(ValueError, match="invalid free evaluation evidence"):
        draft_free_budget(
            registered_plan, remaining, stage="remaining", canary_evidence=evidence,
            allow_synthetic=True,
        )
    assert not remaining.exists()


@pytest.mark.asyncio
async def test_v3_successful_canary_binds_accepted_hashes_into_remaining_draft(registered_plan, tmp_path):
    evidence = await _canary(registered_plan, tmp_path / "accepted-canary")
    remaining = draft_free_budget(
        registered_plan, tmp_path / "remaining", stage="remaining",
        canary_evidence=evidence, allow_synthetic=True,
    )
    budget = remaining["budget"]
    assert budget["version"] == FREE_V3 and budget["max_calls"] == 91
    assert budget["max_requested_output_tokens"] == 258048
    assert budget["canary_review_verified"] is True
    assert budget["canary_budget_sha256"] == evidence["budget"]["sha256"]
    assert budget["canary_results_sha256"] == evidence["result"]["sha256"]
    assert budget["canary_review_sha256"] == evidence["review"]["sha256"]
    assert read_free_budget(registered_plan, remaining).case_ids == [
        case["id"] for case in registered_plan["plan"]["corpus"]["cases"][1:]
    ]


@pytest.mark.asyncio
async def test_runtime_revalidates_failed_canary_before_client_or_run_path(
    registered_plan, tmp_path, monkeypatch,
):
    evidence = await _canary(registered_plan, tmp_path / "canary")
    remaining_dir = tmp_path / "remaining"
    remaining = _ready_v3_budget(
        registered_plan, remaining_dir, stage="remaining", canary_evidence=evidence,
    )

    review_payload = evidence["review"]["review"]
    grounded = next(
        answer for answer in review_payload["answers"]
        if answer["mode"] == "grounded-council"
    )
    grounded["verdicts"]["source_support"]["status"] = "fail"
    evidence["review"]["sha256"] = content_hash(review_payload)
    remaining_payload = remaining["budget"]
    remaining_payload["canary_review_verified"] = True
    remaining_payload["canary_review_sha256"] = evidence["review"]["sha256"]
    remaining_payload["canary_review_reference"] = (
        "Rebound synthetic review artifact SHA-256 " + evidence["review"]["sha256"]
    )
    remaining = seal_free_budget(remaining_payload)

    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: pytest.fail("client constructed"))
    with pytest.raises(ValueError, match="invalid free evaluation evidence"):
        FreeQuotaOllama(
            registered_plan, remaining, approval_sha256=remaining["sha256"],
            funding_assumption_accepted=True, api_key="synthetic-v3-key",
            transport=httpx.MockTransport(lambda _request: pytest.fail("HTTP submitted")),
            canary_evidence=evidence,
        )
    assert not remaining_dir.exists()


@pytest.mark.asyncio
async def test_registered_v3_canary_and_remaining_91_calls_validate(registered_plan, tmp_path):
    canary = await _canary(registered_plan, tmp_path / "canary")
    remaining = await _canary(
        registered_plan, tmp_path / "remaining", stage="remaining",
        canary_evidence=canary,
    )
    assert canary["result"]["report"]["submitted_calls"] == 13
    assert remaining["result"]["report"]["submitted_calls"] == 91
    for scope in (canary, remaining):
        provider = validate_free_provider_evidence(
            registered_plan, scope["budget"], scope["result"], scope["journal"],
            allow_synthetic=True,
        )
        review = validate_review(
            registered_plan, scope["result"], scope["review"], allow_synthetic=True,
        )
        assert provider["funding_kind"] == "free-starter-quota"
        assert provider["submitted_calls"] == len(scope["result"]["report"]["calls"])
        assert provider["synthetic"] is True and review["status"] == "reviewed"
    comparison = combine_evidence(
        registered_plan, [canary, remaining], allow_synthetic=True,
    )
    assert comparison["version"] == "agora-evaluation-comparison-3"
    assert comparison["synthetic"] is True and comparison["cash_charges_verified"] is False
    assert [arm["submitted_calls"] for arm in comparison["arms"]] == [8, 48, 48]
    assert all(item["acceptance"]["status"] == "passed" for item in comparison["study_acceptance"])
