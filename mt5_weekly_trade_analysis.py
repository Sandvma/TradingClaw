#!/usr/bin/env python3
"""Weekly MT5 trade analysis from local logs.

Inputs:
- logs/mt5_trades_YYYY-MM-DD.jsonl  (order attempt/execution logs, incl. strategy)
- logs/mt5_deals_YYYY-MM-DD.json    (MT5 deals snapshot, incl. profit per deal)

This script:
- Builds "positions" by grouping deals by position_id.
- Attaches strategy/side/time using the entry order id from mt5_trades jsonl.
- Produces performance stats overall + by strategy + by symbol + by hour.

Designed to run without pandas.
"""

from __future__ import annotations

import json
import os
import re
import sys
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

ROOT = os.path.dirname(__file__)
LOGS = os.path.join(ROOT, "logs")

DATE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})")


def parse_date(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%d")


def iso_to_dt(s: str) -> Optional[datetime]:
    try:
        # expects Z
        if s.endswith("Z"):
            return datetime.fromisoformat(s.replace("Z", "+00:00"))
        return datetime.fromisoformat(s)
    except Exception:
        return None


def list_dated_files(prefix: str, suffix: str) -> List[Tuple[str, str]]:
    out = []
    if not os.path.isdir(LOGS):
        return out
    for name in os.listdir(LOGS):
        if not (name.startswith(prefix) and name.endswith(suffix)):
            continue
        m = DATE_RE.search(name)
        if not m:
            continue
        out.append((m.group(1), os.path.join(LOGS, name)))
    out.sort(key=lambda x: x[0])
    return out


def load_trades_jsonl(paths: List[str]) -> List[dict]:
    rows = []
    for p in paths:
        try:
            with open(p, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                        rows.append(obj)
                    except Exception:
                        continue
        except FileNotFoundError:
            continue
    return rows


def load_deals_json(paths: List[str]) -> List[dict]:
    deals = []
    for p in paths:
        try:
            with open(p, "r", encoding="utf-8") as f:
                obj = json.load(f)
            if isinstance(obj, dict) and isinstance(obj.get("deals"), list):
                deals.extend(obj["deals"])
        except FileNotFoundError:
            continue
        except Exception:
            continue
    return deals


@dataclass
class Position:
    position_id: int
    symbol: str
    volume: float
    entry_time_utc: Optional[datetime]
    exit_time_utc: Optional[datetime]
    net_pnl: float
    gross_pnl: float
    commission: float
    deals_count: int
    entry_order: Optional[int]
    strategy: str
    side: Optional[str]


def summarize_positions(positions: List[Position]) -> dict:
    n = len(positions)
    wins = [p for p in positions if p.net_pnl > 0]
    losses = [p for p in positions if p.net_pnl < 0]
    breakev = [p for p in positions if p.net_pnl == 0]

    total = sum(p.net_pnl for p in positions)
    gross_w = sum(p.net_pnl for p in wins)
    gross_l = -sum(p.net_pnl for p in losses)
    pf = (gross_w / gross_l) if gross_l > 0 else None

    win_rate = (len(wins) / n) if n else 0.0
    avg_win = (sum(p.net_pnl for p in wins) / len(wins)) if wins else 0.0
    avg_loss = (sum(p.net_pnl for p in losses) / len(losses)) if losses else 0.0  # negative

    expectancy = win_rate * avg_win + (1 - win_rate) * avg_loss if n else 0.0

    return {
        "trades": n,
        "wins": len(wins),
        "losses": len(losses),
        "breakeven": len(breakev),
        "win_rate": win_rate,
        "total_net_pnl": total,
        "avg_win": avg_win,
        "avg_loss": avg_loss,
        "profit_factor": pf,
        "expectancy": expectancy,
    }


def pick_entry_order(pos_deals: List[dict]) -> Optional[int]:
    # Prefer the deal whose entry==0 (position open)
    for d in pos_deals:
        try:
            if int(d.get("entry")) == 0 and d.get("order") is not None:
                return int(d.get("order"))
        except Exception:
            pass
    # Fallback first
    try:
        if pos_deals and pos_deals[0].get("order") is not None:
            return int(pos_deals[0].get("order"))
    except Exception:
        return None
    return None


def main():
    # Default: last 7 days inclusive (based on available files)
    days = 7
    if len(sys.argv) > 1:
        try:
            days = int(sys.argv[1])
        except Exception:
            pass

    trade_files = list_dated_files("mt5_trades_", ".jsonl")
    deal_files = list_dated_files("mt5_deals_", ".json")

    if not trade_files or not deal_files:
        print("No logs found.")
        return 1

    # Determine date window based on last available date in deals
    last_date = deal_files[-1][0]
    start_date = (parse_date(last_date) - timedelta(days=days - 1)).strftime("%Y-%m-%d")

    trade_paths = [p for (d, p) in trade_files if d >= start_date]
    deal_paths = [p for (d, p) in deal_files if d >= start_date]

    trades = load_trades_jsonl(trade_paths)
    deals = load_deals_json(deal_paths)

    # Build map: entry order id -> metadata
    order_meta: Dict[int, dict] = {}
    for t in trades:
        if t.get("kind") != "order":
            continue
        res = t.get("result") or {}
        try:
            oid = res.get("order")
            if oid is None:
                continue
            oid = int(oid)
        except Exception:
            continue

        ts = iso_to_dt(str(t.get("ts") or ""))
        order_meta[oid] = {
            "ts": ts,
            "strategy": str(t.get("strategy") or "unknown"),
            "symbol": str(t.get("symbol") or ""),
            "side": str(t.get("side") or ""),
            "comment": str(t.get("request", {}).get("comment") if isinstance(t.get("request"), dict) else ""),
        }

    # Group deals by position_id
    by_pos: Dict[int, List[dict]] = defaultdict(list)
    for d in deals:
        try:
            pid = int(d.get("position_id"))
        except Exception:
            continue
        by_pos[pid].append(d)

    positions: List[Position] = []
    for pid, ds in by_pos.items():
        ds.sort(key=lambda x: (x.get("time") or 0, x.get("time_msc") or 0))
        symbol = str(ds[0].get("symbol") or "")
        volume = float(ds[0].get("volume") or 0.0)
        gross = sum(float(x.get("profit") or 0.0) for x in ds)
        comm = sum(float(x.get("commission") or 0.0) for x in ds)
        net = gross + comm

        entry_time = None
        exit_time = None
        try:
            entry_time = datetime.fromtimestamp(int(ds[0].get("time")), tz=timezone.utc)
        except Exception:
            pass
        try:
            if len(ds) > 1:
                exit_time = datetime.fromtimestamp(int(ds[-1].get("time")), tz=timezone.utc)
        except Exception:
            pass

        entry_order = pick_entry_order(ds)
        meta = order_meta.get(entry_order or -1)

        strategy = "unknown"
        side = None
        if meta:
            strategy = meta.get("strategy") or "unknown"
            side = meta.get("side") or None
        else:
            # fallback: infer from comment
            c = str(ds[0].get("comment") or "")
            if "brain|" in c:
                strategy = c.split("brain|", 1)[-1].strip() or "unknown"

        positions.append(Position(
            position_id=pid,
            symbol=symbol,
            volume=volume,
            entry_time_utc=entry_time,
            exit_time_utc=exit_time,
            net_pnl=net,
            gross_pnl=gross,
            commission=comm,
            deals_count=len(ds),
            entry_order=entry_order,
            strategy=strategy,
            side=side,
        ))

    # Filter window by entry_time date (UTC) is messy; but deal files are already date-scoped.

    overall = summarize_positions(positions)

    # By strategy, symbol, hour (UTC and local offset inferred from file tz? We'll use local=America/Costa_Rica (UTC-6))
    local_offset = timedelta(hours=-6)

    by_strategy: Dict[str, List[Position]] = defaultdict(list)
    by_symbol: Dict[str, List[Position]] = defaultdict(list)
    by_hour_local: Dict[int, List[Position]] = defaultdict(list)

    for p in positions:
        by_strategy[p.strategy].append(p)
        by_symbol[p.symbol].append(p)
        if p.entry_time_utc:
            h = (p.entry_time_utc + local_offset).hour
            by_hour_local[h].append(p)

    def topk(d: Dict[str, List[Position]], k=10, key="total_net_pnl"):
        rows = []
        for name, ps in d.items():
            s = summarize_positions(ps)
            rows.append((name, s))
        rows.sort(key=lambda x: x[1].get(key) or 0.0)
        return rows[:k], rows[-k:]

    # Print report
    print(f"=== MT5 Weekly Analysis (last {days} days starting {start_date} to {last_date}) ===")
    print(
        f"Trades: {overall['trades']} | WinRate: {overall['win_rate']*100:.1f}% | "
        f"Total PnL: {overall['total_net_pnl']:.2f} | PF: {overall['profit_factor'] if overall['profit_factor'] is not None else 'n/a'} | "
        f"AvgWin: {overall['avg_win']:.2f} | AvgLoss: {overall['avg_loss']:.2f} | Expectancy: {overall['expectancy']:.2f}"
    )

    # Diagnose why losses > gains
    if overall["total_net_pnl"] < 0:
        wr = overall["win_rate"]
        aw = overall["avg_win"]
        al = -overall["avg_loss"]
        rr = (aw / al) if al > 0 else None
        print("\n--- Loss drivers ---")
        print(f"1) Win rate: {wr*100:.1f}%")
        print(f"2) Avg win / avg loss: {aw:.2f} / {-overall['avg_loss']:.2f} (abs loss {al:.2f})")
        if rr is not None:
            print(f"3) Reward/Risk (avg): {rr:.2f}")
        if wr < 0.5:
            print("• Primary issue: win rate below 50% (needs filtering / fewer low-quality entries).")
        if rr is not None and rr < 1.0:
            print("• Primary issue: avg winner smaller than avg loser (SL/TP geometry, slippage, exits).")
        if wr >= 0.5 and rr is not None and rr >= 1.0:
            print("• If both look OK yet PnL<0, suspect fat-tail losses or time-of-day clustering.")

    # Strategy table
    print("\n=== By strategy (min 3 trades) ===")
    strat_rows = []
    for name, ps in by_strategy.items():
        if len(ps) < 3:
            continue
        s = summarize_positions(ps)
        strat_rows.append((name, s))
    strat_rows.sort(key=lambda x: x[1]["total_net_pnl"])
    for name, s in strat_rows:
        print(
            f"{name:24s} trades={s['trades']:3d} win%={s['win_rate']*100:5.1f} "
            f"pnl={s['total_net_pnl']:8.2f} pf={s['profit_factor'] if s['profit_factor'] is not None else 'n/a':>6} "
            f"avgW={s['avg_win']:6.2f} avgL={s['avg_loss']:7.2f}"
        )

    # Symbol table
    print("\n=== By symbol (min 3 trades) ===")
    sym_rows = []
    for name, ps in by_symbol.items():
        if len(ps) < 3:
            continue
        s = summarize_positions(ps)
        sym_rows.append((name, s))
    sym_rows.sort(key=lambda x: x[1]["total_net_pnl"])
    for name, s in sym_rows:
        print(
            f"{name:10s} trades={s['trades']:3d} win%={s['win_rate']*100:5.1f} pnl={s['total_net_pnl']:8.2f}"
        )

    # Hour table (local)
    print("\n=== By entry hour (Costa Rica time, min 3 trades) ===")
    hour_rows = []
    for h, ps in by_hour_local.items():
        if len(ps) < 3:
            continue
        s = summarize_positions(ps)
        hour_rows.append((h, s))
    hour_rows.sort(key=lambda x: x[1]["total_net_pnl"])
    for h, s in hour_rows:
        print(f"{h:02d}:00 trades={s['trades']:3d} win%={s['win_rate']*100:5.1f} pnl={s['total_net_pnl']:8.2f}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
