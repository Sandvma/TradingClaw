import json
import os
from collections import defaultdict
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(__file__)
LOGS = os.path.join(ROOT, "logs")
DEALS_PATH = os.path.join(LOGS, "mt5_deals_2026-02-03.json")
BRAIN_PATH = os.path.join(LOGS, "mt5_brain.jsonl")


TZ_LOCAL = ZoneInfo("America/Costa_Rica")


def _dt_utc_from_epoch(sec: int) -> datetime | None:
    try:
        return datetime.fromtimestamp(int(sec), tz=timezone.utc)
    except Exception:
        return None


def _iso_from_epoch(sec: int) -> str:
    dt = _dt_utc_from_epoch(sec)
    if not dt:
        return ""
    return dt.isoformat().replace("+00:00", "Z")


def _hhmm_local_from_epoch(sec: int) -> str:
    dt = _dt_utc_from_epoch(sec)
    if not dt:
        return ""
    return dt.astimezone(TZ_LOCAL).strftime("%H:%M")


def load_deals():
    with open(DEALS_PATH, "r", encoding="utf-8") as f:
        obj = json.load(f)
    return obj.get("deals") or []


def load_decisions():
    if not os.path.exists(BRAIN_PATH):
        return {}
    # Map: (symbol, position_id) -> decision payload (best-effort)
    out = {}
    with open(BRAIN_PATH, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except Exception:
                continue
            if rec.get("kind") != "decision":
                continue
            symbol = rec.get("symbol")
            # We do not have position_id in decision (because it happens before order);
            # so key only by (ts,symbol,strategy,side) and join later loosely.
            # We'll just keep a list per symbol.
            out.setdefault(symbol, []).append(rec)
    return out


def net_of_deal(d: dict) -> float:
    return float(d.get("profit") or 0.0) + float(d.get("commission") or 0.0) + float(d.get("swap") or 0.0) + float(d.get("fee") or 0.0)


def main():
    deals = load_deals()

    # group by position
    by_pos = defaultdict(list)
    for d in deals:
        pid = d.get("position_id")
        if pid is None:
            continue
        by_pos[int(pid)].append(d)

    # detect strategy on entry
    trades = []
    for pid, ds in by_pos.items():
        entry = None
        for d in ds:
            if int(d.get("entry", -1)) == 0 and str(d.get("comment", "")).startswith("brain|"):
                entry = d
                break
        if not entry:
            continue
        comment = str(entry.get("comment", ""))
        strat = comment.split("|", 1)[1] if "|" in comment else "unknown"
        # Only audit ny_pullbac (truncated tag)
        if not strat.startswith("ny_pull"):
            continue

        sym = entry.get("symbol")
        t_entry = int(entry.get("time") or 0)

        # exit deal: entry==1 (closing)
        exit_d = None
        for d in ds:
            if int(d.get("entry", -1)) == 1:
                exit_d = d
                break

        net = sum(net_of_deal(d) for d in ds)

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
            "entry_ts": _iso_from_epoch(t_entry),
            "entry_hhmm_local": _hhmm_local_from_epoch(t_entry),
            "entry_price": entry.get("price"),
            "exit_ts": _iso_from_epoch(int(exit_d.get("time") or 0)) if exit_d else None,
            "exit_price": exit_d.get("price") if exit_d else None,
            "outcome": outcome,
            "net": round(net, 2),
            "exit_comment": exit_comment,
        })

    if not trades:
        print("NO_TRADES")
        return 0

    # summary
    n = len(trades)
    wins = [t for t in trades if t["net"] > 0]
    losses = [t for t in trades if t["net"] < 0]

    gross_win = sum(t["net"] for t in wins)
    gross_loss = -sum(t["net"] for t in losses)
    pf = (gross_win / gross_loss) if gross_loss else None

    avg_win = (gross_win / len(wins)) if wins else 0.0
    avg_loss = (-sum(t["net"] for t in losses) / len(losses)) if losses else 0.0

    print("ny_pullback_trend audit (from deals snapshot)")
    print(f"trades={n} wins={len(wins)} losses={len(losses)} winrate={len(wins)/n*100:.1f}%")
    print(f"gross_win={gross_win:.2f} gross_loss={gross_loss:.2f} profit_factor={(pf if pf is not None else 'inf')}")
    print(f"avg_win={avg_win:.2f} avg_loss={avg_loss:.2f} expectancy={(gross_win - gross_loss)/n:.2f}")

    # by outcome type
    by_out = defaultdict(list)
    for t in trades:
        by_out[t["outcome"]].append(t)
    print("\nby outcome")
    for k in sorted(by_out.keys()):
        arr = by_out[k]
        pnl = sum(x["net"] for x in arr)
        print(f"- {k:7s} n={len(arr):2d} pnl={pnl:7.2f}")

    # by symbol
    by_sym = defaultdict(list)
    for t in trades:
        by_sym[t["symbol"]].append(t)
    print("\nby symbol")
    for sym, arr in sorted(by_sym.items(), key=lambda kv: sum(x["net"] for x in kv[1])):
        pnl = sum(x["net"] for x in arr)
        wn = sum(1 for x in arr if x["net"] > 0)
        ln = sum(1 for x in arr if x["net"] < 0)
        print(f"- {sym:7s} trades={len(arr):2d} pnl={pnl:7.2f} wins={wn:2d} losses={ln:2d}")

    # by local time bucket
    buckets = [
        ("07:00-08:59", "07:00", "08:59"),
        ("09:00-10:59", "09:00", "10:59"),
        ("11:00-12:59", "11:00", "12:59"),
        ("13:00-14:59", "13:00", "14:59"),
        ("15:00-16:59", "15:00", "16:59"),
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

    # worst 5
    print("\nworst 5 trades")
    for t in sorted(trades, key=lambda x: x["net"])[:5]:
        print(f"- {t['entry_hhmm_local']} {t['symbol']} net={t['net']:7.2f} outcome={t['outcome']} {t['exit_comment']}")

    # best 5
    print("\nbest 5 trades")
    for t in sorted(trades, key=lambda x: x["net"], reverse=True)[:5]:
        print(f"- {t['entry_hhmm_local']} {t['symbol']} net={t['net']:7.2f} outcome={t['outcome']} {t['exit_comment']}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
