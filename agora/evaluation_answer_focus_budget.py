"""Offline paired V5 answer-focus budget drafting and preflight.

Budgets are operator-supplied declarations. Drafting and validation do not
inspect credentials, accounts, provider services, or private evidence files.
"""

from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from agora.evaluation_budget import DRAFT_MODELS, ENDPOINT
from agora.evaluation_free_budget import FUNDING_ASSUMPTION, FreeModelBudget
from agora.evaluation_answer_focus import validate_answer_focus_study, _strict_json
from agora.provenance import content_hash

VERSION = "agora-answer-focus-free-budget-1"
REGISTERED_STUDY_SHA256 = "0c5a0029878f9902de74a7ecabe6c87185dd0547bd1aedb8d988da4732e564e2"
ACCOUNT_MODE = "free-starter-quota"
_VARIANTS = ("control", "answer-focus")
_STAGES = ("screen", "confirmation")
_SCOPE = {
    "screen": (156, 442368),
    "confirmation": (156, 442368),
}


class StrictModel(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class AnswerFocusBudget(StrictModel):
    version: Literal["agora-answer-focus-free-budget-1"] = VERSION
    study_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    preregistration_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    plan_sha256: dict[str, str]
    endpoint: Literal["https://ollama.com/v1"] = ENDPOINT
    stage: Literal["screen", "confirmation"]
    case_ids: list[str]
    run_directory: str
    max_calls: int = Field(ge=1, le=156)
    max_requested_output_tokens: int = Field(ge=1, le=442368)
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
    screen_evidence_sha256: str | None = None
    screen_comparison_sha256: str | None = None
    screen_synthetic: bool | None = None


def utc_now():
    return datetime.now(timezone.utc)


def _fail(message="invalid answer-focus budget"):
    raise ValueError(message) from None


def _timestamp(value):
    if type(value) is not str:
        _fail("budget timestamps must be UTC")
    try:
        parsed = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        _fail("budget timestamps must be UTC")
    if parsed.tzinfo is None or parsed.utcoffset() != timedelta(0):
        _fail("budget timestamps must be UTC")
    return parsed


def _strict_types(payload):
    _strict_json(payload)
    if type(payload) is not dict:
        _fail()
    bool_fields = (
        "free_plan_verified", "zero_purchased_balance_verified",
        "auto_reload_off_verified", "key_account_binding_verified",
        "provider_cash_hard_cap_verified", "input_token_bound_verified",
        "reasoning_output_bound_verified",
        "approval_requires_explicit_funding_assumption_acceptance",
    )
    int_fields = (
        "max_calls", "max_requested_output_tokens", "additional_purchase_nusd",
        "expected_additional_cash_nusd",
    )
    for key in bool_fields:
        if key in payload and type(payload[key]) is not bool:
            _fail()
    for key in int_fields:
        if key in payload and type(payload[key]) is not int:
            _fail()
    for key in ("account_evidence_sha256", "verified_at", "key_sha256",
                "key_binding_evidence_sha256", "screen_evidence_sha256",
                "screen_comparison_sha256"):
        if key in payload and payload[key] is not None and type(payload[key]) is not str:
            _fail()
    if "screen_synthetic" in payload and payload["screen_synthetic"] is not None \
            and type(payload["screen_synthetic"]) is not bool:
        _fail()
    models = payload.get("models")
    if type(models) is dict:
        for model in models.values():
            if type(model) is not dict:
                _fail()
            for key in ("starter_access_verified", "nominal_rates_verified"):
                if key in model and type(model[key]) is not bool:
                    _fail()
            for key in ("nominal_input_nusd_per_token", "nominal_output_nusd_per_token"):
                if key in model and type(model[key]) is not int:
                    _fail()


def _parse_budget(payload):
    _strict_types(payload)
    try:
        budget = AnswerFocusBudget.model_validate(payload)
    except (ValidationError, TypeError, ValueError):
        _fail()
    normalized = budget.model_dump()
    if content_hash(payload) != content_hash(normalized):
        _fail("answer-focus budget type or normalization mismatch")
    for field in ("study_sha256", "preregistration_sha256"):
        value = getattr(budget, field)
        if not _is_hash(value):
            _fail("invalid answer-focus budget digest")
    for field in ("account_evidence_sha256", "key_sha256",
                  "key_binding_evidence_sha256", "screen_evidence_sha256",
                  "screen_comparison_sha256"):
        value = getattr(budget, field)
        if value is not None and not _is_hash(value):
            _fail("invalid answer-focus budget digest")
    _timestamp(budget.expires_at)
    if budget.verified_at is not None:
        _timestamp(budget.verified_at)
    return budget


def _is_hash(value):
    return (type(value) is str and len(value) == 64
            and all(char in "0123456789abcdef" for char in value))


def seal_answer_focus_budget(payload):
    """Seal content identity; this is not a signature or execution grant."""
    try:
        _strict_json(payload)
        canonical = _parse_budget(payload).model_dump()
        return {"sha256": content_hash(canonical), "budget": canonical}
    except Exception:
        _fail()


def _registered(study_envelope):
    try:
        _strict_json(study_envelope)
        payload = validate_answer_focus_study(study_envelope)
        if (type(study_envelope) is not dict
                or study_envelope.get("sha256") != REGISTERED_STUDY_SHA256
                or study_envelope.get("sha256") != content_hash(payload)
                or payload.get("live_enabled") is not False
                or payload.get("quality_evaluated") is not False
                or payload.get("m4") != "hold"):
            _fail()
        plans = payload["plans"]
        if (type(plans) is not dict or set(plans) != set(_VARIANTS)
                or payload["plan_sha256"] != {
                    variant: plans[variant]["sha256"] for variant in _VARIANTS
                }):
            _fail()
        return payload
    except Exception:
        _fail("unsupported answer-focus study")


def _stage_ids(study, stage):
    if type(stage) is not str or stage not in _STAGES:
        _fail("invalid answer-focus stage")
    stages = study["stages"]
    ids = stages[stage]
    if type(ids) is not list or not ids or any(type(item) is not str for item in ids):
        _fail("invalid answer-focus stage scope")
    return list(ids)


def draft_answer_focus_budget(study, run_directory, *, stage="screen",
                               screen_evidence=None, allow_synthetic=False, now=None):
    try:
        registered = _registered(study)
        if type(allow_synthetic) is not bool:
            _fail("synthetic evidence label required")
        if not isinstance(now if now is not None else utc_now(), datetime):
            _fail("draft time must be UTC")
        instant = now if now is not None else utc_now()
        if instant.tzinfo is None or instant.utcoffset() != timedelta(0):
            _fail("draft time must be UTC")
        ids = _stage_ids(registered, stage)
        screen_hash = comparison_hash = None
        screen_synthetic = None
        if stage == "screen":
            if screen_evidence is not None:
                _fail("screen budget cannot contain prior screen evidence")
        else:
            if type(screen_evidence) is not dict:
                _fail("confirmation requires validated screen evidence")
            # Imported lazily to avoid the study/evidence/budget dependency cycle.
            from agora.evaluation_answer_focus_evidence import validate_answer_focus_screen
            checked = validate_answer_focus_screen(
                study, screen_evidence, allow_synthetic=allow_synthetic,
            )
            screen_hash = checked["screen_evidence_sha256"]
            comparison_hash = checked["screen_comparison_sha256"]
            if type(checked.get("synthetic")) is not bool:
                _fail("screen evidence synthetic label missing")
            screen_synthetic = checked["synthetic"]
        model_names = {member["model"] for variant in _VARIANTS
                       for member in registered["plans"][variant]["plan"]["members"]}
        models = {}
        for name in sorted(model_names):
            wire, input_rate, output_rate = DRAFT_MODELS[name]
            models[name] = FreeModelBudget(
                wire_model=wire,
                nominal_input_nusd_per_token=input_rate,
                nominal_output_nusd_per_token=output_rate,
            ).model_dump()
        calls, output_tokens = _SCOPE[stage]
        payload = AnswerFocusBudget(
            study_sha256=study["sha256"],
            preregistration_sha256=registered["preregistration_sha256"],
            plan_sha256=deepcopy(registered["plan_sha256"]),
            stage=stage, case_ids=ids,
            run_directory=str(Path(run_directory).resolve()),
            max_calls=calls, max_requested_output_tokens=output_tokens,
            expires_at=(instant + timedelta(hours=1)).isoformat(),
            models=models, screen_evidence_sha256=screen_hash,
            screen_comparison_sha256=comparison_hash,
            screen_synthetic=screen_synthetic,
        ).model_dump()
        return seal_answer_focus_budget(payload)
    except Exception:
        _fail()


def read_answer_focus_budget(study, envelope):
    try:
        registered = _registered(study)
        if type(envelope) is not dict or set(envelope) != {"sha256", "budget"}:
            _fail()
        payload = envelope["budget"]
        budget = _parse_budget(payload)
        if type(envelope["sha256"]) is not str or envelope["sha256"] != content_hash(payload):
            _fail("answer-focus budget digest mismatch")
        stage = budget.stage
        ids = _stage_ids(registered, stage)
        calls, output_tokens = _SCOPE[stage]
        model_names = {member["model"] for variant in _VARIANTS
                       for member in registered["plans"][variant]["plan"]["members"]}
        expected_plans = {variant: registered["plans"][variant]["sha256"]
                          for variant in _VARIANTS}
        if (budget.study_sha256 != study["sha256"]
                or budget.preregistration_sha256 != registered["preregistration_sha256"]
                or budget.plan_sha256 != expected_plans
                or budget.case_ids != ids
                or budget.max_calls != calls
                or budget.max_requested_output_tokens != output_tokens
                or set(budget.models) != model_names):
            _fail("answer-focus budget does not match registered stage")
        if stage == "screen":
            if (budget.screen_evidence_sha256 is not None
                    or budget.screen_comparison_sha256 is not None
                    or budget.screen_synthetic is not None):
                _fail("screen budget cannot contain prior screen evidence")
        elif (not _is_hash(budget.screen_evidence_sha256)
              or not _is_hash(budget.screen_comparison_sha256)
              or type(budget.screen_synthetic) is not bool):
            _fail("confirmation budget requires screen evidence hashes")
        path = Path(budget.run_directory)
        if not path.is_absolute() or path != path.resolve() or not path.name:
            _fail("run directory must be an absolute canonical new path")
        for name, config in budget.models.items():
            wire, input_rate, output_rate = DRAFT_MODELS[name]
            if (config.wire_model != wire
                    or config.nominal_input_nusd_per_token != input_rate
                    or config.nominal_output_nusd_per_token != output_rate):
                _fail("unsupported answer-focus model mapping or nominal rates")
        return budget
    except Exception:
        _fail()


def answer_focus_preflight(study, envelope, *, now=None):
    try:
        budget = read_answer_focus_budget(study, envelope)
        registered = _registered(study)
        instant = now if now is not None else utc_now()
        if (not isinstance(instant, datetime) or instant.tzinfo is None
                or instant.utcoffset() != timedelta(0)):
            _fail("preflight time must be UTC")
        blockers = []
        expires = _timestamp(budget.expires_at)
        if budget.verified_at is None:
            blockers.append("verification_missing")
        else:
            verified = _timestamp(budget.verified_at)
            if not verified <= instant < expires <= verified + timedelta(hours=1):
                blockers.append("verification_stale_or_expired")
        if instant >= expires:
            blockers.append("budget_expired")
        for confirmed, reason in (
            (budget.free_plan_verified, "free_plan_unverified"),
            (budget.zero_purchased_balance_verified, "zero_purchased_balance_unverified"),
            (budget.auto_reload_off_verified, "auto_reload_not_verified_off"),
        ):
            if confirmed is not True:
                blockers.append(reason)
        if (not budget.account_evidence_reference.strip()
                or not budget.account_evidence_sha256
                or not budget.key_account_binding_verified or not budget.key_sha256
                or not budget.key_binding_evidence_reference.strip()
                or not budget.key_binding_evidence_sha256):
            blockers.append("account_or_key_binding_evidence_missing")
        for name, model in budget.models.items():
            if not model.starter_access_verified or not model.availability_reference.strip():
                blockers.append("starter_access_unverified:" + name)
            if not model.nominal_rates_verified or not model.nominal_rate_reference.strip():
                blockers.append("nominal_rates_unverified:" + name)
        path = Path(budget.run_directory)
        exists = path.exists()
        if exists:
            blockers.append("run_directory_exists")
        parent_exists = path.parent.exists() and path.parent.is_dir()
        if not parent_exists:
            blockers.append("run_parent_unavailable")
        calls, output_tokens = _SCOPE[budget.stage]
        return {
            "ready": not blockers,
            "blockers": blockers,
            "study_sha256": study["sha256"],
            "budget_sha256": envelope["sha256"],
            "stage": budget.stage,
            "case_ids": list(budget.case_ids),
            "max_calls": calls,
            "max_requested_output_tokens": output_tokens,
            "additional_purchase_nusd": 0,
            "expected_additional_cash_nusd": 0,
            "provider_cash_hard_cap_verified": False,
            "input_token_bound_verified": False,
            "reasoning_output_bound_verified": False,
            "approval_requires_explicit_funding_assumption_acceptance": True,
            "funding_assumption": FUNDING_ASSUMPTION,
            "screen_synthetic": budget.screen_synthetic,
            "nominal_usage_is_cash_charge": False,
            "model_calls": 0,
            "account_accessed": False,
            "run_directory_exists": exists,
            "run_parent_exists": parent_exists,
            "live_enabled": False,
            "quality_evaluated": False,
            "m4": "hold",
        }
    except Exception:
        _fail()


def policy_budget(study, envelope, variant):
    """Return an independent per-policy adapter view of the paired budget."""
    try:
        if type(variant) is not str or variant not in _VARIANTS:
            _fail("invalid answer-focus policy variant")
        common = read_answer_focus_budget(study, envelope)
        data = common.model_dump()
        data["run_directory"] = str(Path(common.run_directory) / variant)
        data["max_calls"] //= 2
        data["max_requested_output_tokens"] //= 2
        data["plan_sha256"] = common.plan_sha256[variant]
        data["policy_variant"] = variant
        data["models"] = {name: FreeModelBudget.model_validate(model.model_dump())
                           for name, model in common.models.items()}
        return SimpleNamespace(**data)
    except Exception:
        _fail()
