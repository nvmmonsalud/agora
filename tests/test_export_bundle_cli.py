"""End-to-end: export a real completed session, then read the bundle with no database.

The unit tests in `test_bundle.py` prove the artifact. These prove the pipeline: a session
that actually went through Store, exported by the actual CLI as a subprocess, then opened
from a working directory that contains no database at all.

The local development database has never recorded a completed run (only `legacy_unverified`
and `partial`, with zero frozen candidates), so this seeds one through the Store API.

The seed is deliberately adversarial about selection: the winner is **neither first in member
order nor the longest answer**, so an implementation that picks `responses[0]` or the longest
text fails instead of passing by coincidence.

Three seeding traps, each of which failed silently before it failed loudly:

- responses must go through `db_save_member_outcome`; `db_save_response` writes
  `legacy_unverified` rows that `db_store_eligibility` deliberately refuses to freeze;
- member ids must exist in the curated council, because eligibility intersects with
  `COUNCIL_BY_ID` — invented ids freeze zero candidates and every ballot is then refused;
- sources must be `prepare_sources()` output and fingerprinted into the provenance record, or
  `read_bound_sources` drops them.
"""

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from agora.bundle import BundleError, read_bundle
from agora.citations import CITATION_POLICY
from agora.outcomes import MemberOutcome
from agora.provenance import SCHEMA_VERSION
from agora.sources import prepare_sources, source_metadata
from agora.storage import Store

ROOT = Path(__file__).resolve().parents[1]
QUESTION = "Was the filing submitted late?"
PASSAGE = "The filing was submitted late."

# Order matters: herald is first, seer wins. Lengths are also inverted — herald's text is the
# longest, seer's the shortest — so "first" and "longest" are both wrong answers.
MEMBERS = [("herald", "The Herald"), ("scholar", "The Scholar"), ("seer", "The Seer")]
CLEAR_RANKING = ["seer", "herald", "scholar"]


def _completed_session(db_path, *, rankings=None, human_vote=None):
    """Seed a completed session whose peer ballots have a clear leader (seer)."""
    store = Store(db_path)
    store.db_init()
    session_id = "sess-e2e-bundle"
    rows = prepare_sources([{"name": "filing.txt", "text": PASSAGE, "filename": "filing.txt"}])
    store.db_begin_session(
        session_id,
        QUESTION,
        sources=rows,
        provenance={
            "schema_version": SCHEMA_VERSION,
            "engine_version": "test-seed",
            "citation_policy": CITATION_POLICY,
            "sources": source_metadata(rows),
        },
    )
    source_id = rows[0]["id"]
    texts = {
        "herald": "The filing was submitted late by the registrar, who noted the delay at length "
                  "in the covering memorandum and in two follow-up notes.",
        "scholar": "It was submitted on time according to the second page.",
        "seer": f"Late. [{source_id}:L1-L1]",
    }
    for member_id, name in MEMBERS:
        store.db_save_member_outcome(
            session_id, 1,
            MemberOutcome(member_id=member_id, member_name=name, status="completed",
                          text=texts[member_id], elapsed=1.0, tokens=10, tokens_estimated=False),
        )

    store.db_store_eligibility(session_id)
    eligible = store.db_vote_summary(session_id)["eligible_candidate_ids"]
    assert set(eligible) == {m for m, _ in MEMBERS}, f"seed failed to freeze candidates: {eligible}"

    for voter, ranking in rankings or [(m, list(CLEAR_RANKING)) for m, _ in MEMBERS]:
        store.db_save_ballot(session_id, voter, {"ranking": ranking})
    if human_vote:
        store.db_save_vote(session_id, "human", human_vote)

    store.db_finalize_session(session_id, "completed")
    return session_id, source_id, texts


@pytest.fixture
def db_path(tmp_path):
    return tmp_path / "agora-test.db"


def _run_cli(db_path, session_id, out_dir):
    env = {**os.environ, "AGORA_DB_PATH": str(db_path)}
    return subprocess.run(
        [sys.executable, "-m", "scripts.export_bundle",
         "--session", session_id, "--out", str(out_dir)],
        cwd=str(ROOT), capture_output=True, text=True, timeout=120, env=env,
    )


def test_export_then_read_elsewhere(db_path, tmp_path):
    session_id, _, _ = _completed_session(db_path)
    out = tmp_path / "bundle"

    completed = _run_cli(db_path, session_id, out)
    assert completed.returncode == 0, completed.stderr

    elsewhere = tmp_path / "no-database-here"
    elsewhere.mkdir()
    cwd = os.getcwd()
    try:
        os.chdir(elsewhere)
        bundle = read_bundle(out)
    finally:
        os.chdir(cwd)

    manifest = bundle["manifest"]
    assert manifest["mechanical_only"] is True
    assert manifest["claim_support"] == "not_evaluated"
    assert manifest["session_id"] == session_id
    assert not list(elsewhere.iterdir()), "reading must not write beside itself"


def test_manifest_counts_describe_the_contents(db_path, tmp_path):
    """A manifest that under-reports while carrying evidence is a misrepresentation."""
    session_id, _, _ = _completed_session(db_path)
    out = tmp_path / "bundle"
    assert _run_cli(db_path, session_id, out).returncode == 0
    bundle = read_bundle(out)
    counts = bundle["manifest"]["counts"]

    assert counts["answers"] == len(MEMBERS)
    assert counts["members"] == len(MEMBERS)
    assert counts["sources"] == 1
    assert counts["citations"] >= 1, "citations.json carries resolved items; the count cannot be 0"
    assert bundle["manifest"]["citation_report_version"] == 1


def test_answer_md_names_the_ballot_selection_and_stays_verbatim(db_path, tmp_path):
    session_id, _, texts = _completed_session(db_path)
    out = tmp_path / "bundle"
    assert _run_cli(db_path, session_id, out).returncode == 0

    answer = read_bundle(out)["answer_markdown"]

    assert "peer ballot" in answer.lower()
    assert "consensus: clear" in answer.lower()
    assert "Selected: The Seer (seer)" in answer, "selection must follow the ballots, not order"
    assert texts["seer"] in answer
    assert texts["herald"] not in answer, "the longest answer must not be selected by length"


def test_ballots_are_in_the_bundle_and_reproduce_the_selection(db_path, tmp_path):
    """Without the ballots the selection is an assertion; with them it is checkable."""
    session_id, _, _ = _completed_session(db_path)
    out = tmp_path / "bundle"
    assert _run_cli(db_path, session_id, out).returncode == 0
    bundle = read_bundle(out)

    ballots = bundle["ballots"]
    assert ballots["leader"] == "seer"
    assert ballots["consensus"] == "clear"
    assert ballots["n_voters"] == len(MEMBERS)
    # A member's own first choice is not counted as a peer vote, so the winner has
    # len(MEMBERS) - 1 first-choice votes from the other members.
    assert ballots["plurality"]["seer"] == len(MEMBERS) - 1
    assert max(ballots["plurality"], key=ballots["plurality"].get) == "seer"
    assert set(ballots["eligible_candidate_ids"]) == {m for m, _ in MEMBERS}
    assert set(ballots["matrix"]) <= {m for m, _ in MEMBERS}


def test_human_vote_does_not_change_the_selection(db_path, tmp_path):
    """Peer consensus excludes the replaceable human ballot."""
    session_id, _, _ = _completed_session(db_path, human_vote="herald")
    out = tmp_path / "bundle"
    assert _run_cli(db_path, session_id, out).returncode == 0
    bundle = read_bundle(out)

    assert bundle["ballots"]["leader"] == "seer"
    assert "Selected: The Seer (seer)" in bundle["answer_markdown"]


def test_every_citation_is_resolved_or_explicitly_unresolved(db_path, tmp_path):
    """The acceptance criterion: no silent citation drops."""
    session_id, source_id, _ = _completed_session(db_path)
    out = tmp_path / "bundle"
    assert _run_cli(db_path, session_id, out).returncode == 0
    bundle = read_bundle(out)

    source_ids = {s["id"] for s in bundle["sources"].get("sources", []) if isinstance(s, dict)}
    reports = bundle["citations"].get("reports", [])
    answers = bundle["answers"].get("answers", [])
    assert len(reports) == len(answers), "every response must carry its own citation report"

    resolved = 0
    for entry in reports:
        report = entry["report"]
        assert report.get("mechanical_only") is True
        items = report.get("items", [])
        for item in items:
            if item.get("status") == "resolved":
                resolved += 1
                assert item.get("source_id") in source_ids, f"citation lost its source: {item}"

    assert resolved >= 1, "the seed contains a canonical citation; it must resolve, not vanish"
    assert source_id in source_ids


def test_cli_refuses_when_the_ballot_is_split(db_path, tmp_path):
    session_id, _, _ = _completed_session(
        db_path,
        rankings=[("herald", ["herald", "scholar", "seer"]),
                  ("scholar", ["scholar", "herald", "seer"])],
    )
    out = tmp_path / "bundle"

    completed = _run_cli(db_path, session_id, out)

    assert completed.returncode == 2, completed.stdout + completed.stderr
    assert "split" in (completed.stdout + completed.stderr).lower()
    assert not out.exists() or not any(out.iterdir())


def test_tampering_with_an_exported_bundle_is_refused(db_path, tmp_path):
    session_id, _, _ = _completed_session(db_path)
    out = tmp_path / "bundle"
    assert _run_cli(db_path, session_id, out).returncode == 0

    (out / "sources.json").write_text(json.dumps({"sources": []}), encoding="utf-8")

    with pytest.raises(BundleError):
        read_bundle(out)
