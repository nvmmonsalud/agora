"""Offline M3.3 commands. No live adapter or credential loading is available."""

import argparse
import asyncio
import json
import os
from pathlib import Path

from agora.evaluation import Completion, execute_plan, export_evidence, make_plan, validate_plan
from agora.provenance import canonical
from scripts.check_evaluation import CORPUS


async def fake_completion(request):
    # No expected answers are consulted. This is deliberately not a quality demo.
    return Completion("Synthetic harness output; no factual answer attempted.", 12, 8, 20)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    plan = sub.add_parser("plan", help="freeze the offline comparison plan")
    plan.add_argument("--output", required=True, type=Path)
    run = sub.add_parser("fake", help="exercise a saved plan with synthetic completions")
    run.add_argument("--plan", required=True, type=Path)
    run.add_argument("--output", required=True, type=Path)
    check = sub.add_parser("check", help="validate a plan against this harness version")
    check.add_argument("plan", type=Path)
    args = parser.parse_args(argv)
    if args.command == "plan":
        envelope = make_plan(json.loads(CORPUS.read_text(encoding="utf-8")))
        descriptor = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(envelope, ensure_ascii=False, indent=2) + "\n")
        print(canonical({"plan_sha256": envelope["sha256"], "model_runs": 0, "live_enabled": False}))
    else:
        envelope = json.loads(args.plan.read_text(encoding="utf-8"))
        validate_plan(envelope)
        if args.command == "check":
            print(canonical({"status": "passed", "plan_sha256": envelope["sha256"], "model_runs": 0}))
        else:
            # Refuse before executing if the destination already exists.
            if args.output.exists():
                raise FileExistsError(args.output)
            result = asyncio.run(execute_plan(envelope, fake_completion, synthetic=True))
            export_evidence(args.output, envelope, result)
            report = result["report"]
            print(canonical({key: report[key] for key in (
                "status", "synthetic", "quality_evaluated", "submitted_calls", "recorded_tokens",
            )}))


if __name__ == "__main__":
    main()
