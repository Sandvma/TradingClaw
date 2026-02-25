# TPC_PULLBACK v2 (robusta) — Plan

## Problema actual
- TPC_PULLBACK muestra edge débil/inconsistente por ventana horaria y hoy fue una de las fuentes principales de pérdida.
- Falta de filtros de régimen/volatilidad + falta de validación de “continuation context”.

## Objetivo
Reducir señales de baja calidad (chop) y quedarnos con continuaciones con contexto real.

## Propuesta v2 (mínimo viable pero robusto)

### 1) Filtro de sesión
- Mantener `session_window` configurable.
- Default sugerido por sweep (EURUSD/GBPUSD): **13:00–16:30 CR**.

### 2) Filtro de régimen (H1)
Además de EMA20/EMA50 y slope, exigir uno de:
- ADX(14) H1 >= umbral (ej 18–22), o
- separación normalizada (|EMA20-EMA50|/price) >= umbral más alto cuando VIX sube.

### 3) Filtro de volatilidad (M15/M5)
- Exigir expansión vs baseline reciente:
  - ATR_M5_now >= 1.10 * ATR_M5_prev (o rango M5 promedio subiendo), y/o
  - rango M15 actual >= p60–p70 de rangos M15 de las últimas N velas.

### 4) Pullback “limpio” (M15)
- En vez de solo tocar EMA20, exigir:
  - 1–3 velas de pullback, sin cerrar 2 velas seguidas contra la tendencia, y
  - cierre de confirmación con cuerpo >= X% del rango (evitar dojis).

### 5) Trigger en M5 con estructura
- Swing break actual es corto (10 velas). Probar:
  - swing window 12–20, y
  - exigir que el break sea por close + buffer (ej 0.05*ATR_M5), no solo close > hi.

### 6) Risk/Execution guardrails
- Cooldown por símbolo tras pérdida (ya existe a nivel bridge): asegurar que aplica también a esta estrategia.
- Max 1 trade por símbolo por sesión.

## Validación (offline)
- Repetir `tpc_window_sweep.py` con v2 signals.
- Medir:
  - signals/day,
  - win_rate,
  - avg_ret (+ percentiles),
  - drawdown proxy.
- Walk-forward por años (ej. train 2018–2021, test 2022–2025).

## Deliverables
- `mt5_brain.py`: `signal_tpc_pullback_v2(...)` + config keys.
- `mt5_brain_config.json`: nuevos parámetros (thresholds).
- `rl_trading/backtests/tpc_v2_backtest.py` para validar.
