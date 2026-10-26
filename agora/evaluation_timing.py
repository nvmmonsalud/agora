"""Versioned, standalone monotonic timing captures for evaluation artifacts.

Captures describe measurements only. They do not admit an evaluation stage or
change any existing execution or acceptance contract.
"""

from datetime import datetime, timezone
import json
import math
import re
import time
from decimal import Decimal, InvalidOperation

from agora.provenance import content_hash


VERSION = "agora-evaluation-timing-1"
_MAX_NS = (1 << 63) - 1
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_POLICY_RE = re.compile(r"^[a-z0-9-]{1,64}$")
_PAYLOAD_KEYS = {
    "version", "study_sha256", "stage", "synthetic", "policy_order",
    "anchor", "stage_end", "policy_intervals", "results_sha256",
}
_ANCHOR_KEYS = {"clock_domain_id", "monotonic_ns", "observed_at_utc"}
_BOUNDARY_KEYS = {"clock_domain_id", "offset_ns", "observed_at_utc"}


def _fail():
    raise ValueError("invalid evaluation timing capture") from None


def _plain_json(value):
    """Reject non-JSON values and non-finite numbers before hashing."""
    if value is None or type(value) in (str, bool, int):
        return
    if type(value) is float:
        if not math.isfinite(value):
            _fail()
        return
    if type(value) is list:
        for item in value:
            _plain_json(item)
        return
    if type(value) is dict:
        for key, item in value.items():
            if type(key) is not str:
                _fail()
            _plain_json(item)
        return
    _fail()


def _detached(value):
    _plain_json(value)
    try:
        return json.loads(json.dumps(value, ensure_ascii=False, allow_nan=False))
    except (TypeError, ValueError):
        _fail()


def _digest(value):
    return type(value) is str and _SHA256_RE.fullmatch(value) is not None


def _timestamp(value):
    if type(value) is not str or not value or len(value) > 64:
        _fail()
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
    except (TypeError, ValueError):
        _fail()
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        _fail()
    return parsed


def _utc_now():
    return datetime.now(timezone.utc)


def _clock_value(value):
    if type(value) is not int or not 0 <= value <= _MAX_NS:
        _fail()
    return value


def _domain(value):
    if type(value) is not str or not 1 <= len(value) <= 128:
        _fail()
    return value


def _clock_sample(value):
    if isinstance(value, datetime):
        if value.tzinfo is None or value.utcoffset() != timezone.utc.utcoffset(value):
            _fail()
        value = value.isoformat()
    _timestamp(value)
    return value


def capture_clock_anchor(*, clock_domain_id, monotonic_ns=time.monotonic_ns,
                         utc_now=_utc_now):
    """Capture the monotonic origin and a separate diagnostic UTC observation."""
    try:
        domain = _domain(clock_domain_id)
        mono = _clock_value(monotonic_ns())
        utc = _clock_sample(utc_now())
        return {"clock_domain_id": domain, "monotonic_ns": mono,
                "observed_at_utc": utc}
    except Exception:
        _fail()


def capture_clock_boundary(anchor, *, monotonic_ns=time.monotonic_ns,
                           utc_now=_utc_now):
    """Capture an offset from an anchor; UTC is stored only for diagnostics."""
    try:
        _plain_json(anchor)
        if type(anchor) is not dict or set(anchor) != _ANCHOR_KEYS:
            _fail()
        domain = _domain(anchor["clock_domain_id"])
        origin = _clock_value(anchor["monotonic_ns"])
        _timestamp(anchor["observed_at_utc"])
        current = _clock_value(monotonic_ns())
        offset = current - origin
        if offset < 0 or offset > _MAX_NS:
            _fail()
        utc = _clock_sample(utc_now())
        return {"clock_domain_id": domain, "offset_ns": offset,
                "observed_at_utc": utc}
    except Exception:
        _fail()


def _policy_order(policy_order):
    if (type(policy_order) is not list or len(policy_order) != 2
            or any(type(item) is not str or _POLICY_RE.fullmatch(item) is None
                   for item in policy_order)
            or policy_order[0] == policy_order[1]):
        _fail()
    return list(policy_order)


def _boundary(value, domain):
    if type(value) is not dict or set(value) != _BOUNDARY_KEYS:
        _fail()
    if _domain(value["clock_domain_id"]) != domain:
        _fail()
    offset = _clock_value(value["offset_ns"])
    _timestamp(value["observed_at_utc"])
    return offset


def _anchor(value):
    if type(value) is not dict or set(value) != _ANCHOR_KEYS:
        _fail()
    domain = _domain(value["clock_domain_id"])
    _clock_value(value["monotonic_ns"])
    _timestamp(value["observed_at_utc"])
    return domain


def _result_bindings(results, policy_order, synthetic):
    if type(results) is not dict or set(results) != set(policy_order):
        _fail()
    hashes = {}
    elapsed_ns = {}
    for policy in policy_order:
        envelope = results[policy]
        if (type(envelope) is not dict or set(envelope) != {"sha256", "report"}
                or type(envelope["report"]) is not dict):
            _fail()
        report = envelope["report"]
        _plain_json(report)
        if (not _digest(envelope["sha256"])
                or envelope["sha256"] != content_hash(report)
                or type(report.get("synthetic")) is not bool
                or report["synthetic"] is not synthetic):
            _fail()
        seconds = report.get("elapsed_seconds")
        if type(seconds) not in (int, float) or not math.isfinite(seconds) or seconds < 0:
            _fail()
        try:
            numerator, denominator = Decimal(str(seconds)).as_integer_ratio()
            scaled_numerator = numerator * 1_000_000_000
            nanoseconds = (scaled_numerator + denominator - 1) // denominator
        except (InvalidOperation, ValueError, OverflowError):
            _fail()
        if nanoseconds > _MAX_NS:
            _fail()
        hashes[policy] = envelope["sha256"]
        elapsed_ns[policy] = nanoseconds
    return hashes, elapsed_ns


def make_timing_capture(*, study_sha256, stage, synthetic, policy_order, anchor,
                        stage_end, policy_intervals, results):
    """Build and seal a detached capture from contemporaneous clock samples."""
    try:
        _digest(study_sha256) or _fail()
        if type(stage) is not str or stage not in ("screen", "confirmation"):
            _fail()
        if type(synthetic) is not bool:
            _fail()
        policies = _policy_order(policy_order)
        origin_domain = _anchor(anchor)
        stage_end_offset = _boundary(stage_end, origin_domain)
        if stage_end_offset <= 0:
            _fail()
        if type(policy_intervals) is not dict or set(policy_intervals) != set(policies):
            _fail()
        for policy in policies:
            interval = policy_intervals[policy]
            if type(interval) is not dict or set(interval) != {"start", "end"}:
                _fail()
            start = _boundary(interval["start"], origin_domain)
            end = _boundary(interval["end"], origin_domain)
            if start >= end or end > stage_end_offset:
                _fail()
        first_end = _boundary(policy_intervals[policies[0]]["end"], origin_domain)
        second_start = _boundary(policy_intervals[policies[1]]["start"], origin_domain)
        if first_end > second_start:
            _fail()
        result_hashes, _elapsed = _result_bindings(results, policies, synthetic)
        payload = {
            "version": VERSION,
            "study_sha256": study_sha256,
            "stage": stage,
            "synthetic": synthetic,
            "policy_order": policies,
            "anchor": _detached(anchor),
            "stage_end": _detached(stage_end),
            "policy_intervals": _detached(policy_intervals),
            "results_sha256": result_hashes,
        }
        _plain_json(payload)
        envelope = {"sha256": content_hash(payload), "timing": payload}
        validate_timing_capture(
            envelope, study_sha256=study_sha256, stage=stage,
            policy_order=policies, results=results, allow_synthetic=True,
        )
        return envelope
    except Exception:
        _fail()


def validate_timing_capture(envelope, *, study_sha256, stage, policy_order,
                            results, allow_synthetic=False):
    """Check capture structure, explicit bindings, and monotonic containment."""
    try:
        _plain_json(envelope)
        _plain_json(results)
        if type(envelope) is not dict or set(envelope) != {"sha256", "timing"}:
            _fail()
        payload = envelope["timing"]
        if type(payload) is not dict or set(payload) != _PAYLOAD_KEYS:
            _fail()
        if (not _digest(envelope["sha256"])
                or envelope["sha256"] != content_hash(payload)
                or payload["version"] != VERSION
                or payload["study_sha256"] != study_sha256
                or not _digest(study_sha256)
                or payload["stage"] != stage
                or type(stage) is not str
                or stage not in ("screen", "confirmation")):
            _fail()
        if type(allow_synthetic) is not bool or type(payload["synthetic"]) is not bool:
            _fail()
        if payload["synthetic"] and not allow_synthetic:
            _fail()
        policies = _policy_order(policy_order)
        if payload["policy_order"] != policies:
            _fail()
        domain = _anchor(payload["anchor"])
        stage_end = _boundary(payload["stage_end"], domain)
        intervals = payload["policy_intervals"]
        if type(intervals) is not dict or set(intervals) != set(policies):
            _fail()
        starts, ends = {}, {}
        for policy in policies:
            interval = intervals[policy]
            if type(interval) is not dict or set(interval) != {"start", "end"}:
                _fail()
            starts[policy] = _boundary(interval["start"], domain)
            ends[policy] = _boundary(interval["end"], domain)
            if starts[policy] >= ends[policy] or ends[policy] > stage_end:
                _fail()
        if stage_end <= 0:
            _fail()
        if ends[policies[0]] > starts[policies[1]]:
            _fail()
        hashes, elapsed_ns = _result_bindings(results, policies, payload["synthetic"])
        if (type(payload["results_sha256"]) is not dict
                or set(payload["results_sha256"]) != set(policies)
                or any(not _digest(digest) for digest in payload["results_sha256"].values())
                or payload["results_sha256"] != hashes):
            _fail()
        for policy in policies:
            if elapsed_ns[policy] > ends[policy] - starts[policy]:
                _fail()
        return {
            "stage": stage,
            "synthetic": payload["synthetic"],
            "policy_order": policies,
            "stage_elapsed_ns": stage_end,
            "policy_elapsed_ns": {
                policy: ends[policy] - starts[policy] for policy in policies
            },
            "results_sha256": dict(payload["results_sha256"]),
        }
    except Exception:
        _fail()
