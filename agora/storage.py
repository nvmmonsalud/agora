"""SQLite persistence. Constructing a Store never opens its database."""

import json
from contextlib import closing
import os
import sqlite3
import time
from pathlib import Path
from typing import Optional

from agora.provenance import (
    canonical,
    content_hash,
    read_snapshot,
    read_request_snapshot,
    session_participation,
)
from agora.retention import RetentionError, preview, validate_preview
from agora.sources import read_bound_sources
from agora.citations import citation_report
from agora.catalog import COUNCIL_BY_ID
from agora.llm import PREFLIGHT_MESSAGES
from agora.outcomes import TERMINAL_STATUSES, MemberOutcome, RunOutcome
from agora.voting import aggregate_rankings, normalize_ballot


class BallotError(Exception):
    """A persisted ballot violates the current session's voting rules."""

    def __init__(self, status_code, detail):
        super().__init__(detail)
        self.status_code, self.detail = status_code, detail
        self.headers = None


SEARCH_INDEX_VERSION = 5
SEARCH_QUERY_MAX_CHARS = 200
SEARCH_LIMIT_MAX = 50
SEARCH_OFFSET_MAX = 10000


class Store:
    def __init__(self, path):
        self.DB_PATH = Path(path)

    def get_conn(self) -> sqlite3.Connection:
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
        conn = sqlite3.connect(self.DB_PATH)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=5000")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    def _restrict_permissions(self):
        """Owner-only, like its backups: the file holds every question, source and answer.

        SQLite creates a database with the process umask (usually world-readable) and gives
        the WAL and shared-memory sidecars the mode of the main file, so the main file is
        created and narrowed here before the first connection opens it.
        """
        try:
            os.close(os.open(self.DB_PATH, os.O_CREAT | os.O_RDWR, 0o600))
            for suffix in ("", "-wal", "-shm"):
                sidecar = Path(str(self.DB_PATH) + suffix)
                if sidecar.exists():
                    os.chmod(sidecar, 0o600)
        except OSError:
            # A filesystem without POSIX modes is the operator's to protect another way.
            pass

    def db_init(self):
        """Create tables and additive migrations at explicit application startup."""
        self._restrict_permissions()
        conn = self.get_conn()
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
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(responses)")}
        if "tokens_estimated" not in cols:
            conn.execute(
                "ALTER TABLE responses ADD COLUMN tokens_estimated INTEGER DEFAULT 1"
            )
        vcols = {r["name"] for r in conn.execute("PRAGMA table_info(votes)")}
        if "ranking" not in vcols:
            conn.execute("ALTER TABLE votes ADD COLUMN ranking TEXT")
        if "ballot_version" not in vcols:
            conn.execute(
                "ALTER TABLE votes ADD COLUMN ballot_version INTEGER NOT NULL DEFAULT 0"
            )
        conn.execute(
            (
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_canonical_ballot ON votes(session_id, "
                "voter_id) WHERE ballot_version=1"
            )
        )
        scols = {r["name"] for r in conn.execute("PRAGMA table_info(sessions)")}
        for col, decl in (
            ("agreement_before", "REAL"),
            ("agreement_after", "REAL"),
            ("fault_line", "TEXT"),
        ):
            if col not in scols:
                conn.execute(f"ALTER TABLE sessions ADD COLUMN {col} {decl}")
        for col, decl in (
            ("status", "TEXT NOT NULL DEFAULT 'legacy_unverified'"),
            ("template_id", "TEXT"),
            ("mode", "TEXT"),
            ("options", "TEXT"),
            ("started_at", "REAL"),
            ("finished_at", "REAL"),
            ("error_code", "TEXT"),
            ("outcome_version", "INTEGER DEFAULT 0"),
            ("metric_status", "TEXT NOT NULL DEFAULT 'unavailable'"),
            ("notification_status", "TEXT NOT NULL DEFAULT 'unverified'"),
            ("provenance_json", "TEXT"),
            ("provenance_sha256", "TEXT"),
            ("sources_json", "TEXT"),
            ("trashed_at", "REAL"),
            ("retention_version", "INTEGER NOT NULL DEFAULT 0"),
            ("eligible_candidate_ids", "TEXT"),
            ("ballot_names", "TEXT"),
            ("ballot_version", "INTEGER NOT NULL DEFAULT 0"),
        ):
            if col not in scols:
                conn.execute(f"ALTER TABLE sessions ADD COLUMN {col} {decl}")
        for col, decl in (
            ("status", "TEXT NOT NULL DEFAULT 'legacy_unverified'"),
            ("answer_kind", "TEXT NOT NULL DEFAULT 'unverified'"),
            ("finish_reason", "TEXT"),
            ("error_code", "TEXT"),
        ):
            if col not in cols:
                conn.execute(f"ALTER TABLE responses ADD COLUMN {col} {decl}")
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_responses_session ON responses(session_id)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_responses_round ON responses(session_id, round)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_votes_session ON votes(session_id)"
        )
        conn.execute("""
        CREATE TABLE IF NOT EXISTS usage (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            model TEXT NOT NULL,
            day TEXT NOT NULL,
            tokens INTEGER NOT NULL DEFAULT 0,
            created_at REAL NOT NULL
        )
    """)
        conn.execute("""
        CREATE TABLE IF NOT EXISTS preflight_refusals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            phase TEXT NOT NULL,
            member_id TEXT NOT NULL,
            model TEXT NOT NULL,
            provider TEXT NOT NULL,
            code TEXT NOT NULL,
            FOREIGN KEY (session_id) REFERENCES sessions(id)
        )
        """)
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_preflight_session ON preflight_refusals(session_id)"
        )
        usage_columns = {row[1] for row in conn.execute("PRAGMA table_info(usage)")}
        for column, declaration in {
            "session_id": "TEXT",
            "phase": "TEXT",
            "member_id": "TEXT",
            "provider": "TEXT",
            "attempt": "INTEGER",
            "outcome": "TEXT",
            "started_at": "REAL",
            "finished_at": "REAL",
            "prompt_tokens": "INTEGER",
            "completion_tokens": "INTEGER",
            "total_tokens": "INTEGER",
            "usage_source": "TEXT NOT NULL DEFAULT 'legacy_unattributed'",
            "request_json": "TEXT",
            "request_sha256": "TEXT",
        }.items():
            if column not in usage_columns:
                conn.execute(f"ALTER TABLE usage ADD COLUMN {column} {declaration}")
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_usage_session ON usage(session_id)"
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_usage_day ON usage(day, model)")
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_sessions_history ON sessions(created_at DESC,id DESC)"
        )
        conn.execute("""
        CREATE TABLE IF NOT EXISTS worksheets (
            session_id TEXT PRIMARY KEY REFERENCES sessions(id) ON DELETE CASCADE,
            document_json TEXT NOT NULL,
            version INTEGER NOT NULL CHECK(version > 0),
            updated_at REAL NOT NULL
        )
        """)
        # Full-text search over questions and answers.
        #
        # The index is a cache of the tables and every mutation that can change indexed text
        # has a trigger: session insert/update/delete, response insert/update/delete. Review
        # caught three drifts in a version that only watched inserts, so each path is covered
        # explicitly:
        #   - db_checkpoint_run updates sessions.intent after the row exists;
        #   - a response whose text is blanked would otherwise keep its stale document, because
        #     a WHEN guard on the update trigger also skips the delete;
        #   - deletions left orphaned documents behind entirely.
        #
        # Older databases predate `intent` and the newer response columns, so every expression
        # and every trigger is composed from what this database actually has.
        session_columns = {row[1] for row in conn.execute("PRAGMA table_info(sessions)")}
        response_columns = {row[1] for row in conn.execute("PRAGMA table_info(responses)")}
        question_new = "COALESCE(NEW.question, '')" if "question" in session_columns else "''"
        intent_new = "COALESCE(NEW.intent, '')" if "intent" in session_columns else "''"
        question_row = "COALESCE(question, '')" if "question" in session_columns else "''"
        intent_row = "COALESCE(intent, '')" if "intent" in session_columns else "''"
        response_indexable = {"text", "member_id", "round"} <= response_columns

        # An index version drives a rebuild when the schema or the trigger set changes, so a
        # partial or older index is replaced rather than trusted. FTS5 tables cannot be ALTERed,
        # so a version change drops the table and its triggers and recreates them.
        conn.execute(
            "CREATE TABLE IF NOT EXISTS search_docs_meta (version INTEGER NOT NULL)"
        )
        stored = conn.execute("SELECT version FROM search_docs_meta").fetchone()
        stale = stored is None or stored[0] != SEARCH_INDEX_VERSION
        if stale:
            for trigger in (
                "search_docs_session_ai", "search_docs_session_au", "search_docs_session_ad",
                "search_docs_response_ai", "search_docs_response_au",
                "search_docs_response_au_clear", "search_docs_response_au_set",
                "search_docs_response_ad",
            ):
                conn.execute(f"DROP TRIGGER IF EXISTS {trigger}")
            conn.execute("DROP TABLE IF EXISTS search_docs")

        conn.execute(
            """CREATE VIRTUAL TABLE IF NOT EXISTS search_docs USING fts5(
                   text,
                   session_id UNINDEXED,
                   kind UNINDEXED,
                   member_id UNINDEXED,
                   round_no UNINDEXED,
                   doc_id UNINDEXED
               )"""
        )

        conn.execute(
            f"""CREATE TRIGGER IF NOT EXISTS search_docs_session_ai AFTER INSERT ON sessions
                BEGIN
                    INSERT INTO search_docs(text, session_id, kind, member_id, round_no, doc_id)
                    VALUES (
                        {question_new} || ' ' || {intent_new},
                        NEW.id, 'question', '', NULL, 's:' || NEW.id
                    );
                END"""
        )
        session_text_columns = [c for c in ("question", "intent") if c in session_columns]
        if session_text_columns:
            conn.execute(
                f"""CREATE TRIGGER IF NOT EXISTS search_docs_session_au
                    AFTER UPDATE OF {", ".join(session_text_columns)} ON sessions
                    BEGIN
                        DELETE FROM search_docs WHERE doc_id = 's:' || NEW.id;
                        INSERT INTO search_docs(text, session_id, kind, member_id, round_no, doc_id)
                        VALUES (
                            {question_new} || ' ' || {intent_new},
                            NEW.id, 'question', '', NULL, 's:' || NEW.id
                        );
                    END"""
            )
        conn.execute(
            """CREATE TRIGGER IF NOT EXISTS search_docs_session_ad AFTER DELETE ON sessions
               BEGIN
                   DELETE FROM search_docs WHERE session_id = OLD.id;
               END"""
        )

        if response_indexable:
            response_doc_id = (
                "'r:' || NEW.session_id || ':' || NEW.member_id || ':' || NEW.round"
            )
            conn.execute(
                # Delete first as well: a document id is unique in the index even if the
                # responses table holds more than one row for that key, so the index can never
                # carry two texts for one answer.
                f"""CREATE TRIGGER IF NOT EXISTS search_docs_response_ai
                    AFTER INSERT ON responses
                    BEGIN
                        DELETE FROM search_docs
                        WHERE doc_id = 'r:' || NEW.session_id || ':' || NEW.member_id
                                      || ':' || NEW.round;
                        INSERT INTO search_docs(text, session_id, kind, member_id, round_no, doc_id)
                        SELECT NEW.text, NEW.session_id, 'answer', NEW.member_id, NEW.round,
                               {response_doc_id}
                        WHERE NEW.text IS NOT NULL AND NEW.text <> '';
                    END"""
            )
            # One trigger, not two: SQLite does not define the order in which several
            # triggers on the same event fire, so a clear/set pair could delete a document it
            # had just written.
            #
            # The document is always re-derived from the NEWEST row for the answer rather than
            # from NEW. The responses table can hold more than one row for one
            # (session, member, round); indexing NEW would let an update to an older duplicate
            # replace the current text, and the result would then contradict the rebuild, which
            # takes MAX(id). Deriving from the newest row makes update and rebuild agree by
            # construction, and lets either of them repair the other.
            newest_row = (
                "(SELECT MAX(x.id) FROM responses x"
                " WHERE x.session_id = NEW.session_id"
                "   AND x.member_id = NEW.member_id"
                "   AND x.round = NEW.round)"
            )
            conn.execute(
                f"""CREATE TRIGGER IF NOT EXISTS search_docs_response_au
                    AFTER UPDATE OF text ON responses
                    BEGIN
                        DELETE FROM search_docs
                        WHERE doc_id = 'r:' || NEW.session_id || ':' || NEW.member_id
                                      || ':' || NEW.round;
                        INSERT INTO search_docs(text, session_id, kind, member_id, round_no, doc_id)
                        SELECT x.text, x.session_id, 'answer', x.member_id, x.round,
                               'r:' || x.session_id || ':' || x.member_id || ':' || x.round
                        FROM responses x
                        WHERE x.session_id = NEW.session_id
                          AND x.member_id = NEW.member_id
                          AND x.round = NEW.round
                          AND x.id = {newest_row}
                          AND x.text IS NOT NULL AND x.text <> '';
                    END"""
            )
            # Deleting one row must not remove the answer if another row for it survives:
            # the document is re-derived from the newest remaining row, and removed only when
            # none is left. Deleting an older duplicate therefore leaves the newest indexed.
            conn.execute(
                """CREATE TRIGGER IF NOT EXISTS search_docs_response_ad
                   AFTER DELETE ON responses
                   BEGIN
                       DELETE FROM search_docs
                       WHERE doc_id = 'r:' || OLD.session_id || ':' || OLD.member_id
                                     || ':' || OLD.round;
                       INSERT INTO search_docs(text, session_id, kind, member_id, round_no, doc_id)
                       SELECT x.text, x.session_id, 'answer', x.member_id, x.round,
                              'r:' || x.session_id || ':' || x.member_id || ':' || x.round
                       FROM responses x
                       WHERE x.session_id = OLD.session_id
                         AND x.member_id = OLD.member_id
                         AND x.round = OLD.round
                         AND x.id = (SELECT MAX(y.id) FROM responses y
                                     WHERE y.session_id = OLD.session_id
                                       AND y.member_id = OLD.member_id
                                       AND y.round = OLD.round)
                         AND x.text IS NOT NULL AND x.text <> '';
                   END"""
            )

        if stale:
            conn.execute(
                f"""INSERT INTO search_docs(text, session_id, kind, member_id, round_no, doc_id)
                    SELECT {question_row} || ' ' || {intent_row},
                           id, 'question', '', NULL, 's:' || id
                    FROM sessions"""
            )
            if response_indexable:
                # Only the newest row per answer is indexed. The legacy write path could
                # leave two rows for one (session, member, round); rebuilding from all of them
                # would restore a superseded text alongside the current one, so the repair
                # would reintroduce the very drift it exists to fix.
                conn.execute(
                    """INSERT INTO search_docs(text, session_id, kind, member_id, round_no, doc_id)
                       SELECT r.text, r.session_id, 'answer', r.member_id, r.round,
                              'r:' || r.session_id || ':' || r.member_id || ':' || r.round
                       FROM responses r
                       WHERE r.text IS NOT NULL AND r.text <> ''
                         AND r.id = (SELECT MAX(x.id) FROM responses x
                                     WHERE x.session_id = r.session_id
                                       AND x.member_id = r.member_id
                                       AND x.round = r.round)"""
                )
            conn.execute("DELETE FROM search_docs_meta")
            conn.execute(
                "INSERT INTO search_docs_meta(version) VALUES (?)", (SEARCH_INDEX_VERSION,)
            )
        conn.commit()
        conn.close()

    def db_begin_session(
        self,
        session_id: str,
        question: str,
        *,
        status: str = "running",
        template_id: Optional[str] = None,
        mode: str = "foreground",
        options: Optional[dict] = None,
        provenance: Optional[dict] = None,
        sources: Optional[list] = None,
    ):
        """Admit a durable parent before scheduling or any child writes."""
        if status not in {"queued", "running"}:
            raise ValueError("invalid admission state")
        options = options or {}
        now = time.time()
        conn = self.get_conn()
        try:
            conn.execute(
                (
                    "INSERT INTO sessions (id, question, created_at, status, template_id, mode, "
                    "options, started_at, outcome_version, metric_status, notification_status, provenance_json, provenance_sha256, sources_json) VALUES (?, ?, ?, ?, ?, ?,"
                    " ?, ?, 1, ?, 'not_requested', ?, ?, ?) ON CONFLICT(id) DO NOTHING"
                ),
                (
                    session_id,
                    question,
                    now,
                    status,
                    template_id,
                    mode,
                    json.dumps(options),
                    now if status == "running" else None,
                    "not_requested" if options.get("skip_round2") else "pending",
                    canonical(provenance) if provenance is not None else None,
                    content_hash(provenance) if provenance is not None else None,
                    canonical(sources) if sources is not None else None,
                ),
            )
            conn.commit()
        finally:
            conn.close()

    def db_record_notification(self, session_id: str, status: str):
        """Persist delivery independently of the council's status and usage."""
        if status not in {"disabled", "sent", "unavailable"}:
            raise ValueError("invalid notification outcome")
        conn = self.get_conn()
        try:
            conn.execute(
                "UPDATE sessions SET notification_status=? WHERE id=?",
                (status, session_id),
            )
            conn.commit()
        finally:
            conn.close()

    def db_start_session(self, session_id: str):
        conn = self.get_conn()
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

    def _close_running_members(self, conn, session_id: Optional[str] = None):
        """Repair child state in the SAME transaction as the terminal parent."""
        terminals = tuple(sorted(TERMINAL_STATUSES))
        placeholders = ",".join(("?" for _ in terminals))
        conn.execute(
            f"UPDATE responses AS r SET status=CASE WHEN (SELECT status FROM sessions WHERE id=r.session_id)='legacy_unverified' THEN 'legacy_unverified' WHEN (SELECT status FROM sessions WHERE id=r.session_id) IN ('cancelled','interrupted') THEN 'cancelled' WHEN TRIM(COALESCE(text,''))<>'' THEN 'partial' ELSE 'failed' END, answer_kind=CASE WHEN (SELECT status FROM sessions WHERE id=r.session_id)='legacy_unverified' THEN 'unverified' WHEN TRIM(COALESCE(text,''))<>'' THEN 'visible' ELSE 'no_visible_answer' END, error_code=CASE (SELECT status FROM sessions WHERE id=r.session_id) WHEN 'interrupted' THEN 'process_interrupted' WHEN 'cancelled' THEN 'cancelled' ELSE 'member_outcome_unavailable' END WHERE r.status='running' AND r.session_id IN (SELECT id FROM sessions WHERE status IN ({placeholders})) AND (? IS NULL OR r.session_id=?)",
            terminals + (session_id, session_id),
        )

    def db_finalize_session(
        self,
        session_id: str,
        status: str,
        *,
        error_code: Optional[str] = None,
        run: Optional[RunOutcome] = None,
    ):
        """Compare-and-set: a terminal row cannot accidentally become completed."""
        if status not in TERMINAL_STATUSES - {"legacy_unverified"}:
            raise ValueError("invalid terminal state")
        conn = self.get_conn()
        try:
            row = conn.execute(
                "SELECT status, started_at, metric_status FROM sessions WHERE id=?",
                (session_id,),
            ).fetchone()
            if row is None:
                raise ValueError("unknown session")
            stranded = conn.execute(
                "SELECT 1 FROM responses WHERE session_id=? AND status='running' LIMIT 1",
                (session_id,),
            ).fetchone()
            if (
                stranded
                and row["status"] in {"queued", "running"}
                and (status in {"completed", "failed"})
            ):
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
            # The terminal state is written first and depends on nothing a model produced.
            # It used to follow the descriptive update, so a value SQLite could not bind
            # (a non-string intent, a token total past 64 bits) left the row running forever.
            finalized = conn.execute(
                (
                    "UPDATE sessions SET status=?, error_code=?, finished_at=?, elapsed_total=?, "
                    "metric_status=? WHERE id=? AND status IN ('queued','running')"
                ),
                (status, error_code, now, elapsed, metric_status, session_id),
            ).rowcount
            if run and finalized:
                try:
                    conn.execute(
                        "UPDATE sessions SET intent=?, route=?, total_tokens=? WHERE id=?",
                        (run.intent, json.dumps(run.route), run.total_tokens, session_id),
                    )
                except (sqlite3.Error, OverflowError, UnicodeError):
                    # The last checkpoint's values stand; the outcome above is what matters.
                    pass
            self._close_running_members(conn, session_id)
            conn.commit()
        finally:
            conn.close()

    def recover_interrupted_sessions(self):
        """Only the single-process startup invokes this; never on a poll or import."""
        conn = self.get_conn()
        try:
            now = time.time()
            conn.execute(
                (
                    "UPDATE sessions SET status='interrupted', error_code='process_interrupted', "
                    "finished_at=?, elapsed_total=NULL, metric_status=CASE WHEN "
                    "metric_status='pending' THEN 'unavailable' ELSE metric_status END WHERE status"
                    " IN ('queued','running')"
                ),
                (now,),
            )
            self._close_running_members(conn)
            conn.commit()
        finally:
            conn.close()

    def db_save_session(
        self,
        session_id: str,
        question: str,
        intent: str,
        route: list,
        elapsed_total: float,
        total_tokens: int,
    ):
        """Legacy fixture/import upsert; never certifies a run outcome.

        New production runs use db_begin_session/db_finalize_session instead.

        Deliberately NOT "INSERT OR REPLACE": REPLACE deletes the conflicting parent
        row first, which with foreign_keys=ON would orphan (and now, correctly,
        reject) the child responses already written under this session.
        """
        conn = self.get_conn()
        try:
            conn.execute(
                (
                    "INSERT INTO sessions (id, question, intent, route, created_at, elapsed_total, "
                    "total_tokens) VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET   "
                    "question=excluded.question, intent=excluded.intent, route=excluded.route,   "
                    "elapsed_total=excluded.elapsed_total, total_tokens=excluded.total_tokens"
                ),
                (
                    session_id,
                    question,
                    intent,
                    json.dumps(route),
                    time.time(),
                    elapsed_total,
                    total_tokens,
                ),
            )
            conn.commit()
        finally:
            conn.close()

    def db_save_response(
        self,
        session_id: str,
        member_id: str,
        member_name: str,
        round_num: int,
        text: str,
        elapsed: float,
        tokens: int,
        reasoning_tokens: int,
        tokens_estimated: int = 1,
    ):
        """Legacy fixture/import write; new runs must use db_save_member_outcome.

        Omitted outcome fields deliberately remain legacy_unverified/unverified.
        tokens_estimated defaults to 1 rather than claiming observed usage.
        """
        conn = self.get_conn()
        try:
            conn.execute(
                (
                    "INSERT INTO responses (session_id, member_id, member_name, round, text, "
                    "elapsed, tokens, reasoning_tokens, tokens_estimated) VALUES (?, ?, ?, ?, ?, ?,"
                    " ?, ?, ?)"
                ),
                (
                    session_id,
                    member_id,
                    member_name,
                    round_num,
                    text,
                    elapsed,
                    tokens,
                    reasoning_tokens,
                    tokens_estimated,
                ),
            )
            conn.commit()
        finally:
            conn.close()

    def db_get_session(self, session_id: str) -> Optional[dict]:
        conn = self.get_conn()
        try:
            session = conn.execute(
                "SELECT * FROM sessions WHERE id = ? AND trashed_at IS NULL",
                (session_id,),
            ).fetchone()
            if not session:
                return None
            responses = conn.execute(
                "SELECT * FROM responses WHERE session_id = ? ORDER BY round, id",
                (session_id,),
            ).fetchall()
            refusals = conn.execute(
                """SELECT phase, member_id, model, provider, code FROM preflight_refusals
                   WHERE session_id = ? ORDER BY id""",
                (session_id,),
            ).fetchall()
        finally:
            conn.close()
        provenance = read_snapshot(
            session["provenance_json"], session["provenance_sha256"]
        )
        sources = read_bound_sources(session["sources_json"], provenance)
        data = {
            "sources": sources["items"],
            "source_status": sources["status"],
            "provenance": provenance,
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
            "status": session["status"],
            "template_id": session["template_id"],
            "mode": session["mode"],
            "options": json.loads(session["options"]) if session["options"] else {},
            "started_at": session["started_at"],
            "finished_at": session["finished_at"],
            "error_code": session["error_code"],
            "outcome_version": session["outcome_version"],
            "metric_status": session["metric_status"],
            "notification_status": session["notification_status"],
            "eligible_candidate_ids": json.loads(session["eligible_candidate_ids"])
            if session["eligible_candidate_ids"] is not None
            else None,
            "ballot_version": session["ballot_version"],
            "responses": [
                {
                    **dict(r),
                    "citations": citation_report(
                        r["text"],
                        sources=sources["items"],
                        source_status=sources["status"],
                        provenance=provenance,
                        response_status=r["status"],
                    ),
                }
                for r in responses
            ],
            "usage": self.db_call_usage(session_id),
        }
        data["participation"] = session_participation(data, [
            {
                **dict(row),
                "message": PREFLIGHT_MESSAGES.get(row["code"], "Pre-inference verification failed"),
                "submitted_attempts": 0,
            }
            for row in refusals
        ])
        return data

    def db_source_record(self, session_id):
        """Read only frozen inputs; avoid reparsing the growing per-call ledger."""
        with closing(self.get_conn()) as conn:
            row = conn.execute(
                "SELECT sources_json,provenance_json,provenance_sha256,options FROM sessions WHERE id=? AND trashed_at IS NULL",
                (session_id,),
            ).fetchone()
        if row is None:
            return None
        provenance = read_snapshot(row["provenance_json"], row["provenance_sha256"])
        sources = read_bound_sources(row["sources_json"], provenance)
        return {
            "sources": sources["items"],
            "source_status": sources["status"],
            "provenance": provenance,
            "options": json.loads(row["options"]) if row["options"] else {},
        }

    def db_citation_report(self, session_id, text, response_status):
        record = self.db_source_record(session_id)
        return citation_report(
            text,
            sources=record["sources"] if record else [],
            source_status=record["source_status"] if record else "unavailable",
            provenance=record["provenance"] if record else {"status": "unavailable"},
            response_status=response_status,
        )

    def db_save_vote(
        self,
        session_id: str,
        voter_id: str,
        voted_for_id: str,
        reason: str = "",
        ranking: str = "",
    ):
        conn = self.get_conn()
        try:
            conn.execute(
                (
                    "INSERT INTO votes (session_id, voter_id, voted_for_id, reason, created_at, "
                    "ranking) VALUES (?, ?, ?, ?, ?, ?)"
                ),
                (session_id, voter_id, voted_for_id, reason, time.time(), ranking),
            )
            conn.commit()
        finally:
            conn.close()

    def db_store_eligibility(self, session_id: str):
        """Freeze completed visible R1 candidates once; never infer legacy success."""
        conn = self.get_conn()
        try:
            conn.execute("BEGIN IMMEDIATE")
            session = conn.execute(
                "SELECT status, outcome_version, ballot_version FROM sessions WHERE id=?",
                (session_id,),
            ).fetchone()
            if (
                not session
                or session["status"] != "running"
                or session["outcome_version"] != 1
            ):
                raise ValueError("eligibility requires an active verified run")
            if session["ballot_version"] == 0:
                rows = conn.execute(
                    (
                        "SELECT member_id, member_name, text, status, answer_kind FROM responses WHERE "
                        "session_id=? AND round=1 ORDER BY id"
                    ),
                    (session_id,),
                ).fetchall()
                names = {
                    r["member_id"]: r["member_name"]
                    for r in rows
                    if r["member_id"] in COUNCIL_BY_ID
                    and r["status"] == "completed"
                    and (r["answer_kind"] == "visible")
                    and r["text"].strip()
                }
                conn.execute(
                    "UPDATE sessions SET eligible_candidate_ids=?, ballot_names=?, ballot_version=1 WHERE id=?",
                    (json.dumps(sorted(names)), json.dumps(names), session_id),
                )
            conn.commit()
        finally:
            conn.close()

    def db_save_ballot(self, session_id: str, voter_id: str, payload: dict):
        """One canonical ballot per voter, replaced atomically under the frozen set.

        Peer ballots are run-owned and cannot arrive after terminalization. Human
        replacement is intentional local feedback, stored separately from peers.
        """
        conn = self.get_conn()
        try:
            conn.execute("BEGIN IMMEDIATE")
            session = conn.execute(
                "SELECT status, ballot_version, eligible_candidate_ids FROM sessions WHERE id=? AND trashed_at IS NULL",
                (session_id,),
            ).fetchone()
            if session is None:
                raise BallotError(404, "session not found")
            if session["ballot_version"] != 1:
                raise BallotError(409, "ballot eligibility unavailable or unverified")
            valid = json.loads(session["eligible_candidate_ids"])
            if voter_id != "human" and (
                session["status"] != "running" or voter_id not in valid
            ):
                raise BallotError(409, "peer voter is not active and eligible")
            try:
                ballot = normalize_ballot(payload, voter_id, valid)
            except ValueError as exc:
                raise BallotError(422, "invalid ballot fields") from exc
            if not ballot["ranking"]:
                raise BallotError(422, "no eligible answer ranked")
            conn.execute(
                (
                    "INSERT INTO votes "
                    "(session_id,voter_id,voted_for_id,reason,created_at,ranking,ballot_version) "
                    "VALUES (?,?,?,?,?,?,1) ON CONFLICT(session_id,voter_id) WHERE ballot_version=1"
                    " DO UPDATE SET voted_for_id=excluded.voted_for_id,reason=excluded.reason,creat"
                    "ed_at=excluded.created_at,ranking=excluded.ranking"
                ),
                (
                    session_id,
                    voter_id,
                    ballot["ranking"][0],
                    ballot["reason"],
                    time.time(),
                    json.dumps(ballot["ranking"]),
                ),
            )
            conn.commit()
        finally:
            conn.close()

    def db_vote_summary(self, session_id: str) -> Optional[dict]:
        """One consistent read snapshot and one scoring owner for all projections."""
        conn = self.get_conn()
        try:
            conn.execute("BEGIN")
            session = conn.execute(
                "SELECT eligible_candidate_ids,ballot_names,ballot_version,options FROM sessions WHERE id=? AND trashed_at IS NULL",
                (session_id,),
            ).fetchone()
            if session is None:
                return None
            rows = [
                dict(r)
                for r in conn.execute(
                    (
                        "SELECT voter_id,voted_for_id,reason,created_at,ranking,ballot_version FROM "
                        "votes WHERE session_id=? ORDER BY created_at,id"
                    ),
                    (session_id,),
                )
            ]
        finally:
            conn.close()
        verified = session["ballot_version"] == 1
        valid = json.loads(session["eligible_candidate_ids"]) if verified else []
        names = json.loads(session["ballot_names"]) if verified else {}
        options = json.loads(session["options"] or "{}") if verified else {}
        (ballots, human) = ({}, None)
        for row in rows:
            if row["ballot_version"] != 1 or not verified:
                continue
            voter = row["voter_id"]
            if voter != "human" and voter not in valid:
                continue
            try:
                ballot = normalize_ballot(
                    {"ranking": json.loads(row["ranking"]), "reason": row["reason"]},
                    voter,
                    valid,
                )
            except (ValueError, TypeError):
                continue
            if not ballot["ranking"]:
                continue
            row = {
                **row,
                "voted_for_id": ballot["ranking"][0],
                "ranking": json.dumps(ballot["ranking"]),
                "reason": ballot["reason"],
            }
            if voter == "human":
                human = row
            else:
                ballots[voter] = row
        agg = aggregate_rankings(
            {voter: json.loads(row["ranking"]) for (voter, row) in ballots.items()},
            valid,
        )
        return {
            "session_id": session_id,
            **agg,
            "tally": agg["plurality"],
            "names": names,
            "eligible_candidate_ids": valid,
            "ballot_version": session["ballot_version"],
            "ballot_status": "verified" if verified else "unverified",
            "unavailable_voter_ids": [
                v for v in valid if v != "arbiter" and v not in ballots
            ]
            if verified and (not options.get("skip_vote"))
            else [],
            "votes": list(ballots.values()) + ([human] if human else []),
            "human_vote": human,
            "legacy_votes": [row for row in rows if row["ballot_version"] != 1],
        }

    def db_save_consensus(self, session_id: str, before, after, fault_line: str):
        """Store the convergence measurement on the session row."""
        conn = self.get_conn()
        try:
            conn.execute(
                "UPDATE sessions SET agreement_before = ?, agreement_after = ?, fault_line = ? WHERE id = ?",
                (before, after, fault_line, session_id),
            )
            conn.commit()
        finally:
            conn.close()

    def db_get_votes(self, session_id: str) -> list:
        conn = self.get_conn()
        try:
            rows = conn.execute(
                (
                    "SELECT voter_id, voted_for_id, reason, created_at, ranking, ballot_version "
                    "FROM votes WHERE session_id = ? ORDER BY created_at, id"
                ),
                (session_id,),
            ).fetchall()
        finally:
            conn.close()
        return [dict(r) for r in rows]

    def db_call_usage(self, session_id: Optional[str]) -> dict:
        conn = self.get_conn()
        try:
            rows = conn.execute(
                "SELECT * FROM usage WHERE session_id=? ORDER BY id", (session_id,)
            ).fetchall()
        finally:
            conn.close()
        ledger = []
        for row in rows:
            request = read_request_snapshot(row["request_json"], row["request_sha256"])
            ledger.append(
                {
                    **{k: row[k] for k in row.keys() if k != "request_json"},
                    "request": request["snapshot"],
                    "request_status": request["status"],
                }
            )
        return {
            "calls": len(rows),
            "total_tokens": sum((row["total_tokens"] or 0 for row in rows)),
            "estimated_calls": sum(
                (row["usage_source"] == "estimated" for row in rows)
            ),
            "unknown_calls": sum((row["usage_source"] == "unknown" for row in rows)),
            "ledger": ledger,
        }

    def db_record_usage(self, model: str, tokens: int) -> None:
        """Append one LLM call to today's ledger."""
        conn = self.get_conn()
        try:
            conn.execute(
                "INSERT INTO usage (model, day, tokens, created_at) VALUES (?, ?, ?, ?)",
                (model, time.strftime("%Y-%m-%d"), int(tokens or 0), time.time()),
            )
            conn.commit()
        finally:
            conn.close()

    def db_quota_today(self) -> dict:
        """Per-model call/token totals for today."""
        conn = self.get_conn()
        today = time.strftime("%Y-%m-%d")
        try:
            rows = conn.execute(
                (
                    "SELECT model, COUNT(*) AS calls, COALESCE(SUM(tokens), 0) AS tokens, "
                    "SUM(usage_source='estimated') AS estimated_calls, SUM(usage_source='unknown') "
                    "AS unknown_calls, SUM(usage_source='legacy_unattributed') AS legacy_calls FROM"
                    " usage WHERE day = ? GROUP BY model ORDER BY calls DESC"
                ),
                (today,),
            ).fetchall()
        finally:
            conn.close()
        by_model = [dict(r) for r in rows]
        return {
            "day": today,
            "by_model": by_model,
            "total_calls": sum((r["calls"] for r in by_model)),
            "total_tokens": sum((r["tokens"] for r in by_model)),
            "estimated_calls": sum((r["estimated_calls"] for r in by_model)),
            "unknown_calls": sum((r["unknown_calls"] for r in by_model)),
            "legacy_calls": sum((r["legacy_calls"] for r in by_model)),
        }

    def db_list_sessions(self, limit: int = 50) -> list:
        conn = self.get_conn()
        try:
            rows = conn.execute(
                (
                    "SELECT id, question, intent, created_at, elapsed_total, total_tokens, status, "
                    "template_id, mode, metric_status, notification_status FROM sessions WHERE trashed_at IS NULL ORDER BY created_at DESC LIMIT "
                    "?"
                ),
                (limit,),
            ).fetchall()
        finally:
            conn.close()
        return [dict(r) for r in rows]

    def db_search_text(self, q, *, limit=25, offset=0):
        """FTS5 search over questions and answers. User text is data, never query syntax.

        Every token is quoted before it reaches MATCH, so `AND`, `*`, `NEAR(` or a stray `"`
        in a search box cannot write a query. Control characters are refused rather than
        handed on: FTS5 rejects a NUL as an unterminated string, which is a refusal of the
        input, not a fault of the index. A token FTS5 itself rejects (an error prefixed
        `fts5:`) has no matches: search is a read path and must not take the caller down.
        """
        if not isinstance(q, str):
            raise ValueError("search query must be text")
        query = q.strip()
        if not query:
            raise ValueError("search query must not be empty")
        if any(ord(char) < 0x20 for char in query):
            raise ValueError("search query contains control characters")
        if len(query) > SEARCH_QUERY_MAX_CHARS:
            raise ValueError("search query outside allowed bounds")
        if not 1 <= limit <= SEARCH_LIMIT_MAX or not 0 <= offset <= SEARCH_OFFSET_MAX:
            raise ValueError("search page outside allowed bounds")
        # d.rowid finishes the ordering: two rounds of the same member can tie on rank and on
        # every earlier key, and an unstable order lets offset pages skip or repeat rows.
        match = " ".join(
            '"' + token.replace('"', '""') + '"'
            for token in query.split()
        )
        conn = self.get_conn()
        try:
            rows = conn.execute(
"""SELECT d.session_id, d.kind, d.member_id, d.round_no,
          snippet(search_docs, 0, '[', ']', '…', 12) AS snippet,
          bm25(search_docs) AS rank
                   FROM search_docs d
                   JOIN sessions s ON s.id = d.session_id
                   WHERE search_docs MATCH ? AND s.trashed_at IS NULL
                   ORDER BY rank, d.session_id, d.kind, d.member_id, d.rowid
                   LIMIT ? OFFSET ?""",
                (match, limit, offset),
            ).fetchall()
        except sqlite3.OperationalError as error:
            # Only a token FTS5 rejects is "no results". A missing table, a locked database
            # or an unavailable MATCH context are faults, and a search that reported them
            # as an empty result would hide real breakage behind a confident zero.
            if str(error).lower().startswith("fts5:"):
                return []
            raise
        finally:
            conn.close()
        return [
            {
                "session_id": row[0],
                "kind": row[1],
                "member_id": row[2] or None,
                "round": row[3],
                "snippet": row[4],
                "rank": row[5],
            }
            for row in rows
        ]

    def db_search_sessions(
        self, *, q="", status=None, template_id=None, limit=25, offset=0
    ):
        """Literal search with stable ties and bounded result pages."""
        if not 1 <= limit <= 100 or not 0 <= offset <= 100000 or len(q) > 200:
            raise ValueError("history query outside allowed bounds")
        if status is not None and status not in TERMINAL_STATUSES | {
            "queued",
            "running",
        }:
            raise ValueError("invalid history status")
        where, values = ["s.trashed_at IS NULL"], []
        if q:
            pattern = (
                "%"
                + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                + "%"
            )
            where.append(
                "(s.question LIKE ? ESCAPE '\\' OR s.intent LIKE ? ESCAPE '\\' OR EXISTS "
                "(SELECT 1 FROM responses r WHERE r.session_id=s.id AND r.text LIKE ? ESCAPE '\\'))"
            )
            values.extend([pattern, pattern, pattern])
        if status is not None:
            where.append("s.status=?")
            values.append(status)
        if template_id is not None:
            where.append("s.template_id=?")
            values.append(template_id)
        suffix = " WHERE " + " AND ".join(where) if where else ""
        conn = self.get_conn()
        try:
            conn.execute("BEGIN")
            total = conn.execute(
                "SELECT COUNT(*) FROM sessions s" + suffix, values
            ).fetchone()[0]
            rows = conn.execute(
                "SELECT s.id,s.question,s.intent,s.created_at,s.elapsed_total,s.total_tokens,"
                "s.status,s.template_id,s.mode,s.metric_status,s.notification_status FROM sessions s"
                + suffix
                + " ORDER BY s.created_at DESC,s.id DESC LIMIT ? OFFSET ?",
                values + [limit, offset],
            ).fetchall()
        finally:
            conn.close()
        return {
            "items": [dict(row) for row in rows],
            "total": total,
            "limit": limit,
            "offset": offset,
            "has_more": offset + len(rows) < total and offset + limit <= 100000,
            "truncated": offset + len(rows) < total and offset + limit > 100000,
        }

    def db_stats(self) -> dict:
        """Aggregate stats for the metrics dashboard."""
        conn = self.get_conn()
        try:
            total_sessions = conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
            total_responses = conn.execute("SELECT COUNT(*) FROM responses").fetchone()[
                0
            ]
            by_member = conn.execute(
                (
                    "SELECT member_id, member_name, COUNT(*) as calls, SUM(CASE WHEN "
                    "COALESCE(tokens_estimated,1)=0 THEN tokens END) as tokens, "
                    "SUM(reasoning_tokens) as reasoning_tokens, AVG(elapsed) as avg_elapsed FROM "
                    "responses GROUP BY member_id ORDER BY calls DESC"
                )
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
                {
                    "id": r[0],
                    "name": r[1],
                    "calls": r[2],
                    "tokens": r[3] or 0,
                    "reasoning_tokens": r[4] or 0,
                    "avg_elapsed": round(r[5] or 0, 2),
                }
                for r in by_member
            ],
        }

    def db_save_member_outcome(
        self,
        session_id: str,
        round_num: int,
        outcome: MemberOutcome,
        response_id: Optional[int] = None,
    ) -> Optional[int]:
        """One canonical response row; checkpoints update it, never duplicate text."""
        conn = self.get_conn()
        try:
            values = (
                outcome.text,
                outcome.elapsed,
                outcome.tokens,
                outcome.reasoning_tokens,
                int(outcome.tokens_estimated),
                outcome.status,
                outcome.answer_kind,
                outcome.finish_reason,
                outcome.error_code,
            )
            if response_id is None:
                cursor = conn.execute(
                    (
                        "INSERT INTO responses (text,elapsed,tokens,reasoning_tokens,tokens_estimated,s"
                        "tatus,answer_kind,finish_reason,error_code,session_id,member_id,member_name,ro"
                        "und) SELECT ?,?,?,?,?,?,?,?,?,?,?,?,? WHERE EXISTS (SELECT 1 FROM sessions "
                        "WHERE id=? AND status='running')"
                    ),
                    values
                    + (
                        session_id,
                        outcome.member_id,
                        outcome.member_name,
                        round_num,
                        session_id,
                    ),
                )
                response_id = cursor.lastrowid if cursor.rowcount == 1 else None
            else:
                conn.execute(
                    (
                        "UPDATE responses SET text=?,elapsed=?,tokens=?,reasoning_tokens=?,tokens_estim"
                        "ated=?,status=?,answer_kind=?,finish_reason=?,error_code=? WHERE id=? AND "
                        "session_id=? AND EXISTS (SELECT 1 FROM sessions WHERE "
                        "sessions.id=responses.session_id AND sessions.status='running')"
                    ),
                    values + (response_id, session_id),
                )
            conn.commit()
            return response_id
        finally:
            conn.close()

    def db_checkpoint_run(self, run: RunOutcome):
        conn = self.get_conn()
        try:
            conn.execute(
                (
                    "UPDATE sessions SET intent=?, route=?, total_tokens=?, metric_status=? WHERE "
                    "id=? AND status='running'"
                ),
                (
                    run.intent,
                    json.dumps(run.route),
                    run.total_tokens,
                    run.metric_status,
                    run.session_id,
                ),
            )
            conn.commit()
        finally:
            conn.close()

    def record_preflight_refusal(self, session_id, phase, member_id, model, provider, code):
        """Preserve a refusal separately from the submitted request ledger."""
        with closing(self.get_conn()) as conn, conn:
            conn.execute(
                """INSERT INTO preflight_refusals (session_id, phase, member_id, model, provider, code)
                   SELECT ?, ?, ?, ?, ?, ?
                   WHERE EXISTS (SELECT 1 FROM sessions WHERE id = ? AND status = 'running')""",
                (session_id, phase, member_id, model, provider, code, session_id),
            )

    def record_call(self, *, session_id, phase, member_id, model, provider, entry):
        values = dict(
            model=model,
            day=time.strftime("%Y-%m-%d"),
            tokens=entry["total_tokens"] or 0,
            created_at=time.time(),
            session_id=session_id,
            phase=phase,
            member_id=member_id,
            provider=provider,
            **entry,
        )
        conn = self.get_conn()
        try:
            columns = ",".join(values)
            placeholders = ",".join("?" for _ in values)
            conn.execute(
                f"INSERT INTO usage ({columns}) VALUES ({placeholders})",
                tuple(values.values()),
            )
            conn.commit()
        finally:
            conn.close()

    @staticmethod
    def _retention_record(conn, sid):
        session = conn.execute("SELECT * FROM sessions WHERE id=?", (sid,)).fetchone()
        if session is None:
            raise RetentionError(404, "session not found")
        related = {
            table: [
                dict(row)
                for row in conn.execute(
                    f"SELECT * FROM {table} WHERE session_id=? ORDER BY id", (sid,)
                )
            ]
            for table in ("responses", "votes", "usage", "preflight_refusals")
        }
        related["worksheets"] = [dict(row) for row in conn.execute(
            "SELECT * FROM worksheets WHERE session_id=?", (sid,)
        )]
        return dict(session), related

    def db_retention_preview(self, key, sid, action):
        with closing(self.get_conn()) as conn:
            conn.execute("BEGIN")
            session, related = self._retention_record(conn, sid)
            return preview(key, sid, action, session, related)

    def db_apply_retention(self, key, sid, action, preview_token, confirmation):
        with closing(self.get_conn()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            session, related = self._retention_record(conn, sid)
            trashed_at = validate_preview(
                key, sid, action, preview_token, confirmation, session, related
            )
            conn.execute(
                "UPDATE sessions SET trashed_at=?,retention_version=retention_version+1 WHERE id=?",
                (trashed_at, sid),
            )
        return {"id": sid, "visibility": "trash" if action == "trash" else "history"}

    def db_retention_records(self, *, trashed, older_than_days, limit, offset):
        """Age is a preview filter, never an automatic deletion threshold."""
        clauses = ["trashed_at IS NOT NULL" if trashed else "trashed_at IS NULL"]
        values = []
        if not trashed:
            clauses.append(
                "status IN (" + ",".join("?" for _ in TERMINAL_STATUSES) + ")"
            )
            values.extend(sorted(TERMINAL_STATUSES))
        if older_than_days:
            clauses.append("created_at<=?")
            values.append(time.time() - older_than_days * 86400)
        where = " WHERE " + " AND ".join(clauses)
        with closing(self.get_conn()) as conn:
            conn.execute("BEGIN")
            total = conn.execute(
                "SELECT COUNT(*) FROM sessions" + where, values
            ).fetchone()[0]
            rows = conn.execute(
                "SELECT id,question,status,created_at,trashed_at FROM sessions"
                + where
                + " ORDER BY created_at DESC,id DESC LIMIT ? OFFSET ?",
                values + [limit, offset],
            ).fetchall()
        return {
            "items": [dict(row) for row in rows],
            "total": total,
            "limit": limit,
            "offset": offset,
            "has_more": offset + limit < total and offset + limit <= 100000,
        }


    @staticmethod
    def _worksheet_session(conn, session_id):
        from agora.worksheet import WorksheetError
        session = conn.execute(
            "SELECT id,question,status,sources_json,provenance_json,provenance_sha256 "
            "FROM sessions WHERE id=? AND trashed_at IS NULL", (session_id,)
        ).fetchone()
        if session is None:
            raise WorksheetError(404, "session not found")
        provenance = read_snapshot(session["provenance_json"], session["provenance_sha256"])
        sources = read_bound_sources(session["sources_json"], provenance)
        return session, sources

    @staticmethod
    def _worksheet_projection(session, sources, record):
        from agora.worksheet import WorksheetUpdate, project_rows, read_document
        body = read_document(record["document_json"]) if record else WorksheetUpdate(version=0)
        return {
            "session_id": session["id"], "question": session["question"],
            "session_status": session["status"],
            "editable": session["status"] in TERMINAL_STATUSES | {"legacy_unverified"},
            "version": record["version"] if record else 0,
            "updated_at": record["updated_at"] if record else None,
            "decision": body.decision,
            "rows": project_rows(body.rows, sources["items"], sources["status"]),
            "sources": sources["items"], "source_status": sources["status"],
        }

    def db_get_worksheet(self, session_id):
        """Read the worksheet and its source/session state in one snapshot."""
        with closing(self.get_conn()) as conn:
            conn.execute("BEGIN")
            session, sources = self._worksheet_session(conn, session_id)
            record = conn.execute("SELECT * FROM worksheets WHERE session_id=?", (session_id,)).fetchone()
            return self._worksheet_projection(session, sources, record)

    def db_save_worksheet(self, session_id, body):
        """Compare-and-swap reader notes and validate sources inside the write lock."""
        from agora.worksheet import MAX_WORKSHEET_BYTES, WorksheetError, WorksheetUpdate, project_rows
        # This Store entry point enforces the same strict schema as HTTP callers.
        body = WorksheetUpdate.model_validate(body.model_dump() if isinstance(body, WorksheetUpdate) else body)
        raw = body.model_dump_json()
        if len(raw.encode("utf-8")) > MAX_WORKSHEET_BYTES:
            raise WorksheetError(413, "worksheet exceeds 64 KiB")
        with closing(self.get_conn()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            session, sources = self._worksheet_session(conn, session_id)
            if session["status"] not in TERMINAL_STATUSES | {"legacy_unverified"}:
                raise WorksheetError(409, "wait for the session to finish before saving a worksheet")
            record = conn.execute("SELECT * FROM worksheets WHERE session_id=?", (session_id,)).fetchone()
            current = record["version"] if record else 0
            if body.version != current:
                raise WorksheetError(409, "worksheet changed in another tab; reopen before saving")
            project_rows(body.rows, sources["items"], sources["status"], validate=True)
            conn.execute(
                "INSERT INTO worksheets(session_id,document_json,version,updated_at) VALUES(?,?,?,?) "
                "ON CONFLICT(session_id) DO UPDATE SET document_json=excluded.document_json,"
                "version=excluded.version,updated_at=excluded.updated_at",
                (session_id, raw, current + 1, time.time()),
            )
            record = conn.execute("SELECT * FROM worksheets WHERE session_id=?", (session_id,)).fetchone()
            return self._worksheet_projection(session, sources, record)
