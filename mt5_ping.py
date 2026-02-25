import os
import sys
from datetime import datetime

import MetaTrader5 as mt5

LOGIN = int(os.environ.get("MT5_LOGIN", "0"))
PASSWORD = os.environ.get("MT5_PASSWORD", "")
SERVER = os.environ.get("MT5_SERVER", "")


def die(msg: str, code: int = 1):
    print(msg, file=sys.stderr)
    sys.exit(code)


def main():
    if not LOGIN or not PASSWORD or not SERVER:
        die("Missing MT5_LOGIN / MT5_PASSWORD / MT5_SERVER env vars.")

    ok = mt5.initialize(login=LOGIN, password=PASSWORD, server=SERVER)
    if not ok:
        die(f"mt5.initialize failed: {mt5.last_error()}")

    ti = mt5.terminal_info()
    ai = mt5.account_info()

    print("OK")
    print(f"ts: {datetime.utcnow().isoformat()}Z")
    print(f"terminal: {ti}")
    print(f"account: {ai}")

    # A few useful symbols check
    for sym in ["EURUSD", "USDJPY", "GBPUSD", "XAUUSD", "US30", "NAS100", "SPX500", "GER40", "BTCUSD", "ETHUSD"]:
        info = mt5.symbol_info(sym)
        if info is None:
            continue
        if not info.visible:
            mt5.symbol_select(sym, True)
        tick = mt5.symbol_info_tick(sym)
        print(f"{sym}: bid={getattr(tick,'bid',None)} ask={getattr(tick,'ask',None)}")

    mt5.shutdown()


if __name__ == "__main__":
    main()
