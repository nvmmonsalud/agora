"""The M4 property the milestone actually names: reconnect never buys twice.

M4.2 and M4.3 were built in parallel against a frozen contract, so each was verified
only against itself. This module is the cross-check: it drives the real scheduler and
feeds the real event stream to the real resumable consumer, and counts transport calls
across a simulated disconnect.

Neither module may be trusted to validate the other. If the producer emits an event the
consumer refuses, that is a contract defect and this test is where it surfaces.
"""

import pytest

from agora.registry import validate_registry
from agora.resumable import PaidSubmissionLedger, observe, resume
from agora.scheduling import Scheduler


def providers():
    return validate_registry(
        [
            {
                "id": "local-ollama",
                "tier": "local",
                "concurrency": 1,
                "models": [
                    {
                        "name": "nano",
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
                        "name": "large",
                        "capabilities": ["fast", "reasoning"],
                        "context_tokens": 1000000,
                        "cost_micro_per_1k_input": 3000,
                        "cost_micro_per_1k_output": 9000,
                    }
                ],
            },
        ]
    )


class Transport:
    """A fake paid transport. The count is the observable that matters."""

    def __init__(self):
        self.seen = []

    def __call__(self, event):
        self.seen.append(event["seq"])
        return {"seq": event["seq"], "answer": "synthetic"}

    @property
    def calls(self):
        return len(self.seen)


def drive():
    """Run a scheduler to exhaustion and return its complete event stream."""
    scheduler = Scheduler(providers(), max_queue=8)
    scheduler.submit("first", ["fast"], 1000, 10_000)
    scheduler.submit("second", ["fast"], 1000, 10_000)
    scheduler.submit("third", ["reasoning"], 1000, 10_000)
    scheduler.submit("never-served", ["vision"], 1000, 10_000)

    events = list(scheduler.tick(0))
    for request in ("first", "second", "third"):
        events.extend(scheduler.finish(request, 1))
    events.extend(scheduler.tick(20_000))
    return tuple(events)


def test_scheduler_events_are_accepted_by_the_consumer():
    """The composition check: every produced event validates at the boundary."""
    events = drive()
    accepted = resume(events, 0)
    assert accepted == events


def test_stream_is_contiguous_from_one():
    events = drive()
    assert [event["seq"] for event in events] == list(range(1, len(events) + 1))


def test_the_stream_carries_every_kind_the_contract_defines():
    """All three kinds in one stream, and the consumer accepts the mixture."""
    scheduler = Scheduler(providers(), max_queue=4)
    scheduler.submit("on-time", ["fast"], 1000, 1_000)
    scheduler.submit("too-late", ["fast"], 1000, 1)
    scheduler.submit("impossible", ["vision"], 1000, 1_000)
    events = scheduler.tick(1)
    kinds = [event["kind"] for event in events]
    assert set(kinds) == {"admitted", "expired", "refused"}
    assert resume(events, 0) == events


def test_first_pass_pays_only_for_admitted_events():
    events = drive()
    transport = Transport()
    delivered, cursor = observe(events, 0, PaidSubmissionLedger(), transport)
    admitted = [event for event in events if event["kind"] == "admitted"]
    assert transport.calls == len(admitted)
    assert cursor == len(events)
    assert delivered == events


def test_reconnect_from_zero_never_pays_twice():
    """The milestone's own words: resumable observation without duplicate paid work."""
    events = drive()
    transport = Transport()
    ledger = PaidSubmissionLedger()

    observe(events, 0, ledger, transport)
    after_first = transport.calls

    # Simulate a client that lost its position and replayed the whole stream, then a
    # client that resumed from its stored cursor, then one that resumes past the tail.
    observe(events, 0, ledger, transport)
    observe(events, after_first, ledger, transport)
    observe(events, len(events) + 50, ledger, transport)

    assert transport.calls == after_first


def test_partial_observation_then_resume_delivers_only_the_tail():
    events = drive()
    transport = Transport()
    ledger = PaidSubmissionLedger()
    midpoint = len(events) // 2

    head, cursor = observe(events, 0, ledger, transport)
    paid_head = transport.calls
    # Rewind the client to the midpoint, as a client that persisted a stale cursor would.
    stale = observe(events, midpoint, ledger, transport)[0]
    stale_admitted = [event for event in stale if event["kind"] == "admitted"]

    assert cursor == len(events)
    assert all(event["seq"] > midpoint for event in stale)
    # Only admitted events past the midpoint that were not already paid can add a call.
    already_paid = {event["seq"] for event in head if event["kind"] == "admitted"}
    expected_new = [event for event in stale_admitted
                    if event["seq"] not in already_paid]
    assert transport.calls == paid_head + len(expected_new)


def test_expired_requests_are_observed_but_never_paid():
    scheduler = Scheduler(providers(), max_queue=2)
    scheduler.submit("late", ["fast"], 1000, 5)
    events = scheduler.tick(10)
    assert [event["kind"] for event in events] == ["expired"]

    transport = Transport()
    observe(events, 0, PaidSubmissionLedger(), transport)
    assert transport.calls == 0


def test_refused_requests_are_observed_but_never_paid():
    scheduler = Scheduler(providers(), max_queue=2)
    scheduler.submit("impossible", ["vision"], 1000, 10_000)
    events = scheduler.tick(0)
    assert [event["kind"] for event in events] == ["refused"]

    transport = Transport()
    observe(events, 0, PaidSubmissionLedger(), transport)
    assert transport.calls == 0


def test_concurrency_is_respected_across_a_full_drive():
    """No provider may exceed its declared concurrency while the stream is produced."""
    scheduler = Scheduler(providers(), max_queue=16)
    for index in range(12):
        scheduler.submit(f"job-{index}", ["fast"], 1000, 10_000)
    events = list(scheduler.tick(0))
    admitted = [event for event in events if event["kind"] == "admitted"]
    per_provider = {}
    for event in admitted:
        per_provider[event["provider"]] = per_provider.get(event["provider"], 0) + 1
    assert per_provider.get("local-ollama", 0) <= 1
    assert per_provider.get("cloud-frontier", 0) <= 2
    assert len(admitted) == 3


def test_a_symbolic_transport_failure_is_never_retried_on_replay():
    """A possibly-charged call must not be re-attempted after it raised."""
    events = drive()
    ledger = PaidSubmissionLedger()
    attempts = []

    def failing(event):
        attempts.append(event["seq"])
        raise RuntimeError("transport failed")

    with pytest.raises(RuntimeError):
        observe(events, 0, ledger, failing)
    with pytest.raises(RuntimeError):
        observe(events, 0, ledger, failing)
    assert attempts == [attempts[0]]
