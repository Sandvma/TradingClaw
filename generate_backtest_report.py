import os, json, glob, datetime
import pandas as pd
import matplotlib.pyplot as plt

# Directories
logs_dir = os.path.join(os.getcwd(), 'logs')
report_dir = os.path.join(os.getcwd(), 'reports')
os.makedirs(report_dir, exist_ok=True)

# Find all deal JSON files
pattern = os.path.join(logs_dir, 'mt5_deals_*.json')
deal_files = sorted(glob.glob(pattern))

records = []
for fpath in deal_files:
    with open(fpath, 'r', encoding='utf-8') as f:
        data = json.load(f)
    for d in data.get('deals', []):
        comment = d.get('comment', '')
        strategy = 'unknown'
        if '|' in comment:
            parts = comment.split('|')
            if len(parts) >= 2:
                strategy = parts[1].split('_')[0]
        net = float(d.get('profit') or 0) + float(d.get('commission') or 0) + float(d.get('swap') or 0) + float(d.get('fee') or 0)
        ts = datetime.datetime.fromtimestamp(d.get('time', 0))
        records.append({'time': ts, 'strategy': strategy, 'net': net})

if not records:
    print('No deals found')
    exit(0)

df = pd.DataFrame(records)
df = df.sort_values('time')
# Cumulative net per strategy
df['cum'] = df.groupby('strategy')['net'].cumsum()

# Plot equity curves
plt.figure(figsize=(12,8))
for strat, sub in df.groupby('strategy'):
    if strat == 'unknown':
        continue
    plt.plot(sub['time'], sub['cum'], label=strat)
plt.title('Equity Curve per Strategy')
plt.xlabel('Time')
plt.ylabel('Cumulative Net P&L (USD)')
plt.legend()
plt.grid(True)
plt.tight_layout()
output_path = os.path.join(report_dir, 'backtest_equity.png')
plt.savefig(output_path)
print('Report generated at', output_path)

# Parameter sweep placeholder
print('=== Parameter sweep placeholder ===')
for sl in [1.2, 1.3, 1.4]:
    for tp in [1.4, 1.5, 1.6]:
        for cd in [20, 30, 45]:
            print(f'Would run back-test: SLx{sl} TPx{tp} cooldown={cd}min')
