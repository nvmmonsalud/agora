"""Offline M3.3 preparation commands. No live CLI or credential loading."""

import argparse
import asyncio
import json
import os
from pathlib import Path

from agora.evaluation import Completion, execute_plan, export_evidence, make_plan, validate_plan
from agora.evaluation_budget import draft_budget, preflight
from agora.evaluation_provider import execution_readiness
from agora.provenance import canonical
from scripts.check_evaluation import CORPUS


async def fake_completion(request):
    # No expected answers are consulted. This is deliberately not a quality demo.
    return Completion("Synthetic harness output; no factual answer attempted.", 12, 8, 20)


def write_new_json(path, value):
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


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
    budget = sub.add_parser("budget", help="create a blocked draft budget; never approves spending")
    budget.add_argument("--plan", required=True, type=Path)
    budget.add_argument("--run-directory", required=True, type=Path)
    budget.add_argument("--cases", nargs="+")
    budget.add_argument("--output", required=True, type=Path)
    pre = sub.add_parser("preflight", help="report budget gates without account/network access")
    pre.add_argument("--plan", required=True, type=Path)
    pre.add_argument("--budget", required=True, type=Path)
    readiness = sub.add_parser("readiness", help="inspect offline execution blockers; cannot enable live execution")
    readiness.add_argument("--plan", required=True, type=Path)
    readiness.add_argument("--budget", required=True, type=Path)
    args = parser.parse_args(argv)
    if args.command == "plan":
        envelope = make_plan(json.loads(CORPUS.read_text(encoding="utf-8")))
        write_new_json(args.output, envelope)
        print(canonical({"plan_sha256": envelope["sha256"], "model_runs": 0, "live_enabled": False}))
    else:
        envelope = json.loads(args.plan.read_text(encoding="utf-8"))
        validate_plan(envelope)
        if args.command == "check":
            print(canonical({"status": "passed", "plan_sha256": envelope["sha256"], "model_runs": 0}))
        elif args.command == "budget":
            budget = draft_budget(envelope, args.run_directory, case_ids=args.cases)
            write_new_json(args.output, budget)
            print(canonical(preflight(envelope, budget)))
        elif args.command == "preflight":
            budget = json.loads(args.budget.read_text(encoding="utf-8"))
            print(canonical(preflight(envelope, budget)))
        elif args.command == "readiness":
            budget = json.loads(args.budget.read_text(encoding="utf-8"))
            report = execution_readiness(envelope, budget)
            print(canonical({**report, "live_enabled": False}))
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
