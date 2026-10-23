# DEMO — Agora, for a mentor walkthrough

Current local release: UI scripts/styles are self-hosted under an enforced CSP.
Core tests use injected runtimes; actual Chromium journeys use a disposable
loopback fake-provider server. Telegram notices are default-off and content-free
when explicitly enabled; no question or answer is sent. Startup initializes the
database and provider client; importing the launcher has no such effects.
Historical live measurements below are examples, not fresh provider verification.


Historical demonstration numbers below are from the original real-provider runs,
not re-measured after M1.2/M1.3. Offline release verification is separate from latency
and quality claims; it uses fake providers and does not spend quota.

**M1.2 walkthrough note:** Background now works for auto-routed and curated
councils. Reopen `?session=<id>` to observe the same run without another job.
Show the terminal outcome (`completed`, `partial`, `failed`, `cancelled`,
`interrupted`, or `legacy_unverified`), not just EOF. Partial exports retain usable
text; missing duration/usage are labeled unavailable. Restart does not resume
paid work or certify unfinished work as completed. Reasoning-only output is not
presented as a final answer. Complete usage accounting remains an M1.4 limitation,
even when a run's required stages completed.

**M1.3 walkthrough note:** Only completed visible round-1 answers are eligible.
Each voter sees the same bounded excerpts, including Arbiter; duplicate/self/
unknown nominations cannot inflate the canonical tally. Live, reopen, session
JSON and export use the same candidate scale. Click your vote twice or change it:
only one human ballot remains, **separate from peer consensus**. Curated buttons
use the persisted persona names. Historical rows remain unverified and are not
retrospectively rescored. Offline evidence is in
`captures/m1-3-voting-2026-10-04`; it does not validate live-model quality or latency.

**Total runtime:** ~4 minutes on the fast path (`essay-grade`). ~9 minutes if you
also show the full-council variant — measured 195s + 233s for its two runs.

---

## 0. The 30-second pitch (say this first)

> "Agora puts a **council of independent models** on one question. They answer
> separately, rank each other's answers, argue one specific point of disagreement
> in a second round, and a final member writes the verdict.
>
> The interesting part isn't the answers — it's that the council **measures its
> own agreement**. It reports how much the members disagreed after round 1 and
> how much they agreed after round 2. A single model answering alone cannot
> produce that number.
>
> And it's honest about it: the *direction* is the signal. The absolute score is
> one judge's estimate and isn't calibrated across models or across councils."

That last sentence is deliberate. Deliver it before they ask.

---

## 1. Pre-flight (do this 15 minutes before)

```bash
cd ~/Projects/lab/agora
kill $(lsof -ntP -iTCP:8765 -sTCP:LISTEN) 2>/dev/null   # clear any stale server
./.venv/bin/python app.py                                # → http://127.0.0.1:8765
```

Then, in a second terminal:

```bash
# Is the quota healthy? Keep the launch capability in memory, not shell history.
./.venv/bin/python -c '
import httpx
with httpx.Client(base_url="http://127.0.0.1:8765", trust_env=False) as client:
    bootstrap = client.get("/api/local-capability", headers={"X-Agora-Bootstrap": "1"})
    bootstrap.raise_for_status()
    client.headers["X-Agora-Capability"] = bootstrap.json()["token"]
    quota = client.get("/api/quota")
    quota.raise_for_status()
    print(quota.json())
'
# You need ~15 calls of headroom. This reads quota; it makes no provider call.
```

**Open the council UI first**, then `http://127.0.0.1:8765/stats` in a second tab.
The UI performs the local-capability handshake; the read-only cookie makes links work.
For a deliberate live warm-up, use the UI with question `warm up`, skip round 2
and skip voting. This spends provider quota; the offline tests below do not.

M1.1 protects localhost from unauthorized browser requests, **not public hosting**.
Use foreground or the repaired M1.2 background UI. Don't use the unprotected historical curl
POST examples; they now correctly fail without a capability header.

**The demo question — paste this into the box:**
`Should a three-person startup use microservices or a monolith?`

Leave the dropdown on **🏛️ Council: auto-routed** for step 2, then switch it.

---

## 2. The walkthrough

### Step 1 — Introduce the council (30s)

Point at the six cards. Say:

> "Five of these are voices. The sixth — the Herald, ⚡ — never answers. It only
> reads your question and decides who's relevant, because on a free tier every
> call costs quota. If you ask about attention diagrams it routes to the vision
> model; if you ask about transformer internals it routes to the reasoning model.
> So a simple question doesn't spin up six models."

**Point at:** the cards, and the idle **phase pill** in the header.

### Step 2 — Pick a curated council, not just personas (30s)

Change the dropdown to **📝 Essay Grading**. The cards re-skin:

- 🔍 The Scholar → **✍️ The Rhetorician**
- 🧠 The Sage → **🔍 The Fact-Checker**
- 🎭 The Moderator → **😈 The Devil's Advocate**

Say:

> "These are five pre-built councils — code review, essay grading, trip planning,
> decision help, research. Same six models underneath, different roles and system
> prompts on top. The cards tell you who's in the room."

**Point at:** the card names, emoji and roles changing, and the one-line
description under the dropdown.

### Step 3 — Convene, and narrate the phases (60–90s)

Click **Run analysis**. Do **not** stay silent — this is where the run earns or
loses the room. Talk through the header pill as it moves:

| You see | Say |
|---|---|
| `classifying` | "The Herald is routing. One cheap call decides who's worth spending on." |
| `round 1` + cards lighting up | "Each member answers independently — they can't see each other yet. That's the point: independent prior opinions." |
| a card showing `working… 42s` | "That's a cold start. The model hasn't been used recently, so it's loading. The timer is there because a silent 90-second wait looks broken." |
| `NNNms TTFT` in the card footer | "Time to first token — how long the model thought before it started talking." |
| `voting` | "Now they rank each other. This is the part I'd draw your attention to." |

**The members stream live.** Let the room read a sentence or two of actual
output — the personas genuinely differ.

### Step 4 — The vote panel: peer ranking (45s)

When the tally lands you get a **matrix** — who endorsed whom, best first — plus
first-choice nominations and rank-aggregate points.

Say:

> "Every member ranks the *others*. They cannot rank themselves — that's enforced
> server-side, not just asked for in the prompt. Because the first version of this
> let them self-nominate, and **six of seven votes were members voting for
> themselves**. It looked like a result and carried no information.
>
> And when first choices tie, it refuses to crown a winner. It says 'no clear
> consensus — three-way split'. A council that split 1-1-1 did not agree."

**Point at:** the ranking matrix, and the line that says self-nominations are
excluded. For new verified runs, demonstrate the eligible-only human buttons: a
repeat click replaces your ballot, and the peer matrix/points stay unchanged.
Partial-prefix answers remain readable but are deliberately not votable.

### Step 5 — The convergence panel: the money shot (30s)

A new panel appears: **📈 Convergence**, with two numbers, the movement, a verdict
(`converged` / `diverged` / `little movement`) and the **main fault line**.

For this question the verified result is:

```
Round 1 agreement   0/100
Movement            ↑ +80
Round 2 agreement   80/100
Verdict             converged
Main fault line     "Monolith is always best."
```

Say:

> "Round 1 they were in open disagreement. The Moderator isolated the single
> sharpest fault line, asked one follow-up question, and by round 2 they'd
> genuinely converged. That number is produced by a neutral judge — the Herald,
> the one member that never contributed an answer, so it isn't scoring its own
> work.
>
> The direction is the signal. The absolute 0–100 is one judge's estimate and
> isn't calibrated: I measured the same input and one model said 20→10 while
> another said 20→50."

### Step 6 — Prove the metric discriminates (30s)

**This is the step that closes a sceptic.** Switch the question to:
`Should AI-generated code ship to production without human review?`

Verified result: **`100 → 100`, fault line "No disagreement".**

Say:

> "Same product, a question where the council already agrees. It reports *no*
> movement. So 'converged' is a finding, not a default. If it said 'converged' to
> everything, it would be useless — here's the control that shows it doesn't."

*(If you're short on time, skip the live run and just state this — the number is
measured.)*

### Step 7 — The artifact and the economics (30s)

Click **📥 Export Markdown** — the whole deliberation with attribution.
Switch to the **stats tab** and scroll to **Today — per model**.

```
gpt-oss:120b-cloud    13 calls   13,423 tokens
gemma4:31b            12 calls   11,343 tokens
nemotron-3-super      12 calls   16,164 tokens
gpt-oss:20b-cloud      7 calls    7,470 tokens
nemotron-3-ultra       4 calls    5,976 tokens
nemotron-3-nano        3 calls    3,499 tokens
                     ─────────────────────────
                      51 calls   57,875 tokens
```

Say:

> "These are historical recorded subtotals, not complete billing before M1.4.
> In these runs, a full deliberation was **8 to 12 calls, roughly 10–12
> thousand tokens**. That's the unit-economics number.
>
> Here's the honest constraint: the free tier allows **one concurrent request**,
> which is why the council is serial and a full two-round run takes a couple of
> minutes. That's the single thing we'd pay to remove — routing some members to
> local models would break the ceiling and take this from ~3 minutes to ~90
> seconds at zero marginal cost."

### Step 8 (optional) — "You don't have to wait" (30s)

Tick **⏱️ Background** and convene. It returns a session id immediately.

Say:

> "Tick background and you don't watch it at all. It queues, keeps running after
> you close the tab, and the results are there when you come back."

### Step 9 (variant) — the full six-member council

If you'd rather present the full council — it includes the Arbiter 👑, whose final
synthesis is the single most impressive output in the product — use a **different
pair**. The arms below do not transfer between councils.

| | |
|---|---|
| Ask | `Should a three-person startup use microservices or a monolith?` |
| Control | `Should AI-generated code ship to production without human review?` |
| Do **not** ask | the hotdog question — it scores `0 → 0` here (see the table below) |

Verified: **`90 → 100`** for the question, **`100 → 100`** for the control.

> ⚠️ **Open Run options, check Include all council members, then click Run analysis.** With auto-routing the Herald will
> choose a subset (often just the Sage + Arbiter) and the full-council arc will
> not reproduce. Force All is what puts all five voices plus the Arbiter in the
> room — and it's the only way the `90 → 100` number above is meaningful.

**Budget 3.5–4 minutes** — measured at **195s** and **233s** wall. Say so up
front rather than letting it be a surprise:

> "This one takes about four minutes, because the free tier allows one request at
> a time. I'll narrate what's happening — you're watching the council work, not
> waiting on a spinner."

**A bonus talking point from that run:** the peer ranking tied — one first-choice
nomination each for the Moderator and the Sage — and the panel printed
**"No clear consensus — 2-way split"** instead of a trophy. That's the
refuse-to-fake-a-winner behaviour, caught on live data rather than in a test.

---

## 3. The three questions they will ask

**"How is this different from just asking one strong model?"**
> Independent prior opinions plus a measured disagreement/reconciliation step.
> The convergence number is the evidence, and the control run proves it
> discriminates. One model cannot tell you how much independent voices differed.

**"What does it cost?"**
> Today: free tier, metered at ~10–12k tokens per deliberation. The real answer is
> the concurrency limit — one request at a time. Paid tier removes it; local
> models remove it for free.

**"Why would anyone wait four minutes?"**
> For a decision worth deliberating, async is the honest answer: fire it, get
> pinged. I'd also say plainly that this is a prototype and the latency is a
> deliberate consequence of not paying for concurrency yet.

---

## 4. If something goes wrong

| Symptom | What's happening | Say this |
|---|---|---|
| A card says `rate-limited · retry 4s` | Free-tier concurrency, handled automatically | "It hit the one-request limit and is backing off. It'll retry itself." |
| A card sits at `working… 90s` | Cold start | "Cold start — the model's loading. That's what the timer is for." |
| The convergence panel doesn't appear | The judge failed and was swallowed (**by design** — a broken measurement must never break a deliberation) | "It couldn't score this one, so it didn't guess. The rest of the run is intact." |
| A member's card is empty | A reasoning model spent its budget on chain-of-thought | "That model thinks invisibly and ran out of room to speak. Known issue." |
| Numbers look small (e.g. 10 → 15) | Question too easy or too settled | "This one didn't move much — the interesting case is a question that genuinely fractures." Switch to the hotdog question for a `0 → 100`. |

---

## 5. What's deliberately NOT built (say it before they find it)

- **Local capability, localhost only.** M1.1 blocks hostile browser requests; it is not user authentication. Public hosting still needs auth and ownership checks.
- **Cloud models only.** No offline mode; the council is serial because of the
  free tier's single concurrency slot.
- **The convergence scale is uncalibrated** across models *and* across councils.
- **Image input only reaches one member** (the vision model).
- **One dropped-vote case:** if a member ranks only itself, its vote is discarded
  entirely rather than re-prompted. Correct but lossy.

---

## 6. Verified numbers reference

Eleven measured runs. Every one: **zero errors, zero self-votes** in the ranking matrix.

| Council | Question | Agreement R1 → R2 | Verdict |
|---|---|---|---|
| `essay-grade` (3) | microservices or monolith? | **0 → 80** | converged |
| `essay-grade` (3) | is a hotdog a sandwich? | **0 → 100** | converged |
| `essay-grade` (3) | AI code without human review? | **100 → 100** | little movement *(control)* |
| full council (6) | microservices or monolith? | **90 → 100** | converged |
| full council (6) | AI code without human review? | **100 → 100** | little movement *(control)* |
| full council (6) | is a hotdog a sandwich? | **0 → 0** | little movement |
| `research` (3) | microservices or monolith? | **100 → 20** | **diverged** |
| `research` (3) | AI code without human review? | **100 → 100** | little movement *(control)* |
| `code-review` (4) | microservices or monolith? | **90 → 95** | little movement |
| `trip-plan` (4) | microservices or monolith? | **100 → 100** | little movement |
| `decision-help` (5) | microservices or monolith? | **90 → 100** | converged |

> ⚠️ **The arc does not transfer between councils — this is the headline finding.**
> The same question is `0 → 80` on `essay-grade`, flat on `code-review` and
> `trip-plan`, and **`100 → 20` (diverges) on `research`.** Never assume a number
> carries over: pick a *question–council pair* and verify it in the exact config
> you'll present.

> ✅ **The strongest result in this table is the `research` pair.** That council
> scores the *control* question `100 → 100` and the microservices question
> `100 → 20` — same council, same models, opposite outcomes. So the divergence is
> **question-driven, not a council artifact.** That is the metric working in both
> directions, and it is the best answer to "isn't it just always agreeing?"

### Choosing the council for the story you want

| Story you're telling | Council | Arc |
|---|---|---|
| "watch a council converge" | `essay-grade` | 0 → 80 |
| "watch a council fall apart" | `research` | 100 → 20 |
| "already agreed — and it knows" | any council + the control question | 100 → 100 |

### Timings measured

The driver is output length and whether round 2 runs — **not** raw member count.

| Config | Measured wall |
|---|---|
| `research` (3) | 64s / 91s |
| `essay-grade` (3) | 71s |
| `trip-plan` (4) | 81s |
| `decision-help` (5) | 103s |
| `code-review` (4) | 137s |
| full council (6, Force All) | 195s / 233s |

Curated templates land in **1–2.5 minutes**. Only the full six-member council —
with the Moderator's round-2 synthesis — reaches **3–4 minutes**.
