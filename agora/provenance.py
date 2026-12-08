"""Versioned, credential-free decision records; hashes identify content only."""

import copy
import hashlib
import json
import math
from importlib.metadata import version
from urllib.parse import urlsplit

SCHEMA_VERSION = 1
ENGINE_VERSION = "agora-m3.2"
REQUEST_FIELDS = frozenset(
    {
        "model",
        "messages",
        "max_tokens",
        "temperature",
        "stream",
        "stream_options",
        "top_p",
        "seed",
        "stop",
        "response_format",
        "reasoning_effort",
    }
)


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def content_hash(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def request_snapshot(kwargs):
    """Capture actual provider inputs without auth fields or uploaded pixels."""
    images = []

    def clean(value):
        if isinstance(value, dict):
            return {key: clean(item) for key, item in value.items()}
        if isinstance(value, list):
            return [clean(item) for item in value]
        if isinstance(value, str) and value.startswith("data:image/"):
            digest = hashlib.sha256(value.encode()).hexdigest()
            images.append(
                {
                    "sha256": digest,
                    "mime": value.split(";", 1)[0][5:],
                    "bytes_retained": False,
                }
            )
            return "omitted:image:" + digest
        return value

    snapshot = clean(
        {key: value for key, value in kwargs.items() if key in REQUEST_FIELDS}
    )
    # Only retain the known price guard; arbitrary SDK extras may contain private data.
    extra = kwargs.get("extra_body")
    extra = extra if isinstance(extra, dict) else {}
    routing = extra.get("provider")
    if routing == {"allow_fallbacks": False, "max_price": {"prompt": 0, "completion": 0}}:
        snapshot["provider"] = copy.deepcopy(routing)
    if extra.get("tags") == ["user=agora"]:
        snapshot["tags"] = ["user=agora"]
    if images:
        snapshot["image_inputs"] = images
    return canonical(snapshot), content_hash(snapshot)


def run_snapshot(
    runtime,
    *,
    question,
    image_data_url,
    template_id,
    mode,
    options,
    member_overrides,
    prompts,
    models,
):
    # Only hostnames may be retained. Injected clients do not resolve via these URLs.
    hosts = {
        name: urlsplit(runtime.settings.provider(name).base_url).hostname
        for name in runtime.clients
    }
    return {
        "schema_version": SCHEMA_VERSION,
        "input": {
            "question_sha256": hashlib.sha256(question.encode("utf-8")).hexdigest(),
            "image_sha256": hashlib.sha256(image_data_url.encode("utf-8")).hexdigest()
            if image_data_url
            else None,
            "image_bytes_retained": False,
        },
        "engine_version": ENGINE_VERSION,
        "sdk_version": version("openai"),
        "provider_host": next(iter(hosts.values())) if len(hosts) == 1 else None,
        "provider_hosts": hosts,
        "template_id": template_id,
        "mode": mode,
        "profile": runtime.profile_view(),
        "roster": runtime.roster_view(member_overrides),
        "options": copy.deepcopy(options or {}),
        "models": copy.deepcopy(models),
        "template_overrides": copy.deepcopy(member_overrides or {}),
        "prompts": copy.deepcopy(prompts),
        "policy": {
            "retry_attempts": runtime.RETRY_ATTEMPTS,
            "retryable_status": sorted(runtime.RETRYABLE_STATUS),
            "call_timeout": runtime.CALL_TIMEOUT,
            "session_timeout": runtime.SESSION_TIMEOUT,
        },
    }


def session_participation(session, refusals):
    """Build the live/replay view from admitted and persisted records only."""
    provenance = session["provenance"]
    snapshot = provenance["snapshot"] if provenance["status"] == "captured" else {}
    # Profiles were introduced with the separate pre-inference refusal ledger.
    # Submitted attempts reach the usage ledger at teardown, after the SDK call.
    records_submissions = "profile" in snapshot
    roster = snapshot.get("roster")
    if not isinstance(roster, list):
        roster = []
        models = snapshot.get("models")
        overrides = snapshot.get("template_overrides")
        if isinstance(models, dict):
            for member_id, member in models.items():
                if not isinstance(member, dict) or not isinstance(member.get("model"), str):
                    continue
                override = overrides.get(member_id) if isinstance(overrides, dict) else None
                override = override if isinstance(override, dict) else {}
                roster.append({
                    "id": member_id,
                    "name": override.get("name") or member.get("name") or member_id,
                    "role": override.get("role") or member.get("role"),
                    "model": member["model"],
                    "provider": member.get("provider"),
                    "vision": member.get("vision"),
                })
    return {
        "profile": snapshot.get("profile"),
        "mode": snapshot.get("mode") or session["mode"],
        "roster": roster,
        "route": session["route"],
        "contributions": [
            {
                "member_id": row["member_id"],
                "member_name": row["member_name"],
                "round": row["round"],
                "status": row["status"],
                "answer_kind": row["answer_kind"],
                "error_code": row["error_code"],
            }
            for row in session["responses"]
        ],
        "attempts": [
            {
                key: row[key]
                for key in ("member_id", "phase", "model", "provider", "attempt", "outcome")
            }
            for row in session["usage"]["ledger"]
        ],
        "refusals": refusals,
        "records_submissions": records_submissions,
        "attempt_capture_known": records_submissions and session["status"] in {
            "completed", "partial", "failed", "cancelled",
        },
        "dissent": {
            "assessed": session["status"] == "completed" and session["metric_status"] == "available",
            "fault_line": session["fault_line"],
        },
    }


def read_snapshot(raw, digest):
    if raw is None or digest is None:
        return {"status": "unavailable", "reason": "historical_or_unrecorded"}
    try:
        snapshot = json.loads(raw)
    except (ValueError, TypeError):
        return {"status": "invalid", "reason": "malformed_record"}
    if (
        not isinstance(snapshot, dict)
        or snapshot.get("schema_version") != SCHEMA_VERSION
    ):
        return {"status": "unsupported", "reason": "unknown_schema_version"}
    return {
        "status": "captured" if content_hash(snapshot) == digest else "digest_mismatch",
        "sha256": digest,
        "snapshot": snapshot,
    }


def _reject_nonfinite(value):
    raise ValueError("non-finite JSON constant")


def _finite_float(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("non-finite JSON number")
    return number


def read_request_snapshot(raw, digest):
    if raw is None or digest is None:
        return {"status": "unavailable", "snapshot": None}
    try:
        snapshot = json.loads(
            raw, parse_constant=_reject_nonfinite, parse_float=_finite_float
        )
    except (ValueError, TypeError, RecursionError):
        return {"status": "invalid", "snapshot": None}
    if not isinstance(snapshot, dict):
        return {"status": "invalid", "snapshot": None}
    return {
        "status": "captured" if content_hash(snapshot) == digest else "digest_mismatch",
        "snapshot": snapshot,
    }
