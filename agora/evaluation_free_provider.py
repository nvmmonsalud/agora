"""Explicit Ollama Free starter quota adapter for the frozen evaluation.

This adapter records a conditional funding assumption. Nominal usage at published
rates is not a provider invoice or a verified cash charge.
"""

import asyncio
import copy
import json
import os
from pathlib import Path

import httpx

from agora.evaluation import Completion, EvaluationRefusal, execute_plan, export_evidence
from agora.evaluation_budget import _timestamp, utc_now
from agora.evaluation_failures import EvaluationAnswerFailure
from agora.provenance import canonical, content_hash

FUNDING_ASSURANCE = (
    "Conditional on the operator-confirmed Free account, zero purchased balance, "
    "and disabled auto-reload under the prepaid-funding interpretation; provider "
    "fallback or overdraft charging is not established."
)
USAGE_ASSURANCE = (
    "Nominal usage is valued from reported tokens at manifest rates; input and "
    "hidden reasoning bounds are unknown and cash charges are not verified."
)


class FreeProviderStopped(Exception):
    """Sanitized failure after a durable submission; no retry is permitted."""


def _validate_canary(envelope, budget_envelope, evidence, *, allow_synthetic=False):
    from agora.evaluation_free_evidence import validate_free_canary
    return validate_free_canary(envelope, budget_envelope, evidence,
                                allow_synthetic=allow_synthetic)


class FreeQuotaOllama:
    def __init__(self, envelope, budget_envelope, *, approval_sha256,
                 funding_assumption_accepted=False, api_key, transport=None,
                 canary_evidence=None):
        from agora.evaluation_free_budget import free_preflight, read_free_budget

        # Validate the actual preceding evidence before any path or HTTP client.
        budget = read_free_budget(envelope, budget_envelope)
        if budget.stage == "remaining":
            _validate_canary(envelope, budget_envelope, canary_evidence,
                             allow_synthetic=transport is not None)
        elif canary_evidence is not None:
            raise ValueError("canary evidence is only accepted for remaining scope")
        preflight = free_preflight(envelope, budget_envelope)
        if not preflight.get("ready"):
            raise ValueError("free execution readiness blocked")
        if approval_sha256 != budget_envelope.get("sha256"):
            raise ValueError("exact free budget approval required")
        if funding_assumption_accepted is not True:
            raise ValueError("explicit funding assumption acceptance required")
        if not isinstance(api_key, str) or not api_key.strip():
            raise ValueError("explicit API key required")
        key_sha256 = content_hash_bytes(api_key.encode("utf-8"))
        if key_sha256 != budget.key_sha256:
            raise ValueError("key binding mismatch")
        directory = Path(budget.run_directory)
        parent = directory.parent
        if not parent.exists() or not parent.is_dir():
            raise ValueError("run parent unavailable")

        self._initialize(envelope, budget_envelope, budget, api_key=api_key, transport=transport)

    def _initialize(self, envelope, budget_envelope, budget, *, api_key, transport):
        """Initialize transport after the owning execution contract's guards pass."""
        key_sha256 = content_hash_bytes(api_key.encode("utf-8"))
        directory = Path(budget.run_directory)
        self.envelope = envelope
        self.budget_envelope = budget_envelope
        self.budget = budget
        self.entries = []
        self.requested_output_tokens = 0
        self.known_nominal_usage_nusd = 0
        self.stopped = False
        self.stop_reason = None
        self._lock = asyncio.Lock()
        self.directory = directory
        self.directory.mkdir(mode=0o700, parents=False, exist_ok=False)
        os.chmod(self.directory, 0o700)
        budget_path = self.directory / "budget.json"
        fd = os.open(budget_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(budget_envelope, ensure_ascii=False, indent=2) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        self._journal_path = self.directory / "calls.jsonl"
        self.transport_kind = "custom" if transport is not None else "direct-http"
        self.synthetic = transport is not None
        self.started_at = utc_now().isoformat()
        self._journal({
            "event": "budget", "version": "agora-free-quota-provider-1",
            "budget_kind": "free-starter-quota", "transport_kind": self.transport_kind,
            "synthetic": self.synthetic, "started_at": self.started_at,
            "plan_sha256": envelope["sha256"], "budget_sha256": budget_envelope["sha256"],
            "key_sha256": key_sha256, "funding_assumption_accepted": True,
        })
        self._client = httpx.AsyncClient(
            headers={"Authorization": "Bearer " + api_key},
            timeout=envelope["plan"]["limits"]["call_timeout"],
            follow_redirects=False, trust_env=False, transport=transport,
        )

    def _journal(self, value):
        fd = os.open(self._journal_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as handle:
            handle.write(canonical(value) + "\n")
            handle.flush()
            os.fsync(handle.fileno())

    def summary(self):
        return {
            "version": "agora-free-quota-accounting-1",
            "budget_kind": "free-starter-quota",
            "submitted_calls": len(self.entries),
            "requested_output_tokens": self.requested_output_tokens,
            "known_nominal_usage_nusd": self.known_nominal_usage_nusd,
            "uncertain_calls": sum(e["nominal_usage_nusd"] is None for e in self.entries),
            "stopped": self.stopped, "stop_reason": self.stop_reason,
            "expected_additional_cash_nusd": 0, "cash_charges_verified": False,
            "funding_assurance": FUNDING_ASSURANCE,
            "usage_assurance": USAGE_ASSURANCE,
        }

    async def close(self):
        await self._client.aclose()

    async def __call__(self, request):
        async with self._lock:
            if self.stopped or utc_now() >= _timestamp(self.budget.expires_at):
                raise EvaluationRefusal("adapter_stopped")
            if len(self.entries) >= self.budget.max_calls:
                raise EvaluationRefusal("call_limit")
            if (not isinstance(request, dict)
                    or set(request) != {"model", "messages", "max_tokens", "temperature", "stream"}
                    or type(request.get("model")) is not str
                    or request["model"] not in self.budget.models
                    or not isinstance(request.get("messages"), list)
                    or len(request["messages"]) not in {2, 3}
                    or any(not isinstance(message, dict)
                           or set(message) != {"role", "content"}
                           or message.get("role") not in {"system", "user"}
                           or type(message.get("content")) is not str
                           for message in request["messages"])
                    or [message["role"] for message in request["messages"]]
                       not in (["system", "user"], ["system", "user", "user"])
                    or type(request["max_tokens"]) is not int
                    or request["max_tokens"] not in {
                        self.envelope["plan"]["protocol"]["single_output_tokens"],
                        self.envelope["plan"]["protocol"]["council_call_output_tokens"],
                    }
                    or type(request["temperature"]) is not int or request["temperature"] != 0
                    or request["stream"] is not False):
                raise EvaluationRefusal("request_invalid")
            config = self.budget.models[request["model"]]
            if self.requested_output_tokens + request["max_tokens"] > self.budget.max_requested_output_tokens:
                raise EvaluationRefusal("call_limit")
            wire = copy.deepcopy(request)
            wire["model"] = config.wire_model
            request_bytes = json.dumps(wire, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            if len(request_bytes) > self.envelope["plan"]["limits"]["max_request_bytes"]:
                raise EvaluationRefusal("request_invalid")
            if utc_now() >= _timestamp(self.budget.expires_at):
                raise EvaluationRefusal("adapter_stopped")
            entry = {
                "number": len(self.entries) + 1,
                "planned_request_sha256": content_hash(request), "wire_request": wire,
                "wire_request_sha256": content_hash(wire), "submitted_at": utc_now().isoformat(),
                "status": "submitted", "response": None, "nominal_usage_nusd": None,
            }
            try:
                # Durable attempt evidence precedes the only HTTP submission.
                self._journal({"event": "submission", **entry})
            except OSError:
                self.stopped = True
                self.stop_reason = "journal_failure"
                # Pre-existing path: the refusal stays generic here, unlike the
                # abort write below, which surfaces journal_failure directly.
                # Frozen by the expiry scope; unifying the two is separate work.
                raise EvaluationRefusal("adapter_stopped") from None
            # The durable intent write may have crossed the approved expiry.
            # Recheck as the final operation before entering the HTTP context.
            # Keep the original submission intent immutable: the abort record
            # restates it rather than rewriting it.
            if utc_now() >= _timestamp(self.budget.expires_at):
                self.stopped = True
                self.stop_reason = "expired_before_send"
                aborted = {"event": "aborted", **entry,
                           "status": "not_submitted", "reason": "expired_before_send"}
                try:
                    self._journal(aborted)
                except OSError:
                    self.stop_reason = "journal_failure"
                    raise EvaluationRefusal("journal_failure") from None
                raise EvaluationRefusal("expired_before_send")
            self.entries.append(entry)
            self.requested_output_tokens += request["max_tokens"]
            try:
                async with self._client.stream(
                    "POST", self.budget.endpoint + "/chat/completions", json=wire,
                ) as response:
                    if response.status_code != 200:
                        raise FreeProviderStopped("http_error")
                    body = bytearray()
                    async for chunk in response.aiter_bytes(chunk_size=16 * 1024):
                        if len(body) + len(chunk) > 256 * 1024:
                            raise FreeProviderStopped("response_too_large")
                        body.extend(chunk)
                payload = json.loads(body)
                entry["response"] = payload
                if not isinstance(payload, dict) or payload.get("model") != config.wire_model:
                    raise FreeProviderStopped("model_mismatch")
                usage = payload.get("usage")
                counts = [usage.get(k) for k in ("prompt_tokens", "completion_tokens", "total_tokens")] if isinstance(usage, dict) else []
                if (len(counts) != 3 or any(type(n) is not int or n < 0 for n in counts)
                        or counts[0] + counts[1] != counts[2]):
                    raise FreeProviderStopped("unknown_usage")
                nominal = (counts[0] * config.nominal_input_nusd_per_token
                           + counts[1] * config.nominal_output_nusd_per_token)
                entry["nominal_usage_nusd"] = nominal
                self.known_nominal_usage_nusd += nominal
                if (counts[2] > self.envelope["plan"]["limits"]["recorded_token_stop"]
                        or counts[1] > wire["max_tokens"]):
                    entry["status"] = "overrun"
                    self._journal({"event": "outcome", **entry})
                    raise EvaluationAnswerFailure(
                        "reported_output_overrun", prompt_tokens=counts[0],
                        completion_tokens=counts[1], total_tokens=counts[2],
                    )
                choices = payload.get("choices")
                if (not isinstance(choices, list) or len(choices) != 1
                        or not isinstance(choices[0], dict)
                        or not isinstance(choices[0].get("message"), dict)):
                    raise EvaluationAnswerFailure(
                        "invalid_answer", prompt_tokens=counts[0],
                        completion_tokens=counts[1], total_tokens=counts[2],
                    )
                message = choices[0]["message"]
                text = message.get("content")
                if not isinstance(text, str) or message.get("tool_calls"):
                    raise EvaluationAnswerFailure(
                        "invalid_answer", prompt_tokens=counts[0],
                        completion_tokens=counts[1], total_tokens=counts[2],
                    )
                if self.envelope["plan"]["protocol"].get("finish_policy") == "require-stop":
                    finish_reason = choices[0].get("finish_reason")
                    if finish_reason == "length":
                        reason = "length_truncated_answer" if text.strip() else "empty_final_at_output_limit"
                    elif finish_reason != "stop":
                        reason = "unexpected_finish_reason"
                    elif not text.strip():
                        reason = "empty_final_answer"
                    else:
                        reason = None
                    if reason is not None:
                        raise EvaluationAnswerFailure(
                            reason, prompt_tokens=counts[0],
                            completion_tokens=counts[1], total_tokens=counts[2],
                        )
                elif not text.strip():
                    raise EvaluationAnswerFailure(
                        "invalid_answer", prompt_tokens=counts[0],
                        completion_tokens=counts[1], total_tokens=counts[2],
                    )
                if len(text.encode("utf-8")) > self.envelope["plan"]["limits"]["max_response_bytes"]:
                    raise EvaluationAnswerFailure(
                        "response_too_large", prompt_tokens=counts[0],
                        completion_tokens=counts[1], total_tokens=counts[2],
                    )
                entry.update(status="completed")
                self._journal({"event": "outcome", **entry})
                return Completion(text, *counts, finish_reason=choices[0].get("finish_reason"))
            except BaseException as exc:
                self.stopped = True
                reason = exc.reason if isinstance(exc, EvaluationAnswerFailure) else str(exc) if isinstance(exc, FreeProviderStopped) else (
                    "cancelled" if isinstance(exc, asyncio.CancelledError) else "provider_error"
                )
                if isinstance(exc, OSError):
                    reason = "journal_failure"
                self.stop_reason = reason
                entry["status"] = "stopped"
                try:
                    self._journal({"event": "stopped", "reason": reason, **entry})
                except OSError:
                    pass
                if isinstance(exc, asyncio.CancelledError):
                    raise
                if isinstance(exc, EvaluationAnswerFailure):
                    raise
                raise FreeProviderStopped(reason) from None


def content_hash_bytes(value):
    import hashlib
    return hashlib.sha256(value).hexdigest()


async def run_free_quota(envelope, budget_envelope, *, approval_sha256,
                         funding_assumption_accepted=False, api_key,
                         transport=None, canary_evidence=None):
    adapter = FreeQuotaOllama(
        envelope, budget_envelope, approval_sha256=approval_sha256,
        funding_assumption_accepted=funding_assumption_accepted, api_key=api_key,
        transport=transport, canary_evidence=canary_evidence,
    )
    try:
        result = await execute_plan(envelope, adapter, synthetic=adapter.synthetic,
                                    case_ids=adapter.budget.case_ids)
        result["report"]["budget_sha256"] = budget_envelope["sha256"]
        result["report"]["budget_accounting"] = adapter.summary()
        result["sha256"] = content_hash(result["report"])
        export_evidence(adapter.directory / "evidence", envelope, result)
        return result
    finally:
        try:
            adapter._journal({"event": "summary", **adapter.summary()})
        finally:
            await adapter.close()
