#!/usr/bin/env python3
"""System audit for MT5 stack (brain/bridge/news/pulse/crons).

Reads local artifacts:
- logs/mt5_brain.jsonl (decisions, order_error, info gating)
- logs/mt5_trades_YYYY-MM-DD.jsonl (bridge journal)
- logs/market_context.json, logs/market_pulse.json
- cron jobs (manual step outside script)

Outputs:
- prints a compact report to stdout
- optionally writes markdown report if OUT_PATH env set
"""

from __future__ import annotations

import json
import os
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(__file__)
LOGS = os.path.join(ROOT, "logs")
BRAIN = os.path.join(LOGS, "mt5_brain.jsonl")

ISO_Z_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T")


def iso_to_dt(s: str):
    try:
        if s.endswith("Z"):
            return datetime.fromisoformat(s.replace("Z", "+00:00"))
        return datetime.fromisoformat(s)
    except Exception:
        return None


def load_json(path: str):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def iter_jsonl(path: str):
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    yield json.loads(line)
                except Exception:
                    continue
    except FileNotFoundError:
        return


def main():
    days = 7
    if len(sys.argv) > 1:
        try:
            days = int(sys.argv[1])
        except Exception:
            pass

    since = datetime.now(timezone.utc) - timedelta(days=days)

    if not os.path.exists(BRAIN):
        print("NO_BRAIN_LOG")
        return 1

    # Counters
    order_err_status = Counter()
    order_err_reason = Counter()
    halts = Counter()
    infos = Counter()
    decisions = 0
    orders_sent = 0
    orders_err = 0

    context_blocks = 0
    context_sensitive = 0
    macro_blocks = 0
    usd_heavy_hits = 0

    max_trades_halts = 0

    for obj in iter_jsonl(BRAIN):
        ts = obj.get("ts")
        dt = iso_to_dt(ts) if isinstance(ts, str) else None
        if dt and dt < since:
            continue

        kind = obj.get("kind")
        if kind == "decision":
            decisions += 1
        elif kind == "order_sent":
            orders_sent += 1
        elif kind == "order_error":
            orders_err += 1
            st = obj.get("status")
            try:
                st_i = int(st)
            except Exception:
                st_i = 0
            order_err_status[st_i] += 1
            body = obj.get("body") or ""
            # try parse json error
            reason = None
            try:
                j = json.loads(body)
                if isinstance(j, dict):
                    reason = j.get("error")
            except Exception:
                reason = None

            if not reason:
                b = str(body)
                if "URLError" in b:
                    reason = "URLError"
                elif "Error:" in b:
                    reason = "Error_exception"
                elif st_i == 0:
                    reason = "status_0_unknown"

            if reason:
                order_err_reason[str(reason)] += 1
        elif kind == "info":
            msg = obj.get("msg")
            if msg:
                infos[str(msg)] += 1
                if msg == "context_block":
                    context_blocks += 1
                if msg in ("context_sensitive_max1", "context_sensitive_soft_block"):
                    context_sensitive += 1
                if msg == "in_usd_heavy_window":
                    usd_heavy_hits += 1
                if msg == "max_trades_per_day_hit_halt":
                    max_trades_halts += 1
        # macro blocks are logged as decision? not currently in brain.jsonl

    # Current context/pulse freshness
    ctx = load_json(os.path.join(LOGS, "market_context.json"))
    pulse = load_json(os.path.join(LOGS, "market_pulse.json"))

    def fmt_age(path: str):
        try:
            age = datetime.now(timezone.utc) - datetime.fromtimestamp(os.path.getmtime(path), tz=timezone.utc)
            mins = int(age.total_seconds() // 60)
            return f"{mins}m"
        except Exception:
            return "n/a"

    ctx_path = os.path.join(LOGS, "market_context.json")
    pulse_path = os.path.join(LOGS, "market_pulse.json")

    print(f"=== System audit (last {days}d) ===")
    print(f"Brain decisions: {decisions}")
    print(f"Orders: sent={orders_sent} err={orders_err}")
    if orders_err:
        # Enrich reasons with URLError / generic error buckets
        if order_err_status.get(0):
            order_err_reason.setdefault("status_0_unknown", 0)
        print("Top order_error reasons:")
        for k, v in order_err_reason.most_common(12):
            print(f"  - {k}: {v}")
        print("Top order_error status codes:")
        for k, v in order_err_status.most_common(10):
            print(f"  - {k}: {v}")

    print("\nNews/context enforcement (from brain logs):")
    print(f"  context_block hits: {context_blocks}")
    print(f"  context_sensitive hits: {context_sensitive}")
    print(f"  usd_heavy_window hits: {usd_heavy_hits}")

    print("\nHalts:")
    print(f"  max_trades_per_day_hit_halt: {max_trades_halts}")

    print("\nData freshness:")
    if os.path.exists(ctx_path):
        print(f"  market_context.json age: {fmt_age(ctx_path)} events={(len((ctx or {}).get('events') or []) if isinstance(ctx, dict) else 'n/a')} source={(ctx or {}).get('source') if isinstance(ctx, dict) else 'n/a'} date={(ctx or {}).get('date') if isinstance(ctx, dict) else 'n/a'}")
    else:
        print("  market_context.json: MISSING")

    if os.path.exists(pulse_path):
        print(f"  market_pulse.json age: {fmt_age(pulse_path)} risk_mode={(pulse or {}).get('risk_mode') if isinstance(pulse, dict) else 'n/a'} usd_bias={(pulse or {}).get('usd_bias') if isinstance(pulse, dict) else 'n/a'} warnings={(pulse or {}).get('warnings') if isinstance(pulse, dict) else 'n/a'}")
    else:
        print("  market_pulse.json: MISSING")

    print("\nTop info messages (counts):")
    for k, v in infos.most_common(15):
        print(f"  - {k}: {v}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
