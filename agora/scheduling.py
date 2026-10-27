"""Deterministic single-threaded scheduler for the M4 event stream.

Time arrives as integer monotonic nanoseconds from the caller. This module never
reads a clock, never sleeps and never spawns a thread, so a transition sequence is
reproducible from the same call sequence. Concurrency limits come from the
registry provider records; each admitted request holds one slot until ``finish``.

The event dicts it emits are the frozen M4 contract owned by
``docs/plans/2026-10-27-m4-event-contract.md``. Nothing here is wired into the
production council, and nothing here measures latency, quality or cost: moving
events between queue and provider slots says nothing about whether a hybrid
council is better, faster or cheaper. The M4 hold stands.
"""

import re

from agora.registry import CAPABILITIES, TIERS


VERSION = "agora-m4-scheduling-1"

EVENT_KEYS = frozenset({"seq", "kind", "request_id", "provider", "model"})
EVENT_KINDS = frozenset({"admitted", "expired", "refused"})

PROVIDER_KEYS = frozenset({"id", "tier", "concurrency", "models"})
MODEL_KEYS = frozenset(
    {
        "name",
        "capabilities",
        "context_tokens",
        "cost_micro_per_1k_input",
        "cost_micro_per_1k_output",
    }
)

# Generic refusals. None of these messages may echo a request id, a provider id or
# a capability name, because a caller learns only that its input was invalid.
REFUSAL = "invalid scheduler request"
CLOCK_REFUSAL = "invalid scheduler clock"
PROVIDER_REFUSAL = "invalid scheduler provider"
REGISTRY_REFUSAL = "invalid provider registry"
EVENT_REFUSAL = "invalid m4 event"
QUEUE_FULL = "scheduler queue is full"

_MAX_CONCURRENCY = 10**4
_MAX_CONTEXT_TOKENS = 10**9
_MAX_COST_MICRO = 10**12
_MAX_QUEUE = 10**6

_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")


def _fail():
    raise ValueError(REFUSAL) from None


def _fail_clock():
    raise ValueError(CLOCK_REFUSAL) from None


def _fail_registry():
    raise ValueError(REGISTRY_REFUSAL) from None


def _fail_event():
    raise ValueError(EVENT_REFUSAL) from None


def _slug(value):
    return type(value) is str and bool(_SLUG_RE.match(value))


def _integer(value, low, high=None):
    if type(value) is not int or isinstance(value, bool) or value < low:
        return False
    return high is None or value <= high


def _capability_tuple(value, fail):
    if type(value) not in (list, tuple) or not value:
        fail()
    if not all(type(item) is str and item in CAPABILITIES for item in value):
        fail()
    if len(set(value)) != len(value):
        fail()
    return tuple(sorted(value))


def _validate_providers(providers):
    """Return the registry as normalized providers, or refuse generically.

    Both the raw records a caller writes and the normalized records
    ``agora.registry.validate_registry`` returns are accepted, because they carry
    the same key set and differ only in list versus tuple containers.
    """
    if type(providers) not in (list, tuple) or not providers:
        _fail_registry()
    normalized = []
    seen_providers = set()
    seen_models = set()
    for raw in providers:
        if type(raw) is not dict or set(raw) != PROVIDER_KEYS:
            _fail_registry()
        provider_id = raw["id"]
        if not _slug(provider_id) or provider_id in seen_providers:
            _fail_registry()
        seen_providers.add(provider_id)
        if raw["tier"] not in TIERS:
            _fail_registry()
        if not _integer(raw["concurrency"], 1, _MAX_CONCURRENCY):
            _fail_registry()
        models = raw["models"]
        if type(models) not in (list, tuple) or not models:
            _fail_registry()
        normalized_models = []
        for model in models:
            if type(model) is not dict or set(model) != MODEL_KEYS:
                _fail_registry()
            name = model["name"]
            if not _slug(name) or name in seen_models:
                _fail_registry()
            seen_models.add(name)
            if not _integer(model["context_tokens"], 1, _MAX_CONTEXT_TOKENS):
                _fail_registry()
            cost_in = model["cost_micro_per_1k_input"]
            cost_out = model["cost_micro_per_1k_output"]
            if not _integer(cost_in, 0, _MAX_COST_MICRO) or not _integer(
                cost_out, 0, _MAX_COST_MICRO
            ):
                _fail_registry()
            normalized_models.append(
                {
                    "name": name,
                    "capabilities": _capability_tuple(
                        model["capabilities"], _fail_registry
                    ),
                    "context_tokens": model["context_tokens"],
                    "cost_micro_per_1k_input": cost_in,
                    "cost_micro_per_1k_output": cost_out,
                }
            )
        normalized.append(
            {
                "id": provider_id,
                "tier": raw["tier"],
                "concurrency": raw["concurrency"],
                "models": tuple(normalized_models),
            }
        )
    return tuple(normalized)


def validate_event(event):
    """Return a normalized copy of one contract event, or refuse generically.

    The producer below builds its own events; this validator exists so a caller
    and a test can hold a foreign event to the same frozen shape.
    """
    if type(event) is not dict or set(event) != EVENT_KEYS:
        _fail_event()
    if not _integer(event["seq"], 1):
        _fail_event()
    kind = event["kind"]
    if type(kind) is not str or kind not in EVENT_KINDS:
        _fail_event()
    if not _slug(event["request_id"]):
        _fail_event()
    provider = event["provider"]
    model = event["model"]
    if kind == "admitted":
        if not _slug(provider) or not _slug(model):
            _fail_event()
    elif provider is not None or model is not None:
        _fail_event()
    return {
        "seq": event["seq"],
        "kind": kind,
        "request_id": event["request_id"],
        "provider": provider,
        "model": model,
    }


class Scheduler:
    """Bounded queue plus per-provider concurrency slots, driven by the caller.

    ``submit`` records a request, ``tick`` observes the clock value it is given and
    ``finish`` releases a slot. The only clock is ``now_ns``, so no test needs a
    sleep and no transition depends on wall time.

    Admission order is deterministic: waiting work is ordered by its request
    sequence, and each request is offered the ranked provider/model candidates
    for its requirement (lowest declared total micro-cost, then provider id, then
    model name), taking the first candidate with a free slot. That key is an
    ordering rule, not a cost measurement. Registry list order therefore cannot
    change the event stream.
    """

    def __init__(self, providers, max_queue=8):
        self._providers = _validate_providers(providers)
        if not _integer(max_queue, 1, _MAX_QUEUE):
            _fail()
        self._max_queue = max_queue
        self._concurrency = {
            provider["id"]: provider["concurrency"] for provider in self._providers
        }
        self._models = {
            provider["id"]: provider["models"] for provider in self._providers
        }
        self._candidates_cache = {}
        self._waiting = []
        self._inflight = {}
        self._load = {provider["id"]: 0 for provider in self._providers}
        self._seen = set()
        self._next_request = 1
        self._next_seq = 1
        self._events = []

    def submit(self, request_id, capabilities, min_context_tokens, deadline_ns):
        """Queue one request and return its request sequence.

        The queue is bounded: a full queue raises instead of growing, and a
        duplicate id raises even after the first request already finished, so a
        request identity is never reused.
        """
        if not _slug(request_id):
            _fail()
        required = _capability_tuple(capabilities, _fail)
        if not _integer(min_context_tokens, 1, _MAX_CONTEXT_TOKENS):
            _fail()
        if not _integer(deadline_ns, 1):
            _fail()
        if request_id in self._seen:
            _fail()
        if len(self._waiting) >= self._max_queue:
            raise ValueError(QUEUE_FULL) from None
        self._seen.add(request_id)
        request = {
            "seq": self._next_request,
            "request_id": request_id,
            "capabilities": required,
            "min_context_tokens": min_context_tokens,
            "deadline_ns": deadline_ns,
        }
        self._next_request += 1
        self._waiting.append(request)
        return request["seq"]

    def tick(self, now_ns):
        """Observe one clock value and return the events it caused, ordered by seq.

        A second call with the same value emits nothing, because every transition
        available at that instant has already been applied.
        """
        self._check_clock(now_ns)
        return self._advance(now_ns)

    def finish(self, request_id, now_ns):
        """Release one admitted request's slot and return the events that follow.

        Expiry is applied before any admission here too: a queued request whose
        deadline has already passed expires instead of taking the freed slot, so
        the caller never has to tick a separate guard.
        """
        self._check_clock(now_ns)
        if request_id not in self._inflight:
            _fail()
        provider_id, _model_name = self._inflight.pop(request_id)
        self._load[provider_id] -= 1
        return self._advance(now_ns)

    def inflight(self, provider_id):
        """Admitted-but-unfinished count for one provider."""
        if not _slug(provider_id) or provider_id not in self._concurrency:
            raise ValueError(PROVIDER_REFUSAL) from None
        return self._load[provider_id]

    def events(self):
        """Every event emitted so far, as copies, ordered by seq."""
        return tuple(dict(event) for event in self._events)

    def _check_clock(self, now_ns):
        if not _integer(now_ns, 0):
            _fail_clock()

    def _advance(self, now_ns):
        """Expire, then refuse, then admit: the fixed order of one observation."""
        events = []
        events.extend(self._expire(now_ns))
        events.extend(self._refuse())
        events.extend(self._admit())
        return tuple(events)

    def _expire(self, now_ns):
        events = []
        remaining = []
        for request in self._waiting:
            if request["deadline_ns"] <= now_ns:
                events.append(
                    self._emit("expired", request["request_id"], None, None)
                )
            else:
                remaining.append(request)
        self._waiting = remaining
        return events

    def _refuse(self):
        events = []
        remaining = []
        for request in self._waiting:
            if self._candidates(
                request["capabilities"], request["min_context_tokens"]
            ):
                remaining.append(request)
            else:
                events.append(
                    self._emit("refused", request["request_id"], None, None)
                )
        self._waiting = remaining
        return events

    def _admit(self):
        events = []
        remaining = []
        for request in self._waiting:
            slot = self._first_free_slot(
                request["capabilities"], request["min_context_tokens"]
            )
            if slot is None:
                remaining.append(request)
                continue
            provider_id, model_name = slot
            self._load[provider_id] += 1
            self._inflight[request["request_id"]] = (provider_id, model_name)
            events.append(
                self._emit(
                    "admitted", request["request_id"], provider_id, model_name
                )
            )
        self._waiting = remaining
        return events

    def _first_free_slot(self, capabilities, min_context_tokens):
        for provider_id, model_name in self._candidates(
            capabilities, min_context_tokens
        ):
            if self._load[provider_id] < self._concurrency[provider_id]:
                return provider_id, model_name
        return None

    def _candidates(self, capabilities, min_context_tokens):
        key = (capabilities, min_context_tokens)
        cached = self._candidates_cache.get(key)
        if cached is not None:
            return cached
        found = []
        required = set(capabilities)
        for provider in self._providers:
            for model in self._models[provider["id"]]:
                if not required <= set(model["capabilities"]):
                    continue
                if model["context_tokens"] < min_context_tokens:
                    continue
                found.append(
                    (
                        (
                            model["cost_micro_per_1k_input"]
                            + model["cost_micro_per_1k_output"],
                            provider["id"],
                            model["name"],
                        ),
                        provider["id"],
                        model["name"],
                    )
                )
        found.sort()
        ranked = tuple((provider_id, name) for _, provider_id, name in found)
        self._candidates_cache[key] = ranked
        return ranked

    def _emit(self, kind, request_id, provider, model):
        event = {
            "seq": self._next_seq,
            "kind": kind,
            "request_id": request_id,
            "provider": provider,
            "model": model,
        }
        self._next_seq += 1
        self._events.append(dict(event))
        return event
