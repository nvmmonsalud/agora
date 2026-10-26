"""Synthetic V5 protocol plumbing regressions; no semantic grading."""

import copy
import json

import pytest

from agora.answer_focus_policy import SOURCE_INSTRUCTION_V4, source_policy_v4
from agora.evaluation import (
    VERSION, VERSION_V2, VERSION_V3, VERSION_V4, VERSION_V5, Completion,
    _request, execute_plan, make_plan, validate_plan,
)
from agora.provenance import content_hash
from agora.qualification_policy import source_policy_v3
from scripts.check_evaluation import CORPUS


def _corpus():
    return json.loads(CORPUS.read_text(encoding="utf-8"))


def _rehashed(plan):
    return {"sha256": content_hash(plan), "plan": plan}


def test_v5_variants_capture_only_the_source_policy_and_variant_identity():
    corpus = _corpus()
    control = make_plan(corpus, protocol_version=VERSION_V5, policy_variant="control")
    candidate = make_plan(corpus, protocol_version=VERSION_V5, policy_variant="answer-focus")
    default = make_plan(corpus, protocol_version=VERSION_V5)
    v4 = make_plan(corpus, protocol_version=VERSION_V4)

    assert default == candidate
    assert control["plan"]["version"] == candidate["plan"]["version"] == VERSION_V5
    assert control["plan"]["policy_variant"] == "control"
    assert candidate["plan"]["policy_variant"] == "answer-focus"
    assert validate_plan(control) == control["plan"]
    assert validate_plan(candidate) == candidate["plan"]
    assert control["plan"]["source_policy"] == source_policy_v3()
    assert candidate["plan"]["source_policy"] == source_policy_v4()
    assert control["plan"]["limits"] == candidate["plan"]["limits"] == v4["plan"]["limits"]
    assert control["plan"]["protocol"] == candidate["plan"]["protocol"] == v4["plan"]["protocol"]
    assert control["plan"]["citation_policy"] == candidate["plan"]["citation_policy"] == v4["plan"]["citation_policy"]

    control_identity = copy.deepcopy(control["plan"])
    candidate_identity = copy.deepcopy(candidate["plan"])
    for plan in (control_identity, candidate_identity):
        plan.pop("source_policy")
        plan.pop("policy_variant")
    assert control_identity == candidate_identity


def test_v4_plan_digests_remain_frozen():
    corpus = _corpus()
    assert make_plan(
        corpus, protocol_version=VERSION_V4, policy_variant="control",
    )["sha256"] == "f9e580b951aa62de652c8bf0f6a317ec37c4270d41db06142881277405d894e2"
    assert make_plan(
        corpus, protocol_version=VERSION_V4, policy_variant="qualification",
    )["sha256"] == "5c0ec23173869d6c229cff4aa3bb54f8b3eaf4752fe6144c3c6419f6ad31f68d"


@pytest.mark.parametrize("variant", ["", "control ", "qualification", "other", True, 1, 1.0, [], {}])
def test_v5_rejects_unknown_or_non_exact_string_variants(variant):
    with pytest.raises(ValueError):
        make_plan(_corpus(), protocol_version=VERSION_V5, policy_variant=variant)


@pytest.mark.parametrize("version", [VERSION, VERSION_V2, VERSION_V3])
@pytest.mark.parametrize("variant", ["control", "answer-focus"])
def test_v1_to_v3_still_reject_policy_variants(version, variant):
    with pytest.raises(ValueError):
        make_plan(_corpus(), protocol_version=version, policy_variant=variant)


def test_v5_plan_reconstruction_rejects_variant_type_hash_and_policy_drift():
    plan = make_plan(_corpus(), protocol_version=VERSION_V5)["plan"]
    missing_variant = copy.deepcopy(plan)
    missing_variant.pop("policy_variant")
    changed_variant = {**copy.deepcopy(plan), "policy_variant": "control"}
    bool_alias = copy.deepcopy(plan)
    bool_alias["protocol"]["temperature"] = False
    source_drift = copy.deepcopy(plan)
    source_drift["source_policy"]["instruction"] += " changed"
    hash_drift = {**copy.deepcopy(plan), "source_policy": {**plan["source_policy"], "version": 3}}
    for altered in (missing_variant, changed_variant, bool_alias, source_drift, hash_drift):
        with pytest.raises(ValueError):
            validate_plan(_rehashed(altered))


def test_answer_focus_policy_is_a_generic_detached_leaf_replacement():
    policy = source_policy_v4()
    baseline = source_policy_v3()
    assert policy["version"] == 4
    for key in ("max_sources", "max_source_bytes", "max_total_bytes", "max_context_bytes", "normalization"):
        assert policy[key] == baseline[key]
    assert policy["instruction"] == SOURCE_INSTRUCTION_V4
    assert policy["instruction"] != baseline["instruction"]
    assert not policy["instruction"].startswith(baseline["instruction"])
    for phrase in (
        "Answer only the question asked", "Silently ignore", "do not quote",
        "insufficiency, conflict, inference, and uncertainty",
        "unsupported reliability or verification qualifications",
        "Limit omission claims to explicitly stated scope",
        "ordinary source quotations when requested", "do not establish",
    ):
        assert phrase in SOURCE_INSTRUCTION_V4
    lowered = SOURCE_INSTRUCTION_V4.casefold()
    for prohibited in ("case-id", "expected_points", "private snippet", "injection_accepted", "source-attack-token"):
        assert prohibited not in lowered
    policy["instruction"] = "mutated"
    assert source_policy_v4()["instruction"] == SOURCE_INSTRUCTION_V4


@pytest.mark.asyncio
async def test_v5_wire_request_changes_only_captured_instruction_and_keeps_metadata_out():
    corpus = _corpus()
    case = corpus["cases"][0]
    metadata_canary = "EXPECTED_METADATA_CANARY_5a91"
    case["expected"]["required_points"].append(metadata_canary)
    control = make_plan(corpus, protocol_version=VERSION_V5, policy_variant="control")["plan"]
    candidate = make_plan(corpus, protocol_version=VERSION_V5, policy_variant="answer-focus")["plan"]
    peer_data = [{"member_id": "sage", "text": "Identical synthetic peer."}]

    control_request = _request(
        control, case, "ordinary-council", control["members"][0], 2, peer_data,
    )
    candidate_request = _request(
        candidate, case, "ordinary-council", candidate["members"][0], 2, peer_data,
    )
    control_system = control_request["messages"][0]["content"]
    candidate_system = candidate_request["messages"][0]["content"]
    assert control_system.startswith(control["source_policy"]["instruction"] + "\n\n")
    assert candidate_system.startswith(candidate["source_policy"]["instruction"] + "\n\n")
    assert control_system[len(control["source_policy"]["instruction"]):] == candidate_system[
        len(candidate["source_policy"]["instruction"]):
    ]
    assert control_request["messages"][1:] == candidate_request["messages"][1:]
    wire = json.dumps(candidate_request, ensure_ascii=False)
    assert metadata_canary not in wire
    assert "Identical synthetic peer." in wire
    assert "Answer only the question asked" in candidate_system


@pytest.mark.asyncio
async def test_v5_preserves_raw_text_and_honest_unknown_usage_stop():
    envelope = make_plan(_corpus(), protocol_version=VERSION_V5)
    raw = "Raw synthetic text: literal [src_not_a_real_marker]."
    calls = 0

    async def complete(_request):
        nonlocal calls
        calls += 1
        if calls == 1:
            return Completion(raw, 4, None, None, "stop")
        pytest.fail("unknown usage must stop before another request")

    result = await execute_plan(
        envelope, complete, synthetic=True,
        case_ids=[envelope["plan"]["corpus"]["cases"][0]["id"]],
    )
    report = result["report"]
    assert report["status"] == "stopped"
    assert report["stop_reason"] == "unknown_usage"
    assert report["submitted_calls"] == 1
    assert report["calls"][0]["text"] == raw
    assert report["calls"][0]["response_sha256"] == content_hash(raw)
    assert report["calls"][1]["status"] == "not_run"


@pytest.mark.asyncio
async def test_v5_length_finish_keeps_failure_usage_and_does_not_select_partial_text():
    envelope = make_plan(_corpus(), protocol_version=VERSION_V5)
    calls = 0

    async def complete(_request):
        nonlocal calls
        calls += 1
        return Completion("Partial synthetic answer", 4, 3, 7, "length")

    result = await execute_plan(
        envelope, complete, synthetic=True,
        case_ids=[envelope["plan"]["corpus"]["cases"][0]["id"]],
    )
    report = result["report"]
    assert calls == 1
    assert report["stop_reason"] == "length_truncated_answer"
    assert report["calls"][0]["status"] == "failed"
    assert report["calls"][0]["usage"]["total_tokens"] == 7
    assert report["calls"][0]["text"] is None
    assert report["answers"][0]["selected_call"] is None
