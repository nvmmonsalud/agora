"""Export a completed session without initializing or modifying its database."""

import argparse
import os
from pathlib import Path
import sqlite3

from agora.bundle import BundleError, write_bundle
from agora.config import Settings
from agora.outcomes import COMPLETED_STATUS
from agora.storage import Store
from agora.voting import aggregate_rankings


class _ReadOnlyStore(Store):
    def get_conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(
            self.DB_PATH.resolve().as_uri() + "?mode=ro", uri=True
        )
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA query_only=ON")
        except sqlite3.Error:
            conn.close()
            raise
        return conn


def _ballots(data, summary):
    if not isinstance(summary, dict):
        raise BundleError("Missing peer ballot summary; no bundle written")
    eligible = data["eligible_candidate_ids"]
    if not isinstance(eligible, list) or not all(
        isinstance(candidate, str) and candidate for candidate in eligible
    ):
        raise BundleError("Missing or invalid eligible candidates; no bundle written")
    rankings = summary["matrix"]
    if not isinstance(rankings, dict):
        raise BundleError("Missing or invalid peer ballots; no bundle written")
    # db_vote_summary provides verified, normalized peer ballots. Reuse the
    # scoring owner and the session's eligibility; human votes cannot count.
    aggregate = aggregate_rankings(
        {voter: ranking for voter, ranking in rankings.items() if voter != "human"},
        eligible,
    )
    return {
        "ballot_version": summary["ballot_version"],
        "eligible_candidate_ids": eligible,
        "matrix": aggregate["matrix"],
        "plurality": aggregate["plurality"],
        "leader": aggregate["leader"],
        "n_voters": aggregate["n_voters"],
        "consensus": aggregate["consensus"],
        "human_vote_present": summary["human_vote"] is not None or any(
            vote["voter_id"] == "human" for vote in summary["legacy_votes"]
        ),
    }


def _answer_markdown(data, aggregate):
    if aggregate["consensus"] != "clear":
        raise BundleError(
            f"Peer consensus is {aggregate['consensus']}; no bundle written"
        )
    leader = aggregate["leader"]
    responses = data["responses"]
    if not isinstance(responses, list) or not all(
        isinstance(response, dict) for response in responses
    ):
        raise BundleError("Missing or invalid responses; no bundle written")
    matches = [
        response for response in responses
        if response["member_id"] == leader
        and type(response["round"]) is int and response["round"] == 1
    ]
    if len(matches) != 1:
        raise BundleError(
            "Peer ballot leader must have exactly one round-1 response; "
            "no bundle written"
        )
    response = matches[0]
    if not isinstance(response["member_name"], str) or not response["member_name"]:
        raise BundleError("Selected response missing member_name; no bundle written")
    if not isinstance(response["text"], str):
        raise BundleError("Selected response missing text; no bundle written")
    return (
        "# Answer selected by peer ballot\n\n"
        f"Selected: {response['member_name']} ({leader}), round {response['round']}\n"
        f"Ballot: {aggregate['plurality'][leader]} of {aggregate['n_voters']} "
        "first-choice votes · consensus: clear\n\n"
        + response["text"]
    )


def _bundle_input(data, answer_markdown, ballots):
    if not isinstance(data["id"], str) or not data["id"]:
        raise BundleError("Missing session id; no bundle written")
    fields = (
        "member_id", "member_name", "round", "status", "answer_kind", "text",
        "citations",
    )
    return {
        "session": {key: value for key, value in data.items() if key != "responses"},
        "answers": {
            "answers": [
                {key: response[key] for key in fields}
                for response in data["responses"]
            ]
        },
        "sources": {"sources": data["sources"]},
        "citations": {
            "reports": [
                {
                    "member_id": response["member_id"],
                    "round": response["round"],
                    "report": response["citations"],
                }
                for response in data["responses"]
            ]
        },
        "answer_markdown": answer_markdown,
        "ballots": ballots,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Export a completed Agora session as an evidence bundle (read-only)."
    )
    parser.add_argument("--session", required=True, help="Completed session ID")
    parser.add_argument("--out", required=True, type=Path, help="Empty output directory")
    args = parser.parse_args(argv)

    # Settings.from_env() loads the credential dotenv. Use only the database
    # environment override and the same default, without touching that file.
    db_path = Path(os.environ.get("AGORA_DB_PATH") or Settings().db_path)
    store = _ReadOnlyStore(db_path)
    try:
        data = store.db_get_session(args.session)
        if data is None:
            parser.error(f"Session {args.session!r} not found; no bundle written")
        if data["status"] != COMPLETED_STATUS:
            parser.error(
                f"Session {args.session!r} is not complete "
                f"(status: {data['status']}); no bundle written"
            )
        summary = store.db_vote_summary(args.session)
        ballots = _ballots(data, summary)
        bundle_input = _bundle_input(data, _answer_markdown(data, ballots), ballots)
        path = write_bundle(bundle_input, args.out)
    except sqlite3.Error as exc:
        parser.error(f"Cannot read session {args.session!r}: {exc}; no bundle written")
    except (BundleError, KeyError, TypeError, ValueError, OSError) as exc:
        parser.error(f"Cannot export session {args.session!r}: {exc}")
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
