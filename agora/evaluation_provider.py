"""Guarded Ollama evaluation API. Credentials/counters are supplied explicitly.

No live CLI entrypoint. Counter functions and verification references are trusted
operator inputs, not proofs supplied by this module. Never enables purchases.
"""

import asyncio
from collections.abc import Mapping
import copy
from dataclasses import dataclass
import json
import os
from pathlib import Path
from typing import Callable

import httpx

from agora.evaluation import Completion, EvaluationRefusal, execute_plan, export_evidence
from agora.evaluation_budget import preflight, read_budget, utc_now, _timestamp
from agora.provenance import canonical, content_hash


@dataclass(frozen=True)
class InputCounter:
    identity: str
    count: Callable[[dict], int]


class ProviderStopped(Exception):
    """Sanitized budget/provider failure after submission or uncertain billing."""


def execution_readiness(envelope, budget_envelope, *, approval_sha256=None,
                       counters=None, api_key_provided=False, now=None):
    """Inspect gates without invoking counter functions or creating clients.

    This reports operator assertions and local filesystem observations. It does
    not verify the truth of manifest attestations, counter behavior, key validity,
    provider contracts, or future filesystem availability. Registry traversal is
    trusted operator-supplied code, as in the execution API.
    """
    # preflight performs strict plan/budget validation and raises on tampering.
    check = preflight(envelope, budget_envelope, now=now)
    budget = read_budget(envelope, budget_envelope)
    blockers = []

    def add(code, action, **details):
        blocker = {"code": code, "action": action}
        if details:
            blocker.update(details)
        blockers.append(blocker)

    # Preserve every existing preflight failure while making its remediation
    # machine-readable. Model-specific blocker suffixes are retained as context.
    preflight_actions = {
        "verification_missing": "Record fresh trusted verification evidence before execution.",
        "verification_stale_or_expired": "Refresh verification evidence and its expiry.",
        "budget_expired": "Create a fresh budget with a valid expiry.",
        "credit_pricing_account_unverified": "Verify the existing-credit account and pricing evidence.",
        "insufficient_existing_credits": "Verify sufficient existing credits; purchases are not permitted.",
        "run_directory_exists": "Choose a new exclusive run directory.",
        "unsupported_wire_model": "Use the supported wire model for this frozen plan.",
        "model_or_rates_unverified": "Verify the model and its rates with current evidence.",
        "input_accounting_unverified": "Verify input accounting and register its trusted counter.",
        "reasoning_output_limit_unverified": "Verify reasoning-inclusive output accounting and limits.",
    }
    for reason in check["blockers"]:
        base, sep, subject = reason.partition(":")
        code = base if base in preflight_actions else "preflight:" + base
        action = preflight_actions.get(base, "Resolve the corresponding budget preflight failure.")
        add(code, action, **({"subject": subject} if sep else {}))

    if approval_sha256 != budget_envelope["sha256"]:
        add("approval_missing_or_mismatched", "Supply explicit approval matching this exact budget SHA-256.")

    counters = counters if isinstance(counters, Mapping) else {}
    for model, config in budget.models.items():
        counter = counters.get(config.wire_model)
        if counter is None:
            add("counter_missing", "Register the trusted InputCounter under its exact wire-model key.", model=model)
        elif not isinstance(counter, InputCounter) or counter.identity != config.counter_id:
            add("counter_identity_mismatch", "Register an InputCounter whose identity exactly matches the manifest.", model=model)
        elif not callable(counter.count):
            add("counter_not_callable", "Provide a callable counter implementation for this wire model.", model=model)

    if api_key_provided is not True:
        add("explicit_api_key_missing", "Supply an explicit API key to the trusted Python execution call.")

    parent = Path(budget.run_directory).parent
    if not parent.exists() or not parent.is_dir():
        add("run_parent_unavailable", "Create the run directory's parent directory before execution.", path=str(parent))

    return {
        "manifest_ready": check["ready"],
        "execution_ready": check["ready"] and not blockers,
        "preflight": check,
        "plan_sha256": check["plan_sha256"],
        "budget_sha256": check["budget_sha256"],
        "blockers": blockers,
        "assurance": "Conditional on trusted manifest attestations and supplied Python code; filesystem observations can change before execution.",
    }


class BudgetedOllama:
    def __init__(self, envelope, budget_envelope, *, approval_sha256, counters,
                 api_key, transport=None):
        ready = execution_readiness(
            envelope, budget_envelope, approval_sha256=approval_sha256,
            counters=counters, api_key_provided=isinstance(api_key, str) and bool(api_key.strip()),
        )
        if not ready["execution_ready"]:
            raise ValueError("execution readiness blocked")
        self.budget = read_budget(envelope, budget_envelope)
        self.counters = dict(counters)
        self.entries = []
        self.accounted_nusd = 0
        self.known_cost_nusd = 0
        self.requested_output_tokens = 0
        self.stopped = False
        self.stop_reason = None
        self._lock = asyncio.Lock()
        self.directory = Path(self.budget.run_directory)
        # Exclusive, approved path prevents accidental reruns against one budget.
        self.directory.mkdir(mode=0o700, parents=False, exist_ok=False)
        (self.directory / "budget.json").write_text(
            json.dumps(budget_envelope, indent=2) + "\n", encoding="utf-8"
        )
        self._journal_path = self.directory / "calls.jsonl"
        self.transport_kind = "custom" if transport is not None else "direct-http"
        self.synthetic = transport is not None
        self.started_at = utc_now().isoformat()
        self._journal({"event": "budget", "version": 1,
                       "transport_kind": self.transport_kind,
                       "synthetic": self.synthetic, "started_at": self.started_at,
                       "budget_sha256": budget_envelope["sha256"],
                       "plan_sha256": envelope["sha256"]})
        self._client = httpx.AsyncClient(
            headers={"Authorization": "Bearer " + api_key},
            timeout=envelope["plan"]["limits"]["call_timeout"],
            follow_redirects=False, trust_env=False, transport=transport,
        )

    def _journal(self, event):
        with self._journal_path.open("a", encoding="utf-8") as handle:
            handle.write(canonical(event) + "\n")
            handle.flush()
            os.fsync(handle.fileno())

    def summary(self):
        return {
            "accounted_nusd": self.accounted_nusd,
            "known_cost_nusd": self.known_cost_nusd,
            "uncertain_reserved_nusd": sum(
                e["reserved_nusd"] for e in self.entries if e["cost_nusd"] is None
            ),
            "allowance_nusd": self.budget.allowance_nusd,
            "allowance_exceeded": self.accounted_nusd > self.budget.allowance_nusd,
            "submitted_calls": len(self.entries), "stopped": self.stopped,
            "requested_output_tokens": self.requested_output_tokens,
            "stop_reason": self.stop_reason,
            "assurance": "Conditional on verified accounting and provider contracts; uncertain billing retains its reservation.",
            "cost_basis": "Computed from reported usage at uncached manifest rates; provider invoice not queried.",
        }

    async def close(self):
        await self._client.aclose()

    async def __call__(self, request):
        async with self._lock:
            if self.stopped:
                raise EvaluationRefusal("adapter_stopped")
            if utc_now() >= _timestamp(self.budget.expires_at):
                raise EvaluationRefusal("adapter_stopped")
            if len(self.entries) >= self.budget.max_calls:
                raise EvaluationRefusal("call_limit")
            if (set(request) != {"model", "messages", "max_tokens", "temperature", "stream"}
                    or request["model"] not in self.budget.models
                    or type(request["max_tokens"]) is not int
                    or request["max_tokens"] not in {512, 3072}
                    or type(request["temperature"]) is not int or request["temperature"] != 0
                    or request["stream"] is not False):
                raise EvaluationRefusal("request_invalid")
            config = self.budget.models[request["model"]]
            if self.requested_output_tokens + request["max_tokens"] > self.budget.max_requested_output_tokens:
                raise EvaluationRefusal("call_limit")
            wire = copy.deepcopy(request)
            wire["model"] = config.wire_model
            try:
                count = self.counters[config.wire_model].count(copy.deepcopy(wire))
            except Exception:
                raise EvaluationRefusal("tokenizer_invalid") from None
            if type(count) is not int or count < 1:
                raise EvaluationRefusal("tokenizer_invalid")
            if count > self.budget.max_input_tokens:
                raise EvaluationRefusal("input_limit")
            # Counting may take time. Do not start a provider request under an
            # expired manifest even when the initial pre-count check passed.
            if utc_now() >= _timestamp(self.budget.expires_at):
                raise EvaluationRefusal("adapter_stopped")
            reserve = (count * config.input_nusd_per_token
                       + wire["max_tokens"] * config.output_nusd_per_token)
            if self.accounted_nusd + reserve > self.budget.allowance_nusd:
                raise EvaluationRefusal("budget_exhausted")
            entry = {
                "number": len(self.entries) + 1,
                "planned_request_sha256": content_hash(request),
                "wire_request": wire, "wire_request_sha256": content_hash(wire),
                "input_token_bound": count, "counter_id": config.counter_id,
                "reserved_nusd": reserve, "cost_nusd": None,
                "status": "reserved", "response": None,
                "reserved_at": utc_now().isoformat(),
            }
            # If this fails, no HTTP attempt has started. Never release uncertainty
            # after submission until its reconciled outcome is durably journaled.
            # Pre-existing path: the adapter stops but surfaces no distinct reason,
            # unlike the abort write below. Frozen by the expiry scope; unifying the
            # two is separate work.
            try:
                self._journal({"event": "reservation", **entry})
            except OSError:
                self.stopped = True
                raise EvaluationRefusal("adapter_stopped") from None
            # The fsynced reservation can take long enough to cross the grant's
            # expiry. Recheck at the last safe point before accounting or HTTP.
            # Keep the original reservation immutable and append an explicit
            # record that this intent was not submitted.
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
            self.accounted_nusd += reserve
            try:
                async with self._client.stream(
                    "POST", self.budget.endpoint + "/chat/completions", json=wire,
                ) as response:
                    if response.status_code != 200:
                        raise ProviderStopped("http_error")
                    body = bytearray()
                    async for chunk in response.aiter_bytes():
                        body.extend(chunk)
                        if len(body) > 256 * 1024:
                            raise ProviderStopped("response_too_large")
                payload = json.loads(body)
                entry["response"] = payload
                if not isinstance(payload, dict) or payload.get("model") != config.wire_model:
                    raise ProviderStopped("model_mismatch")
                usage = payload.get("usage")
                if not isinstance(usage, dict):
                    raise ProviderStopped("unknown_usage")
                counts = [usage.get(k) for k in ("prompt_tokens", "completion_tokens", "total_tokens")]
                if any(type(n) is not int or n < 0 for n in counts) or sum(counts[:2]) != counts[2]:
                    raise ProviderStopped("unknown_usage")
                cost = counts[0] * config.input_nusd_per_token + counts[1] * config.output_nusd_per_token
                overrun = counts[0] > count or counts[1] > wire["max_tokens"]
                reconciled = {**entry, "cost_nusd": cost, "response": payload,
                              "status": "accounting_overrun" if overrun else "reconciled"}
                self._journal({"event": "outcome", **reconciled})
                entry.update(reconciled)
                self.accounted_nusd += cost - reserve
                self.known_cost_nusd += cost
                if overrun:
                    raise ProviderStopped("accounting_overrun")
                choices = payload.get("choices")
                if (not isinstance(choices, list) or len(choices) != 1
                        or not isinstance(choices[0], dict)
                        or not isinstance(choices[0].get("message"), dict)):
                    raise ProviderStopped("invalid_answer")
                message = choices[0]["message"]
                text = message.get("content")
                if not isinstance(text, str) or not text.strip() or message.get("tool_calls"):
                    raise ProviderStopped("invalid_answer")
                return Completion(text, *counts)
            except BaseException as exc:
                self.stopped = True
                reason = str(exc) if isinstance(exc, ProviderStopped) else (
                    "cancelled" if isinstance(exc, asyncio.CancelledError) else "provider_error"
                )
                self.stop_reason = reason
                if entry["cost_nusd"] is None:
                    entry["status"] = "uncertain"
                # Reservation remains on disk even if this outcome write fails.
                try:
                    self._journal({"event": "stopped", "reason": reason, **entry})
                except OSError:
                    pass
                if isinstance(exc, asyncio.CancelledError):
                    raise
                raise ProviderStopped(reason) from None


async def run_budgeted(envelope, budget_envelope, *, approval_sha256, counters,
                       api_key, transport=None):
    """Explicit trusted Python API; no account discovery or automated approval.

    Use a disjoint case scope for a reviewed canary's remaining cases. Never
    continue automatically; each scope needs a fresh, approved budget/path.
    """
    adapter = BudgetedOllama(
        envelope, budget_envelope, approval_sha256=approval_sha256,
        counters=counters, api_key=api_key, transport=transport,
    )
    try:
        result = await execute_plan(
            envelope, adapter, synthetic=transport is not None,
            case_ids=adapter.budget.case_ids,
        )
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
