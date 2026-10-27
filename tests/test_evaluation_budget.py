"""Budget/accounting acceptance with fake HTTP only. Never reads provider keys."""

import asyncio
from datetime import timedelta
import json
import os

import httpx
import pytest

from agora.evaluation import EvaluationRefusal, execute_plan, make_plan
from agora.evaluation_budget import draft_budget, preflight, seal_budget, utc_now
from agora.evaluation_evidence import validate_completed_result, validate_provider_evidence
from agora.evaluation_provider import BudgetedOllama, InputCounter, ProviderStopped, run_budgeted
from agora.provenance import content_hash
from scripts.check_evaluation import CORPUS
from scripts.evaluate import main


@pytest.fixture
def plan():
    return make_plan(json.loads(CORPUS.read_text()))


def confirmed(plan, directory, **updates):
    budget = draft_budget(plan, directory, case_ids=["supported-price"])["budget"]
    budget.update(account_mode="token-credits", account_reference="synthetic account confirmation",
                  verified_at=utc_now().isoformat(), available_credit_nusd=1_000_000_000)
    for model in budget["models"].values():
        model.update(model_and_rates_verified=True, input_accounting_verified=True,
                     output_includes_reasoning_verified=True, counter_id="synthetic-counter",
                     verification_reference="Synthetic test confirmations; not provider verification")
    budget.update(updates)
    return seal_budget(budget)


def counters(budget, count=100):
    return {m["wire_model"]: InputCounter(m["counter_id"], lambda request: count)
            for m in budget["budget"]["models"].values()}


def response(request, *, usage=True, output=10, model=None):
    wire = json.loads(request.content)
    return httpx.Response(200, json={
        "model": model or wire["model"],
        "choices": [{"message": {"content": "Synthetic HTTP answer"}, "finish_reason": "stop"}],
        **({"usage": {"prompt_tokens": 100, "completion_tokens": output, "total_tokens": 100 + output}}
           if usage else {}),
    })


def test_draft_has_concrete_limits_but_no_authorization(plan, tmp_path):
    budget = draft_budget(plan, tmp_path / "run")
    check = preflight(plan, budget)
    assert check["ready"] is False and check["model_calls"] == 0
    assert check["conditional_max_cost_nusd"] == 224460800
    assert check["max_calls"] == 104 and check["max_requested_output_tokens"] == 73728
    assert check["allowance_nusd"] == 1_000_000_000
    assert "credit_pricing_account_unverified" in check["blockers"]
    assert budget["budget"]["additional_purchase_nusd"] == 0
    assert not (tmp_path / "run").exists()


@pytest.mark.parametrize("change", ["legacy", "unconfirmed", "credits", "expiry", "future", "old", "rates", "tokenizer", "reasoning", "mapping"])
def test_preflight_blocks_every_unverified_contract(plan, tmp_path, change):
    budget = confirmed(plan, tmp_path / "run")
    payload = budget["budget"]
    first = next(iter(payload["models"].values()))
    if change in {"legacy", "unconfirmed"}:
        payload["account_mode"] = change
    elif change == "credits":
        payload["available_credit_nusd"] = 0
    elif change == "expiry":
        payload["expires_at"] = (utc_now() - timedelta(seconds=1)).isoformat()
    elif change == "future":
        payload["verified_at"] = (utc_now() + timedelta(hours=1)).isoformat()
    elif change == "old":
        payload["verified_at"] = (utc_now() - timedelta(days=2)).isoformat()
    elif change == "rates":
        first["model_and_rates_verified"] = False
    elif change == "tokenizer":
        first["input_accounting_verified"] = False
    elif change == "reasoning":
        first["output_includes_reasoning_verified"] = False
    else:
        first["wire_model"] = "unknown-model"
    assert preflight(plan, seal_budget(payload))["ready"] is False


@pytest.mark.parametrize("key,value", [
    ("allowance_nusd", True), ("allowance_nusd", 1000000000.0),
    ("allowance_nusd", -1), ("allowance_nusd", 1000000001),
    ("max_input_tokens", 8193), ("additional_purchase_nusd", 1),
    ("endpoint", "https://other.invalid/v1"), ("max_calls", 12),
    ("case_ids", ["supported-price", "supported-price"]),
])
def test_invalid_budget_cannot_be_sealed_or_preflighted(plan, tmp_path, key, value):
    payload = confirmed(plan, tmp_path / "run")["budget"]
    payload[key] = value
    with pytest.raises(ValueError):
        preflight(plan, seal_budget(payload))


def test_tampered_and_wrong_plan_budget_rejected(plan, tmp_path):
    budget = confirmed(plan, tmp_path / "run")
    budget["budget"]["allowance_nusd"] -= 1
    with pytest.raises(ValueError, match="digest"):
        preflight(plan, budget)
    budget = confirmed(plan, tmp_path / "run")
    budget["budget"]["plan_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="plan"):
        preflight(plan, seal_budget(budget["budget"]))


@pytest.mark.asyncio
async def test_reservation_fsynced_before_http_and_usage_reconciled(plan, tmp_path):
    budget = confirmed(plan, tmp_path / "run")
    seen = []

    def handle(request):
        lines = [json.loads(line) for line in (tmp_path / "run" / "calls.jsonl").read_text().splitlines()]
        assert lines[-1]["event"] == "reservation"
        wire = json.loads(request.content)
        assert lines[-1]["wire_request"] == wire
        assert request.url == "https://ollama.com/v1/chat/completions"
        assert wire["model"] in {"nemotron-3-ultra", "nemotron-3-nano:30b", "gpt-oss:120b"}
        seen.append(wire)
        return response(request)

    result = await run_budgeted(plan, budget, approval_sha256=budget["sha256"],
                               counters=counters(budget), api_key="test-key-not-real",
                               transport=httpx.MockTransport(handle))
    report = result["report"]
    assert report["synthetic"] is True and report["submitted_calls"] == 13
    assert report["case_ids"] == ["supported-price"]
    assert len(report["answers"]) == 3 and len(seen) == 13
    accounting = report["budget_accounting"]
    assert accounting["known_cost_nusd"] == 317600  # 5 arbiter + 4 nano + 4 sage.
    assert accounting["accounted_nusd"] == accounting["known_cost_nusd"]
    assert accounting["uncertain_reserved_nusd"] == 0
    assert accounting["requested_output_tokens"] == 9216
    assert (tmp_path / "run" / "evidence" / "review.json").exists()
    assert os.stat(tmp_path / "run").st_mode & 0o777 == 0o700
    artifact = (tmp_path / "run" / "calls.jsonl").read_text()
    assert "test-key-not-real" not in artifact and "Authorization" not in artifact
    assert content_hash(report) == result["sha256"]
    with pytest.raises(ValueError, match="blocked"):
        await run_budgeted(plan, budget, approval_sha256=budget["sha256"],
                           counters=counters(budget), api_key="test-key-not-real")


@pytest.mark.asyncio
@pytest.mark.parametrize("gate", ["draft", "approval", "counter", "key"])
async def test_blocked_execution_constructs_no_http_client(plan, tmp_path, monkeypatch, gate):
    budget = confirmed(plan, tmp_path / "run")
    approval, key, registered = budget["sha256"], "test-key-not-real", counters(budget)
    if gate == "draft":
        budget = draft_budget(plan, tmp_path / "run")
    elif gate == "approval":
        approval = "not-an-approval"
    elif gate == "counter":
        registered = {}
    else:
        key = ""
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: pytest.fail("HTTP client constructed"))
    with pytest.raises(ValueError):
        BudgetedOllama(plan, budget, approval_sha256=approval, counters=registered, api_key=key)
    assert not (tmp_path / "run").exists()


@pytest.mark.asyncio
@pytest.mark.parametrize("count,reason", [(8193, "input_limit"), (True, "tokenizer_invalid"), (-1, "tokenizer_invalid"), (100, "budget_exhausted")])
async def test_pre_submission_refusal_is_not_a_provider_call(plan, tmp_path, count, reason):
    budget = confirmed(plan, tmp_path / "run", allowance_nusd=1)
    calls = []
    result = await run_budgeted(plan, budget, approval_sha256=budget["sha256"],
                               counters=counters(budget, count), api_key="test-key-not-real",
                               transport=httpx.MockTransport(lambda r: calls.append(r)))
    report = result["report"]
    assert not calls and report["submitted_calls"] == 0
    assert report["stop_reason"] == reason
    assert report["budget_accounting"]["accounted_nusd"] == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("fault", ["http", "redirect", "usage", "model", "timeout", "connection", "invalid_json"])
async def test_uncertain_billing_retains_reservation_stops_and_redacts(plan, tmp_path, fault):
    budget = confirmed(plan, tmp_path / "run")
    seen = []

    def handle(request):
        seen.append(request)
        if fault == "http":
            return httpx.Response(500, text="SECRET_PROVIDER_ERROR")
        if fault == "redirect":
            return httpx.Response(302, headers={"Location": "https://other.invalid"})
        if fault == "timeout":
            raise httpx.ReadTimeout("SECRET_PROVIDER_ERROR")
        if fault == "connection":
            raise httpx.ConnectError("SECRET_PROVIDER_ERROR")
        if fault == "invalid_json":
            return httpx.Response(200, text="SECRET_PROVIDER_ERROR")
        return response(request, usage=fault != "usage", model="wrong-model" if fault == "model" else None)

    result = await run_budgeted(plan, budget, approval_sha256=budget["sha256"],
                               counters=counters(budget), api_key="test-key-not-real",
                               transport=httpx.MockTransport(handle))
    report = result["report"]
    assert len(seen) == report["submitted_calls"] == 1
    accounting = report["budget_accounting"]
    assert accounting["known_cost_nusd"] == 0
    assert accounting["uncertain_reserved_nusd"] == accounting["accounted_nusd"] == 9226000
    assert report["status"] == "stopped"
    assert "SECRET_PROVIDER_ERROR" not in json.dumps(report)
    assert "SECRET_PROVIDER_ERROR" not in (tmp_path / "run" / "calls.jsonl").read_text()


@pytest.mark.asyncio
async def test_usage_overrun_is_recorded_even_if_it_exceeds_allowance(plan, tmp_path):
    budget = confirmed(plan, tmp_path / "run", allowance_nusd=9226000)
    result = await run_budgeted(plan, budget, approval_sha256=budget["sha256"],
                               counters=counters(budget), api_key="test-key-not-real",
                               transport=httpx.MockTransport(lambda r: response(r, output=4000)))
    accounting = result["report"]["budget_accounting"]
    assert accounting["allowance_exceeded"] is True
    assert accounting["known_cost_nusd"] == 12010000
    assert accounting["stop_reason"] == "accounting_overrun"
    assert result["report"]["submitted_calls"] == 1


@pytest.mark.asyncio
async def test_exact_reservation_boundary_then_refusal(plan, tmp_path):
    budget = confirmed(plan, tmp_path / "run", allowance_nusd=9226000)
    result = await run_budgeted(plan, budget, approval_sha256=budget["sha256"],
                               counters=counters(budget), api_key="test-key-not-real",
                               transport=httpx.MockTransport(lambda r: response(r, output=json.loads(r.content)["max_tokens"])))
    report = result["report"]
    assert report["submitted_calls"] == 1 and report["stop_reason"] == "budget_exhausted"
    assert report["budget_accounting"]["accounted_nusd"] == 9226000


@pytest.mark.asyncio
async def test_cancellation_leaves_durable_uncertainty_and_no_automatic_retry(plan, tmp_path):
    budget = confirmed(plan, tmp_path / "run")
    entered = asyncio.Event()

    async def handle(request):
        entered.set()
        await asyncio.sleep(20)

    task = asyncio.create_task(run_budgeted(
        plan, budget, approval_sha256=budget["sha256"], counters=counters(budget),
        api_key="test-key-not-real", transport=httpx.MockTransport(handle),
    ))
    await entered.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    journal = [json.loads(line) for line in (tmp_path / "run" / "calls.jsonl").read_text().splitlines()]
    assert sum(row["event"] == "reservation" for row in journal) == 1
    assert journal[-1]["event"] == "summary"
    assert journal[-1]["uncertain_reserved_nusd"] == 9226000


def test_scope_partition_and_invalid_scope(plan, tmp_path):
    ids = [c["id"] for c in plan["plan"]["corpus"]["cases"]]
    canary = draft_budget(plan, tmp_path / "canary", case_ids=ids[:1])
    rest = draft_budget(plan, tmp_path / "remaining", case_ids=ids[1:])
    assert canary["budget"]["max_calls"] == 13
    assert rest["budget"]["max_calls"] == 91
    for invalid in ([], ids[::-1], ["unknown"], [ids[0], ids[0]]):
        with pytest.raises(ValueError):
            draft_budget(plan, tmp_path / "invalid", case_ids=invalid)


def test_budget_cli_is_offline_and_exclusive(plan, tmp_path, capsys):
    path, budget = tmp_path / "plan.json", tmp_path / "budget.json"
    path.write_text(json.dumps(plan))
    args = ["budget", "--plan", str(path), "--run-directory", str(tmp_path / "run"),
            "--cases", "supported-price", "--output", str(budget)]
    main(args)
    main(["preflight", "--plan", str(path), "--budget", str(budget)])
    output = capsys.readouterr().out
    assert '"ready":false' in output and '"model_calls":0' in output
    assert os.stat(budget).st_mode & 0o777 == 0o600
    assert not (tmp_path / "run").exists()
    with pytest.raises(FileExistsError):
        main(args)


@pytest.mark.asyncio
async def test_journal_failure_before_submission_makes_no_http_call(plan, tmp_path, monkeypatch):
    budget = confirmed(plan, tmp_path / "run")
    adapter = BudgetedOllama(plan, budget, approval_sha256=budget["sha256"],
                            counters=counters(budget), api_key="test-key-not-real",
                            transport=httpx.MockTransport(lambda r: pytest.fail("HTTP called")))
    monkeypatch.setattr(adapter, "_journal", lambda event: (_ for _ in ()).throw(OSError("disk full")))
    try:
        report = (await execute_plan(plan, adapter, synthetic=True, case_ids=["supported-price"]))["report"]
        assert report["submitted_calls"] == 0
        assert adapter.summary()["accounted_nusd"] == 0
    finally:
        await adapter.close()


@pytest.mark.asyncio
async def test_journal_failure_after_submission_does_not_release_reservation(plan, tmp_path, monkeypatch):
    budget = confirmed(plan, tmp_path / "run")
    adapter = BudgetedOllama(plan, budget, approval_sha256=budget["sha256"],
                            counters=counters(budget), api_key="test-key-not-real",
                            transport=httpx.MockTransport(response))
    journal = adapter._journal

    def fail_outcome(event):
        if event["event"] == "outcome":
            raise OSError("disk full")
        journal(event)

    monkeypatch.setattr(adapter, "_journal", fail_outcome)
    try:
        report = (await execute_plan(plan, adapter, synthetic=True, case_ids=["supported-price"]))["report"]
        assert report["submitted_calls"] == 1
        assert adapter.summary()["accounted_nusd"] == 9226000
        assert adapter.summary()["uncertain_reserved_nusd"] == 9226000
        assert adapter.summary()["known_cost_nusd"] == 0
    finally:
        await adapter.close()


@pytest.mark.asyncio
async def test_harness_timeout_durably_holds_reservation(plan, tmp_path):
    plan = make_plan(plan["plan"]["corpus"], call_timeout=0.01)
    budget = confirmed(plan, tmp_path / "run")

    async def slow(request):
        await asyncio.sleep(20)

    report = (await run_budgeted(
        plan, budget, approval_sha256=budget["sha256"], counters=counters(budget),
        api_key="test-key-not-real", transport=httpx.MockTransport(slow),
    ))["report"]
    assert report["stop_reason"] == "timeout"
    assert report["submitted_calls"] == 1
    assert report["budget_accounting"]["uncertain_reserved_nusd"] == 9226000


@pytest.mark.asyncio
async def test_expiry_during_run_stops_before_next_request(plan, tmp_path, monkeypatch):
    import agora.evaluation_provider as provider
    budget = confirmed(plan, tmp_path / "run")
    seen = []

    def handle(request):
        seen.append(request)
        monkeypatch.setattr(provider, "utc_now", lambda: utc_now() + timedelta(days=2))
        return response(request)

    report = (await run_budgeted(
        plan, budget, approval_sha256=budget["sha256"], counters=counters(budget),
        api_key="test-key-not-real", transport=httpx.MockTransport(handle),
    ))["report"]
    assert len(seen) == report["submitted_calls"] == 1
    assert report["stop_reason"] == "adapter_stopped"


@pytest.mark.asyncio
@pytest.mark.parametrize("offset", [timedelta(0), timedelta(microseconds=1)])
@pytest.mark.parametrize("prior_calls", [0, 1])
async def test_expiry_after_fsynced_reservation_is_aborted_without_accounting(
        plan, tmp_path, monkeypatch, offset, prior_calls):
    import agora.evaluation_provider as provider

    budget = confirmed(plan, tmp_path / "run")
    expiry = provider._timestamp(budget["budget"]["expires_at"])
    current = [utc_now()]
    monkeypatch.setattr(provider, "utc_now", lambda: current[0])
    seen = []
    reservation_count = [0]

    def handle(request):
        seen.append(request)
        return response(request)

    original_class = provider.BudgetedOllama
    original_journal = original_class._journal
    adapters = []

    def capture_adapter(*args, **kwargs):
        adapter = original_class(*args, **kwargs)
        adapters.append(adapter)
        return adapter

    def persist_then_advance(adapter, event):
        original_journal(adapter, event)
        if event["event"] == "reservation":
            reservation_count[0] += 1
            if reservation_count[0] == prior_calls + 1:
                # Advance only after the reservation's actual fsync has returned.
                current[0] = expiry + offset

    monkeypatch.setattr(original_class, "_journal", persist_then_advance)
    monkeypatch.setattr(provider, "BudgetedOllama", capture_adapter)
    result = await run_budgeted(
        plan, budget, approval_sha256=budget["sha256"], counters=counters(budget),
        api_key="test-key-not-real", transport=httpx.MockTransport(handle),
    )
    report = result["report"]
    accounting = report["budget_accounting"]
    submitted = [call for call in report["calls"] if call["status"] != "not_run"]
    journal = [json.loads(line) for line in (tmp_path / "run" / "calls.jsonl").read_text().splitlines()]
    # Assert the transport count first: crossing expiry must not send anything.
    assert len(seen) == prior_calls
    assert report["status"] == "stopped"
    assert report["stop_reason"] == "expired_before_send"
    assert accounting["submitted_calls"] == prior_calls
    assert report["calls"][prior_calls]["status"] == "not_run"
    assert accounting["requested_output_tokens"] == sum(
        call["request"]["max_tokens"] for call in submitted
    )
    assert accounting["known_cost_nusd"] == sum(
        event["cost_nusd"] for event in journal if event["event"] == "outcome"
    )
    assert accounting["accounted_nusd"] == accounting["known_cost_nusd"]
    assert accounting["uncertain_reserved_nusd"] == 0

    reservations = [event for event in journal if event["event"] == "reservation"]
    aborts = [event for event in journal if event["event"] == "aborted"]
    assert len(reservations) == prior_calls + 1
    assert len(aborts) == 1
    assert {key: value for key, value in aborts[0].items() if key != "event"} == {
        **{key: value for key, value in reservations[-1].items() if key != "event"},
        "status": "not_submitted", "reason": "expired_before_send",
    }
    assert journal[-1]["event"] == "summary"
    assert journal[-1]["stop_reason"] == "expired_before_send"
    with pytest.raises(EvaluationRefusal) as refused:
        await adapters[0](report["calls"][prior_calls]["request"])
    assert refused.value.reason == "adapter_stopped"
    with pytest.raises(ValueError, match="invalid evaluation evidence"):
        validate_completed_result(plan, result, allow_synthetic=True)
    with pytest.raises(ValueError, match="invalid evaluation evidence"):
        validate_provider_evidence(plan, budget, result, journal, allow_synthetic=True)
    # The private directory is consumed even when the last intent was not sent.
    with pytest.raises(ValueError, match="blocked"):
        await run_budgeted(plan, budget, approval_sha256=budget["sha256"],
                           counters=counters(budget), api_key="test-key-not-real",
                           transport=httpx.MockTransport(lambda r: pytest.fail("HTTP called")))


@pytest.mark.asyncio
async def test_expiry_abort_journal_failure_is_sanitized_and_stops(plan, tmp_path, monkeypatch):
    import agora.evaluation_provider as provider

    budget = confirmed(plan, tmp_path / "run")
    expiry = provider._timestamp(budget["budget"]["expires_at"])
    current = [utc_now()]
    monkeypatch.setattr(provider, "utc_now", lambda: current[0])
    original_journal = provider.BudgetedOllama._journal

    def persist_expired_then_fail_abort(adapter, event):
        if event["event"] == "aborted":
            raise OSError("private disk failure detail")
        original_journal(adapter, event)
        if event["event"] == "reservation":
            current[0] = expiry

    monkeypatch.setattr(provider.BudgetedOllama, "_journal", persist_expired_then_fail_abort)
    seen = []
    result = await run_budgeted(
        plan, budget, approval_sha256=budget["sha256"], counters=counters(budget),
        api_key="test-key-not-real", transport=httpx.MockTransport(lambda r: seen.append(r)),
    )
    report = result["report"]
    accounting = report["budget_accounting"]
    journal_text = (tmp_path / "run" / "calls.jsonl").read_text()
    assert report["status"] == "stopped" and report["stop_reason"] == "journal_failure"
    assert report["calls"][0]["error"] == "journal_failure"
    assert accounting["stopped"] is True and accounting["stop_reason"] == "journal_failure"
    assert not seen and accounting["submitted_calls"] == 0
    assert accounting["accounted_nusd"] == accounting["requested_output_tokens"] == 0
    assert "private disk failure detail" not in json.dumps(result) + journal_text
    assert sum(json.loads(line)["event"] == "reservation"
               for line in journal_text.splitlines()) == 1
    assert not any(json.loads(line)["event"] == "aborted"
                   for line in journal_text.splitlines())
    with pytest.raises(ValueError, match="blocked"):
        await run_budgeted(plan, budget, approval_sha256=budget["sha256"],
                           counters=counters(budget), api_key="test-key-not-real",
                           transport=httpx.MockTransport(lambda r: pytest.fail("HTTP called")))


@pytest.mark.asyncio
async def test_expiry_immediately_before_boundary_remains_sendable(plan, tmp_path, monkeypatch):
    import agora.evaluation_provider as provider

    budget = confirmed(plan, tmp_path / "run")
    expiry = provider._timestamp(budget["budget"]["expires_at"])
    current = [utc_now()]
    monkeypatch.setattr(provider, "utc_now", lambda: current[0])
    original_journal = provider.BudgetedOllama._journal
    seen = []

    def persist_then_set_last_valid(adapter, event):
        original_journal(adapter, event)
        if event["event"] == "reservation":
            current[0] = expiry - timedelta(microseconds=1)

    monkeypatch.setattr(provider.BudgetedOllama, "_journal", persist_then_set_last_valid)

    def handle(request):
        seen.append(request)
        return response(request)

    result = await run_budgeted(
        plan, budget, approval_sha256=budget["sha256"], counters=counters(budget),
        api_key="test-key-not-real", transport=httpx.MockTransport(handle),
    )
    assert result["report"]["status"] == "completed"
    assert len(seen) == result["report"]["submitted_calls"] == 13


@pytest.mark.asyncio
async def test_completed_bundle_with_an_extra_abort_record_is_refused(plan, tmp_path):
    budget = confirmed(plan, tmp_path / "run")
    result = await run_budgeted(
        plan, budget, approval_sha256=budget["sha256"], counters=counters(budget),
        api_key="test-key-not-real", transport=httpx.MockTransport(response),
    )
    assert result["report"]["status"] == "completed"
    journal = [json.loads(line) for line in (tmp_path / "run" / "calls.jsonl").read_text().splitlines()]
    # The genuine completed bundle validates; the extra abort event must not.
    validate_provider_evidence(plan, budget, result, journal, allow_synthetic=True)
    reservation = next(event for event in journal if event["event"] == "reservation")
    tampered = journal + [{"event": "aborted", **reservation,
                           "status": "not_submitted", "reason": "expired_before_send"}]
    with pytest.raises(ValueError, match="invalid evaluation evidence"):
        validate_provider_evidence(plan, budget, result, tampered, allow_synthetic=True)


def test_refusal_reason_allowlist_keeps_arbitrary_text_out_of_evidence():
    assert EvaluationRefusal("expired_before_send").reason == "expired_before_send"
    assert EvaluationRefusal("journal_failure").reason == "journal_failure"
    # Only the fixed codes survive; provider/OS text is never exported.
    assert EvaluationRefusal("disk /home/user/private detail").reason == "adapter_refused"


@pytest.mark.asyncio
async def test_invalid_provider_answer_stops_but_valid_usage_is_accounted(plan, tmp_path):
    budget = confirmed(plan, tmp_path / "run")

    def handle(request):
        payload = response(request).json()
        payload["choices"] = []
        return httpx.Response(200, json=payload)

    report = (await run_budgeted(
        plan, budget, approval_sha256=budget["sha256"], counters=counters(budget),
        api_key="test-key-not-real", transport=httpx.MockTransport(handle),
    ))["report"]
    assert report["submitted_calls"] == 1
    assert report["budget_accounting"]["known_cost_nusd"] == 40000
    assert report["budget_accounting"]["uncertain_reserved_nusd"] == 0
