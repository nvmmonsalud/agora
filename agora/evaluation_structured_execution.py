"""Durable fake-only executor for the registered structured study."""

import asyncio
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import time
import uuid

from agora.evaluation_structured import capture_response, parse_response
from agora.evaluation_structured_plan import (
    VARIANTS, build_study_request, call_schedule, validate_study_plan,
)
from agora.evaluation_structured_profile import strict_json
from agora.evaluation_structured_result import _raw_payload, assemble_study_result
from agora.evaluation_timing import capture_clock_anchor, capture_clock_boundary
from agora.provenance import content_hash


VERSION = "agora-structured-study-execution-1"
TIMING_VERSION = "agora-structured-study-timing-1"
_MAX_NS = (1 << 63) - 1
_MAX_CALL_NS = 120_000_000_000
_MAX_VARIANT_NS = 2_700_000_000_000
_MAX_RECORDED_TOKENS = 500_000
_USAGE_KEYS = {"prompt_tokens", "completion_tokens", "total_tokens"}
_RETURN_KEYS = {"raw_payload", "text", "auxiliary_text", "finish_reason", "usage"}


class _DurabilityError(RuntimeError):
    """An artifact write/fsync failed, so completion must not be reported."""


def _fail():
    raise ValueError("structured study simulation refused") from None


def _utc_now():
    return datetime.now(timezone.utc)


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False)


def _fsync(fd):
    os.fsync(fd)


def _safe_path(value):
    try:
        value = os.fspath(value)
    except Exception:
        _fail()
    if (type(value) is not str or not value or not os.path.isabs(value)
            or os.path.abspath(value) != value or os.path.realpath(value) != value):
        _fail()
    path = Path(value)
    if path.name in {"", ".", ".."}:
        _fail()
    parent_fd = None
    try:
        flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
        parent_fd = os.open(path.anchor, flags)
        for part in path.parent.parts[1:]:
            next_fd = os.open(part, flags, dir_fd=parent_fd)
            os.close(parent_fd)
            parent_fd = next_fd
        try:
            os.stat(path.name, dir_fd=parent_fd, follow_symlinks=False)
        except FileNotFoundError:
            return path, parent_fd
        _fail()
    except Exception:
        if parent_fd is not None:
            os.close(parent_fd)
        _fail()


def _plan_snapshot(plans):
    try:
        if type(plans) is not dict or set(plans) != set(VARIANTS):
            _fail()
        detached = json.loads(strict_json(plans))
        validated = {variant: validate_study_plan(detached[variant]) for variant in VARIANTS}
        first, second = (validated[variant] for variant in VARIANTS)
        if (first["variant"] != VARIANTS[0] or second["variant"] != VARIANTS[1]
                or first["stage"] != second["stage"]
                or first["registration"]["sha256"] != second["registration"]["sha256"]
                or first["case_ids"] != second["case_ids"]):
            _fail()
        return detached, validated
    except Exception:
        _fail()


def _callback_snapshot(completions):
    try:
        if (type(completions) is not dict or set(completions) != set(VARIANTS)
                or any(type(key) is not str for key in completions)):
            _fail()
        result = {variant: completions[variant] for variant in VARIANTS}
        if any(not callable(callback) for callback in result.values()):
            _fail()
        return result
    except Exception:
        _fail()


def _clock_snapshot(monotonic_ns, utc_now):
    mono = time.monotonic_ns if monotonic_ns is None else monotonic_ns
    utc = _utc_now if utc_now is None else utc_now
    if not callable(mono) or not callable(utc):
        _fail()
    return mono, utc


def _create_private_run(path, parent_fd):
    directory_fd = None
    try:
        os.mkdir(path.name, 0o700, dir_fd=parent_fd)
        directory_fd = os.open(path.name, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
                               | getattr(os, "O_NOFOLLOW", 0), dir_fd=parent_fd)
        os.fchmod(directory_fd, 0o700)
        _fsync(parent_fd)
        fd = os.open("calls.jsonl", os.O_WRONLY | os.O_CREAT | os.O_EXCL
                     | getattr(os, "O_NOFOLLOW", 0), 0o600, dir_fd=directory_fd)
        try:
            os.fchmod(fd, 0o600)
            _fsync(fd)
        finally:
            os.close(fd)
        _fsync(directory_fd)
        return directory_fd
    except Exception:
        if directory_fd is not None:
            os.close(directory_fd)
        _fail()
    finally:
        os.close(parent_fd)


def _write_at(directory_fd, filename, value, *, append=False):
    flags = os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0)
    if append:
        flags |= os.O_APPEND
    else:
        flags |= os.O_CREAT | os.O_EXCL
    fd = None
    try:
        fd = os.open(filename, flags, 0o600, dir_fd=directory_fd)
        if not append:
            os.fchmod(fd, 0o600)
        data = (_canonical(value) + "\n").encode("utf-8")
        view = memoryview(data)
        while view:
            written = os.write(fd, view)
            if written <= 0:
                _fail()
            view = view[written:]
        _fsync(fd)
    except Exception:
        raise _DurabilityError("structured simulation persistence failed") from None
    finally:
        if fd is not None:
            os.close(fd)


def _sample_anchor(monotonic_ns, utc_now, domain):
    try:
        return capture_clock_anchor(clock_domain_id=domain, monotonic_ns=monotonic_ns,
                                    utc_now=utc_now)
    except Exception:
        _fail()


def _sample_boundary(anchor, monotonic_ns, utc_now, high_water):
    try:
        boundary = capture_clock_boundary(anchor, monotonic_ns=monotonic_ns, utc_now=utc_now)
        offset = boundary["offset_ns"]
        if type(offset) is not int or offset < high_water or offset > _MAX_NS:
            _fail()
        return boundary, offset
    except Exception:
        _fail()


def _usage(value):
    if (type(value) is not dict or set(value) != _USAGE_KEYS
            or any(value[key] is not None and
                   (type(value[key]) is not int or value[key] < 0) for key in _USAGE_KEYS)):
        return None
    return {key: value[key] for key in ("prompt_tokens", "completion_tokens", "total_tokens")}


def _usage_complete(value):
    return (type(value) is dict and set(value) == _USAGE_KEYS
            and all(type(value[key]) is int for key in _USAGE_KEYS)
            and value["prompt_tokens"] + value["completion_tokens"] == value["total_tokens"])


def _capture(returned):
    """Capture valid response fields before checking callback metadata."""
    if type(returned) is not dict:
        return None, None, "capture_error"
    values = {}
    error = None
    for key, expected in (("raw_payload", bytes), ("text", str),
                          ("auxiliary_text", list), ("finish_reason", str)):
        try:
            candidate = returned[key]
            if key == "auxiliary_text":
                if type(candidate) is not list or any(type(item) is not str for item in candidate):
                    raise ValueError
                values[key] = list(candidate)
            elif type(candidate) is expected:
                values[key] = bytes(candidate) if expected is bytes else candidate
            else:
                raise ValueError
        except Exception:
            error = "capture_error"
    capture = None
    if len(values) == 4:
        try:
            capture = capture_response(**values)
        except Exception:
            error = "capture_error"
    if set(returned) != _RETURN_KEYS:
        error = error or "capture_error"
    usage = _usage(returned.get("usage"))
    if not _usage_complete(usage):
        error = error or "invalid_usage"
    return capture, usage, error


def _requested_tokens(plan, row):
    return plan["protocol"]["single_output_tokens" if row["mode"] == "single-model"
                            else "council_call_output_tokens"]


def _timing_capture(*, registration_sha256, stage, plan_sha256, anchor, stage_end,
                    intervals, results):
    payload = {
        "version": TIMING_VERSION,
        "registration_sha256": registration_sha256,
        "stage": stage,
        "synthetic": True,
        "variant_order": list(VARIANTS),
        "plan_sha256": dict(plan_sha256),
        "results_sha256": {key: results[key]["sha256"] for key in VARIANTS},
        "anchor": anchor,
        "stage_end": stage_end,
        "variant_intervals": intervals,
    }
    return {"sha256": content_hash(payload), "timing": payload}


def _execution_payload(plans, *, status, stop_reason, results, timing, journal,
                       submitted_calls, requested_output_tokens):
    body = {
        "version": VERSION,
        "registration_sha256": plans[VARIANTS[0]]["plan"]["registration"]["sha256"],
        "stage": plans[VARIANTS[0]]["plan"]["stage"],
        "synthetic": True,
        "simulation_only": True,
        "variant_order": list(VARIANTS),
        "plan_sha256": {variant: plans[variant]["sha256"] for variant in VARIANTS},
        "status": status,
        "stop_reason": stop_reason,
        "results": results,
        "timing": timing,
        "journal_sha256": content_hash(journal),
        "submitted_calls": submitted_calls,
        "requested_output_tokens": requested_output_tokens,
        "live_enabled": False,
        "can_advance": False,
        "quality_evaluated": False,
        "m4": "hold",
    }
    return {"sha256": content_hash(body), "execution": body}


async def run_structured_study(plans, run_directory, *, completions,
                               monotonic_ns=None, utc_now=None):
    """Run both registered plans serially through trusted fake callbacks only.

    Callback code is trusted and is not sandboxed. This function adds no provider,
    credential, endpoint, funding, admission, or retry path.
    """
    plan_snapshot, plan_bodies = _plan_snapshot(plans)
    callbacks = _callback_snapshot(completions)
    path, parent_fd = _safe_path(run_directory)
    try:
        mono, utc = _clock_snapshot(monotonic_ns, utc_now)
        domain = f"structured-simulation-{uuid.uuid4()}"
        anchor = _sample_anchor(mono, utc, domain)
    except Exception:
        os.close(parent_fd)
        raise
    directory_fd = _create_private_run(path, parent_fd)
    journal = []
    results = {variant: None for variant in VARIANTS}
    intervals = {}
    status, stop_reason, cancellation = "completed", None, None
    submitted_calls = requested_output_tokens = 0
    high_water = 0
    try:
        _write_at(directory_fd, "plans.json", plan_snapshot)
        _fsync(directory_fd)
        for variant in VARIANTS:
            recorded_tokens = 0
            plan_envelope = plan_snapshot[variant]
            plan = plan_bodies[variant]
            try:
                start, high_water = _sample_boundary(anchor, mono, utc, high_water)
            except Exception:
                status, stop_reason = "stopped", "timing_error"
                break
            variant_start = start["offset_ns"]
            calls = []
            peers_by_round = {}
            for row in call_schedule(plan_envelope):
                try:
                    before, high_water = _sample_boundary(anchor, mono, utc, high_water)
                    if before["offset_ns"] - variant_start >= _MAX_VARIANT_NS:
                        status, stop_reason = "stopped", "variant_timeout"
                        break
                    peers = peers_by_round.get((row["case_id"], row["mode"], row["round"] - 1), [])
                    request = build_study_request(plan_envelope, row["id"], peers)
                    request_hash = content_hash(request)
                    sequence = submitted_calls + 1
                    submission = {"event": "submission", "variant": variant,
                                  "sequence": sequence, "call_id": row["id"],
                                  "request": request, "request_sha256": request_hash,
                                  "at": before}
                    _write_at(directory_fd, "calls.jsonl", submission, append=True)
                    journal.append(submission)
                    submitted_calls += 1
                    requested_output_tokens += _requested_tokens(plan, row)
                    try:
                        call_started, high_water = _sample_boundary(anchor, mono, utc, high_water)
                    except Exception:
                        outcome = {"event": "outcome", "variant": variant,
                                   "sequence": sequence, "call_id": row["id"],
                                   "request_sha256": request_hash, "response": None,
                                   "usage": None, "started_at": None, "at": None,
                                   "elapsed_ns": None, "error_kind": "timing_error"}
                        _write_at(directory_fd, "calls.jsonl", outcome, append=True)
                        journal.append(outcome)
                        status, stop_reason = "stopped", "timing_error"
                        break
                    remaining = _MAX_VARIANT_NS - (call_started["offset_ns"] - variant_start)
                    if remaining <= 0:
                        outcome = {"event": "outcome", "variant": variant,
                                   "sequence": sequence, "call_id": row["id"],
                                   "request_sha256": request_hash, "response": None,
                                   "usage": None, "started_at": call_started, "at": None,
                                   "elapsed_ns": None, "error_kind": "variant_timeout"}
                        _write_at(directory_fd, "calls.jsonl", outcome, append=True)
                        journal.append(outcome)
                        status, stop_reason = "stopped", "variant_timeout"
                        break
                    request_copy = json.loads(strict_json(request))
                    captured = None
                    usage = None
                    error_kind = None
                    try:
                        async with asyncio.timeout(min(_MAX_CALL_NS, remaining) / 1_000_000_000):
                            returned = await callbacks[variant](request_copy)
                    except asyncio.CancelledError as exc:
                        cancellation = exc
                        error_kind = "cancelled"
                    except TimeoutError:
                        error_kind = "timeout"
                    except Exception:
                        error_kind = "callback_error"
                    else:
                        captured, usage, capture_error = _capture(returned)
                        error_kind = capture_error
                    try:
                        ended, high_water = _sample_boundary(anchor, mono, utc, high_water)
                        elapsed_ns = ended["offset_ns"] - call_started["offset_ns"]
                        if elapsed_ns <= 0:
                            error_kind = error_kind or "timing_error"
                        elif elapsed_ns > _MAX_CALL_NS:
                            error_kind = error_kind or "timeout"
                    except Exception:
                        ended, elapsed_ns = None, None
                        error_kind = error_kind or "timing_error"
                    if _usage_complete(usage):
                        recorded_tokens += usage["total_tokens"]
                        if usage["completion_tokens"] > _requested_tokens(plan, row):
                            error_kind = error_kind or "recorded_token_stop"
                        if recorded_tokens >= _MAX_RECORDED_TOKENS:
                            error_kind = error_kind or "recorded_token_stop"
                    outcome = {"event": "outcome", "variant": variant,
                               "sequence": sequence, "call_id": row["id"],
                               "request_sha256": request_hash, "response": captured,
                               "usage": usage, "started_at": call_started, "at": ended,
                               "elapsed_ns": elapsed_ns, "error_kind": error_kind}
                    _write_at(directory_fd, "calls.jsonl", outcome, append=True)
                    journal.append(outcome)
                    if error_kind is not None:
                        status, stop_reason = "stopped", error_kind
                        break
                    try:
                        limits = plan["reference_study"]["study"]["plans"]["answer-focus"]["plan"]["limits"]
                        _raw_payload(captured, limits["max_response_bytes"])
                        if variant == "structured-answer":
                            parse_response(captured)
                    except Exception:
                        status, stop_reason = "stopped", "format_error"
                        break
                    call_record = {"id": row["id"], "request": request,
                                   "response": captured, "usage": usage,
                                   "elapsed_ns": elapsed_ns}
                    calls.append(call_record)
                    peers_by_round.setdefault((row["case_id"], row["mode"], row["round"]), []).append(
                        {"member_id": row["member_id"],
                         "text": captured["response"]["text"]})
                    if cancellation is not None:
                        status, stop_reason = "stopped", "cancelled"
                        break
                except _DurabilityError:
                    raise
                except Exception:
                    status, stop_reason = "stopped", "timing_error"
                    break
            if status != "completed":
                break
            try:
                result = assemble_study_result(plan_envelope, calls)
            except Exception:
                status, stop_reason = "stopped", "result_error"
                break
            results[variant] = result
            try:
                end, high_water = _sample_boundary(anchor, mono, utc, high_water)
                duration = end["offset_ns"] - variant_start
                if duration <= 0 or duration > _MAX_VARIANT_NS:
                    raise RuntimeError
                if result["report"]["elapsed_ns"] > duration:
                    raise RuntimeError
                intervals[variant] = {"start": start, "end": end}
            except Exception:
                status, stop_reason = "stopped", "timing_error"
                break
        timing = None
        if status == "completed":
            try:
                stage_end, high_water = _sample_boundary(anchor, mono, utc, high_water)
                if stage_end["offset_ns"] <= 0:
                    raise ValueError
                for variant in VARIANTS:
                    if (intervals[variant]["end"]["offset_ns"] <= intervals[variant]["start"]["offset_ns"]
                            or results[variant]["report"]["elapsed_ns"] >
                            intervals[variant]["end"]["offset_ns"] - intervals[variant]["start"]["offset_ns"]):
                        raise ValueError
                if intervals[VARIANTS[0]]["end"]["offset_ns"] > intervals[VARIANTS[1]]["start"]["offset_ns"]:
                    raise ValueError
                timing = _timing_capture(
                    registration_sha256=plan_bodies[VARIANTS[0]]["registration"]["sha256"],
                    stage=plan_bodies[VARIANTS[0]]["stage"],
                    plan_sha256={variant: plan_snapshot[variant]["sha256"] for variant in VARIANTS},
                    anchor=anchor, stage_end=stage_end, intervals=intervals, results=results,
                )
            except Exception:
                status, stop_reason = "stopped", "timing_error"
                timing = None
        envelope = _execution_payload(
            plan_snapshot, status=status, stop_reason=stop_reason, results=results,
            timing=timing, journal=journal, submitted_calls=submitted_calls,
            requested_output_tokens=requested_output_tokens,
        )
        _write_at(directory_fd, "execution.json", envelope)
        _fsync(directory_fd)
        if cancellation is not None:
            raise cancellation
        return envelope
    finally:
        os.close(directory_fd)
