import MetaTrader5 as mt5

PATTERNS = [
    "NAS", "USTEC", "NASD", "NDX", "US100", "US-TECH", "TECH",
    "SPX", "US500", "SP500", "S&P", "SP",
    "DE40", "GER40", "DAX", "STOXX50", "EU50", "UK100",
]

if not mt5.initialize():
    print("mt5_init_failed", mt5.last_error())
    raise SystemExit(1)

all_syms = mt5.symbols_get() or []
print("total_symbols", len(all_syms))

for pat in PATTERNS:
    matches = [s for s in all_syms if pat.lower() in (s.name or "").lower()]
    # Heuristic: prioritize shorter names (index CFDs) before equities
    matches = sorted(matches, key=lambda x: len(x.name or ""))[:25]
    print(f"\npattern={pat} matches={len(matches)}")
    for s in matches:
        print(" ", s.name)

mt5.shutdown()
