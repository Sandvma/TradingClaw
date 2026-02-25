from __future__ import annotations

import argparse
from pathlib import Path
import pandas as pd

def main():
    p = argparse.ArgumentParser(description="Download OHLCV from Yahoo Finance and save as Parquet.")
    p.add_argument("--symbols", nargs="+", required=True, help="Symbols, e.g. EURUSD=X BTC-USD")
    p.add_argument("--start", required=True, help="Start date YYYY-MM-DD")
    p.add_argument("--end", required=True, help="End date YYYY-MM-DD")
    p.add_argument("--outdir", default="rl_trading/data/raw", help="Output directory")
    p.add_argument("--interval", default="1d", help="Yahoo interval (e.g. 1m,5m,15m,1h,1d)")
    args = p.parse_args()

    try:
        import yfinance as yf
    except Exception as e:
        raise SystemExit("Missing dependency yfinance. Install it: pip install yfinance") from e

    outdir = Path(args.outdir).resolve()
    outdir.mkdir(parents=True, exist_ok=True)

    for sym in args.symbols:
        df = yf.download(sym, start=args.start, end=args.end, interval=args.interval, auto_adjust=False, progress=False)
        if df is None or df.empty:
            print(f"[WARN] No data for {sym}")
            continue

        df = df.reset_index()
        # yfinance uses Datetime/Date depending on interval
        time_col = "Datetime" if "Datetime" in df.columns else ("Date" if "Date" in df.columns else df.columns[0])
        df = df.rename(columns={time_col: "time"})
        # Standardize OHLCV names
        rename_map = {"Open":"open","High":"high","Low":"low","Close":"close","Adj Close":"adj_close","Volume":"volume"}
        df = df.rename(columns=rename_map)
        df["time"] = pd.to_datetime(df["time"], utc=False, errors="coerce")
        df = df.dropna(subset=["time"]).sort_values("time").reset_index(drop=True)

        out = outdir / f"{sym.replace('/','_').replace(':','_')}_{args.interval}.parquet"
        df.to_parquet(out, index=False)
        print(f"[OK] Wrote {out}")

if __name__ == "__main__":
    main()
