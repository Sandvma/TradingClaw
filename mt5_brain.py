import json
import os
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

import MetaTrader5 as mt5

# Local brain that connects directly to MT5 for data and sends orders to the bridge.
# - mode=shadow: do everything except send /order
# - mode=live:   send /order

ROOT = os.path.dirname(__file__)
CFG_PATH = os.path.join(ROOT, "mt5_brain_config.json")
LOG_DIR = os.path.join(ROOT, "logs")
BRAIN_LOG = os.path.join(LOG_DIR, "mt5_brain.jsonl")

MT5_PATH = os.environ.get("MT5_PATH", "")
LOGIN = os.environ.get("MT5_LOGIN")
PASSWORD = os.environ.get("MT5_PASSWORD")
SERVER = os.environ.get("MT5_SERVER")

BRIDGE_URL = f"http://{os.environ.get('MT5_BRIDGE_HOST','127.0.0.1')}:{os.environ.get('MT5_BRIDGE_PORT','8787')}"
TOKEN_PATH = os.path.join(ROOT, "mt5_bridge_token.txt")

TF_MAP = {
    "M1": mt5.TIMEFRAME_M1,
    "M5": mt5.TIMEFRAME_M5,
    "M15": mt5.TIMEFRAME_M15,
    "H1": mt5.TIMEFRAME_H1,
    "H4": mt5.TIMEFRAME_H4,
    "D1": mt5.TIMEFRAME_D1,
}

INDEX_SYMBOLS = ("US30", "US500", "USTEC", "DE40", "UK100", "STOXX50")
CRYPTO_SYMBOLS = ("BTCUSD", "ETHUSD")
ENERGY_SYMBOLS = ("XTIUSD", "XBRUSD")


def ensure_dirs():
    os.makedirs(LOG_DIR, exist_ok=True)


def log(kind: str, payload: dict):
    ensure_dirs()
    rec = {
        "ts": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "kind": kind,
        **payload,
    }
    with open(BRAIN_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def load_cfg() -> dict:
    with open(CFG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def mt5_init() -> bool:
    # Prefer existing terminal session. If that fails, login explicitly.
    if mt5.initialize(path=MT5_PATH or None):
        return True
    if LOGIN and PASSWORD and SERVER:
        return mt5.initialize(path=MT5_PATH or None, login=int(LOGIN), password=PASSWORD, server=SERVER)
    return False


def mt5_shutdown():
    try:
        mt5.shutdown()
    except Exception:
        pass


def now_local_hhmm() -> str:
    return datetime.now().strftime("%H:%M")


def hhmm_in_range(hhmm: str, start: str, end: str) -> bool:
    """Return True if hhmm is within [start,end] in local time.

    Supports windows that cross midnight (e.g., 18:00–03:30).

    Assumes zero-padded HH:MM strings.
    """
    if not (hhmm and start and end):
        return False
    if start <= end:
        return start <= hhmm <= end
    # crosses midnight
    return (hhmm >= start) or (hhmm <= end)


def in_window(hhmm: str, windows: List[List[str]]) -> bool:
    # windows = [[start,end], ...] in local time
    for start, end in windows:
        if hhmm_in_range(hhmm, start, end):
            return True
    return False


def load_market_context() -> dict:
    """Load logs/market_context.json if present.

    Context is built from calendar + rules.

    Guardrail: if the context file is for a different date than today (local),
    ignore it to avoid blocking trades with stale macro windows.

    Note: staleness-by-age is handled in main_loop (failsafe policy).
    """
    try:
        path = os.path.join(LOG_DIR, "market_context.json")
        if not os.path.exists(path):
            return {"events": []}
        with open(path, "r", encoding="utf-8") as f:
            obj = json.load(f)
        if isinstance(obj, dict):
            file_date = str(obj.get("date") or "").strip()
            try:
                from zoneinfo import ZoneInfo
                today = datetime.now(ZoneInfo("America/Costa_Rica")).date().isoformat()
            except Exception:
                today = datetime.now().strftime("%Y-%m-%d")
            if file_date and file_date != today:
                # stale context: keep metadata so failsafes can trigger appropriately.
                return {
                    "events": [],
                    "source": obj.get("source"),
                    "date": file_date,
                    "fetch_ok": False,
                    "stale": True,
                }
            return obj
        return {"events": []}
    except Exception:
        return {"events": []}


def load_market_pulse() -> dict:
    """Load logs/market_pulse.json if present (risk_mode/usd_bias + confidence + warnings).

    Robustness guardrail:
    - If the file is missing or stale, return an object that forces `pulse_caution()`.
    """
    try:
        path = os.path.join(LOG_DIR, "market_pulse.json")
        if not os.path.exists(path):
            return {"warnings": ["pulse_missing"]}

        # Staleness: if Clawdbot/crons are down, pulse may stop updating.
        try:
            age_s = time.time() - os.path.getmtime(path)
        except Exception:
            age_s = None

        with open(path, "r", encoding="utf-8") as f:
            obj = json.load(f)
        if not isinstance(obj, dict):
            return {"warnings": ["pulse_bad_format"]}

        # Attach age for downstream gating.
        if isinstance(age_s, (int, float)):
            obj["_age_s"] = int(age_s)

        # If pulse is older than ~30 minutes, force caution (soft).
        # NOTE: hard-block threshold is enforced in the main loop via cfg.pulse.stale_block_s.
        if isinstance(age_s, (int, float)) and age_s > 30 * 60:
            warnings = obj.get("warnings") or []
            if not isinstance(warnings, list):
                warnings = [str(warnings)]
            warnings = warnings + [f"pulse_stale_age_s_{int(age_s)}"]
            obj["warnings"] = warnings

        return obj
    except Exception:
        return {"warnings": ["pulse_load_error"]}


def get_bridge_state() -> Optional[dict]:
    """Fetch bridge /status once per loop to avoid spamming /order when disarmed/kill_switch.

    Returns the `state` object or None if unreachable.
    """
    try:
        import urllib.request

        with open(TOKEN_PATH, "r", encoding="utf-8") as f:
            tok = f.read().strip()
        req = urllib.request.Request(BRIDGE_URL + "/status", headers={"Authorization": "Bearer " + tok})
        raw = urllib.request.urlopen(req, timeout=5).read().decode("utf-8")
        obj = json.loads(raw)
        st = obj.get("state") or {}
        return st if isinstance(st, dict) else {}
    except Exception:
        return None


def pulse_caution(pulse: dict) -> Tuple[bool, List[str]]:
    """Derive a conservative/caution mode from market_pulse.

    Goal: avoid acting on stale/weak/partial signals.

    Triggers:
      - any `warnings` entry (especially tradingview_*)
      - low confidence on risk/usd (<0.5)
      - missing pulse object
    """
    reasons: List[str] = []
    if not pulse:
        return True, ["pulse_missing"]

    warnings = pulse.get("warnings") or []
    if isinstance(warnings, list) and warnings:
        # keep them but cap size
        reasons.extend([str(w) for w in warnings[:5]])

    def _f(v) -> Optional[float]:
        try:
            return float(v)
        except Exception:
            return None

    rconf = _f(pulse.get("risk_mode_conf"))
    uconf = _f(pulse.get("usd_bias_conf"))

    if rconf is not None and rconf < 0.5:
        reasons.append(f"risk_conf_low_{rconf:.2f}")
    if uconf is not None and uconf < 0.5:
        reasons.append(f"usd_conf_low_{uconf:.2f}")

    # If TradingView is present but delayed, don't overreact; but any warning already captures staleness.
    caution = len(reasons) > 0
    return caution, reasons


def symbol_currencies(symbol: str) -> List[str]:
    # Map symbol to affected currencies for event filtering.
    if symbol in ("XAUUSD", "XAGUSD", "XTIUSD", "XBRUSD", "BTCUSD", "ETHUSD", "US30", "US500", "USTEC"):
        return ["USD"]
    if symbol in ("DE40", "STOXX50"):
        return ["EUR"]
    if symbol == "UK100":
        return ["GBP"]
    if len(symbol) == 6 and symbol.isalpha():
        return [symbol[:3], symbol[3:]]
    return []


def macro_allows_fx(symbol: str, side: str, usd_bias: str, usd_bias_conf: float, min_conf: float = 0.7) -> Tuple[bool, str]:
    """Hard gate for FX trades when USD bias is high-confidence.

    Rationale: avoid taking high-quality micro signals *against* strong macro USD drift.

    Only applies when usd_bias_conf >= min_conf.
    """
    try:
        conf = float(usd_bias_conf)
    except Exception:
        conf = 0.0

    if conf < min_conf:
        return True, "usd_bias_conf_low"

    if usd_bias not in ("bullish", "bearish"):
        return True, "usd_bias_neutral"

    if not (len(symbol) == 6 and symbol.isalpha()):
        return True, "not_fx"

    # Map: what direction is USD-strength-consistent for this pair?
    if symbol in ("EURUSD", "GBPUSD", "AUDUSD", "NZDUSD"):
        # USD bullish => pair tends to go down => sell
        want = "sell" if usd_bias == "bullish" else "buy"
    elif symbol in ("USDCAD", "USDCHF", "USDJPY"):
        # USD bullish => pair tends to go up => buy
        want = "buy" if usd_bias == "bullish" else "sell"
    else:
        # Crosses: don't gate here.
        return True, "pair_not_gated"

    if side != want:
        return False, f"macro_blocks_{usd_bias}_want_{want}"

    return True, "macro_ok"


def is_fx(symbol: str) -> bool:
    return len(symbol) == 6 and symbol.isalpha()


def is_crypto(symbol: str) -> bool:
    return symbol in CRYPTO_SYMBOLS


def is_jpy_pair(symbol: str) -> bool:
    # Any FX pair that includes JPY (USDJPY, EURJPY, GBPJPY, etc.).
    if not is_fx(symbol):
        return False
    ccys = symbol_currencies(symbol)
    return ("JPY" in ccys)


def is_index(symbol: str) -> bool:
    return symbol in INDEX_SYMBOLS


def cluster_of_symbol(symbol: str) -> str:
    # Clusters are used to prevent stacking correlated exposures.
    if symbol in CRYPTO_SYMBOLS:
        return "CRYPTO"
    if symbol in ENERGY_SYMBOLS:
        return "ENERGY"
    if symbol in ("XAUUSD", "XAGUSD"):
        return "METALS"
    if is_index(symbol):
        if symbol in ("US30", "US500", "USTEC"):
            return "IDX_US"
        if symbol in ("DE40", "STOXX50"):
            return "IDX_EU"
        if symbol == "UK100":
            return "IDX_UK"
        return "IDX_OTHER"
    if is_fx(symbol):
        if "JPY" in symbol:
            return "FX_JPY"
        if "USD" in symbol:
            return "FX_USD"
        return "FX_OTHER"
    return "OTHER"


def _spread_price(tk) -> Optional[float]:
    try:
        bid = float(getattr(tk, "bid", 0.0) or 0.0)
        ask = float(getattr(tk, "ask", 0.0) or 0.0)
        if bid <= 0 or ask <= 0:
            return None
        return ask - bid
    except Exception:
        return None


def _atr_price(symbol: str, tf_entry: str, period: int = 14) -> Optional[float]:
    r = get_rates(symbol, tf_entry, 200)
    a = atr(r, period) if r is not None else None
    try:
        return float(a) if a is not None else None
    except Exception:
        return None


def score_candidate(symbol: str, tf_entry: str, tk, sig: dict, strat: str) -> Tuple[float, dict]:
    """Score candidate for selection.

    Primary objective: prefer symbols where spread is small relative to typical movement (ATR).

    Returns: (score, meta)
      - higher score is better
    """
    sp = _spread_price(tk)
    a = _atr_price(symbol, tf_entry)
    if sp is None or sp <= 0 or a is None or a <= 0:
        return 0.0, {"spread": sp, "atr": a, "method": "insufficient_data"}

    ratio = a / sp

    # Small bonus for larger breakout/sweep magnitude when available.
    bonus = 0.0
    try:
        if strat == "breakout_london_asia_range" and "range_hi" in sig and "range_lo" in sig:
            rng = abs(float(sig["range_hi"]) - float(sig["range_lo"]))
            bonus = min(0.25, rng / max(1e-9, a) * 0.05)
    except Exception:
        bonus = 0.0

    return float(ratio + bonus), {"spread": sp, "atr": a, "method": "atr_over_spread", "bonus": bonus}


def context_restriction(symbol: str, hhmm: str, ctx: dict) -> str:
    """Return restriction mode for this symbol at current time:

    - "block": do not open new trades (high impact block window)
    - "sensitive": post-high-impact cooldown (treat as higher-risk)
    - "soft": medium/low impact window (no block; apply soft guardrails)
    - "normal": no restriction
    """
    ccys = set(symbol_currencies(symbol))
    events = ctx.get("events") or []
    for ev in events:
        ccy = (ev.get("ccy") or "").upper().strip()
        if not ccy or ccy not in ccys:
            continue
        win = ev.get("windows") or {}
        block = win.get("block")
        sensitive = win.get("sensitive")
        soft = win.get("soft")

        if isinstance(block, list) and len(block) == 2 and hhmm_in_range(hhmm, block[0], block[1]):
            return "block"
        if isinstance(sensitive, list) and len(sensitive) == 2 and hhmm_in_range(hhmm, sensitive[0], sensitive[1]):
            return "sensitive"
        if isinstance(soft, list) and len(soft) == 2 and hhmm_in_range(hhmm, soft[0], soft[1]):
            return "soft"

    return "normal"


def atr(rates, period: int = 14) -> Optional[float]:
    if rates is None or len(rates) < period + 2:
        return None
    trs = []
    for i in range(1, len(rates)):
        hi = rates[i]["high"]
        lo = rates[i]["low"]
        prev_close = rates[i-1]["close"]
        tr = max(hi - lo, abs(hi - prev_close), abs(lo - prev_close))
        trs.append(tr)
    if len(trs) < period:
        return None
    return sum(trs[-period:]) / period


def ema(values: List[float], period: int) -> Optional[float]:
    if len(values) < period:
        return None
    k = 2 / (period + 1)
    e = values[0]
    for v in values[1:]:
        e = v * k + e * (1 - k)
    return e


def get_rates(symbol: str, tf: str, n: int = 200):
    timeframe = TF_MAP[tf]
    rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, n)
    return rates


def get_tick(symbol: str):
    return mt5.symbol_info_tick(symbol)


def classify_regime(symbol: str, tf_context: str) -> str:
    """Classify regime as trend/range.

    Uses EMA separation normalized by price:
      sep = |EMA20-EMA50| / price

    Threshold is configurable via mt5_brain_config.json:
      regime.sep_threshold_default
      regime.sep_threshold_by_symbol
    """
    rates = get_rates(symbol, tf_context, 200)
    if rates is None or len(rates) < 60:
        return "unknown"

    closes = [float(r["close"]) for r in rates]
    e20 = ema(closes[-40:], 20)
    e50 = ema(closes[-80:], 50)
    if e20 is None or e50 is None:
        return "unknown"

    # trend if EMAs separated
    price = float(closes[-2] if len(closes) >= 2 else closes[-1])
    sep = abs(e20 - e50) / max(1e-9, price)

    cfg = load_cfg()
    reg_cfg = (cfg.get("regime") or {}) if isinstance(cfg, dict) else {}
    thr_default = float(reg_cfg.get("sep_threshold_default", 0.0015))
    thr_map = reg_cfg.get("sep_threshold_by_symbol") or {}
    thr = float(thr_map.get(symbol, thr_default))

    return "trend" if sep > thr else "range"


def signal_meanrev_liquidity_sweep(symbol: str, tf_entry: str) -> Optional[dict]:
    """Mean reversion via liquidity sweep + rejection.

    Correctness notes:
    - Avoid fighting strong trends: only allow in 'range' regime (H1) by default.
    - Optional session window to avoid thin liquidity.
    """
    cfg = load_cfg()
    s_cfg = (cfg.get("strategies", {}).get("meanrev_liquidity_sweep", {}) or {})

    # session window (optional)
    win = s_cfg.get("session_window")
    if win:
        try:
            start, end = win[0], win[1]
        except Exception:
            start, end = None, None
        if start and end:
            now_hhmm = _hhmm_of_bar_local(int(time.time()))
            if not hhmm_in_range(now_hhmm, start, end):
                return None

    # regime filter (default ON)
    if s_cfg.get("require_range_regime", True):
        reg = classify_regime(symbol, "H1")
        if reg != "range":
            return None

    rates = get_rates(symbol, tf_entry, 160)
    if rates is None or len(rates) < 80:
        return None

    N = int(s_cfg.get("range_bars", 20))
    N = max(10, min(60, N))

    recent = rates[-(N + 2) : -2]
    hi = max(float(r["high"]) for r in recent)
    lo = min(float(r["low"]) for r in recent)
    last = rates[-2]  # last closed bar
    prev = rates[-3]

    # require meaningful sweep size vs ATR
    a = atr(rates[-(N + 60) :], 14)
    if a is None or a <= 0:
        return None
    min_sweep = float(s_cfg.get("min_sweep_atr", 0.10)) * a

    # sweep high then close back inside => sell
    if (float(last["high"]) - hi) >= min_sweep and float(last["close"]) < hi and float(prev["close"]) <= hi:
        return {"side": "sell", "reason": "sweep_high_reject", "range_hi": float(hi), "range_lo": float(lo), "atr": float(a)}
    # sweep low then close back inside => buy
    if (lo - float(last["low"])) >= min_sweep and float(last["close"]) > lo and float(prev["close"]) >= lo:
        return {"side": "buy", "reason": "sweep_low_reject", "range_hi": float(hi), "range_lo": float(lo), "atr": float(a)}
    return None


def signal_ny_pullback_trend(symbol: str, tf_context: str, tf_confirm: str, tf_entry: str) -> Optional[dict]:
    # Trend regime + pullback to EMA20 on M15 and break micro-structure on M5.
    # Correctness note: NY pullback should be constrained to a NY-session window (local CR).
    cfg = load_cfg()
    s_cfg = (cfg.get("strategies", {}).get("ny_pullback_trend", {}) or {})

    win = s_cfg.get("session_window") or ["07:30", "11:00"]
    try:
        start, end = win[0], win[1]
    except Exception:
        start, end = "07:30", "11:00"

    now_hhmm = _hhmm_of_bar_local(int(time.time()))
    if not _in_hhmm_range(now_hhmm, start, end):
        return None

    reg = classify_regime(symbol, tf_context)
    if reg != "trend":
        return None

    r15 = get_rates(symbol, tf_confirm, 200)
    r5 = get_rates(symbol, tf_entry, 200)
    if r15 is None or r5 is None or len(r15) < 60 or len(r5) < 60:
        return None

    closes15 = [float(r["close"]) for r in r15]
    e20 = ema(closes15[-40:], 20)
    if e20 is None:
        return None

    last15 = r15[-2]
    # pullback condition: close near EMA (configurable)
    dist_max = float(s_cfg.get("pullback_ema_dist_max", 0.001))
    if abs(float(last15["close"]) - e20) / max(1e-9, float(last15["close"])) > dist_max:
        return None

    # direction: based on EMA20 vs EMA50 on H1
    rH1 = get_rates(symbol, tf_context, 200)
    closesH1 = [float(r["close"]) for r in rH1] if rH1 is not None else []
    e20h = ema(closesH1[-60:], 20) if closesH1 else None
    e50h = ema(closesH1[-120:], 50) if closesH1 else None
    if e20h is None or e50h is None:
        return None
    bias = "buy" if e20h > e50h else "sell"

    # entry trigger on M5: break of last swing
    last5 = r5[-2]
    swing_n = int(s_cfg.get("swing_lookback_bars", 12))
    swing_n = max(8, min(30, swing_n))
    recent = r5[-(swing_n + 2):-2]
    swing_hi = max(r["high"] for r in recent)
    swing_lo = min(r["low"] for r in recent)

    if bias == "buy" and float(last5["close"]) > float(swing_hi):
        return {"side": "buy", "reason": "trend_pullback_break", "swing": float(swing_hi)}
    if bias == "sell" and float(last5["close"]) < float(swing_lo):
        return {"side": "sell", "reason": "trend_pullback_break", "swing": float(swing_lo)}
    return None


def signal_breakout_london_asia_range(symbol: str, tf_context: str, tf_entry: str) -> Optional[dict]:
    """London/Asia range breakout (M5).

    Correctness notes:
    - Constrain to a configured session window (local CR).
    - Avoid mixing days in range computation by using only today's bars.
    - Require some volatility expansion vs recent baseline to reduce false breaks.
    """
    cfg = load_cfg()
    s_cfg = (cfg.get("strategies", {}).get("breakout_london_asia_range", {}) or {})

    win = s_cfg.get("session_window") or ["18:00", "03:30"]  # Asia->early London (crosses midnight)
    try:
        start, end = win[0], win[1]
    except Exception:
        start, end = "18:00", "03:30"

    now_hhmm = _hhmm_of_bar_local(int(time.time()))

    if not hhmm_in_range(now_hhmm, start, end):
        return None

    r = get_rates(symbol, tf_entry, 600)
    if r is None or len(r) < 200:
        return None

    # Build bars for the *current session window* only.
    # Important: for windows that cross midnight (e.g., 18:00–03:30), the range spans two local dates.
    now_ymd = _local_ymd_of_bar(int(time.time()))

    # Determine the anchor date for the session start.
    crosses_midnight = bool(start > end)
    if crosses_midnight and (now_hhmm <= end):
        # We are after midnight but still inside the window => session started yesterday.
        y, m, d = now_ymd
        try:
            from datetime import date as _date, timedelta as _td
            ymd_start = (_date(y, m, d) - _td(days=1))
            session_start_ymd = (ymd_start.year, ymd_start.month, ymd_start.day)
        except Exception:
            session_start_ymd = now_ymd
    else:
        session_start_ymd = now_ymd

    # Session end date is start date (+1 day) if crossing midnight.
    if crosses_midnight:
        y, m, d = session_start_ymd
        try:
            from datetime import date as _date, timedelta as _td
            ymd_end = (_date(y, m, d) + _td(days=1))
            session_end_ymd = (ymd_end.year, ymd_end.month, ymd_end.day)
        except Exception:
            session_end_ymd = session_start_ymd
    else:
        session_end_ymd = session_start_ymd

    r_sess = []
    for b in r:
        ymd = _local_ymd_of_bar(b["time"])
        hh = _hhmm_of_bar_local(b["time"])
        if not hhmm_in_range(hh, start, end):
            continue
        # constrain to the current session dates (avoid mixing older days)
        if crosses_midnight:
            if ymd not in (session_start_ymd, session_end_ymd):
                continue
        else:
            if ymd != session_start_ymd:
                continue
        r_sess.append(b)

    if len(r_sess) < 120:
        return None

    lookback_bars = int(s_cfg.get("range_lookback_bars", 72))  # ~6h on M5
    lookback_bars = max(30, min(200, lookback_bars))

    # exclude last closed
    recent = r_sess[-(lookback_bars + 2) : -2]
    if len(recent) < 30:
        return None

    hi = max(float(x["high"]) for x in recent)
    lo = min(float(x["low"]) for x in recent)

    last = r_sess[-2]
    last_close = float(last["close"])

    # Vol expansion confirm (optional)
    a_now = atr(r_sess[-120:], 14)
    a_prev = atr(r_sess[-240:-120], 14) if len(r_sess) >= 240 else None
    atr_mult = float(s_cfg.get("atr_expand_mult", 1.10))
    if a_now is None:
        return None
    if a_prev is not None and a_prev > 0 and a_now < atr_mult * a_prev:
        return None

    if last_close > hi:
        return {"side": "buy", "reason": "breakout_asia_london_up", "range_hi": float(hi), "range_lo": float(lo), "atr": float(a_now)}
    if last_close < lo:
        return {"side": "sell", "reason": "breakout_asia_london_down", "range_hi": float(hi), "range_lo": float(lo), "atr": float(a_now)}
    return None


def _hhmm_of_bar_local(epoch_sec: int) -> str:
    tm = time.localtime(int(epoch_sec))
    return f"{tm.tm_hour:02d}:{tm.tm_min:02d}"


def _local_ymd_of_bar(epoch_sec: int):
    tm = time.localtime(int(epoch_sec))
    return (tm.tm_year, tm.tm_mon, tm.tm_mday)


def _in_hhmm_range(hhmm: str, start: str, end: str) -> bool:
    # Back-compat alias; supports crossing midnight.
    return hhmm_in_range(hhmm, start, end)


def signal_tpc_pullback(symbol: str, tf_context: str, tf_confirm: str, tf_entry: str) -> Optional[dict]:
    """H1 trend pullback continuation, close-based.

    Correctness note: this pattern has session dependence; constrain to a configured
    local-time window to avoid low-liquidity chop.

    Notes:
    - Works for FX, but can also be reused for 24/7 symbols (e.g., crypto) as long as ticks/bars exist.
    """

    cfg = load_cfg()
    tpc_cfg = (cfg.get("strategies", {}).get("tpc_pullback", {}) or {})
    win_map = (tpc_cfg.get("session_window_by_symbol") or {})
    win = win_map.get(symbol) or tpc_cfg.get("session_window") or ["01:30", "05:30"]

    try:
        start, end = win[0], win[1]
    except Exception:
        start, end = "01:30", "05:30"

    now_hhmm = _hhmm_of_bar_local(int(time.time()))
    if not _in_hhmm_range(now_hhmm, start, end):
        return None

    rH1 = get_rates(symbol, tf_context, 200)
    if rH1 is None or len(rH1) < 120:
        return None
    closesH1 = [float(r["close"]) for r in rH1]
    e20 = ema(closesH1[-60:], 20)
    e50 = ema(closesH1[-120:], 50)
    if e20 is None or e50 is None:
        return None

    last_h1 = rH1[-2]
    e50_now = e50
    # crude slope proxy
    e50_prev = ema(closesH1[-123:-3], 50)
    if e50_prev is None:
        return None

    trend_up = float(last_h1["close"]) > e50_now and e20 > e50_now and e50_now > e50_prev
    trend_dn = float(last_h1["close"]) < e50_now and e20 < e50_now and e50_now < e50_prev
    if not (trend_up or trend_dn):
        return None

    r15 = get_rates(symbol, tf_confirm, 120)
    if r15 is None or len(r15) < 50:
        return None
    closes15 = [float(r["close"]) for r in r15]
    e15 = ema(closes15[-40:], 20)
    if e15 is None:
        return None

    # pullback occurred if price traded across EMA20 in last 6 closed M15 bars
    recent15 = r15[-8:-2]
    if recent15 is None or len(recent15) == 0:
        return None

    last15 = r15[-2]
    if trend_up:
        pullback = any(float(x["low"]) <= e15 for x in recent15)
        confirm = float(last15["close"]) > e15 and float(last15["close"]) > float(last15["open"])
        if not (pullback and confirm):
            return None
    else:
        pullback = any(float(x["high"]) >= e15 for x in recent15)
        confirm = float(last15["close"]) < e15 and float(last15["close"]) < float(last15["open"])
        if not (pullback and confirm):
            return None

    r5 = get_rates(symbol, tf_entry, 200)
    if r5 is None or len(r5) < 40:
        return None
    last5 = r5[-2]
    recent5 = r5[-12:-2]
    hi = max(float(x["high"]) for x in recent5)
    lo = min(float(x["low"]) for x in recent5)

    if trend_up and float(last5["close"]) > hi:
        return {"side": "buy", "reason": "tpc_pullback_break", "swing": hi}
    if trend_dn and float(last5["close"]) < lo:
        return {"side": "sell", "reason": "tpc_pullback_break", "swing": lo}
    return None


def signal_tpc_pullback_v2(symbol: str, tf_context: str, tf_confirm: str, tf_entry: str) -> Optional[dict]:
    """TPC_PULLBACK v2 (more robust).

    Adds:
    - session window (same as v1)
    - volatility expansion filter (ATR now vs prior window)
    - stronger M15 confirmation (minimum body fraction)
    - configurable swing lookback + break buffer
    """
    cfg = load_cfg()
    tpc_cfg = (cfg.get("strategies", {}).get("tpc_pullback", {}) or {})
    v2 = (tpc_cfg.get("v2") or {})

    # session window (allow per-symbol override)
    win_map = (tpc_cfg.get("session_window_by_symbol") or {})
    win = win_map.get(symbol) or tpc_cfg.get("session_window") or ["13:00", "16:30"]
    try:
        start, end = win[0], win[1]
    except Exception:
        start, end = "13:00", "16:30"
    now_hhmm = _hhmm_of_bar_local(int(time.time()))
    if not _in_hhmm_range(now_hhmm, start, end):
        return None

    # trend filter (same spirit as v1)
    rH1 = get_rates(symbol, tf_context, 240)
    if rH1 is None or len(rH1) < 140:
        return None
    closesH1 = [float(r["close"]) for r in rH1]
    e20 = ema(closesH1[-80:], 20)
    e50 = ema(closesH1[-140:], 50)
    if e20 is None or e50 is None:
        return None
    e50_prev = ema(closesH1[-153:-13], 50)
    if e50_prev is None:
        return None

    last_h1 = rH1[-2]
    trend_up = float(last_h1["close"]) > e50 and e20 > e50 and e50 > e50_prev
    trend_dn = float(last_h1["close"]) < e50 and e20 < e50 and e50 < e50_prev
    if not (trend_up or trend_dn):
        return None

    # M15 pullback + stronger confirmation
    r15 = get_rates(symbol, tf_confirm, 200)
    if r15 is None or len(r15) < 80:
        return None
    closes15 = [float(r["close"]) for r in r15]
    e15 = ema(closes15[-80:], 20)
    if e15 is None:
        return None

    recent15 = r15[-8:-2]
    # recent15 can be a numpy array slice; avoid `if not recent15` (ambiguous truth value)
    if recent15 is None or len(recent15) == 0:
        return None
    last15 = r15[-2]

    # body fraction confirm
    body = abs(float(last15["close"]) - float(last15["open"]))
    rng = max(1e-9, float(last15["high"]) - float(last15["low"]))
    body_frac = body / rng
    body_min = float(v2.get("confirm_body_frac_min", 0.45))

    if trend_up:
        pullback = any(float(x["low"]) <= e15 for x in recent15)
        confirm_dir = float(last15["close"]) > e15 and float(last15["close"]) > float(last15["open"])
        if not (pullback and confirm_dir and body_frac >= body_min):
            return None
        side = "buy"
    else:
        pullback = any(float(x["high"]) >= e15 for x in recent15)
        confirm_dir = float(last15["close"]) < e15 and float(last15["close"]) < float(last15["open"])
        if not (pullback and confirm_dir and body_frac >= body_min):
            return None
        side = "sell"

    # M5 volatility expansion + structure break
    r5 = get_rates(symbol, tf_entry, 240)
    if r5 is None or len(r5) < 140:
        return None

    a_now = atr(r5[-80:], 14)
    a_prev = atr(r5[-140:-60], 14)
    if a_now is None or a_prev is None or a_prev <= 0:
        return None
    atr_mult = float(v2.get("atr_expand_mult", 1.10))
    if a_now < atr_mult * a_prev:
        return None

    swing_n = int(v2.get("swing_lookback_bars", 16))
    swing_n = max(10, min(30, swing_n))
    break_buf = float(v2.get("break_buffer_atr", 0.05)) * float(a_now)

    last5 = r5[-2]
    recent5 = r5[-(swing_n + 2) : -2]
    hi = max(float(x["high"]) for x in recent5)
    lo = min(float(x["low"]) for x in recent5)
    c = float(last5["close"])

    if side == "buy" and c > hi + break_buf:
        return {"side": "buy", "reason": "tpc_pullback_v2", "swing": hi, "atr_now": float(a_now), "atr_prev": float(a_prev), "body_frac": float(body_frac)}
    if side == "sell" and c < lo - break_buf:
        return {"side": "sell", "reason": "tpc_pullback_v2", "swing": lo, "atr_now": float(a_now), "atr_prev": float(a_prev), "body_frac": float(body_frac)}
    return None


def signal_orb_retest(symbol: str, tf_entry: str) -> Optional[dict]:
    """Opening range breakout with retest on M5 (close-based)."""

    cfg = load_cfg()
    s_cfg = (cfg.get("strategies", {}).get("orb_retest", {}) or {})

    # Choose session window
    ow = s_cfg.get("or_windows") or {}
    if is_index(symbol) or symbol in ENERGY_SYMBOLS:
        win = ow.get("indices_energy") or ["07:30", "08:00"]
    else:
        win = ow.get("fx_metals") or ["02:00", "02:30"]

    try:
        or_start, or_end = win[0], win[1]
    except Exception:
        or_start, or_end = "02:00", "02:30"

    r = get_rates(symbol, tf_entry, 600)
    if r is None or len(r) < 200:
        return None

    today_ymd = _local_ymd_of_bar(int(time.time()))

    # collect OR bars for *today only* + bars after OR (today only)
    or_bars = []
    after = []
    for bar in r:
        if _local_ymd_of_bar(bar["time"]) != today_ymd:
            continue
        hhmm = _hhmm_of_bar_local(bar["time"])
        if _in_hhmm_range(hhmm, or_start, or_end):
            or_bars.append(bar)
        elif hhmm > or_end:
            after.append(bar)

    if len(or_bars) < 4:
        return None

    or_hi = max(float(x["high"]) for x in or_bars)
    or_lo = min(float(x["low"]) for x in or_bars)

    # compute M5 ATR for buffer
    a5 = atr(r[-200:], 14)
    if a5 is None:
        return None
    break_buf_atr = float(s_cfg.get("break_buffer_atr", 0.10))
    buf = break_buf_atr * a5

    # Need enough bars after OR
    min_after = int(s_cfg.get("min_after_bars", 20))
    if len(after) < max(10, min_after):
        return None

    # scan last ~60 bars for breakout->retest->rejection pattern
    tail = after[-80:]
    # identify last breakout direction
    last_break_i = None
    direction = None
    for i in range(len(tail) - 2):
        c = float(tail[i]["close"])
        if c > or_hi + buf:
            last_break_i = i
            direction = "buy"
        elif c < or_lo - buf:
            last_break_i = i
            direction = "sell"

    if last_break_i is None or direction is None:
        return None

    # require retest touch after breakout
    max_retest_bars = int(s_cfg.get("max_retest_bars", 12))
    max_retest_bars = max(6, min(30, max_retest_bars))
    touched = False
    reject_idx = None
    for j in range(last_break_i + 1, min(len(tail) - 1, last_break_i + 1 + max_retest_bars)):
        b = tail[j]
        if direction == "buy":
            if float(b["low"]) <= (or_hi + buf):
                touched = True
        else:
            if float(b["high"]) >= (or_lo - buf):
                touched = True

        if touched:
            b2 = tail[j + 1]
            if direction == "buy" and float(b2["close"]) > or_hi + buf:
                reject_idx = j + 1
            if direction == "sell" and float(b2["close"]) < or_lo - buf:
                reject_idx = j + 1
            if reject_idx is not None:
                break

    # fire only when the last closed bar is the rejection bar
    if reject_idx is None:
        return None

    last_closed = tail[-2]
    if last_closed is not tail[reject_idx]:
        return None

    return {"side": direction, "reason": "orb_retest", "or_hi": or_hi, "or_lo": or_lo}


def signal_orb_retest_crypto(symbol: str, tf_entry: str) -> Optional[dict]:
    """ORB+retest for crypto (24/7) using a fixed UTC opening range.

    Default: 00:00–01:00 UTC range, then breakout->retest->rejection.
    """
    r = get_rates(symbol, tf_entry, 900)
    if r is None or len(r) < 300:
        return None

    now_utc = datetime.now(timezone.utc)
    day_utc = now_utc.date()

    or_bars = []
    after = []
    for bar in r:
        ts = datetime.fromtimestamp(int(bar["time"]), tz=timezone.utc)
        if ts.date() != day_utc:
            continue
        if ts.hour == 0:  # 00:00-00:59 UTC
            or_bars.append(bar)
        elif ts.hour >= 1:
            after.append(bar)

    if len(or_bars) < 6 or len(after) < 20:
        return None

    or_hi = max(float(x["high"]) for x in or_bars)
    or_lo = min(float(x["low"]) for x in or_bars)

    a5 = atr(r[-200:], 14)
    if a5 is None:
        return None
    buf = 0.10 * a5

    tail = after[-120:]

    last_break_i = None
    direction = None
    for i in range(len(tail) - 2):
        c = float(tail[i]["close"])
        if c > or_hi + buf:
            last_break_i = i
            direction = "buy"
        elif c < or_lo - buf:
            last_break_i = i
            direction = "sell"

    if last_break_i is None or direction is None:
        return None

    max_retest_bars = 12
    touched = False
    reject_idx = None
    for j in range(last_break_i + 1, min(len(tail) - 1, last_break_i + 1 + max_retest_bars)):
        b = tail[j]
        if direction == "buy":
            if float(b["low"]) <= (or_hi + buf):
                touched = True
        else:
            if float(b["high"]) >= (or_lo - buf):
                touched = True

        if touched:
            b2 = tail[j + 1]
            if direction == "buy" and float(b2["close"]) > or_hi + buf:
                reject_idx = j + 1
            if direction == "sell" and float(b2["close"]) < or_lo - buf:
                reject_idx = j + 1
            if reject_idx is not None:
                break

    if reject_idx is None:
        return None

    last_closed = tail[-2]
    if last_closed is not tail[reject_idx]:
        return None

    return {"side": direction, "reason": "orb_retest_crypto_00_01_utc", "or_hi": or_hi, "or_lo": or_lo}


def signal_sqz_expand(symbol: str, tf_confirm: str, tf_entry: str) -> Optional[dict]:
    """Volatility squeeze -> expansion breakout.

    Correctness note: a squeeze signal is only meaningful if the breakout happens
    together with a *real* volatility expansion (e.g., ATR rising).
    """
    cfg = load_cfg()
    s_cfg = (cfg.get("strategies", {}).get("sqz_expand", {}) or {})

    r15 = get_rates(symbol, tf_confirm, 200)
    if r15 is None or len(r15) < 120:
        return None

    # ranges of M15
    ranges = [float(x["high"]) - float(x["low"]) for x in r15]
    squeeze_n = int(s_cfg.get("squeeze_n", 12))
    squeeze_n = max(8, min(30, squeeze_n))
    box = r15[-(squeeze_n + 1):-1]
    if len(box) < squeeze_n:
        return None

    # median of last 96 ranges (excluding most recent)
    hist = ranges[-97:-1]
    if len(hist) < 50:
        return None
    hist_sorted = sorted(hist)
    med = hist_sorted[len(hist_sorted) // 2]
    avg_box = sum((float(x["high"]) - float(x["low"])) for x in box) / len(box)
    if med <= 0:
        return None

    # squeeze must be materially tighter than typical
    if avg_box > 0.60 * med:
        return None

    box_hi = max(float(x["high"]) for x in box)
    box_lo = min(float(x["low"]) for x in box)

    r5 = get_rates(symbol, tf_entry, 200)
    if r5 is None or len(r5) < 120:
        return None

    a_now = atr(r5[-80:], 14)
    a_prev = atr(r5[-140:-60], 14)
    if a_now is None or a_prev is None:
        return None

    # Buffer based on current ATR
    buf = 0.15 * a_now

    last = r5[-2]  # last closed
    last_close = float(last["close"])

    # Real expansion confirm: ATR must be meaningfully higher than previous regime
    if a_now < 1.15 * a_prev:
        return None

    # Also require breakout bar range to be above recent average (avoid tiny pokes)
    prev = r5[-22:-2]
    prev_ranges = [float(x["high"]) - float(x["low"]) for x in prev]
    if not prev_ranges:
        return None
    avg_prev_range = sum(prev_ranges) / len(prev_ranges)
    last_range = float(last["high"]) - float(last["low"])
    if avg_prev_range > 0 and last_range < 1.2 * avg_prev_range:
        return None

    if last_close > box_hi + buf:
        return {"side": "buy", "reason": "sqz_expand_break", "box_hi": box_hi, "box_lo": box_lo, "atr_now": a_now, "atr_prev": a_prev}
    if last_close < box_lo - buf:
        return {"side": "sell", "reason": "sqz_expand_break", "box_hi": box_hi, "box_lo": box_lo, "atr_now": a_now, "atr_prev": a_prev}
    return None


def _min_stop_distance(symbol: str) -> float:
    info = mt5.symbol_info(symbol)
    if info is None:
        return 0.0
    point = float(getattr(info, "point", 0.0) or 0.0)
    stops_level = float(getattr(info, "trade_stops_level", 0.0) or 0.0)
    freeze_level = float(getattr(info, "trade_freeze_level", 0.0) or 0.0)
    # Use the stricter of stops/freeze.
    return max(stops_level, freeze_level) * point


def _validate_sl_tp(symbol: str, side: str, price: float, sl: Optional[float], tp: Optional[float]) -> Tuple[Optional[float], Optional[float]]:
    if sl is None or tp is None:
        return sl, tp

    # Correct direction
    if side == "buy":
        if sl >= price:
            sl = price - abs(price - sl)
        if tp <= price:
            tp = price + abs(tp - price)
    else:
        if sl <= price:
            sl = price + abs(price - sl)
        if tp >= price:
            tp = price - abs(tp - price)

    # Enforce broker stop distance
    mind = _min_stop_distance(symbol)
    if mind and mind > 0:
        if abs(price - sl) < mind:
            sl = price - mind if side == "buy" else price + mind
        if abs(price - tp) < mind:
            tp = price + mind if side == "buy" else price - mind

    return sl, tp


def calc_sl_tp(symbol: str, side: str, tf_entry: str, sl_atr_mult: float, tp_atr_mult: float) -> Tuple[Optional[float], Optional[float]]:
    tick = get_tick(symbol)
    if tick is None:
        return None, None
    price = float(tick.ask if side == "buy" else tick.bid)
    if price <= 0:
        return None, None

    r = get_rates(symbol, tf_entry, 200)
    a = atr(r, 14) if r is not None else None
    if a is None:
        return None, None
    cfg = load_cfg()
    sl_mult = cfg.get("risk", {}).get("sl_atr_mult_by_symbol", {}).get(symbol, sl_atr_mult)
    tp_mult = cfg.get("risk", {}).get("tp_atr_mult_by_symbol", {}).get(symbol, tp_atr_mult)
    sl_dist = a * sl_mult
    tp_dist = a * tp_mult
    if side == "buy":
        sl, tp = price - sl_dist, price + tp_dist
    else:
        sl, tp = price + sl_dist, price - tp_dist

    return _validate_sl_tp(symbol, side, price, sl, tp)


def technical_filter_gate(symbol: str, side: str, strategy: str) -> tuple[bool, dict]:
    """Run technical_filter and return (ok, meta).

    Fail-closed: any exception returns (False, meta) so the caller blocks the trade.

    Test hook: set MT5_TF_FORCE_ERROR=1 to force an exception path.
    """
    import os as _os, traceback as _traceback

    try:
        if _os.environ.get("MT5_TF_FORCE_ERROR") == "1":
            raise RuntimeError("forced_technical_filter_error")

        from technical_filter import technical_filter
        cfg = load_cfg()
        tf_cfg = cfg.get("technical_filters", {})
        ok_tf, tf_meta = technical_filter(symbol, side, tf_cfg, return_meta=True)
        return bool(ok_tf), (tf_meta if isinstance(tf_meta, dict) else {"meta": tf_meta})
    except Exception as e:
        return False, {
            "error": f"{type(e).__name__}: {e}",
            "traceback": _traceback.format_exc(limit=8),
        }


def send_order_to_bridge(symbol: str, side: str, sl: Optional[float], tp: Optional[float], strategy: str, comment: str = "brain"):
    """POST an order to the local bridge.

    Robustness goals:
    - Always return a string body (never None) so ops analytics can classify failures.
    - Include error type/context for status=0 cases.
    """
    import urllib.request
    import urllib.error

    with open(TOKEN_PATH, "r", encoding="utf-8") as f:
        tok = f.read().strip()

    payload = {
        "symbol": symbol,
        "side": side,
        "sl": sl,
        "tp": tp,
        "strategy": strategy,
        "comment": comment,
    }

    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        BRIDGE_URL + "/order",
        method="POST",
        data=data,
        headers={"Authorization": "Bearer " + tok, "Content-Type": "application/json"},
    )

    try:
        body = urllib.request.urlopen(req, timeout=10).read().decode("utf-8")
        return {"ok": True, "status": 200, "body": body or ""}

    except urllib.error.HTTPError as e:
        try:
            body = e.read().decode("utf-8")
        except Exception as e2:
            body = f"HTTPError_body_read_failed type={type(e2).__name__} err={e2!r}"
        return {"ok": False, "status": int(getattr(e, "code", 0) or 0), "body": body or ""}

    except urllib.error.URLError as e:
        # Bridge offline / connection refused / DNS errors etc.
        return {"ok": False, "status": 0, "body": f"URLError type={type(e.reason).__name__ if hasattr(e,'reason') else type(e).__name__} err={e!r}"}

    except Exception as e:
        return {"ok": False, "status": 0, "body": f"Exception type={type(e).__name__} err={e!r}"}


def current_positions() -> List[dict]:
    pos = mt5.positions_get()
    if pos is None:
        return []
    return [p._asdict() for p in pos]


def trades_today_for_symbol(symbol: str) -> int:
    # Persistent count via MT5 history deals (entry deals only)
    try:
        from datetime import datetime, date
        start = datetime.combine(date.today(), datetime.min.time())
        end = datetime.now()
        deals = mt5.history_deals_get(start, end)
        if deals is None:
            return 0
        n = 0
        for d in deals:
            if getattr(d, "symbol", None) != symbol:
                continue
            if int(getattr(d, "entry", 0)) == 0:
                n += 1
        return n
    except Exception:
        return 0


def main_loop():
    cfg = load_cfg()
    mode = cfg.get("mode", "shadow")

    tf_context = cfg["timeframes"]["context"]
    tf_confirm = cfg["timeframes"]["confirm"]
    tf_entry = cfg["timeframes"]["entry"]

    sl_mult = float(cfg["risk"].get("default_sl_atr_mult", 1.2))
    tp_mult = float(cfg["risk"].get("default_tp_atr_mult", 1.6))

    max_pos = int(cfg["portfolio"].get("max_concurrent_positions", 3))
    cooldown_min = int(cfg["portfolio"].get("cooldown_minutes_after_trade", 20))

    # simple in-memory cooldowns
    last_trade_ts: Dict[str, float] = {}
    cooldown_until: Dict[str, float] = {}

    last_bridge_summary: Optional[dict] = None

    while True:
        t0 = time.time()
        cfg = load_cfg()
        mode = cfg.get("mode", "shadow")

        if not mt5_init():
            log("error", {"error": "mt5_init_failed", "last_error": mt5.last_error()})
            time.sleep(10)
            continue

        try:
            hhmm = now_local_hhmm()

            # Dynamic market context restrictions (no transformers).
            ctx = load_market_context()

            # NEWS FAILSAFE: if market_context is missing/stale/invalid, optionally block USD-exposure assets.
            # IMPORTANT: events=[] is valid (some days have no high-impact items).
            # Config:
            #   news.failsafe: "usd_block" | "log_only" | "none" (default: "usd_block")
            news_cfg = (cfg.get("news") or {}) if isinstance(cfg.get("news"), dict) else {}
            news_enabled = bool(news_cfg.get("enabled"))
            failsafe_mode = str(news_cfg.get("failsafe") or "usd_block").strip().lower()

            ctx_source = (ctx.get("source") if isinstance(ctx, dict) else None)
            ctx_date = (ctx.get("date") if isinstance(ctx, dict) else None)
            ctx_fetch_ok = bool((ctx.get("fetch_ok") if isinstance(ctx, dict) else False))

            # Age check: if the context file hasn't updated recently, treat as stale.
            # Configurable via news.context_stale_s (default 12h).
            ctx_path = os.path.join(LOG_DIR, "market_context.json")
            context_missing = not os.path.exists(ctx_path)
            context_stale = False
            try:
                stale_s = float(news_cfg.get("context_stale_s", 12 * 60 * 60))
            except Exception:
                stale_s = float(12 * 60 * 60)
            try:
                if not context_missing:
                    age_s = time.time() - os.path.getmtime(ctx_path)
                    context_stale = bool(age_s > stale_s)
                else:
                    context_stale = True
            except Exception:
                context_stale = True

            # Date validity (Costa Rica local date)
            try:
                from zoneinfo import ZoneInfo
                today_cr = datetime.now(ZoneInfo("America/Costa_Rica")).date().isoformat()
            except Exception:
                today_cr = datetime.now().date().isoformat()
            context_date_ok = bool(isinstance(ctx_date, str) and ctx_date == today_cr)

            # If fetch_ok is missing in older files, treat non-empty sources as OK.
            if isinstance(ctx, dict) and ("fetch_ok" not in ctx):
                ctx_fetch_ok = bool(ctx_source not in (None, "empty"))

            failsafe_triggered = bool(news_enabled and (context_missing or context_stale or (not context_date_ok) or (not ctx_fetch_ok)))
            failsafe_usd_block = bool(failsafe_triggered and failsafe_mode == "usd_block")

            if failsafe_triggered and failsafe_mode in ("usd_block", "log_only"):
                log("info", {
                    "msg": "news_failsafe_triggered",
                    "failsafe_mode": failsafe_mode,
                    "context_missing": context_missing,
                    "context_stale": context_stale,
                    "context_date_ok": context_date_ok,
                    "context_fetch_ok": ctx_fetch_ok,
                    "context_source": ctx_source,
                    "context_date": ctx_date,
                })

            pulse = load_market_pulse()
            risk_mode = (pulse.get("risk_mode") or "neutral")
            usd_bias = (pulse.get("usd_bias") or "neutral")
            try:
                usd_bias_conf = float(pulse.get("usd_bias_conf") or 0.0)
            except Exception:
                usd_bias_conf = 0.0

            stress_mode = (pulse.get("stress_mode") or "normal")
            try:
                stress_conf = float(pulse.get("stress_conf") or 0.0)
            except Exception:
                stress_conf = 0.0

            caution, caution_reasons = pulse_caution(pulse)

            # HARD gate: if market_pulse is stale/missing, do not trade.
            # Rationale: operating "blind" without fresh macro/pulse context is worse than skipping trades.
            pulse_cfg = (cfg.get("pulse", {}) or {})
            stale_block_s = float(pulse_cfg.get("stale_block_s", 30 * 60))  # default 30 minutes
            pulse_age_s = pulse.get("_age_s") if isinstance(pulse, dict) else None
            pulse_has_stale_warning = False
            try:
                pulse_has_stale_warning = any(str(w).startswith("pulse_stale_age_s_") for w in (pulse.get("warnings") or []))
            except Exception:
                pulse_has_stale_warning = False

            if mode == "live":
                stale_by_age = isinstance(pulse_age_s, (int, float)) and pulse_age_s > stale_block_s
                missing_or_error = (not pulse) or ("pulse_missing" in caution_reasons) or ("pulse_load_error" in caution_reasons) or ("pulse_bad_format" in caution_reasons)
                stale_flagged = pulse_has_stale_warning

                if stale_by_age or stale_flagged or missing_or_error:
                    log("info", {
                        "msg": "pulse_hard_block",
                        "pulse_age_s": pulse_age_s,
                        "stale_block_s": stale_block_s,
                        "warnings": (pulse.get("warnings") if isinstance(pulse, dict) else None),
                        "caution_reasons": list(caution_reasons),
                    })
                    time.sleep(30)
                    continue

            # Bridge state gate: avoid spamming /order when disarmed/kill_switch.
            bridge_state = get_bridge_state()
            sending_enabled = bool(
                mode == "live"
                and isinstance(bridge_state, dict)
                and bridge_state.get("armed")
                and (not bridge_state.get("kill_switch"))
            )
            bridge_summary = {
                "armed": (bridge_state or {}).get("armed") if isinstance(bridge_state, dict) else None,
                "kill_switch": (bridge_state or {}).get("kill_switch") if isinstance(bridge_state, dict) else None,
                "trades_today": (bridge_state or {}).get("trades_today") if isinstance(bridge_state, dict) else None,
                "daily_pnl": (bridge_state or {}).get("daily_pnl") if isinstance(bridge_state, dict) else None,
                "sending_enabled": sending_enabled,
            }
            if bridge_summary != last_bridge_summary:
                log("info", {"msg": "bridge_state", **bridge_summary})
                last_bridge_summary = bridge_summary

            # Backward-compatible static window
            if cfg.get("news", {}).get("enabled") and in_window(hhmm, cfg.get("news", {}).get("usd_heavy_no_trade_windows", [])):
                log("info", {"msg": "in_usd_heavy_window", "hhmm": hhmm})
                time.sleep(30)
                continue

            pos = current_positions()
            if len(pos) >= max_pos:
                log("info", {"msg": "max_concurrent_positions", "count": len(pos)})
                time.sleep(30)
                continue

            # Flatten symbol list
            groups = cfg.get("symbols", {})
            symbols = []
            for _, arr in groups.items():
                symbols.extend(arr)

            # Weekend policy: trade crypto only (Sat/Sun).
            wd = datetime.now().isoweekday()  # Monday=1 ... Sunday=7
            if wd in (6, 7):
                symbols = [s for s in symbols if s in CRYPTO_SYMBOLS]
                log("info", {"msg": "weekend_crypto_only", "weekday": wd, "symbols": list(symbols)})

            # Cluster-awareness: don't stack correlated exposures.
            occupied_clusters = set()
            for p0 in pos:
                s0 = p0.get("symbol")
                if s0:
                    occupied_clusters.add(cluster_of_symbol(s0))

            available_slots = max(0, max_pos - len(pos))

            # Stress mode: treat as forced-selling/liquidity stress.
            # Policy: no mean-reversion; avoid index breakouts; cap new exposure to 1 position.
            allow_breakout = True
            allow_jpy = True
            if stress_mode == "deleveraging" and stress_conf >= 0.7:
                allow_breakout = False
                allow_jpy = False  # JPY pairs become whipsaw-prone in liquidity stress
                if not caution:
                    caution = True
                caution_reasons = list(caution_reasons) + [f"stress_{stress_mode}_{stress_conf:.2f}"]
                available_slots = min(available_slots, 1)

            candidates = []

            for symbol in symbols:
                # News failsafe: block USD-exposure symbols when context is missing/empty/stale.
                if failsafe_usd_block and ("USD" in set(symbol_currencies(symbol))):
                    log("info", {"msg": "news_failsafe_block_usd_exposure", "symbol": symbol, "hhmm": hhmm, "failsafe_mode": failsafe_mode})
                    last_trade_ts[symbol] = time.time()
                    continue
                # Stress-mode gating: in deleveraging, skip all JPY FX pairs.
                if not allow_jpy and is_jpy_pair(symbol):
                    log("info", {"msg": "stress_block_jpy", "symbol": symbol, "stress_mode": stress_mode, "stress_conf": stress_conf})
                    last_trade_ts[symbol] = time.time()
                    continue

                # cooldown per symbol
                now_ts = time.time()
                until = cooldown_until.get(symbol)
                if until and now_ts < until:
                    continue

                last = last_trade_ts.get(symbol)
                if last and (now_ts - last) < cooldown_min * 60:
                    continue
                # skip if already have position on symbol
                if any(p.get("symbol") == symbol for p in pos):
                    continue

                # Context restriction per symbol (high-impact events only)
                rmode = context_restriction(symbol, hhmm, ctx)
                if rmode == "block":
                    log("info", {"msg": "context_block", "symbol": symbol, "hhmm": hhmm})
                    last_trade_ts[symbol] = time.time()
                    continue

                if rmode == "sensitive":
                    # Post high-impact window policy.
                    # Optional soft-mode: block impacted assets during the sensitive window.
                    soft = (cfg.get("news", {}) or {}).get("soft_mode")
                    if soft == "block_impacted_assets":
                        log("info", {"msg": "context_sensitive_soft_block", "symbol": symbol, "hhmm": hhmm})
                        last_trade_ts[symbol] = time.time()
                        continue

                    # Default: max 1 entry trade per symbol per day while in sensitive window.
                    if trades_today_for_symbol(symbol) >= 1:
                        log("info", {"msg": "context_sensitive_max1", "symbol": symbol, "hhmm": hhmm})
                        last_trade_ts[symbol] = time.time()
                        continue

                if rmode == "soft":
                    # Medium/low impact window: do NOT block. Apply soft guardrails.
                    # 1) Spread/ATR sanity gate (avoid bad fills)
                    # Need a fresh tick before computing spread.
                    tk = get_tick(symbol)
                    if tk is None or float(getattr(tk, "bid", 0.0) or 0.0) <= 0 or float(getattr(tk, "ask", 0.0) or 0.0) <= 0:
                        log("info", {"msg": "no_tick_or_market_closed", "symbol": symbol})
                        last_trade_ts[symbol] = time.time()
                        continue

                    soft_cfg = (cfg.get("news", {}) or {}).get("soft_rules") or {}
                    min_ratio = float(soft_cfg.get("min_atr_over_spread", 20))
                    sp = _spread_price(tk)
                    a = _atr_price(symbol, tf_entry)
                    if sp is None or a is None or sp <= 0 or a <= 0 or (a / sp) < min_ratio:
                        log("info", {"msg": "context_soft_spread_atr_block", "symbol": symbol, "hhmm": hhmm, "atr": a, "spread": sp, "ratio": (a/sp if (a and sp) else None), "min_ratio": min_ratio})
                        last_trade_ts[symbol] = time.time()
                        continue
                    # 2) Risk reduction: widen SL/TP distances => bridge autosize will reduce lots.
                    # Applied later when computing slm/tpm.

                # market/tick sanity (avoid "Market closed" / zero quotes)
                tk = get_tick(symbol)
                if tk is None or float(getattr(tk, "bid", 0.0) or 0.0) <= 0 or float(getattr(tk, "ask", 0.0) or 0.0) <= 0:
                    log("info", {"msg": "no_tick_or_market_closed", "symbol": symbol})
                    last_trade_ts[symbol] = time.time()
                    continue

                # Spread sanity: indices can be liquid but still have wide spreads at times.
                if is_index(symbol):
                    info = mt5.symbol_info(symbol)
                    try:
                        point = float(getattr(info, "point", 0.0) or 0.0)
                        spread_pts = (float(tk.ask) - float(tk.bid)) / point if point > 0 else None
                    except Exception:
                        spread_pts = None
                    if spread_pts is not None and spread_pts > 150:
                        log("info", {"msg": "spread_too_wide", "symbol": symbol, "spread_pts": spread_pts})
                        last_trade_ts[symbol] = time.time()
                        continue

                # Choose strategy heuristically by regime
                reg = classify_regime(symbol, tf_context)

                sig = None
                strat = None

                # In sensitive mode (post high-impact event): only A+ style strategies.
                allow_meanrev = (rmode != "sensitive")

                # Caution mode: if feeds are stale/weak, trade only the most robust setups.
                if caution:
                    allow_meanrev = False

                # Risk mode gating: in risk_off avoid mean-reversion and avoid index breakouts.
                if risk_mode == "risk_off":
                    allow_meanrev = False

                # --- NEW strategies (direct live, but risk reduced via bridge env) ---

                # 1) Trend Pullback Continuation (TPC) — prefer this in trend regime.
                # Enable for FX and crypto (24/7) to diversify away from pure breakout-only logic on weekends.
                if sig is None and reg == "trend" and cfg["strategies"].get("tpc_pullback", {}).get("enabled") and (is_fx(symbol) or is_crypto(symbol)):
                    # Force TPC v2 only (v1 is legacy and intentionally disabled to avoid divergence).
                    sig = signal_tpc_pullback_v2(symbol, tf_context, tf_confirm, tf_entry)
                    strat = "tpc_pullback"

                # Existing: NY pullback trend (FX only)
                if sig is None and reg == "trend" and cfg["strategies"]["ny_pullback_trend"]["enabled"] and is_fx(symbol):
                    sig = signal_ny_pullback_trend(symbol, tf_context, tf_confirm, tf_entry)
                    strat = "ny_pullback_trend"

                # Mean reversion ONLY in range regime and only when not in sensitive mode. FX only.
                if sig is None and allow_meanrev and reg == "range" and cfg["strategies"]["meanrev_liquidity_sweep"]["enabled"] and is_fx(symbol):
                    sig = signal_meanrev_liquidity_sweep(symbol, tf_entry)
                    strat = "meanrev_liquidity_sweep"

                # 2) ORB + Retest — session breakout with retest (best for indices/energy; can still fire on FX/metals).
                if sig is None and allow_breakout and cfg["strategies"].get("orb_retest", {}).get("enabled"):
                    # For crypto (24/7), use a fixed UTC window instead of exchange open.
                    if is_crypto(symbol):
                        sig = signal_orb_retest_crypto(symbol, tf_entry)
                    else:
                        sig = signal_orb_retest(symbol, tf_entry)
                    strat = "orb_retest" if sig is not None else None

                # 3) Squeeze -> Expansion breakout (close-confirmed)
                if sig is None and allow_breakout and cfg["strategies"].get("sqz_expand", {}).get("enabled"):
                    sig = signal_sqz_expand(symbol, tf_confirm, tf_entry)
                    strat = "sqz_expand" if sig is not None else None

                # Existing breakout fallback
                if sig is None and allow_breakout and cfg["strategies"]["breakout_london_asia_range"]["enabled"]:
                    # In risk_off, skip index breakouts.
                    if risk_mode == "risk_off" and is_index(symbol):
                        pass
                    # In caution mode, restrict breakouts.
                    elif caution:
                        if is_fx(symbol) and rmode != "sensitive":
                            sig = signal_breakout_london_asia_range(symbol, tf_context, tf_entry)
                            strat = "breakout_london_asia_range"
                    else:
                        sig = signal_breakout_london_asia_range(symbol, tf_context, tf_entry)
                        strat = "breakout_london_asia_range"

                if sig is None:
                    continue

                # Technical filter – score-based gate.
                ok_tf, tf_meta = technical_filter_gate(symbol, sig["side"], strat or "")
                if not ok_tf:
                    # Distinguish a regular block vs an internal error.
                    if isinstance(tf_meta, dict) and tf_meta.get("error"):
                        log("error", {
                            "msg": "technical_filter_error",
                            "symbol": symbol,
                            "strategy": strat,
                            "side": sig.get("side"),
                            **tf_meta,
                        })
                    else:
                        log("info", {
                            "msg": "technical_filter_block",
                            "symbol": symbol,
                            "strategy": strat,
                            "side": sig["side"],
                            "tf": tf_meta,
                        })
                    last_trade_ts[symbol] = time.time()
                    continue

                # Macro gate: if USD bias is high-confidence, do not trade FX against it.
                if strat in ("tpc_pullback", "ny_pullback_trend", "meanrev_liquidity_sweep"):
                    ok_macro, why = macro_allows_fx(symbol, sig["side"], usd_bias, usd_bias_conf)
                    if not ok_macro:
                        log("info", {"msg": "macro_block", "symbol": symbol, "strategy": strat, "side": sig["side"], "usd_bias": usd_bias, "usd_bias_conf": usd_bias_conf, "why": why})
                        last_trade_ts[symbol] = time.time()
                        continue

                side = sig["side"]

                # JPY pairs typically have higher ATR (in pips). Widen SL/TP distances a bit,
                # while keeping R:R roughly constant; autosizing will reduce lot accordingly.
                slm = sl_mult
                tpm = tp_mult

                # Medium/low impact soft window: reduce risk by increasing distances (autosize => smaller lots).
                if rmode == "soft":
                    slm = slm * 1.25
                    tpm = tpm * 1.25

                if is_jpy_pair(symbol):
                    slm = slm * 1.30
                    tpm = tpm * 1.30

                sl, tp = calc_sl_tp(symbol, side, tf_entry, slm, tpm)

                # If we couldn't compute valid SL/TP (e.g., missing rates/ATR), do not send an order.
                if sl is None or tp is None:
                    log("info", {"msg": "sl_tp_unavailable_skip", "symbol": symbol, "strategy": strat, "side": side, "sl": sl, "tp": tp})
                    last_trade_ts[symbol] = time.time()
                    continue

                # Candidate scoring + clustering
                cluster = cluster_of_symbol(symbol)
                score, score_meta = score_candidate(symbol, tf_entry, tk, sig, strat)

                candidates.append({
                    "symbol": symbol,
                    "strategy": strat,
                    "side": side,
                    "regime": reg,
                    "signal": sig,
                    "sl": sl,
                    "tp": tp,
                    "mode": mode,
                    "rmode": rmode,
                    "cluster": cluster,
                    "score": score,
                    "score_meta": score_meta,
                })

            if candidates and available_slots > 0:
                # pick best per cluster (and skip already-occupied clusters)
                best_by_cluster = {}
                for c in candidates:
                    cl = c["cluster"]
                    if cl in occupied_clusters:
                        continue
                    cur = best_by_cluster.get(cl)
                    if cur is None or float(c["score"]) > float(cur["score"]):
                        best_by_cluster[cl] = c

                selected = sorted(best_by_cluster.values(), key=lambda x: float(x.get("score") or 0.0), reverse=True)
                selected = selected[:available_slots]

                for c in selected:
                    symbol = c["symbol"]
                    strat = c["strategy"]
                    side = c["side"]
                    reg = c["regime"]
                    sig = c["signal"]
                    sl = c["sl"]
                    tp = c["tp"]
                    rmode = c["rmode"]

                    # Sensitive mode: enforce 60 minutes cooldown after any attempt on affected symbols.
                    if rmode == "sensitive":
                        cooldown_until[symbol] = time.time() + 60 * 60

                    decision = {
                        "symbol": symbol,
                        "strategy": strat,
                        "side": side,
                        "regime": reg,
                        "signal": sig,
                        "sl": sl,
                        "tp": tp,
                        "mode": mode,
                        "selection": {
                            "cluster": c["cluster"],
                            "score": c["score"],
                            "score_meta": c["score_meta"],
                            "occupied_clusters": sorted(list(occupied_clusters)),
                        },
                        "market_pulse": {
                            "risk_mode": risk_mode,
                            "usd_bias": usd_bias,
                            "risk_mode_source": pulse.get("risk_mode_source"),
                            "usd_bias_source": pulse.get("usd_bias_source"),
                            "risk_mode_conf": pulse.get("risk_mode_conf"),
                            "usd_bias_conf": pulse.get("usd_bias_conf"),
                            "stress_mode": pulse.get("stress_mode"),
                            "stress_source": pulse.get("stress_source"),
                            "stress_conf": pulse.get("stress_conf"),
                            "stress_reasons": pulse.get("stress_reasons"),
                            "warnings": pulse.get("warnings"),
                            "caution": caution,
                            "caution_reasons": caution_reasons,
                        },
                        "bridge": bridge_summary,
                    }
                    log("decision", decision)

                    if mode == "live" and sending_enabled:
                        out = send_order_to_bridge(symbol, side, sl, tp, strat, comment=f"brain|{strat}")
                        if out.get("ok"):
                            log("order_sent", {"symbol": symbol, "strategy": strat, "side": side, "resp": out.get("body")})
                            last_trade_ts[symbol] = time.time()
                            occupied_clusters.add(c["cluster"])
                        else:
                            last_trade_ts[symbol] = time.time()
                            st_code = int(out.get("status") or 0)
                            body = out.get("body") or ""
                            log("order_error", {"symbol": symbol, "strategy": strat, "side": side, "status": st_code, "body": body})

                            # Backoff policy: infra/bridge/MT5 hiccups should not cause rapid re-tries.
                            if st_code in (0, 503) or ("mt5_order_send_none" in body) or ("TimeoutError" in body) or ("URLError" in body):
                                cooldown_until[symbol] = max(float(cooldown_until.get(symbol) or 0), time.time() + 10 * 60)
                                log("info", {"msg": "order_infra_backoff", "symbol": symbol, "status": st_code})

                            if rmode == "sensitive":
                                cooldown_until[symbol] = max(float(cooldown_until.get(symbol) or 0), time.time() + 60 * 60)

                            if st_code == 409 and ("max_trades_per_day" in body):
                                log("info", {"msg": "max_trades_per_day_hit_halt", "symbol": symbol})
                                time.sleep(60 * 60)
                    else:
                        # shadow/blocked-by-bridge: mark cooldown as if traded to avoid spamming decisions.
                        last_trade_ts[symbol] = time.time()
                        occupied_clusters.add(c["cluster"])

            # loop pacing
            time.sleep(max(5, 30 - (time.time() - t0)))
        finally:
            mt5_shutdown()


if __name__ == "__main__":
    ensure_dirs()
    log("startup", {"cfg": CFG_PATH, "bridge": BRIDGE_URL})
    main_loop()
