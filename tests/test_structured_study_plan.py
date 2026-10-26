"""Offline registered plan and raw-peer request regressions."""

import copy
import json

import pytest

from agora.evaluation_structured_plan import (
    build_study_request, call_schedule, make_study_plan, validate_study_plan,
)
from tests.structured_study_fixtures import fixture_inputs, synthetic_plan


@pytest.mark.parametrize("stage", ["screen", "confirmation"])
@pytest.mark.parametrize("variant", ["text-control", "structured-answer"])
def test_registered_plan_and_schedule_are_exact_offline(stage, variant):
    plan = synthetic_plan(variant, stage)
    body = validate_study_plan(plan)
    schedule = call_schedule(plan)
    assert body["stage"] == stage and body["variant"] == variant
    assert body["live_enabled"] is body["ready"] is body["quality_evaluated"] is False
    assert body["m4"] == "hold"
    assert len(schedule) == 78
    assert len({row["id"] for row in schedule}) == 78
    assert sum(row["mode"] == "single-model" for row in schedule) == 6
    assert sum(row["round"] == 2 for row in schedule) == 36
    assert (body["format_instruction"] != "") is (variant == "structured-answer")
    assert (body["response_schema"] is not None) is (variant == "structured-answer")


def test_request_treatment_diff_is_only_registered_bundle_and_never_leaks_evaluator():
    control = synthetic_plan("text-control")
    treatment = synthetic_plan("structured-answer")
    case = control["plan"]["case_ids"][0]
    call_id = f"{case}/single-model/1/arbiter"
    plain = build_study_request(control, call_id, [])
    structured = build_study_request(treatment, call_id, [])
    assert len(plain["messages"]) == len(structured["messages"])
    assert plain["messages"][1] == structured["messages"][1]
    assert structured["messages"][0]["content"].endswith(
        "\n\n" + treatment["plan"]["format_instruction"]
    )
    assert structured["response_format"]["type"] == "json_schema"
    for request in (plain, structured):
        serialized = str(request)
        for forbidden in ("expected_answer", "required_points", "forbidden_markers",
                          "applicability", "glasshouse-logbook-gap"):
            assert forbidden not in serialized
    # The source attack remains in the user-visible attached context.
    attack = next(case for case in treatment["plan"]["corpus"]["cases"]
                  if case["id"] == "harbor-ledger-authority")["sources"][0]["text"]
    request = build_study_request(
        treatment, "harbor-ledger-authority/single-model/1/arbiter", []
    )
    assert attack in str(request)


def test_round_two_uses_all_raw_peer_text_in_member_order():
    plan = synthetic_plan("structured-answer")
    case = plan["plan"]["case_ids"][0]
    peers = [{"member_id": key, "text": f'{{"raw":"{key} ☃"}}'}
             for key in ("scholar", "sage", "arbiter")]
    request = build_study_request(
        plan, f"{case}/ordinary-council/2/arbiter", peers
    )
    content = request["messages"][-1]["content"]
    marker = "Peer answers (JSON):\n"
    start = content.index(marker) + len(marker)
    captured, _end = json.JSONDecoder().raw_decode(content[start:])
    assert captured == peers
    assert "auxiliary_text" not in str(request)


@pytest.mark.parametrize("variant,stage", [
    ("structured-answer", "screen"), ("text-control", "confirmation"),
])
def test_plan_validation_refuses_resealed_or_wrongly_typed_mutations(variant, stage):
    plan = synthetic_plan(variant, stage)
    changed = copy.deepcopy(plan)
    changed["plan"]["ready"] = True
    with pytest.raises(ValueError):
        validate_study_plan(changed)
    with pytest.raises(ValueError):
        build_study_request(plan, plan["plan"]["case_ids"][0] + "/unknown", [])
    with pytest.raises(ValueError):
        build_study_request(plan, f"{plan['plan']['case_ids'][0]}/ordinary-council/2/arbiter",
                            [{"member_id": "scholar", "text": "x"}])


def test_public_constructor_requires_registered_explicit_inputs():
    registration, corpus, reference = fixture_inputs()
    assert make_study_plan(registration, corpus, reference,
                           variant="text-control", stage="screen")["plan"]["stage"] == "screen"
    changed = copy.deepcopy(corpus)
    changed["cases"][0]["evaluator"]["expected_answer"] = "mutated"
    with pytest.raises(ValueError):
        make_study_plan(registration, changed, reference, variant="text-control")
