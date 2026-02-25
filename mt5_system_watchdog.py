#!/usr/bin/env python3
"""MT5 system watchdog (Bill-independent).

Purpose:
- Ensure mt5_bridge.py and mt5_brain.py are running.
- If bridge is down: start it.
- If brain is down: start it.
- If market_pulse is stale: write an alert marker so brain can go into caution.

Designed to run from Windows Task Scheduler every 1-2 minutes.
"""

import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone

ROOT = os.path.dirname(__file__)
LOG_DIR = os.path.join(ROOT, "logs")
STATE_PATH = os.path.join(LOG_DIR, "mt5_system_watchdog_state.json")
ALERT_LOG = os.path.join(LOG_DIR, "mt5_system_watchdog.log")

BRIDGE_URL = "http://127.0.0.1:8787/status"
TOKEN_PATH = os.path.join(ROOT, "mt5_bridge_token.txt")

START_BRIDGE = os.path.join(ROOT, "start_mt5_bridge.ps1")
START_BRAIN = os.path.join(ROOT, "start_mt5_brain.ps1")

PULSE_PATH = os.path.join(LOG_DIR, "market_pulse.json")
BRAIN_CFG_PATH = os.path.join(ROOT, "mt5_brain_config.json")
TRADES_PATH = os.path.join(LOG_DIR, f"mt5_trades_{datetime.now().date()}.jsonl")

# Thresholds
RESTART_COOLDOWN_SEC = 600  # avoid rapid restarts, reduce report frequency

# Pulse staleness threshold:
# - Source of truth: mt5_brain_config.json -> pulse.stale_block_s
# - Fallback: 30 minutes
DEFAULT_PULSE_STALE_SEC = 30 * 60


def _now_iso():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _log(line: str):
    os.makedirs(LOG_DIR, exist_ok=True)
    msg = f"{_now_iso()} {line}"
    with open(ALERT_LOG, "a", encoding="utf-8") as f:
        f.write(msg + "\n")


def load_state():
    try:
        with open(STATE_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {
            "last_bridge_restart_ts": 0,
            "last_brain_restart_ts": 0,
            "last_alert": None,
        }


def save_state(st):
    os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
    tmp = STATE_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False)
    os.replace(tmp, STATE_PATH)


def run_ps1(path: str):
    subprocess.check_call(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", path],
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def bridge_status(timeout=4):
    """Return (ok, parsed_json_or_none)."""
    try:
        import urllib.request

        with open(TOKEN_PATH, "r", encoding="utf-8") as f:
            tok = f.read().strip()
        req = urllib.request.Request(BRIDGE_URL, headers={"Authorization": "Bearer " + tok})
        raw = urllib.request.urlopen(req, timeout=timeout).read().decode("utf-8", errors="ignore")
        obj = json.loads(raw)
        return True, obj
    except Exception:
        return False, None


def process_running(match: str) -> bool:
    """Best-effort check for a python process whose command line includes match."""
    try:
        # Use WMIC-compatible CIM query via PowerShell for reliability on Windows
        cmd = [
            "powershell",
            "-NoProfile",
            "-Command",
            (
                "(Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | "
                "Where-Object { $_.CommandLine -match '" + match.replace("'", "''") + "' }).Count"
            ),
        ]
        out = subprocess.check_output(cmd, cwd=ROOT, stderr=subprocess.DEVNULL).decode("utf-8", errors="ignore").strip()
        try:
            return int(out) > 0
        except Exception:
            return False
    except Exception:
        return False


def _load_pulse_stale_threshold_sec() -> int:
    """Read pulse stale threshold from brain config for consistency."""
    try:
        with open(BRAIN_CFG_PATH, "r", encoding="utf-8") as f:
            cfg = json.load(f)
        pulse = (cfg.get("pulse") or {}) if isinstance(cfg, dict) else {}
        v = pulse.get("stale_block_s")
        return int(float(v)) if v is not None else int(DEFAULT_PULSE_STALE_SEC)
    except Exception:
        return int(DEFAULT_PULSE_STALE_SEC)


def pulse_is_stale() -> bool:
    try:
        if not os.path.exists(PULSE_PATH):
            return True
        age = time.time() - os.path.getmtime(PULSE_PATH)
        thr = _load_pulse_stale_threshold_sec()
        return age > thr
    except Exception:
        return True


def recent_mt5_order_send_none(window_sec: int = 300, max_lines: int = 800) -> tuple[int, list]:
    """Count recent bridge order attempts where MT5 returned None (result=null).

    Returns (count, sample_last_errors).
    """
    try:
        path = TRADES_PATH
        if not os.path.exists(path):
            return 0, []

        # Read last N lines only
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            lines = f.readlines()
        lines = lines[-max_lines:]

        now = time.time()
        n = 0
        samples = []
        for ln in reversed(lines):
            ln = (ln or "").strip()
            if not ln:
                continue
            try:
                obj = json.loads(ln)
            except Exception:
                continue
            if obj.get("kind") != "order":
                continue

            # Parse ts
            ts = obj.get("ts")
            try:
                dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
                age = now - dt.timestamp()
            except Exception:
                continue
            if age > window_sec:
                break

            if obj.get("result") is None:
                n += 1
                le = obj.get("mt5_last_error")
                if le is not None and len(samples) < 5:
                    samples.append(le)

        return n, samples
    except Exception:
        return 0, []


def main():
    st = load_state()
    now = int(time.time())

    # 1) Bridge
    bridge_ok, bridge_obj = bridge_status()
    if bridge_ok and isinstance(bridge_obj, dict):
        term = bridge_obj.get("terminal") or {}
        st_obj = bridge_obj.get("state") or {}
        # Log critical health signals (even if running)
        if term.get("connected") is False:
            _log("mt5_terminal_disconnected: terminal.connected=False")
        if st_obj.get("kill_switch") is True:
            _log("kill_switch: TRUE")
        if st_obj.get("armed") is False:
            _log("armed: FALSE")

    if not bridge_ok:
        if (now - int(st.get("last_bridge_restart_ts") or 0)) >= RESTART_COOLDOWN_SEC:
            try:
                run_ps1(START_BRIDGE)
                st["last_bridge_restart_ts"] = now
                _log("bridge_restart: attempted")
            except Exception as e:
                _log(f"bridge_restart: failed: {e}")
        else:
            _log("bridge_down: cooldown")

    # 2) Brain process
    brain_ok = process_running("mt5_brain\\.py")
    if not brain_ok:
        if (now - int(st.get("last_brain_restart_ts") or 0)) >= RESTART_COOLDOWN_SEC:
            try:
                run_ps1(START_BRAIN)
                st["last_brain_restart_ts"] = now
                _log("brain_restart: attempted")
            except Exception as e:
                _log(f"brain_restart: failed: {e}")
        else:
            _log("brain_down: cooldown")

    # 3) Pulse staleness marker (log only; brain enforces caution/block)
    if pulse_is_stale():
        _log("pulse_stale: market_pulse.json is missing/old")

    # 4) MT5 order_send(None) detector: if repeated, restart bridge (best-effort)
    try:
        n_none, samples = recent_mt5_order_send_none(window_sec=300)
        if n_none >= 3:
            if (now - int(st.get("last_bridge_restart_ts") or 0)) >= RESTART_COOLDOWN_SEC:
                try:
                    run_ps1(START_BRIDGE)
                    st["last_bridge_restart_ts"] = now
                    _log(f"bridge_restart: mt5_order_send_none burst n={n_none} samples={samples}")
                except Exception as e:
                    _log(f"bridge_restart: mt5_order_send_none burst restart failed: {e}")
            else:
                _log(f"mt5_order_send_none burst n={n_none} (restart cooldown) samples={samples}")
    except Exception:
        pass

    save_state(st)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
