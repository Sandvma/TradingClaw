# Strategy 03 — Volatility Squeeze → Expansion Breakout (SQZ-X)

## Goal
Trade the transition from compression to expansion using a measurable squeeze and a close-confirmed breakout.

## Universe
- FX majors (EURUSD/GBPUSD) and crosses (validate),
- Indices,
- Metals,
- Crypto,
- Energy.

## Parameters
Keep it simple—choose one squeeze measure:
Option A (no indicators):
- `SQUEEZE_N=12` M15 bars
- `SQUEEZE_THRESHOLD = 0.6 * median(M15_range over last 96 bars)`

Option B (single indicator allowed):
- Bollinger Band Width on M15 (period 20) below percentile threshold.

Breakout confirmation:
- `BREAK_BUFFER = 0.15 * ATR_M5`
- `EXPANSION_CONFIRM`: ATR_M5 rising vs last 5 bars.

Stops:
- `SL_ATR_MULT=1.3` (slightly wider by design)
- `TP_ATR_MULT=2.0`

## Definitions
- **Compression range** on M15: high/low of last SQUEEZE_N closed M15 candles.
- **Squeeze true** if average M15 candle range over that window is below threshold.
- **Breakout** if M5 closes above compression high + buffer (long) or below low - buffer (short).

## Entry logic (IF/THEN)
### Long
IF:
1) Squeeze true on M15 (compression)
2) Define box: box_high/box_low from last SQUEEZE_N M15 candles
3) M5 close > box_high + BREAK_BUFFER
4) ATR_M5(14) > average ATR_M5(14) of previous 5 M5 bars (expansion confirm)
THEN:
- Enter buy at M5 close (or stop above close).

### Short
Mirror.

## Stops / exits
- SL: opposite side of box (box_mid or box_low/high) OR SL_ATR_MULT * ATR_M5, whichever farther.
- TP: TP_ATR_MULT * ATR_M5 or trail with M5 swing points.
- Time stop: if after N=18 M5 bars no progress (price not at least +0.5R), exit.

## Gates
- In `risk_off`: prefer breakouts aligned with macro drift (optional).
- In `deleveraging`: require bigger buffer (e.g., 0.25*ATR_M5) and reduce size/slots.
- Respect news windows.

## Backtest plan
- Classify by session and by pre-squeeze duration.
- Measure breakout follow-through distribution (MFE).
- Sensitivity test on costs (spread*1.5).
