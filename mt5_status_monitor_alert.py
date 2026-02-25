import json
import os
import urllib.request

TOKEN_PATH = os.path.join(os.path.dirname(__file__), "mt5_bridge_token.txt")
BASE = "http://127.0.0.1:8787"
STATE_PATH = os.path.join(os.path.dirname(__file__), "logs", "mt5_status_last.json")


def fetch_status():
    with open(TOKEN_PATH, "r", encoding="utf-8") as f:
        tok = f.read().strip()
    req = urllib.request.Request(f"{BASE}/status", headers={"Authorization": "Bearer " + tok})
    raw = urllib.request.urlopen(req, timeout=5).read().decode("utf-8")
    return json.loads(raw)


def fmt_line(st, acct, term):
    armed = st.get("armed")
    kill = st.get("kill_switch")
    trades = st.get("trades_today")
    pnl = st.get("daily_pnl")
    eq = acct.get("equity")
    connected = term.get("connected")
    try:
        pnl_s = f"{float(pnl):.2f}" if pnl is not None else "null"
    except Exception:
        pnl_s = str(pnl)
    try:
        eq_s = f"{float(eq):.2f}" if eq is not None else "null"
    except Exception:
        eq_s = str(eq)

    return (
        f"MT5 status: armed={armed} kill_switch={kill} trades_today={trades} "
        f"daily_pnl={pnl_s} equity={eq_s} | terminal.connected={connected}"
    )


def load_last():
    try:
        with open(STATE_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def save_last(obj):
    os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
    tmp = STATE_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(tmp, STATE_PATH)


def should_alert(curr, last):
    # Always alert on these hard conditions
    if curr.get("offline"):
        return True

    st = curr["st"]
    term = curr["term"]

    if st.get("kill_switch") is True:
        return True
    if st.get("armed") is False:
        return True
    if term.get("connected") is False:
        return True

    if not last:
        return False

    # Alert on meaningful state changes (avoid spam on tiny equity noise)
    last_st = last.get("st", {})
    last_term = last.get("term", {})

    keys_bool_int = [
        ("armed", st.get("armed"), last_st.get("armed")),
        ("kill_switch", st.get("kill_switch"), last_st.get("kill_switch")),
        ("trades_today", st.get("trades_today"), last_st.get("trades_today")),
        ("terminal.connected", term.get("connected"), last_term.get("connected")),
    ]
    for _, a, b in keys_bool_int:
        if a != b:
            return True

    # Optional: PnL/equity deltas with thresholds
    try:
        pnl = float(st.get("daily_pnl") or 0.0)
        last_pnl = float(last_st.get("daily_pnl") or 0.0)
        if abs(pnl - last_pnl) >= 1.0:
            return True
    except Exception:
        pass

    try:
        eq = float(curr.get("eq") or 0.0)
        last_eq = float(last.get("eq") or 0.0)
        if abs(eq - last_eq) >= 5.0:
            return True
    except Exception:
        pass

    return False


def main():
    last = load_last()

    try:
        obj = fetch_status()
        st = (obj.get("state") or {})
        acct = (obj.get("account") or {})
        term = (obj.get("terminal") or {})

        curr = {
            "offline": False,
            "st": {
                "armed": st.get("armed"),
                "kill_switch": st.get("kill_switch"),
                "trades_today": st.get("trades_today"),
                "daily_pnl": st.get("daily_pnl"),
            },
            "term": {"connected": term.get("connected")},
            "eq": acct.get("equity"),
        }
        line = fmt_line(st, acct, term)

        alert = should_alert(curr, last)
        save_last({**curr, "line": line})

        print(line if alert else "NO_REPLY")
        return 0

    except Exception:
        # offline: always alert
        line = "MT5 status: OFFLINE (bridge not responding)"
        curr = {"offline": True, "line": line, "st": {}, "term": {}, "eq": None}
        save_last(curr)
        print(line)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
