import os, sys, json
import MetaTrader5 as mt5

MT5_PATH = os.environ.get('MT5_PATH','')
LOGIN=os.environ.get('MT5_LOGIN')
PASSWORD=os.environ.get('MT5_PASSWORD')
SERVER=os.environ.get('MT5_SERVER')

def init():
    return mt5.initialize(path=MT5_PATH or None, login=int(LOGIN), password=PASSWORD, server=SERVER)

if __name__=='__main__':
    if len(sys.argv)<2:
        print('Usage: python mt5_deal_by_ticket.py <ticket>')
        raise SystemExit(2)
    ticket=int(sys.argv[1])
    if not init():
        print('init_failed', mt5.last_error())
        raise SystemExit(1)
    try:
        deals = mt5.history_deals_get(ticket=ticket)
        if deals is None:
            print(json.dumps({'ticket':ticket,'error':'none','last_error':mt5.last_error()},ensure_ascii=False))
        else:
            print(json.dumps({'ticket':ticket,'count':len(deals),'deals':[d._asdict() for d in deals]},ensure_ascii=False))
    finally:
        mt5.shutdown()
