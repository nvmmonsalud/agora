"""Deterministic tests for the M4.2 scheduler state machine.

No sleep, no thread, no clock read, no provider, no network and no database: the
caller supplies ``now_ns``, so every assertion here is a pure function of the call
sequence. Each rule the frozen event contract names has at least one test that
fails when the implementing line is deleted.
"""

import pathlib
import subprocess
import sys

import pytest

from agora.registry import validate_registry
from agora.scheduling import (
    EVENT_KEYS,
    VERSION,
    Scheduler,
    validate_event,
)

FAR = 10**18
QUEUE_FULL = "scheduler queue is full"
REFUSAL = "invalid scheduler request"
REGISTRY_REFUSAL = "invalid provider registry"
CLOCK_REFUSAL = "invalid scheduler clock"
PROVIDER_REFUSAL = "invalid scheduler provider"
EVENT_REFUSAL = "invalid m4 event"


def registry():
    return [
        {
            "id": "local-ollama",
            "tier": "local",
            "concurrency": 1,
            "models": [
                {
                    "name": "nemotron-nano",
                    "capabilities": ["fast", "json-output"],
                    "context_tokens": 128000,
                    "cost_micro_per_1k_input": 0,
                    "cost_micro_per_1k_output": 0,
                }
            ],
        },
        {
            "id": "cloud-frontier",
            "tier": "cloud",
            "concurrency": 2,
            "models": [
                {
                    "name": "astra-large",
                    "capabilities": ["long-context", "reasoning", "tool-use"],
                    "context_tokens": 1000000,
                    "cost_micro_per_1k_input": 3000,
                    "cost_micro_per_1k_output": 15000,
                },
                {
                    "name": "astra-small",
                    "capabilities": ["fast", "json-output", "reasoning"],
                    "context_tokens": 200000,
                    "cost_micro_per_1k_input": 250,
                    "cost_micro_per_1k_output": 1000,
                },
            ],
        },
    ]


def normalized():
    return validate_registry(registry())


def scheduler(max_queue=16):
    return Scheduler(normalized(), max_queue=max_queue)


def single(concurrency=1, capability="fast"):
    """One provider with one model, so capacity is the only variable."""
    return validate_registry(
        [
            {
                "id": "solo",
                "tier": "cloud",
                "concurrency": concurrency,
                "models": [
                    {
                        "name": "solo-model",
                        "capabilities": [capability],
                        "context_tokens": 200000,
                        "cost_micro_per_1k_input": 0,
                        "cost_micro_per_1k_output": 0,
                    }
                ],
            }
        ]
    )


def kinds(events):
    return [event["kind"] for event in events]


def drive(sched):
    """A fixed script that exercises admitted, expired and refused on one stream."""
    sched.submit("alpha", ["reasoning"], 1, FAR)
    sched.submit("beta", ["vision"], 1, FAR)
    sched.submit("gamma", ["fast"], 1, 1)
    sched.tick(10)
    sched.submit("delta", ["fast"], 1, FAR)
    sched.finish("alpha", 10)
    sched.submit("epsilon", ["reasoning"], 1, FAR)
    sched.tick(20)
    return sched.events()


def test_version_is_pinned():
    assert VERSION == "agora-m4-scheduling-1"


def test_contract_key_set_is_frozen():
    assert EVENT_KEYS == {"seq", "kind", "request_id", "provider", "model"}


def test_scheduler_accepts_normalized_providers():
    sched = scheduler()
    assert sched.inflight("local-ollama") == 0
    assert sched.inflight("cloud-frontier") == 0


def test_scheduler_accepts_raw_registry_records():
    sched = Scheduler(registry())
    sched.submit("ask-1", ["fast"], 1, FAR)
    assert kinds(sched.tick(0)) == ["admitted"]


def test_submit_returns_a_monotonic_request_sequence():
    sched = scheduler()
    assigned = [sched.submit("ask-%d" % index, ["fast"], 1, FAR) for index in range(3)]
    assert assigned == [1, 2, 3]


def test_admitted_event_matches_the_frozen_contract():
    sched = scheduler()
    sched.submit("ask-1", ["reasoning"], 1, FAR)
    events = sched.tick(0)
    assert len(events) == 1
    event = events[0]
    assert set(event) == {"seq", "kind", "request_id", "provider", "model"}
    assert type(event["seq"]) is int
    assert event["seq"] == 1
    assert event["kind"] == "admitted"
    assert event["request_id"] == "ask-1"
    assert event["provider"] == "cloud-frontier"
    assert event["model"] == "astra-small"


def test_tick_returns_events_ordered_by_seq():
    sched = Scheduler(single(concurrency=1))
    sched.submit("stale", ["fast"], 1, 5)
    sched.submit("unknown", ["vision"], 1, FAR)
    sched.submit("fresh", ["fast"], 1, FAR)
    events = sched.tick(10)
    assert kinds(events) == ["expired", "refused", "admitted"]
    assert [event["seq"] for event in events] == [1, 2, 3]
    assert [event["request_id"] for event in events] == ["stale", "unknown", "fresh"]


def test_seq_starts_at_one_and_is_contiguous_across_calls():
    sched = Scheduler(single(concurrency=1))
    sched.submit("one", ["fast"], 1, FAR)
    sched.submit("two", ["fast"], 1, FAR)
    sched.submit("three", ["fast"], 1, 5)
    assert [event["seq"] for event in sched.tick(0)] == [1]
    sched.finish("one", 10)
    sched.finish("two", 10)
    assert sched.tick(20) == ()
    events = sched.events()
    assert [event["seq"] for event in events] == list(range(1, len(events) + 1))
    assert len(events) == 3
    assert all(type(event["seq"]) is int for event in events)


def test_tick_is_idempotent_for_the_same_clock():
    sched = Scheduler(single(concurrency=1))
    sched.submit("one", ["fast"], 1, FAR)
    sched.submit("two", ["fast"], 1, FAR)
    assert kinds(sched.tick(0)) == ["admitted"]
    assert sched.tick(0) == ()
    assert sched.tick(0) == ()
    assert len(sched.events()) == 1
    assert sched.inflight("solo") == 1


def test_unsupported_capabilities_are_refused_exactly_once():
    sched = scheduler()
    sched.submit("ask-1", ["vision"], 1, FAR)
    events = sched.tick(0)
    assert kinds(events) == ["refused"]
    assert events[0]["request_id"] == "ask-1"
    assert events[0]["provider"] is None
    assert events[0]["model"] is None
    assert sched.tick(0) == ()
    assert sched.tick(10**9) == ()
    assert kinds(sched.events()) == ["refused"]
    assert "admitted" not in kinds(sched.events())


def test_context_too_large_is_refused_and_never_admitted():
    """A capability match is not enough: no model in this registry has the window."""
    sched = scheduler()
    sched.submit("huge", ["fast"], 900000, FAR)
    assert kinds(sched.tick(0)) == ["refused"]
    assert sched.inflight("local-ollama") == 0
    assert sched.inflight("cloud-frontier") == 0


def test_refused_request_consumes_no_slot():
    sched = Scheduler(single(concurrency=1))
    sched.submit("vision-ask", ["vision"], 1, FAR)
    sched.submit("fast-ask", ["fast"], 1, FAR)
    events = sched.tick(0)
    assert kinds(events) == ["refused", "admitted"]
    assert [event["seq"] for event in events] == [1, 2]
    assert sched.inflight("solo") == 1


def test_expired_request_emits_expired_and_consumes_no_slot():
    sched = Scheduler(single(concurrency=1))
    sched.submit("late", ["fast"], 1, 5)
    events = sched.tick(10)
    assert kinds(events) == ["expired"]
    assert events[0]["provider"] is None
    assert events[0]["model"] is None
    assert sched.inflight("solo") == 0
    assert sched.tick(10) == ()


def test_expiry_wins_over_admission_at_the_same_instant():
    sched = Scheduler(single(concurrency=1))
    sched.submit("boundary", ["fast"], 1, 10)
    events = sched.tick(10)
    assert kinds(events) == ["expired"]
    assert kinds(sched.events()) == ["expired"]
    sched.submit("fresh", ["fast"], 1, FAR)
    assert kinds(sched.tick(10)) == ["admitted"]
    assert sched.inflight("solo") == 1


def test_deadline_one_nanosecond_after_now_still_admits():
    sched = Scheduler(single(concurrency=1))
    sched.submit("boundary", ["fast"], 1, 11)
    assert kinds(sched.tick(10)) == ["admitted"]


def test_queued_request_that_expires_never_admits():
    sched = Scheduler(single(concurrency=1))
    sched.submit("running", ["fast"], 1, FAR)
    sched.submit("waiting", ["fast"], 1, 5)
    assert kinds(sched.tick(0)) == ["admitted"]
    sched.finish("running", 10)
    assert kinds(sched.events()) == ["admitted", "expired"]
    assert sched.tick(10**6) == ()
    assert kinds(sched.events()) == ["admitted", "expired"]
    assert sched.inflight("solo") == 0


def test_finish_expires_a_queued_request_before_admitting_it():
    sched = Scheduler(single(concurrency=1))
    sched.submit("running", ["fast"], 1, FAR)
    sched.submit("stale", ["fast"], 1, 5)
    sched.submit("fresh", ["fast"], 1, FAR)
    assert kinds(sched.tick(0)) == ["admitted"]
    events = sched.finish("running", 10)
    assert kinds(events) == ["expired", "admitted"]
    assert [event["request_id"] for event in events] == ["stale", "fresh"]
    assert sched.inflight("solo") == 1


def test_finish_releases_the_slot_and_returns_the_new_admission():
    sched = Scheduler(single(concurrency=1))
    sched.submit("one", ["fast"], 1, FAR)
    sched.submit("two", ["fast"], 1, FAR)
    assert kinds(sched.tick(0)) == ["admitted"]
    assert sched.inflight("solo") == 1
    events = sched.finish("one", 0)
    assert kinds(events) == ["admitted"]
    assert events[0]["request_id"] == "two"
    assert sched.inflight("solo") == 1


def test_finish_returns_an_empty_tuple_when_nothing_is_waiting():
    sched = Scheduler(single(concurrency=1))
    sched.submit("one", ["fast"], 1, FAR)
    sched.tick(0)
    assert sched.finish("one", 0) == ()
    assert sched.inflight("solo") == 0


def test_finish_refuses_an_unknown_request_id():
    sched = Scheduler(single(concurrency=1))
    with pytest.raises(ValueError, match="^invalid scheduler request$"):
        sched.finish("ghost", 0)


def test_finish_refuses_a_request_that_was_never_admitted():
    sched = Scheduler(single(concurrency=1))
    sched.submit("one", ["fast"], 1, FAR)
    sched.submit("two", ["fast"], 1, FAR)
    sched.tick(0)
    with pytest.raises(ValueError, match="^invalid scheduler request$"):
        sched.finish("two", 0)


def test_finish_refuses_a_second_finish():
    sched = Scheduler(single(concurrency=1))
    sched.submit("one", ["fast"], 1, FAR)
    sched.tick(0)
    sched.finish("one", 0)
    with pytest.raises(ValueError, match="^invalid scheduler request$"):
        sched.finish("one", 0)


def test_concurrency_cap_is_never_exceeded():
    sched = Scheduler(single(concurrency=2), max_queue=64)
    for index in range(50):
        sched.submit("ask-%02d" % index, ["fast"], 1, FAR)
    peak = 0
    completed = 0
    running = []
    now = 0
    for _ in range(200):
        if completed >= 50:
            break
        events = sched.tick(now)
        running.extend(event["request_id"] for event in events)
        peak = max(peak, sched.inflight("solo"))
        pending, running = list(running), []
        for request_id in pending:
            running.extend(
                event["request_id"] for event in sched.finish(request_id, now)
            )
            completed += 1
        peak = max(peak, sched.inflight("solo"))
        now += 1
    admitted = [event for event in sched.events() if event["kind"] == "admitted"]
    assert completed == 50
    assert len(admitted) == 50
    assert peak == 2
    assert sched.inflight("solo") == 0
    assert all(event["provider"] == "solo" for event in admitted)


def test_admission_order_follows_submission_order():
    sched = Scheduler(single(concurrency=3))
    for name in ("first", "second", "third"):
        sched.submit(name, ["fast"], 1, FAR)
    events = sched.tick(0)
    assert [event["request_id"] for event in events] == ["first", "second", "third"]


def test_event_stream_is_deterministic_for_the_same_inputs():
    assert drive(scheduler()) == drive(scheduler())


def test_event_stream_is_independent_of_registry_order():
    forward = drive(Scheduler(normalized(), max_queue=16))
    backward = drive(Scheduler(list(reversed(normalized())), max_queue=16))
    assert forward == backward
    assert kinds(forward) == ["expired", "refused", "admitted", "admitted", "admitted"]


def test_events_cannot_be_corrupted_by_a_caller():
    sched = scheduler()
    sched.submit("ask-1", ["fast"], 1, FAR)
    events = sched.tick(0)
    events[0]["kind"] = "expired"
    events[0]["extra"] = True
    stored = sched.events()
    assert kinds(stored) == ["admitted"]
    assert set(stored[0]) == {"seq", "kind", "request_id", "provider", "model"}


def test_events_contain_no_floating_point():
    for event in drive(scheduler()):
        assert type(event["seq"]) is int
        for value in event.values():
            assert value is None or type(value) in (int, str)


def test_queue_is_bounded():
    sched = scheduler(max_queue=2)
    sched.submit("one", ["fast"], 1, FAR)
    sched.submit("two", ["fast"], 1, FAR)
    with pytest.raises(ValueError, match="^scheduler queue is full$"):
        sched.submit("three", ["fast"], 1, FAR)


def test_queue_capacity_frees_when_a_request_is_admitted():
    sched = scheduler(max_queue=1)
    sched.submit("one", ["fast"], 1, FAR)
    with pytest.raises(ValueError, match="^scheduler queue is full$"):
        sched.submit("two", ["fast"], 1, FAR)
    assert kinds(sched.tick(0)) == ["admitted"]
    assert sched.submit("two", ["fast"], 1, FAR) == 2


def test_submit_refuses_a_duplicate_request_id():
    sched = scheduler()
    sched.submit("ask-1", ["fast"], 1, FAR)
    with pytest.raises(ValueError, match="^invalid scheduler request$"):
        sched.submit("ask-1", ["reasoning"], 1, FAR)


def test_submit_refuses_a_duplicate_after_the_request_finished():
    sched = Scheduler(single(concurrency=1))
    sched.submit("ask-1", ["fast"], 1, FAR)
    sched.tick(0)
    sched.finish("ask-1", 0)
    with pytest.raises(ValueError, match="^invalid scheduler request$"):
        sched.submit("ask-1", ["fast"], 1, FAR)


@pytest.mark.parametrize("bad", ["", "UPPER", "-leading", "with space", "a" * 65, 5, None])
def test_submit_refuses_a_non_slug_request_id(bad):
    with pytest.raises(ValueError, match="^invalid scheduler request$"):
        scheduler().submit(bad, ["fast"], 1, FAR)


@pytest.mark.parametrize("bad", [[], ["telepathy"], ["fast", "fast"], "fast", {"fast"}])
def test_submit_refuses_bad_capabilities(bad):
    with pytest.raises(ValueError, match="^invalid scheduler request$"):
        scheduler().submit("ask-1", bad, 1, FAR)


@pytest.mark.parametrize("bad", [0, -1, 1.5, True, "8", 10**10])
def test_submit_refuses_a_bad_context_requirement(bad):
    with pytest.raises(ValueError, match="^invalid scheduler request$"):
        scheduler().submit("ask-1", ["fast"], bad, FAR)


@pytest.mark.parametrize("bad", [0, -1, 1.5, True, "10", None])
def test_submit_refuses_a_non_positive_deadline(bad):
    with pytest.raises(ValueError, match="^invalid scheduler request$"):
        scheduler().submit("ask-1", ["fast"], 1, bad)


@pytest.mark.parametrize("payload", [[], {}, (), None, "providers"])
def test_scheduler_refuses_a_non_registry(payload):
    with pytest.raises(ValueError, match="^invalid provider registry$"):
        Scheduler(payload)


@pytest.mark.parametrize(
    "field,value",
    [("concurrency", 0), ("concurrency", -1), ("concurrency", True), ("concurrency", 1.5),
     ("tier", "edge"), ("id", "UPPER")],
)
def test_scheduler_refuses_a_malformed_provider(field, value):
    payload = registry()
    payload[0][field] = value
    with pytest.raises(ValueError, match="^invalid provider registry$"):
        Scheduler(payload)


def test_scheduler_refuses_an_unknown_provider_key():
    payload = registry()
    payload[0]["endpoint_url"] = "https://example.invalid/v1"
    with pytest.raises(ValueError, match="^invalid provider registry$"):
        Scheduler(payload)


def test_scheduler_refuses_a_duplicate_provider_id():
    payload = registry()
    payload[0]["id"] = "cloud-frontier"
    with pytest.raises(ValueError, match="^invalid provider registry$"):
        Scheduler(payload)


def test_scheduler_refuses_a_duplicate_model_name():
    payload = registry()
    payload[0]["models"][0]["name"] = "astra-small"
    with pytest.raises(ValueError, match="^invalid provider registry$"):
        Scheduler(payload)


def test_scheduler_refuses_a_provider_without_models():
    payload = registry()
    payload[0]["models"] = []
    with pytest.raises(ValueError, match="^invalid provider registry$"):
        Scheduler(payload)


@pytest.mark.parametrize("capabilities", [["telepathy"], ["fast", "fast"], []])
def test_scheduler_refuses_bad_model_capabilities(capabilities):
    payload = registry()
    payload[0]["models"][0]["capabilities"] = capabilities
    with pytest.raises(ValueError, match="^invalid provider registry$"):
        Scheduler(payload)


@pytest.mark.parametrize("bad", [0, -1, 1.5, True, 10**10])
def test_scheduler_refuses_a_bad_context_window(bad):
    payload = registry()
    payload[0]["models"][0]["context_tokens"] = bad
    with pytest.raises(ValueError, match="^invalid provider registry$"):
        Scheduler(payload)


@pytest.mark.parametrize("bad", [-1, 1.5, True, 10**13])
def test_scheduler_refuses_a_bad_cost(bad):
    payload = registry()
    payload[0]["models"][0]["cost_micro_per_1k_output"] = bad
    with pytest.raises(ValueError, match="^invalid provider registry$"):
        Scheduler(payload)


@pytest.mark.parametrize("bad", [0, -1, True, 2.5, "8", 10**7])
def test_scheduler_refuses_a_bad_queue_bound(bad):
    with pytest.raises(ValueError, match="^invalid scheduler request$"):
        scheduler(max_queue=bad)


@pytest.mark.parametrize("bad", [-1, 1.5, True, "0", None])
def test_tick_refuses_a_bad_clock(bad):
    with pytest.raises(ValueError, match="^invalid scheduler clock$"):
        scheduler().tick(bad)


def test_finish_refuses_a_bad_clock_and_keeps_the_slot():
    sched = Scheduler(single(concurrency=1))
    sched.submit("one", ["fast"], 1, FAR)
    sched.tick(0)
    with pytest.raises(ValueError, match="^invalid scheduler clock$"):
        sched.finish("one", -1)
    assert sched.inflight("solo") == 1


def test_inflight_refuses_an_unknown_provider():
    with pytest.raises(ValueError, match="^invalid scheduler provider$"):
        scheduler().inflight("nowhere")


def test_inflight_counts_only_admitted_requests():
    sched = scheduler()
    sched.submit("one", ["fast"], 1, FAR)
    sched.submit("two", ["fast"], 1, FAR)
    sched.tick(0)
    assert sched.inflight("local-ollama") == 1
    sched.finish("one", 0)
    assert sched.inflight("local-ollama") == 0


def test_refusal_never_echoes_the_payload():
    sched = scheduler()
    sched.submit("secret-request-id", ["fast"], 1, FAR)
    with pytest.raises(ValueError) as caught:
        sched.submit("secret-request-id", ["fast"], 1, FAR)
    message = str(caught.value)
    assert "secret-request-id" not in message
    assert "fast" not in message

    with pytest.raises(ValueError) as caught:
        sched.submit("other-request", ["secret-capability"], 1, FAR)
    message = str(caught.value)
    assert "secret-capability" not in message
    assert "other-request" not in message

    with pytest.raises(ValueError) as caught:
        sched.inflight("secret-provider")
    assert "secret-provider" not in str(caught.value)


def test_registry_refusal_never_echoes_the_payload():
    payload = registry()
    payload[0]["id"] = "SECRET-PROVIDER"
    with pytest.raises(ValueError) as caught:
        Scheduler(payload)
    message = str(caught.value)
    assert "SECRET-PROVIDER" not in message
    assert message == REGISTRY_REFUSAL


def test_validate_event_accepts_every_emitted_event():
    events = drive(scheduler())
    assert [validate_event(event) for event in events] == list(events)


def test_validate_event_refuses_an_unknown_key():
    event = dict(drive(scheduler())[0])
    event["cost_micro"] = 0
    with pytest.raises(ValueError, match="^invalid m4 event$"):
        validate_event(event)


def test_validate_event_refuses_a_missing_key():
    event = dict(drive(scheduler())[0])
    del event["model"]
    with pytest.raises(ValueError, match="^invalid m4 event$"):
        validate_event(event)


def test_validate_event_refuses_admitted_without_a_provider():
    event = [item for item in drive(scheduler()) if item["kind"] == "admitted"][0]
    event = dict(event)
    event["provider"] = None
    with pytest.raises(ValueError, match="^invalid m4 event$"):
        validate_event(event)


def test_validate_event_refuses_provider_on_a_non_admitted_event():
    event = [item for item in drive(scheduler()) if item["kind"] == "refused"][0]
    event = dict(event)
    event["provider"] = "cloud-frontier"
    with pytest.raises(ValueError, match="^invalid m4 event$"):
        validate_event(event)


def test_validate_event_refuses_a_boolean_seq():
    event = dict(drive(scheduler())[0])
    event["seq"] = True
    with pytest.raises(ValueError, match="^invalid m4 event$"):
        validate_event(event)


def test_validate_event_refuses_an_unknown_kind():
    event = dict(drive(scheduler())[0])
    event["kind"] = "queued"
    with pytest.raises(ValueError, match="^invalid m4 event$"):
        validate_event(event)


def test_module_imports_no_provider_or_application_module():
    """The scheduler must stay a leaf: no client library, no service seam, no storage."""
    source = pathlib.Path("agora/scheduling.py").read_text()
    forbidden = ("httpx", "openai", "anthropic", "agora.service", "agora.llm",
                 "agora.storage", "dotenv", "sqlite3")
    assert not [name for name in forbidden if name in source]


def test_module_never_reads_a_clock_or_spawns_a_thread():
    """Time is an argument. No clock read, no sleep and no thread can be hidden here."""
    source = pathlib.Path("agora/scheduling.py").read_text()
    forbidden = ("import time", "time.time", "time.monotonic", "time.sleep",
                 "monotonic(", "datetime", "threading", "asyncio", "multiprocessing")
    assert not [token for token in forbidden if token in source]


def test_module_import_has_no_side_effects():
    result = subprocess.run(
        [sys.executable, "-c",
         "import agora.scheduling as s; print(s.VERSION)"],
        capture_output=True, text=True,
    )
    assert result.returncode == 0
    assert result.stdout.strip() == VERSION
    assert result.stderr == ""
