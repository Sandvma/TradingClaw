import MetaTrader5 as mt5

CANDIDATES = [
    "XAGUSD",
    "SILVER",
    "SILVERUSD",
    "XAGUSD.m",
    "XAGUSD#",
]

if not mt5.initialize():
    print("mt5_init_failed", mt5.last_error())
    raise SystemExit(1)

print("probe_silver")
found = []
for s in CANDIDATES:
    info = mt5.symbol_info(s)
    if info is None:
        print(f"- {s:10s} MISSING")
        continue
    if not info.visible:
        mt5.symbol_select(s, True)
        info = mt5.symbol_info(s)
    tick = mt5.symbol_info_tick(s)
    bid = getattr(tick, "bid", None) if tick else None
    ask = getattr(tick, "ask", None) if tick else None
    print(f"- {s:10s} OK bid={bid} ask={ask} point={getattr(info,'point',None)} tick_value={getattr(info,'trade_tick_value',None)}")
    found.append(s)

if not found:
    # fallback: search by substring across all symbols
    all_syms = mt5.symbols_get() or []
    pats = ("xag", "silver")
    matches = [x.name for x in all_syms if any(p in (x.name or "").lower() for p in pats)]
    matches = sorted(matches, key=len)[:50]
    print("\nsubstring_matches (first 50 by shortest)")
    for m in matches:
        print(" ", m)

mt5.shutdown()
