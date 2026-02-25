import os
import MetaTrader5 as mt5

PATTERNS = [
    "WTI", "USOIL", "XTI", "CL", "OIL", "OILWTI", "CRUDE",
    "BRENT", "UKOIL", "XBR", "BRN",
]

MT5_PATH = os.environ.get("MT5_PATH", "")
LOGIN = os.environ.get("MT5_LOGIN")
PASSWORD = os.environ.get("MT5_PASSWORD")
SERVER = os.environ.get("MT5_SERVER")


def mt5_init():
    if mt5.initialize(path=MT5_PATH or None):
        return True
    if LOGIN and PASSWORD and SERVER:
        return mt5.initialize(path=MT5_PATH or None, login=int(LOGIN), password=PASSWORD, server=SERVER)
    return False


if not mt5_init():
    print("mt5_init_failed", mt5.last_error())
    raise SystemExit(1)

all_syms = mt5.symbols_get() or []
print("total_symbols", len(all_syms))

seen = set()
for pat in PATTERNS:
    matches = [s for s in all_syms if pat.lower() in (s.name or "").lower()]
    # prioritize shorter names (CFDs) and those starting with common oil symbols
    matches = sorted(matches, key=lambda x: (len(x.name or ""), x.name or ""))[:30]
    print(f"\npattern={pat} matches={len(matches)}")
    for s in matches:
        name = s.name
        if not name:
            continue
        # avoid printing same symbol too many times across patterns
        if name in seen and pat not in ("WTI", "BRENT"):
            continue
        info = mt5.symbol_info(name)
        if info is None:
            continue
        if not info.visible:
            mt5.symbol_select(name, True)
            info = mt5.symbol_info(name)
        tick = mt5.symbol_info_tick(name)
        bid = getattr(tick, "bid", None) if tick else None
        ask = getattr(tick, "ask", None) if tick else None
        point = getattr(info, "point", None)
        spr = None
        try:
            if bid and ask and point and point > 0:
                spr = (ask - bid) / point
        except Exception:
            spr = None

        print(
            f"- {name:15s} visible={bool(info.visible)} trade_mode={getattr(info,'trade_mode',None)} "
            f"bid={bid} ask={ask} spread_pts={spr} vol_min={getattr(info,'volume_min',None)} step={getattr(info,'volume_step',None)}"
        )
        seen.add(name)

mt5.shutdown()
