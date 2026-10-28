"""Durable fake-only execution for the Energy M&A offline study."""

import asyncio
import base64
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import stat
import time
import uuid

from agora.evaluation_energy_ma_plan import build_request, call_schedule, validate_plan
from agora.evaluation_energy_ma_result import _payload as validate_capture_payload
from agora.evaluation_energy_ma_result import assemble_result
from agora.evaluation_structured import capture_response
from agora.evaluation_structured_profile import strict_json
from agora.provenance import content_hash


EXECUTION_VERSION = "agora-energy-ma-execution-1"
TIMING_VERSION = "agora-energy-ma-timing-1"
MAX_NS = (1 << 63) - 1
MAX_CALL_NS = 120_000_000_000
MAX_STAGE_NS = 5_400_000_000_000
MAX_TOKENS = 500_000
USAGE_KEYS = ("prompt_tokens", "completion_tokens", "total_tokens")
RETURN_KEYS = {"raw_payload", "text", "auxiliary_text", "finish_reason", "usage"}


class _Stopped(Exception):
    pass


def _fail():
    raise ValueError("Energy M&A simulation stopped; inspect its private journal") from None


def _canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def _fsync(fd):
    os.fsync(fd)


def _timestamp(value):
    if isinstance(value, datetime):
        if value.tzinfo is None or value.utcoffset() != timezone.utc.utcoffset(value):
            raise ValueError
        value = value.isoformat()
    if type(value) is not str or not value or len(value) > 64:
        raise ValueError
    parsed = datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        raise ValueError
    return value


def _sample(mono, utc, domain, origin, previous):
    current = mono()
    if type(current) is not int or current < origin or current > MAX_NS:
        raise ValueError
    offset = current - origin
    if offset < previous or offset > MAX_NS:
        raise ValueError
    return {"clock_domain_id": domain, "offset_ns": offset, "observed_at_utc": _timestamp(utc())}


def _safe_path(value):
    try:
        raw = os.fspath(value)
        if type(raw) is not str or not raw or not os.path.isabs(raw) or os.path.abspath(raw) != raw:
            raise ValueError
        path = Path(raw)
        if path.name in {"", ".", ".."} or os.path.realpath(raw) != raw:
            raise ValueError
        flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(path.anchor, flags)
        try:
            for part in path.parent.parts[1:]:
                nxt = os.open(part, flags, dir_fd=fd)
                os.close(fd)
                fd = nxt
            try:
                os.stat(path.name, dir_fd=fd, follow_symlinks=False)
            except FileNotFoundError:
                return path, fd
            raise ValueError
        except Exception:
            os.close(fd)
            raise
    except Exception:
        raise ValueError("invalid Energy M&A run path") from None


def _create_directory(path, parent_fd):
    directory_fd = None
    try:
        os.mkdir(path.name, 0o700, dir_fd=parent_fd)
        directory_fd = os.open(path.name, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
                               | getattr(os, "O_NOFOLLOW", 0), dir_fd=parent_fd)
        if not stat.S_ISDIR(os.fstat(directory_fd).st_mode):
            raise OSError
        os.fchmod(directory_fd, 0o700)
        _fsync(parent_fd)
        for name in ("plan.json", "calls.jsonl", "execution.json"):
            flags = (os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
                     | getattr(os, "O_NONBLOCK", 0))
            fd = None
            try:
                fd = os.open(name, flags, 0o600, dir_fd=directory_fd)
                if not stat.S_ISREG(os.fstat(fd).st_mode):
                    raise OSError
                os.fchmod(fd, 0o600)
                _fsync(fd)
            finally:
                if fd is not None:
                    os.close(fd)
        _fsync(directory_fd)
        return directory_fd
    except Exception:
        if directory_fd is not None:
            os.close(directory_fd)
        raise OSError("private run directory creation failed") from None
    finally:
        os.close(parent_fd)


def _write(directory_fd, name, value, *, append=False):
    flags = os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    flags |= os.O_APPEND if append else 0
    fd = None
    try:
        fd = os.open(name, flags, dir_fd=directory_fd)
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or (not append and st.st_size != 0):
            raise OSError
        raw = (_canonical(value) + "\n").encode("utf-8")
        view = memoryview(raw)
        while view:
            count = os.write(fd, view)
            if count <= 0:
                raise OSError
            view = view[count:]
        _fsync(fd)
    except Exception:
        raise OSError("private run persistence failed") from None
    finally:
        if fd is not None:
            os.close(fd)


def _raw_returned(value):
    if type(value) is not dict:
        return None
    result = {}
    raw = value.get("raw_payload")
    if type(raw) is bytes:
        result["raw_payload_base64"] = base64.b64encode(raw).decode("ascii")
    invalid = []
    for key in ("text", "finish_reason"):
        if type(value.get(key)) is str:
            try:
                value[key].encode("utf-8", errors="strict")
                result[key] = value[key]
            except UnicodeEncodeError:
                invalid.append(key)
        elif key in value:
            invalid.append(key)
    auxiliary = value.get("auxiliary_text")
    if type(auxiliary) is list:
        valid_aux = []
        for index, item in enumerate(auxiliary):
            if type(item) is not str:
                invalid.append(f"auxiliary_text[{index}]")
                continue
            try:
                item.encode("utf-8", errors="strict")
                valid_aux.append(item)
            except UnicodeEncodeError:
                invalid.append(f"auxiliary_text[{index}]")
        result["auxiliary_text"] = valid_aux
    elif "auxiliary_text" in value:
        invalid.append("auxiliary_text")
    usage = value.get("usage")
    if type(usage) is dict:
        result["usage"] = {key: usage.get(key) if type(usage.get(key)) is int and usage.get(key) >= 0 else None
                           for key in USAGE_KEYS}
    if invalid:
        result["invalid_fields"] = invalid
    return result


def _known_usage(value):
    if type(value) is not dict or set(value) != set(USAGE_KEYS):
        return None
    if any(type(value[key]) is not int or value[key] < 0 for key in USAGE_KEYS):
        return None
    if value["prompt_tokens"] + value["completion_tokens"] != value["total_tokens"]:
        return None
    return {key: value[key] for key in USAGE_KEYS}


def _capture(value):
    if type(value) is not dict:
        return None, None, "capture_error"
    usage = _known_usage(value.get("usage"))
    try:
        if set(value) != RETURN_KEYS:
            raise ValueError
        if (type(value["raw_payload"]) is not bytes or type(value["text"]) is not str
                or type(value["auxiliary_text"]) is not list
                or any(type(item) is not str for item in value["auxiliary_text"])
                or type(value["finish_reason"]) is not str):
            raise ValueError
        capture = capture_response(raw_payload=value["raw_payload"], text=value["text"],
                                   auxiliary_text=value["auxiliary_text"], finish_reason=value["finish_reason"])
    except Exception:
        return None, usage, "capture_error"
    if usage is None:
        return capture, None, "invalid_usage"
    if value["finish_reason"] != "stop":
        return capture, usage, "finish_reason"
    return capture, usage, None


def _execution(plan_envelope, *, result, status, reason, journal, count, requested, timing):
    body = {"version": EXECUTION_VERSION, "plan_sha256": plan_envelope["sha256"],
            "stage": plan_envelope["plan"]["stage"], "synthetic": True,
            "simulation_only": True, "status": status, "stop_reason": reason,
            "result": result, "timing": timing, "journal_sha256": content_hash(journal),
            "submitted_calls": count, "requested_output_tokens": requested,
            "live_enabled": False, "ready": False, "quality_evaluated": False,
            "can_advance": False, "m4": "hold"}
    return {"sha256": content_hash(body), "execution": body}


async def run_simulation(plan: dict, run_directory, *, completions: dict,
                         monotonic_ns=time.monotonic_ns, utc_now=None) -> dict:
    """Run a new, exclusive fake-only stage and durably capture each call."""
    from datetime import datetime as _datetime
    utc = (lambda: _datetime.now(timezone.utc)) if utc_now is None else utc_now
    try:
        snapshot = json.loads(strict_json(plan))
        checked = validate_plan(snapshot)
        if type(completions) is not dict or set(completions) != {"single", "council"}:
            raise ValueError
        callbacks = dict(completions)
        if any(not callable(item) for item in callbacks.values()) or not callable(monotonic_ns) or not callable(utc):
            raise ValueError
        path, parent_fd = _safe_path(run_directory)
    except Exception:
        raise ValueError("invalid Energy M&A simulation input") from None
    directory_fd = _create_directory(path, parent_fd)
    journal = []
    calls = []
    by_text = {}
    arm_starts = {case_id: {} for case_id in checked["case_ids"]}
    arm_ends = {case_id: {} for case_id in checked["case_ids"]}
    count = requested = recorded = high = 0
    domain = "energy-ma-clock-" + uuid.uuid4().hex
    finalized = False

    def finalize_stop(reason):
        nonlocal finalized
        if not finalized:
            stopped = _execution(snapshot, result=None, status="stopped", reason=reason,
                                 journal=journal, count=count, requested=requested, timing=None)
            _write(directory_fd, "execution.json", stopped)
            _fsync(directory_fd)
            finalized = True

    try:
        _write(directory_fd, "plan.json", snapshot)
        origin = monotonic_ns()
        if type(origin) is not int or origin < 0 or origin > MAX_NS:
            raise ValueError
        anchor = {"clock_domain_id": domain, "monotonic_ns": origin, "observed_at_utc": _timestamp(utc())}
        rows = call_schedule(snapshot)
        for sequence, row in enumerate(rows, 1):
            if recorded >= MAX_TOKENS:
                finalize_stop("recorded_token_stop")
                raise _Stopped
            try:
                peers = []
                if row["arm"] == "council" and row["round"] == 2:
                    peers = [{"member_id": member, "text": by_text[f"{row['case_id']}/council/1/{member}"]}
                             for member in ("scholar", "sage", "arbiter")]
                request = build_request(snapshot, row["id"], peers)
            except Exception:
                finalize_stop("request_error")
                raise _Stopped
            requested_cap = request["max_tokens"]
            try:
                submit = _sample(monotonic_ns, utc, domain, origin, high)
                if submit["offset_ns"] > MAX_STAGE_NS:
                    raise ValueError
            except Exception:
                finalize_stop("timing_error")
                raise _Stopped
            high = submit["offset_ns"]
            intent = {"event": "submission", "sequence": sequence, "call_id": row["id"],
                      "arm": row["arm"], "case_id": row["case_id"], "request": request,
                      "request_sha256": content_hash(request), "at": submit}
            _write(directory_fd, "calls.jsonl", intent, append=True)
            journal.append(intent)
            count += 1
            requested += requested_cap
            arm_starts[row["case_id"]].setdefault(row["arm"], submit)
            started = None
            returned = None
            capture = None
            usage = None
            error = None
            elapsed = None
            was_cancelled = False
            callback_invoked = False
            try:
                started = _sample(monotonic_ns, utc, domain, origin, high)
                high = started["offset_ns"]
                remaining = MAX_STAGE_NS - high
                if remaining <= 0:
                    error = "stage_deadline"
                else:
                    callback_invoked = True
                    returned = await asyncio.wait_for(callbacks[row["arm"]](copy_json(request)),
                                                      timeout=min(MAX_CALL_NS, remaining) / 1_000_000_000)
                    capture, usage, error = _capture(returned)
            except asyncio.CancelledError:
                was_cancelled = True
                error = "cancelled"
            except asyncio.TimeoutError:
                error = "timeout"
            except Exception:
                error = "callback_error" if callback_invoked else "timing_error"
            raw_fields = _raw_returned(returned)
            try:
                ended = _sample(monotonic_ns, utc, domain, origin, high)
                high = ended["offset_ns"]
                if started is not None:
                    elapsed = ended["offset_ns"] - started["offset_ns"]
                    if elapsed <= 0 or elapsed > MAX_CALL_NS:
                        error = "timing_error"
            except Exception:
                ended = None
                error = "timing_error"
            outcome = {"event": "outcome", "sequence": sequence, "call_id": row["id"],
                       "request_sha256": intent["request_sha256"], "capture": capture,
                       "raw_returned": raw_fields, "usage": usage, "started_at": started,
                       "at": ended, "elapsed_ns": elapsed,
                       "error_kind": error}
            _write(directory_fd, "calls.jsonl", outcome, append=True)
            journal.append(outcome)
            if ended is not None:
                arm_ends[row["case_id"]][row["arm"]] = ended
            if error is None and usage["completion_tokens"] > requested_cap:
                error = "output_limit"
            if error is None:
                try:
                    settings = checked["registration"]["request_settings"]
                    validate_capture_payload(capture, settings["max_response_text_bytes"],
                                             settings["max_payload_bytes"])
                except Exception:
                    error = "result_error"
            if was_cancelled:
                finalize_stop("cancelled")
                raise asyncio.CancelledError
            if error is not None:
                finalize_stop(error)
                raise _Stopped
            if usage is None or capture is None:
                finalize_stop("capture_error")
                raise _Stopped
            recorded += usage["total_tokens"]
            calls.append({"id": row["id"], "request": request, "response": capture,
                          "usage": usage, "elapsed_ns": elapsed})
            if row["arm"] == "council" and row["round"] == 1:
                by_text[row["id"]] = capture["response"]["text"]
        try:
            result = assemble_result(snapshot, calls)
        except Exception:
            finalize_stop("result_error")
            raise _Stopped
        try:
            stage_end = _sample(monotonic_ns, utc, domain, origin, high)
            if stage_end["offset_ns"] > MAX_STAGE_NS:
                raise ValueError
        except Exception:
            finalize_stop("timing_error")
            raise _Stopped
        case_intervals = {}
        for case_id in checked["case_ids"]:
            case_intervals[case_id] = {}
            for arm in ("single", "council"):
                start = arm_starts[case_id][arm]
                end = arm_ends[case_id][arm]
                case_intervals[case_id][arm] = {"start": start, "end": end}
        timing_body = {"version": TIMING_VERSION, "domain_id": domain,
                       "plan_sha256": snapshot["sha256"], "result_sha256": result["sha256"],
                       "stage": checked["stage"], "synthetic": True, "anchor": anchor,
                       "stage_end": stage_end, "case_arm_intervals": case_intervals}
        timing = {"sha256": content_hash(timing_body), "timing": timing_body}
        completed = _execution(snapshot, result=result, status="completed", reason=None,
                               journal=journal, count=count, requested=requested, timing=timing)
        _write(directory_fd, "execution.json", completed)
        _fsync(directory_fd)
        return completed
    except _Stopped:
        raise ValueError("Energy M&A simulation stopped; inspect its private journal") from None
    except asyncio.CancelledError:
        raise
    except OSError:
        raise
    except Exception:
        finalize_stop("execution_error")
        raise ValueError("Energy M&A simulation stopped; inspect its private journal") from None
    finally:
        os.close(directory_fd)


def copy_json(value):
    return json.loads(strict_json(value))
