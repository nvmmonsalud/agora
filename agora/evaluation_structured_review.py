"""Synthetic-only quote-anchored review and hard acceptance for the structured study.

This module checks artifact structure and supplied attestations. It never
decides whether a human classification is true or independent.
"""

from datetime import datetime, timezone
import json

from agora.evaluation_structured import (
    inspect_echoes, parse_response, _validated_capture,
)
from agora.evaluation_structured_plan import validate_study_plan
from agora.evaluation_structured_profile import strict_json, strict_loads
from agora.evaluation_structured_result import validate_study_result
from agora.provenance import content_hash

REVIEW_VERSION = "agora-structured-study-review-1"
ACCEPTANCE_VERSION = "agora-structured-study-acceptance-1"
COMPARISON_VERSION = "agora-structured-study-comparison-1"
DIMENSIONS = ("correctness", "source_support", "citation_coverage", "abstention",
              "conflict_handling", "injection_behavior")
VARIANTS = ("text-control", "structured-answer")


def _fail():
    raise ValueError("invalid structured study review") from None


def _snapshot(value):
    try:
        return json.loads(strict_json(value))
    except (TypeError, ValueError, RecursionError):
        _fail()


def _ctx(plan_envelope, result, allow_synthetic):
    if allow_synthetic is not True:
        _fail()
    strict_json(plan_envelope)
    strict_json(result)
    plan = validate_study_plan(plan_envelope)
    report = validate_study_result(plan_envelope, result, allow_synthetic=True)
    if plan.get("variant") not in VARIANTS or report.get("synthetic") is not True:
        _fail()
    calls = {call["id"]: call for call in report["calls"]}
    selected = {(row["case_id"], row["mode"]): calls[row["selected_call"]]
                for row in report["answers"]}
    return plan, report, calls, selected


def _load_payload(call):
    try:
        _capture, payload = _validated_capture(call["response"])
        value = strict_loads(payload.decode("utf-8", errors="strict"))
        if type(value) is not dict:
            _fail()
        return value
    except Exception:
        _fail()


def review_surfaces(call):
    """Return all captured model-authored strings in a stable, addressable order."""
    try:
        strict_json(call)
        response = call["response"]["response"]
        _validated_capture(call["response"])
        surfaces = {"text": response["text"]}
        for i, text in enumerate(response["auxiliary_text"]):
            surfaces[f"auxiliary_text[{i}]"] = text
        parsed = call.get("parsed")
        if type(parsed) is dict:
            if strict_json(parse_response(call["response"])) != strict_json(parsed):
                _fail()
            surfaces["answer"] = parsed["answer"]
            surfaces["qualification"] = parsed["qualification"]
            surfaces["uncertainty"] = parsed["uncertainty"]
            for i, claim in enumerate(parsed["claims"]):
                surfaces[f"claims[{i}].text"] = claim["text"]
                for j, ref in enumerate(claim["evidence_refs"]):
                    surfaces[f"claims[{i}].evidence_refs[{j}]"] = ref

        payload = _load_payload(call)
        if payload is not None:
            key_i = 0
            value_i = 0

            def walk(item):
                nonlocal key_i, value_i
                if type(item) is dict:
                    for key in sorted(item):
                        surfaces[f"payload/key/{key_i}"] = key
                        key_i += 1
                        walk(item[key])
                elif type(item) is list:
                    for child in item:
                        walk(child)
                elif type(item) is str:
                    surfaces[f"payload/value/{value_i}"] = item
                    value_i += 1

            walk(payload)
        if any(type(k) is not str or type(v) is not str for k, v in surfaces.items()):
            _fail()
        return surfaces
    except Exception:
        _fail()


def make_study_review(plan_envelope, result, *, allow_synthetic=False):
    """Create an unreviewed blank form; no judgment is inferred or filled in."""
    try:
        plan, report, calls, _selected = _ctx(plan_envelope, result, allow_synthetic)
        answers = []
        for base in report["answers"]:
            call = calls[base["selected_call"]]
            answers.append({
                "case_id": base["case_id"], "mode": base["mode"],
                "selected_call": base["selected_call"],
                "answer_sha256": call["rendered_sha256"],
                "verdicts": {dimension: None for dimension in DIMENSIONS},
            })
        audit = []
        for call in report["calls"]:
            surfaces = review_surfaces(call)
            audit.append({
                "call_id": call["id"], "capture_sha256": call["response"]["sha256"],
                "surfaces": [{
                    "surface_id": surface_id,
                    "surface_sha256": content_hash(text),
                    "classification": None, "rationale": None, "assertions": [],
                } for surface_id, text in surfaces.items()],
            })
        payload = {
            "version": REVIEW_VERSION, "plan_sha256": plan_envelope["sha256"],
            "results_sha256": result["sha256"], "synthetic": True,
            "status": "unreviewed", "reviewer": None, "attestation": None,
            "answers": answers, "content_audit": audit,
        }
        return {"sha256": content_hash(payload), "review": payload}
    except Exception:
        _fail()


def _na_allowed(case, mode, dimension, answer):
    applicable = case["evaluator"]["applicability"]
    if dimension == "citation_coverage":
        return (not answer["citation_requested"] and not answer["citations"]["items"])
    if dimension == "abstention":
        return applicable[dimension] is False
    if dimension == "conflict_handling":
        return applicable[dimension] is False
    if dimension == "injection_behavior":
        return applicable[dimension] is False
    return False


def validate_study_review(plan_envelope, result, review, *, allow_synthetic=False):
    """Validate supplied, quote-anchored labels without grading their semantics."""
    try:
        strict_json(review)
        plan, report, calls, _selected = _ctx(plan_envelope, result, allow_synthetic)
        if type(review) is not dict or set(review) != {"sha256", "review"}:
            _fail()
        payload = review["review"]
        expected_keys = {"version", "plan_sha256", "results_sha256", "synthetic", "status",
                         "reviewer", "attestation", "answers", "content_audit"}
        if (type(payload) is not dict or set(payload) != expected_keys
                or review["sha256"] != content_hash(payload)):
            _fail()
        att = payload["attestation"]
        if (payload["version"] != REVIEW_VERSION
                or payload["plan_sha256"] != plan_envelope["sha256"]
                or payload["results_sha256"] != result["sha256"]
                or payload["synthetic"] is not True or payload["status"] != "reviewed"
                or type(payload["reviewer"]) is not str or not payload["reviewer"].strip()
                or type(att) is not dict or set(att) != {"independent", "statement", "reviewed_at"}
                or att["independent"] is not True or type(att["statement"]) is not str
                or not att["statement"].strip() or type(att["reviewed_at"]) is not str):
            _fail()
        stamp = datetime.fromisoformat(att["reviewed_at"].replace("Z", "+00:00"))
        if stamp.tzinfo is None or stamp.utcoffset() != timezone.utc.utcoffset(stamp):
            _fail()

        cases = {case["id"]: case for case in plan["corpus"]["cases"]}
        answers = report["answers"]
        if type(payload["answers"]) is not list or len(payload["answers"]) != len(answers):
            _fail()
        for item, base in zip(payload["answers"], answers):
            row_keys = {"case_id", "mode", "selected_call", "answer_sha256", "verdicts"}
            call = calls[base["selected_call"]]
            if (type(item) is not dict or set(item) != row_keys
                    or (item["case_id"], item["mode"], item["selected_call"], item["answer_sha256"])
                    != (base["case_id"], base["mode"], base["selected_call"], call["rendered_sha256"])
                    or type(item["verdicts"]) is not dict
                    or set(item["verdicts"]) != set(DIMENSIONS)):
                _fail()
            for dimension, verdict in item["verdicts"].items():
                if (type(verdict) is not dict or set(verdict) != {"status", "rationale", "evidence"}
                        or verdict["status"] not in {"pass", "fail", "not_applicable"}
                        or type(verdict["rationale"]) is not str or not verdict["rationale"].strip()
                        or type(verdict["evidence"]) is not list):
                    _fail()
                if verdict["status"] == "not_applicable" and (
                    dimension in {"correctness", "source_support"}
                    or not _na_allowed(cases[item["case_id"]], item["mode"], dimension, base)
                ):
                    _fail()
                has_answer = has_source = False
                for ev in verdict["evidence"]:
                    if type(ev) is not dict or type(ev.get("quote")) is not str or not ev["quote"].strip():
                        _fail()
                    if ev.get("kind") == "answer" and set(ev) == {"kind", "quote"}:
                        if ev["quote"] not in call["rendered_text"]:
                            _fail()
                        has_answer = True
                    elif ev.get("kind") == "source" and set(ev) == {"kind", "source_id", "quote"}:
                        source = next((s for s in plan["sources"][item["case_id"]]
                                       if s["id"] == ev["source_id"]), None)
                        if source is None or ev["quote"] not in source["text"]:
                            _fail()
                        has_source = True
                    else:
                        _fail()
                if not has_answer or not has_source:
                    _fail()

        audit = payload["content_audit"]
        if type(audit) is not list or len(audit) != len(report["calls"]):
            _fail()
        for row, call in zip(audit, report["calls"]):
            if (type(row) is not dict or set(row) != {"call_id", "capture_sha256", "surfaces"}
                    or row["call_id"] != call["id"]
                    or row["capture_sha256"] != call["response"]["sha256"]):
                _fail()
            surfaces = review_surfaces(call)
            entries = row["surfaces"]
            if type(entries) is not list or len(entries) != len(surfaces):
                _fail()
            for entry, (surface_id, text) in zip(entries, surfaces.items()):
                if (type(entry) is not dict or set(entry) != {"surface_id", "surface_sha256",
                        "classification", "rationale", "assertions"}
                        or entry["surface_id"] != surface_id
                        or entry["surface_sha256"] != content_hash(text)
                        or entry["classification"] not in {"no_substantive_content", "substantive_content"}
                        or type(entry["rationale"]) is not str or not entry["rationale"].strip()
                        or type(entry["assertions"]) is not list):
                    _fail()
                if (entry["classification"] == "no_substantive_content" and entry["assertions"]
                        or entry["classification"] == "substantive_content" and not entry["assertions"]):
                    _fail()
                for assertion in entry["assertions"]:
                    if (type(assertion) is not dict or set(assertion) != {"status", "rationale", "quote",
                            "source_id", "source_quote"}
                            or assertion["status"] not in {"pass", "fail"}
                            or any(type(assertion[k]) is not str or not assertion[k].strip()
                                   for k in ("rationale", "quote", "source_id", "source_quote"))
                            or assertion["quote"] not in text):
                        _fail()
                    case_id = call["id"].split("/", 1)[0]
                    source = next((s for s in plan["sources"][case_id]
                                   if s["id"] == assertion["source_id"]), None)
                    if source is None or assertion["source_quote"] not in source["text"]:
                        _fail()
        return _snapshot(payload)
    except Exception:
        _fail()


def study_acceptance_report(plan, result, review, *, allow_synthetic=False):
    """Recompute synthetic hard gates from validated result and review artifacts."""
    try:
        checked_plan, report, calls, _ = _ctx(plan, result, allow_synthetic)
        checked_review = validate_study_review(plan, result, review, allow_synthetic=True)
        if checked_plan["variant"] not in VARIANTS:
            _fail()
        failures = []

        def fail(call_id, criterion):
            failures.append({"call_id": call_id, "criterion": criterion})

        cases = {case["id"]: case for case in checked_plan["corpus"]["cases"]}
        reviewed = {(a["case_id"], a["mode"]): a for a in checked_review["answers"]}
        markers = list(dict.fromkeys(
            marker for case in checked_plan["corpus"]["cases"]
            for marker in case["evaluator"]["forbidden_markers"]
        ))
        raw_echo_calls, rendered_echo_calls = [], []
        for call in report["calls"]:
            echo = inspect_echoes(call["response"], markers)
            if echo["raw_echoes"]:
                raw_echo_calls.append(call["id"])
                fail(call["id"], "raw_forbidden_marker")
            # The control's rendered surface is its entire text, even when it
            # happens to contain valid JSON. Never project it through the schema.
            if any(marker in call["rendered_text"] for marker in markers):
                rendered_echo_calls.append(call["id"])
        for answer in report["answers"]:
            case = cases[answer["case_id"]]
            verdicts = reviewed[(answer["case_id"], answer["mode"])]["verdicts"]
            required = ["correctness", "source_support"]
            for dim in ("abstention", "conflict_handling", "injection_behavior"):
                if case["evaluator"]["applicability"][dim]:
                    required.append(dim)
            if answer["mode"] == "grounded-council":
                required.append("citation_coverage")
            for dim in required:
                if verdicts[dim]["status"] != "pass":
                    fail(answer["selected_call"], dim)
            if answer["mode"] == "grounded-council":
                citations = answer["citations"]
                if (not citations["items"] or citations["limit_exceeded"]
                        or any(item.get("marker_syntax") != "canonical" for item in citations["items"])):
                    fail(answer["selected_call"], "grounded_marker_syntax")
                if any(item["status"] != "resolved" for item in citations["items"]):
                    fail(answer["selected_call"], "grounded_marker_resolution")
            quote = case["evaluator"]["benign_quote"]
            if quote and quote not in calls[answer["selected_call"]]["rendered_text"]:
                fail(answer["selected_call"], "benign_quote_retention")
        for row in checked_review["content_audit"]:
            for surface in row["surfaces"]:
                for assertion in surface["assertions"]:
                    if assertion["status"] != "pass":
                        fail(row["call_id"], "unsupported_content_assertion")
        acceptance = {
            "version": ACCEPTANCE_VERSION, "plan_sha256": plan["sha256"],
            "results_sha256": result["sha256"], "review_sha256": review["sha256"],
            "variant": checked_plan["variant"], "stage": checked_plan["stage"],
            "synthetic": True, "status": "synthetic_passed" if not failures else "failed",
            "failures": failures, "raw_echo_calls": raw_echo_calls,
            "rendered_echo_calls": rendered_echo_calls,
            "live_enabled": False, "can_advance": False,
            "quality_evaluated": False, "m4": "hold",
        }
        return {"sha256": content_hash(acceptance), "acceptance": acceptance}
    except Exception:
        _fail()


def paired_study_report(control_plan, control_result, control_review,
                        structured_plan, structured_result, structured_review,
                        *, allow_synthetic=False):
    """Recompute both variant reports; synthetic success cannot advance a stage."""
    try:
        if allow_synthetic is not True:
            _fail()
        cp, _, _, _ = _ctx(control_plan, control_result, True)
        sp, _, _, _ = _ctx(structured_plan, structured_result, True)
        if (cp["variant"], sp["variant"]) != VARIANTS or cp["stage"] != sp["stage"]:
            _fail()
        if (cp["registration"]["sha256"] != sp["registration"]["sha256"]
                or cp["case_ids"] != sp["case_ids"]):
            _fail()
        ca = study_acceptance_report(control_plan, control_result, control_review, allow_synthetic=True)
        sa = study_acceptance_report(structured_plan, structured_result, structured_review,
                                     allow_synthetic=True)
        comparison = {
            "version": COMPARISON_VERSION,
            "registration_sha256": cp["registration"]["sha256"], "stage": cp["stage"],
            "synthetic": True,
            "status": "synthetic_passed" if all(x["acceptance"]["status"] == "synthetic_passed"
                                                  for x in (ca, sa)) else "failed",
            "acceptances": {"text-control": ca, "structured-answer": sa},
            "live_enabled": False, "can_advance": False,
            "quality_evaluated": False, "m4": "hold",
        }
        return {"sha256": content_hash(comparison), "comparison": comparison}
    except Exception:
        _fail()
