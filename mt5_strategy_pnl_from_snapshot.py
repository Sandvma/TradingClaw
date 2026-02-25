import json
import os
from collections import defaultdict

ROOT = os.path.dirname(__file__)
# Dynamically select the most recent mt5_deals_YYYY-MM-DD.json file
import glob
files = glob.glob(os.path.join(ROOT, 'logs', 'mt5_deals_*.json'))
latest_path = max(files, key=os.path.getmtime) if files else None
path = latest_path

with open(path, 'r', encoding='utf-8') as f:
    obj = json.load(f)

deals = obj.get('deals') or []

# Group by position_id
pos = defaultdict(list)
for d in deals:
    pid = d.get('position_id') or d.get('positionId')
    pos[pid].append(d)

# Identify entry comment as strategy tag
strat_pnl = defaultdict(float)
strat_trades = defaultdict(int)
strat_wins = defaultdict(int)

for pid, ds in pos.items():
    # entry deal(s): entry==0 and comment starts with brain|
    entry = None
    for d in ds:
        if int(d.get('entry', -1)) == 0 and str(d.get('comment','')).startswith('brain|'):
            entry = d
            break
    if not entry:
        continue
    comment = entry.get('comment','')
    # normalize to full strategy name if truncated
    if comment.startswith('brain|'):
        strat = comment.split('|',1)[1]
    else:
        strat = 'unknown'

    net = 0.0
    for d in ds:
        net += float(d.get('profit') or 0.0)
        net += float(d.get('commission') or 0.0)
        net += float(d.get('swap') or 0.0)
        net += float(d.get('fee') or 0.0)

    strat_pnl[strat] += net
    strat_trades[strat] += 1
    if net > 0:
        strat_wins[strat] += 1

# Sort
rows = sorted(strat_pnl.items(), key=lambda x: x[1])
print('strategy_pnl (snapshot)')
for strat, pnl in rows:
    n = strat_trades[strat]
    w = strat_wins[strat]
    wr = (w/n)*100 if n else 0
    print(f'{strat:22s} pnl={pnl:8.2f}  trades={n:2d}  win%={wr:5.1f}')
