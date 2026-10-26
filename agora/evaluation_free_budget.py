"""Offline conditional free-quota budget manifests and preflight.

This module only validates operator-supplied declarations. It never reads an
account, credentials, network, or filesystem state beyond a run-path diagnostic.
"""

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from agora.evaluation import (
    VERSION as PROTOCOL_V1, VERSION_V2 as PROTOCOL_V2,
    VERSION_V3 as PROTOCOL_V3, validate_plan,
)
from agora.evaluation_budget import DRAFT_MODELS, ENDPOINT, NUSD_PER_USD, PRICE_REFERENCE
from agora.provenance import content_hash

VERSION = "agora-free-quota-budget-1"
VERSION_V2 = "agora-free-quota-budget-2"
VERSION_V3 = "agora-free-quota-budget-3"
ACCOUNT_MODE = "free-starter-quota"
FUNDING_ASSUMPTION = (
    "Conditional prepaid-funding interpretation: with a freshly observed Free account, zero purchased balance, and auto-reload disabled, no additional cash charge is expected under the ordinary prepaid interpretation. Provider terms do not explicitly establish Free-only overdraft or fallback-charge behavior; provider-side cash cap is unverified."
)


class StrictModel(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class FreeModelBudget(StrictModel):
    wire_model: str = Field(min_length=1, max_length=120)
    starter_access_verified: bool = False
    availability_reference: str = Field(default="", max_length=2000)
    nominal_input_nusd_per_token: int = Field(ge=1, le=NUSD_PER_USD)
    nominal_output_nusd_per_token: int = Field(ge=1, le=NUSD_PER_USD)
    nominal_rates_verified: bool = False
    nominal_rate_reference: str = Field(default="", max_length=2000)


class FreeBudget(StrictModel):
    version: Literal["agora-free-quota-budget-1"] = VERSION
    plan_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    endpoint: Literal["https://ollama.com/v1"] = ENDPOINT
    stage: Literal["canary", "remaining"]
    case_ids: list[str]
    run_directory: str
    max_calls: int = Field(ge=1, le=104)
    max_requested_output_tokens: int = Field(ge=1, le=73728)
    expires_at: str
    account_mode: Literal["free-starter-quota"] = ACCOUNT_MODE
    free_plan_verified: bool = False
    zero_purchased_balance_verified: bool = False
    auto_reload_off_verified: bool = False
    account_evidence_reference: str = Field(default="", max_length=2000)
    account_evidence_sha256: str | None = None
    verified_at: str | None = None
    key_account_binding_verified: bool = False
    key_sha256: str | None = None
    key_binding_evidence_reference: str = Field(default="", max_length=2000)
    key_binding_evidence_sha256: str | None = None
    additional_purchase_nusd: Literal[0] = 0
    expected_additional_cash_nusd: Literal[0] = 0
    provider_cash_hard_cap_verified: Literal[False] = False
    input_token_bound_verified: Literal[False] = False
    reasoning_output_bound_verified: Literal[False] = False
    approval_requires_explicit_funding_assumption_acceptance: Literal[True] = True
    funding_assumption: Literal[FUNDING_ASSUMPTION] = FUNDING_ASSUMPTION
    models: dict[str, FreeModelBudget]
    canary_review_verified: bool = False
    canary_budget_sha256: str | None = None
    canary_results_sha256: str | None = None
    canary_review_sha256: str | None = None
    canary_review_reference: str = Field(default="", max_length=2000)


class FreeBudgetV2(FreeBudget):
    version: Literal["agora-free-quota-budget-2"] = VERSION_V2
    max_requested_output_tokens: int = Field(ge=1, le=294912)


class FreeBudgetV3(FreeBudgetV2):
    version: Literal["agora-free-quota-budget-3"] = VERSION_V3
    preregistration_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


def utc_now():
    return datetime.now(timezone.utc)


def _timestamp(value):
    if type(value) is not str:
        raise ValueError("budget timestamps must be UTC")
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None or parsed.utcoffset() != timedelta(0):
        raise ValueError("budget timestamps must be UTC")
    return parsed


def _hash_or_none(value):
    return value is None or (type(value) is str and len(value) == 64 and all(c in "0123456789abcdef" for c in value))


def _strict_literal_types(payload):
    """Reject Python bool/int aliases before Pydantic literal validation."""
    if not isinstance(payload, dict):
        raise ValueError("invalid free budget")
    for key in ("additional_purchase_nusd", "expected_additional_cash_nusd"):
        if key in payload and type(payload[key]) is not int:
            raise ValueError("invalid free budget")
    for key in ("provider_cash_hard_cap_verified", "input_token_bound_verified",
                "reasoning_output_bound_verified", "approval_requires_explicit_funding_assumption_acceptance"):
        if key in payload and type(payload[key]) is not bool:
            raise ValueError("invalid free budget")
    for key in ("free_plan_verified", "zero_purchased_balance_verified", "auto_reload_off_verified",
                "key_account_binding_verified", "canary_review_verified"):
        if key in payload and type(payload[key]) is not bool:
            raise ValueError("invalid free budget")
    for key in ("max_calls", "max_requested_output_tokens"):
        if key in payload and type(payload[key]) is not int:
            raise ValueError("invalid free budget")
    models = payload.get("models")
    if isinstance(models, dict):
        for model in models.values():
            if not isinstance(model, dict):
                continue
            for key in ("starter_access_verified", "nominal_rates_verified"):
                if key in model and type(model[key]) is not bool:
                    raise ValueError("invalid free budget")
            for key in ("nominal_input_nusd_per_token", "nominal_output_nusd_per_token"):
                if key in model and type(model[key]) is not int:
                    raise ValueError("invalid free budget")


def _validate(payload):
    _strict_literal_types(payload)
    if isinstance(payload, dict) and payload.get("version") == VERSION_V3:
        model = FreeBudgetV3
    elif isinstance(payload, dict) and payload.get("version") == VERSION_V2:
        model = FreeBudgetV2
    else:
        model = FreeBudget
    try:
        budget = model.model_validate(payload)
    except (ValidationError, TypeError, ValueError):
        raise ValueError("invalid free budget") from None
    normalized = budget.model_dump()
    if content_hash(payload) != content_hash(normalized):
        raise ValueError("free budget type or normalization mismatch")
    for key in ("account_evidence_sha256", "key_sha256", "key_binding_evidence_sha256",
                "canary_budget_sha256", "canary_results_sha256", "canary_review_sha256"):
        if not _hash_or_none(getattr(budget, key)):
            raise ValueError("invalid free budget digest")
    _timestamp(budget.expires_at)
    if budget.verified_at is not None:
        _timestamp(budget.verified_at)
    return budget


def seal_free_budget(payload):
    """Content identification, not a signature or authorization."""
    budget = _validate(payload).model_dump()
    return {"sha256": content_hash(budget), "budget": budget}


def _scope(plan, stage):
    ids = [case["id"] for case in plan["corpus"]["cases"]]
    if len(ids) != 8:
        raise ValueError("free budget requires the frozen eight-case plan")
    if stage == "canary":
        return ids[:1]
    if stage == "remaining":
        return ids[1:]
    raise ValueError("invalid free budget stage")


def _registered_preregistration(plan):
    from agora.evaluation_validation_profile import (
        CORPUS_SHA256, PREREGISTRATION_SHA256, PROFILE_ID, REGISTERED_PLAN_SHA256,
        validate_registered_corpus,
    )

    corpus = plan["corpus"]
    try:
        preregistration = validate_registered_corpus(corpus)
        if (content_hash(plan) != REGISTERED_PLAN_SHA256
                or not isinstance(preregistration, dict)
                or preregistration.get("version") != PROFILE_ID
                or content_hash(preregistration) != PREREGISTRATION_SHA256
                or content_hash(corpus) != CORPUS_SHA256):
            raise ValueError("unsupported registered study")
    except (KeyError, TypeError, ValueError):
        raise ValueError("unsupported free execution protocol; offline candidate only") from None
    return PREREGISTRATION_SHA256


def draft_free_budget(envelope, run_directory, *, stage="canary", now=None,
                      canary_evidence=None, allow_synthetic=False):
    plan = validate_plan(envelope)
    if plan["version"] not in (PROTOCOL_V1, PROTOCOL_V2, PROTOCOL_V3):
        raise ValueError("unsupported free execution protocol; offline candidate only")
    preregistration_sha256 = None
    if plan["version"] == PROTOCOL_V3:
        preregistration_sha256 = _registered_preregistration(plan)
        if type(allow_synthetic) is not bool:
            raise ValueError("synthetic evidence label required")
    budget_model = {
        PROTOCOL_V1: FreeBudget,
        PROTOCOL_V2: FreeBudgetV2,
        PROTOCOL_V3: FreeBudgetV3,
    }[plan["version"]]
    cases = _scope(plan, stage)
    models = {}
    for member in plan["members"]:
        wire, input_rate, output_rate = DRAFT_MODELS[member["model"]]
        models[member["model"]] = FreeModelBudget(
            wire_model=wire, nominal_input_nusd_per_token=input_rate,
            nominal_output_nusd_per_token=output_rate,
        ).model_dump()
    claims = {}
    if plan["version"] == PROTOCOL_V3 and stage == "remaining":
        if (not isinstance(canary_evidence, dict)
                or set(canary_evidence) != {"budget", "result", "journal", "review"}):
            raise ValueError("registered V3 remaining scope requires accepted canary evidence")
        try:
            canary_budget = canary_evidence["budget"]
            canary_result = canary_evidence["result"]
            canary_review = canary_evidence["review"]
            claims = {
                "canary_review_verified": True,
                "canary_budget_sha256": canary_budget["sha256"],
                "canary_results_sha256": canary_result["sha256"],
                "canary_review_sha256": canary_review["sha256"],
                "canary_review_reference": (
                    "Validated canary review artifact SHA-256 "
                    + canary_review["sha256"]
                ),
            }
        except (KeyError, TypeError):
            raise ValueError("registered V3 remaining scope requires accepted canary evidence") from None
    payload = budget_model(
        version=budget_model.model_fields["version"].default,
        plan_sha256=envelope["sha256"], stage=stage, case_ids=cases,
        run_directory=str(Path(run_directory).resolve()),
        max_calls=len(cases) * 13,
        max_requested_output_tokens=len(cases) * plan["limits"]["max_requested_output_tokens"] // len(plan["corpus"]["cases"]),
        expires_at=((now or utc_now()) + timedelta(hours=1)).isoformat(), models=models,
        **({"preregistration_sha256": preregistration_sha256} if preregistration_sha256 else {}),
        **claims,
    ).model_dump()
    drafted = seal_free_budget(payload)
    if plan["version"] == PROTOCOL_V3 and stage == "remaining":
        from agora.evaluation_free_evidence import validate_free_canary

        validate_free_canary(
            envelope, drafted, canary_evidence, allow_synthetic=allow_synthetic,
        )
    return drafted


def read_free_budget(envelope, budget_envelope):
    plan = validate_plan(envelope)
    if plan["version"] not in (PROTOCOL_V1, PROTOCOL_V2, PROTOCOL_V3):
        raise ValueError("unsupported free execution protocol; offline candidate only")
    expected_preregistration_sha256 = (
        _registered_preregistration(plan) if plan["version"] == PROTOCOL_V3 else None
    )
    if not isinstance(budget_envelope, dict) or set(budget_envelope) != {"sha256", "budget"}:
        raise ValueError("invalid free budget envelope")
    payload = budget_envelope["budget"]
    budget = _validate(payload)
    if type(budget_envelope["sha256"]) is not str or budget_envelope["sha256"] != content_hash(payload):
        raise ValueError("free budget digest mismatch")
    scope = _scope(plan, budget.stage)
    expected_budget_version = {
        PROTOCOL_V1: VERSION,
        PROTOCOL_V2: VERSION_V2,
        PROTOCOL_V3: VERSION_V3,
    }[plan["version"]]
    if (budget.plan_sha256 != envelope["sha256"] or budget.case_ids != scope
            or set(budget.models) != {member["model"] for member in plan["members"]}
            or budget.max_calls != len(scope) * 13
            or budget.max_requested_output_tokens != len(scope) * (
                plan["limits"]["max_requested_output_tokens"] // len(plan["corpus"]["cases"])
            ) or budget.version != expected_budget_version
            or (plan["version"] == PROTOCOL_V3
                and budget.preregistration_sha256 != expected_preregistration_sha256)):
        raise ValueError("free budget does not match frozen plan/scope")
    if (budget.stage == "canary"
            and (budget.canary_review_verified is not False
                 or budget.canary_budget_sha256 is not None
                 or budget.canary_results_sha256 is not None
                 or budget.canary_review_sha256 is not None
                 or budget.canary_review_reference != "")):
        raise ValueError("canary budget cannot contain prior review claims")
    path = Path(budget.run_directory)
    if not path.is_absolute() or path != path.resolve() or not path.name:
        raise ValueError("run directory must be an absolute canonical new path")
    for member in plan["members"]:
        cfg = budget.models[member["model"]]
        expected = DRAFT_MODELS[member["model"]]
        if (cfg.wire_model != expected[0]
                or cfg.nominal_input_nusd_per_token != expected[1]
                or cfg.nominal_output_nusd_per_token != expected[2]):
            raise ValueError("unsupported free model mapping or nominal rates")
    return budget


def free_preflight(envelope, budget_envelope, *, now=None):
    budget = read_free_budget(envelope, budget_envelope)
    plan = validate_plan(envelope)
    now = now or utc_now()
    if (not isinstance(now, datetime) or now.tzinfo is None
            or now.utcoffset() != timedelta(0)):
        raise ValueError("preflight time must be UTC")
    blockers = []
    expires = _timestamp(budget.expires_at)
    if budget.verified_at is None:
        blockers.append("verification_missing")
    else:
        verified = _timestamp(budget.verified_at)
        if not verified <= now < expires <= verified + timedelta(hours=1):
            blockers.append("verification_stale_or_expired")
    if now >= expires:
        blockers.append("budget_expired")
    claims = (
        (budget.free_plan_verified, "free_plan_unverified"),
        (budget.zero_purchased_balance_verified, "zero_purchased_balance_unverified"),
        (budget.auto_reload_off_verified, "auto_reload_not_verified_off"),
    )
    for confirmed, reason in claims:
        if confirmed is not True:
            blockers.append(reason)
    if (not budget.account_evidence_reference.strip() or not budget.account_evidence_sha256
            or not budget.key_account_binding_verified or not budget.key_sha256
            or not budget.key_binding_evidence_reference.strip() or not budget.key_binding_evidence_sha256):
        blockers.append("account_or_key_binding_evidence_missing")
    for member in plan["members"]:
        model = member["model"]
        config = budget.models[model]
        if not config.starter_access_verified or not config.availability_reference.strip():
            blockers.append("starter_access_unverified:" + model)
        if not config.nominal_rates_verified or not config.nominal_rate_reference.strip():
            blockers.append("nominal_rates_unverified:" + model)
    if budget.stage == "remaining":
        digests = (budget.canary_budget_sha256, budget.canary_results_sha256, budget.canary_review_sha256)
        if (not budget.canary_review_verified or any(value is None for value in digests)
                or not budget.canary_review_reference.strip()):
            blockers.append("validated_canary_review_missing")
    exists = Path(budget.run_directory).exists()
    if exists:
        blockers.append("run_directory_exists")
    return {
        "budget_sha256": budget_envelope["sha256"], "plan_sha256": envelope["sha256"],
        "stage": budget.stage, "case_ids": budget.case_ids,
        "ready": not blockers, "blockers": blockers,
        "max_calls": budget.max_calls,
        "max_requested_output_tokens": budget.max_requested_output_tokens,
        "max_request_bytes": plan["limits"]["max_request_bytes"],
        "retrospective_recorded_token_stop": plan["limits"]["recorded_token_stop"],
        "call_timeout_seconds": plan["limits"]["call_timeout"],
        "batch_timeout_seconds": plan["limits"]["batch_timeout"],
        "run_directory_exists": exists,
        "additional_purchase_nusd": 0,
        "expected_additional_cash_nusd": 0,
        "provider_cash_hard_cap_verified": False,
        "input_token_bound_verified": False,
        "reasoning_output_bound_verified": False,
        "funding_assumption": FUNDING_ASSUMPTION,
        "nominal_usage_is_cash_charge": False,
        "model_calls": 0, "account_accessed": False,
        "assurances": {
            "nominal_usage": "Published-rate valuation applies only to provider-reported usage; it is not a cash bill or exact pre-submit reserve.",
            "additional_cash": "No additional cash charge is expected only under the stated ordinary prepaid-funding interpretation; fallback or overdraft behavior is not verified.",
            "input_tokens": "No verified pre-submit bound on actual input-token consumption is available.",
            "reasoning_tokens": "No verified reasoning-inclusive output bound or enforcement guarantee is available.",
            "provider_cash_cap": "No provider-side hard cash cap is verified.",
        },
    }
