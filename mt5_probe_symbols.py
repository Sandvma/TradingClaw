import MetaTrader5 as mt5

SYMS = [
    # FX core
    "EURUSD","GBPUSD","USDJPY",
    # FX add
    "USDCAD","USDCHF","AUDUSD","NZDUSD","EURJPY","GBPJPY",
    # Indices (broker CFDs)
    "US30","NAS100","SPX500","GER40",
]

if not mt5.initialize():
    print("mt5_init_failed", mt5.last_error())
    raise SystemExit(1)

print("symbol_probe")
for s in SYMS:
    info = mt5.symbol_info(s)
    if info is None:
        print(f"- {s:7s} MISSING")
        continue
    if not info.visible:
        mt5.symbol_select(s, True)
        info = mt5.symbol_info(s)
    tick = mt5.symbol_info_tick(s)
    bid = getattr(tick, "bid", None) if tick else None
    ask = getattr(tick, "ask", None) if tick else None
    point = getattr(info, "point", None)
    spread_points = None
    try:
        if bid and ask and point and point > 0:
            spread_points = (ask - bid) / point
    except Exception:
        spread_points = None

    print(
        f"- {s:7s} visible={bool(info.visible)} trade_mode={getattr(info,'trade_mode',None)} "
        f"bid={bid} ask={ask} spread_pts={spread_points} "
        f"vol_min={getattr(info,'volume_min',None)} step={getattr(info,'volume_step',None)} max={getattr(info,'volume_max',None)} "
        f"tick_value={getattr(info,'trade_tick_value',None)} tick_size={getattr(info,'trade_tick_size',None)}"
    )

mt5.shutdown()
