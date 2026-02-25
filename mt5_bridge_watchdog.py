import json
import os
import subprocess
import time
import urllib.request

ROOT = os.path.dirname(__file__)
TOKEN_PATH = os.path.join(ROOT, "mt5_bridge_token.txt")
URL = "http://127.0.0.1:8787/status"
STATE_PATH = os.path.join(ROOT, "logs", "mt5_bridge_watchdog_state.json")
START_SCRIPT = os.path.join(ROOT, "start_mt5_bridge.ps1")


def load_state():
    try:
        with open(STATE_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"last_status": None, "last_alert_ts": 0}


def save_state(st):
    os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
    tmp = STATE_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False)
    os.replace(tmp, STATE_PATH)


def fetch_status_ok(timeout=4):
    with open(TOKEN_PATH, "r", encoding="utf-8") as f:
        tok = f.read().strip()
    req = urllib.request.Request(URL, headers={"Authorization": "Bearer " + tok})
    urllib.request.urlopen(req, timeout=timeout).read()
    return True


def start_bridge():
    subprocess.check_call(
        ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', START_SCRIPT],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def main():
    st = load_state()
    now = int(time.time())

    try:
        if fetch_status_ok():
            st['last_status'] = 'RUNNING'
            save_state(st)
            print('NO_REPLY')
            return 0
    except Exception:
        pass

    # Offline: attempt restart at most once per 10 minutes
    last_alert = int(st.get('last_alert_ts') or 0)
    if (now - last_alert) < 600:
        print('NO_REPLY')
        return 0

    try:
        start_bridge()
        time.sleep(3)
        ok = False
        try:
            ok = fetch_status_ok(timeout=6)
        except Exception:
            ok = False

        if ok:
            msg = 'MT5 bridge watchdog: RESTARTED (bridge was down)'
        else:
            msg = 'MT5 bridge watchdog: DOWN (restart attempted but still offline)'
    except Exception:
        msg = 'MT5 bridge watchdog: DOWN (restart attempt failed)'

    st['last_status'] = msg
    st['last_alert_ts'] = now
    save_state(st)
    print('NO_REPLY')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
