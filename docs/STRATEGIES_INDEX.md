# Strategy Specs (MT5 Brain)

These specs are written to be implementable with minimal ambiguity using the existing framework:
- Context: H1
- Confirm: M15
- Entry: M5

## Included
1) H1 Trend Pullback Continuation (TPC)
- Spec: `docs/strategies/strategy_01_trend_pullback_continuation.md`

2) Opening Range Breakout + Retest (ORB-R)
- Spec: `docs/strategies/strategy_02_opening_range_breakout_retest.md`

3) Volatility Squeeze → Expansion Breakout (SQZ-X)
- Spec: `docs/strategies/strategy_03_squeeze_expansion_breakout.md`

## Shared gates (apply to all)
- News windows: `market_context.json` block/sensitive rules.
- risk_mode / stress_mode from `market_pulse.json`.
- Spread sanity checks.

## Parameter philosophy
Keep parameters few and broad. Prefer stable thresholds (ATR multiples, range fractions) over indicator tuning.
