import json
from pathlib import Path
from datetime import datetime, timezone, timedelta

p = Path('logs') / 'mt5_brain.jsonl'
if not p.exists():
    print('NO_FILE')
    raise SystemExit(2)

cut = datetime.now(timezone.utc) - timedelta(hours=1)

def parse_ts(s: str):
    try:
        return datetime.fromisoformat(s.replace('Z','+00:00'))
    except Exception:
        return None

from collections import Counter

sent = 0
blocks = 0
errors = 0

block_sym = Counter()
block_strat = Counter()
block_must = Counter()

# Keep a small sample of the most recent TF blocks with meta for quick diagnosis
samples = []

for line in p.open('r', encoding='utf-8', errors='ignore'):
    line = line.strip()
    if not line:
        continue
    try:
        o = json.loads(line)
    except Exception:
        continue

    ts = o.get('ts')
    if isinstance(ts, str):
        dt = parse_ts(ts)
        if dt and dt < cut:
            continue

    k = o.get('kind')
    if k == 'order_sent':
        sent += 1
    elif k == 'info' and o.get('msg') == 'technical_filter_block':
        blocks += 1
        sym = (o.get('symbol') or 'NA')
        strat = (o.get('strategy') or 'NA')
        side = (o.get('side') or 'NA')
        tf = o.get('tf') or {}

        block_sym[sym] += 1
        block_strat[strat] += 1

        if isinstance(tf, dict):
            for m in (tf.get('must_failed') or []):
                block_must[str(m)] += 1

            # Save a compact sample
            try:
                samples.append({
                    'ts': ts,
                    'symbol': sym,
                    'strategy': strat,
                    'side': side,
                    'points': tf.get('points'),
                    'min_points': tf.get('min_points'),
                    'must_failed': tf.get('must_failed'),
                })
            except Exception:
                pass
            # keep only last 5 samples
            if len(samples) > 5:
                samples = samples[-5:]
    elif k == 'error' and o.get('msg') == 'technical_filter_error':
        errors += 1

now = datetime.now(timezone.utc).isoformat().replace('+00:00','Z')
top_sym = block_sym.most_common(3)
top_strat = block_strat.most_common(3)
top_must = block_must.most_common(3)

print(json.dumps({
    'ts': now,
    'window': 'last_60m',
    'tf_blocks': blocks,
    'tf_errors': errors,
    'order_sent': sent,
    'top_blocked_symbols': top_sym,
    'top_blocked_strategies': top_strat,
    'top_must_failed': top_must,
    'samples': samples,
}, ensure_ascii=False))
