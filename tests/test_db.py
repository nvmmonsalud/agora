"""Persistence-layer contracts: pragmas, FK enforcement, upsert semantics.

These pin the fixes for two defects found in review:
  M1  pragmas were set once in db_init() and lost on every other connection
  M2  the FOREIGN KEY clauses in the schema were decorative (foreign_keys=OFF)
"""
import inspect
import sqlite3

import pytest


def test_pragmas_are_applied_on_every_connection(fake_client):
    """M1: journal_mode/busy_timeout/synchronous/foreign_keys are per-connection."""
    from tests.conftest import runtime as app

    conn = app.store.get_conn()
    try:
        assert conn.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
        assert conn.execute("PRAGMA busy_timeout").fetchone()[0] == 5000
        assert conn.execute("PRAGMA synchronous").fetchone()[0] == 1  # NORMAL
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    finally:
        conn.close()


def test_only_one_raw_connect_exists_in_the_module(fake_client):
    """Every helper must go through get_conn() or silently lose the pragmas.

    Counted via the AST, not string matching — the phrase also appears in
    get_conn()'s docstring, which a naive ``src.count()`` would count.
    """
    import ast
    import inspect

    from tests.conftest import runtime as app

    tree = ast.parse(inspect.getsource(type(app.store)))
    raw_connects = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "connect"
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "sqlite3"
    ]
    assert len(raw_connects) == 1, (
        f"{len(raw_connects)} raw sqlite3.connect() call sites; "
        "expected exactly 1, inside get_conn()"
    )


def test_foreign_keys_reject_orphan_child_rows(fake_client):
    """M2: writing a child row for a session that does not exist must fail."""
    from tests.conftest import runtime as app

    with pytest.raises(sqlite3.IntegrityError):
        app.store.db_save_response("ghost-session", "sage", "The Sage", 1, "x", 1.0, 1, 0)

    with pytest.raises(sqlite3.IntegrityError):
        app.store.db_save_vote("ghost-session", "sage", "sage", "x")


def test_db_begin_session_stops_orphans_before_they_happen(fake_client):
    """The session row exists from the instant the stream opens, so the
    legitimate write order (begin -> responses -> votes) is FK-clean."""
    from tests.conftest import runtime as app

    app.store.db_begin_session("s1", "q")
    app.store.db_save_response("s1", "sage", "The Sage", 1, "hello", 1.0, 3, 0)
    app.store.db_save_vote("s1", "sage", "sage", "self")

    data = app.store.db_get_session("s1")
    assert len(data["responses"]) == 1
    assert app.store.db_get_votes("s1")[0]["voted_for_id"] == "sage"


def test_begin_session_is_idempotent(fake_client):
    from tests.conftest import runtime as app

    app.store.db_begin_session("s2", "first")
    app.store.db_begin_session("s2", "second")  # must not raise or overwrite
    assert app.store.db_get_session("s2")["question"] == "first"


def test_finish_session_upserts_and_preserves_created_at(fake_client):
    """db_save_session must UPDATE, not REPLACE (REPLACE deletes the parent row
    and would trip the FK on the responses already written under it)."""
    from tests.conftest import runtime as app

    app.store.db_begin_session("s3", "q")
    started = app.store.db_get_session("s3")["created_at"]

    app.store.db_save_response("s3", "sage", "The Sage", 1, "hi", 1.0, 3, 0)
    app.store.db_save_session("s3", "q", "intent-x", ["sage", "arbiter"], 2.5, 3)

    data = app.store.db_get_session("s3")
    assert data["created_at"] == started, "start time must not be rewritten"
    assert data["intent"] == "intent-x"
    assert data["route"] == ["sage", "arbiter"]
    assert data["total_tokens"] == 3
    assert len(data["responses"]) == 1, "the child row must survive the upsert"


def test_stats_and_listing_reflect_written_rows(fake_client):
    from tests.conftest import runtime as app

    app.store.db_begin_session("s4", "q")
    app.store.db_save_response("s4", "sage", "The Sage", 1, "hi", 2.0, 10, 4)
    app.store.db_save_session("s4", "q", "intent", ["sage"], 2.0, 10)

    stats = app.store.db_stats()
    assert stats["total_sessions"] == 1
    assert stats["total_responses"] == 1
    assert stats["by_member"][0]["calls"] == 1
    assert app.store.db_list_sessions()[0]["id"] == "s4"
