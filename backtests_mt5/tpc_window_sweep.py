import argparse
import pandas as pd
import numpy as np


def ema(arr: np.ndarray, period: int) -> np.ndarray:
    # simple EMA for vector
    alpha = 2.0 / (period + 1.0)
    out = np.empty_like(arr, dtype=float)
    out[:] = np.nan
    if len(arr) == 0:
        return out
    out[0] = arr[0]
    for i in range(1, len(arr)):
        out[i] = alpha * arr[i] + (1 - alpha) * out[i - 1]
    return out


def to_ohlc(df: pd.DataFrame, rule: str) -> pd.DataFrame:
    o = df.set_index("time").resample(rule).agg({
        "open": "first",
        "high": "max",
        "low": "min",
        "close": "last",
    })
    o = o.dropna(subset=["open", "high", "low", "close"]).reset_index()
    return o


def in_window(hhmm: str, start: str, end: str) -> bool:
    if start <= end:
        return start <= hhmm <= end
    return (hhmm >= start) or (hhmm <= end)


def build_frames(df_m1: pd.DataFrame):
    df_m1 = df_m1.copy()
    df_m1 = df_m1.sort_values("time")
    m5 = to_ohlc(df_m1, "5min")
    m15 = to_ohlc(df_m1, "15min")
    h1 = to_ohlc(df_m1, "1h")
    return m5, m15, h1


def sweep_one_symbol(df_m1: pd.DataFrame, start: str, end: str, windows: list[tuple[str, str]], fwd_bars: int = 12):
    # normalize columns
    df = df_m1.rename(columns={"Datetime": "time", "Open": "open", "High": "high", "Low": "low", "Close": "close"}).copy()
    df["time"] = pd.to_datetime(df["time"], errors="coerce")
    df = df.dropna(subset=["time"]).sort_values("time")
    df = df[(df["time"] >= start) & (df["time"] <= end)]

    m5, m15, h1 = build_frames(df)

    # H1 EMAs
    c_h1 = h1["close"].astype(float).to_numpy()
    e20_h1 = ema(c_h1, 20)
    e50_h1 = ema(c_h1, 50)
    h1["e20"] = e20_h1
    h1["e50"] = e50_h1
    h1["e50_prev"] = pd.Series(e50_h1).shift(1)

    # M15 EMA20
    c15 = m15["close"].astype(float).to_numpy()
    m15["e20"] = ema(c15, 20)

    # index by time for asof merges
    h1i = h1.set_index("time")
    m15i = m15.set_index("time")

    m5 = m5.copy()
    m5["hhmm"] = m5["time"].dt.strftime("%H:%M")

    rows = []

    for w0, w1 in windows:
        signals = 0
        wins = 0
        rets = []

        for i in range(60, len(m5) - fwd_bars - 1):
            hhmm = m5.at[i, "hhmm"]
            if not in_window(hhmm, w0, w1):
                continue

            t = m5.at[i, "time"]

            # get last completed H1 bar at or before t
            try:
                h = h1i.loc[:t].iloc[-2]  # last closed hour
            except Exception:
                continue

            if not np.isfinite(h.get("e20", np.nan)) or not np.isfinite(h.get("e50", np.nan)) or not np.isfinite(h.get("e50_prev", np.nan)):
                continue

            last_close_h1 = float(h["close"])
            e20 = float(h["e20"])
            e50 = float(h["e50"])
            e50_prev = float(h["e50_prev"])

            trend_up = (last_close_h1 > e50) and (e20 > e50) and (e50 > e50_prev)
            trend_dn = (last_close_h1 < e50) and (e20 < e50) and (e50 < e50_prev)
            if not (trend_up or trend_dn):
                continue

            # last closed M15
            try:
                b15 = m15i.loc[:t].iloc[-2]
                recent15 = m15i.loc[:t].iloc[-8:-2]
            except Exception:
                continue

            e15 = float(b15.get("e20", np.nan))
            if not np.isfinite(e15):
                continue

            if trend_up:
                pullback = (recent15["low"].astype(float) <= e15).any()
                confirm = (float(b15["close"]) > e15) and (float(b15["close"]) > float(b15["open"]))
                if not (pullback and confirm):
                    continue
                side = 1
            else:
                pullback = (recent15["high"].astype(float) >= e15).any()
                confirm = (float(b15["close"]) < e15) and (float(b15["close"]) < float(b15["open"]))
                if not (pullback and confirm):
                    continue
                side = -1

            # M5 swing break (last 10 closed bars)
            recent5 = m5.iloc[i-12:i-2]
            hi = float(recent5["high"].astype(float).max())
            lo = float(recent5["low"].astype(float).min())
            last5_close = float(m5.at[i, "close"])

            if side == 1 and last5_close <= hi:
                continue
            if side == -1 and last5_close >= lo:
                continue

            signals += 1
            entry = last5_close
            fwd = float(m5.at[i + fwd_bars, "close"])
            r = side * (fwd - entry) / max(1e-9, entry)
            rets.append(r)
            wins += int(r > 0)

        if signals == 0:
            rows.append({"window": f"{w0}-{w1}", "signals": 0})
            continue

        rets = np.array(rets, dtype=float)
        rows.append({
            "window": f"{w0}-{w1}",
            "signals": int(signals),
            "win_rate": float(wins / signals),
            "avg_ret": float(np.mean(rets)),
            "median_ret": float(np.median(rets)),
            "p25": float(np.quantile(rets, 0.25)),
            "p75": float(np.quantile(rets, 0.75)),
        })

    out = pd.DataFrame(rows)
    out = out.sort_values(["avg_ret", "win_rate"], ascending=False)
    return out


def main():
    p = argparse.ArgumentParser(description="TPC pullback window sweep (approx replication of mt5_brain)")
    p.add_argument("--data", required=True)
    p.add_argument("--start", default="2023-01-01")
    p.add_argument("--end", default="2025-05-02")
    p.add_argument("--fwd_bars", type=int, default=12)
    args = p.parse_args()

    # Load only required columns (files are huge)
    df = pd.read_parquet(args.data, columns=["Datetime","Open","High","Low","Close"])

    windows = [
        ("00:30", "05:30"),
        ("01:30", "05:30"),
        ("02:00", "06:00"),
        ("07:30", "11:00"),
        ("08:00", "12:00"),
        ("13:00", "16:30"),
        ("18:00", "03:30"),
    ]

    out = sweep_one_symbol(df, args.start, args.end, windows, fwd_bars=args.fwd_bars)
    print(out.to_string(index=False))


if __name__ == "__main__":
    main()
