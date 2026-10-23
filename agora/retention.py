"""Recoverable manual trash. Preview tokens bind an exact database snapshot.

No timer, purge or physical erasure: SQLite/WAL/backups retain the full record.
"""

import hashlib
import hmac
import time

from agora.outcomes import TERMINAL_STATUSES
from agora.provenance import canonical, content_hash

PREVIEW_SECONDS = 600
POLICY = {
    "mode": "manual",
    "automatic_deletion": False,
    "retention_days": None,
    "trash_recoverable": True,
    "physical_erasure": False,
    "description": "History is retained indefinitely. Trash hides records; restore recovers them. "
    "Content remains in SQLite, WAL files, backups and existing exports. No automatic purge.",
}


class RetentionError(Exception):
    def __init__(self, status_code, detail):
        super().__init__(detail)
        self.status_code, self.detail, self.headers = status_code, detail, None


def _validate(session, action):
    if action not in {"trash", "restore"}:
        raise RetentionError(422, "invalid retention action")
    if session["status"] not in TERMINAL_STATUSES:
        raise RetentionError(
            409, "only finished sessions can be moved to trash or restored"
        )
    if (session["trashed_at"] is not None) != (action == "restore"):
        raise RetentionError(409, "session visibility changed; request a new preview")


def _signature(key, sid, action, digest, expires):
    return hmac.new(
        key.encode(), canonical([sid, action, digest, expires]).encode(), hashlib.sha256
    ).hexdigest()


def preview(key, sid, action, session, related):
    _validate(session, action)
    expires = int(time.time()) + PREVIEW_SECONDS
    digest = content_hash([session, related])
    return {
        "id": sid,
        "action": action,
        "question": session["question"],
        "status": session["status"],
        "counts": {name: len(rows) for name, rows in related.items()},
        "confirmation": action.upper() + " " + sid,
        "preview_token": str(expires)
        + "."
        + _signature(key, sid, action, digest, expires),
        "expires_at": expires,
        "policy": POLICY,
    }


def validate_preview(key, sid, action, preview_token, confirmation, session, related):
    # Atomic validation and mutation prevent stale previews and racing writers.
    if confirmation != action.upper() + " " + sid:
        raise RetentionError(422, "confirmation does not match")
    try:
        expiry_text, signature = preview_token.split(".", 1)
        expires = int(expiry_text)
    except (ValueError, TypeError):
        raise RetentionError(409, "invalid preview; request a new preview")
    if not time.time() <= expires <= time.time() + PREVIEW_SECONDS:
        raise RetentionError(409, "preview expired; request a new preview")
    _validate(session, action)
    expected = _signature(key, sid, action, content_hash([session, related]), expires)
    if not hmac.compare_digest(signature.encode(), expected.encode()):
        raise RetentionError(
            409, "record changed or invalid preview; request a new preview"
        )
    return time.time() if action == "trash" else None
