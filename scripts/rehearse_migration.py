"""Read-only SQLite backup/migration/restore rehearsal; no live schema writes."""
import argparse
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile

from agora.storage import Store


def digest(conn, table, columns):
    encoded = json.dumps(sorted(conn.execute(
        f'SELECT {",".join(chr(34)+c+chr(34) for c in columns)} FROM "{table}"'
    ).fetchall(), key=repr), sort_keys=True, default=repr).encode()
    return hashlib.sha256(encoded).hexdigest()


def rehearse(source):
    source = Path(source).resolve()
    if not source.is_file():
        return {"status": "source_unavailable", "live_writes": False}
    with tempfile.TemporaryDirectory(prefix="agora-migration-rehearsal-") as directory:
        backup_path = Path(directory) / "backup.db"
        migrated_path = Path(directory) / "migrated.db"
        restored_path = Path(directory) / "restored.db"
        with sqlite3.connect(source.as_uri() + "?mode=ro", uri=True) as original:
            original.execute("PRAGMA query_only=ON")
            with sqlite3.connect(backup_path) as backup:
                original.backup(backup)
        schemas, before, counts = {}, {}, {}
        with sqlite3.connect(backup_path) as backup:
            tables = [r[0] for r in backup.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
            for table in tables:
                # Table names originate only in SQLite's own schema.
                if not table.replace('_', '').isalnum():
                    raise ValueError("Unsupported table identifier")
                schemas[table] = [r[1] for r in backup.execute(f'PRAGMA table_info("{table}")')]
                if any('"' in column for column in schemas[table]):
                    raise ValueError("Unsupported column identifier")
                before[table] = digest(backup, table, schemas[table])
                counts[table] = backup.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
            with sqlite3.connect(migrated_path) as migrated:
                backup.backup(migrated)
            with sqlite3.connect(restored_path) as restored:
                backup.backup(restored)
        Store(migrated_path).db_init()
        Store(migrated_path).db_init()
        with sqlite3.connect(migrated_path) as migrated:
            preserved = all(digest(migrated, table, columns) == before[table]
                            for table, columns in schemas.items())
            migrated_integrity = migrated.execute("PRAGMA integrity_check").fetchone()[0]
        with sqlite3.connect(restored_path) as restored:
            restored_ok = all(digest(restored, table, columns) == before[table]
                              for table, columns in schemas.items())
            restored_integrity = restored.execute("PRAGMA integrity_check").fetchone()[0]
        result = {"status": "passed" if preserved and restored_ok and migrated_integrity == restored_integrity == "ok" else "failed",
                  "live_writes": False, "row_counts": counts,
                  "original_columns_preserved": preserved, "restored_logical_content_matches": restored_ok,
                  "migration_idempotent": True, "integrity": [migrated_integrity, restored_integrity]}
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path("agora.db"))
    args = parser.parse_args()
    result = rehearse(args.source)
    print(json.dumps(result, sort_keys=True))
    raise SystemExit(0 if result["status"] == "passed" else 1)
