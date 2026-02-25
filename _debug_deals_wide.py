import os, json
from datetime import datetime, timedelta, date
import MetaTrader5 as mt5

MT5_PATH = os.environ.get('MT5_PATH','')
LOGIN=os.environ.get('MT5_LOGIN')
PASSWORD=os.environ.get('MT5_PASSWORD')
SERVER=os.environ.get('MT5_SERVER')

def init():
    if mt5.initialize(path=MT5_PATH or None):
        return True
    if LOGIN and PASSWORD and SERVER:
        return mt5.initialize(path=MT5_PATH or None, login=int(LOGIN), password=PASSWORD, server=SERVER)
    return False

if not init():
    print('init_failed', mt5.last_error())
    raise SystemExit(1)

try:
    # wide window around today
    start = datetime.combine(date.today(), datetime.min.time()) - timedelta(hours=12)
    end = datetime.now() + timedelta(hours=12)
    deals = mt5.history_deals_get(start, end) or []
    out=[]
    for d in deals:
        dd=d._asdict()
        if dd.get('magic')!=20260201: 
            continue
        out.append({k:dd.get(k) for k in ['ticket','order','time','time_msc','type','entry','position_id','reason','volume','price','commission','swap','profit','symbol','comment']})
    print(json.dumps({'start':start.isoformat(), 'end':end.isoformat(), 'count':len(out), 'deals':out}, ensure_ascii=False))
finally:
    mt5.shutdown()
