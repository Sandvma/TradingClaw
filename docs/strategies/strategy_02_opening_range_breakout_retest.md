# Strategy 02 — Opening Range Breakout + Retest (ORB-R)

## Goal
Exploit price discovery at session opens using a defined range and requiring a retest to filter fakeouts.

## Universe (best fit)
- Indices: US500, USTEC, US30
- Energy: XTIUSD (WTI), XBRUSD (Brent)
- Metals: XAUUSD/XAGUSD (optional)
- FX: can work on EURUSD/GBPUSD but validate separately.

## Session windows (Costa Rica time)
Define opening range windows; start simple:
- **London OR**: 02:00–02:30 CR (first 30 minutes after London open)
- **NY OR (indices/US)**: 07:30–08:00 CR (first 30 minutes after NY cash open)

(If DST changes, we adjust later; keep it explicit in config.)

## Parameters
- `OR_MINUTES=30`
- `BREAK_BUFFER = 0.1 * ATR_M5` (or fixed points per symbol)
- `RETEST_MAX_BARS=12` (max 12 M5 bars to retest after breakout)
- `SL_BUFFER = 0.2 * ATR_M5`
- `TP = OR_SIZE` (measured move) OR `2R`

## Definitions
- Opening Range High/Low computed from M5 highs/lows within the OR window.
- **Breakout** occurs when an M5 candle CLOSES beyond OR high/low by at least BREAK_BUFFER.
- **Retest** occurs when after breakout:
  - price trades back to within BREAK_BUFFER of the broken boundary, and
  - then closes again in breakout direction.

## Entry logic (IF/THEN)
### Long ORB-R
IF:
1) Current time is AFTER the OR window.
2) M5 close > OR_high + BREAK_BUFFER.
3) Within next RETEST_MAX_BARS, an M5 candle trades down to <= OR_high + BREAK_BUFFER (retest touch)
4) Next M5 candle closes back above OR_high + BREAK_BUFFER (rejection)
THEN:
- Enter **buy** at close of that rejection candle (or stop at its high).

### Short ORB-R
Mirror using OR_low.

## Stops / exits
- SL:
  - default: below OR_high - SL_BUFFER (for long), or above OR_low + SL_BUFFER (for short),
  - OR beyond retest swing.
- TP:
  - TP1 = OR_size (measured move) OR 1.5–2R
  - optional trail with M5 swing points.

## Gates / avoid conditions
- Do not trade during `market_context` block windows for affected currencies.
- If `stress_mode=deleveraging`: only allow ORB-R with retest (no pure breakout), and cap new exposure to 1.
- Skip if spread is abnormal (spread_over_atr_m15 above threshold).

## Backtest plan
- Evaluate separately for London OR and NY OR.
- Measure fakeout rate: breakouts without successful continuation > 1R.
- Use realistic slippage for indices/energy.
