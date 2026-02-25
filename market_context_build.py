import json
import os
from datetime import datetime, timezone, date

# V1: no transformers. This script writes market_context.json.
# Source priority:
# 1) TradingEconomics public API (guest) for today's calendar (auto)
# 2) Manual events file (market_context_manual.json) fallback

ROOT = os.path.dirname(__file__)
LOGS = os.path.join(ROOT, "logs")
OUT_PATH = os.path.join(LOGS, "market_context.json")
MANUAL_PATH = os.path.join(ROOT, "market_context_manual.json")


def now_iso():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def main():
    os.makedirs(LOGS, exist_ok=True)

    today = date.today()
    obj = None
    errors = []

    # Try automatic build from TradingEconomics API
    try:
        from market_context_fetch_te import build_market_context as build_te
        obj = build_te(today)
        if isinstance(obj, dict):
            obj["fetch_ok"] = True
    except Exception as e:
        errors.append(f"tradingeconomics: {type(e).__name__}: {e}")
        obj = None

    # Fallback #1: ForexFactory XML feed (more reliable than HTML scraping)
    # IMPORTANT: empty events is a valid outcome (no high-impact items today).
    # Do NOT overwrite a valid FF/TE context with manual/empty just because events=[].
    try:
        if obj is None or not (obj.get("events") or []):
            from market_context_fetch_ff import build_market_context as build_ff
            ff = build_ff(today)
            if isinstance(ff, dict):
                ff["fetch_ok"] = True
                obj = ff
    except Exception as e:
        errors.append(f"forexfactory_xml: {type(e).__name__}: {e}")

    # Fallback #2: manual file (only if both auto sources failed)
    if obj is None:
        if os.path.exists(MANUAL_PATH):
            with open(MANUAL_PATH, "r", encoding="utf-8") as f:
                obj = json.load(f)
            obj.setdefault("ts", now_iso())
            obj.setdefault("source", "manual")
            obj.setdefault("tz", "America/Costa_Rica")
            obj.setdefault("date", today.isoformat())
            obj.setdefault("fetch_ok", True)
        else:
            obj = {"ts": now_iso(), "source": "empty", "tz": "America/Costa_Rica", "date": today.isoformat(), "events": [], "fetch_ok": False}

    # Ensure minimum schema
    if isinstance(obj, dict):
        obj.setdefault("tz", "America/Costa_Rica")
        obj.setdefault("date", today.isoformat())
        obj.setdefault("events", [])
        obj.setdefault("fetch_ok", False)
        if errors:
            obj["errors"] = errors

    tmp = OUT_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    os.replace(tmp, OUT_PATH)

    print(f"WROTE {OUT_PATH} events={len(obj.get('events') or [])} source={obj.get('source')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
