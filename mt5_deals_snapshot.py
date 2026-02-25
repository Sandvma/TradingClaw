import json
import os
from datetime import datetime, date, timedelta, timezone
from zoneinfo import ZoneInfo

import MetaTrader5 as mt5

ROOT = os.path.dirname(__file__)
LOG_DIR = os.path.join(ROOT, "logs")
OUT = os.path.join(LOG_DIR, f"mt5_deals_{date.today()}.json")

MT5_PATH = os.environ.get("MT5_PATH", "")
LOGIN = os.environ.get("MT5_LOGIN")
PASSWORD = os.environ.get("MT5_PASSWORD")
SERVER = os.environ.get("MT5_SERVER")


def mt5_init():
    if mt5.initialize(path=MT5_PATH or None):
        return True
    if LOGIN and PASSWORD and SERVER:
        return mt5.initialize(path=MT5_PATH or None, login=int(LOGIN), password=PASSWORD, server=SERVER)
    return False


def _is_today_local(epoch_sec: int, tz: ZoneInfo) -> bool:
    try:
        dt = datetime.fromtimestamp(int(epoch_sec), tz=timezone.utc).astimezone(tz)
        return dt.date() == datetime.now(tz).date()
    except Exception:
        return False


def main():
    os.makedirs(LOG_DIR, exist_ok=True)
    if not mt5_init():
        print(json.dumps({"error": "mt5_init_failed", "last_error": mt5.last_error()}, ensure_ascii=False))
        return 1

    tz = ZoneInfo("America/Costa_Rica")

    try:
        # Robust window: fetch last 48h of deals in UTC and then filter by local date.
        # This avoids ambiguity in MT5 Python datetime timezone handling.
        end_utc = datetime.now(timezone.utc)
        start_utc = end_utc - timedelta(days=2)

        deals = mt5.history_deals_get(start_utc, end_utc)
        if deals is None:
            obj = {"error": "no_deals", "last_error": mt5.last_error()}
        else:
            all_deals = [d._asdict() for d in deals]
            today = [d for d in all_deals if _is_today_local(d.get("time"), tz)]
            obj = {
                "window": {"start": start_utc.isoformat(), "end": end_utc.isoformat(), "filter": "local_date"},
                "tz": "America/Costa_Rica",
                "date": str(datetime.now(tz).date()),
                "deals": today,
                "deals_total_raw": len(today),
            }

        tmp = OUT + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False)
        os.replace(tmp, OUT)
        print(f"WROTE {OUT} deals={len(obj.get('deals') or [])}")
        return 0
    finally:
        mt5.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
