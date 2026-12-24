"""Opt-in, content-free Telegram terminal-state notifications.

Importing this module never loads credentials or sends a request. Even callers
of the legacy ``send(message)`` API cannot send application/user content.
"""
import json
import os
import re
import urllib.parse
import urllib.request


_STATUSES = frozenset({"completed", "partial", "failed", "cancelled"})
# The token is placed in the request path, so it must be a token and nothing else: a value
# containing "/", "?" or "#" chose a different API method and carried its own query string.
# The chat id travels form-encoded in the body and needs no such rule.
_TOKEN = re.compile(r"[0-9]{1,20}:[A-Za-z0-9_-]{20,128}")


def is_enabled() -> bool:
    """Read the explicit runtime opt-in, independently from shared credentials."""
    return os.environ.get("AGORA_TELEGRAM_ENABLED") == "1"


def _send_status(status: str) -> bool:
    if not is_enabled():
        return False
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    chat_id = os.environ.get("TELEGRAM_HOME_CHANNEL", "")
    if not _TOKEN.fullmatch(token) or not chat_id:
        return False
    # Fixed, bounded plaintext: no question, answer, identifier, URL, or path.
    data = urllib.parse.urlencode({
        "chat_id": chat_id,
        "text": f"Agora background session {status}. Open Agora locally for details.",
        "disable_web_page_preview": "true",
    }).encode("utf-8")
    try:
        with urllib.request.urlopen(
            f"https://api.telegram.org/bot{token}/sendMessage", data=data, timeout=15,
        ) as response:
            # Bound the response too; provider failures are intentionally silent.
            return json.loads(response.read(4096)).get("ok") is True
    except Exception:
        return False


def notify_session(session_id: str, status: str) -> bool:
    """Notify a supported terminal status; session identifiers never leave Agora."""
    if not isinstance(session_id, str) or not session_id:
        return False
    if not isinstance(status, str) or status not in _STATUSES:
        return False
    return _send_status(status)


def send(message: str) -> bool:
    """Compatibility wrapper: discard arbitrary input and send a generic notice."""
    return _send_status("finished")


if __name__ == "__main__":
    print("sent" if send("") else "notification unavailable")
