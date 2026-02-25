import os
from datetime import datetime, date

import MetaTrader5 as mt5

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


def count_symbol(symbol: str) -> int:
    start = datetime.combine(date.today(), datetime.min.time())
    end = datetime.now()
    deals = mt5.history_deals_get(start, end)
    if deals is None:
        return 0
    # Count entry deals (buy/sell). In MT5 python, entry field: DEAL_ENTRY_IN (0) / OUT (1) / INOUT (2)
    out = 0
    for d in deals:
        try:
            if d.symbol != symbol:
                continue
            if int(getattr(d, "entry", 0)) == 0:
                out += 1
        except Exception:
            continue
    return out


if __name__ == "__main__":
    import sys
    sym = sys.argv[1] if len(sys.argv) > 1 else "EURUSD"
    if not mt5_init():
        print(0)
        raise SystemExit(1)
    try:
        print(count_symbol(sym))
    finally:
        mt5.shutdown()
