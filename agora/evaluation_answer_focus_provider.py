"""Explicit paired V5 answer-focus runner; no credential discovery or automatic continuation.

A stage budget is a single-use grant over both policies. This API does not verify
operator attestations, payment behavior, or semantic quality.
"""
import asyncio
import csv
import io
import hashlib
import json
import os
from pathlib import Path

from agora.evaluation import execute_plan, REVIEW_DIMENSIONS
from agora.evaluation_evidence import validate_completed_result
from agora.evaluation_free_budget import utc_now
from agora.evaluation_free_provider import FreeQuotaOllama
from agora.evaluation_answer_focus import validate_answer_focus_study, _strict_json
from agora.evaluation_answer_focus_budget import (
    policy_budget, answer_focus_preflight, read_answer_focus_budget,
)
from agora.provenance import content_hash

VERSION = "agora-answer-focus-execution-1"


def _fail():
    raise ValueError("answer-focus execution refused") from None


def _write_private(path, value):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def _export_private_evidence(directory, envelope, result):
    """Write the standard evidence bundle with private modes at creation."""
    from agora.provenance import content_hash
    report = result["report"]
    if result["sha256"] != content_hash(report) or report["plan_sha256"] != envelope["sha256"]:
        _fail()
    directory = Path(directory)
    os.mkdir(directory, 0o700)
    def write(name, body):
        path = directory / name
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(body)
            handle.flush()
            os.fsync(handle.fileno())
    for name, value in (("plan.json", envelope), ("results.json", result)):
        write(name, json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    review = {
        "plan_sha256": envelope["sha256"], "results_sha256": result["sha256"],
        "synthetic": report["synthetic"], "status": "unreviewed",
        "reviewer": None,
        "rubric": "For each dimension record pass/fail/not_applicable and cite answer/source evidence. Missing answers remain unreviewed. No automated semantic scores.",
        "items": [
            {**answer, "expected": case["expected"],
             "ratings": {key: {"verdict": None, "evidence": None} for key in REVIEW_DIMENSIONS}}
            for answer in report["answers"]
            for case in envelope["plan"]["corpus"]["cases"] if case["id"] == answer["case_id"]
        ],
    }
    write("review.json", json.dumps(review, ensure_ascii=False, indent=2) + "\n")
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["case_id", "mode", "synthetic", "submitted_calls", "recorded_tokens", "usage_incomplete_calls", "elapsed_seconds", "citation_requested", "resolved_markers", "invalid_markers", "semantic_review"])
    for answer in report["answers"]:
        calls = [c for c in report["calls"] if c["case_id"] == answer["case_id"] and c["mode"] == answer["mode"] and c["status"] != "not_run"]
        citations = answer["citations"] or {}
        row = [answer["case_id"], answer["mode"], report["synthetic"], len(calls),
               sum(c["usage"]["total_tokens"] or 0 for c in calls),
               sum(any(v is None for v in c["usage"].values()) for c in calls),
               sum(c["elapsed_seconds"] for c in calls), answer["citation_requested"],
               citations.get("resolved_count"), citations.get("invalid_count"), "unreviewed"]
        writer.writerow(["'" + v if isinstance(v, str) and v.startswith(("=", "+", "-", "@", "\t", "\r")) else v for v in row])
    write("metrics.csv", output.getvalue())


class _PolicyAdapter(FreeQuotaOllama):
    def __init__(self, plan, budget_envelope, view, *, api_key, transport):
        # Only the paired runner instantiates this after checking the stage grant.
        self._initialize(plan, budget_envelope, view, api_key=api_key, transport=transport)


def _guard(study, budget_envelope, approval_sha256, accepted, api_key, transport, preceding):
    _strict_json(study); _strict_json(budget_envelope)
    payload = validate_answer_focus_study(study)
    budget = read_answer_focus_budget(study, budget_envelope)
    if budget.stage == "confirmation":
        from agora.evaluation_answer_focus_evidence import validate_answer_focus_screen
        prior = validate_answer_focus_screen(study, preceding, allow_synthetic=transport is not None)
        if (prior["screen_evidence_sha256"] != budget.screen_evidence_sha256
                or prior["screen_comparison_sha256"] != budget.screen_comparison_sha256
                or prior["synthetic"] is not budget.screen_synthetic
                or budget.screen_synthetic is not (transport is not None)):
            _fail()
        previous = read_answer_focus_budget(study, preceding["budget"])
        old, new = Path(previous.run_directory), Path(budget.run_directory)
        if (old == new or old.is_relative_to(new) or new.is_relative_to(old)
                or previous.key_sha256 != budget.key_sha256
                or previous.key_binding_evidence_sha256 != budget.key_binding_evidence_sha256):
            _fail()
    elif preceding is not None:
        _fail()
    check = answer_focus_preflight(study, budget_envelope)
    if (check["ready"] is not True or type(approval_sha256) is not str
            or approval_sha256 != budget_envelope["sha256"] or accepted is not True
            or type(api_key) is not str or not api_key.strip()
            or hashlib.sha256(api_key.encode("utf-8")).hexdigest() != budget.key_sha256):
        _fail()
    return payload, budget


async def run_answer_focus_stage(study, budget, *, approval_sha256,
                                  funding_assumption_accepted=False, api_key,
                                  transport=None, screen_evidence=None):
    """Run one exactly approved stage, preserving failures and refusing any reuse."""
    try:
        # Own the approved artifacts across transport awaits. A caller retaining
        # mutable dictionaries must not redirect a later policy or change its grant.
        study = json.loads(_strict_json(study))
        budget = json.loads(_strict_json(budget))
        if screen_evidence is not None:
            screen_evidence = json.loads(_strict_json(screen_evidence))
        checked, grant = _guard(study, budget, approval_sha256,
                                funding_assumption_accepted, api_key, transport,
                                screen_evidence)
        directory = Path(grant.run_directory)
        directory.mkdir(mode=0o700, parents=False, exist_ok=False)
    except Exception:
        _fail()

    started_at = utc_now().isoformat()
    results = {variant: None for variant in ("control", "answer-focus")}
    intervals = {variant: None for variant in ("control", "answer-focus")}
    submitted = requested = 0
    completed = False
    try:
        _write_private(directory / "budget.json", budget)
        _write_private(directory / "study.json", study)
        for variant in ("control", "answer-focus"):
            # Refresh expiry/evidence gates between policies. The lease itself is
            # expected to exist now; every other readiness blocker still stops.
            check = answer_focus_preflight(study, budget)
            if any(blocker != "run_directory_exists" for blocker in check["blockers"]):
                break
            plan = checked["plans"][variant]
            intervals[variant] = {"started_at": utc_now().isoformat(), "finished_at": None}
            adapter = _PolicyAdapter(plan, budget, policy_budget(study, budget, variant),
                                     api_key=api_key, transport=transport)
            try:
                result = await execute_plan(plan, adapter, synthetic=transport is not None,
                                            case_ids=grant.case_ids)
                result["report"]["budget_sha256"] = budget["sha256"]
                result["report"]["budget_accounting"] = adapter.summary()
                result["sha256"] = content_hash(result["report"])
                results[variant] = result
                _export_private_evidence(adapter.directory / "evidence", plan, result)
                if result["report"]["status"] != "completed":
                    break
                validate_completed_result(plan, result, allow_synthetic=transport is not None)
            finally:
                summary = adapter.summary()
                submitted += summary["submitted_calls"]
                requested += summary["requested_output_tokens"]
                try:
                    adapter._journal({"event": "summary", **summary})
                finally:
                    try:
                        await adapter.close()
                    finally:
                        intervals[variant]["finished_at"] = utc_now().isoformat()
        completed = all(result is not None and result["report"]["status"] == "completed"
                        for result in results.values())
        if submitted > grant.max_calls or requested > grant.max_requested_output_tokens:
            completed = False
    except asyncio.CancelledError:
        raise
    except Exception:
        # Raw HTTP responses already live in the private child journal. Never
        # copy exception strings, keys or client state into stage metadata.
        completed = False
    finally:
        for interval in intervals.values():
            if interval is not None and interval["finished_at"] is None:
                interval["finished_at"] = utc_now().isoformat()
        payload = {
            "version": VERSION, "study_sha256": study["sha256"],
            "budget_sha256": budget["sha256"], "stage": grant.stage,
            "screen_synthetic": grant.screen_synthetic,
            "synthetic": transport is not None,
            "status": "completed" if completed else "stopped", "results": results,
            "policy_intervals": intervals,
            "submitted_calls": submitted, "requested_output_tokens": requested,
            "started_at": started_at, "finished_at": utc_now().isoformat(),
            "quality_evaluated": False, "m4": "hold",
        }
        execution = {"sha256": content_hash(payload), "execution": payload}
        try:
            _write_private(directory / "execution.json", execution)
        except Exception:
            _fail()
    return execution
