"""Synthetic, journaled runner for the frozen V5 timing integration slice."""

import asyncio
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import time
import uuid

from agora.evaluation import Completion, execute_plan
from agora.evaluation_evidence import validate_completed_result
from agora.evaluation_answer_focus import validate_answer_focus_study, _strict_json
from agora.evaluation_answer_focus_profile import validate_registered_corpus
from agora.evaluation_timing import (
    _result_bindings,
    capture_clock_anchor,
    capture_clock_boundary,
    make_timing_capture,
)
from agora.provenance import content_hash


VERSION = "agora-timed-evaluation-execution-1"
POLICY_ORDER = ("control", "answer-focus")


def _fail():
    raise ValueError("timed evaluation simulation refused") from None


def _utc_now():
    return datetime.now(timezone.utc)


def _fsync_directory(path):
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _write_private(path, value):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                separators=(",", ":"), allow_nan=False) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def _append_event(path, event):
    fd = os.open(path, os.O_WRONLY | os.O_APPEND)
    with os.fdopen(fd, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(event, ensure_ascii=False, sort_keys=True,
                                separators=(",", ":"), allow_nan=False) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def _read_journal(path):
    if not path.exists():
        return []
    events = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            events.append(json.loads(line))
    return events


def _request_digest(request):
    return content_hash(request)


async def run_timed_simulation(study, run_directory, *, completions,
                               stage="screen", monotonic_ns=None, utc_now=None):
    """Run registered control then answer-focus callbacks with durable local records.

    Callback implementations are trusted application code. This helper only
    records their requests and returned completions; it does not sandbox them.
    """
    if monotonic_ns is None:
        monotonic_ns = time.monotonic_ns
    if utc_now is None:
        utc_now = _utc_now
    try:
        if not callable(monotonic_ns) or not callable(utc_now):
            _fail()
        study_snapshot = json.loads(_strict_json(study))
        if (type(completions) is not dict
                or any(type(key) is not str for key in completions)):
            _fail()
        callbacks_snapshot = completions.copy()
        if set(callbacks_snapshot) != set(POLICY_ORDER) or any(
                not callable(callbacks_snapshot[key]) for key in POLICY_ORDER):
            _fail()
        path_text = os.fspath(run_directory)
        if type(path_text) is not str or not os.path.isabs(path_text):
            _fail()
        absolute_path = os.path.abspath(path_text)
        if path_text != absolute_path or os.path.realpath(path_text) != path_text:
            _fail()
        directory = Path(absolute_path)
        if directory.exists() or not directory.parent.is_dir():
            _fail()
        study_payload = validate_answer_focus_study(study_snapshot)
        registered = validate_registered_corpus(
            study_payload["plans"]["control"]["plan"]["corpus"]
        )
        if (type(stage) is not str or stage not in ("screen", "confirmation")
                or study_payload["plans"]["control"]["plan"]["version"] != "agora-evaluation-5"
                or study_payload["plans"]["answer-focus"]["plan"]["version"] != "agora-evaluation-5"):
            _fail()
        case_ids = list(registered["stages"][stage])
        if len(case_ids) != 6:
            _fail()
        plans = {policy: json.loads(_strict_json(study_payload["plans"][policy]))
                 for policy in POLICY_ORDER}
        if (plans["control"]["plan"]["policy_variant"] != "control"
                or plans["answer-focus"]["plan"]["policy_variant"] != "answer-focus"):
            _fail()
        os.mkdir(directory, 0o700)
        _fsync_directory(directory.parent)
        study_file = directory / "study.json"
        journal_file = directory / "calls.jsonl"
        execution_file = directory / "execution.json"
        _write_private(study_file, study_snapshot)
        fd = os.open(journal_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        os.close(fd)
        _fsync_directory(directory)
    except Exception:
        _fail()

    results = {policy: None for policy in POLICY_ORDER}
    intervals = {}
    submitted_calls = 0
    requested_output_tokens = 0
    status = "stopped"
    stop_reason = "timing_error"
    anchor = None
    timing = None
    sequence = 0
    cancelled = None
    timing_failed = False
    last_offset = 0

    def boundary():
        nonlocal last_offset
        sample = capture_clock_boundary(anchor, monotonic_ns=monotonic_ns, utc_now=utc_now)
        if sample["offset_ns"] < last_offset:
            raise ValueError("clock regression") from None
        last_offset = sample["offset_ns"]
        return sample

    def add_event(event):
        _append_event(journal_file, event)

    try:
        anchor = capture_clock_anchor(
            clock_domain_id=uuid.uuid4().hex,
            monotonic_ns=monotonic_ns,
            utc_now=utc_now,
        )
        boundary()  # contemporaneous stage start sample; anchor remains the zero point
        for policy in POLICY_ORDER:
            intervals[policy] = {"start": boundary(), "end": None}

            async def journaled_complete(request, *, selected_policy=policy):
                nonlocal sequence, submitted_calls, requested_output_tokens, timing_failed
                sequence += 1
                request_sha256 = _request_digest(request)
                try:
                    submitted_at = boundary()
                except Exception:
                    timing_failed = True
                    raise _TimingFailure() from None
                add_event({"event": "submission", "policy": selected_policy,
                           "sequence": sequence, "request_sha256": request_sha256,
                           "at": submitted_at})
                submitted_calls += 1
                requested_output_tokens += request["max_tokens"]
                try:
                    completion = await callbacks_snapshot[selected_policy](
                        json.loads(_strict_json(request))
                    )
                except asyncio.CancelledError:
                    try:
                        at = boundary()
                    except Exception:
                        at = None
                    add_event({"event": "outcome", "policy": selected_policy,
                               "sequence": sequence, "request_sha256": request_sha256,
                               "response_sha256": None, "text": None,
                               "error_kind": "cancelled", "at": at})
                    raise
                except Exception:
                    error_kind = "adapter_error"
                    try:
                        at = boundary()
                    except Exception:
                        at = None
                        timing_failed = True
                        error_kind = "timing_error"
                    add_event({"event": "outcome", "policy": selected_policy,
                               "sequence": sequence, "request_sha256": request_sha256,
                               "response_sha256": None, "text": None,
                               "error_kind": error_kind, "at": at})
                    raise
                text = completion.text if isinstance(completion, Completion) and type(completion.text) is str else None
                try:
                    at = boundary()
                except Exception:
                    at = None
                    add_event({"event": "outcome", "policy": selected_policy,
                               "sequence": sequence, "request_sha256": request_sha256,
                               "response_sha256": content_hash(text)
                               if text is not None else None,
                               "text": text, "error_kind": "timing_error", "at": None})
                    timing_failed = True
                    raise _TimingFailure() from None
                add_event({"event": "outcome", "policy": selected_policy,
                           "sequence": sequence, "request_sha256": request_sha256,
                           "response_sha256": content_hash(text)
                           if text is not None else None,
                           "text": text, "error_kind": None, "at": at})
                return completion

            try:
                result = await execute_plan(plans[policy], journaled_complete,
                                            synthetic=True, case_ids=case_ids)
            except asyncio.CancelledError as exc:
                cancelled = exc
                stop_reason = "cancelled"
                break
            except _TimingFailure:
                stop_reason = "timing_error"
                break
            except Exception:
                stop_reason = "adapter_error"
                break
            results[policy] = result
            if timing_failed:
                stop_reason = "timing_error"
                break
            if result["report"]["status"] == "completed":
                validate_completed_result(plans[policy], result, allow_synthetic=True)
            try:
                intervals[policy]["end"] = boundary()
            except Exception:
                stop_reason = "timing_error"
                break
            if result["report"]["status"] != "completed":
                stop_reason = result["report"]["stop_reason"] or "stopped"
                break
            try:
                start_offset = intervals[policy]["start"]["offset_ns"]
                end_offset = intervals[policy]["end"]["offset_ns"]
                elapsed_ns = _result_bindings(
                    {policy: result}, [policy], True
                )[1][policy]
                if end_offset <= start_offset or elapsed_ns > end_offset - start_offset:
                    stop_reason = "timing_error"
                    break
            except Exception:
                stop_reason = "timing_error"
                break
        if len([r for r in results.values() if r is not None]) == 2 and all(
                r["report"]["status"] == "completed" for r in results.values()):
            stage_end = boundary()
            # Ensure control timing exists and stage starts at the anchor offset.
            timing = make_timing_capture(
                study_sha256=study_snapshot["sha256"], stage=stage, synthetic=True,
                policy_order=list(POLICY_ORDER), anchor=anchor, stage_end=stage_end,
                policy_intervals=intervals, results=results,
            )
            status, stop_reason = "completed", None
    except asyncio.CancelledError as exc:
        cancelled = exc
        stop_reason = "cancelled"
    except Exception:
        stop_reason = "timing_error"
    finally:
        journal = _read_journal(journal_file)
        payload = {
            "version": VERSION, "study_sha256": study_snapshot["sha256"],
            "stage": stage, "synthetic": True, "simulation_only": True,
            "status": status, "stop_reason": stop_reason,
            "policy_order": list(POLICY_ORDER), "results": results,
            "timing": timing, "journal_sha256": content_hash(journal),
            "submitted_calls": submitted_calls,
            "requested_output_tokens": requested_output_tokens,
            "live_enabled": False, "quality_evaluated": False, "m4": "hold",
        }
        execution = {"sha256": content_hash(payload), "execution": payload}
        _write_private(execution_file, execution)
        _fsync_directory(directory)
    if cancelled is not None:
        raise cancelled
    return execution


class _TimingFailure(Exception):
    """Internal signal to stop dispatch after a clock sampling failure."""
