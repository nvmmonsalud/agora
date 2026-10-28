import copy

import pytest

from agora.evaluation_energy_ma_plan import call_schedule
from agora.evaluation_energy_ma_result import assemble_result, validate_result
from tests.energy_ma_fixtures import completed_calls, plan


def test_result_preserves_raw_capture_surfaces_and_derives_selected_answers():
    envelope = plan()
    calls = completed_calls(envelope)
    raw = copy.deepcopy(calls[0]["response"])
    raw["response"]["auxiliary_text"] = ["synthetic auxiliary string"]
    from agora.evaluation_structured import capture_response
    import json
    raw = capture_response(raw_payload=json.dumps({"raw": "payload"}).encode(),
                           text=calls[0]["response"]["response"]["text"],
                           auxiliary_text=["synthetic auxiliary string"], finish_reason="stop")
    calls[0]["response"] = raw
    result = assemble_result(envelope, calls)
    body = validate_result(envelope, result, allow_synthetic=True)
    assert body["calls"][0]["response"] == raw
    assert body["calls"][0]["response"]["response"]["auxiliary_text"] == ["synthetic auxiliary string"]
    assert len(body["calls"]) == 42
    assert [answer["arm"] for answer in body["answers"][:2]] == ["single", "council"]
    assert body["can_advance"] is False and body["m4"] == "hold"


@pytest.mark.parametrize("mutation", ["missing", "duplicate", "reordered"])
def test_result_refuses_incomplete_duplicate_or_reordered_call_schedule(mutation):
    envelope = plan()
    calls = completed_calls(envelope)
    if mutation == "missing":
        calls.pop()
    elif mutation == "duplicate":
        calls[-1] = copy.deepcopy(calls[-2])
    else:
        calls[0], calls[1] = calls[1], calls[0]
    with pytest.raises(ValueError):
        assemble_result(envelope, calls)


def test_result_refuses_unknown_usage_and_changed_round_two_peer_request():
    envelope = plan()
    calls = completed_calls(envelope)
    calls[0]["usage"]["total_tokens"] = None
    with pytest.raises(ValueError):
        assemble_result(envelope, calls)
    calls = completed_calls(envelope)
    council_round_two = next(i for i, row in enumerate(call_schedule(envelope))
                             if row["arm"] == "council" and row["round"] == 2)
    calls[council_round_two]["request"]["messages"][-1]["content"] += " mutated peer"
    with pytest.raises(ValueError):
        assemble_result(envelope, calls)


def test_result_refuses_real_declaration_and_requires_literal_synthetic_opt_in():
    envelope = plan()
    result = assemble_result(envelope, completed_calls(envelope))
    with pytest.raises(ValueError):
        validate_result(envelope, result)
    forged = copy.deepcopy(result)
    forged["result"]["synthetic"] = False
    from agora.provenance import content_hash
    forged["sha256"] = content_hash(forged["result"])
    with pytest.raises(ValueError):
        validate_result(envelope, forged, allow_synthetic=True)


def test_result_reconstructs_selection_instead_of_accepting_caller_selection():
    envelope = plan()
    result = assemble_result(envelope, completed_calls(envelope))
    result["result"]["answers"][0]["selected_call"] = "invented-winner"
    from agora.provenance import content_hash
    result["sha256"] = content_hash(result["result"])
    with pytest.raises(ValueError):
        validate_result(envelope, result, allow_synthetic=True)


def test_empty_completed_text_is_preserved_as_data():
    from agora.evaluation_structured import capture_response
    import json

    envelope = plan()
    calls = completed_calls(envelope)
    calls[0]["response"] = capture_response(raw_payload=json.dumps({"text": ""}).encode(),
                                             text="", auxiliary_text=[], finish_reason="stop")
    result = assemble_result(envelope, calls)
    body = validate_result(envelope, result, allow_synthetic=True)
    assert body["calls"][0]["response"]["response"]["text"] == ""


def test_reached_recorded_token_stop_refuses_even_zero_usage_next_call():
    envelope = plan()
    calls = completed_calls(envelope)
    calls[0]["usage"] = {"prompt_tokens": 500_000, "completion_tokens": 0, "total_tokens": 500_000}
    for call in calls[1:]:
        call["usage"] = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    with pytest.raises(ValueError):
        assemble_result(envelope, calls)


def test_token_stop_allows_one_below_until_final_row_and_exact_final_boundary():
    envelope = plan()
    calls = completed_calls(envelope)
    calls[0]["usage"] = {"prompt_tokens": 499_999, "completion_tokens": 0, "total_tokens": 499_999}
    for call in calls[1:]:
        call["usage"] = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    body = validate_result(envelope, assemble_result(envelope, calls), allow_synthetic=True)
    assert body["recorded_tokens"] == 499_999

    calls = completed_calls(envelope)
    for call in calls[:-1]:
        call["usage"] = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    calls[-1]["usage"] = {"prompt_tokens": 500_000, "completion_tokens": 0, "total_tokens": 500_000}
    body = validate_result(envelope, assemble_result(envelope, calls), allow_synthetic=True)
    assert body["recorded_tokens"] == 500_000


def test_oversized_base64_is_rejected_before_capture_decoder(monkeypatch):
    import agora.evaluation_energy_ma_result as result_module

    calls = []
    original = result_module._validated_capture

    def recording_decoder(response):
        calls.append(True)
        return original(response)

    monkeypatch.setattr(result_module, "_validated_capture", recording_decoder)
    oversized = {"sha256": "0" * 64, "response": {
        "raw_payload_base64": "A" * 20, "text": "", "auxiliary_text": [],
    }}
    with pytest.raises(ValueError):
        result_module._payload(oversized, 100, 10)
    assert calls == []

    class DerivedString(str):
        pass

    nonnative = {"sha256": "0" * 64, "response": {
        "raw_payload_base64": DerivedString("e30="), "text": "", "auxiliary_text": [],
    }}
    with pytest.raises(ValueError):
        result_module._payload(nonnative, 100, 10)
    assert calls == []
