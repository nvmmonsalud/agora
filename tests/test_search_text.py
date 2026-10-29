"""Full-text search over what a person actually wants to find: the question and the answers.

Scope for v1 is deliberately narrow — `sessions.question`, `sessions.intent` and
`responses.text`. Sources are JSON on the session row (there is no sources table), so indexing
them is a separate decision, not a silent omission.

Two rules this file exists to enforce:

- a user typing FTS5 syntax must never be able to write a query — `AND`, `*`, `"` and friends
  are data, not operators;
- the index is a cache of the tables and must never drift from them. A session written after
  the index exists has to be findable immediately, without a rebuild.
"""

import sqlite3
import time

import pytest

from agora.storage import Store


def _store(tmp_path):
    store = Store(tmp_path / "search.db")
    store.db_init()
    return store


def _seed(store, session_id, question, answer, *, status="completed"):
    store.db_begin_session(session_id, question)
    store.db_save_response(session_id, "herald", "The Herald", 1, answer, 1.0, 10, 0)
    store.db_finalize_session(session_id, status)
    return session_id


def test_empty_query_is_refused(tmp_path):
    store = _store(tmp_path)
    for blank in ("", "   ", "\n"):
        with pytest.raises(ValueError):
            store.db_search_text(blank)


def test_query_length_is_bounded(tmp_path):
    store = _store(tmp_path)
    with pytest.raises(ValueError):
        store.db_search_text("x" * 201)


def test_finds_an_answer_by_its_text(tmp_path):
    store = _store(tmp_path)
    _seed(store, "sess-a", "Was the filing late?", "The notice was submitted on 2026-10-16.")
    results = store.db_search_text("submitted")
    assert len(results) == 1
    hit = results[0]
    assert hit["session_id"] == "sess-a"
    assert hit["kind"] == "answer"
    assert hit["member_id"] == "herald"
    assert "submitted" in hit["snippet"].lower()


def test_finds_a_question_by_its_text(tmp_path):
    store = _store(tmp_path)
    _seed(store, "sess-b", "Does the Kestrel-7 window close early?", "No.")
    results = store.db_search_text("Kestrel-7")
    assert any(r["kind"] == "question" and r["session_id"] == "sess-b" for r in results)


def test_fts_operators_in_user_input_are_data_not_syntax(tmp_path):
    """A query full of FTS5 syntax must not raise, and must never change the query's meaning."""
    store = _store(tmp_path)
    _seed(store, "sess-c", 'What does "AND" * mean in NEAR(a b)?', "It quotes the operator.")
    for hostile in ('"', "AND", "*", "NEAR(", "^", "-", "a OR b", '""', "()", ":'"):
        assert isinstance(store.db_search_text(hostile), list)


def test_a_bare_operator_does_not_match_everything(tmp_path):
    """`NOT` and `OR` alone must not be interpreted as match-all/negation operators."""
    store = _store(tmp_path)
    _seed(store, "sess-e", "unrelated question", "unrelated answer")
    for operator in ("NOT", "OR", "AND"):
        results = store.db_search_text(operator)
        assert all(operator.lower() in (r["snippet"] or "").lower() for r in results), operator


def test_new_sessions_are_searchable_without_a_rebuild(tmp_path):
    store = _store(tmp_path)
    _seed(store, "sess-first", "One", "alpha bravo")
    assert store.db_search_text("bravo")
    _seed(store, "sess-later", "Two", "charlie delta")
    assert any(r["session_id"] == "sess-later" for r in store.db_search_text("delta"))


def test_trashed_sessions_are_not_returned(tmp_path):
    store = _store(tmp_path)
    _seed(store, "sess-trash", "Question", "the unmistakable phrase")
    conn = store.get_conn()
    try:
        conn.execute("BEGIN")
        conn.execute("UPDATE sessions SET trashed_at=? WHERE id=?", (time.time(), "sess-trash"))
        conn.commit()
    finally:
        conn.close()
    assert store.db_search_text("unmistakable") == []


def test_pagination_is_stable_and_does_not_repeat(tmp_path):
    store = _store(tmp_path)
    for index in range(5):
        _seed(store, f"sess-{index}", "Shared term question", f"shared payload number {index}")
    page1 = store.db_search_text("shared", limit=2, offset=0)
    page2 = store.db_search_text("shared", limit=2, offset=2)
    assert len(page1) == 2 and len(page2) == 2
    keys = {(r["session_id"], r["kind"], r.get("member_id")) for r in page1 + page2}
    assert len(keys) == 4, "pages must not overlap"


def test_bounds_are_enforced(tmp_path):
    store = _store(tmp_path)
    _seed(store, "sess-d", "Anything", "nothing notable")
    with pytest.raises(ValueError):
        store.db_search_text("notable", limit=0)
    with pytest.raises(ValueError):
        store.db_search_text("notable", limit=51)
    with pytest.raises(ValueError):
        store.db_search_text("notable", offset=-1)
