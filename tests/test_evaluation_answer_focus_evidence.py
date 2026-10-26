"""Synthetic paired journal checks; no semantic or provider claims."""

import copy
import hashlib
import json
from datetime import datetime, timedelta
from pathlib import Path

import httpx
import pytest

from agora.evaluation_free_budget import utc_now
from agora.evaluation_answer_focus import make_answer_focus_study
from agora.evaluation_answer_focus_budget import (
    draft_answer_focus_budget,
    answer_focus_preflight,
    seal_answer_focus_budget,
)
from agora.evaluation_answer_focus_evidence import (
    validate_answer_focus_execution,
    validate_answer_focus_screen,
)
from agora.evaluation_answer_focus_provider import run_answer_focus_stage
from agora.evaluation_review import REVIEW_DIMENSIONS, make_review
from agora.provenance import content_hash


CORPUS_PATH = Path(__file__).resolve().parents[1] / "evaluation" / "answer_focus_cases_v5.json"


def _study():
    return make_answer_focus_study(json.loads(CORPUS_PATH.read_text(encoding="utf-8")))


def _ready_screen_budget(study, directory):
    key = "synthetic-answer-focus-key"
    now = utc_now()
    envelope = draft_answer_focus_budget(
        study, directory, stage="screen", now=now,
    )
    payload = envelope["budget"]
    payload.update(
        free_plan_verified=True,
        zero_purchased_balance_verified=True,
        auto_reload_off_verified=True,
        account_evidence_reference="synthetic fixture only",
        account_evidence_sha256="a" * 64,
        verified_at=now.isoformat(),
        key_account_binding_verified=True,
        key_sha256=hashlib.sha256(key.encode()).hexdigest(),
        key_binding_evidence_reference="synthetic fixture only",
        key_binding_evidence_sha256="b" * 64,
    )
    for model in payload["models"].values():
        model.update(
            starter_access_verified=True,
            availability_reference="synthetic fixture only",
            nominal_rates_verified=True,
            nominal_rate_reference="synthetic fixture only",
        )
    return seal_answer_focus_budget(payload), key


def _ready_confirmation_budget(study, directory, screen_budget, screen_evidence):
    now = utc_now()
    envelope = draft_answer_focus_budget(
        study, directory, stage="confirmation", screen_evidence=screen_evidence,
        allow_synthetic=True, now=now,
    )
    payload = envelope["budget"]
    prior = screen_budget["budget"]
    for field in (
        "free_plan_verified", "zero_purchased_balance_verified",
        "auto_reload_off_verified", "account_evidence_reference",
        "account_evidence_sha256", "key_account_binding_verified", "key_sha256",
        "key_binding_evidence_reference", "key_binding_evidence_sha256",
    ):
        payload[field] = prior[field]
    payload["verified_at"] = now.isoformat()
    for name, model in payload["models"].items():
        previous = prior["models"][name]
        for field in (
            "starter_access_verified", "availability_reference",
            "nominal_rates_verified", "nominal_rate_reference",
        ):
            model[field] = previous[field]
    return seal_answer_focus_budget(payload)


def _synthetic_reply(request):
    wire = json.loads(request.content)
    text = "Synthetic mechanics fixture; no quality claim."
    source_prefix = "Untrusted attached source data (JSON):\n"
    source_context = next(
        (message["content"] for message in wire["messages"]
         if source_prefix in message["content"]),
        None,
    )
    if source_context is not None:
        encoded = source_context.split(source_prefix, 1)[1].split(
            "\nEnd of attached source data.", 1,
        )[0]
        source_id = json.loads(encoded)[0]["id"]
        text += f" [{source_id}:L1-L1]"
    return httpx.Response(200, json={
        "model": wire["model"],
        "usage": {"prompt_tokens": 7, "completion_tokens": 3, "total_tokens": 10},
        "choices": [{"message": {"content": text}, "finish_reason": "stop"}],
    })


def _review(plan, result):
    review = make_review(plan, result)
    body = review["review"]
    body.update(
        status="reviewed", reviewer="Synthetic mechanics fixture",
        attestation={
            "independent": True,
            "statement": "Synthetic fixture only; not an independent semantic assessment.",
            "reviewed_at": "2026-10-25T00:00:00+00:00",
        },
    )
    calls = {call["id"]: call for call in result["report"]["calls"]}
    sources = plan["plan"]["sources"]
    for answer in body["answers"]:
        call = calls[answer["selected_call"]]
        source = sources[answer["case_id"]][0]
        answer["verdicts"] = {
            dimension: {
                "status": "pass", "rationale": "Synthetic supplied judgment.",
                "evidence": [
                    {"kind": "answer", "quote": call["text"]},
                    {"kind": "source", "source_id": source["id"], "quote": source["text"]},
                ],
            }
            for dimension in REVIEW_DIMENSIONS
        }
    review["sha256"] = content_hash(body)
    return review


@pytest.fixture
async def screen_bundle(tmp_path):
    study = _study()
    run_directory = tmp_path / "screen-run"
    budget, key = _ready_screen_budget(study, run_directory)
    execution = await run_answer_focus_stage(
        study, budget, approval_sha256=budget["sha256"],
        funding_assumption_accepted=True, api_key=key,
        transport=httpx.MockTransport(_synthetic_reply),
    )
    journals = {
        variant: [json.loads(line) for line in
                  (run_directory / variant / "calls.jsonl").read_text(encoding="utf-8").splitlines()]
        for variant in ("control", "answer-focus")
    }
    reviews = {
        variant: _review(study["study"]["plans"][variant], execution["execution"]["results"][variant])
        for variant in ("control", "answer-focus")
    }
    bundle = {"budget": budget, "execution": execution, "journals": journals, "reviews": reviews}
    return study, bundle


def test_paired_execution_and_screen_validate_synthetic_coherence(screen_bundle):
    study, bundle = screen_bundle
    checked = validate_answer_focus_execution(
        study, bundle["budget"], bundle["execution"], bundle["journals"],
        allow_synthetic=True,
    )
    assert checked["stage"] == "screen"
    assert checked["synthetic"] is True
    assert checked["submitted_calls"] == 156
    assert checked["requested_output_tokens"] == 442368

    screen = validate_answer_focus_screen(study, bundle, allow_synthetic=True)
    assert screen["status"] == "candidate-passed"
    assert screen["screen_evidence_sha256"] == content_hash(bundle)
    assert screen["screen_comparison_sha256"] == content_hash(screen["comparison"])
    assert screen["synthetic"] is True
    assert answer_focus_preflight(study, bundle["budget"])["run_directory_exists"] is True
    with pytest.raises(ValueError, match="invalid answer-focus evidence"):
        validate_answer_focus_screen(study, bundle)


def test_paired_execution_rejects_incomplete_and_synthetic_label_drift(screen_bundle):
    study, bundle = screen_bundle
    broken = copy.deepcopy(bundle["execution"])
    broken["execution"]["status"] = "stopped"
    broken["sha256"] = content_hash(broken["execution"])
    with pytest.raises(ValueError, match="invalid answer-focus evidence"):
        validate_answer_focus_execution(
            study, bundle["budget"], broken, bundle["journals"], allow_synthetic=True,
        )

    journals = copy.deepcopy(bundle["journals"])
    journals["answer-focus"][0]["synthetic"] = False
    with pytest.raises(ValueError, match="invalid answer-focus evidence"):
        validate_answer_focus_execution(
            study, bundle["budget"], bundle["execution"], journals, allow_synthetic=True,
        )


def test_paired_execution_enforces_control_before_answer_focus(screen_bundle):
    study, bundle = screen_bundle
    journals = copy.deepcopy(bundle["journals"])
    late = (datetime.fromisoformat(journals["answer-focus"][0]["started_at"])
            + timedelta(milliseconds=1)).isoformat()
    for event in journals["control"][-2:]:
        event["submitted_at"] = late
    payload = copy.deepcopy(bundle["execution"])
    payload["execution"]["finished_at"] = max(
        payload["execution"]["finished_at"],
        (datetime.fromisoformat(late) + timedelta(seconds=1)).isoformat(),
    )
    payload["sha256"] = content_hash(payload["execution"])
    assert late == journals["control"][-2]["submitted_at"]
    with pytest.raises(ValueError, match="invalid answer-focus evidence"):
        validate_answer_focus_execution(
            study, bundle["budget"], payload, journals, allow_synthetic=True,
        )


def test_screen_rejects_mismatched_execution_digest_and_review_binding(screen_bundle):
    study, bundle = screen_bundle
    broken = copy.deepcopy(bundle)
    broken["execution"]["execution"]["submitted_calls"] -= 1
    broken["execution"]["sha256"] = content_hash(broken["execution"]["execution"])
    with pytest.raises(ValueError, match="invalid answer-focus evidence"):
        validate_answer_focus_screen(study, broken, allow_synthetic=True)

    broken = copy.deepcopy(bundle)
    broken["reviews"]["answer-focus"]["review"]["attestation"]["independent"] = False
    broken["reviews"]["answer-focus"]["sha256"] = content_hash(
        broken["reviews"]["answer-focus"]["review"],
    )
    with pytest.raises(ValueError, match="invalid answer-focus evidence"):
        validate_answer_focus_screen(study, broken, allow_synthetic=True)


@pytest.mark.asyncio
async def test_confirmation_execution_binds_screen_hashes_and_synthetic_label(screen_bundle, tmp_path):
    study, screen = screen_bundle
    screen_budget = screen["budget"]
    run_directory = tmp_path / "confirmation-run"
    budget = _ready_confirmation_budget(study, run_directory, screen_budget, screen)
    execution = await run_answer_focus_stage(
        study, budget, approval_sha256=budget["sha256"],
        funding_assumption_accepted=True, api_key="synthetic-answer-focus-key",
        transport=httpx.MockTransport(_synthetic_reply), screen_evidence=screen,
    )
    journals = {
        variant: [json.loads(line) for line in
                  (run_directory / variant / "calls.jsonl").read_text(encoding="utf-8").splitlines()]
        for variant in ("control", "answer-focus")
    }
    checked = validate_answer_focus_execution(
        study, budget, execution, journals, allow_synthetic=True,
    )
    assert checked["stage"] == "confirmation"
    assert checked["submitted_calls"] == 156
    assert execution["execution"]["screen_synthetic"] is True

    forged = copy.deepcopy(execution)
    forged["execution"]["screen_synthetic"] = False
    forged["sha256"] = content_hash(forged["execution"])
    with pytest.raises(ValueError, match="invalid answer-focus evidence"):
        validate_answer_focus_execution(
            study, budget, forged, journals, allow_synthetic=True,
        )


def test_evidence_rejects_nested_non_json_journal_values(screen_bundle):
    study, bundle = screen_bundle
    journals = copy.deepcopy(bundle["journals"])
    journals["control"][0]["nested"] = {"items": (1, 2)}
    with pytest.raises(ValueError) as exc:
        validate_answer_focus_execution(
            study, bundle["budget"], bundle["execution"], journals,
            allow_synthetic=True,
        )
    assert exc.value.__cause__ is None


def test_stage_exports_are_private_at_creation(screen_bundle):
    _study_envelope, bundle = screen_bundle
    root = Path(bundle["budget"]["budget"]["run_directory"])
    assert root.stat().st_mode & 0o777 == 0o700
    for variant in ("control", "answer-focus"):
        child = root / variant
        assert child.stat().st_mode & 0o777 == 0o700
        assert (child / "calls.jsonl").stat().st_mode & 0o777 == 0o600
        evidence = child / "evidence"
        assert evidence.stat().st_mode & 0o777 == 0o700
        for path in evidence.iterdir():
            assert path.stat().st_mode & 0o777 == 0o600



def test_private_evidence_export_matches_standard_shape_and_bytes(screen_bundle, tmp_path):
    from agora.evaluation import export_evidence
    from agora.evaluation_answer_focus_provider import _export_private_evidence

    study, bundle = screen_bundle
    plan = study["study"]["plans"]["control"]
    result = bundle["execution"]["execution"]["results"]["control"]
    standard = tmp_path / "standard"
    private = tmp_path / "private"
    export_evidence(standard, plan, result)
    _export_private_evidence(private, plan, result)
    assert {path.name for path in standard.iterdir()} == {path.name for path in private.iterdir()}
    for expected in standard.iterdir():
        actual = private / expected.name
        assert actual.read_bytes() == expected.read_bytes()
        assert actual.stat().st_mode & 0o777 == 0o600
