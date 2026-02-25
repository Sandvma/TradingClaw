import json
import os
import urllib.request
from datetime import datetime, timezone, date

ROOT = os.path.dirname(__file__)
LOG_DIR = os.path.join(ROOT, "logs")
OUT = os.path.join(LOG_DIR, f"mt5_deals_{date.today()}.json")

BRIDGE_HOST = os.environ.get("MT5_BRIDGE_HOST", "127.0.0.1")
BRIDGE_PORT = os.environ.get("MT5_BRIDGE_PORT", "8790")
BRIDGE_TOKEN = os.environ.get("MT5_BRIDGE_TOKEN", "")


def now_iso():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def http_get_json(path: str, timeout=5):
    url = f"http://{BRIDGE_HOST}:{BRIDGE_PORT}{path}"
    req = urllib.request.Request(url)
    if BRIDGE_TOKEN:
        req.add_header("Authorization", "Bearer " + BRIDGE_TOKEN)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read().decode("utf-8", errors="ignore")
    return json.loads(raw)


def main():
    os.makedirs(LOG_DIR, exist_ok=True)

    obj = {
        "ts": now_iso(),
        "source": "bridge_journal",
        "bridge": {"host": BRIDGE_HOST, "port": int(BRIDGE_PORT)},
        "journal": None,
        "status": None,
        "error": None,
    }

    try:
        obj["status"] = http_get_json("/status", timeout=6)
    except Exception as e:
        obj["error"] = f"bridge_status_failed: {e}"

    try:
        obj["journal"] = http_get_json("/journal", timeout=6)
    except Exception as e:
        obj["error"] = (obj["error"] + " | " if obj.get("error") else "") + f"bridge_journal_failed: {e}"

    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(tmp, OUT)

    jcount = len((obj.get("journal") or {}).get("entries") or []) if isinstance(obj.get("journal"), dict) else 0
    print(f"WROTE {OUT} journal_entries={jcount} error={obj.get('error')}")
    return 0 if not obj.get("error") else 1


if __name__ == "__main__":
    raise SystemExit(main())
