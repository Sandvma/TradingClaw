import MetaTrader5 as mt5

if not mt5.initialize():
    print("mt5_init_failed", mt5.last_error())
    raise SystemExit(1)

pos = mt5.positions_get()
print("positions", 0 if pos is None else len(pos))

if pos:
    for p in pos:
        print(p.symbol, p.type, p.volume, p.price_open, p.profit)

mt5.shutdown()
