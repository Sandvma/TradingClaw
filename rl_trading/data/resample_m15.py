from __future__ import annotations

import argparse
from pathlib import Path
import pandas as pd

from rl_trading.data.dataset import load_parquet_any

def main():
    p = argparse.ArgumentParser(description="Resample OHLCV to 15-minute bars (M15).")
    p.add_argument("--in", dest="inp", required=True, help="Input dataset (Parquet or CSV) with time/open/high/low/close[/volume]")
    p.add_argument("--out", required=True, help="Output Parquet path")
    p.add_argument("--time_col", default="time", help="Time column name")
    args = p.parse_args()

    df = load_parquet_any(args.inp)
    cols = {c.lower(): c for c in df.columns}
    time_col = cols.get(args.time_col.lower(), args.time_col)
    df[time_col] = pd.to_datetime(df[time_col], errors="coerce")
    df = df.dropna(subset=[time_col]).sort_values(time_col)

    # standardize column names
    def pick(name, fallback=None):
        return cols.get(name, fallback)

    o = pick("open")
    h = pick("high")
    l = pick("low")
    c = pick("close")
    v = pick("volume")

    if not all([o,h,l,c]):
        raise SystemExit("Input must contain OHLC columns (open, high, low, close).")

    df = df.rename(columns={time_col: "time", o:"open", h:"high", l:"low", c:"close", **({v:"volume"} if v else {})})

    df = df.set_index("time")
    agg = {"open":"first","high":"max","low":"min","close":"last"}
    if "volume" in df.columns:
        agg["volume"] = "sum"

    out = df.resample("15T").agg(agg).dropna(subset=["open","high","low","close"]).reset_index()
    Path(args.out).resolve().parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(args.out, index=False)
    print(f"[OK] Wrote {args.out} ({len(out)} rows)")

if __name__ == "__main__":
    main()
