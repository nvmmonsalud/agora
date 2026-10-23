"""Offline harness acceptance: mechanics, provenance and fail-stop, never quality."""

import asyncio
import copy
import csv
import json

import pytest

from agora.citations import CITATION_INSTRUCTION
from agora.evaluation import Completion, execute_plan, export_evidence, make_plan, validate_plan
from agora.provenance import content_hash
from agora.sources import SOURCE_INSTRUCTION, source_context
from scripts.check_evaluation import CORPUS
from scripts.evaluate import main


@pytest.fixture
def plan():
    return make_plan(json.loads(CORPUS.read_text(encoding="utf-8")))


async def fake(request):
    return Completion("Synthetic response", 12, 8, 20)


def test_plan_freezes_all_inputs_and_equal_aggregate_output(plan):
    assert plan == make_plan(json.loads(CORPUS.read_text(encoding="utf-8")))
    payload = validate_plan(plan)
    assert payload["limits"]["max_calls"] == 104
    assert payload["limits"]["max_requested_output_tokens"] == 73728
    assert payload["protocol"]["single_output_tokens"] == 6 * payload["protocol"]["council_call_output_tokens"]
    assert payload["live_enabled"] is False and payload["maximum_live_cost"] is None
    payload["members"][0]["model"] = "changed"
    assert plan["plan"]["members"][0]["model"] != "changed"


@pytest.mark.parametrize("rehash", [False, True])
@pytest.mark.parametrize("key", ["members", "prompts", "sources", "protocol", "version", "live_enabled"])
def test_changed_plan_cannot_execute(plan, key, rehash):
    changed = copy.deepcopy(plan)
    changed["plan"][key] = "changed"
    if rehash:
        changed["sha256"] = content_hash(changed["plan"])
    with pytest.raises(ValueError):
        validate_plan(changed)


@pytest.mark.parametrize("rehash", [False, True])
def test_json_type_changes_cannot_bypass_plan_identity(plan, rehash):
    changed = copy.deepcopy(plan)
    changed["plan"]["protocol"]["temperature"] = False
    if rehash:
        changed["sha256"] = content_hash(changed["plan"])
    with pytest.raises(ValueError):
        validate_plan(changed)


@pytest.mark.parametrize("value", [0, -1, True, float("inf"), float("nan"), 121])
def test_invalid_timeout_rejected(value):
    with pytest.raises(ValueError):
        make_plan(json.loads(CORPUS.read_text()), call_timeout=value)


@pytest.mark.asyncio
async def test_full_protocol_sources_requests_peers_and_no_answer_leak(plan):
    # Put a sentinel in review-only expectations; callbacks never receive it.
    corpus = copy.deepcopy(plan["plan"]["corpus"])
    corpus["cases"][0]["expected"]["required_points"].append("REVIEW_ONLY_SENTINEL")
    plan = make_plan(corpus)
    observed = []

    async def complete(request):
        observed.append(copy.deepcopy(request))
        request["messages"].clear()  # Adapter cannot mutate saved requests.
        return await fake(request)

    result = await execute_plan(plan, complete, synthetic=True)
    report = result["report"]
    assert result["sha256"] == content_hash(report)
    assert report["status"] == "completed" and report["submitted_calls"] == 104
    assert report["quality_evaluated"] is False and report["synthetic"] is True
    assert report["recorded_tokens"] == 2080 and report["usage_incomplete_calls"] == 0
    assert sum(r["max_tokens"] for r in observed) == 73728
    assert "REVIEW_ONLY_SENTINEL" not in json.dumps(observed)
    for call, request in zip(report["calls"], observed):
        assert call["request"] == request and call["request_sha256"] == content_hash(request)
        assert SOURCE_INSTRUCTION in request["messages"][0]["content"]
        assert (CITATION_INSTRUCTION in request["messages"][0]["content"]) == (call["mode"] == "grounded-council")
        context = source_context(plan["plan"]["sources"][call["case_id"]])
        assert sum(m["content"] == context for m in request["messages"]) == 1
    for case in corpus["cases"]:
        for mode in ("ordinary-council", "grounded-council"):
            round2 = [c for c in report["calls"] if c["case_id"] == case["id"] and c["mode"] == mode and c["round"] == 2]
            assert len({c["request"]["messages"][-1]["content"] for c in round2}) == 1
            assert '"member_id": "scholar"' in round2[0]["request"]["messages"][-1]["content"]
    assert len(report["answers"]) == 24
    assert all(a["selected_call"].endswith("/arbiter") for a in report["answers"])
    assert all(a["citations"]["status"] == "no_citations" for a in report["answers"])


@pytest.mark.asyncio
async def test_control_arms_only_differ_in_instruction_before_outputs_diverge(plan):
    report = (await execute_plan(plan, fake, synthetic=True))["report"]
    calls = report["calls"]
    ordinary = [c["request"] for c in calls if c["mode"] == "ordinary-council"]
    grounded = [copy.deepcopy(c["request"]) for c in calls if c["mode"] == "grounded-council"]
    for plain, cited in zip(ordinary, grounded):
        cited["messages"][0]["content"] = cited["messages"][0]["content"].removesuffix("\n\n" + CITATION_INSTRUCTION)
        assert plain == cited


@pytest.mark.asyncio
async def test_citations_resolved_without_semantic_quality_score(plan):
    source = plan["plan"]["sources"]["supported-price"][0]

    async def cited(request):
        return Completion(f'Unsupported claim [src_deadbeefdeadbeef:L1-L1] [{source["id"]}:L1-L1]', 10, 20, 30)

    report = (await execute_plan(plan, cited, synthetic=True))["report"]
    citation = report["answers"][0]["citations"]
    assert citation["resolved_count"] == 1 and citation["invalid_count"] == 1
    assert citation["items"][1]["quote"] == source["text"].split("\n")[0]
    assert citation["mechanical_only"] is True and report["quality_evaluated"] is False
    assert report["answers"][0]["citation_requested"] is False


@pytest.mark.asyncio
@pytest.mark.parametrize("reply,reason", [
    (Completion("partial", 10, 2, None), "unknown_usage"),
    (Completion("partial", None, None, 12), "unknown_usage"),
    (Completion("partial", -1, 2, 1), "invalid_usage"),
    (Completion("partial", True, 2, 3), "invalid_usage"),
    (Completion("partial", 10, 2, 99), "inconsistent_usage"),
    (Completion(""), "empty_answer"),
    (Completion("x" * 32769, 1, 1, 2), "response_too_large"),
    (Completion("too many tokens", 1, 3073, 3074), "output_limit_exceeded"),
    ("untyped response", "invalid_completion"),
])
async def test_first_problem_stops_batch_without_retry(plan, reply, reason):
    calls = []

    async def complete(request):
        calls.append(request)
        return reply

    report = (await execute_plan(plan, complete, synthetic=True))["report"]
    assert len(calls) == 1 and report["submitted_calls"] == 1
    assert report["status"] == "stopped" and report["stop_reason"] == reason
    assert all(c["status"] == "not_run" for c in report["calls"][1:])
    assert all(c["request"] is None for c in report["calls"][1:])
    if reason == "unknown_usage":
        assert report["calls"][0]["text"] == "partial"
        assert report["usage_incomplete_calls"] == 1


@pytest.mark.asyncio
async def test_adapter_error_preserves_prior_evidence_without_secret_message(plan):
    count = 0

    async def complete(request):
        nonlocal count
        count += 1
        if count == 3:
            raise RuntimeError("SECRET_PROVIDER_ERROR")
        return await fake(request)

    report = (await execute_plan(plan, complete, synthetic=True))["report"]
    assert report["submitted_calls"] == 3 and report["recorded_tokens"] == 40
    assert report["calls"][0]["status"] == "completed"
    assert report["calls"][2]["error"] == "adapter_error"
    assert report["answers"][0]["selected_call"] is not None
    assert report["answers"][1]["selected_call"] is None
    assert "SECRET_PROVIDER_ERROR" not in json.dumps(report)


@pytest.mark.asyncio
async def test_timeout_cancels_call_and_records_stop(plan):
    short = make_plan(plan["plan"]["corpus"], call_timeout=0.01)
    cleaned = []

    async def slow(request):
        try:
            await asyncio.sleep(10)
        finally:
            cleaned.append(True)

    report = (await execute_plan(short, slow, synthetic=True))["report"]
    assert report["submitted_calls"] == 1 and report["stop_reason"] == "timeout"
    assert cleaned == [True]


@pytest.mark.asyncio
async def test_recorded_usage_stop_is_explicit_and_preserves_answer(plan):
    async def expensive(request):
        return Completion("answer", 99999, 1, 100000)

    report = (await execute_plan(plan, expensive, synthetic=True))["report"]
    assert report["submitted_calls"] == 1
    assert report["stop_reason"] == "recorded_token_stop"
    assert report["answers"][0]["selected_call"] is not None


@pytest.mark.asyncio
async def test_exports_bind_evidence_leave_ratings_empty_and_never_overwrite(plan, tmp_path):
    result = await execute_plan(plan, fake, synthetic=True)
    destination = tmp_path / "evidence"
    export_evidence(destination, plan, result)
    assert json.loads((destination / "results.json").read_text()) == result
    review = json.loads((destination / "review.json").read_text())
    assert review["results_sha256"] == result["sha256"]
    assert review["status"] == "unreviewed" and review["synthetic"] is True
    assert len(review["items"]) == 24
    assert all(v["verdict"] is None for item in review["items"] for v in item["ratings"].values())
    with (destination / "metrics.csv").open(newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 24
    assert {r["submitted_calls"] for r in rows} == {"1", "6"}
    assert all(r["semantic_review"] == "unreviewed" for r in rows)
    with pytest.raises(FileExistsError):
        export_evidence(destination, plan, result)
    result["report"]["quality_evaluated"] = True
    with pytest.raises(ValueError, match="digest"):
        export_evidence(tmp_path / "tampered", plan, result)
    assert not (tmp_path / "tampered").exists()


def test_cli_only_offers_offline_commands_and_uses_exclusive_outputs(tmp_path, capsys):
    plan = tmp_path / "plan.json"
    main(["plan", "--output", str(plan)])
    main(["check", str(plan)])
    main(["fake", "--plan", str(plan), "--output", str(tmp_path / "fake")])
    assert '"synthetic":true' in capsys.readouterr().out
    with pytest.raises(FileExistsError):
        main(["plan", "--output", str(plan)])
    with pytest.raises(SystemExit):
        main(["live"])


@pytest.mark.asyncio
async def test_peer_growth_cannot_exceed_request_byte_limit(plan):
    async def long_answer(request):
        return Completion("x" * 32768, 1, 1, 2)

    report = (await execute_plan(plan, long_answer, synthetic=True))["report"]
    assert report["stop_reason"] == "request_too_large"
    assert report["submitted_calls"] == 4  # Single, then three round-one peers.
    assert report["calls"][4]["status"] == "not_run"
    assert report["calls"][4]["error"] == "request_too_large"
    assert report["answers"][0]["selected_call"] is not None


@pytest.mark.asyncio
async def test_expired_batch_submits_no_calls(plan, monkeypatch):
    import agora.evaluation as evaluation

    # First reading starts the batch; later readings exhaust its wall budget.
    times = iter([0.0, 1000.0, 1001.0])
    monkeypatch.setattr(evaluation, "time", type("Clock", (), {"monotonic": staticmethod(lambda: next(times))}))
    report = (await execute_plan(plan, fake, synthetic=True))["report"]
    assert report["submitted_calls"] == 0 and report["stop_reason"] == "batch_timeout"


@pytest.mark.asyncio
async def test_csv_formula_ids_are_literal(plan, tmp_path):
    corpus = copy.deepcopy(plan["plan"]["corpus"])
    corpus["cases"][0]["id"] = "=FORMULA()"
    plan = make_plan(corpus)
    result = await execute_plan(plan, fake, synthetic=True)
    export_evidence(tmp_path / "csv", plan, result)
    with (tmp_path / "csv" / "metrics.csv").open(newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert rows[0]["case_id"] == "'=FORMULA()"
