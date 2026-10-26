# Offline timed evaluation simulation

The [integration contract](milestones/2026-10-26-timed-evaluation-integration.md)
connects monotonic timing capture to a synthetic-only executor and evidence checker.
It exercises the registered V5 plans with fake completion callbacks. It does not
rerun the actual failed study, provide provider admission or change production.

## Run a fake pair

From the repository, use an unused absolute path under an existing private parent:

```python
import asyncio
import json
from pathlib import Path

from agora.evaluation import Completion
from agora.evaluation_timed_runner import run_timed_simulation
from agora.evaluation_timed_evidence import validate_timed_execution

study = json.loads(Path("captures/answer-focus-offline-2026-10-25/study.json").read_text())

async def fake_completion(request):
    return Completion("Synthetic fixture only; no model was called.", 1, 1, 2, "stop")

directory = Path("/private/tmp/agora-timed-example-new")
execution = asyncio.run(run_timed_simulation(
    study, directory,
    completions={"control": fake_completion, "answer-focus": fake_completion},
    stage="screen",
))
journal = [json.loads(line) for line in (directory / "calls.jsonl").read_text().splitlines()]
summary = validate_timed_execution(study, execution, journal, allow_synthetic=True)
```

The pair invokes 156 fake callbacks with 442,368 requested output tokens in its
request dictionaries; it makes zero model calls. These counts are simulation
observations, not funding reservations. Callback implementations are trusted code,
not a sandbox: the caller must supply fakes. No provider client, endpoint argument,
key loader, real funding assertion or live CLI is supplied by this API. Artifacts
are always synthetic and default inspection refuses them without literal opt-in.

## Evidence and stopping

An exclusive 0700 directory holds 0600 study, append-only journal and execution
files. Each submission is fsynced before its callback; each returned string is
journaled verbatim before returning to the engine. Cancellation persists partial
evidence, including earlier outputs, then propagates. Failures stop without retry,
fallback or second-policy continuation. Existing directories cannot be resumed.

The execution envelope has its own version, `agora-timed-evaluation-execution-1`.
The checker reconstructs exact requests, peers and selected answers; checks known
usage, hashes, journal pairs and counts; and binds all call boundaries to the
policy/stage monotonic clock domain. Observed UTC samples may jump and remain
diagnostic. The existing engine's timer includes more work than a callback interval;
these distinct ranges are not equated.

Successful inspection establishes synthetic content and measurement coherence.
It does not assess factual quality, authenticate a provider, approve cash spending,
clear V5 confirmation or advance M4. Legacy admission APIs reject the new envelope.
The actual V5 UTC timing refusal and raw/semantic failures remain unchanged.

Next is the separately scoped [structured-response prototype](plans/2026-10-26-structured-response-intervention.md).
A live executor or new study would require a separately frozen execution/evidence/
budget contract, current readiness and exact approval; this simulation grants none.
