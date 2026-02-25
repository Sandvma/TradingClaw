import json
import os
from datetime import datetime, timezone

import MetaTrader5 as mt5

ROOT = os.path.dirname(__file__)
LOG_DIR = os.path.join(ROOT, "logs")
OUT_PATH = os.path.join(LOG_DIR, "market_pulse.json")
TV_PATH = os.path.join(LOG_DIR, "tradingview_pulse.json")

TF_MAP = {
    "M5": mt5.TIMEFRAME_M5,
    "M15": mt5.TIMEFRAME_M15,
    "H1": mt5.TIMEFRAME_H1,
}


def now_iso():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _ret(symbol: str, tf: str, bars: int) -> float | None:
    rates = mt5.copy_rates_from_pos(symbol, TF_MAP[tf], 0, bars)
    if rates is None or len(rates) < 3:
        return None
    c0 = float(rates[-2]["close"])  # last closed bar
    c1 = float(rates[-bars]["close"])  # older
    if c1 == 0:
        return None
    return (c0 / c1) - 1.0


def _atr(symbol: str, tf: str, period: int = 14, bars: int = 200) -> float | None:
    rates = mt5.copy_rates_from_pos(symbol, TF_MAP[tf], 0, bars)
    if rates is None or len(rates) < period + 2:
        return None
    trs = []
    for i in range(1, len(rates)):
        hi = float(rates[i]["high"])
        lo = float(rates[i]["low"])
        prev_close = float(rates[i - 1]["close"])
        tr = max(hi - lo, abs(hi - prev_close), abs(lo - prev_close))
        trs.append(tr)
    if len(trs) < period:
        return None
    return sum(trs[-period:]) / period


def _spread_info(symbol: str) -> dict:
    """Return spread microstructure info from current tick.

    Output keys: spread, spread_pts, bid, ask, point
    """
    info = mt5.symbol_info(symbol)
    tick = mt5.symbol_info_tick(symbol)
    if info is None or tick is None:
        return {"spread": None, "spread_pts": None, "bid": None, "ask": None, "point": None}

    bid = float(getattr(tick, "bid", 0.0) or 0.0)
    ask = float(getattr(tick, "ask", 0.0) or 0.0)
    point = float(getattr(info, "point", 0.0) or 0.0)

    spread = (ask - bid) if (bid > 0 and ask > 0) else None
    spread_pts = (spread / point) if (spread is not None and point > 0) else None

    return {"spread": spread, "spread_pts": spread_pts, "bid": bid, "ask": ask, "point": point}


def _parse_iso_z(ts: str) -> datetime | None:
    try:
        if not ts:
            return None
        s = ts.strip().replace("Z", "+00:00")
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def _load_tradingview_pulse(max_age_minutes: int = 180) -> tuple[dict | None, str | None]:
    """Optional secondary macro pulse snapshot.

    Returns: (obj, warning)

    Expected schema: logs/tradingview_pulse.json
    {
      ts, source, symbols: { DXY: {last, change, change_pct}, VIX: {...} }
    }
    """
    if not os.path.exists(TV_PATH):
        return None, "tradingview_missing"

    try:
        with open(TV_PATH, "r", encoding="utf-8") as f:
            obj = json.load(f)

        if not isinstance(obj, dict):
            return None, "tradingview_bad_json"
        # Some runs may write a placeholder payload (e.g., capture not executed).
        # Treat that as a missing/disabled TradingView feed, not a schema error.
        if ("captured" in obj and obj.get("captured") is False) or ("data" in obj and obj.get("data") is None):
            return None, "tradingview_not_captured"
        if "symbols" not in obj or not isinstance(obj.get("symbols"), dict):
            return None, "tradingview_missing_symbols"

        dt = _parse_iso_z(obj.get("ts"))
        if not dt:
            return None, "tradingview_bad_ts"
        age_min = (datetime.now(timezone.utc) - dt).total_seconds() / 60.0
        if age_min > max_age_minutes:
            return None, f"tradingview_stale_{int(age_min)}m"

        # normalize unicode minus + coerce numeric
        for sym in ("DXY", "VIX"):
            if sym in obj["symbols"] and isinstance(obj["symbols"][sym], dict):
                for k in ("last", "change", "change_pct"):
                    v = obj["symbols"][sym].get(k)
                    if isinstance(v, str):
                        v = v.replace("−", "-")
                        try:
                            obj["symbols"][sym][k] = float(v.replace("%", ""))
                        except Exception:
                            obj["symbols"][sym][k] = None

        return obj, None
    except Exception:
        return None, "tradingview_load_failed"


def classify_risk(p: dict) -> tuple[str, str, float]:
    """Return (risk_mode, source, confidence).

    Sources:
      - indices_gold (best)
      - crypto_gold
      - vix
      - neutral
    """
    idx = []
    for k in ("US30", "USTEC", "US500"):
        v = p.get("rets", {}).get(k)
        if v is not None:
            idx.append(v)

    gold = p.get("rets", {}).get("XAUUSD")
    btc = p.get("rets", {}).get("BTCUSD")
    eth = p.get("rets", {}).get("ETHUSD")

    tv_vix = (
        (p.get("tradingview") or {})
        .get("symbols", {})
        .get("VIX", {})
        .get("change_pct")
    )

    if gold is not None and len(idx) >= 2:
        idx_avg = sum(idx) / len(idx)
        if idx_avg < -0.002 and gold > 0.001:
            return "risk_off", "indices_gold", 0.9
        if idx_avg > 0.002 and gold < -0.001:
            return "risk_on", "indices_gold", 0.9
        return "neutral", "indices_gold", 0.7

    if gold is not None:
        crypto = [v for v in (btc, eth) if v is not None]
        if len(crypto) >= 1:
            crypto_avg = sum(crypto) / len(crypto)
            if crypto_avg < -0.004 and gold > 0.001:
                return "risk_off", "crypto_gold", 0.6
            if crypto_avg > 0.004 and gold < -0.001:
                return "risk_on", "crypto_gold", 0.6
            return "neutral", "crypto_gold", 0.4

    # Last fallback: VIX direction (TradingView; often delayed)
    if isinstance(tv_vix, (int, float)):
        if tv_vix >= 1.0:
            return "risk_off", "vix", 0.3
        if tv_vix <= -1.0:
            return "risk_on", "vix", 0.3
        return "neutral", "vix", 0.2

    return "neutral", "neutral", 0.1


def classify_usd_bias(p: dict) -> tuple[str, str, float]:
    """Return (usd_bias, source, confidence)."""
    eur = p.get("rets", {}).get("EURUSD")
    gbp = p.get("rets", {}).get("GBPUSD")
    jpy = p.get("rets", {}).get("USDJPY")

    tv_dxy = (
        (p.get("tradingview") or {})
        .get("symbols", {})
        .get("DXY", {})
        .get("change_pct")
    )

    score = 0
    seen = 0
    if eur is not None:
        seen += 1
        score += 1 if eur < -0.001 else (-1 if eur > 0.001 else 0)
    if gbp is not None:
        seen += 1
        score += 1 if gbp < -0.001 else (-1 if gbp > 0.001 else 0)
    if jpy is not None:
        seen += 1
        score += 1 if jpy > 0.001 else (-1 if jpy < -0.001 else 0)

    if score >= 2:
        return "bullish", "fx_basket", 0.9 if seen == 3 else 0.7
    if score <= -2:
        return "bearish", "fx_basket", 0.9 if seen == 3 else 0.7

    # Fallback: DXY direction (TradingView; can be delayed)
    if isinstance(tv_dxy, (int, float)):
        if tv_dxy >= 0.05:
            return "bullish", "dxy", 0.4
        if tv_dxy <= -0.05:
            return "bearish", "dxy", 0.4
        return "neutral", "dxy", 0.25

    return "neutral", "neutral", 0.1


def classify_stress(p: dict) -> tuple[str, str, float, list[str]]:
    """Return (stress_mode, source, confidence, reasons).

    Goal: detect liquidity/forced-selling regimes where correlations flip ("sell what you can").

    Modes:
      - normal
      - deleveraging

    Note: We intentionally bias toward early detection (false positives) rather than missing a stress event.
    """
    reasons: list[str] = []

    rets = p.get("rets") or {}
    micro = p.get("micro") or {}

    # breadth across indices
    idx_keys = ["US30", "US500", "USTEC", "DE40", "UK100", "STOXX50"]
    idx = [rets.get(k) for k in idx_keys if isinstance(rets.get(k), (int, float))]

    gold = rets.get("XAUUSD")
    silver = rets.get("XAGUSD")
    crypto = [rets.get("BTCUSD"), rets.get("ETHUSD")]
    crypto = [v for v in crypto if isinstance(v, (int, float))]

    tv_vix = (
        (p.get("tradingview") or {})
        .get("symbols", {})
        .get("VIX", {})
        .get("change_pct")
    )

    idx_avg = (sum(idx) / len(idx)) if idx else None
    crypto_avg = (sum(crypto) / len(crypto)) if crypto else None

    # Trigger A: VIX spike (proxy for volatility/liquidity stress)
    if isinstance(tv_vix, (int, float)) and tv_vix >= 5.0:
        reasons.append(f"vix_spike_{tv_vix:.2f}%")

    # Trigger B: cross-asset synchronous selloff
    if isinstance(idx_avg, (int, float)) and idx_avg <= -0.01:
        reasons.append(f"indices_down_{idx_avg*100:.2f}%")
    if isinstance(crypto_avg, (int, float)) and crypto_avg <= -0.03:
        reasons.append(f"crypto_down_{crypto_avg*100:.2f}%")
    if isinstance(gold, (int, float)) and gold <= -0.03:
        reasons.append(f"gold_down_{gold*100:.2f}%")
    if isinstance(silver, (int, float)) and silver <= -0.05:
        reasons.append(f"silver_down_{silver*100:.2f}%")

    # Trigger C: silver liquidity stress (spread relative to ATR)
    try:
        xag = micro.get("XAGUSD") or {}
        so = xag.get("spread_over_atr_m15")
        if isinstance(so, (int, float)) and so >= 0.25:
            reasons.append(f"silver_spread_stress_{so:.2f}")
    except Exception:
        pass

    # Decide
    # Deleveraging if:
    # - VIX spike + (crypto or indices down hard)
    # - OR (gold/silver + crypto down hard)
    # - OR silver spread stress combined with indices/crypto down
    if reasons:
        vix_spike = any(r.startswith("vix_spike") for r in reasons)
        idx_down = any(r.startswith("indices_down") for r in reasons)
        crypto_down = any(r.startswith("crypto_down") for r in reasons)
        gold_down = any(r.startswith("gold_down") for r in reasons)
        silver_down = any(r.startswith("silver_down") for r in reasons)
        silver_spread = any(r.startswith("silver_spread_stress") for r in reasons)

        if (vix_spike and (idx_down or crypto_down)) or ((gold_down or silver_down) and crypto_down) or (silver_spread and (idx_down or crypto_down)):
            # confidence heuristic
            conf = 0.6
            if vix_spike:
                conf += 0.2
            if idx_down and crypto_down:
                conf += 0.1
            if gold_down:
                conf += 0.1
            if silver_down:
                conf += 0.1
            if silver_spread:
                conf += 0.1
            conf = min(0.95, conf)
            src = "vix" if vix_spike else ("micro" if silver_spread else "cross_asset")
            return "deleveraging", src, conf, reasons

    return "normal", "normal", 0.3, []


def main():
    os.makedirs(LOG_DIR, exist_ok=True)

    if not mt5.initialize():
        obj = {"ts": now_iso(), "error": "mt5_init_failed", "last_error": mt5.last_error()}
    else:
        try:
            symbols = [
                # FX
                "EURUSD", "GBPUSD", "USDJPY",
                # Metals
                "XAUUSD", "XAGUSD",
                # Energy
                "XTIUSD", "XBRUSD",
                # Indices (broker symbols)
                "US30", "US500", "USTEC", "DE40", "UK100", "STOXX50",
                # Crypto
                "BTCUSD", "ETHUSD",
            ]
            rets = {}
            for s in symbols:
                r = _ret(s, "H1", 12)  # ~12 hours context
                rets[s] = r

            warnings = []
            tv, tv_warn = _load_tradingview_pulse(max_age_minutes=180)
            if tv_warn:
                warnings.append(tv_warn)

            missing = [k for k, v in rets.items() if v is None]
            # Microstructure snapshot (spread + ATR) for stress detection.
            micro = {}
            for sym in ("XAGUSD", "XAUUSD", "US500", "USTEC"):
                sp = _spread_info(sym)
                a15 = _atr(sym, "M15", period=14, bars=200)
                so = None
                try:
                    if sp.get("spread") and a15 and a15 > 0:
                        so = float(sp["spread"]) / float(a15)
                except Exception:
                    so = None
                micro[sym] = {
                    **sp,
                    "atr_m15": a15,
                    "spread_over_atr_m15": so,
                }

            obj = {
                "ts": now_iso(),
                "horizon": "H1x12",
                "rets": rets,
                "missing": missing,
                "tradingview": tv,
                "warnings": warnings,
                "micro": micro,
            }

            risk_mode, risk_src, risk_conf = classify_risk(obj)
            usd_bias, usd_src, usd_conf = classify_usd_bias(obj)
            stress_mode, stress_src, stress_conf, stress_reasons = classify_stress(obj)

            obj["risk_mode"] = risk_mode
            obj["risk_mode_source"] = risk_src
            obj["risk_mode_conf"] = risk_conf

            obj["usd_bias"] = usd_bias
            obj["usd_bias_source"] = usd_src
            obj["usd_bias_conf"] = usd_conf

            obj["stress_mode"] = stress_mode
            obj["stress_source"] = stress_src
            obj["stress_conf"] = stress_conf
            obj["stress_reasons"] = stress_reasons
        finally:
            mt5.shutdown()

    tmp = OUT_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    os.replace(tmp, OUT_PATH)

    print(f"WROTE {OUT_PATH} risk_mode={obj.get('risk_mode')} usd_bias={obj.get('usd_bias')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
