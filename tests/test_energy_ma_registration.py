import copy
import hashlib
import json
from pathlib import Path

import pytest

from agora.evaluation_energy_ma_profile import validate_registration
from scripts.check_energy_ma_study import load_inputs, strict_json, strict_loads

ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]
REGISTRATION_PATH = ROOT / "captures/energy-ma-study-2026-10-28/registration.json"
CORPUS_PATH = ROOT / "evaluation/energy_ma_cases_v1.json"


def read_inputs():
    return load_inputs(root=ROOT)


def test_registration_roundtrip():
    registration, corpus = read_inputs()
    checked = validate_registration(registration, corpus)
    assert checked == registration
    assert checked is not registration
    checked["roster"][0]["persona"] = "mutated copy"
    assert registration["roster"][0]["persona"].startswith("You are The Scholar")
    assert checked["protocol_id"] == "agora-energy-ma-study-1"
    assert checked["corpus_id"] == "agora-energy-ma-cases-1"
    assert checked["stages"] == {"screen": 6, "confirmation": 6}
    assert checked["schedule"]["calls_per_packet"] == 7
    assert checked["schedule"]["calls_per_stage"] == {"screen": 42, "confirmation": 42}
    assert checked["resources"]["requested_output_tokens_per_packet"] == 24576
    assert checked["resources"]["requested_output_tokens_per_stage"] == 147456
    assert checked["resources"]["single_output_tokens"] + 6 * checked["resources"]["council_call_output_tokens"] == 24576
    assert len(corpus["cases"]) == 12


def test_changed_identity_and_resealed_policy_refuse():
    registration, corpus = read_inputs()
    changed_id = copy.deepcopy(registration)
    changed_id["protocol_id"] = "agora-energy-ma-study-2"
    with pytest.raises(ValueError):
        validate_registration(changed_id, corpus)

    changed_policy = copy.deepcopy(registration)
    changed_policy["policies"]["citation"]["instruction"] += " Cite everything."
    # Recompute the ordinary content digest: fixed protocol policy identity still refuses.
    changed_policy["registration_content_sha256"] = hashlib.sha256(
        json.dumps({key: value for key, value in changed_policy.items() if key != "registration_content_sha256"},
                   sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
    ).hexdigest()
    with pytest.raises(ValueError):
        validate_registration(changed_policy, corpus)


def test_wrong_stage_count_refuses():
    registration, corpus = read_inputs()
    changed = copy.deepcopy(registration)
    changed["stages"]["screen"] = 5
    with pytest.raises(ValueError):
        validate_registration(changed, corpus)


def test_unanchored_qualification_refuses():
    registration, corpus = read_inputs()
    changed = copy.deepcopy(corpus)
    changed["cases"][0]["evaluation"]["qualification"]["citation_spans"][0]["quote"] = "invented words"
    with pytest.raises(ValueError):
        validate_registration(registration, changed)


def test_old_case_or_source_reuse_refuses():
    registration, corpus = read_inputs()
    changed = copy.deepcopy(corpus)
    changed["cases"][0]["case_id"] = "glasshouse-logbook-gap"
    with pytest.raises(ValueError):
        validate_registration(registration, changed)

    changed = copy.deepcopy(corpus)
    changed["cases"][0]["sources"][0]["text"] = "Aviary feeder log. "
    with pytest.raises(ValueError):
        validate_registration(registration, changed)


def test_strict_json_refuses_duplicate_keys_and_non_finite_numbers():
    with pytest.raises(ValueError, match="invalid strict JSON"):
        strict_loads('{"case": 1, "case": 2}')
    with pytest.raises(ValueError, match="invalid strict JSON"):
        strict_loads('{"value": NaN}')


def test_strict_json_errors_do_not_echo_untrusted_input():
    from scripts.check_energy_ma_study import strict_loads

    sentinel = "UNTRUSTED_DIAGNOSTIC_SENTINEL_" + ("x" * 512)
    for raw in (f'{{"{sentinel}": 1, "{sentinel}": 2}}', f'{{"value": {sentinel}}}'):
        with pytest.raises(ValueError) as error:
            strict_loads(raw)
        assert sentinel not in str(error.value)
        assert len(str(error.value)) < 80


def test_cli_refusal_diagnostic_is_bounded_and_generic(monkeypatch, capsys):
    import scripts.check_energy_ma_study as checker

    sentinel = "UNTRUSTED_DIAGNOSTIC_SENTINEL_" + ("x" * 26000)

    def refuse_inputs():
        raise ValueError(sentinel)

    monkeypatch.setattr(checker, "load_inputs", refuse_inputs)
    assert checker.main([]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == "Energy M&A study registration refused.\n"
    assert sentinel not in captured.err
    assert len(captured.err) < 100


def test_bounded_loader_refuses_symlinked_inputs(tmp_path):
    registration, corpus = read_inputs()
    data = json.dumps(registration).encode()
    (tmp_path / "registration.json").write_bytes(data)
    (tmp_path / "corpus.json").write_bytes(json.dumps(corpus).encode())
    (tmp_path / "captures").mkdir()
    (tmp_path / "evaluation").mkdir()
    (tmp_path / "captures/registration.json").symlink_to(tmp_path / "registration.json")
    (tmp_path / "evaluation/corpus.json").write_bytes(json.dumps(corpus).encode())
    with pytest.raises(ValueError, match="symlink"):
        load_inputs(root=tmp_path, registration_relative="captures/registration.json", corpus_relative="evaluation/corpus.json")


def test_citation_anchor_must_be_unique_in_its_source():
    registration, corpus = read_inputs()
    changed = copy.deepcopy(corpus)
    source = changed["cases"][0]["sources"][0]
    source["text"] += "\n" + changed["cases"][0]["evaluation"]["required_propositions"][0]["citation_spans"][0]["quote"]
    with pytest.raises(ValueError):
        validate_registration(registration, changed)


def test_strict_json_serialization_rejects_non_finite_values():
    with pytest.raises(ValueError, match="finite"):
        strict_json({"value": float("inf")})


def test_bounded_loader_refuses_oversized_inputs(tmp_path):
    (tmp_path / "captures").mkdir()
    (tmp_path / "evaluation").mkdir()
    (tmp_path / "captures/registration.json").write_bytes(b"x" * (256 * 1024 + 1))
    (tmp_path / "evaluation/corpus.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="byte limit"):
        load_inputs(root=tmp_path, registration_relative="captures/registration.json", corpus_relative="evaluation/corpus.json")


def _canonical_digest(value):
    encoded = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _reseal_registration_for_structure_test(monkeypatch, registration):
    import agora.evaluation_energy_ma_profile as profile

    digest = _canonical_digest({key: value for key, value in registration.items() if key != "registration_content_sha256"})
    registration["registration_content_sha256"] = digest
    monkeypatch.setattr(profile, "REGISTRATION_CONTENT_SHA256", digest)


def _reseal_corpus_for_structure_test(monkeypatch, registration, corpus):
    import agora.evaluation_energy_ma_profile as profile

    raw = json.dumps(corpus, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
    corpus_digest = hashlib.sha256(raw).hexdigest()
    monkeypatch.setattr(profile, "CORPUS_SHA256", corpus_digest)
    monkeypatch.setattr(profile, "CORPUS_CONTENT_SHA256", corpus_digest)
    registration["corpus_sha256"] = corpus_digest
    registration["corpus_content_sha256"] = corpus_digest
    _reseal_registration_for_structure_test(monkeypatch, registration)


def test_case_inventory_and_rubric_name_every_requested_event():
    _, corpus = read_inputs()
    case = corpus["cases"][0]
    inventory = case["item_inventory"]
    assert len(inventory) >= 1
    assert all(item.startswith(("event:", "value:", "status:", "unknown:")) for item in inventory)
    propositions = " ".join(item["statement"] for item in case["evaluation"]["required_propositions"])
    for required in ("2026-08-14", "USD 410 million", "USD 120 million", "USD 530 million", "grid-operator consent"):
        assert required in propositions

    lookalike = corpus["cases"][5]
    event_items = [item for item in lookalike["item_inventory"] if item.startswith("event:")]
    assert len(event_items) >= 2
    event_claims = " ".join(item["statement"] for item in lookalike["evaluation"]["required_propositions"])
    assert "construction facility" in event_claims
    assert "operating joint venture" in event_claims


def test_confirmation_buyer_direction_is_explicit_in_source():
    _, corpus = read_inputs()
    buyer_case = corpus["cases"][6]
    source_text = " ".join(source["text"] for source in buyer_case["sources"])
    assert "Juniper Arc Holdings, as buyer, agreed to acquire" in source_text


def test_confirmation_phase_mix_remains_a_qualification():
    _, corpus = read_inputs()
    phase_case = corpus["cases"][9]
    qualification = phase_case["evaluation"]["qualification"]
    assert "subject to the same phase mix" in qualification["statement"]
    cited = " ".join(span["quote"] for span in qualification["citation_spans"])
    assert "subject to the same phase mix" in cited


def test_negative_acquisition_claims_have_negative_source_anchors():
    _, corpus = read_inputs()
    for case in (corpus["cases"][5], corpus["cases"][11]):
        propositions = case["evaluation"]["required_propositions"]
        no_acquisition = next(prop for prop in propositions if "acquisition" in prop["statement"].lower() and ("neither" in prop["statement"].lower() or "no " in prop["statement"].lower()))
        quoted = " ".join(span["quote"] for span in no_acquisition["citation_spans"]).lower()
        assert "neither source reports an acquisition" in quoted or "no sale agreement" in quoted


def test_confirmation_evidence_paths_differ_from_screen_cases():
    _, corpus = read_inputs()
    screen_approach = corpus["cases"][1]
    confirmation_approach = corpus["cases"][7]
    assert [source["role"] for source in confirmation_approach["sources"]] != [source["role"] for source in screen_approach["sources"]]
    assert "board" in " ".join(source["text"].lower() for source in confirmation_approach["sources"])
    assert "continuing preliminary talks" not in " ".join(source["text"].lower() for source in confirmation_approach["sources"])

    screen_value = corpus["cases"][2]
    confirmation_value = corpus["cases"][8]
    assert [source["role"] for source in confirmation_value["sources"]] != [source["role"] for source in screen_value["sources"]]
    assert [source["role"] for source in confirmation_value["sources"]] == ["consideration bridge table", "auditor reconciliation note", "regulatory tracker"]


def test_registration_freezes_request_construction_settings():
    registration, _ = read_inputs()
    assert {key: registration["request_settings"][key] for key in ("temperature", "stream", "reasoning_policy", "finish_policy", "output_format")} == {
        "temperature": 0,
        "stream": False,
        "reasoning_policy": "provider-default",
        "finish_policy": "require-stop",
        "output_format": "ordinary-text",
    }
    assert registration["request_settings"]["peer_projection"] == ["member_id", "text"]
    assert registration["request_settings"]["peer_json"] == {
        "ensure_ascii": False,
        "sort_keys": True,
        "separators": [", ", ": "],
    }
    assert registration["request_settings"]["answer_selection"] == {
        "single": {"round": 1, "member_id": "arbiter"},
        "council": {"round": 2, "member_id": "arbiter"},
    }
    assert registration["request_settings"]["mechanisms"] == {
        "routing": False,
        "voting": False,
        "judge": False,
        "skeptic": False,
        "adaptive_rounds": False,
    }
    assert registration["request_settings"]["max_request_bytes"] == 65536
    assert registration["request_settings"]["max_response_text_bytes"] == 32768
    assert registration["request_settings"]["max_payload_bytes"] == 2097152


def test_wrong_stage_count_is_rejected_by_structure_after_test_local_reseal(monkeypatch):
    registration, corpus = read_inputs()
    registration["stages"]["screen"] = 5
    _reseal_registration_for_structure_test(monkeypatch, registration)
    with pytest.raises(ValueError):
        validate_registration(registration, corpus)


def test_missing_and_duplicate_quote_anchors_fail_the_span_predicate():
    from agora.evaluation_energy_ma_profile import _valid_span

    source = {"doc-1": "Signed terms include planning consent. The terms are pending."}
    assert _valid_span({"source_id": "doc-1", "quote": "planning consent"}, source) is True
    assert _valid_span({"source_id": "doc-1", "quote": "invented term"}, source) is False
    repeated = {"doc-1": "planning consent; planning consent"}
    assert _valid_span({"source_id": "doc-1", "quote": "planning consent"}, repeated) is False


def test_unanchored_qualification_is_rejected_after_test_local_reseal(monkeypatch):
    registration, corpus = read_inputs()
    corpus["cases"][0]["evaluation"]["qualification"]["citation_spans"][0]["quote"] = "invented words"
    _reseal_corpus_for_structure_test(monkeypatch, registration, corpus)
    with pytest.raises(ValueError):
        validate_registration(registration, corpus)


def test_profile_rejects_string_subclasses_in_corpus():
    class DerivedStr(str):
        pass

    registration, corpus = read_inputs()
    corpus["cases"][0]["cutoff"] = DerivedStr(corpus["cases"][0]["cutoff"])
    with pytest.raises(ValueError):
        validate_registration(registration, corpus)


def test_descriptor_reader_stays_confined_after_parent_directory_swap(tmp_path, monkeypatch):
    import os
    import scripts.check_energy_ma_study as checker

    root = tmp_path.resolve()
    captures = root / "captures"
    captures.mkdir()
    (root / "escape").mkdir()
    (captures / "registration.json").write_bytes(b"inside-root")
    (root / "escape/registration.json").write_bytes(b"outside-root")
    actual_open = os.open
    swapped = False

    def swap_before_leaf_open(path, flags, *args, **kwargs):
        nonlocal swapped
        if Path(os.fspath(path)).name == "registration.json" and not swapped:
            swapped = True
            captures.rename(root / "captures-real")
            captures.symlink_to(root / "escape", target_is_directory=True)
        return actual_open(path, flags, *args, **kwargs)

    monkeypatch.setattr(checker.os, "open", swap_before_leaf_open)
    data = checker._read_bounded(root, "captures/registration.json", 1024)
    assert swapped is True
    assert data == b"inside-root"


def test_descriptor_reader_refuses_leaf_replaced_by_fifo(tmp_path, monkeypatch):
    import os
    import scripts.check_energy_ma_study as checker

    root = tmp_path.resolve()
    (root / "captures").mkdir()
    leaf = root / "captures/registration.json"
    leaf.write_bytes(b"regular-before-race")
    actual_open = os.open
    incoming_leaf_flags = []
    replaced = False

    def replace_with_fifo(path, flags, *args, **kwargs):
        nonlocal replaced
        if Path(os.fspath(path)).name == "registration.json" and not replaced:
            incoming_leaf_flags.append(flags)
            assert flags & os.O_NONBLOCK
            replaced = True
            leaf.unlink()
            os.mkfifo(leaf)
        # The test remains bounded if a mutation removes O_NONBLOCK.
        return actual_open(path, flags | getattr(os, "O_NONBLOCK", 0), *args, **kwargs)

    monkeypatch.setattr(checker.os, "open", replace_with_fifo)
    with pytest.raises(ValueError, match="regular file"):
        checker._read_bounded(root, "captures/registration.json", 1024)
    assert replaced is True
    assert len(incoming_leaf_flags) == 1


def test_descriptor_reader_refuses_directory_as_leaf(tmp_path):
    import scripts.check_energy_ma_study as checker

    root = tmp_path.resolve()
    (root / "captures").mkdir()
    (root / "captures/registration.json").mkdir()
    with pytest.raises(ValueError, match="regular file"):
        checker._read_bounded(root, "captures/registration.json", 1024)


def _energy_case(corpus, case_id):
    return next(case for case in corpus["cases"] if case["case_id"] == case_id)


def test_screen_and_confirmation_questions_request_agreement_date():
    _, corpus = read_inputs()
    for case_id in ("ema-screen-03", "ema-confirmation-07"):
        question = _energy_case(corpus, case_id)["question"].lower()
        assert "agreement date" in question
        assert "announcement date" not in question
        assert "announced date" not in question


def test_screen04_requires_pending_status_and_future_retained_ownership():
    _, corpus = read_inputs()
    case = _energy_case(corpus, "ema-screen-04")
    source2 = case["sources"][1]["text"]
    source3 = case["sources"][2]["text"]
    assert "proposed 35% stake" in source2
    assert "at completion" in source2.lower()
    assert "210 MW" in source2 and "600 MW" in source2
    assert "closing has not occurred" in source3.lower()
    assert "after completion" in source3.lower()
    question = case["question"].lower()
    assert "planned ownership" in question and "current closing status" in question
    propositions = case["evaluation"]["required_propositions"]
    joined = " ".join(item["statement"].lower() for item in propositions)
    assert "closing has not occurred" in joined
    assert "after completion" in joined and "65%" in joined
    assert case["evaluation"]["qualification"]["statement"] in [item["statement"] for item in propositions]
    anchors = " ".join(span["quote"].lower() for item in propositions for span in item["citation_spans"])
    assert "closing has not occurred" in anchors and "after completion" in anchors


def test_screen05_updated_value_proposition_anchors_original_amount():
    _, corpus = read_inputs()
    case = _energy_case(corpus, "ema-screen-05")
    proposition = case["evaluation"]["required_propositions"][1]
    spans = proposition["citation_spans"]
    assert any(span["source_id"] == "ema05-doc1" and "USD 285 million" in span["quote"] for span in spans)
    assert any(span["source_id"] == "ema05-doc2" and "USD 265 million" in span["quote"] for span in spans)
    qualification = case["evaluation"]["qualification"]
    assert qualification["citation_spans"] == spans


def test_confirmation08_binding_rejection_clause_has_its_own_anchor():
    _, corpus = read_inputs()
    case = _energy_case(corpus, "ema-confirmation-08")
    proposition = case["evaluation"]["required_propositions"][0]
    assert any(span["quote"] == "No offer was accepted as binding." for span in proposition["citation_spans"])


def test_confirmation09_party_and_date_clauses_are_anchored():
    _, corpus = read_inputs()
    case = _energy_case(corpus, "ema-confirmation-09")
    proposition = case["evaluation"]["required_propositions"][0]
    quotes = {span["quote"] for span in proposition["citation_spans"]}
    assert "Buyer: Solstice Meridian plc" in quotes
    assert "Target: Granite Reach Networks" in quotes
    assert any("agreement dated 2026-07-19" in quote for quote in quotes)
    assert "Status: signed acquisition agreement" in quotes


