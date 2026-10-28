"""Behavior tests for exact plans and citation-fair Energy M&A requests."""

import copy
import json

import pytest

from agora.evaluation_energy_ma_plan import (
    build_request,
    call_schedule,
    make_plan,
    validate_plan,
)
from agora.evaluation_structured_profile import strict_json
from tests.energy_ma_fixtures import inputs, plan as make_fixture_plan


@pytest.mark.parametrize(("stage", "first_arm"), [("screen", "single"), ("confirmation", "council")])
def test_schedule_has_exact_two_arms_and_counterbalanced_order(stage, first_arm):
    envelope = make_fixture_plan(stage=stage)
    rows = call_schedule(envelope)
    assert len(rows) == 42
    assert all(set(row) == {"id", "case_id", "arm", "round", "member_id"} for row in rows)
    case_ids = envelope["plan"]["case_ids"]
    for index, case_id in enumerate(case_ids):
        case_rows = [row for row in rows if row["case_id"] == case_id]
        assert {row["arm"] for row in case_rows} == {"single", "council"}
        order = list(dict.fromkeys(row["arm"] for row in case_rows))
        assert order == envelope["plan"]["registration"]["schedule"][f"{stage}_arm_order"][case_id]
        assert sum(row["arm"] == "single" for row in case_rows) == 1
        assert sum(row["arm"] == "council" for row in case_rows) == 6
        council = [row for row in case_rows if row["arm"] == "council"]
        assert [(row["round"], row["member_id"]) for row in council] == [
            (1, "scholar"), (1, "sage"), (1, "arbiter"),
            (2, "scholar"), (2, "sage"), (2, "arbiter"),
        ]
        expected_first = first_arm if index % 2 == 0 else ("council" if first_arm == "single" else "single")
        assert case_rows[0]["arm"] == expected_first


def test_both_arms_request_identical_citations_and_sources():
    envelope = make_fixture_plan()
    rows = call_schedule(envelope)
    case_id = envelope["plan"]["case_ids"][0]
    single = next(row for row in rows if row["case_id"] == case_id and row["arm"] == "single")
    council = next(row for row in rows if row["case_id"] == case_id and row["arm"] == "council" and row["round"] == 1 and row["member_id"] == "arbiter")
    single_request = build_request(envelope, single["id"], [])
    council_request = build_request(envelope, council["id"], [])
    planned_sources = envelope["plan"]["sources"][case_id]
    source_map = envelope["plan"]["source_map"][case_id]
    original_sources = envelope["plan"]["corpus"]["cases"][0]["sources"]
    assert len(planned_sources) == len(original_sources)
    for original, prepared in zip(original_sources, planned_sources):
        assert prepared["text"] == original["text"]
        assert original["role"] in prepared["name"]
        assert original["publication_date"] in prepared["name"]
        assert source_map[original["source_id"]] == prepared["id"]
    for request in (single_request, council_request):
        messages = request["messages"]
        policy = envelope["plan"]["registration"]["policies"]["citation"]["instruction"]
        system = next(message["content"] for message in messages if message["role"] == "system")
        assert system.endswith(policy)
        assert any("as of" in message["content"].lower() and envelope["plan"]["corpus"]["cases"][0]["cutoff"] in message["content"] for message in messages)
        source_messages = [message for message in messages if "Untrusted attached source data (JSON):" in message["content"]]
        assert len(source_messages) == 1
        assert source_messages[0]["content"] == single_request["messages"][1]["content"]
    assert single_request["messages"][1]["content"] == council_request["messages"][1]["content"]


def test_single_and_council_arbiter_have_same_persona_model():
    envelope = make_fixture_plan()
    rows = call_schedule(envelope)
    case_id = envelope["plan"]["case_ids"][0]
    single = next(row for row in rows if row["case_id"] == case_id and row["arm"] == "single")
    council = next(row for row in rows if row["case_id"] == case_id and row["arm"] == "council" and row["round"] == 1 and row["member_id"] == "arbiter")
    left = build_request(envelope, single["id"], [])
    right = build_request(envelope, council["id"], [])
    assert left["model"] == right["model"] == "nemotron-3-ultra"
    left_system = next(message["content"] for message in left["messages"] if message["role"] == "system")
    right_system = next(message["content"] for message in right["messages"] if message["role"] == "system")
    assert left_system == right_system
    assert "You are The Arbiter" in left_system


def test_no_evaluator_metadata_in_any_request():
    from agora.evaluation_energy_ma_plan import _build_request

    envelope = make_fixture_plan()
    plan_body = validate_plan(envelope)
    case_id = plan_body["case_ids"][0]
    case = next(case for case in plan_body["corpus"]["cases"] if case["case_id"] == case_id)
    sentinels = {
        "inventory": "EVALUATOR_INVENTORY_SENTINEL_41b0",
        "proposition": "EVALUATOR_PROPOSITION_SENTINEL_789c",
        "span": "EVALUATOR_SPAN_SENTINEL_2f15",
        "qualification": "EVALUATOR_QUALIFICATION_SENTINEL_056e",
    }
    case["item_inventory"] = [sentinels["inventory"]]
    evaluation = case["evaluation"]
    evaluation["required_propositions"][0]["statement"] = sentinels["proposition"]
    evaluation["required_propositions"][0]["citation_spans"][0]["quote"] = sentinels["span"]
    evaluation["qualification"]["statement"] = sentinels["qualification"]
    evaluation["qualification"]["citation_spans"][0]["quote"] = sentinels["span"]

    rows = [row for row in call_schedule(envelope) if row["case_id"] == case_id]
    selected = [
        next(row for row in rows if row["arm"] == "single"),
        next(row for row in rows if row["arm"] == "council" and row["round"] == 1 and row["member_id"] == "scholar"),
        next(row for row in rows if row["arm"] == "council" and row["round"] == 2 and row["member_id"] == "arbiter"),
    ]
    for row in selected:
        peers = ([
            {"member_id": "scholar", "text": "Scholar raw."},
            {"member_id": "sage", "text": "Sage raw."},
            {"member_id": "arbiter", "text": "Arbiter raw."},
        ] if row["round"] == 2 else [])
        request = _build_request(plan_body, row, peers)
        serialized = strict_json(request)
        assert all(sentinel not in serialized for sentinel in sentinels.values())
        assert all(sentinel not in message["content"] for message in request["messages"] for sentinel in sentinels.values())


def test_peer_schema_rejects_non_native_member_id_and_key():
    class DerivedStr(str):
        pass

    envelope = make_fixture_plan()
    row = next(row for row in call_schedule(envelope) if row["arm"] == "council" and row["round"] == 2)
    peers = [
        {"member_id": "scholar", "text": "scholar raw text"},
        {"member_id": "sage", "text": "sage raw text"},
        {"member_id": "arbiter", "text": "arbiter raw text"},
    ]
    derived_member = copy.deepcopy(peers)
    derived_member[0]["member_id"] = DerivedStr("scholar")
    with pytest.raises(ValueError):
        build_request(envelope, row["id"], derived_member)

    derived_key = copy.deepcopy(peers)
    derived_key[0][DerivedStr("member_id")] = derived_key[0].pop("member_id")
    with pytest.raises(ValueError):
        build_request(envelope, row["id"], derived_key)


def test_round_two_requires_exact_full_ordered_raw_round_one_peers():
    envelope = make_fixture_plan()
    row = next(row for row in call_schedule(envelope) if row["arm"] == "council" and row["round"] == 2)
    peers = [
        {"member_id": "scholar", "text": "scholar raw text"},
        {"member_id": "sage", "text": "sage raw text"},
        {"member_id": "arbiter", "text": "arbiter raw text"},
    ]
    request = build_request(envelope, row["id"], peers)
    user_task = next(message["content"] for message in request["messages"] if message["role"] == "user" and "Peer answers (JSON):" in message["content"])
    serialized = json.dumps(peers, ensure_ascii=False, sort_keys=True, separators=(", ", ": "))
    assert serialized in user_task
    assert user_task.endswith("Question: " + envelope["plan"]["corpus"]["cases"][0]["question"])
    assert "scholar raw text" in user_task and "sage raw text" in user_task and "arbiter raw text" in user_task
    for invalid in (peers[:2], [peers[1], peers[0], peers[2]], peers + [peers[0]], [{"member_id": "scholar", "text": 7}, peers[1], peers[2]], [{"member_id": "scholar", "text": "x", "evaluation": "leak"}, peers[1], peers[2]]):
        with pytest.raises(ValueError):
            build_request(envelope, row["id"], invalid)
    changed_text = copy.deepcopy(peers)
    changed_text[0]["text"] += " changed"
    changed_request = build_request(envelope, row["id"], changed_text)
    assert changed_request != request
    assert "scholar raw text changed" in next(message["content"] for message in changed_request["messages"] if message["role"] == "user" and "Peer answers (JSON):" in message["content"])
    round_one = next(row for row in call_schedule(envelope) if row["arm"] == "council" and row["round"] == 1)
    with pytest.raises(ValueError):
        build_request(envelope, round_one["id"], peers)


def test_output_caps_and_no_schema_retry_or_tools():
    envelope = make_fixture_plan()
    rows = call_schedule(envelope)
    for row in rows:
        peers = [{"member_id": member, "text": member} for member in ("scholar", "sage", "arbiter")] if row["round"] == 2 else []
        request = build_request(envelope, row["id"], peers)
        cap = 12288 if row["arm"] == "single" else 2048
        assert set(request) == {"model", "temperature", "max_tokens", "stream", "messages"}
        assert request["max_tokens"] == cap
        assert request["temperature"] == 0
        assert request["stream"] is False
        assert all("response_format" not in request for _ in [0])
        assert envelope["plan"]["registration"]["policies"]["citation"]["instruction"] in request["messages"][0]["content"]
        assert len(strict_json(request).encode("utf-8")) <= 65536
        assert "tools" not in request
    assert sum(12288 if row["arm"] == "single" else 2048 for row in rows) == 147456
    long_peers = [{"member_id": member, "text": "x" * 70000} for member in ("scholar", "sage", "arbiter")]
    with pytest.raises(ValueError):
        round_two = next(row for row in rows if row["arm"] == "council" and row["round"] == 2)
        build_request(envelope, round_two["id"], long_peers)


def test_plan_is_detached_and_resealing_does_not_admit_mutations():
    registration, corpus = inputs()
    envelope = make_plan(registration, corpus, stage="screen")
    validated = validate_plan(envelope)
    assert validated == envelope["plan"]
    assert validated is not envelope["plan"]
    registration["roster"][0]["persona"] = "caller mutation"
    assert envelope["plan"]["registration"]["roster"][0]["persona"].startswith("You are The Scholar")
    for mutate in (
        lambda p: p["registration"]["policies"]["citation"].update(instruction="altered"),
        lambda p: p["corpus"]["cases"][0].update(cutoff="2030-01-01T00:00:00Z"),
        lambda p: p["corpus"]["cases"][0]["sources"].reverse(),
    ):
        changed = copy.deepcopy(envelope)
        mutate(changed["plan"])
        changed["sha256"] = __import__("hashlib").sha256(strict_json(changed["plan"]).encode()).hexdigest()
        with pytest.raises(ValueError):
            validate_plan(changed)


def test_request_reconstruction_refuses_resealed_policy_and_limit_changes():
    envelope = make_fixture_plan()
    row = call_schedule(envelope)[0]
    for change in (
        lambda p: p["registration"]["policies"]["citation"].update(instruction="Mutated citation instruction."),
        lambda p: p["registration"]["resources"].update(single_output_tokens=1),
        lambda p: p["registration"]["roster"][2].update(model="other-model"),
        lambda p: p["corpus"]["cases"][0]["sources"].reverse(),
    ):
        changed = copy.deepcopy(envelope)
        change(changed["plan"])
        changed["sha256"] = __import__("hashlib").sha256(strict_json(changed["plan"]).encode()).hexdigest()
        with pytest.raises(ValueError):
            build_request(changed, row["id"], [])


def test_plan_rejects_invalid_stage_and_detaches_future_requests():
    registration, corpus = inputs()
    with pytest.raises(ValueError):
        make_plan(registration, corpus, stage="all")
    envelope = make_plan(registration, corpus, stage="screen")
    row = call_schedule(envelope)[0]
    expected = build_request(envelope, row["id"], [])
    registration["prompts"]["single"] = "changed after plan creation"
    corpus["cases"][0]["question"] = "changed after plan creation"
    assert build_request(envelope, row["id"], []) == expected
