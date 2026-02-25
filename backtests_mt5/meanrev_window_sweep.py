import argparse
from pathlib import Path
import pandas as pd
import numpy as np


def to_m5(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = [c.lower() for c in df.columns]
    if "datetime" in df.columns and "time" not in df.columns:
        df = df.rename(columns={"datetime": "time"})
    df["time"] = pd.to_datetime(df["time"], errors="coerce")
    df = df.dropna(subset=["time"]).sort_values("time")

    df = df.set_index("time")
    m5 = df.resample("5min").agg({
        "open": "first",
        "high": "max",
        "low": "min",
        "close": "last",
        "spread": "last" if "spread" in df.columns else "first",
    })
    m5 = m5.dropna(subset=["open","high","low","close"]).reset_index()
    if "spread" not in m5.columns:
        m5["spread"] = 0.0
    return m5


def atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    high = df["high"].astype(float)
    low = df["low"].astype(float)
    close = df["close"].astype(float)
    prev_close = close.shift(1)
    tr = pd.concat([(high - low).abs(), (high - prev_close).abs(), (low - prev_close).abs()], axis=1).max(axis=1)
    return tr.rolling(period, min_periods=period).mean()


def in_window(hhmm: str, start: str, end: str) -> bool:
    if start <= end:
        return start <= hhmm <= end
    # crosses midnight
    return (hhmm >= start) or (hhmm <= end)


def sweep_stats(m5: pd.DataFrame, start: str, end: str, range_bars: int, min_sweep_atr: float, fwd_bars: int):
    m = m5.copy()
    m["hhmm"] = m["time"].dt.strftime("%H:%M")
    m = m[m["hhmm"].apply(lambda x: in_window(x, start, end))].reset_index(drop=True)
    if len(m) < (range_bars + 50):
        return None

    a = atr(m, 14)

    signals = 0
    wins = 0
    rets = []

    close = m["close"].astype(float).to_numpy()
    high = m["high"].astype(float).to_numpy()
    low = m["low"].astype(float).to_numpy()

    for i in range(range_bars + 20, len(m) - fwd_bars - 1):
        if not np.isfinite(a.iloc[i]) or a.iloc[i] <= 0:
            continue
        recent_hi = float(np.max(high[i - range_bars : i]))
        recent_lo = float(np.min(low[i - range_bars : i]))

        last_high = float(high[i])
        last_low = float(low[i])
        last_close = float(close[i])
        prev_close = float(close[i - 1])

        min_sweep = float(min_sweep_atr) * float(a.iloc[i])

        side = None
        if (last_high - recent_hi) >= min_sweep and last_close < recent_hi and prev_close <= recent_hi:
            side = -1  # sell
        elif (recent_lo - last_low) >= min_sweep and last_close > recent_lo and prev_close >= recent_lo:
            side = 1  # buy

        if side is None:
            continue

        signals += 1
        entry = last_close
        fwd = float(close[i + fwd_bars])
        r = side * (fwd - entry) / max(1e-9, entry)
        rets.append(r)
        if r > 0:
            wins += 1

    if signals == 0:
        return {"signals": 0}

    rets = np.array(rets, dtype=float)
    return {
        "signals": int(signals),
        "win_rate": float(wins / signals),
        "avg_ret": float(np.mean(rets)),
        "median_ret": float(np.median(rets)),
        "p25": float(np.quantile(rets, 0.25)),
        "p75": float(np.quantile(rets, 0.75)),
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--data", required=True, help="Path to *_cleaned.csv (Parquet)")
    p.add_argument("--start", default=None)
    p.add_argument("--end", default=None)
    p.add_argument("--range_bars", type=int, default=20)
    p.add_argument("--min_sweep_atr", type=float, default=0.10)
    p.add_argument("--fwd_bars", type=int, default=12, help="Forward bars to measure expectancy (M5 bars)")
    args = p.parse_args()

    df = pd.read_parquet(args.data)
    # normalize columns to match our expectations
    df = df.rename(columns={"Datetime":"time","Open":"open","High":"high","Low":"low","Close":"close"})

    if args.start:
        df = df[df["time"] >= args.start]
    if args.end:
        df = df[df["time"] <= args.end]

    m5 = to_m5(df)

    windows = [
        ("00:30", "05:30"),
        ("01:30", "05:30"),
        ("02:00", "06:00"),
        ("07:30", "11:00"),
        ("08:00", "12:00"),
        ("18:00", "03:30"),
    ]

    rows = []
    for s, e in windows:
        st = sweep_stats(m5, s, e, args.range_bars, args.min_sweep_atr, args.fwd_bars)
        if st is None:
            continue
        rows.append({"window": f"{s}-{e}", **st})

    out = pd.DataFrame(rows)
    if out.empty:
        print("No results")
        return
    out = out.sort_values(["avg_ret", "win_rate"], ascending=False)
    print(out.to_string(index=False))


if __name__ == "__main__":
    main()
