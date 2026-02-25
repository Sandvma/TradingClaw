import sys
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import MetaTrader5 as mt5

TZ_LOCAL = ZoneInfo("America/Costa_Rica")

DEFAULT_SYMBOLS = [
    "BTCUSD", "ETHUSD",
    "XAUUSD",
    "US500", "USTEC", "US30",
    "EURUSD", "GBPUSD", "USDJPY",
]


def parse_dt(s: str) -> datetime:
    # Accept: YYYY-MM-DD or YYYY-MM-DDTHH:MM
    s = s.strip()
    if "T" in s:
        dt = datetime.fromisoformat(s)
    else:
        dt = datetime.fromisoformat(s + "T00:00")
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=TZ_LOCAL)
    return dt


def pct(a, b):
    if a is None or b is None or a == 0:
        return None
    return (b / a - 1.0) * 100.0


def main():
    if len(sys.argv) < 3:
        print("Usage: python mt5_range_report.py <start_local> <end_local> [SYMBOL ...]")
        print("Example: python mt5_range_report.py 2026-01-29T00:00 2026-01-31T00:00 BTCUSD XAUUSD US500")
        return 2

    start_local = parse_dt(sys.argv[1])
    end_local = parse_dt(sys.argv[2])
    symbols = sys.argv[3:] if len(sys.argv) > 3 else DEFAULT_SYMBOLS

    start_utc = start_local.astimezone(timezone.utc)
    end_utc = end_local.astimezone(timezone.utc)

    if not mt5.initialize():
        print("mt5_init_failed", mt5.last_error())
        return 1

    try:
        print(f"window_local {start_local.isoformat()} -> {end_local.isoformat()}")
        print(f"window_utc   {start_utc.isoformat()} -> {end_utc.isoformat()}")
        print("\nSYMBOL  start     end       ret%     maxDD%    maxUP%    bars")

        for sym in symbols:
            info = mt5.symbol_info(sym)
            if info is None:
                print(f"{sym:7s} MISSING")
                continue
            if not info.visible:
                mt5.symbol_select(sym, True)

            rates = mt5.copy_rates_range(sym, mt5.TIMEFRAME_M15, start_utc, end_utc)
            if rates is None or len(rates) < 5:
                print(f"{sym:7s} NO_DATA")
                continue

            closes = [float(r["close"]) for r in rates]
            highs = [float(r["high"]) for r in rates]
            lows = [float(r["low"]) for r in rates]

            c0 = closes[0]
            c1 = closes[-1]
            ret = pct(c0, c1)

            peak = closes[0]
            max_dd = 0.0
            trough = closes[0]
            max_up = 0.0
            for c in closes:
                if c > peak:
                    peak = c
                dd = (c / peak - 1.0) * 100.0
                if dd < max_dd:
                    max_dd = dd
                if c < trough:
                    trough = c
                up = (c / trough - 1.0) * 100.0
                if up > max_up:
                    max_up = up

            # use intrabar extremes for rougher stress
            peak2 = highs[0]
            max_dd2 = 0.0
            trough2 = lows[0]
            max_up2 = 0.0
            for hi, lo in zip(highs, lows):
                if hi > peak2:
                    peak2 = hi
                dd2 = (lo / peak2 - 1.0) * 100.0
                if dd2 < max_dd2:
                    max_dd2 = dd2
                if lo < trough2:
                    trough2 = lo
                up2 = (hi / trough2 - 1.0) * 100.0
                if up2 > max_up2:
                    max_up2 = up2

            print(f"{sym:7s} {c0:9.2f} {c1:9.2f} {ret:8.2f} {max_dd2:9.2f} {max_up2:9.2f} {len(rates):4d}")

    finally:
        mt5.shutdown()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
