"""Offline SQLite snapshots with manifest verification and atomic restore."""

from contextlib import closing, contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import tempfile


BACKUP_VERSION = "agora-backup-1"
# Store's additive migrations currently leave SQLite's user_version at zero.
# schema_version is SQLite's DDL counter, not an application schema version.
_SUPPORTED_SCHEMA_VERSION = 0
_TABLES = ("sessions", "responses", "votes", "usage")
_ARCHIVE_FILES = {"agora.db", "README.txt"}
# The only triggers Store creates: they maintain the full-text index and nothing else.
# A trigger is code that runs inside the application's own writes, and the manifest's
# hashes are computed by whoever made the archive, so they say nothing about it.
_SEARCH_TRIGGERS = frozenset({
    "search_docs_session_ai", "search_docs_session_au", "search_docs_session_ad",
    "search_docs_response_ai", "search_docs_response_au", "search_docs_response_au_clear",
    "search_docs_response_au_set", "search_docs_response_ad",
})
_INDEX_STATEMENT = re.compile(r"(?:INSERT\s+INTO|DELETE\s+FROM)\s+search_docs\b", re.IGNORECASE)
_README = """Agora database backup

agora.db is a consistent SQLite snapshot of the whole operational database.
manifest.json records the archive version, creation time, counts and SHA-256
digests. These hashes detect changes; they are not authenticity signatures.

This archive is plaintext, not encrypted. Protect it like the original database.
It is not a migration tool or a portable evidence bundle for one session.

To restore, stop Agora and use agora.backup.restore_backup(archive_dir,
target_path). The archive is verified first. The target must be absent or an
empty file. Restore publishes a complete database by renaming a sibling
temporary file. No provider calls, credentials or inference are involved.
"""


class BackupError(Exception):
    """A backup, verification or restore operation was refused."""


@contextmanager
def _errors(operation):
    try:
        yield
    except BackupError:
        raise
    except (OSError, sqlite3.Error, ValueError, TypeError, OverflowError, RecursionError) as exc:
        raise BackupError(f"{operation} failed: {exc}") from exc


def _readonly(path, *, immutable=False):
    uri = path.resolve().as_uri() + "?mode=ro"
    if immutable:
        # Archives are standalone snapshots: never create WAL/SHM sidecars or
        # recover a journal while inspecting an untrusted archive.
        uri += "&immutable=1"
    return sqlite3.connect(uri, uri=True)


def _digest(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _inspect_triggers(conn):
    """Refuse a trigger Store does not create, or one of its names doing anything else.

    A restored archive carrying its own trigger rewrote every session's status on the
    application's next insert.
    """
    rows = conn.execute(
        "SELECT name, tbl_name, sql FROM sqlite_master WHERE type='trigger'").fetchall()
    for name, table, sql in rows:
        body = re.search(r"\bBEGIN\b(.*)\bEND\s*;?\s*\Z", sql or "", re.IGNORECASE | re.DOTALL)
        statements = [part.strip() for part in body[1].split(";")] if body else []
        if (
            name not in _SEARCH_TRIGGERS
            or table not in ("sessions", "responses")
            or not any(statements)
            or any(part and not _INDEX_STATEMENT.match(part) for part in statements)
        ):
            raise BackupError(f"Database contains a trigger Agora does not create: {name[:64]!r}")


def _inspect_database(path):
    with closing(_readonly(path, immutable=True)) as conn:
        if conn.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise BackupError("Database integrity check failed")
        _inspect_triggers(conn)
        schema_version = conn.execute("PRAGMA user_version").fetchone()[0]
        if schema_version > _SUPPORTED_SCHEMA_VERSION:
            raise BackupError("Database schema is newer than this code supports")
        counts = {
            table: conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
            for table in _TABLES
        }
    return {"schema_version": schema_version, "row_counts": counts}


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise BackupError("Manifest contains a duplicate key")
        result[key] = value
    return result


def _empty_output(path):
    if path.is_symlink():
        raise BackupError("Output directory must not be a symbolic link")
    if path.exists() and (not path.is_dir() or any(path.iterdir())):
        raise BackupError("Output directory is occupied")


def create_backup(db_path, out_dir) -> Path:
    """Snapshot a read-only source and publish a complete archive directory."""
    with _errors("Backup"):
        source = Path(db_path)
        output = Path(out_dir)
        if not source.is_file():
            raise BackupError("Source database is missing or is not a file")
        _empty_output(output)
        source_size = source.stat().st_size
        # Staging keeps an incomplete archive out of the requested destination.
        with tempfile.TemporaryDirectory(
            prefix=f".{output.name}-", dir=output.parent
        ) as staging_dir:
            staging = Path(staging_dir)
            snapshot = staging / "agora.db"
            with closing(_readonly(source)) as src:
                with closing(sqlite3.connect(snapshot)) as dst:
                    src.backup(dst)
                    # A standalone snapshot must not depend on WAL sidecars.
                    dst.execute("PRAGMA journal_mode=DELETE")
            metadata = _inspect_database(snapshot)
            (staging / "README.txt").write_text(_README, encoding="utf-8")
            manifest = {
                "version": BACKUP_VERSION,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "source_size": source_size,
                **metadata,
                "files": {name: _digest(staging / name) for name in sorted(_ARCHIVE_FILES)},
            }
            # Completion marker: no archive file is written after the manifest.
            (staging / "manifest.json").write_text(
                json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
            )
            _empty_output(output)
            staging.rename(output)
        return output


def verify_backup(archive_dir) -> dict:
    """Refuse incomplete, altered, corrupt or unsupported archives."""
    with _errors("Verification"):
        archive = Path(archive_dir)
        if archive.is_symlink() or not archive.is_dir():
            raise BackupError("Archive must be a directory")
        entries = {entry.name: entry for entry in archive.iterdir()}
        if any(entry.is_symlink() or not entry.is_file() for entry in entries.values()):
            raise BackupError("Archive entries must be regular files")
        if "manifest.json" not in entries:
            raise BackupError("Archive manifest is missing")
        manifest = json.loads(
            entries["manifest.json"].read_text(encoding="utf-8"),
            object_pairs_hook=_unique_object,
        )
        if not isinstance(manifest, dict) or manifest.get("version") != BACKUP_VERSION:
            raise BackupError("Unknown backup version")
        files = manifest.get("files")
        if not isinstance(files, dict) or set(files) != _ARCHIVE_FILES:
            raise BackupError("Manifest must list the database and README")
        if set(entries) != set(files) | {"manifest.json"}:
            raise BackupError("Archive has missing or undeclared files")
        for name, digest in files.items():
            if not isinstance(digest, str) or re.fullmatch(r"[0-9a-f]{64}", digest) is None:
                raise BackupError("Manifest contains an invalid SHA-256 digest")
            if _digest(entries[name]) != digest:
                raise BackupError(f"Hash mismatch for {name}")
        metadata = _inspect_database(entries["agora.db"])
        schema_version = manifest.get("schema_version")
        if type(schema_version) is not int or schema_version != metadata["schema_version"]:
            raise BackupError("Manifest schema version does not match the database")
        counts = manifest.get("row_counts")
        if (
            not isinstance(counts, dict)
            or counts != metadata["row_counts"]
            or any(type(value) is not int for value in counts.values())
        ):
            raise BackupError("Manifest row counts do not match the database")
        return {**manifest, "sessions": metadata["row_counts"]["sessions"]}


def _absent_target(path):
    """Refuse any existing target. Emptiness cannot be checked without a race.

    The previous version checked "exists but empty, then replace". Between that check and the
    replace, another writer could create the file and be silently destroyed. Publishing with
    os.link below makes the name creation itself the atomic test, so there is no window.
    """
    if path.is_symlink():
        raise BackupError("Restore target must not be a symbolic link")
    if path.exists():
        raise BackupError("Restore target already exists")
    # Old SQLite sidecars could replay stale data into a newly restored file.
    for suffix in ("-wal", "-shm", "-journal"):
        sidecar = Path(str(path) + suffix)
        if sidecar.exists() or sidecar.is_symlink():
            raise BackupError("Restore target has SQLite sidecar files")


def restore_backup(archive_dir, target_path) -> Path:
    """Verify first, then atomically publish onto an absent or empty target."""
    with _errors("Restore"):
        report = verify_backup(archive_dir)
        target = Path(target_path)
        _absent_target(target)
        descriptor, name = tempfile.mkstemp(prefix=f".{target.name}-", dir=target.parent)
        temporary = Path(name)
        try:
            with os.fdopen(descriptor, "wb") as destination:
                with (Path(archive_dir) / "agora.db").open("rb") as source:
                    shutil.copyfileobj(source, destination)
                destination.flush()
                os.fsync(destination.fileno())
            # Bind the staged bytes to the verified snapshot before publishing.
            if _digest(temporary) != report["files"]["agora.db"]:
                raise BackupError("Archive database changed during restore")
            _inspect_database(temporary)
            # Atomic no-clobber publish: link() either creates the name or fails with EEXIST.
            # There is no check-then-act window in which a concurrent writer can be destroyed.
            try:
                os.link(temporary, target)
            except FileExistsError:
                raise BackupError("Restore target appeared while restoring") from None
        finally:
            temporary.unlink(missing_ok=True)
        return target
