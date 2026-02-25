import os
from datetime import datetime

import MetaTrader5 as mt5

LOGIN = int(os.environ.get("MT5_LOGIN", "0"))
PASSWORD = os.environ.get("MT5_PASSWORD", "")
SERVER = os.environ.get("MT5_SERVER", "")
MT5_PATH = os.environ.get("MT5_PATH", "")


def init():
    kwargs = {"login": LOGIN, "password": PASSWORD, "server": SERVER}
    if MT5_PATH:
        kwargs["path"] = MT5_PATH
    ok = mt5.initialize(**kwargs)
    if not ok:
        raise RuntimeError(f"mt5.initialize failed: {mt5.last_error()}")


def main():
    init()

    exclude = set([s.strip() for s in os.environ.get('MT5_EXCLUDE_SYMBOLS','').split(',') if s.strip()])

    positions = mt5.positions_get()
    if positions is None:
        print("positions_get returned None", mt5.last_error())
        mt5.shutdown()
        return

    print(f"{datetime.utcnow().isoformat()}Z positions={len(positions)}")

    for p in positions:
        symbol = p.symbol
        if symbol in exclude:
            print(f"SKIP {symbol} (excluded)")
            continue
        volume = p.volume
        ticket = p.ticket
        # Close by sending opposite deal
        tick = mt5.symbol_info_tick(symbol)
        if tick is None:
            print(f"{symbol} no tick; skipping")
            continue
        if p.type == mt5.POSITION_TYPE_BUY:
            order_type = mt5.ORDER_TYPE_SELL
            price = tick.bid
        else:
            order_type = mt5.ORDER_TYPE_BUY
            price = tick.ask

        req = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": symbol,
            "volume": volume,
            "type": order_type,
            "position": ticket,
            "price": float(price),
            "deviation": 30,
            "magic": 20260201,
            "comment": "clawdbot-flatten",
        }
        res = mt5.order_send(req)
        print({"ticket": ticket, "symbol": symbol, "volume": volume, "res": res._asdict() if res else None})

    mt5.shutdown()


if __name__ == "__main__":
    main()
