import MetaTrader5 as mt5
import pandas as pd
from datetime import datetime
from zoneinfo import ZoneInfo

# Helper to get latest value of an indicator for a symbol
def get_indicator(symbol, timeframe, indicator, params):
    # Convert timeframe string like "H1" to MT5 enum
    tf_map = {
        "M5": mt5.TIMEFRAME_M5,
        "M15": mt5.TIMEFRAME_M15,
        "H1": mt5.TIMEFRAME_H1,
        "D1": mt5.TIMEFRAME_D1,
    }
    tf = tf_map.get(timeframe)
    if tf is None:
        raise ValueError(f"Unsupported timeframe {timeframe}")

    # Request 500 recent bars (enough for most indicators)
    rates = mt5.copy_rates_from_pos(symbol, tf, 0, 500)
    if rates is None or len(rates) == 0:
        raise RuntimeError(f"No price data for {symbol} on {timeframe}")
    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s')

    if indicator == "EMA":
        period = params["period"]
        # pandas ewm() returns an ExponentialMovingWindow; need .mean() to get a Series
        return df['close'].ewm(span=period, adjust=False).mean().iloc[-1]
    if indicator == "SMA":
        period = params["period"]
        return df['close'].rolling(window=period).mean().iloc[-1]
    if indicator == "RSI":
        period = params["period"]
        delta = df['close'].diff()
        up, down = delta.clip(lower=0), -delta.clip(upper=0)
        ma_up = up.rolling(window=period).mean()
        ma_down = down.rolling(window=period).mean()
        rs = ma_up / ma_down
        return 100 - (100 / (1 + rs.iloc[-1]))
    if indicator == "Stochastic":
        k = params["k_period"]
        d = params["d_period"]
        low_min = df['low'].rolling(window=k).min()
        high_max = df['high'].rolling(window=k).max()
        stoch_k = 100 * (df['close'] - low_min) / (high_max - low_min)
        stoch_d = stoch_k.rolling(window=d).mean()
        return stoch_k.iloc[-1], stoch_d.iloc[-1]
    if indicator == "MACD":
        fast = params["fast"]
        slow = params["slow"]
        signal = params["signal"]
        ema_fast = df['close'].ewm(span=fast, adjust=False).mean()
        ema_slow = df['close'].ewm(span=slow, adjust=False).mean()
        macd_line = ema_fast - ema_slow
        signal_line = macd_line.ewm(span=signal, adjust=False).mean()
        return macd_line.iloc[-1], signal_line.iloc[-1]
    if indicator == "ATR":
        period = params["period"]
        tr = pd.DataFrame()
        tr['high_low'] = df['high'] - df['low']
        tr['high_close'] = (df['high'] - df['close'].shift()).abs()
        tr['low_close'] = (df['low'] - df['close'].shift()).abs()
        tr['tr'] = tr.max(axis=1)
        atr = tr['tr'].rolling(window=period).mean().iloc[-1]
        return atr
    if indicator == "ADX":
        period = params["period"]
        # Simple ADX implementation (approximate)
        up_move = df['high'].diff()
        down_move = -df['low'].diff()
        plus_dm = up_move.where((up_move > down_move) & (up_move > 0), 0)
        minus_dm = down_move.where((down_move > up_move) & (down_move > 0), 0)
        tr = pd.DataFrame()
        tr['high_low'] = df['high'] - df['low']
        tr['high_close'] = (df['high'] - df['close'].shift()).abs()
        tr['low_close'] = (df['low'] - df['close'].shift()).abs()
        tr['tr'] = tr.max(axis=1)
        atr = tr['tr'].rolling(window=period).mean()
        plus_di = 100 * (plus_dm.rolling(window=period).sum() / atr)
        minus_di = 100 * (minus_dm.rolling(window=period).sum() / atr)
        dx = (abs(plus_di - minus_di) / (plus_di + minus_di)) * 100
        adx = dx.rolling(window=period).mean().iloc[-1]
        return adx
    raise ValueError(f"Unsupported indicator {indicator}")

def _normalize_direction(direction: str) -> str:
    d = (direction or "").strip().lower()
    if d in ("buy", "long"):
        return "long"
    if d in ("sell", "short"):
        return "short"
    return d


def technical_filter(symbol, direction, config, *, return_meta: bool = False):
    """Score-based technical filter.

    Rationale:
    - A single hard-gate filter for all strategies tends to become contradictory
      (trend-following vs mean-reversion). Scoring keeps flexibility.

    Returns:
      - bool when return_meta=False
      - (bool, meta_dict) when return_meta=True
    """

    tf = config.get("timeframe", "H1")
    inds = config.get("indicators") or {}
    scoring = config.get("scoring") or {}

    direction = _normalize_direction(direction)
    if direction not in ("long", "short"):
        out = (False, {"error": f"bad_direction:{direction}"})
        return out if return_meta else out[0]

    # Scoring policy
    min_points = int(scoring.get("min_points", 4))
    must_have = scoring.get("must_have") or []
    if not isinstance(must_have, list):
        must_have = [str(must_have)]

    points = 0
    checks = {}

    def _set(name: str, ok: bool, detail=None, weight: int = 1):
        nonlocal points
        checks[name] = {"ok": bool(ok), "detail": detail, "weight": int(weight)}
        if ok:
            points += int(weight)

    # --- Indicators (best-effort). Any exception => fail-safe block.
    try:
        # ADX strength (trend quality)
        adx_cfg = inds.get("ADX") or {}
        adx_val = get_indicator(symbol, tf, "ADX", {"period": adx_cfg.get("period", 14)})
        adx_ok = (adx_val is not None) and (float(adx_val) >= float(adx_cfg.get("min_strength", 20)))
        _set("adx_strength", adx_ok, {"adx": float(adx_val) if adx_val is not None else None, "min": float(adx_cfg.get("min_strength", 20))}, weight=int(scoring.get("w_adx", 1)))

        # EMA trend alignment
        ema_cfg = inds.get("EMA") or {}
        ema_fast = get_indicator(symbol, tf, "EMA", {"period": ema_cfg.get("fast", 20)})
        ema_slow = get_indicator(symbol, tf, "EMA", {"period": ema_cfg.get("slow", 50)})
        ema_ok = (ema_fast is not None and ema_slow is not None and ((ema_fast > ema_slow) if direction == "long" else (ema_fast < ema_slow)))
        _set("ema_trend", ema_ok, {"ema_fast": float(ema_fast) if ema_fast is not None else None, "ema_slow": float(ema_slow) if ema_slow is not None else None}, weight=int(scoring.get("w_ema", 2)))

        # SMA200 bias (long-term)
        sma_cfg = inds.get("SMA200") or {}
        sma200 = get_indicator(symbol, "D1", "SMA", {"period": sma_cfg.get("period", 200)})
        # Use the latest close (tf) as price proxy (not EMA)
        tf_map = {"M5": mt5.TIMEFRAME_M5, "M15": mt5.TIMEFRAME_M15, "H1": mt5.TIMEFRAME_H1, "D1": mt5.TIMEFRAME_D1}
        tf_enum = tf_map.get(tf)
        price = None
        if tf_enum is not None:
            rates = mt5.copy_rates_from_pos(symbol, tf_enum, 0, 5)
            if rates is not None and len(rates) > 0:
                price = float(pd.DataFrame(rates)["close"].iloc[-1])
        sma_ok = (price is not None and sma200 is not None and ((price > sma200) if direction == "long" else (price < sma200)))
        _set("sma200_bias", sma_ok, {"price": price, "sma200": float(sma200) if sma200 is not None else None}, weight=int(scoring.get("w_sma200", 2)))

        # MACD momentum
        macd_cfg = inds.get("MACD") or {}
        macd_line, signal_line = get_indicator(symbol, tf, "MACD", {"fast": macd_cfg.get("fast", 12), "slow": macd_cfg.get("slow", 26), "signal": macd_cfg.get("signal", 9)})
        min_tr = float(macd_cfg.get("min_trend", 0) or 0)
        macd_ok = False
        if macd_line is not None and signal_line is not None:
            macd_ok = (macd_line > signal_line and macd_line > min_tr) if direction == "long" else (macd_line < signal_line and macd_line < -abs(min_tr))
        _set("macd_momentum", macd_ok, {"macd": float(macd_line) if macd_line is not None else None, "signal": float(signal_line) if signal_line is not None else None, "min": min_tr}, weight=int(scoring.get("w_macd", 1)))

        # RSI extreme (mean-reversion style) — optional points, never mandatory.
        rsi_cfg = inds.get("RSI") or {}
        rsi = get_indicator(symbol, tf, "RSI", {"period": rsi_cfg.get("period", 14)})
        os_ = float(rsi_cfg.get("oversold", 30))
        ob_ = float(rsi_cfg.get("overbought", 70))
        rsi_ok = False
        if rsi is not None:
            rsi_ok = (float(rsi) <= os_) if direction == "long" else (float(rsi) >= ob_)
        _set("rsi_extreme", rsi_ok, {"rsi": float(rsi) if rsi is not None else None, "oversold": os_, "overbought": ob_}, weight=int(scoring.get("w_rsi", 1)))

        # Stochastic extreme + cross — optional points.
        st_cfg = inds.get("Stochastic") or {}
        stoch_k, stoch_d = get_indicator(symbol, tf, "Stochastic", {"k_period": st_cfg.get("k_period", 14), "d_period": st_cfg.get("d_period", 3)})
        st_os = float(st_cfg.get("oversold", 20))
        st_ob = float(st_cfg.get("overbought", 80))
        st_ok = False
        if stoch_k is not None and stoch_d is not None:
            st_ok = (float(stoch_k) < st_os and float(stoch_k) > float(stoch_d)) if direction == "long" else (float(stoch_k) > st_ob and float(stoch_k) < float(stoch_d))
        _set("stoch_extreme", st_ok, {"k": float(stoch_k) if stoch_k is not None else None, "d": float(stoch_d) if stoch_d is not None else None, "oversold": st_os, "overbought": st_ob}, weight=int(scoring.get("w_stoch", 1)))

        # ATR presence (data sanity)
        atr_cfg = inds.get("ATR") or {}
        atr_v = get_indicator(symbol, tf, "ATR", {"period": atr_cfg.get("period", 14)})
        atr_ok = (atr_v is not None) and (float(atr_v) > 0)
        _set("atr_present", atr_ok, {"atr": float(atr_v) if atr_v is not None else None}, weight=int(scoring.get("w_atr", 1)))

        # Bollinger extreme — optional points.
        bb_cfg = inds.get("Bollinger") or {}
        bb_period = int(bb_cfg.get("period", 20))
        bb_dev = float(bb_cfg.get("dev", 2))
        rates = mt5.copy_rates_from_pos(symbol, tf_map.get(tf, mt5.TIMEFRAME_H1), 0, 500)
        close_series = pd.DataFrame(rates)["close"] if rates is not None and len(rates) else None
        bb_ok = False
        if close_series is not None and len(close_series) >= bb_period + 5:
            ma = close_series.rolling(window=bb_period).mean()
            std = close_series.rolling(window=bb_period).std()
            upper = ma + bb_dev * std
            lower = ma - bb_dev * std
            price_latest = float(close_series.iloc[-1])
            bb_ok = (price_latest <= float(lower.iloc[-1])) if direction == "long" else (price_latest >= float(upper.iloc[-1]))
        _set("bb_extreme", bb_ok, None, weight=int(scoring.get("w_bb", 1)))

    except Exception as e:
        out = (False, {"error": f"indicator_error:{e}", "checks": checks, "points": points})
        return out if return_meta else out[0]

    # Enforce must-have checks if any
    must_failed = []
    for k in must_have:
        if k not in checks or not checks[k]["ok"]:
            must_failed.append(k)

    ok = (len(must_failed) == 0) and (points >= min_points)
    meta = {"points": points, "min_points": min_points, "must_failed": must_failed, "checks": checks}

    out = (ok, meta)
    return out if return_meta else out[0]

if __name__ == "__main__":
    import json, sys
    cfg_path = "C:/Users/svmal/clawd/mt5_brain_config.json"
    with open(cfg_path, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    symbol = sys.argv[1] if len(sys.argv) > 1 else "EURUSD"
    direction = sys.argv[2] if len(sys.argv) > 2 else "long"
    ok = technical_filter(symbol, direction, cfg["technical_filters"])
    print("PASS" if ok else "FAIL")
