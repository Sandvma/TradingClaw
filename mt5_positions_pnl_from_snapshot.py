import json
import sys
from collections import defaultdict


def main(path: str):
    obj = json.load(open(path, 'r', encoding='utf-8'))
    deals = obj.get('deals') or []

    net = defaultdict(float)
    sym = {}
    strat = {}

    for d in deals:
        pid = int(d.get('position_id') or 0)
        if not pid:
            continue
        net[pid] += float(d.get('profit') or 0) + float(d.get('commission') or 0) + float(d.get('swap') or 0) + float(d.get('fee') or 0)
        sym[pid] = d.get('symbol') or sym.get(pid, '')
        c = (d.get('comment') or '').strip()
        if c.startswith('brain|'):
            strat[pid] = (c.split('|', 1)[1] or '')[:10]

    items = sorted(net.items(), key=lambda x: x[1])
    out = []
    for pid, v in items:
        out.append({'position_id': pid, 'symbol': sym.get(pid,''), 'strategy': strat.get(pid,''), 'net': round(v, 2)})

    print(json.dumps({'positions': out}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print('Usage: python mt5_positions_pnl_from_snapshot.py logs/mt5_deals_YYYY-MM-DD.json')
        raise SystemExit(2)
    main(sys.argv[1])
