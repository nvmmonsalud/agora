# M4.2 scheduler vs the production session scheduler

Date 2026-10-27. Written after `agora/scheduling.py` landed and before any attempt to
wire it in. This record exists because building M4.4 on top of a scheduler that duplicates
production behaviour would be waste, and because I only noticed the overlap after writing
the module — the milestone said "not wired into production", which is true and not the
same thing as "not duplicating it".

## What already exists in `main`

`agora/runner.py` holds `SessionScheduler(max_active, max_queued)` and `Admission`:

- a **session-level** gate: at most `max_active` runs at once across sessions, up to
  `max_queued` waiting, then `QueueFull`;
- asyncio futures with thread-safe wakeups and loop-closed handling, because the HTTP
  layer admits, queues and wakes across event loops;
- `release()` on exit, plus `queue_position` for the UI;
- constructed once in `service.py:154` from `settings.max_active/max_queued`, with a
  separate `PROVIDER_PERMIT_FACTORY` for per-call provider permits.

## What `agora/scheduling.py` adds

- a **provider-level** dimension from the registry: each provider has its own capacity,
  and a request is routed to a provider that can serve its capabilities and context;
- deadline expiry at admission, with expiry strictly before admission so a dead request
  never consumes a slot;
- an append-only event stream (`seq`, `kind`, `request_id`, `provider`, `model`) that a
  consumer can resume from without duplicate paid work.

## Why neither replaces the other

| | `SessionScheduler` | M4.2 `Scheduler` |
| --- | --- | --- |
| Unit of capacity | session | provider |
| Concurrency mechanism | asyncio futures, thread-safe | synchronous `tick(now_ns)` |
| Wake semantics | resolves waiting futures | caller drives time |
| Deadline at admission | no | yes, and it wins over admission |
| Capability routing | no | yes, from the registry |
| Audit stream | no | yes, resumable |
| Session concept | yes | none |

Replacing `SessionScheduler` would mean reimplementing async wakeups, loop-closed safety
and per-session UI positions inside a synchronous module — strictly worse. Replacing M4.2
with `SessionScheduler` would lose capability routing, deadlines and the event stream.

## Decision

**Compose: M4.2 is a policy layer, `SessionScheduler` stays the runtime.**

The scheduler decides *which provider, and whether a request is still alive*; the session
scheduler decides *when a coroutine may proceed*. The seam between them is the event
stream, which is already frozen and already exercised in `tests/test_m4_integration.py`.

This is a decision about shape, not permission. Nothing is wired, and wiring it needs its
own slice with the following preconditions:

1. An adapter that turns a scheduler `admitted` event into a provider permit, so the two
   capacity counters cannot disagree. Two independent counters is how you get a hybrid
   council that respects neither limit.
2. A reconciliation rule for the case where a session waits in `SessionScheduler` while
   the M4 scheduler expires its request. Expiry must be reported to the waiting client,
   not silently dropped, or the UI shows a run that will never start.
3. A restart test proving a resumed consumer cannot re-admit work already running: the
   ledger prevents duplicate *paid calls*, which is not the same as preventing a duplicate
   *admission*.
4. The measurement the hold is about. None of this establishes that a hybrid council is
   better, cheaper or faster, and wiring it must not be read as a claim that it is.

## Consequence for M4.4

Adaptive rounds depend on knowing per-provider capacity and outcomes, so they build on
M4.2's model rather than on `SessionScheduler`'s. M4.4 stays unstarted regardless: the
plan conditions it on measured evidence, which does not exist.
