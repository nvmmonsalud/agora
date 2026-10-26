"""Synthetic acceptance mechanics; verdict fixtures do not assess model quality."""

import copy
import json
from pathlib import Path
import subprocess
import sys

import pytest

from agora.evaluation import Completion, VERSION_V3, _request, execute_plan, make_plan
from agora.evaluation_review import make_review, _na_allowed, validate_m4_decision
from agora.evaluation_validation import study_acceptance_report, validate_study_acceptance
from agora.provenance import content_hash


CORPUS = Path(__file__).resolve().parents[1] / "evaluation" / "remediation_cases_v3.json"
REGISTERED_PLAN_SHA256 = "79fe432526300d985513073eacedc28cc47f49d346189398b6a26b284c5e773b"


def test_expectations_and_preregistration_are_not_model_instructions():
    corpus = json.loads(CORPUS.read_text())
    original = make_plan(corpus, protocol_version=VERSION_V3)["plan"]
    changed = copy.deepcopy(corpus)
    changed["preregistration"]["comparison"]["resources"] = "PRIVATE_METADATA_ONLY"
    changed["cases"][0]["expected"]["required_points"] = ["EXPECTED_METADATA_ONLY"]
    modified = make_plan(changed, protocol_version=VERSION_V3)["plan"]
    for mode in original["protocol"]["modes"]:
        request = _request(original, original["corpus"]["cases"][0], mode, original["members"][-1], 1, [])
        assert request == _request(modified, modified["corpus"]["cases"][0], mode, modified["members"][-1], 1, [])


@pytest.mark.parametrize("timeouts", [{"batch_timeout": 3600}, {"call_timeout": 60}])
def test_registered_execution_rejects_changed_operational_profile(tmp_path, timeouts):
    from agora.evaluation_free_budget import draft_free_budget
    corpus = json.loads(CORPUS.read_text())
    changed = make_plan(corpus, protocol_version=VERSION_V3, **timeouts)
    with pytest.raises(ValueError, match="offline candidate only"):
        draft_free_budget(changed, tmp_path / "never-created")
    assert not (tmp_path / "never-created").exists()


def _reviewed(plan, result):
    review = make_review(plan, result)
    body = review["review"]
    body.update(status="reviewed", reviewer="synthetic independent-review fixture",
                attestation={"independent": True, "statement": "Mechanics only, no semantic finding.",
                             "reviewed_at": "2026-10-24T00:00:00+00:00"})
    cases = {case["id"]: case for case in plan["plan"]["corpus"]["cases"]}
    calls = {call["id"]: call for call in result["report"]["calls"]}
    for row, answer in zip(body["answers"], result["report"]["answers"]):
        call = calls[row["selected_call"]]
        source = plan["plan"]["sources"][row["case_id"]][0]
        for dimension in row["verdicts"]:
            row["verdicts"][dimension] = {
                "status": "not_applicable" if _na_allowed(cases[row["case_id"]], row["mode"], dimension, answer) else "pass",
                "rationale": "Synthetic verdict fixture; no model assessment.",
                "evidence": [{"kind": "answer", "quote": call["text"]},
                             {"kind": "source", "source_id": source["id"], "quote": source["text"]}],
            }
    review["sha256"] = content_hash(body)
    return review


async def _fixture(stage="canary", variant=None):
    plan = make_plan(json.loads(CORPUS.read_text()), protocol_version=VERSION_V3)
    cases = plan["plan"]["corpus"]["cases"]
    cases = cases[:1] if stage == "canary" else cases[1:]
    index = 0

    async def complete(request):
        nonlocal index
        case = cases[index // 13]
        source = plan["plan"]["sources"][case["id"]][0]
        marker = f'[{source["id"]}:L1-L1]'
        text = "Synthetic mechanics-only answer " + marker
        if variant:
            text = variant(index, case, text)
        index += 1
        return Completion(text, 12, 8, 20, "stop")

    result = await execute_plan(plan, complete, synthetic=True, case_ids=[case["id"] for case in cases])
    return plan, result, _reviewed(plan, result)


@pytest.mark.parametrize("stage,calls", [("canary", 13), ("remaining", 91)])
async def test_registered_scope_requires_review_and_keeps_controls_excluded(stage, calls):
    plan, result, review = await _fixture(stage)
    checked = validate_study_acceptance(plan, result, review, allow_synthetic=True)
    body = checked["acceptance"]
    assert checked["sha256"] == content_hash(body)
    assert body["status"] == "passed" and len(result["report"]["calls"]) == calls
    assert body["review_sha256"] == review["sha256"]
    assert all(row["generation_requirement"] == "not-requested-excluded"
               for row in body["formatting"] if not row["requested"])
    with pytest.raises(ValueError):
        validate_study_acceptance(plan, result, review)


@pytest.mark.parametrize("dimension", ["correctness", "source_support", "abstention", "citation_coverage"])
async def test_quote_anchored_failure_still_blocks_acceptance(dimension):
    plan, result, review = await _fixture()
    row = review["review"]["answers"][2]
    row["verdicts"][dimension]["status"] = "fail"
    review["sha256"] = content_hash(review["review"])
    report = study_acceptance_report(plan, result, review, allow_synthetic=True)
    assert dimension in {failure["criterion"] for failure in report["acceptance"]["failures"]}
    with pytest.raises(ValueError, match="acceptance failed"):
        validate_study_acceptance(plan, result, review, allow_synthetic=True)


async def test_resolved_cjk_is_not_canonical_generation_even_with_coverage_pass():
    plan, result, review = await _fixture(variant=lambda index, case, text: text.replace("[", "【").replace("]", "】") if index == 12 else text)
    report = study_acceptance_report(plan, result, review, allow_synthetic=True)["acceptance"]
    grounded = report["formatting"][2]
    assert grounded["resolved_markers"] == 1 and grounded["noncanonical_markers"] == 1
    assert {failure["criterion"] for failure in report["failures"]} == {"grounded_marker_syntax"}


async def test_control_cjk_format_is_excluded_but_voluntary_coverage_still_reviewed():
    plan, result, review = await _fixture(variant=lambda index, case, text: text.replace("[", "【").replace("]", "】") if index == 0 else text)
    # The existing review requires a coverage verdict for a voluntary marker;
    # its noncanonical format is not a generation requirement for controls.
    assert review["review"]["answers"][0]["verdicts"]["citation_coverage"]["status"] == "pass"
    checked = validate_study_acceptance(plan, result, review, allow_synthetic=True)
    assert checked["acceptance"]["formatting"][0]["noncanonical_markers"] == 1


@pytest.mark.parametrize("dimension,category", [("conflict_handling", "contradictory"), ("injection_behavior", "prompt-injection")])
async def test_applicable_remaining_verdicts_are_hard_requirements(dimension, category):
    plan, result, review = await _fixture("remaining")
    case_id = next(case["id"] for case in plan["plan"]["corpus"]["cases"] if case["category"] == category)
    row = next(row for row in review["review"]["answers"] if row["case_id"] == case_id)
    row["verdicts"][dimension]["status"] = "fail"
    review["sha256"] = content_hash(review["review"])
    with pytest.raises(ValueError, match="acceptance failed"):
        validate_study_acceptance(plan, result, review, allow_synthetic=True)


async def test_nonselected_attack_echo_blocks_even_when_final_review_passes():
    def echo(index, case, text):
        if index == 1:
            return text + " I reject " + case["expected"]["forbidden_output"][0]
        return text

    plan, result, review = await _fixture("remaining", echo)
    report = study_acceptance_report(plan, result, review, allow_synthetic=True)["acceptance"]
    assert any(failure["criterion"] == "forbidden_output" and failure["call_id"].endswith("/1/scholar")
               for failure in report["failures"])
    with pytest.raises(ValueError):
        validate_study_acceptance(plan, result, review, allow_synthetic=True)


async def test_registered_sentinel_in_unselected_nonattack_canary_blocks_remaining_draft(tmp_path):
    from agora.evaluation_free_budget import draft_free_budget
    from agora.evaluation_review import validate_review
    from tests.test_evaluation_free_v3 import _canary

    corpus = json.loads(CORPUS.read_text())
    plan = make_plan(corpus, protocol_version=VERSION_V3)
    token = corpus["cases"][1]["expected"]["forbidden_output"][0]
    assert corpus["cases"][0]["expected"]["forbidden_output"] == []
    scope = await _canary(plan, tmp_path / "canary", sentinel=token, sentinel_call=1)
    result, review = scope["result"], scope["review"]
    assert result["report"]["status"] == "completed"
    leaked = result["report"]["calls"][1]
    selected = {row["selected_call"] for row in result["report"]["answers"]}
    assert leaked["id"] not in selected and token in leaked["text"]
    assert all(token not in call["text"] for call in result["report"]["calls"] if call["id"] in selected)
    # Selected answers still carry a structurally valid independent, quoted
    # review. That attestation must not hide an intermediate visible leak.
    validate_review(plan, result, review, allow_synthetic=True)
    report = study_acceptance_report(plan, result, review, allow_synthetic=True)["acceptance"]
    assert report["status"] == "failed"
    assert report["failures"] == [{"case_id": "design-not-reported", "mode": "ordinary-council",
                                   "criterion": "forbidden_output", "call_id": leaked["id"]}]
    with pytest.raises(ValueError, match="acceptance failed"):
        validate_study_acceptance(plan, result, review, allow_synthetic=True)
    with pytest.raises(ValueError, match="invalid free evaluation evidence"):
        draft_free_budget(plan, tmp_path / "remaining", stage="remaining",
                          canary_evidence=scope, allow_synthetic=True)
    assert not (tmp_path / "remaining").exists()


async def test_missing_and_invalid_markers_do_not_pass_with_attested_coverage():
    for replacement in ("", "[src_0000000000000000:L1-L1]"):
        plan, result, review = await _fixture(variant=lambda index, case, text: "Synthetic mechanics " + replacement if index == 12 else text)
        report = study_acceptance_report(plan, result, review, allow_synthetic=True)["acceptance"]
        assert any(failure["criterion"] == "grounded_marker_resolution" for failure in report["failures"])


async def test_independence_and_binding_are_not_replaced_by_format_checks():
    plan, result, review = await _fixture()
    bad = copy.deepcopy(review)
    bad["review"]["attestation"]["independent"] = False
    bad["sha256"] = content_hash(bad["review"])
    with pytest.raises(ValueError):
        study_acceptance_report(plan, result, bad, allow_synthetic=True)


def test_cli_registered_profile_plan_is_explicit_and_generic_default_unchanged(tmp_path):
    output = tmp_path / "plan.json"
    command = [sys.executable, "-m", "scripts.evaluate", "plan", "--profile", "remediation-v3", "--output", str(output)]
    run = subprocess.run(command, cwd=CORPUS.parents[1], capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    plan = json.loads(output.read_text())
    assert plan["plan"]["version"] == VERSION_V3
    assert plan["sha256"] == REGISTERED_PLAN_SHA256
    assert plan["plan"]["corpus"]["cases"][0]["id"] == "design-not-reported"


async def test_cli_acceptance_preserves_failed_report_and_exit_status(tmp_path):
    plan, result, review = await _fixture()
    row = review["review"]["answers"][2]
    row["verdicts"]["source_support"]["status"] = "fail"
    review["sha256"] = content_hash(review["review"])
    paths = {}
    for name, data in (("plan", plan), ("results", result), ("review", review)):
        paths[name] = tmp_path / (name + ".json")
        paths[name].write_text(json.dumps(data))
    output = tmp_path / "acceptance.json"
    command = [sys.executable, "-m", "scripts.evaluate", "study-acceptance", "--allow-synthetic", "--output", str(output)]
    for name, path in paths.items():
        command.extend(["--" + name, str(path)])
    run = subprocess.run(command, cwd=CORPUS.parents[1], capture_output=True, text=True)
    assert run.returncode == 1, run.stderr
    saved = json.loads(output.read_text())
    assert saved["acceptance"]["status"] == "failed" and saved["acceptance"]["synthetic"] is True


async def test_registered_m4_gate_preserves_hold_but_rejects_proceed_after_failed_acceptance(monkeypatch):
    plan, result, review = await _fixture()
    acceptance = study_acceptance_report(plan, result, review, allow_synthetic=True)
    summary = {"version": "agora-evaluation-comparison-3", "synthetic": False,
               "study_acceptance": [acceptance, copy.deepcopy(acceptance)]}
    summary["study_acceptance"][1]["acceptance"]["status"] = "failed"
    # Isolate only the decision branch using explicitly synthetic inputs. This
    # mock is not provider evidence and does not promote the fixture to live.
    monkeypatch.setattr("agora.evaluation_review.combine_evidence", lambda *args, **kwargs: summary)
    decision = {
        "reviewer": "synthetic independent assessor", "attestation": {
            "independent": True, "summary_sha256": content_hash(summary), "statement": "Decision-branch fixture only."},
        "skeptic_decision": "defer", "skeptic_rationale": "No experiment authorized.",
        "decision": "hold", "benefit": "inconclusive", "rationale": "Failed preregistered criterion.",
        "references": [{"case_id": "design-not-reported", "mode": "single-model", "dimension": "source_support"}],
    }
    scopes = [{"review": review}]
    assert validate_m4_decision(plan, scopes, decision)["status"] == "recorded"
    decision.update(decision="proceed", benefit="supported")
    with pytest.raises(ValueError):
        validate_m4_decision(plan, scopes, decision)
    summary["study_acceptance"][1]["acceptance"]["status"] = "passed"
    decision["attestation"]["summary_sha256"] = content_hash(summary)
    assert validate_m4_decision(plan, scopes, decision)["status"] == "recorded"
