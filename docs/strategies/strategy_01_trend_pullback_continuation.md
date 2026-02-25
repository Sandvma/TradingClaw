# Strategy 01 — H1 Trend Pullback Continuation (TPC)

## Goal
Capture continuation in clear intraday trends by entering on pullbacks (not chasing).

## Universe
- FX majors & liquid crosses (EURUSD, GBPUSD, USDJPY, USDCAD, USDCHF, AUDUSD, NZDUSD, EURJPY, GBPJPY)
- Indices (US500/USTEC/US30) and energy can be enabled later after validation.

## Regime / gates (must pass)
**Global gates**
- If bridge `kill_switch=True` or `armed=False` → no trades.
- If `stress_mode=deleveraging` and conf>=0.7 → (existing policy) cap to 1 new position; additionally skip JPY pairs.
- If `risk_mode=risk_off` → allow only if trend aligns with macro (optional) and avoid indices if configured.

**Context gates (news)**
- If `context_restriction(symbol)=block` → no trades.
- If `sensitive` → allow max 1 trade per symbol per day (already implemented); also require stronger confirmation (see below).

## Parameters (keep minimal)
- `H1_EMA_FAST=20`, `H1_EMA_SLOW=50`
- `M15_EMA=20`
- `M5_ATR_PERIOD=14`
- `SL_ATR_MULT=1.2` (use existing default; per-symbol overrides allowed)
- `TP_ATR_MULT=1.6`
- `PULLBACK_ZONE`: within `±0.25 * M15_ATR(14)` of M15 EMA20 (or touches EMA20)

## Definitions
- **H1 trend UP** if:
  1) H1 close > EMA50, AND
  2) EMA20 > EMA50, AND
  3) EMA50 slope positive: EMA50(now) > EMA50(3 bars ago)
- **H1 trend DOWN** = inverse.

- **Pullback** (in trend UP): price trades below M15 EMA20 at least once in last N=6 M15 bars.

## Entry logic (IF/THEN)
### Long setup
IF:
1) H1 trend = UP
2) M15 pullback occurred AND current price is back in/near the pullback zone
3) M15 confirmation: last closed M15 candle closes bullish AND closes above M15 EMA20
THEN:
- Identify the pullback swing low on M5 (lowest low since pullback started).
- Identify the last M5 lower-high during pullback (LH).
- Place entry trigger: **buy** when M5 closes above that LH (or buy stop at LH + buffer).

### Short setup
Mirror:
- H1 trend DOWN
- M15 candle closes bearish and below M15 EMA20
- Sell when M5 closes below last higher-low during pullback.

## Stops / exits
- Stop loss:
  - Default: beyond pullback swing low/high OR `SL_ATR_MULT * ATR_M5` (whichever is farther).
- Take profit:
  - TP1 at +1R (optional partial), remainder:
    - fixed `TP_ATR_MULT * ATR_M5` OR
    - trail under latest M5 swing lows (long) / highs (short).

## Extra robustness filters (recommended)
- Skip trade if spread/ATR ratio is too high (already have microstructure checks for some symbols; extend if needed).
- Skip if H1 ATR percentile is very low (dead market).

## Notes for implementation
- All signals should be based on **closed candles** (M15 and M5) to avoid repaint.
- Keep at most 1 open position per cluster to avoid correlated stacking.

## Backtest plan
- Bucket by session: London vs NY vs Asia.
- Bucket by H1 ATR: low/med/high.
- Metrics: win rate, expectancy, PF, max DD, average MAE/MFE.
