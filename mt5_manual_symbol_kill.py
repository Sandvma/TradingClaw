import json, sys
from datetime import datetime, timezone

STATE_PATH = r"C:\Users\svmal\clawd\logs\mt5_bridge_state.json"


def load():
    with open(STATE_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def save(obj):
    tmp = STATE_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2)
    import os
    os.replace(tmp, STATE_PATH)


def now_iso():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("usage: mt5_manual_symbol_kill.py kill|unkill SYMBOL [reason]")
        raise SystemExit(2)

    action = sys.argv[1].lower().strip()
    symbol = sys.argv[2].upper().strip()
    reason = " ".join(sys.argv[3:]).strip() if len(sys.argv) > 3 else "manual"

    st = load()
    st.setdefault("symbol_kills", {})

    if action == "kill":
        st["symbol_kills"][symbol] = {"ts": now_iso(), "reason": reason}
        save(st)
        print(f"OK killed {symbol}")
    elif action == "unkill":
        if symbol in st["symbol_kills"]:
            st["symbol_kills"].pop(symbol, None)
            save(st)
        print(f"OK unkill {symbol}")
    else:
        print("unknown action")
        raise SystemExit(2)
