import json
import os
import threading
import time
from dataclasses import dataclass, asdict, field
from datetime import datetime, date, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Optional
from urllib.parse import urlparse, parse_qs

import MetaTrader5 as mt5

# --- Config via env ---
LOGIN = int(os.environ.get("MT5_LOGIN", "0"))
PASSWORD = os.environ.get("MT5_PASSWORD", "")
SERVER = os.environ.get("MT5_SERVER", "")
MT5_PATH = os.environ.get("MT5_PATH", "")  # optional path to terminal64.exe

BRIDGE_HOST = os.environ.get("MT5_BRIDGE_HOST", "127.0.0.1")
BRIDGE_PORT = int(os.environ.get("MT5_BRIDGE_PORT", "8787"))
BRIDGE_TOKEN = os.environ.get("MT5_BRIDGE_TOKEN", "")

# Risk guardrails
DAILY_MAX_DD_PCT = float(os.environ.get("MT5_DAILY_MAX_DD_PCT", "2.0"))  # percent of start-of-day equity
RISK_PER_TRADE_PCT = float(os.environ.get("MT5_RISK_PER_TRADE_PCT", "0.25"))  # percent of equity per trade
MAX_TRADES_PER_DAY = int(os.environ.get("MT5_MAX_TRADES_PER_DAY", "12"))
MAX_LOT = float(os.environ.get("MT5_MAX_LOT", "0.30"))


def _parse_symbol_float_map(s: str) -> dict:
    out = {}
    for part in (s or "").split(","):
        part = part.strip()
        if not part or "=" not in part:
            continue
        k, v = part.split("=", 1)
        k = k.strip().upper()
        try:
            out[k] = float(v.strip())
        except Exception:
            continue
    return out


MAX_LOT_BY_SYMBOL = _parse_symbol_float_map(os.environ.get("MT5_MAX_LOT_BY_SYMBOL", ""))

# Circuit breakers (pre kill_switch): per-symbol / per-strategy daily stops.
SYMBOL_MAX_LOSS_PCT = float(os.environ.get("MT5_SYMBOL_MAX_LOSS_PCT", "0.6"))
STRATEGY_MAX_LOSS_PCT = float(os.environ.get("MT5_STRATEGY_MAX_LOSS_PCT", "0.9"))
SYMBOL_MAX_CONSEC_LOSSES = int(os.environ.get("MT5_SYMBOL_MAX_CONSEC_LOSSES", "3"))
STRATEGY_MAX_CONSEC_LOSSES = int(os.environ.get("MT5_STRATEGY_MAX_CONSEC_LOSSES", "4"))
SYMBOL_MIN_TRADES_FOR_KILL = int(os.environ.get("MT5_SYMBOL_MIN_TRADES_FOR_KILL", "2"))
STRATEGY_MIN_TRADES_FOR_KILL = int(os.environ.get("MT5_STRATEGY_MIN_TRADES_FOR_KILL", "3"))

# Cooldown after a losing close (symbol-level). Prevents immediate revenge re-entries.
COOLDOWN_AFTER_LOSS_MIN = int(os.environ.get("MT5_COOLDOWN_AFTER_LOSS_MIN", "45"))
ALLOWED_SYMBOLS = set([s.strip() for s in os.environ.get(
    "MT5_ALLOWED_SYMBOLS",
    "EURUSD,USDJPY,GBPUSD,XAUUSD,XTIUSD,XBRUSD,US30,NAS100,SPX500,GER40,BTCUSD,ETHUSD",
).split(",") if s.strip()])

# Trading schedule (local machine time).
# Default: Mon-Fri for non-crypto; crypto can optionally run 7 days.
TRADING_DAYS = set(int(x) for x in os.environ.get("MT5_TRADING_DAYS", "1,2,3,4,5").split(",") if x.strip())
CRYPTO_DAYS = set(int(x) for x in os.environ.get("MT5_CRYPTO_DAYS", "1,2,3,4,5,6,7").split(",") if x.strip())
CRYPTO_SYMBOLS = set([s.strip() for s in os.environ.get("MT5_CRYPTO_SYMBOLS", "BTCUSD,ETHUSD").split(",") if s.strip()])
FRIDAY_CUTOFF_LOCAL = os.environ.get("MT5_FRIDAY_CUTOFF_LOCAL", "15:30")  # HH:MM local time (non-crypto only)

LOG_DIR = os.environ.get("MT5_LOG_DIR", os.path.join(os.getcwd(), "logs"))
STATE_PATH = os.environ.get("MT5_STATE_PATH", os.path.join(LOG_DIR, "mt5_bridge_state.json"))
AUTO_ARM = os.environ.get("MT5_AUTO_ARM", "1").strip().lower() in ("1", "true", "yes", "y", "on")

# --- State ---

@dataclass
class RiskState:
    armed: bool = False
    day: str = ""
    day_start_equity: float = 0.0
    daily_pnl: float = 0.0
    daily_max_dd_pct: float = DAILY_MAX_DD_PCT
    trades_today: int = 0
    kill_switch: bool = False

    # circuit breakers (reset daily)
    symbol_kills: dict = field(default_factory=dict)      # {"EURUSD": {"ts":..., "reason":...}, ...}
    strategy_kills: dict = field(default_factory=dict)    # {"ny_pullbac": {...}, ...}


STATE = RiskState()
STATE_LOCK = threading.Lock()


def now_iso():
    # Use timezone-aware UTC timestamp (works across Python builds)
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def ensure_log_dir():
    os.makedirs(LOG_DIR, exist_ok=True)


def load_state_from_disk():
    ensure_log_dir()
    try:
        with open(STATE_PATH, "r", encoding="utf-8") as f:
            obj = json.load(f)
        with STATE_LOCK:
            for k, v in obj.items():
                if hasattr(STATE, k):
                    setattr(STATE, k, v)
    except FileNotFoundError:
        return
    except Exception:
        # Never crash the bridge due to state file issues
        return


def save_state_to_disk():
    ensure_log_dir()
    try:
        with STATE_LOCK:
            obj = asdict(STATE)
        tmp = STATE_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(obj, f, indent=2)
        os.replace(tmp, STATE_PATH)
    except Exception:
        return


def parse_hhmm(s: str):
    hh, mm = s.strip().split(":")
    return int(hh), int(mm)


def trading_allowed_for_symbol(symbol: str) -> tuple[bool, str]:
    """Return (allowed, reason) for *new orders*.

    - Non-crypto: Mon-Fri only + Friday cutoff.
    - Crypto (CRYPTO_SYMBOLS): allowed on CRYPTO_DAYS (default 1-7) and ignores Friday cutoff.
    """
    wd = datetime.now().isoweekday()  # Monday=1 ... Sunday=7

    is_crypto = symbol in CRYPTO_SYMBOLS

    if is_crypto:
        if wd not in CRYPTO_DAYS:
            return False, "outside_crypto_days"
        return True, "ok_crypto"

    # non-crypto
    if wd not in TRADING_DAYS:
        return False, "outside_trading_days"
    if wd == 5:  # Friday cutoff
        hh, mm = parse_hhmm(FRIDAY_CUTOFF_LOCAL)
        now = datetime.now()
        if (now.hour, now.minute) >= (hh, mm):
            return False, "friday_cutoff"
    return True, "ok"


def _plan_path_for_today(ext: str = "json") -> str:
    # Plan A/B persisted daily by the Pre-NY report.
    # Stored under LOG_DIR to keep audit artifacts together.
    return os.path.join(LOG_DIR, f"plan_ab_{date.today()}.{ext}")


def load_plan_ab_today() -> Optional[dict]:
    """Load today's Plan A/B in machine-readable format.

    Expected shape (best-effort):
    {
      date: YYYY-MM-DD,
      tz: America/Costa_Rica,
      instruments: {
        EURUSD: {A:{side}, B:{side}},
        ...
      }
    }
    """
    try:
        p = _plan_path_for_today("json")
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def plan_ref_for_order(symbol: str, side: str, plan: Optional[dict]) -> str:
    """Return A/B/none for this order given the persisted plan."""
    try:
        inst = (plan or {}).get("instruments") or {}
        p0 = inst.get(symbol) or {}
        a = (p0.get("A") or {})
        b = (p0.get("B") or {})
        if (a.get("side") or "").lower() == (side or "").lower():
            return "A"
        if (b.get("side") or "").lower() == (side or "").lower():
            return "B"
    except Exception:
        pass
    return "none"


def log_event(kind: str, payload: dict):
    ensure_log_dir()
    path = os.path.join(LOG_DIR, f"mt5_trades_{date.today()}.jsonl")
    rec = {"ts": now_iso(), "kind": kind, **payload}
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def calc_risk_money(symbol: str, entry_price: float, sl_price: float, lots: float) -> float:
    """Approx risk in account currency for given lots using MT5 symbol parameters."""
    info = mt5.symbol_info(symbol)
    if info is None:
        raise RuntimeError("unknown_symbol")

    tick_size = float(getattr(info, "trade_tick_size", 0.0) or getattr(info, "point", 0.0))
    tick_value = float(getattr(info, "trade_tick_value", 0.0))
    if tick_size <= 0 or tick_value <= 0:
        tick_size = float(getattr(info, "point", 0.0))
        if tick_size <= 0:
            raise RuntimeError("symbol_tick_size_unavailable")
        if tick_value <= 0:
            raise RuntimeError("symbol_tick_value_unavailable")

    dist = abs(float(entry_price) - float(sl_price))
    if dist <= 0:
        raise RuntimeError("invalid_sl_distance")

    per_lot_risk = (dist / tick_size) * tick_value
    if per_lot_risk <= 0:
        raise RuntimeError("invalid_per_lot_risk")

    return float(lots) * per_lot_risk


def calc_lot_for_risk(symbol: str, entry_price: float, sl_price: float, equity: float) -> float:
    """Approx risk sizing using MT5 symbol parameters.

    Risk in account currency is approximated by:
      risk_money = abs(entry - sl) / tick_size * tick_value * lots

    Then lots = risk_money / (abs(entry-sl)/tick_size * tick_value)

    Note: For CFDs/crypto, tick_value/tick_size should make this work, but brokers differ.
    """
    info = mt5.symbol_info(symbol)
    if info is None:
        raise RuntimeError("unknown_symbol")

    tick_size = float(getattr(info, "trade_tick_size", 0.0) or getattr(info, "point", 0.0))
    tick_value = float(getattr(info, "trade_tick_value", 0.0))
    if tick_size <= 0 or tick_value <= 0:
        # Fallback: try tick() and use point
        tick_size = float(getattr(info, "point", 0.0))
        if tick_size <= 0:
            raise RuntimeError("symbol_tick_size_unavailable")
        if tick_value <= 0:
            raise RuntimeError("symbol_tick_value_unavailable")

    risk_money = (RISK_PER_TRADE_PCT / 100.0) * equity
    dist = abs(float(entry_price) - float(sl_price))
    if dist <= 0:
        raise RuntimeError("invalid_sl_distance")

    per_lot_risk = (dist / tick_size) * tick_value
    if per_lot_risk <= 0:
        raise RuntimeError("invalid_per_lot_risk")

    lots = risk_money / per_lot_risk

    # Round down to volume step
    vol_step = float(getattr(info, "volume_step", 0.01) or 0.01)
    vol_min = float(getattr(info, "volume_min", 0.01) or 0.01)
    vol_max = float(getattr(info, "volume_max", MAX_LOT) or MAX_LOT)
    lots = max(vol_min, min(lots, min(vol_max, MAX_LOT)))
    lots = (lots // vol_step) * vol_step
    lots = float(f"{lots:.8f}")
    if lots < vol_min:
        lots = vol_min
    return lots


def mt5_init_or_raise():
    if not LOGIN or not PASSWORD or not SERVER:
        raise RuntimeError("Missing MT5_LOGIN/MT5_PASSWORD/MT5_SERVER")

    kwargs = {"login": LOGIN, "password": PASSWORD, "server": SERVER}
    if MT5_PATH:
        kwargs["path"] = MT5_PATH

    ok = mt5.initialize(**kwargs)
    if not ok:
        raise RuntimeError(f"mt5.initialize failed: {mt5.last_error()}")


def mt5_shutdown():
    try:
        mt5.shutdown()
    except Exception:
        pass


def refresh_day_state():
    with STATE_LOCK:
        today = str(date.today())
        if STATE.day != today:
            # New day: reset counters
            STATE.day = today
            STATE.trades_today = 0
            STATE.kill_switch = False
            STATE.symbol_kills = {}
            STATE.strategy_kills = {}
            # set day_start_equity from current account equity
            ai = mt5.account_info()
            if ai is not None:
                STATE.day_start_equity = float(ai.equity)
                STATE.daily_pnl = 0.0
            # Auto-arm each new day (unless kill switch later trips)
            if AUTO_ARM:
                STATE.armed = True
    save_state_to_disk()


def update_pnl_and_kill():
    with STATE_LOCK:
        ai = mt5.account_info()
        if ai is None:
            return
        eq = float(ai.equity)
        if STATE.day_start_equity > 0:
            STATE.daily_pnl = eq - STATE.day_start_equity
            dd_pct = (-STATE.daily_pnl / STATE.day_start_equity) * 100.0 if STATE.daily_pnl < 0 else 0.0
            if dd_pct >= STATE.daily_max_dd_pct:
                STATE.kill_switch = True
                STATE.armed = False
    save_state_to_disk()


def _strategy_key(strategy: str) -> str:
    s = (strategy or "").strip()
    # Align with MT5 comment truncation: first 10 chars is our stable key.
    return s[:10] if s else ""


def _extract_strategy_key_from_comment(comment: str) -> str:
    c = (comment or "").strip()
    if c.startswith("brain|"):
        return _strategy_key(c.split("|", 1)[1])
    return ""


def _day_window():
    # local machine date boundaries (same basis bridge uses for dd)
    start = datetime.combine(date.today(), datetime.min.time())
    end = datetime.now()
    return start, end


def _net_of_deal(d) -> float:
    return float(getattr(d, "profit", 0.0) or 0.0) + float(getattr(d, "commission", 0.0) or 0.0) + float(getattr(d, "swap", 0.0) or 0.0) + float(getattr(d, "fee", 0.0) or 0.0)


def compute_intraday_breakers() -> dict:
    """Compute intraday per-symbol and per-strategy PnL and loss streaks from MT5 history.

    Output:
      {
        symbols: {sym: {pnl, trades, consec_losses}},
        strategies: {key: {pnl, trades, consec_losses}}
      }
    """
    start, end = _day_window()
    deals = mt5.history_deals_get(start, end)
    if deals is None:
        return {"symbols": {}, "strategies": {}}

    # group by position_id (closed trades only will have entry+exit)
    by_pos = {}
    for d in deals:
        pid = getattr(d, "position_id", None)
        if pid is None:
            continue
        by_pos.setdefault(int(pid), []).append(d)

    # Build trade records (one per position)
    trades = []
    for pid, ds in by_pos.items():
        ds = sorted(ds, key=lambda x: int(getattr(x, "time_msc", getattr(x, "time", 0)) or 0))
        entry = None
        exit_d = None
        for d in ds:
            if int(getattr(d, "entry", -1) or -1) == 0:
                entry = d
                break
        for d in ds:
            if int(getattr(d, "entry", -1) or -1) == 1:
                exit_d = d
                break
        if entry is None or exit_d is None:
            continue

        sym = getattr(entry, "symbol", "") or getattr(exit_d, "symbol", "")
        strat_key = _extract_strategy_key_from_comment(getattr(entry, "comment", "") or "")
        net = sum(_net_of_deal(x) for x in ds)
        t_close = int(getattr(exit_d, "time_msc", getattr(exit_d, "time", 0)) or 0)

        trades.append({"symbol": sym, "strategy": strat_key, "net": float(net), "t_close": t_close})

    # Aggregate pnl + trades count
    sym_stats = {}
    strat_stats = {}

    def ensure(dct, k):
        if k not in dct:
            dct[k] = {"pnl": 0.0, "trades": 0, "consec_losses": 0}
        return dct[k]

    for tr in trades:
        sym = tr["symbol"]
        sk = tr["strategy"]
        net = tr["net"]
        if sym:
            s = ensure(sym_stats, sym)
            s["pnl"] += net
            s["trades"] += 1
        if sk:
            s = ensure(strat_stats, sk)
            s["pnl"] += net
            s["trades"] += 1

    # Streaks + last losing close (based on close order)
    trades_sorted = sorted(trades, key=lambda x: x["t_close"])
    sym_streak = {}
    strat_streak = {}
    sym_last_loss_close = {}

    for tr in trades_sorted:
        net = tr["net"]
        sym = tr["symbol"]
        sk = tr["strategy"]
        t_close = int(tr.get("t_close") or 0)

        if sym:
            prev = sym_streak.get(sym, 0)
            sym_streak[sym] = (prev + 1) if net < 0 else 0
            if net < 0:
                sym_last_loss_close[sym] = t_close
        if sk:
            prev = strat_streak.get(sk, 0)
            strat_streak[sk] = (prev + 1) if net < 0 else 0

    for sym, n in sym_streak.items():
        if sym in sym_stats:
            sym_stats[sym]["consec_losses"] = int(n)
            if sym in sym_last_loss_close:
                sym_stats[sym]["last_loss_close_msc"] = int(sym_last_loss_close[sym])
    for sk, n in strat_streak.items():
        if sk in strat_stats:
            strat_stats[sk]["consec_losses"] = int(n)

    return {"symbols": sym_stats, "strategies": strat_stats}


def check_and_trip_circuit_breakers(symbol: str, strategy: str, equity: float) -> tuple[bool, dict]:
    """Return (blocked, payload).

    If a breaker condition is hit, it is persisted in STATE.*_kills and remains until next day.
    """
    sym = (symbol or "").strip()
    strat_key = _strategy_key(strategy)

    with STATE_LOCK:
        if sym and sym in (STATE.symbol_kills or {}):
            return True, {"error": "symbol_killed", "symbol": sym, **(STATE.symbol_kills.get(sym) or {})}
        if strat_key and strat_key in (STATE.strategy_kills or {}):
            return True, {"error": "strategy_killed", "strategy": strat_key, **(STATE.strategy_kills.get(strat_key) or {})}

    # compute stats live
    stats = compute_intraday_breakers()
    sym_stats = stats.get("symbols") or {}
    strat_stats = stats.get("strategies") or {}

    eq = float(equity or 0.0)
    sym_limit = -(SYMBOL_MAX_LOSS_PCT / 100.0) * eq if eq > 0 else None
    strat_limit = -(STRATEGY_MAX_LOSS_PCT / 100.0) * eq if eq > 0 else None

    nowts = now_iso()

    # symbol cooldown after last losing close
    if COOLDOWN_AFTER_LOSS_MIN > 0 and sym and sym in sym_stats:
        last_loss_msc = sym_stats.get(sym, {}).get("last_loss_close_msc")
        if last_loss_msc:
            now_msc = int(datetime.now(timezone.utc).timestamp() * 1000)
            if (now_msc - int(last_loss_msc)) < int(COOLDOWN_AFTER_LOSS_MIN * 60 * 1000):
                mins = int((int(COOLDOWN_AFTER_LOSS_MIN * 60 * 1000) - (now_msc - int(last_loss_msc))) / 60000) + 1
                return True, {"error": "cooldown_after_loss", "symbol": sym, "minutes_remaining": mins}

    # symbol breaker
    if sym and sym in sym_stats and sym_limit is not None:
        s = sym_stats[sym]
        pnl = float(s.get("pnl") or 0.0)
        trades = int(s.get("trades") or 0)
        streak = int(s.get("consec_losses") or 0)
        if pnl <= sym_limit and trades >= max(1, SYMBOL_MIN_TRADES_FOR_KILL):
            reason = f"symbol_dd_limit pnl={pnl:.2f} <= {sym_limit:.2f}"
        elif streak >= SYMBOL_MAX_CONSEC_LOSSES and trades >= max(1, SYMBOL_MIN_TRADES_FOR_KILL):
            reason = f"symbol_loss_streak {streak}"
        else:
            reason = ""
        if reason:
            with STATE_LOCK:
                STATE.symbol_kills[sym] = {"ts": nowts, "reason": reason, "pnl": pnl, "trades": trades, "consec_losses": streak}
            save_state_to_disk()
            log_event("circuit_kill", {"scope": "symbol", "symbol": sym, "strategy": strat_key, "reason": reason})
            return True, {"error": "symbol_killed", "symbol": sym, "ts": nowts, "reason": reason, "pnl": pnl, "trades": trades, "consec_losses": streak}

    # strategy breaker (only for bot strategies)
    if strat_key and strat_key in strat_stats and strat_limit is not None:
        s = strat_stats[strat_key]
        pnl = float(s.get("pnl") or 0.0)
        trades = int(s.get("trades") or 0)
        streak = int(s.get("consec_losses") or 0)
        if pnl <= strat_limit and trades >= max(1, STRATEGY_MIN_TRADES_FOR_KILL):
            reason = f"strategy_dd_limit pnl={pnl:.2f} <= {strat_limit:.2f}"
        elif streak >= STRATEGY_MAX_CONSEC_LOSSES and trades >= max(1, STRATEGY_MIN_TRADES_FOR_KILL):
            reason = f"strategy_loss_streak {streak}"
        else:
            reason = ""
        if reason:
            with STATE_LOCK:
                STATE.strategy_kills[strat_key] = {"ts": nowts, "reason": reason, "pnl": pnl, "trades": trades, "consec_losses": streak}
            save_state_to_disk()
            log_event("circuit_kill", {"scope": "strategy", "symbol": sym, "strategy": strat_key, "reason": reason})
            return True, {"error": "strategy_killed", "strategy": strat_key, "ts": nowts, "reason": reason, "pnl": pnl, "trades": trades, "consec_losses": streak}

    return False, {}


def require_auth(handler: BaseHTTPRequestHandler) -> bool:
    if not BRIDGE_TOKEN:
        return True
    auth = handler.headers.get("Authorization", "")
    return auth == f"Bearer {BRIDGE_TOKEN}"


def ensure_symbol_visible(symbol: str):
    info = mt5.symbol_info(symbol)
    if info is None:
        raise RuntimeError("unknown_symbol")
    if not info.visible:
        mt5.symbol_select(symbol, True)
    return info


def tf_from_str(s: str):
    s = (s or "").strip().upper()
    m = {
        "M1": mt5.TIMEFRAME_M1,
        "M5": mt5.TIMEFRAME_M5,
        "M15": mt5.TIMEFRAME_M15,
        "M30": mt5.TIMEFRAME_M30,
        "H1": mt5.TIMEFRAME_H1,
        "H4": mt5.TIMEFRAME_H4,
        "D1": mt5.TIMEFRAME_D1,
        "W1": mt5.TIMEFRAME_W1,
    }
    if s not in m:
        raise RuntimeError("invalid_timeframe")
    return m[s]


def get_rates(symbol: str, tf, count: int):
    ensure_symbol_visible(symbol)
    rates = mt5.copy_rates_from_pos(symbol, tf, 0, int(count))
    if rates is None or len(rates) == 0:
        raise RuntimeError("no_rates")
    return rates


def rate_to_dict(r):
    # r is numpy.void-like
    return {
        "time": int(r["time"]),
        "open": float(r["open"]),
        "high": float(r["high"]),
        "low": float(r["low"]),
        "close": float(r["close"]),
        "tick_volume": int(r["tick_volume"]),
    }


def get_day_stats(symbol: str):
    # Use broker/server D1 candle as the authoritative "day".
    d1 = get_rates(symbol, mt5.TIMEFRAME_D1, 1)[0]
    d1d = rate_to_dict(d1)

    tick = mt5.symbol_info_tick(symbol)
    last = float(tick.last) if tick and getattr(tick, "last", 0.0) else None
    bid = float(tick.bid) if tick and getattr(tick, "bid", 0.0) else None
    ask = float(tick.ask) if tick and getattr(tick, "ask", 0.0) else None

    day_range = float(d1d["high"] - d1d["low"])
    return {
        "symbol": symbol,
        "day": {
            "time": d1d["time"],
            "open": d1d["open"],
            "high": d1d["high"],
            "low": d1d["low"],
            "close": d1d["close"],
            "range": day_range,
        },
        "tick": {"last": last, "bid": bid, "ask": ask},
    }


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, payload: dict):
        """Send a JSON response.

        Clients (e.g., polling/status UIs) may disconnect mid-response; in that case we
        should not raise and spam tracebacks.
        """
        try:
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(payload, indent=2).encode("utf-8"))
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            # Client disconnected; nothing else to do.
            return

    def _read_json(self) -> dict:
        ln = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(ln) if ln else b"{}"
        return json.loads(raw.decode("utf-8"))

    def do_GET(self):
        if not require_auth(self):
            return self._send(401, {"error": "unauthorized"})

        try:
            mt5_init_or_raise()
            refresh_day_state()
            update_pnl_and_kill()

            parsed = urlparse(self.path)
            path = parsed.path
            qs = parse_qs(parsed.query or "")

            if path.startswith("/status"):
                ai = mt5.account_info()
                ti = mt5.terminal_info()
                # status uses a representative symbol for non-crypto window
                allowed, reason = trading_allowed_for_symbol("EURUSD")
                with STATE_LOCK:
                    st = asdict(STATE)
                return self._send(200, {
                    "ts": now_iso(),
                    "state": st,
                    "account": ai._asdict() if ai else None,
                    "terminal": ti._asdict() if ti else None,
                    "allowedSymbols": sorted(ALLOWED_SYMBOLS),
                    "riskPerTradePct": RISK_PER_TRADE_PCT,
                    "tradingWindow": {
                        "allowedNow": allowed,
                        "reason": reason,
                        "days": sorted(TRADING_DAYS),
                        "fridayCutoffLocal": FRIDAY_CUTOFF_LOCAL,
                    }
                })

            if path.startswith("/positions"):
                pos = mt5.positions_get() or []
                out = []
                for p in pos:
                    try:
                        out.append({
                            "ticket": int(p.ticket),
                            "symbol": p.symbol,
                            "type": int(p.type),
                            "volume": float(p.volume),
                            "price_open": float(p.price_open),
                            "sl": float(p.sl),
                            "tp": float(p.tp),
                            "profit": float(p.profit),
                            "time": int(p.time),
                        })
                    except Exception:
                        continue
                return self._send(200, {"ts": now_iso(), "count": len(out), "positions": out})

            if path.startswith("/journal"):
                ensure_log_dir()
                jpath = os.path.join(LOG_DIR, f"mt5_trades_{date.today()}.jsonl")
                try:
                    with open(jpath, "r", encoding="utf-8") as f:
                        lines = f.readlines()[-200:]
                    entries = [json.loads(x) for x in lines if x.strip()]
                except FileNotFoundError:
                    entries = []
                return self._send(200, {"ts": now_iso(), "entries": entries})

            if path.startswith("/ohlc"):
                symbol = (qs.get("symbol", [""])[0] or "").strip()
                tf_s = (qs.get("tf", ["D1"])[0] or "D1").strip()
                count = int(qs.get("count", ["1"])[0] or 1)
                tf = tf_from_str(tf_s)
                rates = get_rates(symbol, tf, count)
                out = [rate_to_dict(r) for r in rates]
                return self._send(200, {"ts": now_iso(), "symbol": symbol, "tf": tf_s.upper(), "rates": out})

            if path.startswith("/day_stats"):
                symbol = (qs.get("symbol", [""])[0] or "").strip()
                st = get_day_stats(symbol)
                return self._send(200, {"ts": now_iso(), **st})

            return self._send(404, {"error": "not found"})
        except Exception as e:
            return self._send(500, {"error": str(e)})
        finally:
            mt5_shutdown()

    def do_POST(self):
        if not require_auth(self):
            return self._send(401, {"error": "unauthorized"})

        try:
            mt5_init_or_raise()
            refresh_day_state()
            update_pnl_and_kill()

            if self.path.startswith("/arm"):
                # Arm is allowed any day; per-order checks enforce symbol windows.
                with STATE_LOCK:
                    if STATE.kill_switch:
                        return self._send(409, {"error": "kill_switch_active"})
                    STATE.armed = True
                save_state_to_disk()
                return self._send(200, {"ok": True, "state": asdict(STATE)})

            if self.path.startswith("/disarm"):
                with STATE_LOCK:
                    STATE.armed = False
                save_state_to_disk()
                return self._send(200, {"ok": True, "state": asdict(STATE)})

            if self.path.startswith("/order"):
                body = self._read_json()
                symbol = body.get("symbol")
                allowed, reason = trading_allowed_for_symbol(symbol)
                if not allowed:
                    return self._send(409, {"error": "outside_trading_window", "reason": reason, "symbol": symbol})
                side = body.get("side")  # buy|sell
                lot_raw = body.get("lot", None)
                sl = body.get("sl")  # price
                tp = body.get("tp")  # price
                strategy = body.get("strategy", "")
                comment = body.get("comment", "clawdbot-demo")

                with STATE_LOCK:
                    if STATE.kill_switch:
                        return self._send(409, {"error": "kill_switch_active"})
                    if not STATE.armed:
                        return self._send(409, {"error": "not_armed"})
                    if STATE.trades_today >= MAX_TRADES_PER_DAY:
                        return self._send(409, {"error": "max_trades_per_day"})

                if symbol not in ALLOWED_SYMBOLS:
                    return self._send(400, {"error": "symbol_not_allowed", "symbol": symbol})
                if side not in ("buy", "sell"):
                    return self._send(400, {"error": "invalid_side"})

                info = mt5.symbol_info(symbol)
                if info is None:
                    return self._send(400, {"error": "unknown_symbol"})
                if not info.visible:
                    mt5.symbol_select(symbol, True)

                tick = mt5.symbol_info_tick(symbol)
                if tick is None:
                    return self._send(500, {"error": "no_tick"})

                price = tick.ask if side == "buy" else tick.bid

                # Equity for risk & breakers
                ai = mt5.account_info()
                equity = float(ai.equity) if ai else 0.0

                # Circuit breakers (pre kill_switch): symbol/strategy daily stops
                blocked, payload = check_and_trip_circuit_breakers(symbol, strategy, equity)
                if blocked:
                    return self._send(409, payload)

                # Determine lot: explicit lot wins; otherwise compute from risk% if SL is provided.
                if lot_raw is None:
                    if sl is None:
                        return self._send(400, {"error": "lot_or_sl_required", "hint": "Provide lot, or provide SL to auto-size by risk%"})
                    lot = calc_lot_for_risk(symbol, float(price), float(sl), equity)

                    # Guardrail: if volume was clamped to min step/min lot, actual risk can exceed target.
                    try:
                        target = (RISK_PER_TRADE_PCT / 100.0) * equity
                        actual = calc_risk_money(symbol, float(price), float(sl), float(lot))
                        # Allow some slippage/rounding tolerance, but don't allow runaway risk.
                        if equity > 0 and actual > target * 1.35:
                            return self._send(409, {
                                "error": "risk_exceeds_target_after_rounding",
                                "symbol": symbol,
                                "target_risk": target,
                                "actual_risk": actual,
                                "lot": lot,
                                "price": float(price),
                                "sl": float(sl),
                                "risk_per_trade_pct": RISK_PER_TRADE_PCT,
                            })
                    except Exception as e:
                        # If we cannot compute risk, better to block than to guess.
                        return self._send(409, {"error": "risk_calc_failed", "symbol": symbol, "detail": str(e)})
                else:
                    lot = float(lot_raw)

                # Validate lot.
                # - If client provided an explicit lot, enforce per-symbol max.
                # - If bridge auto-sized the lot, respect broker min/step.
                #
                # Per-symbol cap:
                max_lot_sym = float(MAX_LOT_BY_SYMBOL.get(str(symbol).upper(), MAX_LOT) or MAX_LOT)

                vol_min = float(getattr(info, "volume_min", 0.0) or 0.0)
                if vol_min > 0 and max_lot_sym > 0 and vol_min > max_lot_sym:
                    return self._send(409, {
                        "error": "symbol_volume_min_exceeds_max_lot",
                        "symbol": symbol,
                        "volume_min": vol_min,
                        "maxLot": float(max_lot_sym),
                        "hint": "Increase per-symbol cap (MT5_MAX_LOT_BY_SYMBOL) or disable symbol; cannot place valid volume.",
                    })

                if lot_raw is None:
                    try:
                        lot = float(lot)
                    except Exception:
                        return self._send(400, {"error": "invalid_lot", "maxLot": float(max_lot_sym)})
                    # Defensive clamp for float/rounding overflow above max.
                    lot = min(lot, float(max_lot_sym))
                    # But never clamp below broker min.
                    if vol_min > 0:
                        lot = max(lot, vol_min)

                if lot <= 0 or (lot_raw is not None and lot > max_lot_sym):
                    return self._send(400, {"error": "invalid_lot", "maxLot": float(max_lot_sym)})
                order_type = mt5.ORDER_TYPE_BUY if side == "buy" else mt5.ORDER_TYPE_SELL

                # Filling mode: some symbols (notably crypto/CFDs) reject certain modes.
                # Prefer the symbol's own filling mode if available; else fall back to RETURN.
                sym_fill = getattr(info, "filling_mode", None)
                if sym_fill is None:
                    sym_fill = getattr(info, "trade_fill_mode", None)
                if sym_fill in (mt5.ORDER_FILLING_FOK, mt5.ORDER_FILLING_IOC, mt5.ORDER_FILLING_RETURN):
                    type_filling = int(sym_fill)
                else:
                    type_filling = int(mt5.ORDER_FILLING_RETURN)

                request = {
                    "action": mt5.TRADE_ACTION_DEAL,
                    "symbol": symbol,
                    "volume": lot,
                    "type": order_type,
                    "price": float(price),
                    "deviation": int(body.get("deviation", 20)),
                    "magic": int(body.get("magic", 20260201)),
                    "comment": comment,
                    "type_filling": type_filling,
                }
                if sl is not None:
                    request["sl"] = float(sl)
                if tp is not None:
                    request["tp"] = float(tp)

                def send_with_filling_fallback(req0: dict):
                    res0 = mt5.order_send(req0)
                    # If filling mode unsupported, retry with IOC then FOK.
                    try:
                        cmt = (res0.comment or "") if res0 else ""
                        rc = int(res0.retcode) if res0 else 0
                    except Exception:
                        cmt, rc = "", 0
                    if rc == mt5.TRADE_RETCODE_INVALID_FILL and "Unsupported filling mode" in cmt:
                        for fm in (mt5.ORDER_FILLING_IOC, mt5.ORDER_FILLING_FOK):
                            req1 = dict(req0)
                            req1["type_filling"] = int(fm)
                            res1 = mt5.order_send(req1)
                            # accept first non-invalid-fill response
                            try:
                                rc1 = int(res1.retcode) if res1 else 0
                            except Exception:
                                rc1 = 0
                            if rc1 != mt5.TRADE_RETCODE_INVALID_FILL:
                                return res1, req1
                        # fall back to original
                        return res0, req0
                    return res0, req0

                result, request_used = send_with_filling_fallback(request)

                # Count only successful submits/fills
                try:
                    ok_ret = int(result.retcode) if result else 0
                except Exception:
                    ok_ret = 0
                if ok_ret in (mt5.TRADE_RETCODE_DONE, mt5.TRADE_RETCODE_PLACED, mt5.TRADE_RETCODE_DONE_PARTIAL):
                    with STATE_LOCK:
                        STATE.trades_today += 1
                    save_state_to_disk()

                update_pnl_and_kill()

                # Determine plan reference (A/B/none) for audit
                plan = load_plan_ab_today()
                plan_ref = plan_ref_for_order(symbol, side, plan)

                # Log trade attempt (and result)
                try:
                    mt5_le = None
                    if result is None:
                        try:
                            mt5_le = mt5.last_error()
                        except Exception:
                            mt5_le = None

                    log_event("order", {
                        "strategy": strategy,
                        "symbol": symbol,
                        "side": side,
                        "plan_ref": plan_ref,
                        "lot": lot,
                        "sl": sl,
                        "tp": tp,
                        "price": float(price),
                        "request": request_used,
                        "result": result._asdict() if result else None,
                        "mt5_last_error": mt5_le,
                        "state": asdict(STATE),
                    })
                except Exception:
                    pass

                # If MT5 rejected the order, propagate a non-200 so the brain records it as order_error.
                # Special case: mt5.order_send can return None (infra/connection), which otherwise looks like retcode=0.
                if ok_ret not in (mt5.TRADE_RETCODE_DONE, mt5.TRADE_RETCODE_PLACED, mt5.TRADE_RETCODE_DONE_PARTIAL):
                    if result is None:
                        try:
                            le = mt5.last_error()
                        except Exception:
                            le = None
                        return self._send(503, {
                            "error": "mt5_order_send_none",
                            "last_error": le,
                            "ts": now_iso(),
                            "plan_ref": plan_ref,
                            "request": request_used,
                            "result": None,
                            "state": asdict(STATE),
                        })

                    try:
                        cmt = (result.comment or "")
                        rc = int(result.retcode)
                    except Exception:
                        cmt, rc = "", 0
                    return self._send(409, {
                        "error": "mt5_order_rejected",
                        "retcode": rc,
                        "comment": cmt,
                        "ts": now_iso(),
                        "plan_ref": plan_ref,
                        "request": request_used,
                        "result": result._asdict() if result else None,
                        "state": asdict(STATE),
                    })

                return self._send(200, {
                    "ts": now_iso(),
                    "plan_ref": plan_ref,
                    "request": request_used,
                    "result": result._asdict() if result else None,
                    "state": asdict(STATE),
                })

            return self._send(404, {"error": "not found"})

        except Exception as e:
            return self._send(500, {"error": str(e)})
        finally:
            mt5_shutdown()


def main():
    if not BRIDGE_TOKEN:
        print("WARNING: MT5_BRIDGE_TOKEN is empty; bridge has no auth.")

    # Load persisted state (armed, trades_today, day_start_equity, etc.)
    load_state_from_disk()

    # Best-effort: initialize MT5 once to refresh day state and optionally auto-arm.
    try:
        mt5_init_or_raise()
        refresh_day_state()
        update_pnl_and_kill()
        if AUTO_ARM:
            with STATE_LOCK:
                if not STATE.kill_switch:
                    STATE.armed = True
            save_state_to_disk()
    except Exception:
        # Don't prevent the HTTP server from starting.
        pass
    finally:
        mt5_shutdown()

    print(f"Starting MT5 bridge on http://{BRIDGE_HOST}:{BRIDGE_PORT} (auto_arm={AUTO_ARM})")
    httpd = HTTPServer((BRIDGE_HOST, BRIDGE_PORT), Handler)
    httpd.serve_forever()


if __name__ == "__main__":
    main()
