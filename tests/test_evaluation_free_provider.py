"""Free quota adapter tests use disposable manifests, keys, and HTTP transports."""

import hashlib
import asyncio
import json
import os
from datetime import timedelta

import httpx
import pytest
from pathlib import Path

from agora.evaluation import EvaluationRefusal, make_plan
from agora import evaluation_free_provider
from agora.evaluation_free_evidence import validate_free_provider_evidence
from agora.evaluation_free_budget import draft_free_budget, seal_free_budget, utc_now
from agora.evaluation_review import make_review, validate_review
from agora.evaluation_free_provider import FreeQuotaOllama, run_free_quota
from agora.provenance import content_hash
from scripts.check_evaluation import CORPUS


@pytest.fixture
def plan():
    return make_plan(json.loads(CORPUS.read_text()))


def ready_budget(plan, directory, *, key="synthetic-key", stage="canary", **updates):
    env = draft_free_budget(plan, directory, stage=stage)
    payload = env["budget"]
    payload.update(
        free_plan_verified=True, zero_purchased_balance_verified=True,
        auto_reload_off_verified=True, account_evidence_reference="synthetic-private-ref",
        account_evidence_sha256="a" * 64, verified_at=utc_now().isoformat(),
        key_account_binding_verified=True,
        key_sha256=hashlib.sha256(key.encode()).hexdigest(),
        key_binding_evidence_reference="synthetic-key-binding-ref",
        key_binding_evidence_sha256="b" * 64,
    )
    for model in payload["models"].values():
        model.update(starter_access_verified=True, availability_reference="synthetic-availability",
                     nominal_rates_verified=True, nominal_rate_reference="synthetic-rates")
    payload.update(updates)
    return seal_free_budget(payload)


def reply(request, *, usage=True, model=None, output=8):
    wire = json.loads(request.content)
    body = {
        "model": model or wire["model"],
        "choices": [{"message": {"content": "Synthetic answer"}, "finish_reason": "stop"}],
    }
    if usage:
        body["usage"] = {"prompt_tokens": 30, "completion_tokens": output,
                         "total_tokens": 30 + output}
    return httpx.Response(200, json=body)


@pytest.mark.asyncio
@pytest.mark.parametrize("gate", ["draft", "approval", "assumption", "key", "parent", "expired"])
async def test_blocked_gates_create_no_path_or_client(plan, tmp_path, monkeypatch, gate):
    run = tmp_path / "run"
    budget = ready_budget(plan, run)
    approval, accepted, key = budget["sha256"], True, "synthetic-key"
    if gate == "draft":
        budget = draft_free_budget(plan, run)
    elif gate == "approval":
        approval = "0" * 64
    elif gate == "assumption":
        accepted = False
    elif gate == "key":
        key = "wrong-key"
    elif gate == "parent":
        run = tmp_path / "absent" / "run"
        budget = ready_budget(plan, run)
        approval = budget["sha256"]
    elif gate == "expired":
        from datetime import timedelta
        payload = budget["budget"]
        payload["expires_at"] = (utc_now() - timedelta(seconds=1)).isoformat()
        budget = seal_free_budget(payload)
        approval = budget["sha256"]
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: pytest.fail("client constructed"))
    with pytest.raises(ValueError):
        FreeQuotaOllama(plan, budget, approval_sha256=approval,
                        funding_assumption_accepted=accepted, api_key=key)
    assert not run.exists()


def test_exclusive_directory_race_fails_before_http_client(plan, tmp_path, monkeypatch):
    run = tmp_path / "race-run"
    budget = ready_budget(plan, run)
    original_mkdir = Path.mkdir

    def race(path, *args, **kwargs):
        if path == run and not path.exists():
            original_mkdir(path, mode=0o700, parents=False, exist_ok=False)
        return original_mkdir(path, *args, **kwargs)

    monkeypatch.setattr(Path, "mkdir", race)
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: pytest.fail("client constructed"))
    with pytest.raises(FileExistsError):
        FreeQuotaOllama(
            plan, budget, approval_sha256=budget["sha256"],
            funding_assumption_accepted=True, api_key="synthetic-key",
            transport=httpx.MockTransport(lambda request: reply(request)),
        )
    assert run.exists()


@pytest.mark.asyncio
async def test_fsync_submission_precedes_http_and_custom_transport_is_synthetic(plan, tmp_path):
    budget = ready_budget(plan, tmp_path / "run")
    seen = []

    def handler(request):
        journal = [json.loads(line) for line in (tmp_path / "run" / "calls.jsonl").read_text().splitlines()]
        assert journal[-1]["event"] == "submission"
        assert journal[-1]["status"] == "submitted"
        assert journal[-1]["wire_request"] == json.loads(request.content)
        assert len(request.content) == len(json.dumps(
            journal[-1]["wire_request"], ensure_ascii=False, separators=(",", ":")
        ).encode("utf-8"))
        seen.append(request)
        return reply(request)

    result = await run_free_quota(
        plan, budget, approval_sha256=budget["sha256"], funding_assumption_accepted=True,
        api_key="synthetic-key", transport=httpx.MockTransport(handler),
    )
    report = result["report"]
    assert report["synthetic"] is True and report["submitted_calls"] == 13
    assert report["case_ids"] == ["supported-price"] and len(seen) == 13
    account = report["budget_accounting"]
    assert account["known_nominal_usage_nusd"] > 0
    assert account["expected_additional_cash_nusd"] == 0
    assert account["cash_charges_verified"] is False
    assert account["uncertain_calls"] == 0
    assert os.stat(tmp_path / "run").st_mode & 0o777 == 0o700
    assert os.stat(tmp_path / "run" / "budget.json").st_mode & 0o777 == 0o600
    assert os.stat(tmp_path / "run" / "calls.jsonl").st_mode & 0o777 == 0o600
    journal = [json.loads(line) for line in (tmp_path / "run" / "calls.jsonl").read_text().splitlines()]
    assert journal[0]["version"] == "agora-free-quota-provider-1"
    assert journal[-1] == {"event": "summary", **account}
    assert "synthetic-key" not in json.dumps(journal)


def free_request(plan):
    member = plan["plan"]["members"][-1]
    return {
        "model": member["model"],
        "messages": [
            {"role": "system", "content": member["system"]},
            {"role": "user", "content": "Synthetic expiry boundary request"},
        ],
        "max_tokens": plan["plan"]["protocol"]["single_output_tokens"],
        "temperature": 0,
        "stream": False,
    }


@pytest.mark.asyncio
@pytest.mark.parametrize("prior_successes", [0, 1])
@pytest.mark.parametrize("boundary", ["equal", "past"])
async def test_expiry_after_durable_intent_is_checked_before_http(
    plan, tmp_path, monkeypatch, prior_successes, boundary,
):
    run = tmp_path / f"run-{prior_successes}-{boundary}"
    expires = utc_now() + timedelta(hours=1)
    budget = ready_budget(plan, run, expires_at=expires.isoformat())
    clock = [expires - timedelta(seconds=1)]
    monkeypatch.setattr(evaluation_free_provider, "utc_now", lambda: clock[0])
    original = FreeQuotaOllama._journal
    submissions = 0
    seen = []

    def handler(request):
        seen.append(request)
        return reply(request)

    adapter = FreeQuotaOllama(
        plan, budget, approval_sha256=budget["sha256"],
        funding_assumption_accepted=True, api_key="synthetic-key",
        transport=httpx.MockTransport(handler),
    )

    def advance_after_intent(self, event):
        nonlocal submissions
        original(self, event)
        if event["event"] == "submission":
            submissions += 1
            if submissions == prior_successes + 1:
                clock[0] = {
                    "equal": expires,
                    "past": expires + timedelta(microseconds=1),
                }[boundary]

    monkeypatch.setattr(FreeQuotaOllama, "_journal", advance_after_intent)
    request = free_request(plan)
    for _ in range(prior_successes):
        await adapter(request)
    prior_nominal = adapter.known_nominal_usage_nusd
    prior_output = adapter.requested_output_tokens

    with pytest.raises(EvaluationRefusal) as refused:
        await adapter(request)
    assert refused.value.reason == "expired_before_send"
    events = [json.loads(line) for line in (run / "calls.jsonl").read_text().splitlines()]
    intent, abort = events[-2:]
    assert intent["event"] == "submission" and intent["status"] == "submitted"
    assert intent["response"] is None
    assert abort["event"] == "aborted"
    assert abort["status"] == "not_submitted"
    assert abort["reason"] == "expired_before_send"
    assert {key: value for key, value in abort.items() if key != "event"} == {
        **{key: value for key, value in intent.items() if key != "event"},
        "status": "not_submitted", "reason": "expired_before_send",
    }
    assert len(seen) == prior_successes
    assert adapter.summary()["submitted_calls"] == prior_successes
    assert adapter.summary()["requested_output_tokens"] == prior_output
    assert adapter.summary()["known_nominal_usage_nusd"] == prior_nominal
    assert adapter.summary()["uncertain_calls"] == 0
    assert adapter.stop_reason == "expired_before_send"
    with pytest.raises(EvaluationRefusal) as stopped:
        await adapter(request)
    assert stopped.value.reason == "adapter_stopped"
    assert len(seen) == prior_successes
    await adapter.close()

    # Expiry leaves the run directory consumed; preflight refuses reusing it.
    with pytest.raises(ValueError, match="readiness blocked"):
        FreeQuotaOllama(
            plan, budget, approval_sha256=budget["sha256"],
            funding_assumption_accepted=True, api_key="synthetic-key",
            transport=httpx.MockTransport(handler),
        )


@pytest.mark.asyncio
@pytest.mark.parametrize("prior_successes", [0, 1])
async def test_expiry_immediately_before_boundary_still_sends(
    plan, tmp_path, monkeypatch, prior_successes,
):
    run = tmp_path / f"run-before-{prior_successes}"
    expires = utc_now() + timedelta(hours=1)
    budget = ready_budget(plan, run, expires_at=expires.isoformat())
    clock = [expires - timedelta(seconds=1)]
    monkeypatch.setattr(evaluation_free_provider, "utc_now", lambda: clock[0])
    original = FreeQuotaOllama._journal
    submissions = 0
    seen = []

    def handler(request):
        seen.append(request)
        return reply(request)

    adapter = FreeQuotaOllama(
        plan, budget, approval_sha256=budget["sha256"],
        funding_assumption_accepted=True, api_key="synthetic-key",
        transport=httpx.MockTransport(handler),
    )

    def set_last_valid_after_intent(self, event):
        nonlocal submissions
        original(self, event)
        if event["event"] == "submission":
            submissions += 1
            if submissions == prior_successes + 1:
                clock[0] = expires - timedelta(microseconds=1)

    monkeypatch.setattr(FreeQuotaOllama, "_journal", set_last_valid_after_intent)
    request = free_request(plan)
    for _ in range(prior_successes + 1):
        await adapter(request)
    summary = adapter.summary()
    assert len(seen) == summary["submitted_calls"] == prior_successes + 1
    assert summary["requested_output_tokens"] == (prior_successes + 1) * request["max_tokens"]
    assert summary["known_nominal_usage_nusd"] > 0
    assert summary["uncertain_calls"] == 0
    assert summary["stopped"] is False and summary["stop_reason"] is None
    await adapter.close()


@pytest.mark.asyncio
async def test_completed_free_bundle_with_an_extra_abort_record_is_refused(plan, tmp_path):
    directory = tmp_path / "run-extra-abort"
    budget = ready_budget(plan, directory)
    result = await run_free_quota(
        plan, budget, approval_sha256=budget["sha256"],
        funding_assumption_accepted=True, api_key="synthetic-key",
        transport=httpx.MockTransport(lambda request: reply(request)),
    )
    assert result["report"]["status"] == "completed"
    journal = [json.loads(line) for line in (directory / "calls.jsonl").read_text().splitlines()]
    # The genuine completed journal validates; the extra abort event must not.
    validate_free_provider_evidence(plan, budget, result, journal, allow_synthetic=True)
    intent = next(event for event in journal if event["event"] == "submission")
    tampered = journal + [{"event": "aborted", **intent,
                           "status": "not_submitted", "reason": "expired_before_send"}]
    with pytest.raises(ValueError, match="invalid free evaluation evidence"):
        validate_free_provider_evidence(plan, budget, result, tampered, allow_synthetic=True)


@pytest.mark.asyncio
async def test_expiry_abort_journal_failure_stops_without_http_or_error_leak(
    plan, tmp_path, monkeypatch,
):
    run = tmp_path / "run-abort-write-failure"
    expires = utc_now() + timedelta(hours=1)
    budget = ready_budget(plan, run, expires_at=expires.isoformat())
    clock = [expires - timedelta(seconds=1)]
    monkeypatch.setattr(evaluation_free_provider, "utc_now", lambda: clock[0])
    original = FreeQuotaOllama._journal
    seen = []

    def fail_abort(self, event):
        if event["event"] == "submission":
            original(self, event)
            clock[0] = expires
            return
        if event["event"] == "aborted":
            raise OSError("synthetic sensitive filesystem detail")
        return original(self, event)

    monkeypatch.setattr(FreeQuotaOllama, "_journal", fail_abort)
    adapter = FreeQuotaOllama(
        plan, budget, approval_sha256=budget["sha256"],
        funding_assumption_accepted=True, api_key="synthetic-key",
        transport=httpx.MockTransport(lambda request: seen.append(request)),
    )
    with pytest.raises(EvaluationRefusal) as caught:
        await adapter(free_request(plan))
    assert caught.value.reason == "journal_failure"
    assert adapter.stop_reason == "journal_failure"
    assert not seen and adapter.summary()["submitted_calls"] == 0
    journal = (run / "calls.jsonl").read_text()
    assert "synthetic sensitive filesystem detail" not in journal
    assert [json.loads(line)["event"] for line in journal.splitlines()] == [
        "budget", "submission",
    ]
    await adapter.close()


@pytest.mark.asyncio
async def test_aborted_free_run_is_refused_as_completed_provider_evidence(plan, tmp_path, monkeypatch):
    run = tmp_path / "run-aborted-evidence"
    expires = utc_now() + timedelta(hours=1)
    budget = ready_budget(plan, run, expires_at=expires.isoformat())
    clock = [expires - timedelta(seconds=1)]
    monkeypatch.setattr(evaluation_free_provider, "utc_now", lambda: clock[0])
    original = FreeQuotaOllama._journal

    def expire_after_intent(self, event):
        original(self, event)
        if event["event"] == "submission":
            clock[0] = expires

    monkeypatch.setattr(FreeQuotaOllama, "_journal", expire_after_intent)
    result = await run_free_quota(
        plan, budget, approval_sha256=budget["sha256"],
        funding_assumption_accepted=True, api_key="synthetic-key",
        transport=httpx.MockTransport(lambda request: pytest.fail("HTTP after expiry")),
    )
    journal = [json.loads(line) for line in (run / "calls.jsonl").read_text().splitlines()]
    assert result["report"]["status"] == "stopped"
    assert [event["event"] for event in journal] == [
        "budget", "submission", "aborted", "summary",
    ]
    with pytest.raises(ValueError):
        validate_free_provider_evidence(plan, budget, result, journal, allow_synthetic=True)


@pytest.mark.asyncio
@pytest.mark.parametrize("fault", ["redirect", "http", "quota", "usage", "oversized", "overrun", "bad_model"])
async def test_provider_faults_stop_without_retry_or_secret_leak(plan, tmp_path, fault):
    budget = ready_budget(plan, tmp_path / "run")
    seen = []

    def handler(request):
        seen.append(request)
        if fault == "redirect":
            return httpx.Response(302, headers={"Location": "https://elsewhere.invalid"})
        if fault == "http":
            return httpx.Response(500, text="SECRET")
        if fault == "quota":
            return httpx.Response(429, text="SECRET")
        if fault == "oversized":
            return httpx.Response(200, content=b"x" * (256 * 1024 + 1))
        if fault == "usage":
            return reply(request, usage=False)
        if fault == "overrun":
            return reply(request, output=wire_limit(request))
        return reply(request, model="different-model")

    result = await run_free_quota(
        plan, budget, approval_sha256=budget["sha256"], funding_assumption_accepted=True,
        api_key="synthetic-key", transport=httpx.MockTransport(handler),
    )
    assert len(seen) == result["report"]["submitted_calls"] == 1
    assert result["report"]["status"] == "stopped"
    journal = (tmp_path / "run" / "calls.jsonl").read_text()
    assert "SECRET" not in journal and "synthetic-key" not in journal


@pytest.mark.asyncio
async def test_valid_usage_with_invalid_answer_preserves_known_nominal_value(plan, tmp_path):
    budget = ready_budget(plan, tmp_path / "run")

    def handler(request):
        payload = json.loads(reply(request).content)
        payload["choices"][0]["message"]["content"] = ""
        return httpx.Response(200, json=payload)

    result = await run_free_quota(
        plan, budget, approval_sha256=budget["sha256"], funding_assumption_accepted=True,
        api_key="synthetic-key", transport=httpx.MockTransport(handler),
    )
    events = [json.loads(line) for line in (tmp_path / "run" / "calls.jsonl").read_text().splitlines()]
    submission, stopped, summary = events[-3:]
    assert submission["event"] == "submission" and stopped["event"] == "stopped"
    assert stopped["nominal_usage_nusd"] > 0
    assert summary["known_nominal_usage_nusd"] == stopped["nominal_usage_nusd"]
    assert summary["uncertain_calls"] == 0
    assert result["report"]["budget_accounting"]["known_nominal_usage_nusd"] == stopped["nominal_usage_nusd"]


@pytest.mark.asyncio
async def test_journal_failure_before_submission_makes_zero_http_calls(plan, tmp_path, monkeypatch):
    budget = ready_budget(plan, tmp_path / "run")
    original = FreeQuotaOllama._journal
    seen = []

    def fail_submission(self, event):
        if event["event"] == "submission":
            raise OSError("synthetic disk failure")
        return original(self, event)

    monkeypatch.setattr(FreeQuotaOllama, "_journal", fail_submission)
    result = await run_free_quota(
        plan, budget, approval_sha256=budget["sha256"], funding_assumption_accepted=True,
        api_key="synthetic-key", transport=httpx.MockTransport(lambda request: seen.append(request)),
    )
    events = [json.loads(line) for line in (tmp_path / "run" / "calls.jsonl").read_text().splitlines()]
    assert not seen and [event["event"] for event in events] == ["budget", "summary"]
    assert events[-1]["stopped"] is True and events[-1]["stop_reason"] == "journal_failure"
    assert result["report"]["submitted_calls"] == 0


@pytest.mark.asyncio
async def test_journal_failure_after_submission_stops_and_preserves_attempt(plan, tmp_path, monkeypatch):
    budget = ready_budget(plan, tmp_path / "run")
    original = FreeQuotaOllama._journal
    seen = []

    def fail_outcome_once(self, event):
        if event["event"] == "outcome":
            monkeypatch.setattr(FreeQuotaOllama, "_journal", original)
            raise OSError("synthetic disk failure")
        return original(self, event)

    monkeypatch.setattr(FreeQuotaOllama, "_journal", fail_outcome_once)
    result = await run_free_quota(
        plan, budget, approval_sha256=budget["sha256"], funding_assumption_accepted=True,
        api_key="synthetic-key", transport=httpx.MockTransport(
            lambda request: (seen.append(request), reply(request))[1]
        ),
    )
    events = [json.loads(line) for line in (tmp_path / "run" / "calls.jsonl").read_text().splitlines()]
    assert len(seen) == result["report"]["submitted_calls"] == 1
    assert [event["event"] for event in events] == ["budget", "submission", "stopped", "summary"]
    assert events[1]["status"] == "submitted" and events[1]["response"] is None
    assert events[2]["reason"] == "journal_failure"
    assert events[2]["nominal_usage_nusd"] > 0
    assert events[-1]["stopped"] is True and events[-1]["stop_reason"] == "journal_failure"


def wire_limit(request):
    return json.loads(request.content)["max_tokens"] + 1


def reviewed(envelope, result):
    artifact = make_review(envelope, result)
    payload = artifact["review"]
    payload["status"] = "reviewed"
    payload["reviewer"] = "Synthetic independent reviewer"
    payload["attestation"] = {
        "independent": True,
        "statement": "Reviewed each answer against its source quote.",
        "reviewed_at": utc_now().isoformat(),
    }
    calls = {call["id"]: call for call in result["report"]["calls"]}
    cases = {case["id"]: case for case in envelope["plan"]["corpus"]["cases"]}
    sources = envelope["plan"]["sources"]
    for item in payload["answers"]:
        answer = next(a for a in result["report"]["answers"]
                      if a["case_id"] == item["case_id"] and a["mode"] == item["mode"])
        text = calls[answer["selected_call"]]["text"]
        source = sources[item["case_id"]][0]
        source_quote = source["text"][:120]
        answer_quote = text[:120]
        item["verdicts"] = {
            dimension: {
                "status": "pass", "rationale": "Quote checked against the answer and source.",
                "evidence": [
                    {"kind": "answer", "quote": answer_quote},
                    {"kind": "source", "source_id": source["id"], "quote": source_quote},
                ],
            }
            for dimension in item["verdicts"]
        }
    return {"sha256": content_hash(payload), "review": payload}


async def completed_canary(plan, directory, *, key="synthetic-key"):
    budget = ready_budget(plan, directory, key=key)
    result = await run_free_quota(
        plan, budget, approval_sha256=budget["sha256"], funding_assumption_accepted=True,
        api_key=key, transport=httpx.MockTransport(lambda request: reply(request)),
    )
    journal = [json.loads(line) for line in (directory / "calls.jsonl").read_text().splitlines()]
    review = reviewed(plan, result)
    validate_review(plan, result, review, allow_synthetic=True)
    return {"budget": budget, "result": result, "journal": journal, "review": review}


def reviewed_remaining(plan, directory, canary):
    env = draft_free_budget(plan, directory, stage="remaining")
    payload = env["budget"]
    payload.update(
        free_plan_verified=True, zero_purchased_balance_verified=True,
        auto_reload_off_verified=True, account_evidence_reference="synthetic-private-ref",
        account_evidence_sha256="a" * 64, verified_at=utc_now().isoformat(),
        key_account_binding_verified=True,
        key_sha256=canary["budget"]["budget"]["key_sha256"],
        key_binding_evidence_reference="synthetic-key-binding-ref",
        key_binding_evidence_sha256="b" * 64, canary_review_verified=True,
        canary_budget_sha256=canary["budget"]["sha256"],
        canary_results_sha256=canary["result"]["sha256"],
        canary_review_sha256=canary["review"]["sha256"],
        canary_review_reference="synthetic-reviewed-canary-ref",
    )
    for model in payload["models"].values():
        model.update(starter_access_verified=True, availability_reference="synthetic-availability",
                     nominal_rates_verified=True, nominal_rate_reference="synthetic-rates")
    return seal_free_budget(payload)


@pytest.mark.asyncio
async def test_real_synthetic_canary_review_gates_and_runs_remaining_91(plan, tmp_path):
    canary = await completed_canary(plan, tmp_path / "canary")
    remaining = reviewed_remaining(plan, tmp_path / "remaining", canary)
    seen = []

    def handler(request):
        seen.append(request)
        return reply(request)

    result = await run_free_quota(
        plan, remaining, approval_sha256=remaining["sha256"],
        funding_assumption_accepted=True, api_key="synthetic-key",
        transport=httpx.MockTransport(handler), canary_evidence=canary,
    )
    assert result["report"]["case_ids"] == [
        case["id"] for case in plan["plan"]["corpus"]["cases"][1:]
    ]
    assert len(result["report"]["calls"]) == result["report"]["submitted_calls"] == 91
    assert len(seen) == 91


@pytest.mark.asyncio
@pytest.mark.parametrize("fault", ["unreviewed", "wrong_review_hash", "actual_transport"])
async def test_remaining_requires_actual_reviewed_synthetic_canary_before_path_or_client(
    plan, tmp_path, monkeypatch, fault,
):
    canary = await completed_canary(plan, tmp_path / "canary")
    if fault == "unreviewed":
        canary["review"] = make_review(plan, canary["result"])
    remaining = reviewed_remaining(plan, tmp_path / "remaining", canary)
    if fault == "wrong_review_hash":
        payload = remaining["budget"]
        payload["canary_review_sha256"] = "0" * 64
        remaining = seal_free_budget(payload)
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: pytest.fail("client constructed"))
    transport = None if fault == "actual_transport" else httpx.MockTransport(lambda request: reply(request))
    with pytest.raises(ValueError):
        FreeQuotaOllama(
            plan, remaining, approval_sha256=remaining["sha256"],
            funding_assumption_accepted=True, api_key="synthetic-key",
            transport=transport, canary_evidence=canary,
        )
    assert not (tmp_path / "remaining").exists()


@pytest.mark.asyncio
async def test_cancellation_keeps_submission_and_final_summary(plan, tmp_path):
    budget = ready_budget(plan, tmp_path / "run")

    def handler(_request):
        raise asyncio.CancelledError()

    with pytest.raises(asyncio.CancelledError):
        await run_free_quota(
            plan, budget, approval_sha256=budget["sha256"], funding_assumption_accepted=True,
            api_key="synthetic-key", transport=httpx.MockTransport(handler),
        )
    journal = [json.loads(line) for line in (tmp_path / "run" / "calls.jsonl").read_text().splitlines()]
    assert [event["event"] for event in journal] == ["budget", "submission", "stopped", "summary"]
    assert journal[1]["status"] == "submitted" and journal[1]["nominal_usage_nusd"] is None
    assert journal[2]["reason"] == "cancelled"
    assert journal[3]["uncertain_calls"] == 1
