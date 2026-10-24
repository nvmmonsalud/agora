"""Offline budget manifests and preflight. No account, credentials or network reads."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from agora.evaluation import VERSION, scoped_cases, validate_plan
from agora.provenance import content_hash

ENDPOINT = "https://ollama.com/v1"
NUSD_PER_USD = 1_000_000_000
PRICE_REFERENCE = "https://ollama.com/pricing"
MODEL_REFERENCE = "https://ollama.com/api/tags"
# Public 2026-10-24 snapshot: draft evidence, never account/price verification.
DRAFT_MODELS = {
    "nemotron-3-nano:30b-cloud": ("nemotron-3-nano:30b", 60, 240),
    "gpt-oss:120b-cloud": ("gpt-oss:120b", 150, 600),
    "nemotron-3-ultra": ("nemotron-3-ultra", 100, 3000),
}


class StrictModel(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class ModelBudget(StrictModel):
    wire_model: str = Field(min_length=1, max_length=120)
    input_nusd_per_token: int = Field(ge=1, le=NUSD_PER_USD)
    output_nusd_per_token: int = Field(ge=1, le=NUSD_PER_USD)
    model_and_rates_verified: bool = False
    input_accounting_verified: bool = False
    output_includes_reasoning_verified: bool = False
    counter_id: str = Field(default="unverified", min_length=1, max_length=256)
    verification_reference: str = Field(default="", max_length=2000)


class Budget(StrictModel):
    version: Literal[1] = 1
    plan_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    endpoint: Literal["https://ollama.com/v1"] = ENDPOINT
    case_ids: list[str]
    run_directory: str
    account_mode: Literal["unconfirmed", "token-credits", "legacy"] = "unconfirmed"
    account_reference: str = Field(default="", max_length=2000)
    verified_at: str | None = None
    expires_at: str
    available_credit_nusd: int = Field(default=0, ge=0)
    allowance_nusd: int = Field(default=NUSD_PER_USD, ge=1, le=NUSD_PER_USD)
    additional_purchase_nusd: Literal[0] = 0
    max_input_tokens: int = Field(default=8192, ge=1, le=8192)
    max_calls: int = Field(ge=1, le=104)
    max_requested_output_tokens: int = Field(ge=1, le=73728)
    models: dict[str, ModelBudget]
    public_snapshot_date: Literal["2026-10-24"] = "2026-10-24"
    price_reference: Literal["https://ollama.com/pricing"] = PRICE_REFERENCE
    model_reference: Literal["https://ollama.com/api/tags"] = MODEL_REFERENCE


def utc_now():
    return datetime.now(timezone.utc)


def _timestamp(value):
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None or parsed.utcoffset() != timedelta(0):
        raise ValueError("budget timestamps must be UTC")
    return parsed


def seal_budget(payload):
    """Content identification, not a signature or authorization."""
    budget = Budget.model_validate(payload).model_dump()
    return {"sha256": content_hash(budget), "budget": budget}


def draft_budget(envelope, run_directory, *, case_ids=None, now=None):
    plan = validate_plan(envelope)
    if plan["version"] != VERSION:
        raise ValueError("paid-credit budget supports evaluation protocol 1 only")
    cases = scoped_cases(plan, case_ids)
    ids = [case["id"] for case in cases]
    models = {}
    for member in plan["members"]:
        wire, input_rate, output_rate = DRAFT_MODELS[member["model"]]
        models[member["model"]] = ModelBudget(
            wire_model=wire, input_nusd_per_token=input_rate,
            output_nusd_per_token=output_rate,
        )
    budget = Budget(
        plan_sha256=envelope["sha256"], case_ids=ids,
        run_directory=str(Path(run_directory).resolve()),
        expires_at=((now or utc_now()) + timedelta(hours=24)).isoformat(),
        max_calls=len(cases) * 13, max_requested_output_tokens=len(cases) * 9216,
        models=models,
    )
    return seal_budget(budget.model_dump())


def read_budget(envelope, budget_envelope):
    plan = validate_plan(envelope)
    if plan["version"] != VERSION:
        raise ValueError("paid-credit budget supports evaluation protocol 1 only")
    payload = budget_envelope["budget"]
    budget = Budget.model_validate(payload)
    # Compare canonical digests too: bool/int and float/int aliases must fail.
    if (set(budget_envelope) != {"sha256", "budget"}
            or budget_envelope["sha256"] != content_hash(payload)
            or content_hash(payload) != content_hash(budget.model_dump())):
        raise ValueError("budget digest mismatch")
    scoped_cases(plan, budget.case_ids)
    count = len(budget.case_ids)
    if (budget.plan_sha256 != envelope["sha256"]
            or set(budget.models) != {member["model"] for member in plan["members"]}
            or budget.max_calls != count * 13
            or budget.max_requested_output_tokens != count * 9216):
        raise ValueError("budget does not match frozen plan/scope")
    path = Path(budget.run_directory)
    if not path.is_absolute() or path != path.resolve() or not path.name:
        raise ValueError("run directory must be an absolute canonical new path")
    return budget


def preflight(envelope, budget_envelope, *, now=None):
    budget = read_budget(envelope, budget_envelope)
    blockers = []
    now = now or utc_now()
    expires = _timestamp(budget.expires_at)
    if budget.verified_at is None:
        blockers.append("verification_missing")
    else:
        verified = _timestamp(budget.verified_at)
        if not verified <= now < expires <= verified + timedelta(hours=24):
            blockers.append("verification_stale_or_expired")
    if now >= expires:
        blockers.append("budget_expired")
    if budget.account_mode != "token-credits" or not budget.account_reference.strip():
        blockers.append("credit_pricing_account_unverified")
    if budget.available_credit_nusd < budget.allowance_nusd:
        blockers.append("insufficient_existing_credits")
    if Path(budget.run_directory).exists():
        blockers.append("run_directory_exists")
    for model, config in budget.models.items():
        if config.wire_model != DRAFT_MODELS[model][0]:
            blockers.append("unsupported_wire_model:" + model)
        if not config.model_and_rates_verified or not config.verification_reference.strip():
            blockers.append("model_or_rates_unverified:" + model)
        if (not config.input_accounting_verified or not config.counter_id.strip()
                or config.counter_id == "unverified"):
            blockers.append("input_accounting_unverified:" + model)
        if not config.output_includes_reasoning_verified:
            blockers.append("reasoning_output_limit_unverified:" + model)
    # Upper envelope for the approved scope, not an expected usage estimate.
    maximum = 0
    for model, config in budget.models.items():
        arbiter = model == "nemotron-3-ultra"
        calls = (5 if arbiter else 4) * len(budget.case_ids)
        output = (5120 if arbiter else 2048) * len(budget.case_ids)
        maximum += (calls * budget.max_input_tokens * config.input_nusd_per_token
                    + output * config.output_nusd_per_token)
    return {
        "budget_sha256": budget_envelope["sha256"], "plan_sha256": envelope["sha256"],
        "ready": not blockers, "blockers": blockers,
        "max_calls": budget.max_calls,
        "max_requested_output_tokens": budget.max_requested_output_tokens,
        "conditional_max_cost_nusd": maximum,
        "full_scope_fits_allowance": maximum <= budget.allowance_nusd,
        "allowance_nusd": budget.allowance_nusd,
        "model_calls": 0, "account_accessed": False,
        "assurance": "Conditional on verified token accounting, rates and provider enforcement; not a provider-side billing cap.",
    }
