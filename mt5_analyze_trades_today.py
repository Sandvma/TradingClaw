import json
import os
from datetime import datetime, date

import MetaTrader5 as mt5

ROOT = os.path.dirname(__file__)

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


def main():
    if not mt5_init():
        print(json.dumps({"error": "mt5_init_failed", "last_error": mt5.last_error()}, ensure_ascii=False))
        return 1

    try:
        # Broker/server timezone is what matters here.
        start = datetime.combine(date.today(), datetime.min.time())
        end = datetime.now()

        deals = mt5.history_deals_get(start, end)
        if deals is None:
            print(json.dumps({"error": "no_deals", "last_error": mt5.last_error()}, ensure_ascii=False))
            return 0

        # Keep only trade deals (entry/exit). Some brokers include balance operations.
        trade_deals = [d._asdict() for d in deals if getattr(d, "type", None) is not None]

        total_profit = sum(float(d.get("profit", 0.0) or 0.0) for d in trade_deals)
        wins = [d for d in trade_deals if float(d.get("profit", 0.0) or 0.0) > 0]
        losses = [d for d in trade_deals if float(d.get("profit", 0.0) or 0.0) < 0]

        gross_win = sum(float(d.get("profit", 0.0) or 0.0) for d in wins)
        gross_loss = -sum(float(d.get("profit", 0.0) or 0.0) for d in losses)
        pf = (gross_win / gross_loss) if gross_loss > 0 else None
        winrate = (len(wins) / len(trade_deals)) if trade_deals else None

        out = {
            "window": {"start": start.isoformat(), "end": end.isoformat()},
            "counts": {"deals": len(trade_deals), "wins": len(wins), "losses": len(losses)},
            "pnl": {"net": total_profit, "gross_win": gross_win, "gross_loss": gross_loss, "profit_factor": pf, "winrate": winrate},
        }

        print(json.dumps(out, ensure_ascii=False))
        return 0
    finally:
        mt5.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
