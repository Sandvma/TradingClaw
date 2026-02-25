import os, sys, json
import MetaTrader5 as mt5

MT5_PATH = os.environ.get('MT5_PATH','')
LOGIN=os.environ.get('MT5_LOGIN')
PASSWORD=os.environ.get('MT5_PASSWORD')
SERVER=os.environ.get('MT5_SERVER')


def init():
    return mt5.initialize(path=MT5_PATH or None, login=int(LOGIN), password=PASSWORD, server=SERVER)


def main(pid: int):
    if not init():
        print(json.dumps({'error':'init_failed','last_error':mt5.last_error()}, ensure_ascii=False))
        return 1
    try:
        deals = mt5.history_deals_get(position=pid)
        if deals is None:
            print(json.dumps({'position_id':pid,'count':0,'deals':[],'last_error':mt5.last_error()}, ensure_ascii=False))
            return 0
        out=[]
        for d in deals:
            dd=d._asdict()
            out.append({k:dd.get(k) for k in ['ticket','order','time','time_msc','type','entry','reason','volume','price','commission','swap','profit','fee','symbol','magic','comment','position_id']})
        print(json.dumps({'position_id':pid,'count':len(out),'deals':out}, ensure_ascii=False))
        return 0
    finally:
        mt5.shutdown()


if __name__=='__main__':
    if len(sys.argv)<2:
        print('Usage: python mt5_deals_by_position.py <position_id>')
        raise SystemExit(2)
    raise SystemExit(main(int(sys.argv[1])))
