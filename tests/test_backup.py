"""Backup and restore: the archive must be verifiable, and every refusal must be loud.

`agora.db` is one file with no server, so durability is a file operation. These tests exist
because a backup that silently produces a half-copied or unverifiable archive is worse than no
backup at all: it looks like safety.

Written before the implementation, against the frozen contract in
`docs/milestones/2026-10-29-backup-restore.md`.
"""

import hashlib
import json
import os
import pathlib
import sqlite3
from pathlib import Path

import pytest

from agora.backup import (
    BACKUP_VERSION,
    BackupError,
    create_backup,
    restore_backup,
    verify_backup,
)
from agora.storage import Store


def _database(tmp_path):
    db = tmp_path / "source.db"
    store = Store(db)
    store.db_init()
    for index in range(3):
        store.db_begin_session(f"sess-{index}", f"question {index}")
        store.db_save_response(f"sess-{index}", "herald", "The Herald", 1,
                              f"answer number {index}", 1.0, 10, 0)
        store.db_finalize_session(f"sess-{index}", "completed")
    return db, store


def _counts(db_path):
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        return (
            conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0],
            conn.execute("SELECT COUNT(*) FROM responses").fetchone()[0],
        )
    finally:
        conn.close()


def test_backup_then_restore_returns_the_same_data(tmp_path):
    db, _ = _database(tmp_path)
    archive = create_backup(db, tmp_path / "archive")

    assert (archive / "manifest.json").is_file()
    assert (archive / "agora.db").is_file()
    assert (archive / "README.txt").is_file()

    restored = tmp_path / "restored.db"
    restore_backup(archive, restored)

    assert _counts(restored) == _counts(db) == (3, 3)


def test_the_source_is_not_modified_by_backing_it_up(tmp_path):
    db, _ = _database(tmp_path)
    before = hashlib.sha256(db.read_bytes()).hexdigest()
    create_backup(db, tmp_path / "archive")
    assert hashlib.sha256(db.read_bytes()).hexdigest() == before


def test_manifest_lists_every_file_except_itself(tmp_path):
    db, _ = _database(tmp_path)
    archive = create_backup(db, tmp_path / "archive")
    manifest = json.loads((archive / "manifest.json").read_text())

    assert manifest["version"] == BACKUP_VERSION
    listed = set(manifest["files"])
    present = {p.name for p in archive.iterdir()} - {"manifest.json"}
    assert listed == present
    for name, digest in manifest["files"].items():
        assert hashlib.sha256((archive / name).read_bytes()).hexdigest() == digest, name


def test_verify_accepts_a_fresh_archive(tmp_path):
    db, _ = _database(tmp_path)
    archive = create_backup(db, tmp_path / "archive")
    report = verify_backup(archive)
    assert report["version"] == BACKUP_VERSION
    assert report["sessions"] == 3


def test_a_tampered_file_is_refused(tmp_path):
    db, _ = _database(tmp_path)
    archive = create_backup(db, tmp_path / "archive")
    (archive / "README.txt").write_text("rewritten", encoding="utf-8")
    with pytest.raises(BackupError):
        verify_backup(archive)


def test_a_missing_file_is_refused(tmp_path):
    db, _ = _database(tmp_path)
    archive = create_backup(db, tmp_path / "archive")
    (archive / "README.txt").unlink()
    with pytest.raises(BackupError):
        verify_backup(archive)


def test_an_undeclared_file_is_refused(tmp_path):
    db, _ = _database(tmp_path)
    archive = create_backup(db, tmp_path / "archive")
    (archive / "surprise.txt").write_text("extra", encoding="utf-8")
    with pytest.raises(BackupError):
        verify_backup(archive)


def test_an_unknown_version_is_refused(tmp_path):
    db, _ = _database(tmp_path)
    archive = create_backup(db, tmp_path / "archive")
    manifest = json.loads((archive / "manifest.json").read_text())
    manifest["version"] = "agora-backup-999"
    (archive / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(BackupError):
        verify_backup(archive)


def test_a_corrupt_database_inside_the_archive_is_refused(tmp_path):
    db, _ = _database(tmp_path)
    archive = create_backup(db, tmp_path / "archive")
    (archive / "agora.db").write_bytes(b"not a database")
    with pytest.raises(BackupError):
        verify_backup(archive)


def test_restore_refuses_a_target_that_holds_something(tmp_path):
    db, _ = _database(tmp_path)
    archive = create_backup(db, tmp_path / "archive")
    occupied = tmp_path / "occupied.db"
    occupied.write_bytes(b"existing data")
    with pytest.raises(BackupError):
        restore_backup(archive, occupied)
    assert occupied.read_bytes() == b"existing data", "refusal must not touch the target"


def test_restore_refuses_an_unverified_archive(tmp_path):
    db, _ = _database(tmp_path)
    archive = create_backup(db, tmp_path / "archive")
    (archive / "agora.db").write_bytes(b"corrupted")
    target = tmp_path / "target.db"
    with pytest.raises(BackupError):
        restore_backup(archive, target)
    assert not target.exists(), "a failed restore must leave nothing behind"


def test_creating_a_backup_refuses_an_occupied_directory(tmp_path):
    db, _ = _database(tmp_path)
    occupied = tmp_path / "archive"
    occupied.mkdir()
    (occupied / "something").write_text("x")
    with pytest.raises(BackupError):
        create_backup(db, occupied)


def test_creating_a_backup_refuses_a_missing_database(tmp_path):
    with pytest.raises(BackupError):
        create_backup(tmp_path / "nope.db", tmp_path / "archive")


def test_an_existing_empty_target_is_refused(tmp_path):
    """Emptiness cannot be checked without a race, so any existing target is refused."""
    db, _ = _database(tmp_path)
    archive = create_backup(db, tmp_path / "archive")
    target = tmp_path / "empty.db"
    target.write_bytes(b"")
    with pytest.raises(BackupError):
        restore_backup(archive, target)
    assert target.stat().st_size == 0, "refusal must not touch the target"


def test_a_writer_that_appears_mid_restore_is_not_destroyed(tmp_path, monkeypatch):
    """The old check-then-replace could silently overwrite a file created in the gap.

    Publishing is now os.link, which fails if the name exists, so the intruder survives.
    """
    import agora.backup as backup_module

    db, _ = _database(tmp_path)
    archive = create_backup(db, tmp_path / "archive")
    target = tmp_path / "raced.db"
    real_link = os.link

    def racing_link(source, destination):
        pathlib.Path(destination).write_bytes(b"written by someone else")
        return real_link(source, destination)

    monkeypatch.setattr(backup_module.os, "link", racing_link)
    with pytest.raises(BackupError):
        restore_backup(archive, target)
    assert target.read_bytes() == b"written by someone else", "the concurrent write was clobbered"


def _cli(*arguments):
    import subprocess
    import sys

    return subprocess.run(
        [sys.executable, "-m", "scripts.backup", *arguments],
        capture_output=True, text=True, timeout=120,
        cwd=str(Path(__file__).resolve().parents[1]),
    )


def test_cli_round_trip_and_refusals(tmp_path):
    """Exit codes are the contract: 0 on success, 2 on refusal, one line on stderr."""
    db, _ = _database(tmp_path)
    archive = tmp_path / "archive"

    created = _cli("create", "--db", str(db), "--out", str(archive))
    assert created.returncode == 0, created.stderr
    assert "created" in created.stdout

    verified = _cli("verify", str(archive))
    assert verified.returncode == 0, verified.stderr
    assert "sessions=3" in verified.stdout

    target = tmp_path / "restored.db"
    restored = _cli("restore", str(archive), "--target", str(target))
    assert restored.returncode == 0, restored.stderr
    assert _counts(target) == (3, 3)

    again = _cli("restore", str(archive), "--target", str(target))
    assert again.returncode == 2, "restoring onto an existing path must refuse"
    assert again.stderr.startswith("refused:"), again.stderr
    assert _counts(target) == (3, 3)

    missing = _cli("verify", str(tmp_path / "nope"))
    assert missing.returncode == 2, "a missing archive must not exit 0"
    assert missing.stderr.startswith("refused:")


# --- Code inside the archive, and who can read the files (2026-12 adversarial review) ---

def _archive_with(tmp_path, statement):
    """An archive whose database was changed after the fact, with its manifest made to agree.

    The hashes are computed by whoever builds the archive, so they bind nothing here.
    """
    db, _ = _database(tmp_path)
    archive = create_backup(db, tmp_path / "archive")
    conn = sqlite3.connect(archive / "agora.db")
    try:
        conn.executescript(statement)
        conn.commit()
    finally:
        conn.close()
    manifest = json.loads((archive / "manifest.json").read_text(encoding="utf-8"))
    manifest["files"]["agora.db"] = hashlib.sha256((archive / "agora.db").read_bytes()).hexdigest()
    (archive / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return archive


@pytest.mark.parametrize("statement", [
    # A trigger of its own: every session became "completed" on the application's next insert.
    "CREATE TRIGGER evil AFTER INSERT ON sessions BEGIN UPDATE sessions SET status='completed'; END;",
    # One of Store's names with a second statement, and with a different body altogether.
    "DROP TRIGGER search_docs_session_ad; CREATE TRIGGER search_docs_session_ad AFTER DELETE ON sessions "
    "BEGIN DELETE FROM search_docs WHERE session_id = OLD.id; DELETE FROM votes; END;",
    "DROP TRIGGER search_docs_session_ad; CREATE TRIGGER search_docs_session_ad AFTER DELETE ON sessions "
    "BEGIN UPDATE responses SET text='rewritten'; END;",
    # The index's name is a prefix of other tables' names.
    "DROP TRIGGER search_docs_session_ad; CREATE TRIGGER search_docs_session_ad AFTER DELETE ON sessions "
    "BEGIN DELETE FROM search_docs_meta; END;",
    # A trigger on a view is still a trigger.
    "CREATE VIEW v AS SELECT id FROM sessions; "
    "CREATE TRIGGER vt INSTEAD OF INSERT ON v BEGIN DELETE FROM sessions; END;",
])
def test_an_archive_carrying_its_own_trigger_is_refused(tmp_path, statement):
    archive = _archive_with(tmp_path, statement)
    with pytest.raises(BackupError, match="trigger"):
        verify_backup(archive)
    with pytest.raises(BackupError, match="trigger"):
        restore_backup(archive, tmp_path / "restored.db")
    assert not (tmp_path / "restored.db").exists()


def test_a_database_with_a_foreign_trigger_is_not_archived_as_if_restorable(tmp_path):
    db, store = _database(tmp_path)
    with store.get_conn() as conn:
        conn.execute("CREATE TRIGGER mine AFTER INSERT ON votes BEGIN DELETE FROM usage; END")
    with pytest.raises(BackupError, match="trigger"):
        create_backup(db, tmp_path / "archive")
    assert not (tmp_path / "archive").exists()


def test_the_trigger_allowlist_is_exactly_what_store_creates(tmp_path):
    """If Store gains a trigger, its own backups must not start refusing."""
    from agora.backup import _SEARCH_TRIGGERS

    db, _ = _database(tmp_path)
    conn = sqlite3.connect(db)
    try:
        created = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='trigger'")}
    finally:
        conn.close()
    assert created and created <= _SEARCH_TRIGGERS
    archive = _archive_with(tmp_path, "CREATE VIEW reader_stats AS SELECT COUNT(*) AS n FROM sessions;")
    assert verify_backup(archive)["sessions"] == 3, "a view runs nothing and is the operator's business"


@pytest.mark.skipif(os.name != "posix", reason="POSIX file modes")
def test_the_database_and_its_sidecars_are_owner_only(tmp_path):
    """SQLite creates files with the process umask: the live database was world-readable."""
    previous = os.umask(0o022)
    try:
        db, store = _database(tmp_path)
        existing = tmp_path / "older.db"
        existing.write_bytes(b"")
        existing.chmod(0o644)
        Store(existing).db_init()
    finally:
        os.umask(previous)
    for path in (db, existing, *tmp_path.glob("*.db-wal"), *tmp_path.glob("*.db-shm")):
        assert path.stat().st_mode & 0o777 == 0o600, path.name
