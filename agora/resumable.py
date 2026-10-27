"""Resumable observation of a frozen M4 event stream without duplicate paid work.

M4.3 of the resilient hybrid council milestone. This module consumes the event shape
frozen in ``docs/plans/2026-10-27-m4-event-contract.md`` and protects one property:
however often a caller disconnects and reconnects, each admitted event reaches the
transport exactly once. The observable is the transport call count and the tests assert
on it directly, because a "resumed" stream that pays twice is worse than no resume at all.

Standalone and pure: no client, no credential load, no storage, no production service, no
clock read, no thread, no I/O at import. It is not wired into the production council.

What this module does not say. A stream that resumes cleanly is not evidence about
latency, answer quality or cost, and passing these tests does not clear M4, which stays
on hold. It moves events and counts calls; it measures nothing else.

Two call shapes, deliberately different:

- ``PaidSubmissionLedger.submit(key, transport)`` takes a zero-argument transport: the
  caller already knows what it is paying for and binds the event itself. The ledger owns
  exactly one thing, the idempotency key.
- ``observe(events, cursor, ledger, transport)`` takes a transport that receives each
  admitted event, because that is the layer where the event is known.
"""

import re


VERSION = "agora-m4-resumable-1"

# Frozen by the event contract. An unknown key is refused rather than carried along,
# because a field this module ignores is a field the producer thinks it delivered.
EVENT_KEYS = frozenset({"seq", "kind", "request_id", "provider", "model"})
ADMITTED = "admitted"
KINDS = (ADMITTED, "expired", "refused")

_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")


def _fail():
    # One message for every misuse. A caller learns that the stream, the cursor or the
    # submission is invalid; it does not learn which event, provider or key said so.
    raise ValueError("invalid m4 event") from None


def _slug(value):
    return type(value) is str and bool(_SLUG_RE.match(value))


def _seq(value):
    return type(value) is int and not isinstance(value, bool) and value >= 1


def _label(value):
    # A provider or model id has to name something. An empty string is a str, but it is
    # not an identification, so it is refused as a malformed event rather than paid for.
    return type(value) is str and value != ""


def _event(raw):
    """Validate one event against the frozen contract and return a plain copy."""
    if type(raw) is not dict or set(raw) != EVENT_KEYS:
        _fail()
    seq = raw["seq"]
    if not _seq(seq):
        _fail()
    kind = raw["kind"]
    if type(kind) is not str or kind not in KINDS:
        _fail()
    if not _slug(raw["request_id"]):
        _fail()
    provider = raw["provider"]
    model = raw["model"]
    for value in (provider, model):
        if value is not None and not _label(value):
            _fail()
    # Cross-field rule: only an admission names a provider and a model, and an admission
    # always names both. Half an admission cannot be scheduled or attributed.
    if (kind == ADMITTED) != (provider is not None):
        _fail()
    if (kind == ADMITTED) != (model is not None):
        _fail()
    return {
        "seq": seq,
        "kind": kind,
        "request_id": raw["request_id"],
        "provider": provider,
        "model": model,
    }


def resume(events, cursor):
    """Return the validated events with ``seq > cursor``, in stream order.

    The whole stream is validated, including the events the cursor skips: a malformed
    event is a refusal even when it is behind the caller. ``seq`` must rise by exactly one
    per event, so a gap, a repeat and a step backwards are all refusals; a stream slice
    that legitimately starts above 1 is not a gap, because the run is still contiguous
    inside the slice it was given.

    A cursor at or beyond the last ``seq`` yields an empty tuple: catching up on nothing
    is an answer, not an error. Resuming twice from the same cursor yields the same answer;
    this function keeps no state between calls.
    """
    if type(cursor) is not int or isinstance(cursor, bool) or cursor < 0:
        _fail()
    if type(events) is not tuple and type(events) is not list:
        _fail()
    kept = []
    previous = None
    for raw in events:
        event = _event(raw)
        if previous is not None and event["seq"] != previous + 1:
            _fail()
        previous = event["seq"]
        if event["seq"] > cursor:
            kept.append(event)
    return tuple(kept)


class PaidSubmissionLedger:
    """Idempotency guard for paid submissions, keyed by the caller's key.

    The first ``submit`` for a key calls the transport and remembers its result; every
    later ``submit`` for that key returns the remembered result and does not touch the
    transport. That is the entire guarantee, and ``calls`` is how a caller checks it.

    A key is consumed before the transport runs. If the transport raises, the failure is
    remembered and re-raised on every later submit for that key: a submission that may
    already have been charged must never be attempted twice, and a silent second attempt
    is the duplicate paid work this class exists to prevent.
    """

    def __init__(self):
        self._entries = {}
        self._order = []
        self._calls = 0

    @property
    def calls(self):
        """Number of transport invocations actually made."""
        return self._calls

    def keys(self):
        """Consumed keys in consumption order."""
        return tuple(self._order)

    def submit(self, key, transport):
        """Return this key's first result, calling ``transport()`` at most once."""
        if type(key) is not str or not key:
            _fail()
        if not callable(transport):
            _fail()
        if key in self._entries:
            return self._replay(key)
        self._order.append(key)
        self._calls += 1
        try:
            result = transport()
        except BaseException as error:
            self._entries[key] = (False, error)
            raise
        self._entries[key] = (True, result)
        return result

    def _replay(self, key):
        ok, value = self._entries[key]
        if not ok:
            raise value
        return value


def _submission_key(seq):
    # The ledger key is the event position, as text, because a key must be a non-empty
    # str. Keying by seq - not by request id - is what makes a re-delivered event free
    # even when one request produces several events.
    return str(seq)


def observe(events, cursor, ledger, transport):
    """Resume, deliver every event, and pay at most once per admitted event.

    Returns ``(delivered_events, new_cursor)``. Non-admission events are delivered and
    never submitted: an expiry or a refusal is news, not a paid call. The new cursor is
    the last delivered ``seq``, or the cursor unchanged when there was nothing new, so a
    caller that persists it resumes exactly once per event.
    """
    if not isinstance(ledger, PaidSubmissionLedger):
        _fail()
    if not callable(transport):
        _fail()
    delivered = resume(events, cursor)
    for event in delivered:
        if event["kind"] == ADMITTED:
            ledger.submit(_submission_key(event["seq"]), lambda e=event: transport(e))
    new_cursor = delivered[-1]["seq"] if delivered else cursor
    return delivered, new_cursor
