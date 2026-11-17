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


# --- regressions for the four drifts found in adversarial review -------------------------
# The first version only watched INSERTs, so the index could quietly disagree with the tables
# it claims to describe. Each case below failed before the triggers covered it.


def _docs(store, where="1=1", params=()):
    conn = store.get_conn()
    try:
        return conn.execute(f"SELECT doc_id FROM search_docs WHERE {where}", params).fetchall()
    finally:
        conn.close()


def test_intent_written_after_insert_is_searchable(tmp_path):
    """db_checkpoint_run updates sessions.intent on a row that already exists."""
    store = _store(tmp_path)
    _seed(store, "sess-intent", "Vague opening question", "an answer")
    conn = store.get_conn()
    try:
        conn.execute("BEGIN")
        conn.execute("UPDATE sessions SET intent=? WHERE id=?",
                     ("classify this as a compliance deadline question", "sess-intent"))
        conn.commit()
    finally:
        conn.close()
    assert any(r["kind"] == "question" for r in store.db_search_text("compliance"))


def test_blanking_answer_text_removes_it_from_the_index(tmp_path):
    store = _store(tmp_path)
    _seed(store, "sess-blank", "Question", "the ephemeral wording")
    assert store.db_search_text("ephemeral")
    conn = store.get_conn()
    try:
        conn.execute("BEGIN")
        conn.execute("UPDATE responses SET text='' WHERE session_id=?", ("sess-blank",))
        conn.commit()
    finally:
        conn.close()
    assert store.db_search_text("ephemeral") == [], "stale document survived a blanked answer"


def test_deleting_a_response_removes_its_document(tmp_path):
    store = _store(tmp_path)
    _seed(store, "sess-del", "Question", "the retractable wording")
    assert store.db_search_text("retractable")
    conn = store.get_conn()
    try:
        conn.execute("BEGIN")
        conn.execute("DELETE FROM responses WHERE session_id=?", ("sess-del",))
        conn.commit()
    finally:
        conn.close()
    assert store.db_search_text("retractable") == []


def test_deleting_a_session_removes_every_document(tmp_path):
    store = _store(tmp_path)
    _seed(store, "sess-gone", "vanishing question", "vanishing answer")
    assert store.db_search_text("vanishing")
    conn = store.get_conn()
    try:
        conn.execute("BEGIN")
        conn.execute("DELETE FROM responses WHERE session_id=?", ("sess-gone",))
        conn.execute("DELETE FROM sessions WHERE id=?", ("sess-gone",))
        conn.commit()
    finally:
        conn.close()
    assert store.db_search_text("vanishing") == []


def test_a_partially_populated_index_is_repaired_not_trusted(tmp_path):
    """A crash mid-backfill, a restore, or an older index leaves rows but loses documents."""
    store = _store(tmp_path)
    _seed(store, "sess-repair", "repairable question", "repairable answer")
    conn = store.get_conn()
    try:
        conn.execute("BEGIN")
        conn.execute("DELETE FROM search_docs WHERE kind='answer'")   # partial index
        conn.execute("DELETE FROM search_docs_meta")                  # older database
        conn.commit()
    finally:
        conn.close()
    assert store.db_search_text("repairable answer") == []
    store.db_init()  # startup repair
    kinds = {r["kind"] for r in store.db_search_text("repairable")}
    assert kinds == {"question", "answer"}, kinds


def test_repeated_startup_does_not_duplicate_documents(tmp_path):
    store = _store(tmp_path)
    _seed(store, "sess-twice", "counting question", "counting answer")
    before = len(_docs(store))
    store.db_init()
    store.db_init()
    assert len(_docs(store)) == before


def test_pagination_is_total_when_rounds_tie(tmp_path):
    """Two rounds of the same member tie on rank and on every coarse key. Order must still
    be total, or a paging client silently loses or repeats rows."""
    store = _store(tmp_path)
    store.db_begin_session("sess-tie", "tied question")
    for round_num in (1, 2, 3, 4):
        store.db_save_response("sess-tie", "herald", "The Herald", round_num,
                              "identical tied text", 1.0, 10, round_num)
    store.db_finalize_session("sess-tie", "completed")

    seen, limit = [], 1
    for offset in range(6):
        page = store.db_search_text("identical", limit=limit, offset=offset)
        if not page:
            break
        seen.extend(page)
    keys = [(r["session_id"], r["kind"], r["member_id"], r["round"]) for r in seen]
    assert len(keys) == len(set(keys)), "paging returned the same row twice"


def test_a_missing_index_is_a_fault_not_an_empty_result(tmp_path):
    """A dropped table must raise, not look like 'nothing matched'."""
    store = _store(tmp_path)
    _seed(store, "sess-gone-index", "Question", "unremarkable answer")
    conn = store.get_conn()
    try:
        conn.execute("BEGIN")
        conn.execute("DROP TABLE search_docs")
        conn.commit()
    finally:
        conn.close()
    with pytest.raises(sqlite3.OperationalError):
        store.db_search_text("unremarkable")


class _FailingConnection:
    """Raises a chosen OperationalError from the search statement, then closes cleanly."""

    def __init__(self, error):
        self.error = error

    def execute(self, *args, **kwargs):
        raise self.error

    def close(self):
        pass


def _fail_search(monkeypatch, store, error):
    monkeypatch.setattr(store, "get_conn", lambda: _FailingConnection(error))


def test_an_unavailable_match_context_is_a_fault_not_an_empty_result(tmp_path, monkeypatch):
    """`unable to use function MATCH in the requested context` is breakage, not zero hits.

    Defensive only: the public path quotes every token, so a caller cannot produce this.
    The previous handler matched the word "match" anywhere in the message, so if it ever
    did surface it was reported as a confident empty result.
    """
    store = _store(tmp_path)
    _fail_search(monkeypatch, store, sqlite3.OperationalError(
        "unable to use function MATCH in the requested context"))
    with pytest.raises(sqlite3.OperationalError, match="unable to use function MATCH"):
        store.db_search_text("anything")


def test_an_fts5_query_shape_error_is_an_empty_result(tmp_path, monkeypatch):
    """Defensive only: quoting makes a real `fts5:` error unreachable from the public path.

    If one does surface, it is a query FTS5 itself rejected, which has no matches, and
    search is a read path.
    """
    store = _store(tmp_path)
    _fail_search(monkeypatch, store, sqlite3.OperationalError(
        'fts5: syntax error near "unterminated"'))
    assert store.db_search_text("unterminated") == []


def test_control_characters_are_refused_before_fts5_sees_them(tmp_path):
    """A NUL used to escape as `OperationalError: unterminated string` and a 500.

    It is a refusal of the input, not a fault of the index, so it must raise a ValueError
    the route can map to 400 — and it must not be absorbed by the `fts5:` empty-result path.
    """
    store = _store(tmp_path)
    _seed(store, "sess-ctl", "Question", "the answer")
    for query in ("a\x00b", "\x01", "a\x1fb", "tab\tseparated"):
        with pytest.raises(ValueError, match="control characters"):
            store.db_search_text(query)


def test_control_character_query_is_a_400_not_a_500():
    """The store's refusal reaches the client as a bad request with a clear message."""
    from tests.conftest import authorized_client, runtime

    with authorized_client(runtime.app) as client:
        response = client.get("/api/search", params={"q": "a\x00b"})

    assert response.status_code == 400, response.text
    assert "control characters" in response.json()["error"]


def test_an_updated_answer_replaces_its_document(tmp_path):
    """The canonical path checkpoints a running answer and then completes it.

    Two separate triggers on one event (clear + set) made this depend on an firing order
    SQLite does not define: the set could land before the clear and the finished answer would
    be deleted from the index. Order is now guaranteed by being inside one trigger body.
    """
    from agora.outcomes import MemberOutcome

    store = _store(tmp_path)
    store.db_begin_session("sess-upd", "Question")
    store.db_save_member_outcome("sess-upd", 1, MemberOutcome(
        member_id="herald", member_name="The Herald", status="running",
        text="draftcanary partial", elapsed=0.5, tokens=5, tokens_estimated=False))
    store.db_save_member_outcome("sess-upd", 1, MemberOutcome(
        member_id="herald", member_name="The Herald", status="completed",
        text="finalcanary answer", elapsed=1.0, tokens=12, tokens_estimated=False))

    assert store.db_search_text("draftcanary") == [], "superseded draft is still searchable"
    found = store.db_search_text("finalcanary")
    assert len(found) == 1 and found[0]["round"] == 1


def test_one_document_per_answer_even_if_the_table_holds_two_rows(tmp_path):
    """The legacy write path can insert rather than update; the index must still hold one text."""
    store = _store(tmp_path)
    store.db_begin_session("sess-dup", "Question")
    store.db_save_response("sess-dup", "herald", "The Herald", 1, "firstcanary text", 1.0, 10, 0)
    store.db_save_response("sess-dup", "herald", "The Herald", 1, "secondcanary text", 1.2, 12, 0)

    assert store.db_search_text("firstcanary") == [], "stale duplicate document survived"
    assert len(store.db_search_text("secondcanary")) == 1


def test_a_rebuild_does_not_resurrect_superseded_duplicate_rows(tmp_path):
    """The repair must not reintroduce drift: two rows for one answer means the newest wins."""
    store = _store(tmp_path)
    store.db_begin_session("sess-dup2", "Question")
    store.db_save_response("sess-dup2", "herald", "The Herald", 1, "olderdraft text", 1.0, 10, 0)
    store.db_save_response("sess-dup2", "herald", "The Herald", 1, "newestfinal text", 1.0, 10, 0)

    conn = store.get_conn()
    try:
        conn.execute("BEGIN")
        conn.execute("DELETE FROM search_docs_meta")   # force the migration/repair path
        conn.commit()
    finally:
        conn.close()
    store.db_init()

    assert store.db_search_text("olderdraft") == [], "rebuild restored a superseded answer"
    assert len(store.db_search_text("newestfinal")) == 1
    conn = store.get_conn()
    try:
        dupes = conn.execute(
            "SELECT doc_id, COUNT(*) c FROM search_docs GROUP BY doc_id HAVING c > 1"
        ).fetchall()
    finally:
        conn.close()
    assert dupes == [], f"duplicate document ids after rebuild: {dupes}"


def test_a_real_update_is_indexed_not_just_an_insert(tmp_path):
    """db_save_member_outcome inserts a second row, so it never exercised the UPDATE trigger.

    This drives an actual UPDATE of the newest row, which is the only path that fires it.
    """
    store = _store(tmp_path)
    store.db_begin_session("sess-upd2", "Question")
    store.db_save_response("sess-upd2", "herald", "The Herald", 1, "beforecanary text", 1.0, 10, 0)
    conn = store.get_conn()
    try:
        conn.execute("BEGIN")
        conn.execute("UPDATE responses SET text='aftercanary text' WHERE session_id='sess-upd2'")
        conn.commit()
    finally:
        conn.close()

    assert store.db_search_text("beforecanary") == [], "UPDATE did not clear the old document"
    found = store.db_search_text("aftercanary")
    assert len(found) == 1 and found[0]["round"] == 1


def test_updating_an_older_duplicate_cannot_displace_the_newest(tmp_path):
    """The index and the rebuild must agree: newest row wins regardless of which row changed."""
    store = _store(tmp_path)
    store.db_begin_session("sess-dup3", "Question")
    store.db_save_response("sess-dup3", "scholar", "The Scholar", 1, "oldcanary text", 1.0, 10, 0)
    store.db_save_response("sess-dup3", "scholar", "The Scholar", 1, "newcanary text", 1.0, 10, 0)

    conn = store.get_conn()
    try:
        ids = [r[0] for r in conn.execute(
            "SELECT id FROM responses WHERE session_id='sess-dup3' ORDER BY id")]
        conn.execute("BEGIN")
        conn.execute("UPDATE responses SET text='staleolder text' WHERE id=?", (min(ids),))
        conn.commit()
    finally:
        conn.close()

    # The older row was updated, but the newest row's text is what belongs in the index.
    assert store.db_search_text("newcanary"), "newest answer disappeared after an older update"
    assert store.db_search_text("staleolder") == [], "an older duplicate became searchable"
    assert store.db_search_text("oldcanary") == []


def test_deleting_an_older_duplicate_keeps_the_newest_indexed(tmp_path):
    """A delete of a superseded row must not remove the answer that still exists."""
    store = _store(tmp_path)
    store.db_begin_session("sess-dup4", "Question")
    store.db_save_response("sess-dup4", "seer", "The Seer", 1, "survivorcanary text", 1.0, 10, 0)
    store.db_save_response("sess-dup4", "seer", "The Seer", 1, "newestcanary text", 1.0, 10, 0)

    conn = store.get_conn()
    try:
        ids = [r[0] for r in conn.execute(
            "SELECT id FROM responses WHERE session_id='sess-dup4' ORDER BY id")]
        conn.execute("BEGIN")
        conn.execute("DELETE FROM responses WHERE id=?", (min(ids),))
        conn.commit()
    finally:
        conn.close()

    assert store.db_search_text("newestcanary"), "deleting an older duplicate removed the answer"
    assert store.db_search_text("survivorcanary") == []


def test_a_changed_trigger_definition_forces_a_rebuild(tmp_path):
    """A new trigger body with an unchanged version would never reach existing databases."""
    import sqlite3 as _sqlite3
    from agora.storage import SEARCH_INDEX_VERSION

    store = _store(tmp_path)
    _seed(store, "sess-ver", "Question", "versioncanary answer")
    conn = store.get_conn()
    try:
        # Simulate an older install: previous version marker plus the previous trigger body.
        conn.execute("BEGIN")
        conn.execute("UPDATE search_docs_meta SET version=?", (SEARCH_INDEX_VERSION - 1,))
        conn.execute("DROP TRIGGER search_docs_response_ad")
        conn.execute(
            """CREATE TRIGGER search_docs_response_ad AFTER DELETE ON responses
               BEGIN
                   DELETE FROM search_docs
                   WHERE doc_id = 'r:' || OLD.session_id || ':' || OLD.member_id
                                 || ':' || OLD.round;
               END"""
        )
        conn.commit()
    finally:
        conn.close()

    store.db_init()   # startup must notice the stale version and replace the trigger

    conn = store.get_conn()
    try:
        body = conn.execute(
            "SELECT sql FROM sqlite_master WHERE name='search_docs_response_ad'"
        ).fetchone()[0]
        version = conn.execute("SELECT version FROM search_docs_meta").fetchone()[0]
    finally:
        conn.close()
    assert version == SEARCH_INDEX_VERSION
    assert "MAX(y.id)" in body, "the updated trigger never replaced the old one"
