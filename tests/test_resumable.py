"""Deterministic tests for resumable observation and the paid-submission ledger.

No provider, credential, network, clock, thread or database is involved. Every stream is
a literal tuple and every transport is a counting fake, so the number of transport calls
is the observable: a resume path that pays twice fails here.
"""

import ast
import pathlib
import subprocess
import sys

import pytest

from agora.resumable import (
    ADMITTED,
    KINDS,
    VERSION,
    PaidSubmissionLedger,
    observe,
    resume,
)


REFUSAL = "invalid m4 event"


def event(seq, kind=ADMITTED, request_id=None, provider="prov-a", model="model-a"):
    return {
        "seq": seq,
        "kind": kind,
        "request_id": f"request-{seq}" if request_id is None else request_id,
        "provider": provider,
        "model": model,
    }


def stream():
    """One admitted, one expired, one admitted, one refused, one admitted: three pays."""
    return (
        event(1),
        event(2, "expired", provider=None, model=None),
        event(3, request_id="request-3", provider="prov-b", model="model-b"),
        event(4, "refused", provider=None, model=None),
        event(5, request_id="request-1", provider="prov-a", model="model-a"),
    )


def recorder(sent):
    def transport(item):
        sent.append(item["seq"])
        return {"ok": item["seq"]}

    return transport


def refused(call):
    with pytest.raises(ValueError) as caught:
        call()
    assert str(caught.value) == REFUSAL


# ---------------------------------------------------------------------------
# resume: versioning, filtering, and the cursor
# ---------------------------------------------------------------------------


def test_version_is_pinned():
    assert VERSION == "agora-m4-resumable-1"


def test_kind_vocabulary_is_the_frozen_one():
    assert KINDS == ("admitted", "expired", "refused")


def test_resume_returns_the_whole_stream_from_zero():
    assert [item["seq"] for item in resume(stream(), 0)] == [1, 2, 3, 4, 5]


def test_resume_returns_a_tuple_of_plain_events():
    delivered = resume(stream(), 0)
    assert type(delivered) is tuple
    assert all(type(item) is dict for item in delivered)
    assert all(set(item) == {"seq", "kind", "request_id", "provider", "model"}
               for item in delivered)


def test_resume_filters_to_events_after_the_cursor():
    assert [item["seq"] for item in resume(stream(), 3)] == [4, 5]


def test_resume_from_the_last_seq_is_empty():
    assert resume(stream(), 5) == ()


def test_resume_beyond_the_last_seq_is_empty():
    assert resume(stream(), 99) == ()


def test_resume_accepts_an_empty_stream():
    assert resume((), 0) == ()


def test_resume_accepts_a_list_stream():
    assert [item["seq"] for item in resume(list(stream()), 2)] == [3, 4, 5]


def test_resume_is_repeatable_and_keeps_no_state():
    first = resume(stream(), 2)
    second = resume(stream(), 2)
    assert first == second


def test_resume_accepts_a_contiguous_slice_that_starts_above_one():
    """A window that begins mid-stream is contiguous, not gappy."""
    assert [item["seq"] for item in resume(tuple(stream())[2:], 0)] == [3, 4, 5]


def test_resume_delivers_non_admitted_events():
    kinds = [item["kind"] for item in resume(stream(), 0)]
    assert kinds == ["admitted", "expired", "admitted", "refused", "admitted"]


# ---------------------------------------------------------------------------
# resume: malformed streams
# ---------------------------------------------------------------------------


def test_resume_refuses_a_gap_in_seq():
    events = (event(1), event(3))
    refused(lambda: resume(events, 0))


def test_resume_refuses_an_out_of_order_seq():
    events = (event(2), event(1))
    refused(lambda: resume(events, 0))


def test_resume_refuses_a_repeated_seq():
    events = (event(1), event(1))
    refused(lambda: resume(events, 0))


def test_resume_refuses_a_decreasing_step_by_one():
    events = (event(1), event(2), event(1))
    refused(lambda: resume(events, 0))


def test_resume_refuses_an_extra_key():
    payload = event(1)
    payload["note"] = "do-not-echo-this"
    refused(lambda: resume((payload,), 0))


def test_resume_refuses_a_missing_key():
    payload = event(1)
    del payload["provider"]
    refused(lambda: resume((payload,), 0))


def test_resume_refuses_a_non_dict_event():
    refused(lambda: resume((("seq", 1),), 0))


def test_resume_refuses_a_stream_that_is_not_a_sequence():
    refused(lambda: resume(None, 0))
    refused(lambda: resume({"seq": 1}, 0))
    refused(lambda: resume("event", 0))


@pytest.mark.parametrize("bad", [0, -1, True, 1.5, "1", None])
def test_resume_refuses_a_bad_seq(bad):
    refused(lambda: resume((event(1), {**event(2), "seq": bad}), 0))


def test_resume_refuses_a_zero_seq_at_the_start():
    refused(lambda: resume((event(0), event(1)), 0))


@pytest.mark.parametrize("bad", ["admit", "ADMITTED", "", None, 3])
def test_resume_refuses_an_unknown_kind(bad):
    refused(lambda: resume((event(1, kind=bad, provider=None, model=None),), 0))


@pytest.mark.parametrize("bad", ["Bad", "", "-leading", "has space", "a" * 65, 7, None])
def test_resume_refuses_a_bad_request_id(bad):
    refused(lambda: resume(({**event(1), "request_id": bad},), 0))


def test_resume_refuses_a_provider_on_an_expired_event():
    refused(lambda: resume((event(1, "expired", provider="prov-a", model=None),), 0))


def test_resume_refuses_a_model_on_a_refused_event():
    refused(lambda: resume((event(1, "refused", provider=None, model="model-a"),), 0))


def test_resume_refuses_a_missing_provider_on_an_admitted_event():
    refused(lambda: resume((event(1, provider=None),), 0))


def test_resume_refuses_a_missing_model_on_an_admitted_event():
    refused(lambda: resume((event(1, model=None),), 0))


@pytest.mark.parametrize("bad", ["", 5, [], {}, True])
def test_resume_refuses_a_non_string_provider(bad):
    refused(lambda: resume(({**event(1), "provider": bad},), 0))


@pytest.mark.parametrize("bad", ["", 5, [], {}, False])
def test_resume_refuses_a_non_string_model(bad):
    refused(lambda: resume(({**event(1), "model": bad},), 0))


@pytest.mark.parametrize("bad", [-1, True, 1.0, "3", None, (3,)])
def test_resume_refuses_a_bad_cursor(bad):
    refused(lambda: resume(stream(), bad))


def test_resume_validates_events_the_cursor_would_skip():
    """A malformed event behind the cursor is still a refusal: the stream is broken."""
    payload = {**event(2), "provider": None}
    refused(lambda: resume((event(1), payload), 99))


def test_resume_refusal_is_generic():
    payload = event(1)
    payload["note"] = "extra"
    with pytest.raises(ValueError) as caught:
        resume((payload,), 0)
    assert str(caught.value) == REFUSAL


def test_refusal_never_echoes_the_payload():
    payload = event(
        1,
        "expired",
        request_id="secret-request-id",
        provider="secret-provider-id",
        model="secret-model-name",
    )
    with pytest.raises(ValueError) as caught:
        resume((payload,), 0)
    message = str(caught.value)
    assert "secret-request-id" not in message
    assert "secret-provider-id" not in message
    assert "secret-model-name" not in message


# ---------------------------------------------------------------------------
# PaidSubmissionLedger
# ---------------------------------------------------------------------------


def test_ledger_calls_the_transport_once_per_distinct_key():
    ledger = PaidSubmissionLedger()
    sent = []
    for key in ("one", "two", "one", "three", "two"):
        ledger.submit(key, lambda: sent.append(key) or key)
    assert ledger.calls == 3
    assert sent == ["one", "two", "three"]


def test_ledger_returns_the_first_result_without_calling_again():
    ledger = PaidSubmissionLedger()
    sent = []

    def transport():
        sent.append(len(sent))
        return "first"

    assert ledger.submit("key", transport) == "first"
    assert ledger.submit("key", lambda: "second") == "first"
    assert sent == [0]
    assert ledger.calls == 1


def test_ledger_remembers_a_none_result_as_a_result():
    """A paid call that legitimately returns None must still be a finished submission."""
    ledger = PaidSubmissionLedger()
    assert ledger.submit("key", lambda: None) is None
    assert ledger.submit("key", lambda: 1 / 0) is None
    assert ledger.calls == 1


def test_ledger_counts_actual_transport_calls():
    ledger = PaidSubmissionLedger()
    assert ledger.calls == 0
    ledger.submit("a", lambda: 1)
    ledger.submit("b", lambda: 2)
    assert ledger.calls == 2
    assert type(ledger.calls) is int


def test_ledger_keys_are_in_consumption_order():
    ledger = PaidSubmissionLedger()
    for key in ("c", "a", "b"):
        ledger.submit(key, lambda: key)
    assert ledger.keys() == ("c", "a", "b")
    assert type(ledger.keys()) is tuple


def test_ledger_keys_do_not_repeat_on_resubmission():
    ledger = PaidSubmissionLedger()
    ledger.submit("key", lambda: 1)
    ledger.submit("key", lambda: 2)
    assert ledger.keys() == ("key",)


def test_ledger_does_not_retry_a_failed_submission():
    ledger = PaidSubmissionLedger()
    sent = []

    def transport():
        sent.append("call")
        raise RuntimeError("provider refused")

    with pytest.raises(RuntimeError, match="provider refused"):
        ledger.submit("key", transport)
    with pytest.raises(RuntimeError, match="provider refused"):
        ledger.submit("key", transport)
    assert sent == ["call"]
    assert ledger.calls == 1
    assert ledger.keys() == ("key",)


def test_ledger_separates_distinct_keys_that_look_alike():
    ledger = PaidSubmissionLedger()
    ledger.submit("1", lambda: "a")
    ledger.submit("01", lambda: "b")
    assert ledger.keys() == ("1", "01")
    assert ledger.calls == 2


@pytest.mark.parametrize("bad", ["", 1, None, True, ("key",)])
def test_ledger_refuses_a_bad_key(bad):
    refused(lambda: PaidSubmissionLedger().submit(bad, lambda: 1))


@pytest.mark.parametrize("bad", [None, 1, "transport", {}])
def test_ledger_refuses_a_non_callable_transport(bad):
    refused(lambda: PaidSubmissionLedger().submit("key", bad))


def test_ledger_refuses_before_counting_a_call():
    ledger = PaidSubmissionLedger()
    refused(lambda: ledger.submit("key", None))
    assert ledger.calls == 0
    assert ledger.keys() == ()


def test_ledger_refusal_never_echoes_the_key():
    with pytest.raises(ValueError) as caught:
        PaidSubmissionLedger().submit(31415926, lambda: 1)
    assert "31415926" not in str(caught.value)
    assert str(caught.value) == REFUSAL


# ---------------------------------------------------------------------------
# observe: the disconnect/reconnect property
# ---------------------------------------------------------------------------


def test_observe_delivers_every_event_and_moves_the_cursor():
    ledger = PaidSubmissionLedger()
    sent = []
    delivered, cursor = observe(stream(), 0, ledger, recorder(sent))
    assert [item["seq"] for item in delivered] == [1, 2, 3, 4, 5]
    assert cursor == 5
    assert sent == [1, 3, 5]


def test_observe_submits_admitted_events_only():
    ledger = PaidSubmissionLedger()
    sent = []
    observe(stream(), 0, ledger, recorder(sent))
    assert ledger.keys() == ("1", "3", "5")
    assert ledger.calls == 3
    assert sent == [1, 3, 5]


def test_observe_transport_receives_the_whole_event():
    ledger = PaidSubmissionLedger()
    seen = []
    observe(stream(), 0, ledger, seen.append)
    assert [item["seq"] for item in seen] == [1, 3, 5]
    assert all(item["kind"] == ADMITTED for item in seen)
    assert [item["provider"] for item in seen] == ["prov-a", "prov-b", "prov-a"]


def test_observe_disconnect_and_reconnect_never_duplicates_paid_work():
    """The M4.3 acceptance property: one transport call per distinct admitted event."""
    events = stream()
    ledger = PaidSubmissionLedger()
    sent = []
    transport = recorder(sent)

    delivered, cursor = observe(events, 0, ledger, transport)
    assert cursor == 5
    assert ledger.calls == 3

    # Reconnect from the beginning of the stream: everything is re-delivered, nothing
    # is re-paid.
    again, same_cursor = observe(events, 0, ledger, transport)
    assert [item["seq"] for item in again] == [item["seq"] for item in delivered]
    assert same_cursor == 5
    assert ledger.calls == 3

    # Reconnect from the last observed position: only the tail is delivered.
    tail, tail_cursor = observe(events, 3, ledger, transport)
    assert [item["seq"] for item in tail] == [4, 5]
    assert tail_cursor == 5
    assert ledger.calls == 3

    assert sent == [1, 3, 5]
    assert ledger.calls == sum(1 for item in events if item["kind"] == ADMITTED) == 3


def test_observe_resumes_from_an_intermediate_cursor_after_a_drop():
    ledger = PaidSubmissionLedger()
    sent = []
    transport = recorder(sent)
    first, cursor = observe(stream(), 0, ledger, transport)
    assert cursor == 5
    # A caller that lost its cursor replays the tail only.
    tail, cursor = observe(stream(), 3, ledger, transport)
    assert [item["seq"] for item in tail] == [4, 5]
    assert cursor == 5
    assert [item["seq"] for item in first] + [item["seq"] for item in tail] == [1, 2, 3, 4, 5, 4, 5]
    assert ledger.calls == 3


def test_observe_with_nothing_new_keeps_the_cursor_and_pays_nothing():
    ledger = PaidSubmissionLedger()
    sent = []
    delivered, cursor = observe(stream(), 5, ledger, recorder(sent))
    assert delivered == ()
    assert cursor == 5
    assert ledger.calls == 0
    assert sent == []


def test_observe_from_an_empty_stream_keeps_the_cursor():
    ledger = PaidSubmissionLedger()
    delivered, cursor = observe((), 4, ledger, lambda item: 1)
    assert delivered == ()
    assert cursor == 4
    assert ledger.calls == 0


def test_observe_delivers_a_stream_of_only_expiries_without_paying():
    ledger = PaidSubmissionLedger()
    sent = []
    events = (
        event(1, "expired", provider=None, model=None),
        event(2, "refused", provider=None, model=None),
    )
    delivered, cursor = observe(events, 0, ledger, recorder(sent))
    assert [item["seq"] for item in delivered] == [1, 2]
    assert cursor == 2
    assert ledger.calls == 0
    assert sent == []


def test_observe_keys_by_seq_not_by_request_id():
    """One request can produce several events, so the position is the idempotency key."""
    ledger = PaidSubmissionLedger()
    sent = []
    events = (
        event(1, request_id="same-request", provider="prov-a"),
        event(2, request_id="same-request", provider="prov-b"),
    )
    observe(events, 0, ledger, recorder(sent))
    assert sent == [1, 2]
    assert ledger.keys() == ("1", "2")


def test_observe_reuses_a_caller_supplied_ledger_across_streams():
    """The ledger, not the cursor, is what survives a reconnect."""
    ledger = PaidSubmissionLedger()
    sent = []
    first, _ = observe(stream(), 0, ledger, recorder(sent))
    other = (event(1, request_id="other", provider="prov-c"),)
    second, cursor = observe(other, 0, ledger, recorder(sent))
    assert [item["seq"] for item in first] == [1, 2, 3, 4, 5]
    assert [item["seq"] for item in second] == [1]
    assert cursor == 1
    assert sent == [1, 3, 5]
    assert ledger.calls == 3


def test_observe_refuses_a_malformed_stream_without_paying():
    ledger = PaidSubmissionLedger()
    sent = []
    events = (event(1), event(2), event(4))
    with pytest.raises(ValueError) as caught:
        observe(events, 0, ledger, recorder(sent))
    assert str(caught.value) == REFUSAL
    assert ledger.calls == 0
    assert ledger.keys() == ()
    assert sent == []


@pytest.mark.parametrize("bad", [None, object(), "ledger", {}])
def test_observe_refuses_a_non_ledger(bad):
    refused(lambda: observe(stream(), 0, bad, lambda item: 1))


@pytest.mark.parametrize("bad", [None, 1, "transport", {}])
def test_observe_refuses_a_non_callable_transport(bad):
    refused(lambda: observe(stream(), 0, PaidSubmissionLedger(), bad))


def test_observe_refuses_a_bad_cursor_before_paying():
    ledger = PaidSubmissionLedger()
    refused(lambda: observe(stream(), -1, ledger, lambda item: 1))
    assert ledger.calls == 0


# ---------------------------------------------------------------------------
# module hygiene
# ---------------------------------------------------------------------------


def test_module_imports_only_the_standard_library_leaf():
    tree = ast.parse(pathlib.Path("agora/resumable.py").read_text())
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.add(node.module or "")
    assert imported == {"re"}


def test_module_names_no_provider_application_storage_or_clock_dependency():
    source = pathlib.Path("agora/resumable.py").read_text()
    forbidden = (
        "httpx", "openai", "anthropic", "requests", "agora.service", "agora.llm",
        "agora.storage", "sqlite3", "dotenv", "threading", "multiprocessing",
        "subprocess", "asyncio", "socket", "time.", "sleep(", "datetime",
    )
    assert not [name for name in forbidden if name in source]


def test_module_has_no_module_level_mutable_state():
    """Two independent resumes and ledgers must not influence each other."""
    import agora.resumable as module

    names = {name for name in vars(module) if not name.startswith("__")}
    assert not [name for name in names
                if type(vars(module)[name]) in (dict, list, set) and name.isupper()]


def test_module_import_has_no_side_effects():
    result = subprocess.run(
        [sys.executable, "-c", "import agora.resumable as r; print(r.VERSION)"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert result.stdout.strip() == VERSION
    assert result.stderr == ""
