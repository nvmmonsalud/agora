"""
app.py — Agora Phase 4 backend.

Final feature set:
  - Multi-round orchestration (Phase 3)
  - Persistent session history (SQLite)
  - Markdown export endpoint
  - Member attribution stats
  - Health + metrics endpoints
  - Configurable per-member reasoning budget
"""
import os
import sys
import time
import json
import html
import asyncio
import anyio
import sqlite3
import traceback
import uuid
from pathlib import Path
from urllib.parse import quote, urlsplit
from contextlib import asynccontextmanager
from dataclasses import replace
from typing import AsyncGenerator, Optional
from agora.llm import CallGateway, CallResult, no_permit
from agora.runner import SessionScheduler, QueueFull, heartbeat_events, provider_slot
from agora.outcomes import MemberOutcome, RunOutcome, TERMINAL_STATUSES
from agora.voting import normalize_ballot, aggregate_rankings, ANSWER_EXCERPT_CHARS

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, StreamingResponse, JSONResponse
from openai import AsyncOpenAI

# Phase 6: council templates marketplace
from templates import TEMPLATES, resolve_members

# Phase 6: async background deliberation + Telegram DM
from notify import send as _telegram_send
from agora.security import (COOKIE_NAME, CouncilRequest, UploadRequest, VoteRequest,
                            configure_local_security, parse_request)

load_dotenv(Path.home() / ".hermes" / ".env")
API_KEY = os.getenv("OLLAMA_API_KEY")
BASE_URL = os.getenv("OLLAMA_BASE_URL", "https://ollama.com/v1")

if not API_KEY:
    print("OLLAMA_API_KEY missing", file=sys.stderr)
    sys.exit(1)

client = AsyncOpenAI(api_key=API_KEY, base_url=BASE_URL, max_retries=0)

# --- Token accounting + retry tunables (probe-verified 2026-10-03) ---
# Ollama Cloud DOES honour stream_options={"include_usage": true}: it closes the
# stream with a chunk whose `choices` is empty and whose `usage` carries the real
# counts, e.g.  ...,"choices":[],"usage":{"prompt_tokens":69,...,"total_tokens":89}
# That chunk used to hit `if not chunk.choices: continue` and be discarded, so
# "tokens" was really a count of streaming chunks.
INCLUDE_USAGE = True
# Kept at module scope so tests can shrink the backoff instead of sleeping.
RETRY_BASE_DELAY = 2.0
RETRY_ATTEMPTS = 4
CALL_TIMEOUT = float(os.getenv("AGORA_CALL_TIMEOUT", "180"))
SESSION_TIMEOUT = float(os.getenv("AGORA_SESSION_TIMEOUT", "900"))
HEARTBEAT_INTERVAL = float(os.getenv("AGORA_HEARTBEAT_INTERVAL", "10"))
if min(CALL_TIMEOUT, SESSION_TIMEOUT, HEARTBEAT_INTERVAL) <= 0:
    raise ValueError("Agora timeouts and heartbeat interval must be positive")
SCHEDULER = SessionScheduler(max_active=int(os.getenv("AGORA_MAX_ACTIVE", "2")),
                             max_queued=int(os.getenv("AGORA_MAX_QUEUED", "4")))
PROVIDER_PERMIT_FACTORY = provider_slot
RETRYABLE_STATUS = {429, 500, 502, 503, 504}
# Reasoning-heavy tags burn the visible-content budget on chain-of-thought.
REASONING_MODELS = {"nemotron-3-super", "nemotron-3-ultra", "nemotron-3-nano:30b-cloud"}


def estimate_tokens(text: str) -> int:
    """Fallback when the provider reports no usage. ~4 chars per token, never 0."""
    return max(1, len(text) // 4)

# --- Council ---
COUNCIL = [
    {"id": "herald",    "model": "gpt-oss:20b-cloud",         "name": "The Herald",   "emoji": "⚡", "role": "Classifies & routes",
     "system": "You are The Herald — sharp, brief, decisive."},
    {"id": "scholar",   "model": "nemotron-3-nano:30b-cloud", "name": "The Scholar",  "emoji": "🔍", "role": "Long context",
     "system": "You are The Scholar — patient, thorough, with vast memory. Surface hidden connections and synthesize large inputs."},
    {"id": "seer",      "model": "gemma4:31b",                "name": "The Seer",     "emoji": "👁️", "role": "Vision + code",
     "system": "You are The Seer — vivid, visual, creative. See images, code, and patterns others miss."},
    {"id": "sage",      "model": "gpt-oss:120b-cloud",        "name": "The Sage",     "emoji": "🧠", "role": "Deep reasoning",
     "system": "You are The Sage — rigorous, logical, methodical. Reason step by step."},
    {"id": "moderator", "model": "nemotron-3-super",          "name": "The Moderator","emoji": "🎭", "role": "Synthesizes",
     "system": "You are The Moderator — diplomatic, clear, balanced. Synthesize voices, surface tensions, ask precise follow-ups."},
    {"id": "arbiter",   "model": "nemotron-3-ultra",          "name": "The Arbiter",  "emoji": "👑", "role": "Final synthesis",
     "system": "You are The Arbiter — decisive, synthesizing, final. Cite which members said what and write the strongest answer."},
]
COUNCIL_BY_ID = {m["id"]: m for m in COUNCIL}

# --- SQLite persistence ---
# Testability seam: tests set AGORA_DB_PATH to a temp file so the real agora.db
# is never touched (and so the suite can run without a live database).
DB_PATH = Path(os.getenv("AGORA_DB_PATH") or (Path(__file__).parent / "agora.db"))


def get_conn() -> sqlite3.Connection:
    """Open a SQLite connection with the pragmas EVERY call site needs.

    These are per-connection settings (not stored in the database header), so
    applying them once in db_init() is not enough — a bare sqlite3.connect()
    elsewhere silently loses them. Hence one helper, used everywhere:
      * journal_mode=WAL   idempotent; lets readers run during a write
      * busy_timeout=5000  wait for a lock instead of raising SQLITE_BUSY
      * synchronous=NORMAL WAL-safe durability/speed tradeoff
      * foreign_keys=ON    OFF by default in SQLite; the schema declares FKs
                           that were previously decorative
    """
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def db_init():
    """Create tables if missing. Safe to call on every import."""
    conn = get_conn()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS sessions (
            id TEXT PRIMARY KEY,
            question TEXT NOT NULL,
            intent TEXT,
            route TEXT,
            created_at REAL NOT NULL,
            elapsed_total REAL,
            total_tokens INTEGER,
            agreement_before REAL,
            agreement_after REAL,
            fault_line TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS responses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            member_id TEXT NOT NULL,
            member_name TEXT NOT NULL,
            round INTEGER NOT NULL,
            text TEXT NOT NULL,
            elapsed REAL,
            tokens INTEGER,
            reasoning_tokens INTEGER,
            FOREIGN KEY (session_id) REFERENCES sessions(id)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS votes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            voter_id TEXT NOT NULL,
            voted_for_id TEXT NOT NULL,
            reason TEXT,
            created_at REAL NOT NULL,
            ranking TEXT,
            FOREIGN KEY (session_id) REFERENCES sessions(id)
        )
    """)
    # Additive migration: rows written before token accounting was fixed hold
    # CHUNK counts, not token counts. Mark them so they can be excluded/flagged
    # rather than silently averaged in with real numbers. ALTER TABLE has no
    # IF NOT EXISTS, so probe first.
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(responses)")}
    if "tokens_estimated" not in cols:
        conn.execute("ALTER TABLE responses ADD COLUMN tokens_estimated INTEGER DEFAULT 1")
    vcols = {r["name"] for r in conn.execute("PRAGMA table_info(votes)")}
    if "ranking" not in vcols:
        conn.execute("ALTER TABLE votes ADD COLUMN ranking TEXT")
    if "ballot_version" not in vcols:
        conn.execute("ALTER TABLE votes ADD COLUMN ballot_version INTEGER NOT NULL DEFAULT 0")
    # Historical duplicates remain version 0; never delete/rewrite them to add
    # uniqueness. Only new, explicitly canonical ballots share this index.
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_canonical_ballot "
                 "ON votes(session_id, voter_id) WHERE ballot_version=1")
    scols = {r["name"] for r in conn.execute("PRAGMA table_info(sessions)")}
    for col, decl in (("agreement_before", "REAL"), ("agreement_after", "REAL"),
                      ("fault_line", "TEXT")):
        if col not in scols:
            conn.execute(f"ALTER TABLE sessions ADD COLUMN {col} {decl}")
    # Additive M1.2 migration. Historical finalization is NOT proof of success.
    for col, decl in (
        ("status", "TEXT NOT NULL DEFAULT 'legacy_unverified'"),
        ("template_id", "TEXT"), ("mode", "TEXT"), ("options", "TEXT"),
        ("started_at", "REAL"), ("finished_at", "REAL"),
        ("error_code", "TEXT"), ("outcome_version", "INTEGER DEFAULT 0"),
        ("metric_status", "TEXT NOT NULL DEFAULT 'unavailable'"),
        ("eligible_candidate_ids", "TEXT"),
        ("ballot_names", "TEXT"), ("ballot_version", "INTEGER NOT NULL DEFAULT 0"),
    ):
        if col not in scols:
            conn.execute(f"ALTER TABLE sessions ADD COLUMN {col} {decl}")
    for col, decl in (
        ("status", "TEXT NOT NULL DEFAULT 'legacy_unverified'"),
        ("answer_kind", "TEXT NOT NULL DEFAULT 'unverified'"),
        ("finish_reason", "TEXT"), ("error_code", "TEXT"),
    ):
        if col not in cols:
            conn.execute(f"ALTER TABLE responses ADD COLUMN {col} {decl}")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_responses_session ON responses(session_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_responses_round ON responses(session_id, round)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_votes_session ON votes(session_id)")
    # One row per LLM call. The free tier resets every 5h/7d and a deliberation is
    # 8+ calls, so knowing per-model spend is the difference between "quota is
    # fine" and "silently 429ing on the next question".
    conn.execute("""
        CREATE TABLE IF NOT EXISTS usage (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            model TEXT NOT NULL,
            day TEXT NOT NULL,
            tokens INTEGER NOT NULL DEFAULT 0,
            created_at REAL NOT NULL
        )
    """)
    usage_columns = {row[1] for row in conn.execute("PRAGMA table_info(usage)")}
    for column, declaration in {
        "session_id": "TEXT", "phase": "TEXT", "member_id": "TEXT", "provider": "TEXT",
        "attempt": "INTEGER", "outcome": "TEXT", "started_at": "REAL",
        "finished_at": "REAL", "prompt_tokens": "INTEGER",
        "completion_tokens": "INTEGER", "total_tokens": "INTEGER",
        "usage_source": "TEXT NOT NULL DEFAULT 'legacy_unattributed'",
    }.items():
        if column not in usage_columns:
            conn.execute(f"ALTER TABLE usage ADD COLUMN {column} {declaration}")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_usage_session ON usage(session_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_usage_day ON usage(day, model)")
    conn.commit()
    conn.close()

db_init()

def db_begin_session(session_id: str, question: str, *, status: str = "running",
                     template_id: Optional[str] = None, mode: str = "foreground",
                     options: Optional[dict] = None):
    """Admit a durable parent before scheduling or any child writes."""
    if status not in {"queued", "running"}:
        raise ValueError("invalid admission state")
    options = options or {}
    now = time.time()
    conn = get_conn()
    try:
        conn.execute(
            "INSERT INTO sessions (id, question, created_at, status, template_id, mode, options, "
            "started_at, outcome_version, metric_status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?) "
            "ON CONFLICT(id) DO NOTHING",
            (session_id, question, now, status, template_id, mode, json.dumps(options),
             now if status == "running" else None,
             "not_requested" if options.get("skip_round2") else "pending"),
        )
        conn.commit()
    finally:
        conn.close()


def db_start_session(session_id: str):
    conn = get_conn()
    try:
        changed = conn.execute(
            "UPDATE sessions SET status='running', started_at=? WHERE id=? AND status='queued'",
            (time.time(), session_id),
        ).rowcount
        conn.commit()
        if changed != 1:
            raise ValueError("session is not queued")
    finally:
        conn.close()


def _close_running_members(conn, session_id: Optional[str] = None):
    """Repair child state in the SAME transaction as the terminal parent."""
    terminals = tuple(sorted(TERMINAL_STATUSES))
    placeholders = ",".join("?" for _ in terminals)
    conn.execute(
        "UPDATE responses AS r SET status=CASE "
        "WHEN (SELECT status FROM sessions WHERE id=r.session_id)='legacy_unverified' THEN 'legacy_unverified' "
        "WHEN (SELECT status FROM sessions WHERE id=r.session_id) IN ('cancelled','interrupted') THEN 'cancelled' "
        "WHEN TRIM(COALESCE(text,''))<>'' THEN 'partial' ELSE 'failed' END, "
        "answer_kind=CASE WHEN (SELECT status FROM sessions WHERE id=r.session_id)='legacy_unverified' "
        "THEN 'unverified' WHEN TRIM(COALESCE(text,''))<>'' THEN 'visible' ELSE 'no_visible_answer' END, "
        "error_code=CASE (SELECT status FROM sessions WHERE id=r.session_id) "
        "WHEN 'interrupted' THEN 'process_interrupted' WHEN 'cancelled' THEN 'cancelled' "
        "ELSE 'member_outcome_unavailable' END "
        "WHERE r.status='running' AND r.session_id IN "
        f"(SELECT id FROM sessions WHERE status IN ({placeholders})) "
        "AND (? IS NULL OR r.session_id=?)",
        terminals + (session_id, session_id),
    )


def db_finalize_session(session_id: str, status: str, *, error_code: Optional[str] = None,
                        run: Optional[RunOutcome] = None):
    """Compare-and-set: a terminal row cannot accidentally become completed."""
    if status not in TERMINAL_STATUSES - {"legacy_unverified"}:
        raise ValueError("invalid terminal state")
    conn = get_conn()
    try:
        row = conn.execute("SELECT status, started_at, metric_status FROM sessions WHERE id=?", (session_id,)).fetchone()
        if row is None:
            raise ValueError("unknown session")
        stranded = conn.execute(
            "SELECT 1 FROM responses WHERE session_id=? AND status='running' LIMIT 1",
            (session_id,),
        ).fetchone()
        if stranded and row["status"] in {"queued", "running"} and status in {"completed", "failed"}:
            useful = conn.execute(
                "SELECT 1 FROM responses WHERE session_id=? AND TRIM(COALESCE(text,''))<>'' LIMIT 1",
                (session_id,),
            ).fetchone()
            status = "partial" if useful else "failed"
            error_code = error_code or "member_outcome_unavailable"
        now = time.time()
        elapsed = now - row["started_at"] if row["started_at"] is not None else None
        metric_status = run.metric_status if run else row["metric_status"]
        if metric_status == "pending":
            metric_status = "unavailable"
        if run:
            conn.execute(
                "UPDATE sessions SET intent=?, route=?, total_tokens=? WHERE id=? AND status IN ('queued','running')",
                (run.intent, json.dumps(run.route), run.total_tokens, session_id),
            )
        conn.execute(
            "UPDATE sessions SET status=?, error_code=?, finished_at=?, elapsed_total=?, metric_status=? "
            "WHERE id=? AND status IN ('queued','running')",
            (status, error_code, now, elapsed, metric_status, session_id),
        )
        _close_running_members(conn, session_id)
        conn.commit()
    finally:
        conn.close()


def recover_interrupted_sessions():
    """Only the single-process startup invokes this; never on a poll or import."""
    conn = get_conn()
    try:
        now = time.time()
        conn.execute(
            "UPDATE sessions SET status='interrupted', error_code='process_interrupted', finished_at=?, "
            "elapsed_total=NULL, metric_status=CASE WHEN metric_status='pending' THEN 'unavailable' ELSE metric_status END "
            "WHERE status IN ('queued','running')", (now,),
        )
        _close_running_members(conn)  # Includes historical stranded terminal children.
        conn.commit()
    finally:
        conn.close()


def db_save_session(session_id: str, question: str, intent: str, route: list,
                     elapsed_total: float, total_tokens: int):
    """Legacy fixture/import upsert; never certifies a run outcome.

    New production runs use db_begin_session/db_finalize_session instead.

    Deliberately NOT "INSERT OR REPLACE": REPLACE deletes the conflicting parent
    row first, which with foreign_keys=ON would orphan (and now, correctly,
    reject) the child responses already written under this session.
    """
    conn = get_conn()
    try:
        conn.execute(
            "INSERT INTO sessions (id, question, intent, route, created_at, elapsed_total, total_tokens) "
            "VALUES (?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET "
            "  question=excluded.question, intent=excluded.intent, route=excluded.route, "
            "  elapsed_total=excluded.elapsed_total, total_tokens=excluded.total_tokens",
            (session_id, question, intent, json.dumps(route), time.time(), elapsed_total, total_tokens)
        )
        conn.commit()
    finally:
        conn.close()

def db_save_response(session_id: str, member_id: str, member_name: str,
                     round_num: int, text: str, elapsed: float,
                     tokens: int, reasoning_tokens: int,
                     tokens_estimated: int = 1):
    """Legacy fixture/import write; new runs must use db_save_member_outcome.

    Omitted outcome fields deliberately remain legacy_unverified/unverified.
    tokens_estimated defaults to 1 rather than claiming observed usage.
    """
    conn = get_conn()
    try:
        conn.execute(
            "INSERT INTO responses (session_id, member_id, member_name, round, text, elapsed, tokens, reasoning_tokens, tokens_estimated) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (session_id, member_id, member_name, round_num, text, elapsed, tokens, reasoning_tokens, tokens_estimated)
        )
        conn.commit()
    finally:
        conn.close()

def db_get_session(session_id: str) -> Optional[dict]:
    conn = get_conn()
    try:
        session = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
        if not session:
            return None
        responses = conn.execute(
            "SELECT * FROM responses WHERE session_id = ? ORDER BY round, id",
            (session_id,)
        ).fetchall()
    finally:
        conn.close()
    return {
        "id": session["id"],
        "question": session["question"],
        "intent": session["intent"],
        "route": json.loads(session["route"]) if session["route"] else [],
        "created_at": session["created_at"],
        "elapsed_total": session["elapsed_total"],
        "total_tokens": session["total_tokens"],
        "agreement_before": session["agreement_before"],
        "agreement_after": session["agreement_after"],
        "fault_line": session["fault_line"],
        "status": session["status"], "template_id": session["template_id"],
        "mode": session["mode"], "options": json.loads(session["options"]) if session["options"] else {},
        "started_at": session["started_at"], "finished_at": session["finished_at"],
        "error_code": session["error_code"], "outcome_version": session["outcome_version"],
        "metric_status": session["metric_status"],
        "eligible_candidate_ids": json.loads(session["eligible_candidate_ids"]) if session["eligible_candidate_ids"] is not None else None,
        "ballot_version": session["ballot_version"],
        "responses": [dict(r) for r in responses],
        "usage": db_call_usage(session_id),
    }


def db_save_vote(session_id: str, voter_id: str, voted_for_id: str, reason: str = "",
                 ranking: str = ""):
    conn = get_conn()
    try:
        conn.execute(
            "INSERT INTO votes (session_id, voter_id, voted_for_id, reason, created_at, ranking) VALUES (?, ?, ?, ?, ?, ?)",
            (session_id, voter_id, voted_for_id, reason, time.time(), ranking)
        )
        conn.commit()
    finally:
        conn.close()


def db_store_eligibility(session_id: str):
    """Freeze completed visible R1 candidates once; never infer legacy success."""
    conn = get_conn()
    try:
        conn.execute("BEGIN IMMEDIATE")
        session = conn.execute("SELECT status, outcome_version, ballot_version FROM sessions WHERE id=?", (session_id,)).fetchone()
        if not session or session["status"] != "running" or session["outcome_version"] != 1:
            raise ValueError("eligibility requires an active verified run")
        if session["ballot_version"] == 0:
            rows = conn.execute("SELECT member_id, member_name, text, status, answer_kind FROM responses WHERE session_id=? AND round=1 ORDER BY id", (session_id,)).fetchall()
            names = {r["member_id"]: r["member_name"] for r in rows
                     if r["member_id"] in COUNCIL_BY_ID and r["status"] == "completed"
                     and r["answer_kind"] == "visible" and r["text"].strip()}
            conn.execute("UPDATE sessions SET eligible_candidate_ids=?, ballot_names=?, ballot_version=1 WHERE id=?",
                         (json.dumps(sorted(names)), json.dumps(names), session_id))
        conn.commit()
    finally:
        conn.close()


def db_save_ballot(session_id: str, voter_id: str, payload: dict):
    """One canonical ballot per voter, replaced atomically under the frozen set.

    Peer ballots are run-owned and cannot arrive after terminalization. Human
    replacement is intentional local feedback, stored separately from peers.
    """
    conn = get_conn()
    try:
        conn.execute("BEGIN IMMEDIATE")
        session = conn.execute("SELECT status, ballot_version, eligible_candidate_ids FROM sessions WHERE id=?", (session_id,)).fetchone()
        if session is None:
            raise HTTPException(404, "session not found")
        if session["ballot_version"] != 1:
            raise HTTPException(409, "ballot eligibility unavailable or unverified")
        valid = json.loads(session["eligible_candidate_ids"])
        if voter_id != "human" and (session["status"] != "running" or voter_id not in valid):
            raise HTTPException(409, "peer voter is not active and eligible")
        try:
            ballot = normalize_ballot(payload, voter_id, valid)
        except ValueError as exc:
            raise HTTPException(422, "invalid ballot fields") from exc
        if not ballot["ranking"]:
            raise HTTPException(422, "no eligible answer ranked")
        conn.execute(
            "INSERT INTO votes (session_id,voter_id,voted_for_id,reason,created_at,ranking,ballot_version) "
            "VALUES (?,?,?,?,?,?,1) ON CONFLICT(session_id,voter_id) WHERE ballot_version=1 "
            "DO UPDATE SET voted_for_id=excluded.voted_for_id,reason=excluded.reason,"
            "created_at=excluded.created_at,ranking=excluded.ranking",
            (session_id, voter_id, ballot["ranking"][0], ballot["reason"], time.time(), json.dumps(ballot["ranking"])),
        )
        conn.commit()
    finally:
        conn.close()


def db_vote_summary(session_id: str) -> Optional[dict]:
    """One consistent read snapshot and one scoring owner for all projections."""
    conn = get_conn()
    try:
        conn.execute("BEGIN")
        session = conn.execute("SELECT eligible_candidate_ids,ballot_names,ballot_version,options FROM sessions WHERE id=?", (session_id,)).fetchone()
        if session is None:
            return None
        rows = [dict(r) for r in conn.execute("SELECT voter_id,voted_for_id,reason,created_at,ranking,ballot_version FROM votes WHERE session_id=? ORDER BY created_at,id", (session_id,))]
    finally:
        conn.close()
    verified = session["ballot_version"] == 1
    valid = json.loads(session["eligible_candidate_ids"]) if verified else []
    names = json.loads(session["ballot_names"]) if verified else {}
    options = json.loads(session["options"] or "{}") if verified else {}
    ballots, human = {}, None
    for row in rows:
        if row["ballot_version"] != 1 or not verified:
            continue
        voter = row["voter_id"]
        if voter != "human" and voter not in valid:
            continue
        try:
            ballot = normalize_ballot({"ranking": json.loads(row["ranking"]), "reason": row["reason"]}, voter, valid)
        except (ValueError, TypeError):
            continue
        if not ballot["ranking"]:
            continue
        row = {**row, "voted_for_id": ballot["ranking"][0], "ranking": json.dumps(ballot["ranking"]), "reason": ballot["reason"]}
        if voter == "human":
            human = row
        else:
            ballots[voter] = row
    agg = aggregate_rankings({voter: json.loads(row["ranking"]) for voter, row in ballots.items()}, valid)
    return {"session_id": session_id, **agg, "tally": agg["plurality"],
            "names": names, "eligible_candidate_ids": valid, "ballot_version": session["ballot_version"],
            "ballot_status": "verified" if verified else "unverified",
            "unavailable_voter_ids": [v for v in valid if v != "arbiter" and v not in ballots]
                                     if verified and not options.get("skip_vote") else [],
            "votes": list(ballots.values()) + ([human] if human else []), "human_vote": human,
            "legacy_votes": [row for row in rows if row["ballot_version"] != 1]}


def db_save_consensus(session_id: str, before, after, fault_line: str):
    """Store the convergence measurement on the session row."""
    conn = get_conn()
    try:
        conn.execute(
            "UPDATE sessions SET agreement_before = ?, agreement_after = ?, fault_line = ? WHERE id = ?",
            (before, after, fault_line, session_id),
        )
        conn.commit()
    finally:
        conn.close()


def db_get_votes(session_id: str) -> list:
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT voter_id, voted_for_id, reason, created_at, ranking, ballot_version FROM votes WHERE session_id = ? ORDER BY created_at, id",
            (session_id,)
        ).fetchall()
    finally:
        conn.close()
    return [dict(r) for r in rows]

def db_call_usage(session_id: Optional[str]) -> dict:
    conn = get_conn()
    try:
        rows = conn.execute("SELECT * FROM usage WHERE session_id=? ORDER BY id", (session_id,)).fetchall()
    finally:
        conn.close()
    return {"calls": len(rows), "total_tokens": sum(row["total_tokens"] or 0 for row in rows),
            "estimated_calls": sum(row["usage_source"] == "estimated" for row in rows),
            "unknown_calls": sum(row["usage_source"] == "unknown" for row in rows),
            "ledger": [dict(row) for row in rows]}


def _gateway(run=None, phase="member", member_id=None, model=None):
    def record(entry):
        conn = get_conn()
        try:
            values = dict(model=model, day=time.strftime("%Y-%m-%d"),
                          tokens=entry["total_tokens"] or 0, created_at=time.time(),
                          session_id=run.session_id if run else None,
                          phase=phase, member_id=member_id,
                          provider=urlsplit(BASE_URL).hostname or "openai-compatible", **entry)
            columns = ",".join(values)
            conn.execute(f"INSERT INTO usage ({columns}) VALUES ({','.join('?' for _ in values)})", tuple(values.values()))
            conn.commit()
        finally:
            conn.close()
        if run is not None:
            run.total_tokens += entry["total_tokens"] or 0
    def budget_check():
        if run is None:
            return False
        session = db_get_session(run.session_id)
        limit = (session or {}).get("options", {}).get("max_session_tokens", 0)
        return limit > 0 and run.total_tokens >= limit
    return CallGateway(lambda: client, record, permit_factory=PROVIDER_PERMIT_FACTORY,
                       attempts=RETRY_ATTEMPTS, base_delay=RETRY_BASE_DELAY,
                       retryable=RETRYABLE_STATUS, timeout=CALL_TIMEOUT,
                       budget_check=budget_check)


def db_record_usage(model: str, tokens: int) -> None:
    """Append one LLM call to today's ledger."""
    conn = get_conn()
    try:
        conn.execute(
            "INSERT INTO usage (model, day, tokens, created_at) VALUES (?, ?, ?, ?)",
            (model, time.strftime("%Y-%m-%d"), int(tokens or 0), time.time()),
        )
        conn.commit()
    finally:
        conn.close()


def db_quota_today() -> dict:
    """Per-model call/token totals for today."""
    conn = get_conn()
    today = time.strftime("%Y-%m-%d")
    try:
        rows = conn.execute(
            "SELECT model, COUNT(*) AS calls, COALESCE(SUM(tokens), 0) AS tokens, "
            "SUM(usage_source='estimated') AS estimated_calls, "
            "SUM(usage_source='unknown') AS unknown_calls, "
            "SUM(usage_source='legacy_unattributed') AS legacy_calls "
            "FROM usage WHERE day = ? GROUP BY model ORDER BY calls DESC",
            (today,),
        ).fetchall()
    finally:
        conn.close()
    by_model = [dict(r) for r in rows]
    return {
        "day": today,
        "by_model": by_model,
        "total_calls": sum(r["calls"] for r in by_model),
        "total_tokens": sum(r["tokens"] for r in by_model),
        "estimated_calls": sum(r["estimated_calls"] for r in by_model),
        "unknown_calls": sum(r["unknown_calls"] for r in by_model),
        "legacy_calls": sum(r["legacy_calls"] for r in by_model),
    }


def db_list_sessions(limit: int = 50) -> list:
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT id, question, intent, created_at, elapsed_total, total_tokens, status, template_id, mode, metric_status FROM sessions ORDER BY created_at DESC LIMIT ?",
            (limit,)
        ).fetchall()
    finally:
        conn.close()
    return [dict(r) for r in rows]

def db_stats() -> dict:
    """Aggregate stats for the metrics dashboard."""
    conn = get_conn()
    try:
        total_sessions = conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
        total_responses = conn.execute("SELECT COUNT(*) FROM responses").fetchone()[0]
        by_member = conn.execute(
            "SELECT member_id, member_name, COUNT(*) as calls, "
            "SUM(CASE WHEN COALESCE(tokens_estimated,1)=0 THEN tokens END) as tokens, "
            "SUM(reasoning_tokens) as reasoning_tokens, AVG(elapsed) as avg_elapsed "
            "FROM responses GROUP BY member_id ORDER BY calls DESC"
        ).fetchall()
        estimated_responses = conn.execute(
            "SELECT COUNT(*) FROM responses WHERE COALESCE(tokens_estimated,1)=1"
        ).fetchone()[0]
    finally:
        conn.close()
    return {
        "total_sessions": total_sessions,
        "total_responses": total_responses,
        "estimated_responses": estimated_responses,
        "by_member": [
            {"id": r[0], "name": r[1], "calls": r[2], "tokens": r[3] or 0, "reasoning_tokens": r[4] or 0, "avg_elapsed": round(r[5] or 0, 2)}
            for r in by_member
        ],
    }

# --- Phase 6: async background deliberation state ---
def _format_tokens(value):
    return f"{value:,}" if value is not None else "unavailable"


def _format_duration(value):
    return f"{value:.1f}s" if value is not None else "unavailable"


ASYNC_TASKS: dict = {}  # session_id -> strong running-task handle; SQLite owns status


def _background_finished(session_id: str, task: asyncio.Task):
    try:
        session = db_get_session(session_id)
        if session and session["status"] in {"queued", "running"}:
            db_finalize_session(session_id, "cancelled" if task.cancelled() else "failed",
                                error_code="cancelled" if task.cancelled() else "worker_failed")
        if not task.cancelled():
            task.exception()  # retrieve failures without logging provider secrets
    finally:
        entry = ASYNC_TASKS.pop(session_id, None)
        if entry and entry.get("admission") is not None:
            entry["admission"].release()


async def _run_async_council(session_id: str, question: str, **kwargs):
    """Drain without retaining SSE; notify only the persisted terminal state."""
    kwargs.setdefault("force_all", False)
    kwargs.setdefault("skip_round2", False)
    kwargs.setdefault("skip_vote", False)
    gen = stream_council(question, session_id=session_id, mode="background", **kwargs)
    try:
        async for _chunk in gen:
            pass
    except asyncio.CancelledError:
        db_finalize_session(session_id, "cancelled", error_code="cancelled")
        raise
    except Exception:
        db_finalize_session(session_id, "failed", error_code="worker_failed")
    finally:
        await gen.aclose()
    session = db_get_session(session_id)
    if not session or session["status"] not in TERMINAL_STATUSES:
        db_finalize_session(session_id, "failed", error_code="terminal_outcome_missing")
        session = db_get_session(session_id)
    msg = (f"Agora session `{session_id}`: {session['status']}.\n"
           f"Q: {question[:120]}\n"
           f"Tokens: {_format_tokens(session['total_tokens'])} · Time: {_format_duration(session['elapsed_total'])}\n"
           f"Export: /api/sessions/{session_id}/export.md")
    try:
        await asyncio.to_thread(_telegram_send, msg)
    except Exception:
        print("[telegram-error] notification unavailable", file=sys.stderr)


@asynccontextmanager
async def app_lifespan(api):
    recover_interrupted_sessions()
    try:
        yield
    finally:
        tasks = [entry["task"] for entry in list(ASYNC_TASKS.values()) if not entry["task"].done()]
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        # Done callbacks also cover cancellation before the coroutine's first step.
        for sid, entry in list(ASYNC_TASKS.items()):
            _background_finished(sid, entry["task"])


LOCAL_PORT = int(os.getenv("AGORA_PORT", "8765"))
app = FastAPI(title="Agora — Ollama Cloud Council", docs_url=None,
              redoc_url=None, openapi_url=None, lifespan=app_lifespan)
configure_local_security(app, LOCAL_PORT)


@app.exception_handler(HTTPException)
async def request_error_response(request: Request, exc: HTTPException):
    # Preserve structured unknown-template errors while keeping schema errors
    # under "detail". Never reflect validation inputs or runtime capabilities.
    payload = exc.detail if isinstance(exc.detail, dict) else {"detail": exc.detail}
    return JSONResponse(payload, status_code=exc.status_code, headers=exc.headers)

# --- HTML UI (Phase 4) ---
HTML = """<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>Agora — council of independent models</title>
<script src="https://cdn.jsdelivr.net/npm/marked/marked.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/dompurify@3/dist/purify.min.js"></script>
<script src="https://cdnjs.cloudflare.com/ajax/libs/highlight.js/11.11.1/highlight.min.js"></script>
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/highlight.js/11.11.1/styles/github-dark.min.css">
<style>
:root {
  /* Surfaces. On dark surfaces shadows are nearly invisible, so depth comes from
     a luminance ladder plus hairline borders -- not from shadow darkness. */
  --void: #08090a;   /* page canvas */
  --s1:   #0f1011;   /* cards */
  --s2:   #161718;   /* elevated panels */
  --s3:   #1c1d20;   /* interactive tint / hover */
  --line:   #23252a;
  --line-2: #303338;
  /* Text. Never pure white -- on a near-black canvas #fff is harsh and flat. */
  --text:      #f7f8f8;
  --text-body: #d4d7dc;
  --text-2:    #8a8f98;
  --text-3:    #5c6169;
  /* ONE accent, reserved for interactive state and the live signal. Never a
     decorative fill, never a gradient. Semantics live in two more colours that
     are only ever text or indicators. */
  --accent:   #6470e8;
  --accent-2: #8f97f2;
  --accent-bg: rgba(100,112,232,0.12);
  --warn:   #d9a441;
  --danger: #e5534b;
  /* Exactly three radii: controls, surfaces, badges. */
  --r1: 6px; --r2: 10px; --r3: 999px;
  --mono: ui-monospace, "SF Mono", SFMono-Regular, Menlo, monospace;
  --sans: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", system-ui, sans-serif;
}
* { box-sizing: border-box; }
body {
  margin: 0 auto; max-width: 1320px; padding: 40px 32px 72px;
  background: var(--void); color: var(--text-body);
  font-family: var(--sans); font-size: 14px; line-height: 1.55;
  font-feature-settings: "cv01", "ss03";
  -webkit-font-smoothing: antialiased;
}
h1 { font-size: 19px; font-weight: 560; letter-spacing: -0.021em; color: var(--text); margin: 0; }
h3 { font-size: 13px; font-weight: 560; letter-spacing: -0.006em; color: var(--text); margin: 0; }
a { color: var(--accent-2); text-decoration: none; }
a:hover { color: var(--text); }
/* Mono earns its place on metadata and identifiers -- not on prose. */
.eyebrow, .k, th {
  font-family: var(--mono); font-size: 10.5px; font-weight: 500;
  letter-spacing: 0.08em; text-transform: uppercase; color: var(--text-3);
}
.masthead { display: flex; align-items: flex-start; justify-content: space-between; gap: 32px; }
.masthead .lede { font-size: 13px; color: var(--text-2); margin-top: 7px; max-width: 60ch; line-height: 1.6; }
.masthead .lede b { color: var(--text-body); font-weight: 520; }
.rail { display: flex; margin-top: 14px; }
.rail .step {
  font-family: var(--mono); font-size: 10.5px; letter-spacing: 0.06em; text-transform: uppercase;
  color: var(--text-3); padding: 5px 20px 0 0; border-top: 1px solid var(--line);
  transition: color .12s ease, border-color .12s ease;
}
.rail .step.on, .rail .step.active { color: var(--accent-2); border-top-color: var(--accent); }
.rail .step.past { color: var(--text-2); }
.rail-status { font-family: var(--mono); font-size: 10.5px; color: var(--text-2); text-align: right; padding-top: 2px; white-space: nowrap; }
textarea {
  width: 100%; min-height: 84px; margin-top: 22px; padding: 12px 14px; resize: vertical;
  background: var(--s1); color: var(--text); font-family: var(--sans);
  font-size: 14px; line-height: 1.6; border: 1px solid var(--line); border-radius: var(--r1);
}
textarea::placeholder { color: var(--text-3); }
input, select {
  background: var(--s1); color: var(--text); border: 1px solid var(--line);
  border-radius: var(--r1); padding: 8px 10px; font-family: var(--sans); font-size: 13px;
}
textarea:focus, input:focus, select:focus, button:focus-visible, a:focus-visible {
  outline: none; border-color: var(--accent); box-shadow: 0 0 0 3px var(--accent-bg);
}
.controls { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-top: 12px; }
button {
  font-family: var(--sans); font-size: 13px; font-weight: 520; letter-spacing: -0.005em;
  padding: 8px 13px; border-radius: var(--r1); cursor: pointer;
  border: 1px solid var(--line-2); background: transparent; color: var(--text-body);
  transition: background .12s ease, border-color .12s ease, color .12s ease;
}
button:hover:not(:disabled) { background: var(--s3); color: var(--text); border-color: #3a3d43; }
button:disabled { opacity: .45; cursor: not-allowed; }
/* Exactly one primary action, so it actually reads as primary. */
#go { background: var(--accent); border-color: var(--accent); color: #fff; font-weight: 540; padding: 8px 16px; }
#go:hover:not(:disabled) { background: #5560d8; border-color: #5560d8; color: #fff; }
.toolbar-sep { width: 1px; height: 20px; background: var(--line); margin: 0 3px; }
.link-group { margin-left: auto; display: flex; gap: 6px; }
.check { display: flex; align-items: center; gap: 6px; font-size: 12.5px; color: var(--text-2); cursor: pointer; }
.check input { accent-color: var(--accent); padding: 0; }
.footnote { font-size: 12px; color: var(--text-3); margin-top: 10px; min-height: 15px; }
.panel { background: var(--s2); border: 1px solid var(--line); border-radius: var(--r2); padding: 15px 16px; margin-top: 12px; }
#classify { display: none; }
#classify.show { display: flex; flex-wrap: wrap; gap: 6px 32px; align-items: baseline; }
.kv { display: flex; flex-direction: column; gap: 3px; }
.kv .v { font-size: 13px; color: var(--text-body); }
.panel-head { display: flex; align-items: baseline; justify-content: space-between; gap: 16px; margin-bottom: 12px; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(400px, 1fr)); gap: 10px; margin-top: 18px; align-items: start; }
/* No min-height: card height is content-driven, so cards differ from each other
   instead of all matching a template. Uniform sizing flattens hierarchy. */
.card { background: var(--s1); border: 1px solid var(--line); border-radius: var(--r2); padding: 13px 15px 14px; }
.card.active { border-color: var(--line-2); background: var(--s2); }
.card.done { border-color: var(--line); opacity: 1; }
.card.skipped { opacity: .38; }
/* The Arbiter delivers the verdict -- give it the full width so the page has a
   focal point. */
.card.verdict { grid-column: 1 / -1; }
.card.verdict .body { font-size: 14.5px; }
/* The Herald only routes; it never speaks, so it stays recessive. */
.card.router .mark, .card.router .name { color: var(--text-2); }
.head { display: flex; align-items: center; gap: 8px; }
.mark {
  width: 20px; height: 20px; flex: 0 0 20px; display: grid; place-items: center;
  background: var(--s3); border: 1px solid var(--line); border-radius: 4px;
  font-family: var(--mono); font-size: 10px; color: var(--text-2);
}
.name { font-size: 13.5px; font-weight: 550; letter-spacing: -0.012em; color: var(--text); }
.role { font-size: 11.5px; color: var(--text-3); }
.status { margin-left: auto; font-family: var(--mono); font-size: 10px; letter-spacing: 0.05em; text-transform: uppercase; color: var(--text-3); }
.status.live { color: var(--accent-2); }
.status.live::before {
  content: ""; display: inline-block; width: 5px; height: 5px; border-radius: 50%;
  background: var(--accent); margin-right: 5px; vertical-align: 1px;
  animation: pulse 1.4s ease-in-out infinite;
}
@keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: .25; } }
.status.wait { color: var(--warn); }
.status.err { color: var(--danger); }
/* Prose is sans. This is the single biggest tell in the old UI -- mono prose
   reads as a terminal pastiche, not a document. */
.body { margin-top: 9px; font-size: 13.5px; line-height: 1.62; color: var(--text-body); }
.body.empty { color: var(--text-3); }
.body > :first-child { margin-top: 0; }
.body > :last-child { margin-bottom: 0; }
.body code, .thinking { font-family: var(--mono); }
.body code { font-size: 12px; background: var(--s3); padding: 1px 5px; border-radius: 4px; }
.body pre { background: var(--void); border: 1px solid var(--line); border-radius: var(--r1); padding: 10px 12px; overflow-x: auto; }
.body pre code { background: none; padding: 0; font-size: 12px; line-height: 1.5; }
.body h1, .body h2, .body h3 { font-size: 13.5px; font-weight: 560; color: var(--text); margin: 14px 0 6px; letter-spacing: -0.006em; }
.body ul, .body ol { padding-left: 18px; margin: 8px 0; }
.body li { margin: 3px 0; }
.body table { border-collapse: collapse; font-size: 12.5px; margin: 10px 0; }
.body th, .body td { border: 1px solid var(--line); padding: 4px 8px; }
.body blockquote { margin: 10px 0; padding-left: 12px; border-left: 2px solid var(--line-2); color: var(--text-2); }
/* Round 2 is a labelled section inside the same card -- never a nested card. */
.round2 { margin-top: 12px; padding-top: 10px; border-top: 1px solid var(--line); }
.round2 .k { display: block; margin-bottom: 5px; }
.thinking { margin-top: 10px; padding-top: 9px; border-top: 1px dashed var(--line); color: var(--text-3); font-size: 12px; line-height: 1.5; white-space: pre-wrap; }
.meta { margin-top: 10px; font-family: var(--mono); font-size: 10.5px; color: var(--text-3); font-variant-numeric: tabular-nums; letter-spacing: 0.02em; }
table { border-collapse: collapse; width: 100%; }
th { text-align: left; padding: 0 12px 7px 0; border-bottom: 1px solid var(--line); }
td { padding: 7px 12px 7px 0; border-bottom: 1px solid var(--line); font-size: 13px; color: var(--text-body); }
tr:last-child td { border-bottom: 0; }
.num, td.num { font-family: var(--mono); font-variant-numeric: tabular-nums; font-size: 12px; color: var(--text-2); }
.badge { display: inline-block; font-family: var(--mono); font-size: 10.5px; letter-spacing: 0.03em;
  color: var(--text-2); background: var(--s3); border: 1px solid var(--line);
  border-radius: var(--r3); padding: 1px 8px; margin-right: 4px; }
.badge.on { color: var(--accent-2); border-color: rgba(100,112,232,.4); background: var(--accent-bg); }
.tally-bar { height: 4px; background: var(--s3); border-radius: 2px; overflow: hidden; margin-top: 3px; }
.tally-bar > i { display: block; height: 100%; background: var(--accent); }
/* The convergence number is the product's one headline statistic -- it gets scale. */
.verdict-num { font-family: var(--mono); font-size: 30px; font-weight: 500; letter-spacing: -0.02em; color: var(--text); font-variant-numeric: tabular-nums; }
.verdict-arrow { color: var(--text-3); padding: 0 10px; font-size: 18px; }
.dir-up { color: var(--accent-2); } .dir-down { color: var(--warn); } .dir-flat { color: var(--text-3); }
.caveat { font-size: 11.5px; color: var(--text-3); margin-top: 10px; line-height: 1.55; }
.footer { display: flex; align-items: center; gap: 16px; margin-top: 26px; padding-top: 16px; border-top: 1px solid var(--line); font-size: 13px; }
.session-id { font-family: var(--mono); font-size: 11.5px; color: var(--text-3); margin-left: auto; }
.scroll-x { overflow-x: auto; }
@media (prefers-reduced-motion: reduce) { * { transition: none !important; animation: none !important; } }
</style>
</head>
<body>
<div class="masthead">
  <div>
    <div class="eyebrow">Council of independent models</div>
    <h1>Agora</h1>
    <div class="lede">Multi-round deliberation across a council of independent models. The free tier
      allows <b>one concurrent request</b>, so members answer in turn — a round pair takes 2–4 minutes.</div>
    <div class="rail" id="rail">
      <span class="step" id="step-route">01 route</span>
      <span class="step" id="r1-pill">02 round 1</span>
      <span class="step" id="step-vote">03 vote</span>
      <span class="step" id="r2-pill">04 round 2</span>
      <span class="step" id="step-verdict">05 verdict</span>
    </div>
  </div>
  <div class="rail-status" id="phase">idle</div>
</div>

<textarea id="q" maxlength="10000">Should AGI be regulated by a global body, and if so, how?</textarea>
<div class="controls">
  <input type="file" id="img" accept="image/png,image/jpeg,image/webp" style="display:none">
  <button id="imgBtn" class="alt">Add image</button>
  <span id="imgStatus" class="footnote" style="margin:0"></span>
  <input type="number" id="budget" placeholder="Soft token threshold (0 = off)" title="In-flight calls may overshoot; unknown usage is not a hard billing cap" min="0" step="500" style="width:168px">
  <select id="template" title="Curated council">
    <option value="">Council: auto-routed</option>
  </select>
  <label id="bgLabel" class="check" title="Queue the deliberation and close the tab. Useful when the council takes minutes.">
    <input type="checkbox" id="bgRun"> Background
  </label>
  <span class="toolbar-sep"></span>
  <button id="go">Convene</button>
  <button id="forceAll" class="alt">Force all</button>
  <button id="skipR2" class="alt">Skip round 2</button>
  <button id="skipVote" class="alt">Skip vote</button>
  <span class="link-group">
    <a href="/sessions" target="_blank"><button class="alt">Sessions</button></a>
    <a href="/stats" target="_blank"><button class="alt">Stats</button></a>
  </span>
</div>

<div id="template-desc" class="footnote"></div>

<div class="panel" id="classify">
  <div class="kv"><span class="k">Intent</span><span class="v" id="kv-intent">—</span></div>
  <div class="kv"><span class="k">Route</span><span class="v" id="kv-route"></span></div>
  <div id="kv-image" style="display:none"><img id="imgPreview" style="max-width:200px;max-height:120px;border-radius:var(--r1);border:1px solid var(--line)"></div>
</div>

<div class="panel" id="voting-panel" style="display:none">
  <div class="panel-head"><h3>Council vote</h3></div>
  <div id="vote-tally"></div>
  <div id="vote-detail" style="margin-top:14px"></div>
  <div id="human-vote" style="margin-top:16px;padding-top:14px;border-top:1px solid var(--line)">
    <div class="k">Cast your vote</div>
    <div id="vote-buttons" style="margin-top:8px;display:flex;flex-wrap:wrap;gap:6px"></div>
    <input type="text" id="vote-reason" maxlength="2000" placeholder="Why? (optional)" style="margin-top:8px;width:100%">
    <div id="vote-status" class="footnote" style="margin:0"></div>
  </div>
</div>

<div class="panel" id="consensus-panel" style="display:none">
  <div class="panel-head"><h3>Convergence</h3></div>
  <div id="consensus-body"></div>
</div>

<div class="grid" id="grid"></div>

<div class="footer" id="footer" style="display:none">
  <a id="export-link" target="_blank">Export markdown</a>
  <a id="session-link" target="_blank">Session JSON</a>
  <span id="footprint" class="footnote" style="margin:0"></span>
  <span class="session-id" id="session-id"></span>
</div>

<script>
// This adapter is embedded in the served UI. Never persist a launch capability.
const agoraFetch = (() => {
  let capabilityPromise = null;
  const bootstrap = () => {
    if (!capabilityPromise) {
      capabilityPromise = fetch('/api/local-capability', {
        headers: {'X-Agora-Bootstrap': '1'},
        credentials: 'same-origin', redirect: 'error', cache: 'no-store',
      }).then(async response => {
        if (!response.ok) throw new Error('Local authorization failed. Open Agora at its loopback address.');
        const body = await response.json();
        if (typeof body.token !== 'string' || !body.token) throw new Error('Missing local capability.');
        return body.token;
      }).catch(error => { capabilityPromise = null; throw error; });
    }
    return capabilityPromise;
  };
  return async (resource, options = {}) => {
    const url = new URL(resource, location.origin);
    if (url.origin !== location.origin) throw new Error('Agora requests must stay same-origin.');
    const send = async () => {
      const headers = new Headers(options.headers || {});
      headers.set('X-Agora-Capability', await bootstrap());
      return fetch(url.pathname + url.search, {
        ...options, headers, credentials: 'same-origin', redirect: 'error', cache: 'no-store',
      });
    };
    let response = await send();
    if (response.status === 403) {
      const error = await response.clone().json().catch(() => ({}));
      // A boundary refusal happens BEFORE side effects, so one retry after a
      // process restart is safe. Don't retry Origin or application refusals.
      if (typeof error.error === 'string' && error.error.startsWith('local capability required;')) {
        capabilityPromise = null;
        response = await send();
      }
    }
    return response;
  };
})();

marked.setOptions({
  breaks: true,
  gfm: true,
  highlight: function(code, lang) {
    if (lang && hljs.getLanguage(lang)) {
      return hljs.highlight(code, { language: lang }).value;
    }
    return hljs.highlightAuto(code).value;
  }
});
DOMPurify.addHook('afterSanitizeAttributes', function(node) {
  if (node.tagName === 'A') {
    node.setAttribute('target', '_blank');
    node.setAttribute('rel', 'noopener noreferrer');
  }
});
// The mark is a monogram, not an emoji. Emoji-as-iconography is the first thing
// that makes an interface read as machine-generated.
const mark = n => (n || "?").replace(/^The\\s+/i, "").trim().charAt(0).toUpperCase();

const council = [
  {id:"herald",    emoji:"⚡", name:"The Herald",   role:"Classifies"},
  {id:"scholar",   emoji:"🔍", name:"The Scholar",  role:"Long context"},
  {id:"seer",      emoji:"👁️", name:"The Seer",     role:"Vision + code"},
  {id:"sage",      emoji:"🧠", name:"The Sage",     role:"Reasoning"},
  {id:"moderator", emoji:"🎭", name:"The Moderator",role:"Synthesis"},
  {id:"arbiter",   emoji:"👑", name:"The Arbiter",  role:"Final word"},
];

const grid = document.getElementById("grid");
const cards = {};
council.forEach(m => {
  const div = document.createElement("div");
  div.className = "card";
  if (m.id === "herald") div.classList.add("router");
  if (m.id === "arbiter") div.classList.add("verdict");
  div.id = "card-" + m.id;
  div.innerHTML = `
    <div class="head">
      <span class="mark">${mark(m.name)}</span>
      <span class="name">${m.name}</span>
      <span class="role">${m.role}</span>
      <span class="status" id="status-${m.id}" role="status" aria-live="polite">idle</span>
    </div>
    <div class="body empty" id="body-${m.id}" role="status" aria-live="polite" aria-atomic="false">awaiting...</div>
    <div class="thinking" id="think-${m.id}" style="display:none"></div>
    <div class="meta" id="meta-${m.id}"></div>
  `;
  grid.appendChild(div);
  cards[m.id] = {
    body: document.getElementById("body-"+m.id),
    think: document.getElementById("think-"+m.id),
    status: document.getElementById("status-"+m.id),
    meta: document.getElementById("meta-"+m.id),
    card: div,
    buffer: "",
  };
});

const r1Pill = document.getElementById("r1-pill");
const r2Pill = document.getElementById("r2-pill");

// Member output (reasons, fault lines) is model-generated text going into
// innerHTML, so it is untrusted exactly like user input.
function esc(s) {
  return String(s).replace(/[&<>"']/g, c =>
    ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
}
window._councilNames = {};
function nameOf(id) { return window._councilNames[id] || id; }

// --- Liveness: a 130s arbiter cold start must not look like a hang ---
const STARTED_AT = {};   // member id -> performance.now() when its turn began
const TTFT = {};         // member id -> ms until its first token
let PHASE = "idle";

const RAIL = ["step-route", "r1-pill", "step-vote", "r2-pill", "step-verdict"];
function setPhase(label) {
  PHASE = label;
  const el = document.getElementById("phase");
  if (el) el.textContent = label;
  const key = /classif|queu|load/.test(label) ? 0
            : /round 1/.test(label) ? 1
            : /voting|vote/.test(label) ? 2
            : /round 2/.test(label) ? 3
            : /verdict|synthesis|complete/.test(label) ? 4
            : -1;
  RAIL.forEach((id, i) => {
    const st = document.getElementById(id);
    if (!st) return;
    st.classList.toggle("on", i === key);
    st.classList.toggle("active", i === key);
    st.classList.toggle("past", key > -1 && i < key);
  });
}

setInterval(() => {
  const now = performance.now();
  Object.entries(STARTED_AT).forEach(([id, t0]) => {
    const c = cards[id];
    if (!c || c.card.dataset.finished === "1") return;
    const secs = Math.round((now - t0) / 1000);
    if (secs >= 5) {
      c.meta.textContent = "working… " + secs + "s" +
        (secs > 30 ? " (cold start can take ~90s)" : "");
    }
  });
}, 1000);

function reset() {
  Object.values(cards).forEach(c => {
    c.body.className = "body empty";
    c.body.textContent = "awaiting...";
    c.status.textContent = "idle";
    c.status.className = "status";
    c.meta.textContent = "";
    c.think.style.display = "none";
    c.think.textContent = "";
    c.card.classList.remove("active","skipped","round2","done");
    c.buffer = "";
  });
  document.getElementById("classify").classList.remove("show");
  document.getElementById("footer").style.display = "none";
  document.getElementById("consensus-panel").style.display = "none";
  document.getElementById("vote-detail").innerHTML = "";
  document.getElementById("vote-buttons").innerHTML = "";
  document.getElementById("vote-status").textContent = "";
  setPhase("idle");
  applyCouncilSkin(null);
  window._sessTokens = 0;
  window._sessCalls = 0;
  const fp = document.getElementById("footprint");
  if (fp) fp.textContent = "";
  Object.keys(STARTED_AT).forEach(k => delete STARTED_AT[k]);
  Object.keys(TTFT).forEach(k => delete TTFT[k]);
  Object.values(cards).forEach(c => { c.card.dataset.finished = "0"; });
  // Terminal-outcome bookkeeping must not survive into the next run.
  window._sessionEndSeen = false;
  window._metricStatus = null;
  window._pollErrorCode = null;
  r1Pill.classList.remove("active"); r2Pill.classList.remove("active");
  RAIL.forEach(id => { const st = document.getElementById(id); if (st) st.classList.remove("on", "active", "past"); });
}

function setControlsDisabled(state) {
  ["go", "forceAll", "skipR2", "skipVote", "imgBtn", "bgRun"].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.disabled = state;
  });
}

// Only the current observation may mutate run-specific UI after awaiting I/O.
// Superseding observation stops polling/rendering, not the durable background job.
let displayGeneration = 0;

async function convene(opts) {
  if (document.getElementById("go").disabled) return;
  const q = document.getElementById("q").value.trim();
  if (!q) return;
  const generation = ++displayGeneration;
  setControlsDisabled(true);
  reset();
  setPhase("classifying");

  const budget = parseInt(document.getElementById("budget").value || "0", 10) || 0;
  const body = {
    question: q,
    force_all: opts.force_all,
    skip_round2: opts.skip_round2,
    skip_vote: opts.skip_vote,
    max_session_tokens: budget,
  };
  if (window._imageDataUrl) body.image_data_url = window._imageDataUrl;

  // A curated council replaces auto-routing, so foreground runs go to their
  // own endpoint. Budget, skip flags and any image travel unchanged.
  const curated = templateSelect.value;
  let endpoint = "/api/council";
  if (curated) {
    endpoint = "/api/council/from-template";
    body.template_id = curated;
  }

  // Background mode: queue via /api/council/async for BOTH auto-routed and
  // curated councils; a curated council travels as body.template_id. Nothing
  // streams, so the request returns immediately and we poll. This is the
  // answer to "why would I sit here for four minutes?".
  if (document.getElementById("bgRun").checked) {
    setPhase("queuing");
    try {
      const resp = await agoraFetch("/api/council/async", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify(body),
      });
      const start = await resp.json().catch(() => ({}));
      if (generation !== displayGeneration) return;
      if (!resp.ok || !start.session_id) {
        throw new Error(start.error || `Request rejected (${resp.status})`);
      }
      rememberSession(start.session_id);
      document.getElementById("footprint").textContent =
        "queued as " + start.session_id + " — you can close this tab; it keeps running.";
      await pollBackground(start.session_id, generation);
    } catch (err) {
      if (generation !== displayGeneration) return;
      setPhase("background error");
      document.getElementById("footprint").textContent = err.message;
    } finally {
      if (generation === displayGeneration) setControlsDisabled(false);
    }
    return;
  }

  let resp;
  try {
    resp = await agoraFetch(endpoint, {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(body),
    });
    if (generation !== displayGeneration) return;
    if (!resp.ok) {
      const rejected = await resp.json().catch(() => ({}));
      const detail = Array.isArray(rejected.detail)
        ? rejected.detail.map(item => item.msg).join("; ") : rejected.detail;
      throw new Error(rejected.error || detail || `Request rejected (${resp.status})`);
    }
  } catch (err) {
    if (generation !== displayGeneration) return;
    setPhase("request rejected");
    document.getElementById("footprint").textContent = err.message;
    setControlsDisabled(false);
    return;
  }
  try {
    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buf = "";
    while (true) {
      const {value, done} = await reader.read();
      if (generation !== displayGeneration) {
        if (reader.cancel) await reader.cancel();
        return;
      }
      if (done) break;
      buf += decoder.decode(value, {stream:true});
      const lines = buf.split("\\n");
      buf = lines.pop();
      for (const line of lines) {
        if (!line.startsWith("data: ")) continue;
        handleEvent(JSON.parse(line.slice(6)));
      }
    }
  } catch (err) {
    if (generation !== displayGeneration) return;
    setPhase("stream interrupted");
    document.getElementById("footprint").textContent = err.message || "stream interrupted";
  } finally {
    if (generation === displayGeneration) setControlsDisabled(false);
  }
  if (generation !== displayGeneration) return;
  // EOF is NOT a terminal outcome. Only a session_end event can say the run
  // finished — and it says WHICH outcome. Without one, never claim "complete".
  let fpText = document.getElementById("footprint").textContent;
  if (window._sessionEndSeen) {
    // The terminal event already wrote an honest status line; extend it with
    // what the deliberation cost, in the units the free tier actually meters.
    try {
      const q = await (await agoraFetch("/api/quota")).json();
      fpText += `   |   today: ${q.total_calls} calls · ${q.total_tokens.toLocaleString()} tokens`;
    } catch (e) { /* the session figure alone is still useful */ }
    if (generation !== displayGeneration) return;
    document.getElementById("footprint").textContent = fpText;
    return;
  }
  setPhase("stream ended — no terminal status");
  document.getElementById("footprint").textContent =
    (fpText ? fpText + " · " : "") + "stream ended without a terminal session status";
}

// Keyboard shortcuts (Phase 8)
document.addEventListener('keydown', (e) => {
  if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
    e.preventDefault();
    document.getElementById('go').click();
  }
  if (e.key >= '1' && e.key <= '6' && !e.ctrlKey && !e.metaKey && !e.altKey) {
    const target = e.target.tagName;
    if (target !== 'INPUT' && target !== 'TEXTAREA') {
      const idx = parseInt(e.key) - 1;
      const allCards = document.querySelectorAll('.card');
      if (allCards[idx]) {
        allCards[idx].scrollIntoView({ behavior: 'smooth', block: 'center' });
        allCards[idx].focus();
      }
    }
  }
  if (e.key === 'v' && !e.ctrlKey && !e.metaKey && !e.altKey) {
    const tgt = e.target.tagName;
    if (tgt !== 'INPUT' && tgt !== 'TEXTAREA') {
      const panel = document.getElementById('voting-panel');
      if (panel) panel.style.display = panel.style.display === 'none' ? 'block' : 'none';
    }
  }
  if (e.key === 'Escape') {
    document.getElementById('classify').classList.remove('show');
    const vp = document.getElementById('voting-panel');
    if (vp) vp.style.display = 'none';
  }
});
// --- Curated council templates (P3) ---
const templateSelect = document.getElementById("template");
window._templateMap = {};
agoraFetch("/api/templates").then(r => r.json()).then(data => {
  const map = {};
  (data.templates || []).forEach(t => {
    map[t.id] = t;
    const opt = document.createElement("option");
    opt.value = t.id;
    opt.textContent = t.name;
    templateSelect.appendChild(opt);
  });
  window._templateMap = map;
}).catch(() => {});
// Re-skin the cards immediately when a council is chosen, so the switch is
// visible before anything runs. Base council is restored for "auto-routed".
function applyCouncilSkin(t) {
  council.forEach(base => {
    const ov = t ? (t.members || []).find(m => m.id === base.id) : null;
    const set = (sel, val) => {
      const el = document.querySelector("#card-" + base.id + " " + sel);
      if (el) el.textContent = val;
    };
    set(".name", (ov && ov.name) || base.name);
    set(".mark", mark((ov && ov.name) || base.name));
    set(".role", (ov && ov.role) || base.role);
  });
}
templateSelect.addEventListener("change", () => {
  const t = window._templateMap[templateSelect.value];
  document.getElementById("template-desc").textContent =
    t ? t.description + " — " + t.members.length + " members" : "";
  applyCouncilSkin(t || null);
});

document.getElementById("go").onclick = () => convene({force_all: false, skip_round2: false, skip_vote: false});
document.getElementById("forceAll").onclick = () => convene({force_all: true, skip_round2: false, skip_vote: false});
document.getElementById("skipR2").onclick = () => convene({force_all: false, skip_round2: true, skip_vote: false});
document.getElementById("skipVote").onclick = () => convene({force_all: false, skip_round2: false, skip_vote: true});

// Image upload
document.getElementById("imgBtn").onclick = () => document.getElementById("img").click();
document.getElementById("img").onchange = async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  document.getElementById("imgStatus").textContent = "uploading...";
  const b64 = await new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
  try {
    const resp = await agoraFetch("/api/upload", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({filename: file.name, data_base64: b64, mime: file.type}),
    });
    const data = await resp.json();
    if (data.data_url) {
      window._imageDataUrl = data.data_url;
      document.getElementById("imgPreview").src = data.data_url;
      document.getElementById("kv-image").style.display = "block";
      document.getElementById("imgStatus").textContent = `${file.name} (${Math.round(data.size_bytes/1024)} KB)`;
    } else {
      document.getElementById("imgStatus").textContent = (data.error || "upload failed");
    }
  } catch (err) {
    document.getElementById("imgStatus").textContent = err.message;
  }
};

// Human vote cast
let humanVoteGeneration = 0;
async function castVote(memberId) {
  const sid = window._currentSessionId;
  if (!sid) return;
  const generation = displayGeneration;
  const voteGeneration = ++humanVoteGeneration;
  const ownsDisplay = () => generation === displayGeneration &&
    sid === window._currentSessionId && voteGeneration === humanVoteGeneration;
  const reason = document.getElementById("vote-reason").value.trim();
  document.getElementById("vote-status").textContent = "submitting...";
  try {
    const resp = await agoraFetch(`/api/sessions/${encodeURIComponent(sid)}/vote`, {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({voted_for_id: memberId, reason: reason}),
    });
    const data = await resp.json();
    if (!ownsDisplay()) return;
    if (!resp.ok || !data.ok) {
      document.getElementById("vote-status").textContent = data.error ||
        (typeof data.detail === "string" ? data.detail : "vote rejected");
      return;
    }
    const tallyResp = await agoraFetch(`/api/sessions/${encodeURIComponent(sid)}/votes`);
    const tallyData = await tallyResp.json();
    if (!ownsDisplay()) return;
    if (!tallyResp.ok) throw new Error("vote saved; tally refresh unavailable");
    handleEvent(Object.assign({type: "voting_tally"}, tallyData));
  } catch (err) {
    if (ownsDisplay()) document.getElementById("vote-status").textContent = err.message;
  }
}

// --- Background runs: queue, poll, then rebuild the panels from storage ---
// A background run finishes long after any stream would have; the results come
// back as one JSON snapshot, so they are replayed through the SAME handlers the
// live stream uses (dispatched as synthetic events) rather than re-rendered by
// a second code path that would drift.
const POLL_INTERVAL_MS = 4000;
const POLL_MAX_HTTP_FAILURES = 3;
const TERMINAL_STATUSES = ["completed", "partial", "failed", "cancelled",
                           "interrupted", "legacy_unverified"];

// The session id is not a capability: put ONLY the id in the URL so a
// background run can be reopened later, and keep the link visible even when
// the run fails — the stored session is still inspectable.
function rememberSession(sid) {
  window._currentSessionId = sid;
  try { history.replaceState(null, "", "?session=" + encodeURIComponent(sid)); }
  catch (e) { /* file:// or old browsers: polling still works */ }
  document.getElementById("footer").style.display = "flex";
  document.getElementById("session-id").textContent = "session: " + sid;
  document.getElementById("export-link").href = "/api/sessions/" + sid + "/export.md";
  document.getElementById("session-link").href = "/api/sessions/" + sid;
}

function pollBackground(sid, generation = ++displayGeneration) {
  return new Promise(resolve => {
    let httpFailures = 0;
    const tick = async () => {
      if (generation !== displayGeneration) return resolve();
      let resp = null;
      let s = null;
      try {
        resp = await agoraFetch("/api/council/async/" + sid);
        s = await resp.json().catch(() => ({}));
      } catch (e) { s = null; }
      if (generation !== displayGeneration) return resolve();
      // Status-aware HTTP handling: a network/HTTP failure is retried a
      // bounded number of times, then we stop — never poll forever.
      if (!resp || !resp.ok || !s || !s.status) {
        httpFailures += 1;
        if (httpFailures >= POLL_MAX_HTTP_FAILURES) {
          setPhase("background poll failed");
          document.getElementById("footprint").textContent =
            (s && (s.error || s.detail)) ||
            "polling failed (HTTP " + (resp ? resp.status : "network error") + ")";
          return resolve();
        }
        setPhase("background poll retrying (" + httpFailures + "/" + POLL_MAX_HTTP_FAILURES + ")");
        setTimeout(tick, POLL_INTERVAL_MS);
        return;
      }
      httpFailures = 0;
      const status = s.status;
      if (status === "queued" || status === "running") {
        const secs = s.started_at ? Math.max(0, Math.round(Date.now() / 1000 - s.started_at)) : 0;
        setPhase("background · " + status + (s.queue_position ? " · position " + s.queue_position : "") + (secs ? " " + secs + "s" : ""));
        setTimeout(tick, POLL_INTERVAL_MS);
        return;
      }
      if (TERMINAL_STATUSES.indexOf(status) === -1) {
        // Unknown status: surface it and STOP rather than poll forever.
        setPhase("unknown background status: " + status);
        document.getElementById("footprint").textContent =
          "poll returned unrecognized status '" + status + "'; stopped polling.";
        return resolve();
      }
      // Terminal outcome from the authoritative poll endpoint. Render stored
      // results honestly for every terminal status — partial results still
      // export and replay; failure keeps the session link.
      try {
        await loadFinishedSession(sid, status, generation, s);
      } catch (e) {
        if (generation !== displayGeneration) return resolve();
        setPhase(status + " (background)");
        document.getElementById("footprint").textContent =
          status + (s.error_code ? " · " + s.error_code : "") +
          " · results unavailable: " + ((e && e.message) || e);
      }
      return resolve();
    };
    tick();
  });
}

async function loadFinishedSession(sid, pollStatus, generation = displayGeneration, pollOutcome = null) {
  if (generation !== displayGeneration) return;
  setPhase("loading results");
  let session = null;
  try {
    const resp = await agoraFetch("/api/sessions/" + sid);
    const data = await resp.json().catch(() => ({}));
    if (resp.ok && data && !data.error) session = data;
  } catch (e) { session = null; }
  if (generation !== displayGeneration) return;
  if (!session) {
    setPhase((pollStatus || "session") + " — results unavailable");
    return;
  }
  let votes = null;
  try { votes = await (await agoraFetch("/api/sessions/" + sid + "/votes")).json(); } catch (e) { /* optional */ }
  if (generation !== displayGeneration) return;
  renderSession(session, votes, pollStatus, pollOutcome);
}

function usageCaveat(usage) {
  let label = "";
  if (usage.estimated_calls) label += " · " + usage.estimated_calls + " estimated calls";
  if (usage.unknown_calls) label += " · " + usage.unknown_calls + " unknown usage calls";
  return label;
}

function renderSession(session, votes, pollStatus, pollOutcome = null) {
  // Bookkeeping belongs to this snapshot, not whichever observer last set a global.
  const pollError = pollOutcome && pollOutcome.error_code;
  const pollMetric = (pollOutcome && pollOutcome.metric_status) || "unavailable";
  reset();
  // Only an explicit "completed" status reads as a complete run. Legacy rows
  // carry no status; trust the poll outcome that led us here, and label
  // anything else honestly.
  const status = session.status || pollStatus || "legacy_unverified";
  const names = {};
  (session.responses || []).forEach(r => { names[r.member_id] = r.member_name; });
  window._councilNames = Object.assign({}, window._councilNames, names);

  (session.responses || []).forEach(r => {
    if (r.tokens != null) window._sessTokens += r.tokens;
    window._sessCalls += 1;
    const c = cards[r.member_id];
    if (!c) return;
    const rStatus = r.status || "completed";
    const honest = rStatus !== "completed";
    c.status.textContent = honest ? rStatus : "done";
    c.status.className = honest ? "status skip" : "status done";
    c.card.dataset.finished = "1";
    c.card.classList.add("done");
    if (r.round === 2) c.card.classList.add("round2");
    c.body.className = "body";
    if (r.answer_kind === "no_visible_answer" || (!r.text && honest)) {
      c.body.textContent = "(no visible answer" +
        (r.error_code ? " · " + r.error_code : "") + ")";
    } else {
      try { c.body.innerHTML = DOMPurify.sanitize(marked.parse(r.text || "")); }
      catch (e) { c.body.textContent = r.text || ""; }
    }
    // tokens/elapsed may be null on failed/cancelled/inflight rows: label the
    // absence instead of presenting a fabricated zero as observed usage.
    const elapsedTxt = r.elapsed != null ? r.elapsed.toFixed(1) + "s" : "elapsed unknown";
    const tokensTxt = r.tokens != null ? r.tokens + " tokens" : "tokens unknown";
    c.meta.textContent = "R" + r.round + " · " + elapsedTxt + " · " + tokensTxt;
  });

  rememberSession(session.id);

  if (votes && (votes.n_voters || votes.ballot_version === 1 || votes.ballot_status === "unverified")) {
    document.getElementById("voting-panel").style.display = "block";
    handleEvent(Object.assign({type: "voting_tally"}, votes));
  }
  if (session.agreement_before != null) {
    handleEvent({type: "consensus",
                 agreement_before: session.agreement_before,
                 agreement_after: session.agreement_after,
                 fault_line: session.fault_line});
  }
  const complete = status === "completed";
  setPhase(complete ? "complete (background)" : status + " (background)");
  // Never present a missing total/elapsed as an observed zero.
  let tokensLabel = "tokens unknown";
  if (session.total_tokens != null) tokensLabel = session.total_tokens.toLocaleString() + " tokens";
  else if (window._sessTokens > 0) tokensLabel = window._sessTokens.toLocaleString() + " tokens (response sum)";
  const hasLedger = session.usage && session.usage.calls > 0;
  if (hasLedger) {
    window._sessCalls = session.usage.calls;
    window._sessTokens = session.usage.total_tokens;
  }
  const elapsedLabel = session.elapsed_total != null ? " · " + session.elapsed_total.toFixed(0) + "s" : " · elapsed unknown";
  const callsLabel = hasLedger ? window._sessCalls + " calls" : "calls unavailable (legacy/unrecorded)";
  let fp = "background run · " + callsLabel + " · " + tokensLabel + elapsedLabel;
  if (session.usage) fp += usageCaveat(session.usage);
  if (!complete) fp += " · " + status;
  const errorCode = session.error_code || pollError;
  if (errorCode) fp += " · " + errorCode;
  const metric = session.metric_status || pollMetric;
  if (metric && metric !== "available" && metric !== "pending") {
    fp += " · convergence metric " + metric;
  }
  document.getElementById("footprint").textContent = fp;
}

function handleEvent(evt) {
  if (evt.type === "classify") {
    document.getElementById("classify").classList.add("show");
    if (evt.names) window._councilNames = evt.names;
    if (evt.members) {
      Object.entries(evt.members).forEach(([id, m]) => {
        const set = (sel, val) => {
          const el = document.querySelector("#card-" + id + " " + sel);
          if (el) el.textContent = val;
        };
        set(".name", m.name);
        set(".mark", mark(m.name));
        set(".role", m.role);
      });
    }
    setPhase("round 1");
    document.getElementById("kv-intent").textContent = evt.intent;
    const routeEl = document.getElementById("kv-route");
    routeEl.innerHTML = "";
    evt.route.forEach(r => {
      const pill = document.createElement("span");
      pill.className = "badge on";
      pill.textContent = r;
      routeEl.appendChild(pill);
    });
    Object.keys(cards).forEach(id => {
      if (id === "herald") return;
      if (!evt.route.includes(id)) {
        cards[id].card.classList.add("skipped");
        cards[id].status.textContent = "skipped";
        cards[id].status.className = "status skip";
        cards[id].body.textContent = "(not routed)";
      }
    });
    r1Pill.classList.add("active");
    return;
  }
  if (evt.type === "round") {
    if (evt.round === 2) r2Pill.classList.add("active");
    setPhase("round 2 — follow-up");
    return;
  }
  if (evt.type === "voting_start") {
    setPhase("voting");
    document.getElementById("voting-panel").style.display = "block";
    document.getElementById("vote-tally").textContent = "Members are voting...";
    return;
  }
  if (evt.type === "vote_invalid" || evt.type === "vote_error") {
    document.getElementById("voting-panel").style.display = "block";
    const div = document.createElement("div");
    div.style.color = "var(--warn)";
    const label = evt.type === "vote_invalid" ? "Invalid ballot — not counted" : "Vote unavailable — not counted";
    div.textContent = `${nameOf(evt.voter)}: ${label}`;
    document.getElementById("vote-detail").appendChild(div);
    return;
  }
  if (evt.type === "vote_done") {
    const detail = document.getElementById("vote-detail");
    const div = document.createElement("div");
    const ranked = (evt.ranking && evt.ranking.length ? evt.ranking : [evt.voted_for])
      .map((id, i) => `${i + 1}. ${esc(nameOf(id))}`).join("  ");
    div.textContent = `${nameOf(evt.voter)} ranked: ${ranked} — "${evt.reason}"`;
    detail.appendChild(div);
    return;
  }
  if (evt.type === "voting_tally") {
    window._councilNames = Object.assign({}, window._councilNames, evt.names || {});
    const eligible = [...new Set(evt.eligible_candidate_ids || [])]
      .filter(id => council.some(m => m.id === id));
    const plural = evt.plurality || {};
    let html = "";
    if (evt.ballot_status === "unverified") {
      html += "<div>Historical ballot eligibility is unverified; no certified tally or voting controls.</div>";
    } else if (!eligible.length && !evt.n_voters) {
      html += "<div>No eligible answers — no peer consensus or human vote.</div>";
    } else if (!evt.n_voters) {
      html += "<div>No valid peer ballots — no winner.</div>";
    } else if (evt.leader) {
      html += `<div style="margin-bottom:12px">Most endorsed: <strong>${esc(nameOf(evt.leader))}</strong>`
            + ` — ${plural[evt.leader]} of ${evt.n_voters} first-choice nominations</div>`;
    } else {
      const spread = Object.values(plural).join("–");
      html += `<div style="margin-bottom:12px;color:var(--warn)"><strong>No clear consensus</strong> — first-choice`
            + ` nominations split ${spread} across ${Object.keys(plural).length} members.`
            + ` The council did not converge on one best answer.</div>`;
    }
    html += `<table><tr><th>Voter</th><th>Ranked, best first</th></tr>`;
    Object.entries(evt.matrix || {}).forEach(([voter, ranked]) => {
      html += `<tr><td style="white-space:nowrap">${esc(nameOf(voter))}</td><td>`
            + ranked.map((id, i) => `<span class="badge${i === 0 ? " on" : ""}">${i + 1}. ${esc(nameOf(id))}</span>`).join(" ")
            + `</td></tr>`;
    });
    html += `</table>`;
    const borda = Object.entries(evt.borda || {}).sort((a, b) => b[1] - a[1]);
    if (borda.length) {
      html += `<div class="caveat">Rank-aggregate points: `
            + borda.map(([id, p]) => `${esc(nameOf(id))} ${p}`).join(" · ")
            + ` — self-nominations excluded</div>`;
    }
    if ((evt.unavailable_voter_ids || []).length) {
      html += `<div class="caveat">No counted peer ballot: `
            + evt.unavailable_voter_ids.map(id => esc(nameOf(id))).join(", ") + `</div>`;
    }
    document.getElementById("vote-tally").innerHTML = html;
    // Populate human vote buttons
    const btnContainer = document.getElementById("vote-buttons");
    btnContainer.innerHTML = "";
    eligible.forEach(id => {
      const btn = document.createElement("button");
      btn.className = "alt";
      btn.style.padding = "4px 10px";
      btn.style.fontSize = "12px";
      btn.dataset.memberId = id;
      btn.textContent = nameOf(id);
      btn.onclick = () => castVote(id);
      btnContainer.appendChild(btn);
    });
    const human = evt.human_vote;
    document.getElementById("vote-status").textContent = human
      ? `Your vote: ${nameOf(human.voted_for_id)} — separate from peer consensus` : "";
    return;
  }
  if (evt.type === "skip" && evt.phase === "vote") {
    const detail = document.getElementById("vote-detail");
    detail.innerHTML += `<div style="color:var(--warn)">${evt.member} skipped (budget)</div>`;
    return;
  }
  if (evt.type === "skip" && cards[evt.member]) {
    const c = cards[evt.member];
    c.status.textContent = "skipped";
    c.status.className = "status skip";
    c.card.dataset.finished = "1";
    c.card.classList.remove("active");
    c.card.classList.add("done");
    // A skipped R2 must not erase the visible R1 answer.
    if (!c.buffer) c.body.textContent = "(skipped · " + (evt.reason || "not_requested") + ")";
    c.meta.textContent = "R" + (evt.round || 1) + " · elapsed unknown · tokens unknown";
    return;
  }
  if (evt.type === "consensus") {
    const panel = document.getElementById("consensus-panel");
    panel.style.display = "block";
    const b = evt.agreement_before, a = evt.agreement_after, d = a - b;
    const arrow = d > 0 ? "↑" : (d < 0 ? "↓" : "→");
    // The absolute 0-100 scale is a single judge's estimate and is NOT calibrated
    // across judges; the direction of travel is the defensible part.
    const dirCls = d > 0 ? "dir-up" : (d < 0 ? "dir-down" : "dir-flat");
    const verdict = d >= 10 ? "converged" : (d <= -10 ? "diverged" : "little movement");
    document.getElementById("consensus-body").innerHTML =
      `<div style="display:flex;align-items:center;flex-wrap:wrap">`
      + `<span class="verdict-num">${b}</span>`
      + `<span class="verdict-arrow">${arrow}</span>`
      + `<span class="verdict-num ${dirCls}">${a}</span>`
      + `<span class="badge ${dirCls}" style="margin-left:14px">${verdict}</span>`
      + `<span class="num" style="margin-left:12px">${d > 0 ? "+" : ""}${d} points</span>`
      + `</div>`
      + `<div style="margin-top:14px"><span class="k">Main fault line</span><div style="margin-top:4px">${esc(evt.fault_line)}</div></div>`
      + `<div class="caveat">Scored by a neutral judge (the router model, which never answers) reading both rounds. The DIRECTION of movement is the signal; the absolute 0-100 scale is one judge's estimate and is not calibrated across models.</div>`;
    return;
  }
  if (evt.type === "budget_exceeded") {
    const detail = document.getElementById("vote-detail") || document.getElementById("voting-panel");
    detail.innerHTML += `<div style="color:var(--warn);margin-top:8px">Soft threshold reached: ${evt.tokens_used}/${evt.limit} recorded tokens; in-flight calls may overshoot</div>`;
    return;
  }
  if (evt.type === "queued") {
    rememberSession(evt.session_id);
    setPhase("queued · position " + evt.queue_position);
    return;
  }
  if (evt.type === "session") {
    rememberSession(evt.session_id);
    return;
  }
  if (evt.type === "session_end") {
    // The ONE authoritative terminal event for a foreground stream: only this
    // (never EOF) may set a terminal status, and it says WHICH outcome.
    window._sessionEndSeen = true;
    if (evt.session_id) rememberSession(evt.session_id);
    if (evt.metric_status) window._metricStatus = evt.metric_status;
    const st = evt.status || "unknown";
    setPhase(st === "completed" ? "complete" : st);
    let fp = "session " + st;
    if (evt.usage) {
      window._sessTokens = evt.usage.total_tokens;
      window._sessCalls = evt.usage.calls;
      fp += " · " + evt.usage.calls + " calls" + usageCaveat(evt.usage);
    }
    if (evt.total_tokens != null) fp += " · " + evt.total_tokens.toLocaleString() + " tokens";
    else fp += " · tokens unknown";
    if (evt.elapsed != null) fp += " · " + evt.elapsed.toFixed(1) + "s";
    else fp += " · elapsed unknown";
    if (evt.error_code) fp += " · " + evt.error_code;
    if (evt.metric_status && evt.metric_status !== "available") {
      fp += " · convergence metric " + evt.metric_status;
    }
    document.getElementById("footprint").textContent = fp;
    return;
  }
  if (evt.type === "metric_unavailable") {
    // Label the absence of the convergence metric; never imply it was measured.
    window._metricStatus = evt.metric_status || "unavailable";
    const panel = document.getElementById("consensus-body");
    if (panel && panel.parentElement && panel.parentElement.style.display !== "none") {
      panel.innerHTML += `<div class="caveat">Convergence metric ${esc(window._metricStatus)} for this session.</div>`;
    }
    return;
  }
  if (evt.type === "member_end") {
    // Non-success member end: render the honest outcome, never a bare "done".
    const cme = cards[evt.member];
    if (!cme) return;
    const mst = evt.status || "failed";
    cme.status.textContent = mst;
    cme.status.className = "status skip";
    cme.card.dataset.finished = "1";
    cme.card.classList.remove("active");
    cme.body.className = "body";
    const mtext = evt.text || "";
    if (evt.answer_kind === "no_visible_answer" || !mtext) {
      cme.body.textContent = "(no visible answer" +
        (evt.error_code ? " · " + evt.error_code : "") + ")";
    } else {
      try { cme.body.innerHTML = DOMPurify.sanitize(marked.parse(mtext)); }
      catch (e) { cme.body.textContent = mtext; }
    }
    const mElapsed = evt.elapsed != null ? evt.elapsed.toFixed(1) + "s" : "elapsed unknown";
    const mTokens = evt.tokens != null ? evt.tokens + " tokens" : "tokens unknown";
    cme.meta.textContent = "R" + (evt.round || 1) + " · " + mst + " · " +
      mElapsed + " · " + mTokens + (evt.error_code ? " · " + evt.error_code : "");
    if (evt.tokens != null) window._sessTokens = (window._sessTokens || 0) + evt.tokens;
    return;
  }
  if (evt.type === "waiting") {
    // The backend has always emitted this; the client silently dropped it, so a
    // rate-limited retry was indistinguishable from a hang.
    const cw = cards[evt.member];
    if (cw) {
      cw.status.textContent = evt.reason === "rate_limited"
        ? "rate-limited · retry " + evt.retry_in + "s"
        : "retrying in " + evt.retry_in + "s";
      cw.status.className = "status skip";
    }
    setPhase(evt.reason === "rate_limited" ? "rate limited — retrying" : "retrying");
    return;
  }
  const c = cards[evt.member];
  if (!c) return;
  if (evt.type === "start") {
    c.status.textContent = evt.round === 2 ? "round 2..." : "speaking...";
    c.status.className = evt.round === 2 ? "status live-r2" : "status live";
    c.body.className = "body";
    c.body.textContent = "";
    c.buffer = "";
    c.card.classList.add("active");
    if (evt.round === 2) c.card.classList.add("round2");
    STARTED_AT[evt.member] = performance.now();
    c.card.dataset.finished = "0";
    delete TTFT[evt.member];
    c.meta.textContent = "waiting for first token…";
    setPhase(evt.member === "arbiter"
      ? "synthesis" + (evt.round === 2 ? " · final verdict" : " · round 1")
      : (evt.round === 2 ? "round 2" : "round 1"));
  } else if (evt.type === "delta") {
    if (STARTED_AT[evt.member] != null && TTFT[evt.member] == null) {
      TTFT[evt.member] = Math.round(performance.now() - STARTED_AT[evt.member]);
    }
    // Accumulate raw markdown and re-render (Phase 6: streaming markdown)
    c.buffer = (c.buffer || "") + evt.text;
    try {
      c.body.innerHTML = DOMPurify.sanitize(marked.parse(c.buffer));
    } catch (e) {
      c.body.textContent = c.buffer;
    }
  } else if (evt.type === "thinking") {
    c.think.style.display = "block";
    c.think.textContent += evt.text;
  } else if (evt.type === "done") {
    const dStatus = evt.status && evt.status !== "completed" ? evt.status : "done";
    c.status.textContent = dStatus;
    c.status.className = evt.status && evt.status !== "completed" ? "status skip" : "status done";
    c.card.dataset.finished = "1";
    c.card.classList.add("done");
    if (evt.tokens != null) window._sessTokens = (window._sessTokens || 0) + evt.tokens;
    window._sessCalls = (window._sessCalls || 0) + 1;
    const ttft = TTFT[evt.member] != null ? ` · ${TTFT[evt.member]}ms TTFT` : "";
    // tokens/elapsed may be null: label the absence, never fabricate zeros.
    const dElapsed = evt.elapsed != null ? evt.elapsed.toFixed(1) + "s" : "elapsed unknown";
    const dTokens = evt.tokens != null ? evt.tokens + " tokens" : "tokens unknown";
    c.meta.textContent = `R${evt.round} · ${dElapsed} · ${dTokens}${ttft}`;
    c.card.classList.remove("active");
  } else if (evt.type === "error") {
    c.body.textContent = evt.error;
    c.status.textContent = "error";
  }
}

// A background run can be reopened from ?session=<id> alone: the id is not a
// capability, so it is safe to keep in the URL and reload. Poll, never re-queue.
(function reopenBackgroundFromUrl() {
  const sid = new URLSearchParams(location.search).get("session");
  if (!sid) return;
  rememberSession(sid);
  setControlsDisabled(true);
  setPhase("loading session " + sid);
  const generation = ++displayGeneration;
  window._reopenPromise = pollBackground(sid, generation).finally(() => {
    if (generation === displayGeneration) setControlsDisabled(false);
  });
})();
</script>
</body>
</html>
"""

# --- Session list & stats HTML pages ---

PAGE_CSS = """:root {
  --void:#08090a; --s1:#0f1011; --s2:#161718; --s3:#1c1d20;
  --line:#23252a; --line-2:#303338;
  --text:#f7f8f8; --text-body:#d4d7dc; --text-2:#8a8f98; --text-3:#5c6169;
  --accent:#6470e8; --accent-2:#8f97f2; --accent-bg:rgba(100,112,232,.12);
  --mono: ui-monospace, "SF Mono", SFMono-Regular, Menlo, monospace;
  --sans: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", system-ui, sans-serif;
}
* { box-sizing: border-box; }
body {
  margin: 0 auto; max-width: 1180px; padding: 40px 32px 64px;
  background: var(--void); color: var(--text-body);
  font-family: var(--sans); font-size: 14px; line-height: 1.55;
  font-feature-settings: "cv01", "ss03"; -webkit-font-smoothing: antialiased;
}
h1 { font-size: 19px; font-weight: 560; letter-spacing: -0.021em; color: var(--text); margin: 0; }
h3 { font-size: 13px; font-weight: 560; color: var(--text); margin: 28px 0 10px; letter-spacing: -0.006em; }
.eyebrow { font-family: var(--mono); font-size: 10.5px; font-weight: 500; letter-spacing: .08em;
  text-transform: uppercase; color: var(--text-3); }
a { color: var(--accent-2); text-decoration: none; } a:hover { color: var(--text); }
.masthead { display: flex; align-items: baseline; justify-content: space-between; gap: 24px; margin-bottom: 22px; }
table { border-collapse: collapse; width: 100%; }
th { text-align: left; padding: 0 12px 8px 0; border-bottom: 1px solid var(--line);
  font-family: var(--mono); font-size: 10.5px; font-weight: 500; letter-spacing: .08em;
  text-transform: uppercase; color: var(--text-3); }
td { padding: 8px 12px 8px 0; border-bottom: 1px solid var(--line); font-size: 13px; color: var(--text-body); }
tr:last-child td { border-bottom: 0; }
td.num, .num { font-family: var(--mono); font-size: 12px; color: var(--text-2); font-variant-numeric: tabular-nums; }
td.q { max-width: 520px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
/* KPI row: hairline dividers from a 1px grid gap, no nested cards. */
.kpi { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 1px;
  background: var(--line); border: 1px solid var(--line); border-radius: 10px; overflow: hidden; }
.kpi .box { background: var(--s1); padding: 15px 16px; }
.kpi .n { font-family: var(--mono); font-size: 26px; font-weight: 500; letter-spacing: -0.02em;
  color: var(--text); font-variant-numeric: tabular-nums; }
.kpi .l { font-family: var(--mono); font-size: 10.5px; letter-spacing: .08em; text-transform: uppercase;
  color: var(--text-3); margin-top: 5px; }
.note { font-size: 12px; color: var(--text-3); margin-top: 16px; max-width: 72ch; line-height: 1.6; }"""

def _page(title, eyebrow, heading, body):
    """Secondary pages share PAGE_CSS so their palettes cannot drift apart.
    Each page previously carried its own copy, which is how one of them kept a
    one-off accent colour after the redesign."""
    return (
        '<!DOCTYPE html>\n<html><head><meta charset="utf-8"><title>' + title
        + '</title>\n<style>\n' + PAGE_CSS + '\n</style></head>\n<body>\n'
        + '<div class="masthead">\n  <div><div class="eyebrow">' + eyebrow
        + '</div><h1>' + heading + '</h1></div>\n  <a href="/">Back to council</a>\n</div>\n'
        + body + '\n</body></html>'
    )


SESSIONS_HTML = _page(
    "Agora — Sessions", "Archive", "Past sessions",
    '<table>\n'
    '  <tr><th>Session</th><th>Question</th><th>Intent</th><th>State</th><th>Tokens</th>'
    '<th>Elapsed</th><th>Created</th></tr>\n'
    '{rows}\n'
    '</table>',
)

STATS_HTML = _page(
    "Agora — Stats", "Ledger", "Council statistics",
    '<div class="kpi">\n'
    '  <div class="box"><div class="n">{total_sessions}</div><div class="l">Sessions</div></div>\n'
    '  <div class="box"><div class="n">{total_responses}</div><div class="l">Member responses</div></div>\n'
    '  <div class="box"><div class="n">{unique_members}</div><div class="l">Active members</div></div>\n'
    '  <div class="box"><div class="n">{estimated_responses}</div><div class="l">Pre-fix token rows</div></div>\n'
    '</div>\n'
    '<h3>By member</h3>\n'
    '<table>\n'
    '  <tr><th>Member</th><th>Calls</th><th>Tokens</th><th>Reasoning chunks</th><th>Avg latency</th></tr>\n'
    '  {member_rows}\n'
    '</table>\n'
    '<h3>Today — per model</h3>\n'
    '<table>\n'
    '  <tr><th>Model</th><th>Calls</th><th>Tokens</th></tr>\n'
    '  {today_rows}\n'
    '</table>\n'
    '<p class="note">Recorded token subtotal; estimates and unknown usage are labeled in session JSON. The free tier allows one concurrent request '
    'and resets every 5h / 7d; a single deliberation is 8+ calls.</p>',
)


@app.get("/", response_class=HTMLResponse)
async def root():
    return HTML


@app.get("/api/local-capability")
async def local_capability(request: Request):
    # The ASGI boundary requires a non-simple, same-origin bootstrap request.
    response = JSONResponse({"token": request.app.state.local_capability})
    response.set_cookie(COOKIE_NAME, request.app.state.local_capability,
                        httponly=True, samesite="strict", path="/")
    return response


@app.get("/health")
async def health():
    return {"status": "ok", "council_size": len(COUNCIL)}


@app.get("/stats", response_class=HTMLResponse)
async def stats_page():
    stats = db_stats()
    member_rows = "\n".join(
        f"<tr><td>{html.escape(m['name'])}</td><td class='num'>{m['calls']}</td>"
        f"<td class='num'>{m['tokens']:,}</td>"
        f"<td class='num'>{m['reasoning_tokens']:,}</td>"
        f"<td class='num'>{m['avg_elapsed']}s</td></tr>"
        for m in stats["by_member"]
    )
    member_rows_html = member_rows or "<tr><td colspan='5'>no sessions yet</td></tr>"
    quota = db_quota_today()
    today_rows = "\n".join(
        f"<tr><td>{html.escape(r['model'])}</td><td class='num'>{r['calls']}</td>"
        f"<td class='num'>{r['tokens']:,}</td></tr>"
        for r in quota["by_model"]
    ) or "<tr><td colspan='3'>no calls recorded today</td></tr>"
    return (STATS_HTML
            .replace("{total_sessions}", str(stats["total_sessions"]))
            .replace("{total_responses}", str(stats["total_responses"]))
            .replace("{unique_members}", str(len(stats["by_member"])))
            .replace("{estimated_responses}", str(stats["estimated_responses"]))
            .replace("{today_rows}", today_rows)
            .replace("{member_rows}", member_rows_html))


@app.get("/sessions", response_class=HTMLResponse)
async def sessions_page():
    sessions = db_list_sessions()
    import datetime
    rows = []
    for s in sessions:
        ts = datetime.datetime.fromtimestamp(s["created_at"]).strftime("%Y-%m-%d %H:%M")
        # question is user input and intent is LLM output: both are untrusted
        # HTML. Same-origin scripts can obtain the local launch capability.
        rows.append(
            f"<tr><td><a href='/?session={quote(s['id'], safe='')}'>{html.escape(s['id'][:8])}</a></td>"
            f"<td class='q'>{html.escape(s['question'])}</td>"
            f"<td>{html.escape(s['intent'] or '—')}</td>"
            f"<td>{html.escape(s['status'])}</td>"
            f"<td class='num'>{_format_tokens(s['total_tokens'])}</td>"
            f"<td class='num'>{_format_duration(s['elapsed_total'])}</td>"
            f"<td class='num'>{ts}</td></tr>"
        )
    rows_html = "\n".join(rows) or "<tr><td colspan='7'>no sessions yet</td></tr>"
    return SESSIONS_HTML.replace("{rows}", rows_html)


@app.get("/api/sessions/{session_id}")
async def get_session(session_id: str):
    data = db_get_session(session_id)
    if not data:
        return JSONResponse({"error": "not found"}, status_code=404)
    summary = db_vote_summary(session_id)
    data["votes"] = summary["votes"]
    data["vote_tally"] = summary["plurality"]
    data["vote_summary"] = summary
    data["ballot_version"] = summary["ballot_version"]
    data["eligible_candidate_ids"] = summary["eligible_candidate_ids"] if summary["ballot_version"] == 1 else None
    return JSONResponse(data)


@app.get("/api/sessions/{session_id}/export.md")
async def export_session(session_id: str):
    data = db_get_session(session_id)
    if not data:
        return JSONResponse({"error": "not found"}, status_code=404)
    md = [f"# Agora Session: {html.escape(data['question'])}\n"]
    md.append(f"**State:** {data['status']}  ")
    md.append(f"**Intent:** {html.escape(data['intent'] or '—')}  ")
    md.append(f"**Route:** {', '.join(data['route'])}  ")
    md.append(f"**Created:** {data['created_at']}  ")
    md.append(f"**Tokens: {_format_tokens(data['total_tokens'])}**  ")
    md.append(f"**Time: {_format_duration(data['elapsed_total'])}**  ")
    md.append("Usage is the recorded subtotal; missing/failed calls may have unknown billable usage.  ")
    md.append(f"**Metric:** {data['metric_status']}  ")
    if data['error_code']:
        md.append(f"**Outcome code:** {data['error_code']}  ")
    md.append("Model output below is untrusted Markdown; use a sanitized renderer.\n")
    md.append("---\n")
    # Group by round
    rounds = {}
    for r in data["responses"]:
        rounds.setdefault(r["round"], []).append(r)
    for round_num in sorted(rounds.keys()):
        md.append(f"\n## Round {round_num}\n")
        for r in rounds[round_num]:
            md.append(f"\n### {r['member_name']} ({r['member_id']})\n")
            md.append(f"_State: {r['status']} · {r['answer_kind']} · Time: {_format_duration(r['elapsed'])} · Tokens: {_format_tokens(r['tokens'])}" +
                      (" (estimated)" if r['tokens_estimated'] else " (provider-reported)") + "_\n")
            if r['error_code']:
                md.append(f"Outcome code: {r['error_code']}\n")
            md.append(r["text"])
            md.append("\n")

    # Legacy scores are historical, unverified measurements, not new outcomes.
    if data.get("agreement_before") is not None and data.get("agreement_after") is not None:
        delta = (data["agreement_after"] or 0) - (data["agreement_before"] or 0)
        md.append("\n## Convergence\n")
        md.append(f"- Agreement after round 1: **{data['agreement_before']}/100**")
        md.append(f"- Agreement after round 2: **{data['agreement_after']}/100**")
        md.append(f"- Movement: **{'+' if delta > 0 else ''}{delta}**")
        if data.get("fault_line"):
            md.append(f"- Main fault line: {data['fault_line']}")
        md.append("")

    # Every view uses the frozen candidate universe and normalized ballots.
    summary = db_vote_summary(session_id)
    md.append("\n## Peer Endorsements\n")
    md.append(f"**Ballot status:** {summary['ballot_status']}  ")
    md.append(f"**Eligible answers:** {', '.join(summary['eligible_candidate_ids']) or 'none'}  ")
    md.append("Peer consensus excludes your separate, replaceable human vote.\n")
    if summary["unavailable_voter_ids"]:
        md.append("No counted peer ballot: " + ", ".join(summary["unavailable_voter_ids"]) + "\n")
    for voter, ranked in summary["matrix"].items():
        md.append(f"- **{voter}**: {' → '.join(ranked)}")
    md.append("\n### First-choice tally\n")
    for cid, count in summary["plurality"].items():
        md.append(f"- **{cid}**: {count}")
    md.append("\n### Rank-aggregate points\n")
    for cid, points in summary["borda"].items():
        md.append(f"- **{cid}**: {points}")
    md.append(f"\n**Consensus:** {summary['consensus']}")
    if summary["leader"]:
        md.append(f"**Most endorsed:** {summary['leader']}")
    if summary["human_vote"]:
        vote = summary["human_vote"]
        md.append(f"\n### Your vote\n\n- **{vote['voted_for_id']}**: {html.escape(vote['reason'])}")
    if summary["legacy_votes"]:
        md.append("\nHistorical ballot rows are preserved as unverified diagnostics; they are not rescored or counted.\n")
    # Machine-readable parity witness, generated by the same canonical owner.
    md.append("\n### Canonical ballot data\n")
    md.append("```json\n" + json.dumps(summary, ensure_ascii=True, sort_keys=True, indent=2) + "\n```")
    return StreamingResponse(iter(["\n".join(md)]), media_type="text/markdown",
                             headers={"Content-Disposition": f'attachment; filename="agora-{session_id[:8]}.md"'})


@app.get("/api/stats")
async def stats_json():
    return db_stats()


@app.get("/api/quota")
async def api_quota():
    """Today's recorded subtotal plus estimated/unknown/legacy call counts.

    This is not a provider billing balance: missing usage may be billable.
    """
    return db_quota_today()


# --- Phase 6: Council templates marketplace ---

@app.get("/api/templates")
async def list_templates():
    """List available council templates (Phase 6 marketplace)."""
    return {
        "templates": [
            {
                "id": t["id"],
                "name": t["name"],
                "emoji": t["emoji"],
                "description": t["description"],
                # Full persona info, not just ids: the picker re-skins the cards
                # the moment you choose a council, so the choice is visible
                # before you run anything.
                "members": [
                    {"id": m["id"], "name": m.get("name"), "emoji": m.get("emoji"),
                     "role": m.get("role")}
                    for m in t["members"]
                ],
            }
            for t in TEMPLATES
        ]
    }


@app.post("/api/council/from-template")
async def council_from_template(request: Request):
    """Run a deliberation using a pre-built template (Phase 6 marketplace)."""
    body = await parse_request(request, CouncilRequest)
    template_id = body.template_key
    question = body.question
    force_all, skip_round2, skip_vote = body.force_all, body.skip_round2, body.skip_vote
    image_data_url, max_session_tokens = body.image_data_url, body.max_session_tokens

    # Error payloads used to be returned with a 200 status, so a client could
    # not tell a failed request from a successful one without parsing the body.
    if not template_id:
        return JSONResponse({"error": "template is required"}, status_code=400)
    if not question:
        return JSONResponse({"error": "question is required"}, status_code=400)

    overrides_list = resolve_members(template_id)
    if overrides_list is None:
        return JSONResponse(
            {"error": f"unknown template '{template_id}'",
             "available": [t["id"] for t in TEMPLATES]},
            status_code=400,
        )

    # Convert list -> dict keyed by member_id for stream_council
    member_overrides = {ov["id"]: ov for ov in overrides_list if "id" in ov}

    # Build a route from the override member IDs (templates don't include herald — Herald already classified)
    # If force_all is True, use the full COUNCIL set as fallback
    if force_all:
        route = None  # stream_council will use default
    else:
        route = list(member_overrides.keys())

    if request.headers.get("last-event-id"):
        raise HTTPException(400, "Last-Event-ID replay is unsupported; inspect the stored session")
    return foreground_response(question, force_all, skip_round2, skip_vote,
                       image_data_url=image_data_url, max_session_tokens=max_session_tokens,
                       member_overrides=member_overrides, template_id=template_id)



# --- Phase 6: async background deliberation ---

@app.post("/api/council/async")
async def council_async(request: Request):
    """Queue a background deliberation. Returns immediately with session_id (Phase 6)."""
    body = await parse_request(request, CouncilRequest)
    template_id = body.template_key or None
    question = body.question
    force_all, skip_round2, skip_vote = body.force_all, body.skip_round2, body.skip_vote
    image_data_url, max_session_tokens = body.image_data_url, body.max_session_tokens

    if not question:
        return JSONResponse({"error": "question is required"}, status_code=400)

    # Pre-generate a session_id so the caller can poll status immediately
    session_id = str(uuid.uuid4())[:12]

    # Resolve overrides if a template was named
    member_overrides = None
    if template_id:
        overrides_list = resolve_members(template_id)
        if overrides_list is None:
            return JSONResponse(
                {"error": f"unknown template '{template_id}'"}, status_code=400)
        member_overrides = {ov["id"]: ov for ov in overrides_list if "id" in ov}

    ticket = _reserve_session(session_id)
    queue_position = ticket.queue_position
    try:
        db_begin_session(session_id, question, status="queued", template_id=template_id,
                         mode="background", options={
                             "force_all": force_all, "skip_round2": skip_round2,
                             "skip_vote": skip_vote, "max_session_tokens": max_session_tokens,
                             "image_present": image_data_url is not None,
                         })
        job = asyncio.create_task(_run_async_council(
            session_id, question, force_all=force_all, skip_round2=skip_round2,
            skip_vote=skip_vote, image_data_url=image_data_url,
            max_session_tokens=max_session_tokens, member_overrides=member_overrides,
            template_id=template_id, _admission=ticket,
        ))
        ASYNC_TASKS[session_id] = {"task": job, "admission": ticket}
        job.add_done_callback(lambda task: _background_finished(session_id, task))
    except BaseException:
        ticket.release()
        raise

    return {
        "session_id": session_id,
        "status": "queued", "queue_position": queue_position,
        "poll_url": f"/api/council/async/{session_id}",
        "export_url": f"/api/sessions/{session_id}/export.md",
    }


@app.get("/api/council/async/{session_id}")
async def get_async_status(session_id: str):
    """SQLite is authoritative even after task handles vanish or a restart."""
    session = db_get_session(session_id)
    if not session:
        return JSONResponse({"error": "unknown session_id", "session_id": session_id}, status_code=404)
    return {
        "queue_position": (ASYNC_TASKS[session_id]["admission"].queue_position
                           if session_id in ASYNC_TASKS and ASYNC_TASKS[session_id].get("admission") else 0),
        "session_id": session_id, "status": session["status"],
        "question": session["question"], "started_at": session["started_at"],
        "finished_at": session["finished_at"], "total_tokens": session["total_tokens"],
        "elapsed": session["elapsed_total"], "error_code": session["error_code"],
        "metric_status": session["metric_status"], "template_id": session["template_id"],
        "usage": {k: v for k, v in session["usage"].items() if k != "ledger"},
    }


# --- Orchestration ---

CLASSIFIER_PROMPT = """Classify the user query. Output strict JSON only — no prose, no markdown fences.

Schema: {"intent":"<short phrase>","route":["<member_id>"]}

Members:
- scholar: long docs, research, synthesis, RAG
- seer: vision, images, code, diagrams, creative, visual
- sage: deep reasoning, math, logic, careful analysis
- moderator: synthesis, balance, multi-perspective (only for contested/multi-faceted)
- arbiter: ALWAYS include (final synthesis)

Rules:
- Always include "arbiter".
- Include "moderator" when there are multiple competing perspectives.
- Be conservative — skip members that don't add value (free tier).

Query: {question}

JSON:"""

MODERATOR_SYNTHESIS_PROMPT = """You are The Moderator. Read the council's round-1 responses below and produce TWO things:
1. A 2-3 sentence synthesis of agreements and tensions
2. ONE sharp follow-up question that, when answered, would resolve the strongest point of disagreement

Topic: {question}

Round 1 voices:
{voices}

Output format:
SYNTHESIS: <2-3 sentences>
FOLLOWUP: <one sharp question>
"""


async def classify(question: str, run=None) -> dict:
    prompt = CLASSIFIER_PROMPT.replace("{question}", question)
    _usage = 0
    try:
        result = await _gateway(run, "classifier", "herald", "gpt-oss:20b-cloud").complete(
            model="gpt-oss:20b-cloud",
            messages=[
                {"role": "system", "content": "You output strict JSON only. No prose."},
                {"role": "user", "content": prompt},
            ],
            max_tokens=600,
            temperature=0.1,
        )
        resp = result.response
        _usage = result.total_tokens or 0
        text = (resp.choices[0].message.content or "").strip()
        if text.startswith("```"):
            text = text.split("```", 2)[1]
            if text.startswith("json"):
                text = text[4:]
            text = text.strip()
        data = json.loads(text)
        raw_route = data.get("route") or data.get("members") or []
        valid = {m["id"] for m in COUNCIL if m["id"] != "herald"}
        if not isinstance(raw_route, list):
            raise ValueError("classifier route must be an array")
        # Model output is untrusted. Ignore malformed entries and run each
        # speaking member once, preserving the classifier's original order.
        route = list(dict.fromkeys(
            r for r in raw_route if isinstance(r, str) and r in valid
        ))
        if "arbiter" not in route:
            route.append("arbiter")
        if not route or route == ["arbiter"]:
            route = ["sage", "arbiter"]
        return {"intent": data.get("intent", ""), "route": route, "tokens": _usage}
    except Exception as e:
        return {"intent": "(classifier fallback)", "route": ["sage", "arbiter"],
                "tokens": _usage, "error_code": "classifier_unavailable"}


# The judge runs on the Herald (gpt-oss:20b-cloud) because it is the only
# council model that never contributes an answer of its own — a judge that also
# played would be scoring its own work.
JUDGE_MODEL = "gpt-oss:20b-cloud"
# MEASURED, not guessed: at max_tokens=300 this model spends the entire budget on
# chain-of-thought and returns content='' with finish_reason='length', so the
# judge silently produced nothing. 3000 leaves room for reasoning + the answer.
JUDGE_MAX_TOKENS = 3000

CONVERGENCE_JUDGE_PROMPT = """You are an impartial judge measuring how much a council AGREED.

The council answered:
{question}

ROUND 1 responses:
{round1}

ROUND 2 responses (after a moderator follow-up):
{round2}

Score how much the members substantively agree, 0-100:
  0   = they contradict each other
  100 = they are aligned on substance

Reply in STRICT JSON only, no prose, no markdown fences:
{{"agreement_before": <0-100 for ROUND 1>, "agreement_after": <0-100 for ROUND 2>, "fault_line": "<the single main point of disagreement, max 20 words>"}}

Be decisive and terse. Do not deliberate at length; output the JSON immediately.
JSON:"""


def extract_json_object(text: str) -> Optional[dict]:
    """Pull the first balanced {...} object out of model output.

    Model JSON arrives wrapped in prose or fences often enough that requiring the
    whole string to be valid JSON is a needless failure mode.
    """
    start = text.find("{")
    while start != -1:
        depth = 0
        for i in range(start, len(text)):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    try:
                        obj = json.loads(text[start:i + 1])
                        if isinstance(obj, dict):
                            return obj
                    except json.JSONDecodeError:
                        pass
                    break
        start = text.find("{", start + 1)
    return None


async def judge_convergence(question: str, round1: dict, round2: dict, run=None) -> Optional[dict]:
    """Measure agreement before and after round 2 with one cheap call.

    Deliberately a SEPARATE judge rather than asking the moderator or arbiter to
    emit a parseable score: their prose streams straight to the user, so a
    machine-readable line would either leak into the synthesis mid-render or
    force us to buffer the whole answer. A single judge also puts both numbers
    on one scale, which is what makes the delta meaningful.

    Returns None on any failure — a broken measurement must never break the
    deliberation.
    """
    def _block(voices: dict) -> str:
        return "\n".join(f"- {text[:600]}" for text in voices.values()) or "(no responses)"

    prompt = (CONVERGENCE_JUDGE_PROMPT
              .replace("{question}", question)
              .replace("{round1}", _block(round1))
              .replace("{round2}", _block(round2)))
    try:
        result = await _gateway(run, "judge", "herald", JUDGE_MODEL).complete(
            model=JUDGE_MODEL,
            messages=[
                {"role": "system", "content": "You output strict JSON only. No prose."},
                {"role": "user", "content": prompt},
            ],
            max_tokens=JUDGE_MAX_TOKENS,
            temperature=0.0,
        )
        resp = result.response
        msg = resp.choices[0].message
        judge_tokens = result.total_tokens or 0
        text = (msg.content or "").strip()
        if not text:
            # Reasoning models can spend the whole budget on CoT and return no
            # visible content; the JSON frequently still appears in the reasoning.
            text = (getattr(msg, "reasoning", "") or "").strip()
        data = extract_json_object(text)
        if data is None:
            print(f"[judge-error] no JSON object in {len(text)} chars of output",
                  file=sys.stderr)
            return None
        before, after = data.get("agreement_before"), data.get("agreement_after")
        if not isinstance(before, (int, float)) or not isinstance(after, (int, float)):
            return None
        clamp = lambda v: int(max(0, min(100, v)))
        return {
            "agreement_before": clamp(before),
            "agreement_after": clamp(after),
            "fault_line": str(data.get("fault_line", ""))[:300],
            "tokens": judge_tokens,
        }
    except Exception as e:
        print(f"[judge-error] {e}", file=sys.stderr)
        return None


async def call_member(
    member: dict, messages: list, max_tokens: Optional[int] = None,
    image_data_url: Optional[str] = None, run=None, phase="member",
) -> AsyncGenerator[dict, None]:
    """Yield exactly one typed terminal member outcome, never done after error."""
    if max_tokens is None:
        max_tokens = 1200 if member["model"] in REASONING_MODELS else 500
    if image_data_url and member["model"] == "gemma4:31b":
        messages = [dict(message) for message in messages]
        for i in range(len(messages) - 1, -1, -1):
            if messages[i]["role"] == "user":
                messages[i]["content"] = [
                    {"type": "image_url", "image_url": {"url": image_data_url}},
                    {"type": "text", "text": messages[i]["content"]},
                ]
                break
    t0 = time.time()
    text_chunks, reasoning_chunks = [], []
    usage_tokens, finish_reason, error_code, stream = None, None, None, None
    yield {"type": "start", "member": member["id"]}
    create_kwargs = dict(model=member["model"], messages=messages,
                         max_tokens=max_tokens, temperature=0.7, stream=True)
    if INCLUDE_USAGE:
        create_kwargs["stream_options"] = {"include_usage": True}
    result = CallResult()
    events = _gateway(run, phase, member["id"], member["model"]).events(result, **create_kwargs)
    try:
        async for packet in events:
            if "chunk" not in packet:
                yield {**packet, "member": member["id"]}
                continue
            chunk = packet["chunk"]
            if getattr(chunk, "usage", None):
                usage_tokens = chunk.usage.total_tokens
            if not chunk.choices:
                continue
            reason = getattr(chunk.choices[0], "finish_reason", None)
            if isinstance(reason, str):
                finish_reason = reason
            delta = chunk.choices[0].delta
            if getattr(delta, "content", None):
                text_chunks.append(delta.content)
                yield {"type": "delta", "member": member["id"], "text": delta.content}
            if getattr(delta, "reasoning", None):
                reasoning_chunks.append(delta.reasoning)
                yield {"type": "thinking", "member": member["id"], "text": delta.reasoning}
    except (asyncio.CancelledError, GeneratorExit):
        raise
    except Exception as exc:
        error_code = "provider_deadline" if isinstance(exc, TimeoutError) else "provider_stream_error"
        code = getattr(exc, "status_code", None)
        safe_code = f" (HTTP {code})" if isinstance(code, int) else ""
        yield {"type": "error", "member": member["id"],
               "error": "Provider request failed" + safe_code, "error_code": error_code}
    finally:
        await events.aclose()
    text = "".join(text_chunks)
    if finish_reason in {"length", "content_filter", "error"} and not error_code:
        error_code = "output_truncated" if finish_reason == "length" else "output_unavailable"
    if error_code:
        status = "partial" if text.strip() else "failed"
    else:
        status = "completed" if text.strip() else "no_answer"
        if status == "no_answer":
            error_code = "no_visible_answer"
    # No raw reasoning is promoted to an answer. Usage remains explicitly an
    # estimate if absent; a failed request with no output has unknown usage.
    tokens = result.total_tokens
    outcome = MemberOutcome(member["id"], member["name"], status, text,
                            time.time() - t0, tokens, result.usage_source != "provider",
                            len(reasoning_chunks), finish_reason, error_code)
    yield outcome.event()


def db_save_member_outcome(session_id: str, round_num: int, outcome: MemberOutcome,
                           response_id: Optional[int] = None) -> Optional[int]:
    """One canonical response row; checkpoints update it, never duplicate text."""
    conn = get_conn()
    try:
        values = (outcome.text, outcome.elapsed, outcome.tokens, outcome.reasoning_tokens,
                  int(outcome.tokens_estimated), outcome.status, outcome.answer_kind,
                  outcome.finish_reason, outcome.error_code)
        if response_id is None:
            cursor = conn.execute(
                "INSERT INTO responses (text,elapsed,tokens,reasoning_tokens,tokens_estimated,status,answer_kind,finish_reason,error_code,session_id,member_id,member_name,round) "
                "SELECT ?,?,?,?,?,?,?,?,?,?,?,?,? WHERE EXISTS "
                "(SELECT 1 FROM sessions WHERE id=? AND status='running')",
                values + (session_id, outcome.member_id, outcome.member_name, round_num, session_id),
            )
            response_id = cursor.lastrowid if cursor.rowcount == 1 else None
        else:
            conn.execute(
                "UPDATE responses SET text=?,elapsed=?,tokens=?,reasoning_tokens=?,tokens_estimated=?,status=?,answer_kind=?,finish_reason=?,error_code=? WHERE id=? AND session_id=? AND EXISTS (SELECT 1 FROM sessions WHERE sessions.id=responses.session_id AND sessions.status='running')",
                values + (response_id, session_id),
            )
        conn.commit()
        return response_id
    finally:
        conn.close()


def saved_member(run: RunOutcome, member: dict, messages: list, round_num: int, **kwargs):
    async def generate():
        response_id = None
        outcome = MemberOutcome(member["id"], member["name"], "running")
        gen = call_member(member, messages, run=run, phase=f"round{round_num}", **kwargs)
        terminal = False
        persisted = None
        t0 = time.time()
        try:
            async for event in gen:
                event["round"] = round_num
                if event["type"] == "delta":
                    outcome = replace(outcome, text=outcome.text + event["text"], elapsed=time.time() - t0)
                elif event["type"] == "thinking":
                    outcome = replace(outcome, reasoning_tokens=outcome.reasoning_tokens + 1)
                elif "_outcome" in event:
                    outcome = event["_outcome"]
                    terminal = True
                    run.members.append(outcome)
                if outcome != persisted:
                    response_id = db_save_member_outcome(run.session_id, round_num, outcome, response_id)
                    persisted = outcome
                yield event
        finally:
            try:
                await gen.aclose()
            finally:
                if not terminal:
                    outcome = replace(outcome, status="cancelled", error_code="cancelled", elapsed=time.time() - t0)
                    db_save_member_outcome(run.session_id, round_num, outcome, response_id)
                    run.members.append(outcome)
                run.active_member = None
    gen = generate()
    run.active_member = gen
    return gen


def save_skipped_member(run: RunOutcome, member: dict, round_num: int):
    outcome = MemberOutcome(member["id"], member["name"], "skipped", error_code="session_token_budget")
    db_save_member_outcome(run.session_id, round_num, outcome)
    run.members.append(outcome)
    run.issues.add("session_token_budget")


VOTING_PROMPT = """You are {voter_name}, a member of a council that just deliberated on this topic.

Topic: {question}

What each member said (each visible answer is equally truncated to {excerpt_chars} characters):
{voices}

Now RANK the members whose answers you found most compelling, BEST FIRST. Order
matters. You may NOT rank yourself — a self-nomination measures nothing.

Reply in STRICT JSON with no other text:
{{"ranking": ["<member_id>", "<member_id>"], "reason": "<one sentence, max 25 words>"}}

Rank only from these member IDs: {valid_ids}
JSON:"""





def _display_name(member_id: str, overrides: dict) -> str:
    """Template-aware display name for a member id.

    A template re-skins the council (sage -> "The Pragmatist", moderator ->
    "The Chair"). Every voice block handed to the Moderator, the Arbiter and the
    voters must use the name the user actually sees — three of these blocks used
    COUNCIL_BY_ID[mid]['name'] and quietly leaked the base persona names.
    """
    ov = overrides.get(member_id) or {}
    return ov.get("name") or COUNCIL_BY_ID[member_id]["name"]


def db_checkpoint_run(run: RunOutcome):
    conn = get_conn()
    try:
        conn.execute(
            "UPDATE sessions SET intent=?, route=?, total_tokens=?, metric_status=? WHERE id=? AND status='running'",
            (run.intent, json.dumps(run.route), run.total_tokens, run.metric_status, run.session_id),
        )
        conn.commit()
    finally:
        conn.close()


def _reserve_session(session_id):
    try:
        ticket = SCHEDULER.reserve(session_id)
    except QueueFull:
        raise HTTPException(429, {"error": "Council queue is full; try again shortly",
                                  "error_code": "queue_full"}, headers={"Retry-After": "5"})
    ticket.deadline = time.monotonic() + SESSION_TIMEOUT
    return ticket


class CouncilStreamingResponse(StreamingResponse):
    """Release admission even when transport never starts the body iterator."""
    def __init__(self, *args, admission, **kwargs):
        super().__init__(*args, **kwargs)
        self.admission = admission

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            try:
                close = getattr(self.body_iterator, "aclose", None)
                if close:
                    with anyio.CancelScope(shield=True):
                        await close()
            finally:
                self.admission.release()


def terminal_sse(session_id):
    session = db_get_session(session_id)
    event = {"type": "session_end", "session_id": session_id,
             "status": session["status"], "error_code": session["error_code"],
             "total_tokens": session["total_tokens"], "elapsed": session["elapsed_total"],
             "metric_status": session["metric_status"],
             "usage": {k: v for k, v in session["usage"].items() if k != "ledger"}}
    return "data: " + json.dumps(event) + "\n\n"


def foreground_response(question, force_all, skip_round2, skip_vote=False, **kwargs):
    sid = str(uuid.uuid4())[:12]
    ticket = _reserve_session(sid)
    try:
        source = stream_council(question, force_all, skip_round2, skip_vote,
                                session_id=sid, _admission=ticket, **kwargs)
        return CouncilStreamingResponse(
            heartbeat_events(source, interval=HEARTBEAT_INTERVAL, deadline=ticket.deadline,
                             terminal_on_timeout=lambda: terminal_sse(sid)), admission=ticket,
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
    except BaseException:
        ticket.release()
        raise


async def stream_council(question: str, force_all: bool, skip_round2: bool,
                         skip_vote: bool = False, image_data_url: Optional[str] = None,
                         max_session_tokens: int = 0, member_overrides: Optional[dict] = None,
                         session_id: Optional[str] = None, last_event_id: str = '',
                         template_id: Optional[str] = None, mode: str = "foreground",
                         _admission=None) -> AsyncGenerator[str, None]:
    """Bound queued and active sessions; SQLite remains authoritative."""
    session_id = session_id or str(uuid.uuid4())[:12]
    ticket = _admission or _reserve_session(session_id)
    source = None
    try:
        if db_get_session(session_id) is None:
            db_begin_session(session_id, question, status="queued", template_id=template_id,
                             mode=mode, options={"force_all": force_all, "skip_round2": skip_round2,
                             "skip_vote": skip_vote, "max_session_tokens": max_session_tokens,
                             "image_present": image_data_url is not None})
        if ticket.queue_position:
            yield "data: " + json.dumps({"type": "queued", "session_id": session_id,
                                          "queue_position": ticket.queue_position}) + "\n\n"
        try:
            await asyncio.wait_for(ticket.wait(), max(0, ticket.deadline - time.monotonic()))
        except TimeoutError:
            db_finalize_session(session_id, "failed", error_code="deadline_exceeded")
            yield "data: " + json.dumps({"type": "session_end", "session_id": session_id,
                    "status": "failed", "error_code": "deadline_exceeded", "total_tokens": 0,
                    "elapsed": None, "metric_status": "unavailable"}) + "\n\n"
            return
        source = _execute_council(question, force_all, skip_round2, skip_vote,
                    image_data_url, max_session_tokens, member_overrides, session_id,
                    last_event_id, template_id, mode,
                    _deadline=ticket.deadline)
        async for chunk in source:
            yield chunk
    except (asyncio.CancelledError, GeneratorExit):
        if source is None and db_get_session(session_id) is not None:
            expired = time.monotonic() >= ticket.deadline
            db_finalize_session(session_id, "failed" if expired else "cancelled",
                                error_code="deadline_exceeded" if expired else "cancelled")
        raise
    finally:
        try:
            if source is not None:
                await source.aclose()
        finally:
            ticket.release()


async def _next_council_event(source, timeout):
    """Drain a cancelled child before its ledger and terminal state diverge."""
    task = asyncio.create_task(anext(source), name="agora-council-next")
    try:
        return await asyncio.wait_for(asyncio.shield(task), timeout)
    except BaseException:
        task.cancel()
        with anyio.CancelScope(shield=True):
            await asyncio.gather(task, return_exceptions=True)
        raise


async def _execute_council(question: str, force_all: bool, skip_round2: bool,
                         skip_vote: bool = False,
                         image_data_url: Optional[str] = None,
                         max_session_tokens: int = 0,
                         member_overrides: Optional[dict] = None,
                         session_id: Optional[str] = None,
                         last_event_id: str = '', template_id: Optional[str] = None,
                         mode: str = "foreground",
                         _deadline: Optional[float] = None) -> AsyncGenerator[str, None]:
    """Own lifecycle and terminal persistence independently of transport EOF."""
    session_id = session_id or str(uuid.uuid4())[:12]
    options = {"force_all": force_all, "skip_round2": skip_round2,
               "skip_vote": skip_vote, "max_session_tokens": max_session_tokens,
               "image_present": image_data_url is not None}
    if db_get_session(session_id) is None:
        db_begin_session(session_id, question, status="queued", template_id=template_id,
                         mode=mode, options=options)
    db_start_session(session_id)
    run = RunOutcome(session_id, metric_status="not_requested" if skip_round2 else "pending")
    gen = _council_events(question, force_all, skip_round2, skip_vote,
                          image_data_url, max_session_tokens, member_overrides,
                          session_id, last_event_id, run)
    status, error_code, event_id = None, None, 0
    checkpoint = None
    try:
        deadline = _deadline if _deadline is not None else time.monotonic() + SESSION_TIMEOUT
        while True:
            try:
                remaining = max(0, deadline - asyncio.get_running_loop().time())
                chunk = await _next_council_event(gen, remaining)
            except StopAsyncIteration:
                break
            if chunk.startswith("id: "):
                event_id = int(chunk.split("\n", 1)[0][4:])
            current = (run.intent, tuple(run.route), run.total_tokens, run.metric_status)
            if current != checkpoint:
                db_checkpoint_run(run)
                checkpoint = current
            yield chunk
    except TimeoutError:
        run.issues.add("deadline_exceeded")
        error_code = "deadline_exceeded"
    except (asyncio.CancelledError, GeneratorExit):
        if asyncio.get_running_loop().time() >= deadline:
            run.issues.add("deadline_exceeded")
            error_code = "deadline_exceeded"
        else:
            status, error_code = "cancelled", "cancelled"
        raise
    except Exception:
        run.issues.add("orchestration_failed")
        error_code = "orchestration_failed"
    finally:
        try:
            with anyio.CancelScope(shield=True):
                try:
                    await gen.aclose()
                finally:
                    if run.active_member is not None:
                        await run.active_member.aclose()
        except (asyncio.CancelledError, GeneratorExit):
            if error_code == "deadline_exceeded" or asyncio.get_running_loop().time() >= deadline:
                run.issues.add("deadline_exceeded")
                error_code = "deadline_exceeded"
            else:
                status, error_code = "cancelled", "cancelled"
            raise
        except Exception:
            run.issues.add("cleanup_failed")
        finally:
            # No cleanup await can bypass the synchronous terminal transaction.
            if run.metric_status == "pending":
                run.metric_status = "unavailable"
                run.issues.add("metric_unavailable")
            status = status or run.terminal_status()
            error_code = error_code or run.error_code
            db_finalize_session(session_id, status, error_code=error_code, run=run)
    session = db_get_session(session_id)
    terminal = {"type": "session_end", "session_id": session_id,
                "status": session["status"], "error_code": session["error_code"],
                "total_tokens": session["total_tokens"], "elapsed": session["elapsed_total"],
                "metric_status": session["metric_status"], "usage": {k: v for k, v in session["usage"].items() if k != "ledger"}}
    yield f"id: {event_id + 1}\ndata: {json.dumps(terminal)}\n\n"


async def _council_events(question: str, force_all: bool, skip_round2: bool,
                          skip_vote: bool = False,
                          image_data_url: Optional[str] = None,
                          max_session_tokens: int = 0,
                          member_overrides: Optional[dict] = None,
                          session_id: Optional[str] = None,
                          last_event_id: str = '', run: Optional[RunOutcome] = None) -> AsyncGenerator[str, None]:
    """Phase 4+ multi-round orchestration with persistence.

    member_overrides: optional dict mapping member_id -> {name, system, emoji, role}
    used when the council is invoked via a template. The override name/system
    flows into DB persistence and SSE events; the model tag stays from COUNCIL_BY_ID.
    session_id: optional pre-generated id (Phase 6: async). If None, generate fresh.
    """
    overrides = member_overrides or {}
    if session_id is None:
        session_id = str(uuid.uuid4())[:12]
    # Create the session row before ANY child write so foreign-key enforcement
    # holds even if the client disconnects mid-deliberation.
    event_id = 0

    event_id += 1
    yield f"id: {event_id}\nretry: 3000\n\n"
    event_id += 1
    yield f"id: {event_id}\ndata: {json.dumps({'type':'session','session_id':session_id})}\n\n"
    event_id += 1
    yield f"id: {event_id}\n: heartbeat\n\n"  # Initial keepalive (SSE comment = no client event)

    if overrides:
        # Template path: skip the classifier; use override IDs as the route (Phase 6)
        template_ids = [ov.get('id') for ov in overrides.values()]
        classification = {
            "intent": "(template: " + ", ".join(template_ids) + ")",
            "route": list(overrides.keys()),
        }
    else:
        classification = await classify(question, run)
    event_id += 1
    # Full display info, not just names: switching council is the point of a
    # template, so the cards must visibly change persona, not just label.
    _members = {}
    for m in COUNCIL:
        ov = overrides.get(m["id"]) or {}
        _members[m["id"]] = {
            "name": ov.get("name") or m["name"],
            "emoji": ov.get("emoji") or m["emoji"],
            "role": ov.get("role") or m["role"],
        }
    yield f"id: {event_id}\ndata: {json.dumps({'type':'classify', 'names': {k: v['name'] for k, v in _members.items()}, 'members': _members, **classification})}\n\n"
    route = classification["route"]
    run.intent = classification["intent"]
    if classification.get("error_code"):
        run.issues.add(classification["error_code"])

    # If image is provided, ensure Seer is in route
    if image_data_url and "seer" not in route:
        route.append("seer")

    if force_all and not overrides:
        route = ["scholar", "seer", "sage", "moderator", "arbiter"]
    elif force_all:
        # Template in use — expand to all template members + arbiter if not present
        route = list(overrides.keys())

    run.route = route

    # The gateway accounts every attempt before callers interpret output.
    over_budget = False

    def budget_check():
        return max_session_tokens > 0 and run.total_tokens >= max_session_tokens

    round1_members = [COUNCIL_BY_ID[r] for r in route if r not in ("herald", "arbiter")]
    round1_voices = {}
    for member in round1_members:
        # Apply template override (Phase 6: templates marketplace)
        ov = overrides.get(member["id"])
        if ov:
            member = {**member, **ov}
        if budget_check():
            over_budget = True
            run.issues.add("session_token_budget")
            event_id += 1
            save_skipped_member(run, member, 1)
            yield f"id: {event_id}\ndata: {json.dumps({'type':'skip','member':member['id'],'reason':'session_token_budget'})}\n\n"
            continue
        messages = [
            {"role": "system", "content": member["system"]},
            {"role": "user", "content": question},
        ]
        # Pass image only to vision-capable models (gemma4)
        member_image = image_data_url if member["model"] == "gemma4:31b" else None
        full_text = ""
        async for event in saved_member(run, member, messages, 1, image_data_url=member_image):
            event["round"] = 1
            if event["type"] == "delta":
                full_text += event["text"]
            event_id += 1
            yield f"id: {event_id}\ndata: {json.dumps({k:v for k,v in event.items() if not k.startswith('_')})}\n\n"
        round1_voices[member["id"]] = full_text.strip()

    event_id += 1
    yield f"id: {event_id}\n: heartbeat\n\n"  # Keepalive after round-1 members

    # Arbiter R1
    arbiter_r1_text = ""
    if "arbiter" in route:
        if budget_check():
            over_budget = True
            run.issues.add("session_token_budget")
            event_id += 1
            save_skipped_member(run, {**COUNCIL_BY_ID["arbiter"], **(overrides.get("arbiter") or {})}, 1)
            yield f"id: {event_id}\ndata: {json.dumps({'type':'skip','member':'arbiter','reason':'session_token_budget'})}\n\n"
        else:
            arbiter = COUNCIL_BY_ID["arbiter"]
            arbiter_ov = overrides.get("arbiter")
            if arbiter_ov:
                arbiter = {**arbiter, **arbiter_ov}
            arbiter_messages = [
                {"role": "system", "content": arbiter["system"]},
                {"role": "user", "content":
                    f"Topic: {question}\n\n"
                    f"Round 1 voices:\n" +
                    "\n".join(f"- {_display_name(mid, overrides)}: {voice}" for mid, voice in round1_voices.items()) +
                    "\n\nCite which members said what, then write the strongest synthesis."}
            ]
            full_text = ""
            async for event in saved_member(run, arbiter, arbiter_messages, 1, max_tokens=600):
                event["round"] = 1
                if event["type"] == "delta":
                    full_text += event["text"]
                event_id += 1
                yield f"id: {event_id}\ndata: {json.dumps({k:v for k,v in event.items() if not k.startswith('_')})}\n\n"
            arbiter_r1_text = full_text

    # Freeze R1 candidacy even when peer voting is skipped by request.
    db_store_eligibility(session_id)
    # Voting phase: completed R1 answerers rank peers; Arbiter is synthesis only.
    if not skip_vote:
        event_id += 1
        yield f"id: {event_id}\ndata: {json.dumps({'type':'voting_start'})}\n\n"
        # Use only round-1 voices (not full debate) for clarity
        # Apply overrides so template-customized names show up in voting
        voters = [{**m, **(overrides.get(m["id"]) or {})} for m in round1_members]
        # Vote only on completed, visible round-1 answers. Partial prefixes
        # remain exportable, but are deliberately not certified candidates.
        valid_ids = db_vote_summary(session_id)["eligible_candidate_ids"]
        voters = [voter for voter in voters if voter["id"] in valid_ids]
        answers = {**round1_voices, "arbiter": arbiter_r1_text}
        vote_voices_block = "\n".join(
            f"- {_display_name(mid, overrides)} ({mid}): {answers[mid].strip()[:ANSWER_EXCERPT_CHARS]}"
            for mid in valid_ids
        )
        for voter in voters:
            if budget_check():
                over_budget = True
                run.issues.add("session_token_budget")
                event_id += 1
                yield f"id: {event_id}\ndata: {json.dumps({'type':'skip','member':voter['id'],'reason':'session_token_budget','phase':'vote'})}\n\n"
                continue
            prompt = VOTING_PROMPT.replace("{excerpt_chars}", str(ANSWER_EXCERPT_CHARS)).replace("{voter_name}", voter["name"]) \
                                   .replace("{question}", question) \
                                   .replace("{voices}", vote_voices_block) \
                                   .replace("{valid_ids}", ", ".join(valid_ids))
            messages = [
                {"role": "system", "content": voter["system"]},
                {"role": "user", "content": prompt},
            ]
            event_id += 1
            yield f"id: {event_id}\ndata: {json.dumps({'type':'vote_start','voter':voter['id']})}\n\n"
            try:
                result = await _gateway(run, "vote", voter["id"], voter["model"]).complete(
                    model=voter["model"],
                    messages=messages,
                    max_tokens=600,
                    temperature=0.2,
                )
                resp = result.response
                vote_text = resp.choices[0].message.content.strip() if resp.choices[0].message.content else ""
                if vote_text.startswith("```"):
                    vote_text = vote_text.split("```", 2)[1]
                    if vote_text.startswith("json"):
                        vote_text = vote_text[4:]
                    vote_text = vote_text.strip()
                if not vote_text:
                    # Reasoning model — no visible content. Capture reasoning instead.
                    reasoning = getattr(resp.choices[0].message, "reasoning", "") or ""
                    run.issues.add("vote_unavailable")
                    event_id += 1
                    yield f"id: {event_id}\ndata: {json.dumps({'type':'vote_invalid','voter':voter['id'],'raw':f'(empty content) reasoning={reasoning[:200]}'})}\n\n"
                    continue
                try:
                    vote_data = json.loads(vote_text)
                except json.JSONDecodeError as je:
                    run.issues.add("vote_unavailable")
                    event_id += 1
                    yield f"id: {event_id}\ndata: {json.dumps({'type':'vote_invalid','voter':voter['id'],'raw':vote_text[:200]})}\n\n"
                    continue
                try:
                    ballot = normalize_ballot(vote_data, voter["id"], valid_ids)
                except ValueError:
                    run.issues.add("vote_unavailable")
                    event_id += 1
                    yield f"id: {event_id}\ndata: {json.dumps({'type':'vote_invalid','voter':voter['id'],'reason':'invalid ballot schema'})}\n\n"
                    continue
                ranked, reason = ballot["ranking"], ballot["reason"]
                if ranked:
                    db_save_ballot(session_id, voter["id"], {"ranking": ranked, "reason": reason})
                    event_id += 1
                    yield f"id: {event_id}\ndata: {json.dumps({'type':'vote_done','voter':voter['id'],'voted_for':ranked[0],'ranking':ranked,'reason':reason})}\n\n"
                else:
                    run.issues.add("vote_unavailable")
                    event_id += 1
                    yield f"id: {event_id}\ndata: {json.dumps({'type':'vote_invalid','voter':voter['id'],'raw':vote_text[:200],'reason':'no eligible member ranked'})}\n\n"
            except Exception:
                run.issues.add("vote_unavailable")
                event_id += 1
                yield f"id: {event_id}\ndata: {json.dumps({'type':'vote_error','voter':voter['id'],'error':'Vote unavailable','error_code':'vote_unavailable'})}\n\n"

        agg = db_vote_summary(session_id)
        event_id += 1
        yield f"id: {event_id}\ndata: {json.dumps({'type':'voting_tally', **agg})}\n\n"

    if skip_round2:
        return

    if not round1_voices:
        return

    event_id += 1
    yield f"id: {event_id}\ndata: {json.dumps({'type':'round','round':2})}\n\n"

    voices_block = "\n".join(
        f"- {_display_name(mid, overrides)} ({mid}): {voice}" for mid, voice in round1_voices.items()
    )

    moderator = COUNCIL_BY_ID.get("moderator")
    mod_ov = overrides.get("moderator")
    if moderator and mod_ov:
        moderator = {**moderator, **mod_ov}
    followup = ""
    if moderator and moderator["id"] in route:
        if budget_check():
            over_budget = True
            run.issues.add("session_token_budget")
            event_id += 1
            save_skipped_member(run, {**COUNCIL_BY_ID["moderator"], **(overrides.get("moderator") or {})}, 2)
            yield f"id: {event_id}\ndata: {json.dumps({'type':'skip','member':'moderator','reason':'session_token_budget','round':2})}\n\n"
        else:
            moderator_prompt = MODERATOR_SYNTHESIS_PROMPT.replace("{question}", question).replace("{voices}", voices_block)
            mod_messages = [
                {"role": "system", "content": moderator["system"]},
                {"role": "user", "content": moderator_prompt},
            ]
            mod_text = ""
            async for event in saved_member(run, moderator, mod_messages, 2, max_tokens=300):
                event["round"] = 2
                if event["type"] == "delta":
                    mod_text += event["text"]
                event_id += 1
                yield f"id: {event_id}\ndata: {json.dumps({k:v for k,v in event.items() if not k.startswith('_')})}\n\n"
            if "FOLLOWUP:" in mod_text:
                followup = mod_text.split("FOLLOWUP:", 1)[1].strip().split("\n")[0]
            else:
                sentences = mod_text.strip().split(".")
                followup = (sentences[-2] + ".").strip() if len(sentences) > 1 else mod_text.strip()

    if not followup:
        followup = "Given the strongest point of disagreement above, which side is right and why?"

    round2_voices = {}
    # The Moderator's round-2 contribution IS the synthesis above. round1_members
    # includes the moderator whenever it was routed, so iterating it directly
    # wrote a SECOND round-2 row for the same member (under its override name).
    r2_members = [m for m in round1_members if m["id"] != "moderator"]
    for member in r2_members:
        # Apply override again (fresh per-iteration since round 1 rebound member)
        ov2 = overrides.get(member["id"])
        if ov2:
            member = {**member, **ov2}
        if budget_check():
            over_budget = True
            run.issues.add("session_token_budget")
            event_id += 1
            save_skipped_member(run, member, 2)
            yield f"id: {event_id}\ndata: {json.dumps({'type':'skip','member':member['id'],'reason':'session_token_budget','round':2})}\n\n"
            continue
        member_messages = [
            {"role": "system", "content": member["system"]},
            {"role": "user", "content":
                f"Topic: {question}\n\n"
                f"Other council members' round-1 responses:\n{voices_block}\n\n"
                f"Moderator's follow-up: {followup}\n\n"
                f"Answer the follow-up. Reference other members where relevant. Keep under 200 words."}
        ]
        full_text = ""
        async for event in saved_member(run, member, member_messages, 2, max_tokens=300):
            event["round"] = 2
            if event["type"] == "delta":
                full_text += event["text"]
            event_id += 1
            yield f"id: {event_id}\ndata: {json.dumps({k:v for k,v in event.items() if not k.startswith('_')})}\n\n"
        round2_voices[member["id"]] = full_text.strip()

    if "arbiter" in route:
        if budget_check():
            over_budget = True
            run.issues.add("session_token_budget")
            event_id += 1
            save_skipped_member(run, {**COUNCIL_BY_ID["arbiter"], **(overrides.get("arbiter") or {})}, 2)
            yield f"id: {event_id}\ndata: {json.dumps({'type':'skip','member':'arbiter','reason':'session_token_budget','round':2})}\n\n"
        else:
            arbiter = COUNCIL_BY_ID["arbiter"]
            arbiter_ov = overrides.get("arbiter")
            if arbiter_ov:
                arbiter = {**arbiter, **arbiter_ov}
            # Use override names if present (Phase 6: templates)
            all_voices = "\n\n".join(
                f"--- {_display_name(mid, overrides)} ROUND 1 ---\n{voices1}\n--- ROUND 2 ---\n{round2_voices.get(mid, '(no response)')}"
                for mid, voices1 in round1_voices.items()
            )
            arbiter_messages = [
                {"role": "system", "content": arbiter["system"]},
                {"role": "user", "content":
                    f"Topic: {question}\n\n"
                    f"Moderator's follow-up: {followup}\n\n"
                    f"All voices (Rounds 1 & 2):\n{all_voices}\n\n"
                    f"Write the final, decisive synthesis. Cite members."}
            ]
            full_text = ""
            async for event in saved_member(run, arbiter, arbiter_messages, 2, max_tokens=600):
                event["round"] = 2
                if event["type"] == "delta":
                    full_text += event["text"]
                event_id += 1
                yield f"id: {event_id}\ndata: {json.dumps({k:v for k,v in event.items() if not k.startswith('_')})}\n\n"

    # --- Convergence measurement (item P1) ---
    # Only meaningful when round 2 actually ran: the whole point is the delta
    # between the two rounds, and a single-model chatbot cannot produce it.
    if round2_voices:
        if budget_check():
            over_budget = True
            run.issues.add("session_token_budget")
            consensus = None
        else:
            consensus = await judge_convergence(question, round1_voices, round2_voices, run)
        if consensus:
            run.metric_status = "available"
            db_save_consensus(session_id, consensus["agreement_before"],
                              consensus["agreement_after"], consensus["fault_line"])
            event_id += 1
            yield f"id: {event_id}\ndata: {json.dumps({'type':'consensus','agreement_before':consensus['agreement_before'],'agreement_after':consensus['agreement_after'],'fault_line':consensus['fault_line']})}\n\n"
        else:
            run.metric_status = "unavailable"
            run.issues.add("metric_unavailable")
            event_id += 1
            yield f"id: {event_id}\ndata: {json.dumps({'type':'metric_unavailable','metric_status':'unavailable'})}\n\n"


    if over_budget:
        event_id += 1
        yield f"id: {event_id}\ndata: {json.dumps({'type':'budget_exceeded','tokens_used':run.total_tokens,'limit':max_session_tokens})}\n\n"

    event_id += 1
    yield f"id: {event_id}\n: heartbeat\n\n"  # Final keepalive before session save



@app.post("/api/upload")
async def upload_image(request: Request):
    """Accept an image upload, return a data URL the UI can pass back to /api/council."""
    body = await parse_request(request, UploadRequest)
    try:
        data_url, size_bytes = body.validated_image()
    except ValueError:
        return JSONResponse({"error": "invalid or corrupt image"}, status_code=422)
    return {"data_url": data_url, "filename": body.filename, "size_bytes": size_bytes}


@app.post("/api/council")
async def council(request: Request):
    body = await parse_request(request, CouncilRequest)
    last_event_id = request.headers.get('last-event-id', '')
    template_id = body.template_key or None
    member_overrides = None
    if template_id:
        member_overrides = {member["id"]: member for member in resolve_members(template_id)}
    question = body.question
    force_all, skip_round2, skip_vote = body.force_all, body.skip_round2, body.skip_vote
    image_data_url, max_session_tokens = body.image_data_url, body.max_session_tokens
    if not question:
        return JSONResponse({"error": "question is required"}, status_code=400)
    if last_event_id:
        raise HTTPException(400, "Last-Event-ID replay is unsupported; inspect the stored session")
    return foreground_response(question, force_all, skip_round2, skip_vote,
                       image_data_url=image_data_url, max_session_tokens=max_session_tokens,
                       template_id=template_id, member_overrides=member_overrides)



@app.post("/api/sessions/{session_id}/vote")
async def submit_vote(session_id: str, request: Request):
    """Human votes on which council member gave the best response."""
    body = await parse_request(request, VoteRequest)
    voted_for, reason = body.voted_for_id, body.reason
    if not voted_for:
        return JSONResponse({"error": "voted_for_id required"}, status_code=400)
    db_save_ballot(session_id, "human", {"ranking": [voted_for], "reason": reason})
    return {"ok": True, "voted_for": voted_for}


@app.get("/api/sessions/{session_id}/votes")
async def get_votes(session_id: str):
    """Return the same persisted candidate/ballot aggregate as the live stream."""
    summary = db_vote_summary(session_id)
    if summary is None:
        raise HTTPException(404, "session not found")
    return summary


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=LOCAL_PORT)
