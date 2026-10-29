"""Backup and restore: the archive must be verifiable, and every refusal must be loud.

`agora.db` is one file with no server, so durability is a file operation. These tests exist
because a backup that silently produces a half-copied or unverifiable archive is worse than no
backup at all: it looks like safety.

Written before the implementation, against the frozen contract in
`docs/milestones/2026-10-29-backup-restore.md`.
"""

import hashlib
import json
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
