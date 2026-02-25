import json
import os
import sys
from collections import defaultdict, Counter

import MetaTrader5 as mt5

ROOT = os.path.dirname(__file__)
JOURNAL = os.path.join(ROOT, 'logs', f"mt5_trades_{__import__('datetime').date.today()}.jsonl")

MT5_PATH = os.environ.get('MT5_PATH','')
LOGIN=os.environ.get('MT5_LOGIN')
PASSWORD=os.environ.get('MT5_PASSWORD')
SERVER=os.environ.get('MT5_SERVER')


def init():
    return mt5.initialize(path=MT5_PATH or None, login=int(LOGIN), password=PASSWORD, server=SERVER)


def net_of_deal(d):
    return float(getattr(d,'profit',0.0) or 0.0) + float(getattr(d,'commission',0.0) or 0.0) + float(getattr(d,'swap',0.0) or 0.0) + float(getattr(d,'fee',0.0) or 0.0)


def main():
    if not os.path.exists(JOURNAL):
        print(json.dumps({'error':'journal_missing','path':JOURNAL}, ensure_ascii=False))
        return 1

    # collect successful orders -> position_id
    orders = []
    for line in open(JOURNAL,'r',encoding='utf-8'):
        if not line.strip():
            continue
        r=json.loads(line)
        if r.get('kind')!='order':
            continue
        res=r.get('result') or {}
        rc=int(res.get('retcode') or 0)
        if rc not in (10009,10008,10010):
            continue
        pid=int(res.get('order') or res.get('position_id') or r.get('order') or 0)
        # For DEAL, 'order' is the order ticket; position_id equals order for entries in netting.
        # We'll prefer res['order'] when present and later map via deals.
        orders.append({
            'ts': r.get('ts'),
            'symbol': r.get('symbol'),
            'strategy': (r.get('strategy') or '')[:10],
            'side': r.get('side'),
            'deal_ticket': int(res.get('deal') or 0),
            'order_ticket': int(res.get('order') or 0),
        })

    if not init():
        print(json.dumps({'error':'mt5_init_failed','last_error':mt5.last_error()}, ensure_ascii=False))
        return 2

    try:
        # Map each order/deal to position_id via deal lookup
        by_pos = defaultdict(lambda: {'symbols':Counter(), 'strategies':Counter(), 'deals':[]})
        for o in orders:
            dt = o['deal_ticket']
            if not dt:
                continue
            ds = mt5.history_deals_get(ticket=dt) or []
            if not ds:
                continue
            d0 = ds[0]
            pid = int(getattr(d0,'position_id',0) or 0)
            if not pid:
                continue
            by_pos[pid]['symbols'][o['symbol']]+=1
            by_pos[pid]['strategies'][o['strategy']]+=1

        # For each position_id fetch all deals and compute net
        pos_rows=[]
        strat_net=defaultdict(float)
        sym_net=defaultdict(float)
        total=0.0
        for pid, meta in by_pos.items():
            ds = mt5.history_deals_get(position=pid) or []
            net=sum(net_of_deal(d) for d in ds)
            total+=net
            sym = next(iter(meta['symbols'].keys()), '')
            strat = next(iter(meta['strategies'].keys()), '')
            sym_net[sym]+=net
            strat_net[strat]+=net
            pos_rows.append({'position_id':pid,'symbol':sym,'strategy':strat,'net':round(net,2),'deals':len(ds)})

        pos_rows=sorted(pos_rows, key=lambda x:x['net'])
        out={
            'positions': pos_rows,
            'by_symbol': {k: round(v,2) for k,v in sorted(sym_net.items(), key=lambda x:x[1])},
            'by_strategy': {k: round(v,2) for k,v in sorted(strat_net.items(), key=lambda x:x[1])},
            'total_net': round(total,2),
            'orders_ok': len(orders),
        }
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0
    finally:
        mt5.shutdown()


if __name__=='__main__':
    raise SystemExit(main())
