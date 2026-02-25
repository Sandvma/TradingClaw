import MetaTrader5 as mt5

PATTERNS = ["NAS", "US100", "NAS100", "NQ", "SPX", "US500", "SP500", "GER", "DE40", "DAX", "EU50", "STOXX"]

if not mt5.initialize():
    print("mt5_init_failed", mt5.last_error())
    raise SystemExit(1)

all_syms = mt5.symbols_get()
print("total_symbols", 0 if all_syms is None else len(all_syms))

for pat in PATTERNS:
    matches = [s for s in (all_syms or []) if pat.lower() in (s.name or "").lower()]
    matches = matches[:30]
    print(f"\npattern={pat} matches={len(matches)}")
    for s in matches:
        print(" ", s.name)

mt5.shutdown()
