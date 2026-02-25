import json
import os
import sys
import urllib.request

TOKEN_PATH = os.path.join(os.path.dirname(__file__), "mt5_bridge_token.txt")
URL = "http://127.0.0.1:8787/status"


def main():
    try:
        with open(TOKEN_PATH, "r", encoding="utf-8") as f:
            tok = f.read().strip()
        req = urllib.request.Request(URL, headers={"Authorization": "Bearer " + tok})
        raw = urllib.request.urlopen(req, timeout=5).read().decode("utf-8")
        obj = json.loads(raw)

        st = obj.get("state", {}) or {}
        acct = obj.get("account", {}) or {}
        term = obj.get("terminal", {}) or {}

        armed = st.get("armed")
        kill = st.get("kill_switch")
        trades = st.get("trades_today")
        pnl = st.get("daily_pnl")
        eq = acct.get("equity")
        connected = term.get("connected")

        print(
            f"MT5 status: armed={armed} kill_switch={kill} trades_today={trades} daily_pnl={pnl:.2f} equity={eq:.2f} | terminal.connected={connected}")
        return 0
    except Exception:
        print("MT5 status: OFFLINE (bridge not responding)")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
