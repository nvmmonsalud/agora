# M5 Private Shared Pilot: decision

Date: 2026-10-27. Base: `6add18a` on `main`.

This record takes the decision M5 is gated on. It schedules no work, authorises no
deployment and changes no code. Its whole purpose is to say *no* clearly enough that the
next person does not have to re-derive why.

## The decision

**M5 is deferred, not cancelled.** No M5 work package is scheduled. The pilot reopens when
two conditions are both true, and stops being deferrable when the second one is:

1. **The benefit is demonstrated once, cleanly, on the narrowed claim.** Qualification
   retention and citation coverage, paired, from an instrument that does not refuse its own
   preconditions. One clean run — not four more attempts.
2. **A second principal exists.** Someone other than the owner has actually asked to use
   Agora. Authentication, per-user ownership and revocable sharing are answers to a
   multi-user problem; with one user there is no problem for them to answer.

Condition 2 is the trigger. If it never becomes true, M5 was never the right milestone and
this deferral was correct indefinitely.

## Why, given that the product works

The product is not the obstacle. `main` boots, serves the council UI, passes 1801 core
tests and 25 Chromium journeys, and refuses unauthenticated reads and foreign origins. The
obstacle is that M5 buys a *distribution* capability for a benefit that has never been
demonstrated.

Three studies ran — V2 baseline (104 calls), V4 screen (104), V5 screen (156), roughly 364
paid calls — and every one failed its frozen gate. The failures were instrument failures,
not answer-quality failures: raw marker echoes (3 in V4, 7 in V5), source-support failures,
injection-response failures, and a 65.829 ms monotonic-versus-UTC inconsistency that
refused a full stage by itself. So the honest summary is not "the council is worse than a
single model" and not "the council is better" — it is **we do not know, and the instrument
has not yet earned the right to tell us.**

Building M5 on that foundation spends the expensive, hard-to-reverse work to distribute the
cheap, unproven thing.

## What M5 actually costs

Not a week of polish. Five subsystems, each carrying its own threat model:

| Subsystem | Why it is not a checkbox |
| --- | --- |
| Authentication | the API currently admits anyone who can reach the port; every route changes |
| Per-user ownership | sessions, records and retention are currently single-operator by construction |
| Revocable sharing | needs a share identity, an audit trail and a revocation path that actually revokes |
| Retention and deletion | per-user deletion semantics, against a schema built for one owner |
| Deployment and proxy | moving from loopback-only to something that terminates TLS and faces a network |

Each is a durable boundary in its own right. Done badly, the result is the worst of both
worlds: a real attack surface in front of an unproven value claim.

## What this decision does not forbid

A **private demo session** — the owner running Agora on loopback and driving the UI live for
a viewer during a call — is not M5. There is no second principal: the viewer watches, the
owner operates, nothing is exposed and nothing is shared. That path is already available and
is the correct answer for the mentoring track.

A **temporary tunnelled demo URL** is also not M5, but it is not nothing either: it exposes
the API to a network, so it needs an explicit go from the owner, a time-boxed window, a
shared secret in front of every route, and a written statement of what is at risk if the
link leaks. Recorded here as an option that requires authority, not as an authorization.

## What follows from this record

- No code change. No deployment. No credentials touched. No provider called.
- `M4` is unaffected and stays hold; this is a distribution decision, not an evidence one.
- The prompt-only candidate keeps its narrowed claim, which is what makes condition 1
  achievable without a design version.
- Reopening M5 means superseding this record with a new one, not editing this one. A
  deferral that is quietly overwritten is indistinguishable from a decision nobody made.
