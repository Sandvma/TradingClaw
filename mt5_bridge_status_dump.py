import json
import os
import urllib.request

TOKEN_PATH = os.path.join(os.path.dirname(__file__), "mt5_bridge_token.txt")
URL = "http://127.0.0.1:8787/status"

with open(TOKEN_PATH, "r", encoding="utf-8") as f:
    tok = f.read().strip()

req = urllib.request.Request(URL, headers={"Authorization": "Bearer " + tok})
raw = urllib.request.urlopen(req, timeout=5).read().decode("utf-8")
obj = json.loads(raw)
state = obj.get("state") or {}
print("state_keys", sorted(state.keys()))
print("symbol_kills", state.get("symbol_kills"))
print("strategy_kills", state.get("strategy_kills"))
