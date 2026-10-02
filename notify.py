"""notify.py — Send Telegram notifications from the Agora project."""
import os
import sys
import urllib.request
import urllib.parse
import json
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path.home() / ".hermes" / ".env")

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_HOME_CHANNEL")

def send(message: str) -> bool:
    if not TOKEN or not CHAT_ID:
        print(f"[notify-fallback] {message}", file=sys.stderr)
        return False
    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    data = urllib.parse.urlencode({
        "chat_id": CHAT_ID,
        "text": message,
        "parse_mode": "Markdown",
        "disable_web_page_preview": "true",
    }).encode()
    try:
        with urllib.request.urlopen(url, data=data, timeout=15) as r:
            ok = json.loads(r.read()).get("ok", False)
            return ok
    except Exception as e:
        print(f"[notify-error] {e}", file=sys.stderr)
        return False

if __name__ == "__main__":
    msg = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else "(empty message)"
    ok = send(msg)
    print("sent" if ok else "failed")
