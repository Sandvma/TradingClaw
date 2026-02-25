import json
import os
from datetime import datetime, timezone

import MetaTrader5 as mt5

OUT_PATH = os.environ.get('MT5_POSITIONS_SNAPSHOT_PATH', r'C:\Users\svmal\clawd\logs\mt5_positions_snapshot.json')


def now_iso():
    return datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')


if not mt5.initialize():
    o = {"ts": now_iso(), "ok": False, "error": "mt5_init_failed", "last_error": mt5.last_error(), "positions": []}
    with open(OUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(o, f, ensure_ascii=False, indent=2)
    raise SystemExit(1)

pos = mt5.positions_get() or []
positions = []
for p in pos:
    positions.append({
        "ticket": int(p.ticket),
        "symbol": p.symbol,
        "type": int(p.type),
        "volume": float(p.volume),
        "price_open": float(p.price_open),
        "sl": float(p.sl),
        "tp": float(p.tp),
        "profit": float(p.profit),
        "time": int(p.time),
    })

mt5.shutdown()

snap = {
    "ts": now_iso(),
    "ok": True,
    "positions": positions,
    "count": len(positions),
}

with open(OUT_PATH, 'w', encoding='utf-8') as f:
    json.dump(snap, f, ensure_ascii=False, indent=2)

print('wrote', OUT_PATH, 'count', len(positions))
