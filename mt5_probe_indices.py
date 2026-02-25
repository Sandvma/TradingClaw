import MetaTrader5 as mt5

SYMS = ["US30","US500","USTEC","DE40","UK100","STOXX50"]

if not mt5.initialize():
    print("mt5_init_failed", mt5.last_error())
    raise SystemExit(1)

print("index_probe")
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
    spread_price = None
    try:
        if bid and ask:
            spread_price = (ask - bid)
        if bid and ask and point and point > 0:
            spread_points = (ask - bid) / point
    except Exception:
        pass

    print(
        f"- {s:7s} bid={bid} ask={ask} spread={spread_price} spread_pts={spread_points} "
        f"point={getattr(info,'point',None)} tick_size={getattr(info,'trade_tick_size',None)} tick_value={getattr(info,'trade_tick_value',None)} "
        f"vol_min={getattr(info,'volume_min',None)} step={getattr(info,'volume_step',None)}"
    )

mt5.shutdown()
