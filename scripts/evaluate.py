"""Offline M3.3 preparation commands. No live CLI or credential loading."""

import argparse
import asyncio
import json
import os
from pathlib import Path
import sys

from agora.evaluation import (
    VERSION, SUPPORTED_VERSIONS, Completion, execute_plan, export_evidence, make_plan, validate_plan,
)
from agora.evaluation_budget import draft_budget, preflight
from agora.evaluation_free_budget import draft_free_budget, free_preflight
from agora.evaluation_review import make_review, validate_review, combine_evidence
from agora.provenance import canonical
from scripts.check_evaluation import CORPUS


async def fake_completion(request):
    # No expected answers are consulted. This is deliberately not a quality demo.
    return Completion("Synthetic harness output; no factual answer attempted.", 12, 8, 20, "stop")


def write_new_json(path, value):
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


MAX_JSON_ARTIFACT = 32 * 1024 * 1024
MAX_JOURNAL = 64 * 1024 * 1024


def read_json(path):
    with Path(path).open("rb") as handle:
        raw = handle.read(MAX_JSON_ARTIFACT + 1)
    if len(raw) > MAX_JSON_ARTIFACT:
        raise ValueError("invalid evaluation artifact")
    return json.loads(raw)


def read_scope(directory, review_path=None):
    directory = Path(directory)
    evidence_dir = directory / "evidence"
    plan = read_json(evidence_dir / "plan.json")
    result = read_json(evidence_dir / "results.json")
    budget = read_json(directory / "budget.json")
    journal_path = directory / "calls.jsonl"
    with journal_path.open("rb") as handle:
        raw_journal = handle.read(MAX_JOURNAL + 1)
    if len(raw_journal) > MAX_JOURNAL:
        raise ValueError("invalid evaluation artifact")
    journal = [json.loads(line) for line in raw_journal.decode("utf-8").splitlines()]
    review = read_json(review_path) if review_path else None
    return plan, {"budget": budget, "result": result, "journal": journal, "review": review}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    plan = sub.add_parser("plan", help="freeze the offline comparison plan")
    plan.add_argument("--output", required=True, type=Path)
    plan.add_argument("--protocol-version", choices=SUPPORTED_VERSIONS)
    plan.add_argument("--profile", choices=("remediation-v3", "qualification-v4", "answer-focus-v5"), help="freeze an offline registered study plan")
    plan.add_argument("--policy-variant", choices=("control", "qualification", "answer-focus"), help="version-specific offline source-policy comparison")
    qualification = sub.add_parser("qualification-study", help="freeze paired offline V4 plans; no execution eligibility")
    qualification.add_argument("--output", required=True, type=Path)
    focus = sub.add_parser("answer-focus-study", help="freeze immutable paired V5 preregistration; never approves inference")
    focus.add_argument("--output", required=True, type=Path)
    paired_budget = sub.add_parser("qualification-budget", help="draft a blocked paired V4 stage budget; never approves inference")
    paired_budget.add_argument("--study", required=True, type=Path)
    paired_budget.add_argument("--stage", choices=("screen", "confirmation"), default="screen")
    paired_budget.add_argument("--run-directory", required=True, type=Path)
    paired_budget.add_argument("--output", required=True, type=Path)
    paired_budget.add_argument("--screen-evidence", type=Path)
    paired_budget.add_argument("--allow-synthetic", action="store_true")
    paired_preflight = sub.add_parser("qualification-preflight", help="inspect paired V4 blockers without account or provider access")
    paired_preflight.add_argument("--study", required=True, type=Path)
    paired_preflight.add_argument("--budget", required=True, type=Path)
    focus_budget = sub.add_parser("answer-focus-budget", help="draft a blocked V5 stage budget; never approves inference")
    focus_budget.add_argument("--study", required=True, type=Path)
    focus_budget.add_argument("--stage", choices=("screen", "confirmation"), default="screen")
    focus_budget.add_argument("--run-directory", required=True, type=Path)
    focus_budget.add_argument("--output", required=True, type=Path)
    focus_budget.add_argument("--screen-evidence", type=Path)
    focus_budget.add_argument("--allow-synthetic", action="store_true")
    focus_preflight = sub.add_parser("answer-focus-preflight", help="inspect V5 blockers without account or provider access")
    focus_preflight.add_argument("--study", required=True, type=Path)
    focus_preflight.add_argument("--budget", required=True, type=Path)
    focus_acceptance = sub.add_parser("answer-focus-acceptance", help="recompute V5 hard acceptance from supplied reviewed artifacts")
    for name in ("plan", "results", "review", "output"):
        focus_acceptance.add_argument("--" + name, required=True, type=Path)
    focus_acceptance.add_argument("--allow-synthetic", action="store_true")
    focus_screen = sub.add_parser("answer-focus-screen", help="validate a reviewed V5 screen bundle; never continues inference")
    for name in ("study", "screen-evidence", "output"):
        focus_screen.add_argument("--" + name, required=True, type=Path)
    focus_screen.add_argument("--allow-synthetic", action="store_true")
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
    free_budget = sub.add_parser("free-budget", help="create a blocked free-quota draft; never approves spending")
    free_budget.add_argument("--plan", required=True, type=Path)
    free_budget.add_argument("--stage", choices=("canary", "remaining"), default="canary")
    free_budget.add_argument("--run-directory", required=True, type=Path)
    free_budget.add_argument("--output", required=True, type=Path)
    free_budget.add_argument("--canary", type=Path)
    free_budget.add_argument("--canary-review", type=Path)
    free_budget.add_argument("--allow-synthetic", action="store_true")
    free_pre = sub.add_parser("free-preflight", help="report free-quota gates without account/network access")
    free_pre.add_argument("--plan", required=True, type=Path)
    free_pre.add_argument("--budget", required=True, type=Path)
    readiness = sub.add_parser("readiness", help="inspect offline execution blockers; cannot enable live execution")
    readiness.add_argument("--plan", required=True, type=Path)
    readiness.add_argument("--budget", required=True, type=Path)
    inspect = sub.add_parser("inspect-run", help="validate a fixed provider export without account access")
    inspect.add_argument("--directory", required=True, type=Path)
    inspect.add_argument("--allow-synthetic", action="store_true")
    template = sub.add_parser("review-template", help="create a new unscored independent-review form")
    template.add_argument("--directory", required=True, type=Path)
    template.add_argument("--output", required=True, type=Path)
    template.add_argument("--allow-synthetic", action="store_true")
    check_review = sub.add_parser("check-review", help="validate a completed independent review")
    check_review.add_argument("--directory", required=True, type=Path)
    check_review.add_argument("--review", required=True, type=Path)
    check_review.add_argument("--allow-synthetic", action="store_true")
    diagnose = sub.add_parser("diagnose", help="inspect completed artifacts mechanically; never grades answers or enables execution")
    diagnose.add_argument("--plan", required=True, type=Path)
    diagnose.add_argument("--results", required=True, type=Path)
    diagnose.add_argument("--review", type=Path)
    diagnose.add_argument("--acceptance", type=Path)
    diagnose.add_argument("--allow-synthetic", action="store_true")
    diagnose.add_argument("--output", required=True, type=Path)
    acceptance = sub.add_parser("study-acceptance", help="check preregistered hard criteria; never authorizes inference")
    acceptance.add_argument("--plan", required=True, type=Path)
    acceptance.add_argument("--results", required=True, type=Path)
    acceptance.add_argument("--review", required=True, type=Path)
    acceptance.add_argument("--output", type=Path)
    acceptance.add_argument("--allow-synthetic", action="store_true")
    compare = sub.add_parser("compare", help="combine reviewed canary and remaining scopes")
    compare.add_argument("--canary", required=True, type=Path)
    compare.add_argument("--canary-review", required=True, type=Path)
    compare.add_argument("--remaining", required=True, type=Path)
    compare.add_argument("--remaining-review", required=True, type=Path)
    compare.add_argument("--output", required=True, type=Path)
    compare.add_argument("--allow-synthetic", action="store_true")
    args = parser.parse_args(argv)
    if args.command in {"answer-focus-budget", "answer-focus-preflight"}:
        from agora.evaluation_answer_focus_budget import draft_answer_focus_budget, answer_focus_preflight
        study = read_json(args.study)
        if args.command == "answer-focus-budget":
            budget = draft_answer_focus_budget(
                study, args.run_directory, stage=args.stage,
                screen_evidence=read_json(args.screen_evidence) if args.screen_evidence else None,
                allow_synthetic=args.allow_synthetic,
            )
            write_new_json(args.output, budget)
            print(canonical({"budget_sha256": budget["sha256"], "stage": budget["budget"]["stage"],
                             "model_runs": 0, "live_enabled": False, "ready": False}))
        else:
            print(canonical(answer_focus_preflight(study, read_json(args.budget))))
    elif args.command == "answer-focus-acceptance":
        from agora.evaluation_answer_focus_gates import answer_focus_acceptance_report
        report = answer_focus_acceptance_report(
            read_json(args.plan), read_json(args.results), read_json(args.review),
            allow_synthetic=args.allow_synthetic,
        )
        write_new_json(args.output, report)
        status = report["acceptance"]["status"]
        print(canonical({"status": status, "acceptance_sha256": report["sha256"],
                         "synthetic": report["acceptance"]["synthetic"], "model_runs": 0}))
        if status != "passed":
            raise SystemExit(1)
    elif args.command == "answer-focus-screen":
        from agora.evaluation_answer_focus_evidence import validate_answer_focus_screen
        checked = validate_answer_focus_screen(
            read_json(args.study), read_json(args.screen_evidence),
            allow_synthetic=args.allow_synthetic,
        )
        write_new_json(args.output, checked)
        print(canonical(checked))
    elif args.command in {"qualification-budget", "qualification-preflight"}:
        from agora.evaluation_qualification_budget import draft_qualification_budget, qualification_preflight
        study = read_json(args.study)
        if args.command == "qualification-budget":
            budget = draft_qualification_budget(
                study, args.run_directory, stage=args.stage,
                screen_evidence=read_json(args.screen_evidence) if args.screen_evidence else None,
                allow_synthetic=args.allow_synthetic,
            )
            write_new_json(args.output, budget)
            print(canonical({"budget_sha256": budget["sha256"], "stage": budget["budget"]["stage"],
                             "model_runs": 0, "live_enabled": False, "ready": False}))
        else:
            print(canonical(qualification_preflight(study, read_json(args.budget))))
    elif args.command == "answer-focus-study":
        from agora.evaluation_answer_focus import make_answer_focus_study
        study = make_answer_focus_study(read_json(CORPUS.with_name("answer_focus_cases_v5.json")))
        write_new_json(args.output, study)
        print(canonical({"study_sha256": study["sha256"], "model_runs": 0, "live_enabled": False, "ready": False}))
    elif args.command == "qualification-study":
        from agora.evaluation_qualification import make_qualification_study
        study = make_qualification_study(read_json(CORPUS.with_name("qualification_cases_v4.json")))
        write_new_json(args.output, study)
        print(canonical({"study_sha256": study["sha256"], "model_runs": 0, "live_enabled": False, "ready": False}))
    elif args.command == "plan":
        corpus_path = CORPUS
        protocol_version = args.protocol_version or VERSION
        if args.profile == "remediation-v3":
            from agora.evaluation import VERSION_V3
            from agora.evaluation_validation_profile import validate_registered_corpus
            if args.protocol_version is not None and args.protocol_version != VERSION_V3:
                raise ValueError("profile requires protocol V3")
            corpus_path = CORPUS.with_name("remediation_cases_v3.json")
            protocol_version = VERSION_V3
            validate_registered_corpus(read_json(corpus_path))
        elif args.profile == "qualification-v4":
            from agora.evaluation import VERSION_V4
            from agora.evaluation_qualification_profile import validate_registered_corpus
            if args.protocol_version is not None and args.protocol_version != VERSION_V4:
                raise ValueError("profile requires protocol V4")
            corpus_path = CORPUS.with_name("qualification_cases_v4.json")
            protocol_version = VERSION_V4
            validate_registered_corpus(read_json(corpus_path))
        elif args.profile == "answer-focus-v5":
            from agora.evaluation import VERSION_V5
            from agora.evaluation_answer_focus_profile import validate_registered_corpus
            if args.protocol_version is not None and args.protocol_version != VERSION_V5:
                raise ValueError("profile requires protocol V5")
            corpus_path = CORPUS.with_name("answer_focus_cases_v5.json")
            protocol_version = VERSION_V5
            validate_registered_corpus(read_json(corpus_path))
        envelope = make_plan(
            read_json(corpus_path), protocol_version=protocol_version,
            policy_variant=args.policy_variant,
        )
        write_new_json(args.output, envelope)
        print(canonical({"plan_sha256": envelope["sha256"], "model_runs": 0, "live_enabled": False}))
    else:
        if args.command in {"inspect-run", "review-template", "check-review"}:
            envelope = read_json(args.directory / "evidence" / "plan.json")
        elif args.command == "compare":
            envelope = read_json(args.canary / "evidence" / "plan.json")
        else:
            envelope = read_json(args.plan)
        validate_plan(envelope)
        if args.command == "diagnose":
            from agora.evaluation_diagnostics import diagnose_result
            diagnostic = diagnose_result(
                envelope, read_json(args.results),
                review=read_json(args.review) if args.review else None,
                acceptance=read_json(args.acceptance) if args.acceptance else None,
                allow_synthetic=args.allow_synthetic,
            )
            write_new_json(args.output, diagnostic)
            payload = diagnostic["diagnostics"]
            print(canonical({
                "status": "created", "diagnostics_sha256": diagnostic["sha256"],
                "synthetic": payload["synthetic"], "populations": payload["populations"],
                "model_runs": 0, "quality_evaluated": False,
            }))
        elif args.command == "study-acceptance":
            from agora.evaluation_validation import study_acceptance_report
            summary = study_acceptance_report(
                envelope, read_json(args.results), read_json(args.review),
                allow_synthetic=args.allow_synthetic,
            )
            if args.output:
                write_new_json(args.output, summary)
            print(canonical(summary))
            if summary["acceptance"]["status"] != "passed":
                raise SystemExit(1)
        elif args.command in {"check", "inspect-run", "review-template", "check-review", "compare"}:
            if args.command == "check":
                print(canonical({"status": "passed", "plan_sha256": envelope["sha256"], "model_runs": 0}))
            elif args.command in {"inspect-run", "review-template", "check-review"}:
                run_plan, scope = read_scope(args.directory, getattr(args, "review", None) if args.command == "check-review" else None)
                if run_plan != envelope:
                    raise ValueError("invalid evaluation artifact")
                from agora.evaluation_evidence import validate_execution_evidence
                provider = validate_execution_evidence(
                    envelope, scope["budget"], scope["result"], scope["journal"],
                    allow_synthetic=args.allow_synthetic,
                )
                if args.command == "inspect-run":
                    print(canonical({"status": "valid", **provider, "synthetic_inspection": provider["synthetic"]}))
                elif args.command == "review-template":
                    write_new_json(args.output, make_review(envelope, scope["result"]))
                    print(canonical({"status": "created", "synthetic": scope["result"]["report"]["synthetic"], "model_runs": 0}))
                else:
                    checked = validate_review(envelope, scope["result"], scope["review"], allow_synthetic=args.allow_synthetic)
                    print(canonical({"status": "reviewed", "synthetic": checked["synthetic"], "review_sha256": scope["review"]["sha256"], "model_runs": 0}))
            else:
                canary_plan, canary = read_scope(args.canary, args.canary_review)
                remaining_plan, remaining = read_scope(args.remaining, args.remaining_review)
                if canary_plan != envelope or remaining_plan != envelope:
                    raise ValueError("invalid evaluation artifact")
                summary = combine_evidence(envelope, [canary, remaining], allow_synthetic=args.allow_synthetic)
                write_new_json(args.output, summary)
                print(canonical({"status": "combined", "synthetic": summary["synthetic"], "model_runs": 0}))
        elif args.command == "free-budget":
            evidence = None
            if args.canary is not None or args.canary_review is not None:
                if args.stage != "remaining" or args.canary is None or args.canary_review is None:
                    raise ValueError("remaining stage requires both canary paths")
                canary_plan, evidence = read_scope(args.canary, args.canary_review)
                if canary_plan != envelope:
                    raise ValueError("invalid canary plan")
            budget = draft_free_budget(
                envelope, args.run_directory, stage=args.stage,
                canary_evidence=evidence, allow_synthetic=args.allow_synthetic,
            )
            write_new_json(args.output, budget)
            print(canonical(free_preflight(envelope, budget)))
        elif args.command == "free-preflight":
            budget = read_json(args.budget)
            print(canonical(free_preflight(envelope, budget)))
        elif args.command == "budget":
            budget = draft_budget(envelope, args.run_directory, case_ids=args.cases)
            write_new_json(args.output, budget)
            print(canonical(preflight(envelope, budget)))
        elif args.command == "preflight":
            budget = json.loads(args.budget.read_text(encoding="utf-8"))
            print(canonical(preflight(envelope, budget)))
        elif args.command == "readiness":
            from agora.evaluation_provider import execution_readiness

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
    try:
        main()
    except Exception:
        print("invalid evaluation artifact or command", file=sys.stderr)
        raise SystemExit(2)
