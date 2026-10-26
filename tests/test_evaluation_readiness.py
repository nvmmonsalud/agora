"""Offline readiness inspection tests; trusted counters and HTTP are never used."""

import json
from types import MappingProxyType

import pytest

from agora.evaluation_budget import draft_budget, seal_budget, utc_now
from agora.evaluation_provider import BudgetedOllama, InputCounter, execution_readiness
from scripts.check_evaluation import CORPUS
from scripts.evaluate import main
from agora.evaluation import make_plan


@pytest.fixture
def plan():
    return make_plan(json.loads(CORPUS.read_text()))


def ready_budget(plan, directory):
    payload = draft_budget(plan, directory, case_ids=["supported-price"])["budget"]
    payload.update(account_mode="token-credits", account_reference="synthetic operator claim",
                   verified_at=utc_now().isoformat(), available_credit_nusd=1_000_000_000)
    for model in payload["models"].values():
        model.update(model_and_rates_verified=True, input_accounting_verified=True,
                     output_includes_reasoning_verified=True,
                     counter_id="synthetic-counter", verification_reference="synthetic claim")
    return seal_budget(payload)


def registrations(budget):
    return {model["wire_model"]: InputCounter(model["counter_id"], lambda _request: pytest.fail("counter invoked"))
            for model in budget["budget"]["models"].values()}


def test_inspection_is_side_effect_free_and_separates_manifest_from_execution(plan, tmp_path, monkeypatch):
    destination = tmp_path / "new-run"
    budget = ready_budget(plan, destination)
    monkeypatch.setattr("pathlib.Path.mkdir", lambda *a, **k: pytest.fail("directory created"))
    monkeypatch.setattr("httpx.AsyncClient", lambda **kwargs: pytest.fail("HTTP client constructed"))
    check = execution_readiness(plan, budget, counters=registrations(budget), api_key_provided=True)
    assert check["manifest_ready"] is True
    assert check["execution_ready"] is False
    assert check["plan_sha256"] == plan["sha256"]
    assert check["budget_sha256"] == budget["sha256"]
    assert any(item["code"] == "approval_missing_or_mismatched" for item in check["blockers"])
    assert not destination.exists()


def test_all_dependencies_present_is_ready_without_invoking_them(plan, tmp_path, monkeypatch):
    destination = tmp_path / "run"
    budget = ready_budget(plan, destination)
    monkeypatch.setattr("pathlib.Path.mkdir", lambda *a, **k: pytest.fail("directory created"))
    monkeypatch.setattr("httpx.AsyncClient", lambda **kwargs: pytest.fail("HTTP client constructed"))
    result = execution_readiness(plan, budget, approval_sha256=budget["sha256"],
                                counters=registrations(budget), api_key_provided=True)
    assert result["manifest_ready"] is True
    assert result["execution_ready"] is True
    assert result["blockers"] == []
    assert not destination.exists()


@pytest.mark.parametrize("registry_type", [MappingProxyType, type("CounterRegistry", (dict,), {})])
def test_readiness_accepts_existing_mapping_registries(plan, tmp_path, registry_type):
    budget = ready_budget(plan, tmp_path / "run")
    result = execution_readiness(
        plan, budget, approval_sha256=budget["sha256"],
        counters=registry_type(registrations(budget)), api_key_provided=True,
    )
    assert result["execution_ready"] is True
    assert result["blockers"] == []


@pytest.mark.parametrize("counter,expected", [
    (None, "counter_missing"),
    (InputCounter("wrong", lambda _: 1), "counter_identity_mismatch"),
    (InputCounter("synthetic-counter", None), "counter_not_callable"),
])
def test_inspection_reports_counter_registration_without_calling_it(plan, tmp_path, counter, expected):
    budget = ready_budget(plan, tmp_path / "run")
    values = registrations(budget)
    key = next(iter(values))
    if counter is None:
        del values[key]
    else:
        values[key] = counter
    result = execution_readiness(plan, budget, approval_sha256=budget["sha256"],
                                counters=values, api_key_provided=True)
    assert any(blocker["code"] == expected for blocker in result["blockers"])
    assert result["execution_ready"] is False


def test_missing_key_and_parent_are_actionable_blockers(plan, tmp_path):
    budget = ready_budget(plan, tmp_path / "missing-parent" / "run")
    result = execution_readiness(plan, budget, approval_sha256=budget["sha256"],
                                counters=registrations(budget))
    codes = {blocker["code"] for blocker in result["blockers"]}
    assert {"explicit_api_key_missing", "run_parent_unavailable"} <= codes
    assert result["manifest_ready"] is True
    assert result["execution_ready"] is False


def test_parent_file_is_reported_as_unavailable(plan, tmp_path):
    parent_file = tmp_path / "not-a-directory"
    parent_file.write_text("x")
    budget = ready_budget(plan, parent_file / "run")
    result = execution_readiness(plan, budget, approval_sha256=budget["sha256"],
                                counters=registrations(budget), api_key_provided=True)
    assert any(blocker["code"] == "run_parent_unavailable" for blocker in result["blockers"])


def test_preflight_blockers_are_structured_and_tampering_still_raises(plan, tmp_path):
    budget = draft_budget(plan, tmp_path / "run")
    result = execution_readiness(plan, budget)
    assert result["manifest_ready"] is False
    assert any(blocker["code"] == "credit_pricing_account_unverified" for blocker in result["blockers"])
    changed = dict(budget)
    changed["budget"] = dict(budget["budget"], allowance_nusd=1)
    with pytest.raises(ValueError, match="digest"):
        execution_readiness(plan, changed)


@pytest.mark.parametrize("gate", ["approval", "identity", "noncallable", "key", "parent"])
def test_constructor_rejects_before_path_creation_and_http_client(plan, tmp_path, monkeypatch, gate):
    destination = tmp_path / "run"
    key = "synthetic-key"
    if gate == "parent":
        destination = tmp_path / "missing-parent" / "run"
    budget = ready_budget(plan, destination)
    approval = budget["sha256"]
    values = registrations(budget)
    if gate == "approval":
        approval = None
    elif gate in {"identity", "noncallable"}:
        wire = next(iter(values))
        values[wire] = InputCounter("wrong" if gate == "identity" else "synthetic-counter",
                                    (lambda _: 1) if gate == "identity" else None)
    elif gate == "key":
        key = ""
    monkeypatch.setattr("httpx.AsyncClient", lambda **kwargs: pytest.fail("HTTP client constructed"))
    with pytest.raises(ValueError, match="readiness"):
        BudgetedOllama(plan, budget, approval_sha256=approval, counters=values, api_key=key)
    assert not destination.exists()


def test_readiness_cli_has_no_live_inputs_and_reports_live_disabled(plan, tmp_path, capsys):
    plan_path, budget_path = tmp_path / "plan.json", tmp_path / "budget.json"
    plan_path.write_text(json.dumps(plan))
    budget_path.write_text(json.dumps(ready_budget(plan, tmp_path / "run")))
    main(["readiness", "--plan", str(plan_path), "--budget", str(budget_path)])
    result = json.loads(capsys.readouterr().out)
    assert result["live_enabled"] is False
    assert result["manifest_ready"] is True and result["execution_ready"] is False
    assert result["preflight"]["model_calls"] == 0
    assert "api_key" not in result and "approval_sha256" not in result and "counters" not in result


def test_atomic_directory_creation_still_refuses_a_path_created_after_inspection(plan, tmp_path, monkeypatch):
    import agora.evaluation_provider as provider

    destination = tmp_path / "run"
    budget = ready_budget(plan, destination)
    inspect = provider.execution_readiness

    def inspect_then_race(*args, **kwargs):
        result = inspect(*args, **kwargs)
        assert result["execution_ready"] is True
        destination.mkdir()
        return result

    monkeypatch.setattr(provider, "execution_readiness", inspect_then_race)
    monkeypatch.setattr("httpx.AsyncClient", lambda **kwargs: pytest.fail("HTTP client constructed"))
    with pytest.raises(FileExistsError):
        BudgetedOllama(plan, budget, approval_sha256=budget["sha256"],
                       counters=registrations(budget), api_key="synthetic-key")
    assert list(destination.iterdir()) == []
