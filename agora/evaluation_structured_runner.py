"""In-memory synthetic runner for the structured-response prototype."""

import asyncio
import copy

from agora.evaluation_structured import capture_response, parse_response, response_schema
from agora.provenance import content_hash


REQUEST_VERSION = "agora-structured-request-1"
SIMULATION_VERSION = "agora-structured-simulation-1"
CAPTURE_ARGUMENTS = ("raw_payload", "text", "auxiliary_text", "finish_reason")


def _refuse():
    raise ValueError("structured simulation refused") from None


def _snapshot_messages(messages):
    if type(messages) is not list or not messages:
        _refuse()
    snapshot = []
    for message in messages:
        if (type(message) is not dict or set(message) != {"role", "content"}
                or type(message["role"]) is not str
                or message["role"] not in {"system", "user", "assistant"}
                or type(message["content"]) is not str):
            _refuse()
        try:
            message["content"].encode("utf-8")
        except UnicodeError:
            _refuse()
        snapshot.append({"role": message["role"], "content": message["content"]})
    return snapshot


async def run_structured_simulation(messages, complete, *, calls=2):
    """Run fake callbacks sequentially, retaining every captured response in memory.

    ``complete`` is trusted code, not a sandbox. This runner has no provider,
    persistence, retry, repair, or cancellation durability behavior.
    """
    message_snapshot = _snapshot_messages(messages)
    if type(calls) is not int or not 1 <= calls <= 16 or not callable(complete):
        _refuse()

    records = []
    stop_reason = None
    for sequence in range(1, calls + 1):
        request = {
            "version": REQUEST_VERSION,
            "synthetic": True,
            "messages": copy.deepcopy(message_snapshot),
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "agora_answer",
                    "strict": True,
                    "schema": response_schema(),
                },
            },
            "peers": [copy.deepcopy(item["response"]) for item in records],
        }
        request_snapshot = copy.deepcopy(request)
        request_sha256 = content_hash(request_snapshot)
        record = {
            "sequence": sequence,
            "request": request_snapshot,
            "request_sha256": request_sha256,
            "response": None,
            "parsed": None,
        }
        try:
            returned = await complete(copy.deepcopy(request))
        except asyncio.CancelledError:
            raise
        except Exception:
            stop_reason = "callback_error"
            records.append(record)
            break

        try:
            if (type(returned) is not dict or set(returned) != set(CAPTURE_ARGUMENTS)):
                _refuse()
            # Snapshot callback-owned mutable values before capture and before parsing.
            capture_args = {
                "raw_payload": returned["raw_payload"],
                "text": returned["text"],
                "auxiliary_text": copy.deepcopy(returned["auxiliary_text"]),
                "finish_reason": returned["finish_reason"],
            }
            envelope = capture_response(**capture_args)
        except Exception:
            stop_reason = "capture_error"
            records.append(record)
            break

        record["response"] = copy.deepcopy(envelope)
        try:
            record["parsed"] = parse_response(copy.deepcopy(envelope))
        except Exception:
            stop_reason = "format_error"
            records.append(record)
            break
        records.append(record)

    payload = {
        "version": SIMULATION_VERSION,
        "synthetic": True,
        "status": "completed" if stop_reason is None else "stopped",
        "stop_reason": stop_reason,
        "calls": records,
        "live_enabled": False,
        "quality_evaluated": False,
        "m4": "hold",
    }
    return {"sha256": content_hash(payload), "simulation": payload}
