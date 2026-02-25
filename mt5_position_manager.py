import json
import os
import time
from dataclasses import dataclass
from datetime import datetime, date, timezone
from zoneinfo import ZoneInfo

import MetaTrader5 as mt5

# --- Config (env) ---
LOG_DIR = os.environ.get("MT5_LOG_DIR", os.path.join(os.getcwd(), "logs"))
LOGIN = int(os.environ.get("MT5_LOGIN", "0") or 0)
PASSWORD = os.environ.get("MT5_PASSWORD", "")
SERVER = os.environ.get("MT5_SERVER", "")
MT5_PATH = os.environ.get("MT5_PATH", "") or None

PM_ENABLED = os.environ.get("MT5_PM_ENABLED", "1").strip().lower() in ("1", "true", "yes", "y", "on")
POLL_S = float(os.environ.get("MT5_PM_POLL_SECONDS", "5") or 5)

BE_TRIGGER_R = float(os.environ.get("MT5_PM_BE_TRIGGER_R", "1.0") or 1.0)
BE_OFFSET_PTS = float(os.environ.get("MT5_PM_BE_OFFSET_POINTS", "2") or 2)

TRAIL_ENABLED = os.environ.get("MT5_PM_TRAIL_ENABLED", "1").strip().lower() in ("1", "true", "yes", "y", "on")
TRAIL_ATR_MULT = float(os.environ.get("MT5_PM_TRAIL_ATR_MULT", "1.2") or 1.2)
# Trailing calculations should use the same timeframe as the entry logic by default.
# Policy (Sandro): default to M5.
TRAIL_TF = (os.environ.get("MT5_PM_TRAIL_TF", "M5") or "M5").strip().upper()
def _k(s: str) -> str:
    # Align with MT5 comment truncation + bridge strategy key behavior (first 10 chars).
    s = (s or "").strip()
    return s[:10] if s else ""


# Strategies allowed to trail.
# Policy (Sandro): trailing should work as a general rule for ANY strategy.
# - If MT5_PM_TRAIL_STRATEGIES is empty or contains '*', trailing applies to all.
# - Otherwise, it is an allowlist of strategy keys (first 10 chars).
_raw_strats = (os.environ.get("MT5_PM_TRAIL_STRATEGIES", "*") or "*").strip()
TRAIL_STRATS = set(_k(s) for s in _raw_strats.split(",") if s.strip())

TZ_UTC = ZoneInfo("UTC")


def now_iso_z() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def ensure_log_dir():
    os.makedirs(LOG_DIR, exist_ok=True)


def log_event(kind: str, payload: dict):
    ensure_log_dir()
    path = os.path.join(LOG_DIR, f"mt5_trades_{date.today()}.jsonl")
    rec = {"ts": now_iso_z(), "kind": kind, **payload}
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def tf_from_str(s: str):
    m = {
        "M1": mt5.TIMEFRAME_M1,
        "M5": mt5.TIMEFRAME_M5,
        "M15": mt5.TIMEFRAME_M15,
        "M30": mt5.TIMEFRAME_M30,
        "H1": mt5.TIMEFRAME_H1,
        "H4": mt5.TIMEFRAME_H4,
        "D1": mt5.TIMEFRAME_D1,
    }
    if s not in m:
        return mt5.TIMEFRAME_M15
    return m[s]


def atr14(symbol: str, tf, n: int = 200) -> float | None:
    try:
        rates = mt5.copy_rates_from_pos(symbol, tf, 0, int(n))
        if rates is None or len(rates) < 20:
            return None
        # true range series
        trs = []
        prev_close = float(rates[0]["close"])
        for r in rates[1:]:
            h = float(r["high"])
            l = float(r["low"])
            c = float(r["close"])
            tr = max(h - l, abs(h - prev_close), abs(l - prev_close))
            trs.append(tr)
            prev_close = c
        if len(trs) < 14:
            return None
        # Wilder ATR (simple approximation using SMA of last 14 TR)
        return float(sum(trs[-14:]) / 14.0)
    except Exception:
        return None


def strategy_from_comment(c: str) -> str:
    c = (c or "").strip()
    if c.startswith("brain|"):
        return _k(c.split("|", 1)[1])
    return ""


def init_mt5() -> bool:
    if not LOGIN or not PASSWORD or not SERVER:
        return False
    kwargs = {"login": LOGIN, "password": PASSWORD, "server": SERVER}
    if MT5_PATH:
        kwargs["path"] = MT5_PATH
    return bool(mt5.initialize(**kwargs))


def shutdown_mt5():
    try:
        mt5.shutdown()
    except Exception:
        pass


def modify_sl_tp(position_ticket: int, sl: float | None, tp: float | None) -> tuple[bool, dict]:
    req = {
        "action": mt5.TRADE_ACTION_SLTP,
        "position": int(position_ticket),
    }
    if sl is not None:
        req["sl"] = float(sl)
    if tp is not None:
        req["tp"] = float(tp)
    res = mt5.order_send(req)
    ok = bool(res) and int(getattr(res, "retcode", 0) or 0) in (
        mt5.TRADE_RETCODE_DONE,
        mt5.TRADE_RETCODE_DONE_PARTIAL,
        mt5.TRADE_RETCODE_PLACED,
    )
    payload = {"request": req, "result": res._asdict() if res else None}
    return ok, payload


def main_loop():
    if not PM_ENABLED:
        print("PM_DISABLED")
        return 0

    print(f"mt5_position_manager starting (poll={POLL_S}s be@{BE_TRIGGER_R}R trail={TRAIL_ENABLED} atr_mult={TRAIL_ATR_MULT} tf={TRAIL_TF})")

    while True:
        t0 = time.time()
        try:
            if not init_mt5():
                # Don’t spam; just wait and retry
                time.sleep(5)
                continue

            pos = mt5.positions_get()
            if pos is None:
                time.sleep(POLL_S)
                continue

            for p in pos:
                try:
                    sym = getattr(p, "symbol", "")
                    ptype = int(getattr(p, "type", 0) or 0)  # 0 buy, 1 sell
                    vol = float(getattr(p, "volume", 0.0) or 0.0)
                    entry = float(getattr(p, "price_open", 0.0) or 0.0)
                    cur_sl = float(getattr(p, "sl", 0.0) or 0.0)
                    cur_tp = float(getattr(p, "tp", 0.0) or 0.0)
                    ticket = int(getattr(p, "ticket", 0) or 0)
                    comment = getattr(p, "comment", "") or ""
                    # Do not use comment/strategy for decision logic (policy: comment must not influence management).
                    strat = strategy_from_comment(comment)  # kept for logging/audit only

                    if not sym or not ticket or entry <= 0:
                        continue
                    if cur_sl <= 0:
                        # Without an SL, we cannot compute R reliably.
                        continue

                    info = mt5.symbol_info(sym)
                    if info is None:
                        continue
                    point = float(getattr(info, "point", 0.0) or 0.0)
                    if point <= 0:
                        continue

                    tk = mt5.symbol_info_tick(sym)
                    if tk is None:
                        continue
                    # --- M15 extra filter ---
                    # Simple check: ensure price is not moving against the M15 trend.
                    # We approximate the M15 trend by comparing current price with entry +/- ATR(M15).
                    tf_m15 = tf_from_str("M15")
                    a15 = atr14(sym, tf_m15, 200)
                    if a15 is None:
                        # If we cannot compute ATR for M15, skip the extra filter.
                        m15_ok = True
                    else:
                        if ptype == 0:
                            # Long position – require price not far below entry (by more than ATR)
                            m15_ok = (px >= entry - a15)
                        else:
                            # Short position – require price not far above entry
                            m15_ok = (px <= entry + a15)
                    if not m15_ok:
                        # Skip this position for now; will be revisited on next loop.
                        continue


                    rdist = abs(entry - cur_sl)
                    if rdist <= 0:
                        continue

                    fav = (px - entry) if ptype == 0 else (entry - px)

                    # --- BE @ 1R ---
                    be_sl = entry + (BE_OFFSET_PTS * point) if ptype == 0 else entry - (BE_OFFSET_PTS * point)

                    be_ready = fav >= (BE_TRIGGER_R * rdist)
                    be_done = (cur_sl >= entry) if ptype == 0 else (cur_sl <= entry)

                    if be_ready and not be_done:
                        # Only tighten in the right direction
                        new_sl = max(cur_sl, be_sl) if ptype == 0 else min(cur_sl, be_sl)
                        ok, payload = modify_sl_tp(ticket, new_sl, cur_tp if cur_tp > 0 else None)
                        log_event("manage", {
                            "action": "move_sl",
                            "reason": "be_1r",
                            "symbol": sym,
                            "strategy": strat,
                            "ticket": ticket,
                            "type": "buy" if ptype == 0 else "sell",
                            "volume": vol,
                            "entry": entry,
                            "px": px,
                            "old_sl": cur_sl,
                            "new_sl": new_sl,
                            "ok": ok,
                            **payload,
                        })
                        if ok:
                            cur_sl = float(new_sl)

                    # --- Trailing (ATR) ---
                    # Trailing applies to every position (comment does not gate anything).
                    if TRAIL_ENABLED:
                        # Start trailing only after BE is in place (prevents widening risk)
                        be_done2 = (cur_sl >= entry) if ptype == 0 else (cur_sl <= entry)
                        if be_done2:
                            tf = tf_from_str(TRAIL_TF)
                            a = atr14(sym, tf, 200)
                            if a and a > 0:
                                desired = (px - TRAIL_ATR_MULT * a) if ptype == 0 else (px + TRAIL_ATR_MULT * a)
                                # Keep some margin from current price to avoid instant stop.
                                min_gap = 2 * point
                                if ptype == 0:
                                    desired = min(desired, px - min_gap)
                                    new_sl = max(cur_sl, desired)
                                else:
                                    desired = max(desired, px + min_gap)
                                    new_sl = min(cur_sl, desired)

                                # Only act if meaningful change
                                if abs(new_sl - cur_sl) >= (2 * point):
                                    ok, payload = modify_sl_tp(ticket, new_sl, cur_tp if cur_tp > 0 else None)
                                    log_event("manage", {
                                        "action": "move_sl",
                                        "reason": "trail_atr",
                                        "symbol": sym,
                                        "strategy": strat,
                                        "comment": comment,
                                        "ticket": ticket,
                                        "type": "buy" if ptype == 0 else "sell",
                                        "volume": vol,
                                        "entry": entry,
                                        "px": px,
                                        "atr": a,
                                        "old_sl": cur_sl,
                                        "new_sl": new_sl,
                                        "ok": ok,
                                        **payload,
                                    })
                                    if ok:
                                        cur_sl = float(new_sl)

                except Exception:
                    continue

        finally:
            shutdown_mt5()

        # pace
        dt = time.time() - t0
        time.sleep(max(1.0, POLL_S - dt))


if __name__ == "__main__":
    raise SystemExit(main_loop())
