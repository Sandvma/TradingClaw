import json
import os
from collections import defaultdict
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(__file__)
LOGS = os.path.join(ROOT, "logs")
DEALS_PATH = os.path.join(LOGS, "mt5_deals_2026-02-03.json")
TZ_LOCAL = ZoneInfo("America/Costa_Rica")


def _dt_utc_from_epoch(sec: int):
    try:
        return datetime.fromtimestamp(int(sec), tz=timezone.utc)
    except Exception:
        return None


def _hhmm_local_from_epoch(sec: int) -> str:
    dt = _dt_utc_from_epoch(sec)
    if not dt:
        return ""
    return dt.astimezone(TZ_LOCAL).strftime("%H:%M")


def net_of_deal(d: dict) -> float:
    return float(d.get("profit") or 0.0) + float(d.get("commission") or 0.0) + float(d.get("swap") or 0.0) + float(d.get("fee") or 0.0)


def main():
    with open(DEALS_PATH, "r", encoding="utf-8") as f:
        obj = json.load(f)
    deals = obj.get("deals") or []

    by_pos = defaultdict(list)
    for d in deals:
        pid = d.get("position_id")
        if pid is None:
            continue
        by_pos[int(pid)].append(d)

    trades = []
    for pid, ds in by_pos.items():
        # entry deal with strategy tag
        entry = None
        for d in ds:
            if int(d.get("entry", -1)) == 0 and str(d.get("comment", "")).startswith("brain|"):
                entry = d
                break
        if not entry:
            continue
        strat = str(entry.get("comment", ""))
        # truncate key is fine, but we match prefix
        if "meanrev_li" not in strat:
            continue

        exit_d = None
        for d in ds:
            if int(d.get("entry", -1)) == 1:
                exit_d = d
                break

        net = sum(net_of_deal(d) for d in ds)
        sym = entry.get("symbol")
        t_entry = int(entry.get("time") or 0)
        hhmm = _hhmm_local_from_epoch(t_entry)

        side = "buy" if int(entry.get("type") or 0) == 0 else "sell"

        outcome = "unknown"
        exit_comment = str(exit_d.get("comment", "")) if exit_d else ""
        if "[tp" in exit_comment:
            outcome = "tp"
        elif "[sl" in exit_comment:
            outcome = "sl"
        elif net > 0:
            outcome = "win"
        elif net < 0:
            outcome = "loss"

        trades.append({
            "position_id": pid,
            "symbol": sym,
            "side": side,
            "entry_hhmm_local": hhmm,
            "net": round(net, 2),
            "outcome": outcome,
            "exit_comment": exit_comment,
        })

    if not trades:
        print("NO_TRADES")
        return 0

    n = len(trades)
    wins = [t for t in trades if t["net"] > 0]
    losses = [t for t in trades if t["net"] < 0]

    gross_win = sum(t["net"] for t in wins)
    gross_loss = -sum(t["net"] for t in losses)
    pf = (gross_win / gross_loss) if gross_loss else None
    avg_win = (gross_win / len(wins)) if wins else 0.0
    avg_loss = (gross_loss / len(losses)) if losses else 0.0

    print("meanrev_li audit (from deals snapshot)")
    print(f"trades={n} wins={len(wins)} losses={len(losses)} winrate={len(wins)/n*100:.1f}%")
    print(f"gross_win={gross_win:.2f} gross_loss={gross_loss:.2f} profit_factor={(pf if pf is not None else 'inf')}")
    print(f"avg_win={avg_win:.2f} avg_loss={avg_loss:.2f} expectancy={(gross_win - gross_loss)/n:.2f}")

    by_sym = defaultdict(list)
    by_side = defaultdict(list)
    by_out = defaultdict(list)
    for t in trades:
        by_sym[t["symbol"]].append(t)
        by_side[t["side"]].append(t)
        by_out[t["outcome"]].append(t)

    print("\nby outcome")
    for k in sorted(by_out.keys()):
        arr = by_out[k]
        pnl = sum(x["net"] for x in arr)
        print(f"- {k:7s} n={len(arr):2d} pnl={pnl:7.2f}")

    print("\nby symbol")
    for sym, arr in sorted(by_sym.items(), key=lambda kv: sum(x["net"] for x in kv[1])):
        pnl = sum(x["net"] for x in arr)
        wn = sum(1 for x in arr if x["net"] > 0)
        print(f"- {sym:7s} trades={len(arr):2d} pnl={pnl:7.2f} wins={wn:2d}")

    print("\nby side")
    for side, arr in sorted(by_side.items(), key=lambda kv: sum(x["net"] for x in kv[1])):
        pnl = sum(x["net"] for x in arr)
        wn = sum(1 for x in arr if x["net"] > 0)
        print(f"- {side:4s} trades={len(arr):2d} pnl={pnl:7.2f} wins={wn:2d}")

    buckets = [
        ("00:00-02:59", "00:00", "02:59"),
        ("03:00-05:59", "03:00", "05:59"),
        ("06:00-08:59", "06:00", "08:59"),
        ("09:00-11:59", "09:00", "11:59"),
        ("12:00-14:59", "12:00", "14:59"),
        ("15:00-17:59", "15:00", "17:59"),
    ]

    def in_bucket(hhmm: str, a: str, b: str) -> bool:
        return bool(hhmm) and a <= hhmm <= b

    print("\nby local time bucket")
    for name, a, b in buckets:
        arr = [t for t in trades if in_bucket(t.get("entry_hhmm_local", ""), a, b)]
        if not arr:
            continue
        pnl = sum(x["net"] for x in arr)
        wn = sum(1 for x in arr if x["net"] > 0)
        print(f"- {name:11s} trades={len(arr):2d} pnl={pnl:7.2f} wins={wn:2d}")

    print("\nworst trades")
    for t in sorted(trades, key=lambda x: x["net"])[:6]:
        print(f"- {t['entry_hhmm_local']} {t['symbol']} {t['side']} net={t['net']:7.2f} {t['exit_comment']}")

    print("\nbest trades")
    for t in sorted(trades, key=lambda x: x["net"], reverse=True)[:6]:
        print(f"- {t['entry_hhmm_local']} {t['symbol']} {t['side']} net={t['net']:7.2f} {t['exit_comment']}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
