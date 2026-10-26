"""Validate conditional Free-quota artifacts, never infer a verified cash bill."""

import json

from agora.evaluation import VERSION_V3, validate_plan
from agora.evaluation_evidence import validate_completed_result
from agora.evaluation_free_budget import _timestamp, free_preflight, read_free_budget
from agora.provenance import content_hash


def _fail():
    raise ValueError("invalid free evaluation evidence")


def _integer(value):
    return type(value) is int and value >= 0


def _validate_free_provider_evidence(
    envelope, budget_envelope, result, journal, *, allow_synthetic=False,
    budget_reader=read_free_budget, preflight_check=free_preflight,
):
    """Shared journal validator; callbacks adapt the budget contract only."""
    try:
        report = validate_completed_result(envelope, result, allow_synthetic=allow_synthetic)
        plan = validate_plan(envelope)
        budget = budget_reader(envelope, budget_envelope)
        if (report["case_ids"] != budget.case_ids
                or report.get("budget_sha256") != budget_envelope["sha256"]
                or not isinstance(journal, list)
                or len(journal) != 2 * len(report["calls"]) + 2):
            _fail()
        opening = journal[0]
        if (not isinstance(opening, dict) or set(opening) != {
                "event", "version", "budget_kind", "transport_kind", "synthetic",
                "started_at", "plan_sha256", "budget_sha256", "key_sha256",
                "funding_assumption_accepted"}
                or opening["event"] != "budget"
                or opening["version"] != "agora-free-quota-provider-1"
                or opening["budget_kind"] != "free-starter-quota"
                or opening["plan_sha256"] != envelope["sha256"]
                or opening["budget_sha256"] != budget_envelope["sha256"]
                or opening["key_sha256"] != budget.key_sha256
                or opening["funding_assumption_accepted"] is not True
                or type(opening["synthetic"]) is not bool
                or opening["synthetic"] is not report["synthetic"]
                or opening["transport_kind"] not in {"direct-http", "custom"}
                or (opening["transport_kind"] == "custom") is not report["synthetic"]):
            _fail()
        started = _timestamp(opening["started_at"])
        expiry = _timestamp(budget.expires_at)
        preflight = preflight_check(envelope, budget_envelope, now=started)
        if any(reason != "run_directory_exists" for reason in preflight["blockers"]):
            _fail()
        previous = started
        nominal = requested = 0
        entry_fields = {"number", "planned_request_sha256", "wire_request", "wire_request_sha256",
                        "submitted_at", "status", "response", "nominal_usage_nusd"}
        for index, call in enumerate(report["calls"], 1):
            submission, outcome = journal[index * 2 - 1:index * 2 + 1]
            if (not isinstance(submission, dict) or not isinstance(outcome, dict)
                    or set(submission) != entry_fields | {"event"}
                    or set(outcome) != entry_fields | {"event"}
                    or submission["event"] != "submission" or outcome["event"] != "outcome"
                    or type(submission["number"]) is not int or submission["number"] != index
                    or submission["status"] != "submitted" or submission["response"] is not None
                    or submission["nominal_usage_nusd"] is not None
                    or outcome["status"] != "completed"):
                _fail()
            shared = entry_fields - {"status", "response", "nominal_usage_nusd"}
            if content_hash({key: submission[key] for key in shared}) != content_hash({key: outcome[key] for key in shared}):
                _fail()
            config = budget.models[call["request"]["model"]]
            wire = {**call["request"], "model": config.wire_model}
            at = _timestamp(submission["submitted_at"])
            if (not started <= previous <= at < expiry
                    or submission["planned_request_sha256"] != call["request_sha256"]
                    or content_hash(submission["wire_request"]) != content_hash(wire)
                    or submission["wire_request_sha256"] != content_hash(wire)
                    or len(json.dumps(wire, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
                    > plan["limits"]["max_request_bytes"]):
                _fail()
            previous = at
            response = outcome["response"]
            if not isinstance(response, dict) or response.get("model") != config.wire_model:
                _fail()
            usage = response.get("usage")
            counts = [usage.get(key) for key in ("prompt_tokens", "completion_tokens", "total_tokens")] if isinstance(usage, dict) else []
            choices = response.get("choices")
            if (len(counts) != 3 or any(not _integer(count) for count in counts)
                    or counts[0] + counts[1] != counts[2]
                    or counts[1] > wire["max_tokens"]
                    or counts != [call["usage"][key] for key in ("prompt_tokens", "completion_tokens", "total_tokens")]
                    or not isinstance(choices, list) or len(choices) != 1
                    or not isinstance(choices[0], dict) or not isinstance(choices[0].get("message"), dict)
                    or choices[0]["message"].get("content") != call["text"]
                    or choices[0]["message"].get("tool_calls")):
                _fail()
            if (plan["protocol"].get("finish_policy") == "require-stop"
                    and choices[0].get("finish_reason") != "stop"):
                _fail()
            cost = counts[0] * config.nominal_input_nusd_per_token + counts[1] * config.nominal_output_nusd_per_token
            if not _integer(outcome["nominal_usage_nusd"]) or outcome["nominal_usage_nusd"] != cost:
                _fail()
            nominal += cost
            requested += wire["max_tokens"]
            if index > budget.max_calls or requested > budget.max_requested_output_tokens:
                _fail()
        summary = journal[-1]
        summary_fields = {"version", "budget_kind", "submitted_calls", "requested_output_tokens",
                          "known_nominal_usage_nusd", "uncertain_calls", "stopped", "stop_reason",
                          "expected_additional_cash_nusd", "cash_charges_verified", "funding_assurance",
                          "usage_assurance"}
        if (not isinstance(summary, dict) or set(summary) != summary_fields | {"event"}
                or summary["event"] != "summary"
                or summary["version"] != "agora-free-quota-accounting-1"
                or summary["budget_kind"] != "free-starter-quota"
                or any(not _integer(summary[key]) for key in (
                    "submitted_calls", "requested_output_tokens", "known_nominal_usage_nusd",
                    "uncertain_calls", "expected_additional_cash_nusd"))
                or summary["submitted_calls"] != len(report["calls"])
                or summary["requested_output_tokens"] != requested
                or summary["known_nominal_usage_nusd"] != nominal
                or summary["uncertain_calls"] != 0 or summary["stopped"] is not False
                or summary["stop_reason"] is not None or summary["expected_additional_cash_nusd"] != 0
                or summary["cash_charges_verified"] is not False
                or any(not isinstance(summary[key], str) or not summary[key].strip()
                       for key in ("funding_assurance", "usage_assurance"))
                or content_hash(report.get("budget_accounting"))
                != content_hash({key: summary[key] for key in summary_fields})):
            _fail()
        return {
            "funding_kind": "free-starter-quota", "plan_sha256": envelope["sha256"],
            "budget_sha256": budget_envelope["sha256"], "results_sha256": result["sha256"],
            "case_ids": list(report["case_ids"]), "synthetic": report["synthetic"],
            "transport_kind": opening["transport_kind"], "submitted_calls": len(report["calls"]),
            "recorded_tokens": report["recorded_tokens"], "known_nominal_usage_nusd": nominal,
            "expected_additional_cash_nusd": 0, "cash_charges_verified": False,
            "assurance_limits": [
                "Hashes and declarations establish content coherence, not authenticity or actual provider execution.",
                "Free funding is a conditional prepaid interpretation; provider fallback/overdraft behavior and cash charges are not verified.",
                "Nominal usage values reported tokens; pre-submit input and hidden reasoning bounds are not verified.",
                "Quote anchors and mechanical citations do not establish semantic truth.",
            ],
        }
    except Exception:
        _fail()


def validate_free_provider_evidence(envelope, budget_envelope, result, journal, *, allow_synthetic=False):
    """Check supplied content coherence, not execution authenticity or funding truth."""
    return _validate_free_provider_evidence(
        envelope, budget_envelope, result, journal, allow_synthetic=allow_synthetic,
        budget_reader=read_free_budget, preflight_check=free_preflight,
    )


def validate_free_canary(envelope, remaining_budget_envelope, evidence, *, allow_synthetic=False):
    """Require the actual prior canary and quote-anchored independent review."""
    try:
        from agora.evaluation_review import validate_review

        remaining = read_free_budget(envelope, remaining_budget_envelope)
        if (remaining.stage != "remaining" or not isinstance(evidence, dict)
                or set(evidence) != {"budget", "result", "journal", "review"}):
            _fail()
        canary = read_free_budget(envelope, evidence["budget"])
        if canary.stage != "canary" or canary.run_directory == remaining.run_directory:
            _fail()
        summary = validate_free_provider_evidence(
            envelope, evidence["budget"], evidence["result"], evidence["journal"],
            allow_synthetic=allow_synthetic,
        )
        validate_review(envelope, evidence["result"], evidence["review"], allow_synthetic=allow_synthetic)
        if (remaining.canary_review_verified is not True
                or remaining.canary_budget_sha256 != evidence["budget"]["sha256"]
                or remaining.canary_results_sha256 != evidence["result"]["sha256"]
                or remaining.canary_review_sha256 != evidence["review"]["sha256"]
                or not remaining.canary_review_reference.strip()):
            _fail()
        if validate_plan(envelope)["version"] == VERSION_V3:
            from agora.evaluation_validation import validate_study_acceptance

            summary["registered_study_acceptance"] = validate_study_acceptance(
                envelope, evidence["result"], evidence["review"],
                allow_synthetic=allow_synthetic,
            )
        return summary
    except Exception:
        _fail()
