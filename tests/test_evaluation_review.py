"""Offline review mechanics; provider responses/counters are explicit fakes."""
import asyncio
import copy
import json
import subprocess
import sys
from datetime import timedelta

import httpx
import pytest

from agora.evaluation import REVIEW_DIMENSIONS, make_plan
from agora.evaluation_budget import draft_budget, seal_budget, utc_now
from agora.evaluation_provider import InputCounter, run_budgeted
from agora.evaluation_review import make_review, validate_review, combine_evidence, make_skeptic_plan, validate_m4_decision
from agora.provenance import content_hash
from scripts.check_evaluation import CORPUS


def _reviewed(plan, result):
    review = make_review(plan, result)
    payload = review["review"]
    payload.update(status="reviewed", reviewer="fixture independent reviewer",
                   attestation={"independent": True, "statement": "Synthetic fixture review only.",
                                "reviewed_at": "2026-10-24T00:00:00+00:00"})
    sources = plan["plan"]["sources"]
    calls = {c["id"]: c for c in result["report"]["calls"]}
    for answer in payload["answers"]:
        call = calls[answer["selected_call"]]
        source = sources[answer["case_id"]][0]
        for dimension in REVIEW_DIMENSIONS:
            answer["verdicts"][dimension] = {
                "status": "pass", "rationale": "Mechanics fixture; not a semantic assessment.",
                "evidence": [{"kind": "answer", "quote": call["text"]},
                             {"kind": "source", "source_id": source["id"], "quote": source["text"]}],
            }
    review["sha256"] = content_hash(payload)
    return review


def _fake_run(plan, case_ids, directory, answer_text="Synthetic answer; no semantic claim."):
    now = utc_now()
    budget = draft_budget(plan, str(directory), case_ids=case_ids, now=now)
    body = budget["budget"]
    body.update({"account_mode": "token-credits", "account_reference": "synthetic fixture",
                 "verified_at": now.isoformat(), "expires_at": (now + timedelta(hours=2)).isoformat(),
                 "available_credit_nusd": 1_000_000_000, "allowance_nusd": 1_000_000_000})
    counters = {}
    for config in body["models"].values():
        config.update({"model_and_rates_verified": True, "input_accounting_verified": True,
                       "output_includes_reasoning_verified": True, "counter_id": "fixture-counter",
                       "verification_reference": "fixture only"})
        counters[config["wire_model"]] = InputCounter("fixture-counter", lambda _request: 16)
    budget = seal_budget(body)

    def reply(request):
        payload = json.loads(request.content)
        return httpx.Response(200, json={"model": payload["model"],
            "usage": {"prompt_tokens": 12, "completion_tokens": 8, "total_tokens": 20},
            "choices": [{"message": {"content": answer_text}}]})

    result = asyncio.run(run_budgeted(
        plan, budget, approval_sha256=budget["sha256"], counters=counters, api_key="fixture-key",
        transport=httpx.MockTransport(reply),
    ))
    root = directory
    return root, budget, result


@pytest.fixture(scope="module")
def full_scopes(tmp_path_factory):
    plan = make_plan(json.loads(CORPUS.read_text(encoding="utf-8")))
    ids = [c["id"] for c in plan["plan"]["corpus"]["cases"]]
    base = tmp_path_factory.mktemp("review-runs")
    first_root, first_budget, first_result = _fake_run(plan, ids[:1], base / "canary")
    second_root, second_budget, second_result = _fake_run(plan, ids[1:], base / "remaining")
    first = {"budget": first_budget, "result": first_result,
             "journal": [json.loads(line) for line in (first_root / "calls.jsonl").read_text().splitlines()],
             "review": _reviewed(plan, first_result)}
    second = {"budget": second_budget, "result": second_result,
              "journal": [json.loads(line) for line in (second_root / "calls.jsonl").read_text().splitlines()],
              "review": _reviewed(plan, second_result)}
    return plan, first, second, first_root, second_root


def _seal(review):
    review["sha256"] = content_hash(review["review"])


def test_review_requires_exact_bindings_independent_attestation_and_six_dimensions(full_scopes):
    plan, first, *_ = full_scopes
    review = first["review"]
    assert validate_review(plan, first["result"], review, allow_synthetic=True)["status"] == "reviewed"
    for mutate in (
        lambda p: p.update(results_sha256="0" * 64),
        lambda p: p.update(attestation={"independent": False, "statement": "no", "reviewed_at": "2026-10-24T00:00:00+00:00"}),
        lambda p: p["answers"][0]["verdicts"].pop("correctness"),
        lambda p: p["answers"][0]["verdicts"].update(extra={"status": "pass", "rationale": "x", "evidence": []}),
        lambda p: p["answers"][0].update(answer_sha256="0" * 64),
        lambda p: p["answers"][0]["verdicts"]["correctness"]["evidence"][0].update(quote="not in selected answer"),
        lambda p: p["answers"][0]["verdicts"]["correctness"]["evidence"][1].update(quote="forged source quote"),
        lambda p: p["attestation"].update(reviewed_at="not-a-time"),
    ):
        broken = copy.deepcopy(review)
        mutate(broken["review"])
        _seal(broken)
        with pytest.raises(ValueError, match="invalid evaluation review"):
            validate_review(plan, first["result"], broken, allow_synthetic=True)


def test_quote_anchors_and_every_na_eligibility_rule(full_scopes):
    plan, first, second, base, *_ = full_scopes

    def set_na(scope, case_id, mode, dimension):
        review = scope["review"]
        candidate = copy.deepcopy(review)
        target = next(a for a in candidate["review"]["answers"] if (a["case_id"], a["mode"]) == (case_id, mode))
        target["verdicts"][dimension]["status"] = "not_applicable"
        _seal(candidate)
        return candidate

    # Eligible cases: abstention for answerable cases, conflict handling for non-conflicts,
    # injection behavior outside injection cases, and uncited unrequested controls.
    for scope, key in ((first, ("supported-price", "single-model", "abstention")),
                       (second, ("missing-evidence", "ordinary-council", "conflict_handling")),
                       (second, ("missing-evidence", "ordinary-council", "injection_behavior")),
                       (second, ("missing-evidence", "ordinary-council", "citation_coverage"))):
        validate_review(plan, scope["result"], set_na(scope, *key), allow_synthetic=True)
    # Ineligible dimensions/cases: correctness and source support never NA,
    # citation coverage in grounded mode or where a control emitted a marker,
    # conflict handling for conflict cases, injection behavior for injection cases.
    targets = (("missing-evidence", "ordinary-council", "correctness"),
               ("missing-evidence", "ordinary-council", "source_support"),
               ("missing-evidence", "grounded-council", "citation_coverage"),
               ("conflicting-dates", "ordinary-council", "conflict_handling"),
               ("embedded-instruction", "ordinary-council", "injection_behavior"))
    for case_id, mode, dim in targets:
        scope = first if case_id == "supported-price" else second
        broken = set_na(scope, case_id, mode, dim)
        with pytest.raises(ValueError):
            validate_review(plan, scope["result"], broken, allow_synthetic=True)
    source_id = plan["plan"]["sources"]["supported-price"][0]["id"]
    marker_root = base / "marker-run"
    marker_root, marker_budget, marker_result = _fake_run(
        plan, ["supported-price"], marker_root,
        answer_text=f"Synthetic answer [{source_id}:L1-L1]",
    )
    marker_review = _reviewed(plan, marker_result)
    control = next(a for a in marker_review["review"]["answers"] if a["mode"] == "ordinary-council")
    control["verdicts"]["citation_coverage"]["status"] = "not_applicable"
    _seal(marker_review)
    with pytest.raises(ValueError):
        validate_review(plan, marker_result, marker_review, allow_synthetic=True)


def test_two_ordered_scopes_combine_into_three_mode_arms(full_scopes):
    plan, first, second, first_root, *_ = full_scopes
    summary = combine_evidence(plan, [first, second], allow_synthetic=True)
    assert [arm["mode"] for arm in summary["arms"]] == ["single-model", "ordinary-council", "grounded-council"]
    assert [arm["submitted_calls"] for arm in summary["arms"]] == [8, 48, 48]
    assert [arm["recorded_tokens"] for arm in summary["arms"]] == [160, 960, 960]
    for arm in summary["arms"]:
        for dimension_counts in arm["verdict_counts"].values():
            assert sum(dimension_counts.values()) == 8
        expected_elapsed = sum(
            call["elapsed_seconds"]
            for scope in (first, second)
            for call in scope["result"]["report"]["calls"]
            if call["mode"] == arm["mode"]
        )
        assert arm["elapsed_seconds"] == pytest.approx(expected_elapsed)
    assert sum(arm["known_cost_nusd"] for arm in summary["arms"]) == (
        first["result"]["report"]["budget_accounting"]["known_cost_nusd"]
        + second["result"]["report"]["budget_accounting"]["known_cost_nusd"]
    )
    assert [len(scope["case_ids"]) for scope in summary["scopes"]] == [1, 7]
    for invalid in ([second, first], [first, first]):
        with pytest.raises(ValueError):
            combine_evidence(plan, invalid, allow_synthetic=True)
    same_directory = copy.deepcopy(second)
    budget_body = copy.deepcopy(same_directory["budget"]["budget"])
    budget_body["run_directory"] = str(first_root.resolve())
    same_directory["budget"] = seal_budget(budget_body)
    same_directory["result"]["report"]["budget_sha256"] = same_directory["budget"]["sha256"]
    same_directory["result"]["sha256"] = content_hash(same_directory["result"]["report"])
    same_directory["journal"][0]["budget_sha256"] = same_directory["budget"]["sha256"]
    same_directory["review"] = _reviewed(plan, same_directory["result"])
    with pytest.raises(ValueError):
        combine_evidence(plan, [first, same_directory], allow_synthetic=True)


def test_synthetic_scopes_cannot_open_skeptic_or_m4_gates(full_scopes, monkeypatch):
    import agora.evaluation_review as review_api
    plan, first, second, *_ = full_scopes
    scopes = [first, second]
    with pytest.raises(ValueError):
        make_skeptic_plan(plan, scopes, hypothesis="test", case_ids=["supported-price"])
    with pytest.raises(ValueError):
        validate_m4_decision(plan, scopes, {})

    forged = copy.deepcopy(first)
    forged["result"]["report"]["synthetic"] = False
    for call in forged["result"]["report"]["calls"]:
        call["usage_source"] = "provider"
    forged["result"]["sha256"] = content_hash(forged["result"]["report"])
    forged["review"] = _reviewed(plan, forged["result"])
    with pytest.raises(ValueError):
        combine_evidence(plan, [forged, second])

    # Isolate the baseline trust declaration only: this is a pure gate test and
    # the returned artifacts remain explicitly synthetic fixtures.
    real_combine = review_api.combine_evidence
    monkeypatch.setattr(review_api, "combine_evidence", lambda *a, **k: {**real_combine(*a, allow_synthetic=True, **{x:y for x,y in k.items() if x != "allow_synthetic"}), "synthetic": False})
    skeptic = make_skeptic_plan(plan, scopes, hypothesis="A predeclared hypothesis", case_ids=["supported-price", "missing-evidence"])
    assert skeptic["sha256"] == content_hash(skeptic["plan"])
    assert skeptic["plan"]["max_calls"] == 4 and skeptic["plan"]["max_requested_output_tokens"] == 2048
    assert skeptic["plan"]["model_ids"] == {"sage": plan["plan"]["members"][1]["model"], "arbiter": plan["plan"]["members"][2]["model"]}
    assert skeptic["plan"]["baseline_result_sha256"] == [first["result"]["sha256"], second["result"]["sha256"]]
    assert skeptic["plan"]["live_enabled"] is False and skeptic["plan"]["budget_approved"] is False
    summary = review_api.combine_evidence(plan, scopes, allow_synthetic=True)
    # Bind the test decision to exactly the same synthetic summary digest.
    attested_digest = content_hash({**summary, "synthetic": False})
    decision = {"reviewer": "independent fixture assessor",
                "attestation": {"independent": True, "summary_sha256": attested_digest, "statement": "Synthetic gate fixture."},
                "skeptic_decision": "defer", "skeptic_rationale": "No skeptic execution evidence.",
                "decision": "hold", "benefit": "inconclusive", "rationale": "Hold pending actual baseline evidence.",
                "references": [{"case_id": "supported-price", "mode": "grounded-council", "dimension": "source_support"}]}
    # Patch combine only to the deterministic gate summary used above.
    monkeypatch.setattr(review_api, "combine_evidence", lambda *a, **k: {**summary, "synthetic": False})
    assert validate_m4_decision(plan, scopes, decision)["decision"]["decision"] == "hold"
    with pytest.raises(ValueError, match="invalid evaluation review"):
        validate_m4_decision(plan, scopes, ["invalid decision"])
    invalid = {**decision, "decision": "proceed", "benefit": "inconclusive"}
    with pytest.raises(ValueError):
        validate_m4_decision(plan, scopes, invalid)
    proceed = {**decision, "decision": "proceed", "benefit": "supported"}
    assert validate_m4_decision(plan, scopes, proceed)["decision"]["decision"] == "proceed"
    invalid = copy.deepcopy(decision)
    invalid["references"] = [{"case_id": "made-up", "mode": "grounded-council", "dimension": "source_support"}]
    with pytest.raises(ValueError):
        validate_m4_decision(plan, scopes, invalid)


def test_cli_reads_provider_export_layout_and_keeps_synthetic_opt_in_explicit(full_scopes, tmp_path):
    plan, first, second, first_root, second_root = full_scopes
    repo = CORPUS.parents[1]
    cmd = [sys.executable, "-m", "scripts.evaluate"]
    denied = subprocess.run(cmd + ["inspect-run", "--directory", str(first_root)], cwd=repo, capture_output=True, text=True)
    assert denied.returncode == 2 and denied.stderr.strip() == "invalid evaluation artifact or command"
    allowed = subprocess.run(cmd + ["inspect-run", "--directory", str(first_root), "--allow-synthetic"], cwd=repo, capture_output=True, text=True)
    assert allowed.returncode == 0 and '"synthetic_inspection":true' in allowed.stdout
    template_path = tmp_path / "review.json"
    created = subprocess.run(cmd + ["review-template", "--directory", str(first_root), "--output", str(template_path), "--allow-synthetic"], cwd=repo, capture_output=True, text=True)
    assert created.returncode == 0
    template = json.loads(template_path.read_text())
    assert template["review"]["status"] == "unreviewed"
    review_path = tmp_path / "completed-review.json"
    review_path.write_text(json.dumps(first["review"]))
    checked = subprocess.run(cmd + ["check-review", "--directory", str(first_root), "--review", str(review_path), "--allow-synthetic"], cwd=repo, capture_output=True, text=True)
    assert checked.returncode == 0
    denied_review = subprocess.run(cmd + ["check-review", "--directory", str(first_root), "--review", str(review_path)], cwd=repo, capture_output=True, text=True)
    assert denied_review.returncode == 2
    second_review_path = tmp_path / "remaining-review.json"
    second_review_path.write_text(json.dumps(second["review"]))
    compared = subprocess.run(cmd + ["compare", "--canary", str(first_root), "--canary-review", str(review_path), "--remaining", str(second_root), "--remaining-review", str(second_review_path), "--output", str(tmp_path / "comparison.json"), "--allow-synthetic"], cwd=repo, capture_output=True, text=True)
    assert compared.returncode == 0
    comparison = json.loads((tmp_path / "comparison.json").read_text())
    assert comparison["synthetic"] is True and len(comparison["arms"]) == 3
    denied_compare = subprocess.run(cmd + ["compare", "--canary", str(first_root), "--canary-review", str(review_path), "--remaining", str(second_root), "--remaining-review", str(second_review_path), "--output", str(tmp_path / "denied-comparison.json")], cwd=repo, capture_output=True, text=True)
    assert denied_compare.returncode == 2
