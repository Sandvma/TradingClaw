import json
import os
import sys
import urllib.request

TOKEN_PATH = os.path.join(os.path.dirname(__file__), "mt5_bridge_token.txt")
BASE = "http://127.0.0.1:8787"


def fetch(url: str):
    with open(TOKEN_PATH, "r", encoding="utf-8") as f:
        tok = f.read().strip()
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + tok})
    raw = urllib.request.urlopen(req, timeout=10).read().decode("utf-8")
    return json.loads(raw)


def main(argv):
    syms = argv[1:] or ["EURUSD", "USDJPY", "XAUUSD"]
    out = {}
    for s in syms:
        out[s] = fetch(f"{BASE}/day_stats?symbol={s}")
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
