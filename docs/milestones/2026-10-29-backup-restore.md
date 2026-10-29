# M6 backup and restore

Status: **frozen contract**. Written before implementation; the tests in `tests/test_backup.py`
define the seam and must pass unchanged.

## Purpose

A session's evidence is only as durable as the file it lives in. `agora.db` is a single SQLite
file with no server, so backup and restore are file operations — and file operations that
quietly produce a half-copied or unverifiable archive are worse than none, because they look
like safety.

## The archive

A backup is a directory, not a single opaque blob, so a person can see what it holds:

```
manifest.json   version, created_at, source size, sha256 of every other file, row counts
agora.db        a consistent snapshot taken through SQLite's backup API
README.txt      what this is, what it is not, and how to restore it
```

`manifest.json` is written last and lists every file except itself.

## Rules

1. **The snapshot comes from SQLite, not from copying the file.** Reading a live database file
   byte-for-byte can capture a torn write. `sqlite3.Connection.backup` takes a consistent
   snapshot while the source stays usable.
2. **The source is opened read-only.** Backup is a read path: it must not mutate, checkpoint or
   lock the database it is protecting beyond the snapshot itself.
3. **Verification is fail-closed.** `verify_backup` refuses on: unknown version, a file present
   that the manifest does not list, a listed file that is missing, any SHA-256 mismatch,
   `PRAGMA integrity_check` not returning `ok`, or a database whose schema is newer than this
   code understands.
4. **Restore never overwrites, and refuses to race.** It verifies first and then requires a
   target path that does not exist at all. "Exists but empty" is not accepted: deciding whether
   a file is empty and then replacing it is a check-then-act window in which a concurrent writer
   can be silently destroyed. The restore stages to a sibling temporary file, fsyncs it,
   re-digests it against the manifest, and publishes with `os.link`, which either creates the
   name or fails. A target that appears in the meantime survives, and the restore refuses.
5. **No execution, no credentials, no network.** Backup and restore read and write files. They
   never start a run, contact a provider, or read provider keys.
6. **Exit codes are the interface.** `python -m scripts.backup create|verify|restore` returns 0
   on success and 2 on any refusal, with a single human-readable line on stderr and nothing
   written. The CLI makes no decisions of its own: every refusal comes from `agora.backup`.

## What this is not

- Not encryption: the archive is plaintext SQLite and must be handled like the original.
- Not a migration tool: restoring an archive from a newer schema is refused, never coerced.
- Not a scheduler: nothing runs backups automatically, and no retention is applied.
- Not a substitute for the evidence bundle: the bundle is a portable proof of one session; a
  backup is the whole operational database.

## Acceptance

A person can back up the database, delete the original, restore from the archive onto a clean
path, and get the same sessions, responses and ballots back — and every attempt to tamper with
the archive is refused rather than silently accepted.
