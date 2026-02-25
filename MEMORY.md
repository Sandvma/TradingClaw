# MEMORY.md

## Finance assistant preferences (Sandro)
- **Top priority:** keep assistant memory **updated** (write down decisions, changes, and lessons learned in `MEMORY.md` + daily notes).
- Role: personal finance + trading assistant; prioritize real/verifiable data with sources.
- Working style: treat Sandro as a colleague/teammate; be critical, detail-oriented, and discuss risks/tradeoffs. Default to proposing improvements rather than repeatedly asking "do you want X or Y?". Ask only when a decision changes risk/external side-effects.
- Trading style: Forex scalping/intradía.
- Default instruments: EURUSD, USDJPY, GBPUSD.
- Also cover: gold (XAUUSD), indices, and crypto.
- Daily risk limit: 2% of account.
- Useful sentiment/macro sources: https://hipcityreg-situation-monitor.vercel.app/ and https://fred.stlouisfed.org/.
- Scheduled Telegram reports (planned): Pre-NY 08:00 and Post-close 16:30 America/Costa_Rica (Mon-Fri).
- **Ops preference (2026-02-25):** Sandro quiere que Bill actúe como *news guard* monitoreando el sistema y tomando medidas para evitar exposición negativa ante noticias (pendiente definir reglas exactas de auto-acción: alert/pausa/cierre/kill switch + ventanas/umbrales).

## Trading Lessons (Updated 2026-02-05)
- Estrategia ORB_RETEST es la más rentable (55.6% win rate)
- Estrategias NY_PULLBACK_TREND y MEANREV_LIQUIDITY_SWEEP requieren ajustes urgentes
- TPC_PULLBACK debe suspenderse (solo 14.3% de éxito)
- XAUUSD, NZDUSD y GBPJPY son símbolos problemáticos que deben evitarse temporalmente
- Win rate inferior al 50% indica problemas estructurales en estrategias

## Market Events (Added 2026-02-05)
- Hoy se presentó un día particularmente volátil en los mercados financieros con múltiples eventos macroeconómicos que generaron movimientos significativos
- Se activaron medidas de protección como kill_switch temporal en nuevas posiciones de riesgo, revisión de stops en criptodivisas, y aplicación de stress_mode en el sistema de trading
- Bitcoin cayó -8.6% por debajo de $67,000 y Ethereum -10% bajo $2,000 en fuertes liquidaciones
- Datos de empleo preocupantes: Reporte Challenger mostró 108,435 recortes de empleo en enero (máximo desde 2009) y Revelio Labs indicó pérdida neta de 13,300 empleos no agrícolas, primera caída desde 2020
- Niveles técnicos críticos identificados en Bitcoin: $60,000 como stop loss definitivo y $66,660 como posible zona de rebote

## System Independence (MT5) (Added 2026-02-08)

## Recent Updates (2026-02-09‑10)
- 2026‑02‑09: Se introdujo `break‑even automático @ +1R` y `trailing stop ATR` en `mt5_position_manager.py` para estrategias de tendencia, mejorando la defensa de ganancias.
- 2026‑02‑09: Se añadió cooldown de 45 min tras cierre perdedor por símbolo (`MT5_COOLDOWN_AFTER_LOSS_MIN`) para evitar re‑entradas impulsivas.
- 2026‑02‑09: Se corrigió bloqueo del brain por `events=[]` y ahora solo bloquea si el contexto está faltante, stale, o `fetch_ok` es false.
- 2026‑02‑09: Se pausó ETHUSD (sólo BTCUSD permanece) debido a racha de pérdidas; se ajustó `mt5_brain_config.json`.
- 2026‑02‑09: Se mejoró el manejo de logs en los scripts `run_mt5_*_forever.ps1` evitando que stderr cause reinicios innecesarios.
- 2026‑02‑09: Se identificó cuello de botella en `risk_exceeds_target_after_rounding`; se planifica auto‑skip por símbolo y overrides de riesgo.
- 2026‑02‑10: Al inicio del día se activó `news_failsafe_usd_block_active` por `market_context.json` stale; se regeneró contexto y se aplicaron bloqueos USD para los eventos high‑impact de Retail Sales (12:30 CR) con ventana block 12:15‑13:00.
- 2026‑02‑10: Se implementó política de bloqueo solo para pares vinculados a la divisa de la noticia, no global.
- 2026‑02‑10: Se ejecutó corrección de contexto y se mantuvo operatividad sin interrupciones mayores.

- Objetivo: que el sistema MT5 opere end-to-end aunque Bill/Clawdbot esté caído.
- Notas de robustez (2026-02-09):
  - `market_context_build.py`: no degradar a manual/empty solo por `events=[]` (válido). Se agregó `fetch_ok` + `errors`.
  - `mt5_brain.py` news failsafe: ya no bloquea por `events=[]`; bloquea solo si context missing/stale/date!=hoy/fetch_ok=false.
  - `mt5_position_manager.py`: break-even @ +1R + trailing ATR (solo estrategias trend) para proteger ganancias.
  - `mt5_bridge.py`: cooldown tras cierre perdedor por símbolo (`MT5_COOLDOWN_AFTER_LOSS_MIN`) para evitar re-entradas por venganza.
- Implementado:
  - `run_mt5_brain_forever.ps1` (supervisor loop para `mt5_brain.py`).
  - `mt5_system_watchdog.py` (watchdog local: reinicia bridge/brain; registra `terminal.connected`, `kill_switch`, `armed`; y detecta `market_pulse.json` stale).
  - `mt5_brain.py`: guardrail para forzar *caution* si `logs/market_pulse.json` falta o está stale (>90 min).
  - `SETUP_MT5_AUTOSTART_TASKS_ADMIN.cmd`: script para registrar tareas ONSTART como SYSTEM (requiere CMD admin; hubo “Acceso denegado” al crear ONSTART sin elevación).
- Pendiente recomendado:
  - Crear tareas programadas ONSTART como SYSTEM para `run_mt5_bridge_forever.ps1` y `run_mt5_brain_forever.ps1` y hacer prueba de reboot.

## Strategy Logic Fixes (2026-02-10)
- Se auditó el funcionamiento “correcto” (criterio profesional) de ORB_RETEST y SQZ_EXPAND y se corrigieron errores de implementación.
- `signal_orb_retest`: fix crítico — ahora calcula el Opening Range **solo para el día local actual (CR)** (antes mezclaba días al filtrar solo por hh:mm).
- `signal_sqz_expand`: confirmación de expansión real — ahora exige expansión de volatilidad (ATR_now vs ATR_prev) + rango de vela de ruptura mínimo para evitar falsos breakouts.
- `ny_pullback_trend`: se añadió `session_window` configurable (default 07:30–11:00 CR). Se mantuvo **disabled** en config.
- `tpc_pullback`: se añadió `session_window` configurable y luego se dejó **disabled** por edge débil; se empezó diseño **v2 robusta**.
- `breakout_london_asia_range`: se añadió `session_window` configurable (soporta cruce de medianoche), evita mezclar días en el rango (usa barras de hoy) y filtro opcional de expansión ATR.
- `meanrev_liquidity_sweep`: se habilitó en config y se añadieron guardrails: filtro de régimen (H1 range), sweep mínimo vs ATR y `session_window`.

## Repo Hygiene (2026-02-11)
- Se corrigió la mezcla de sistemas: scripts/notas de backtests de estrategias MT5 se movieron fuera de `rl_trading/` a `backtests_mt5/` y `notes_mt5/`.

## MT5 Ops Hardening (2026-02-18)
- `mt5_brain_config.json` technical filter tightened: `min_points` 4→6, added must-haves (`ema_trend`,`sma200_bias`,`adx_strength`), ADX min_strength 25→30.
- `mt5_brain.py` technical filter changed to **fail-closed** via `technical_filter_gate()` (test hook `MT5_TF_FORCE_ERROR=1`): any TF exception blocks trades and logs symbol/strategy/side + traceback.
- `mt5_brain.py` `send_order_to_bridge()` made robust: always returns string body, and status=0 now includes exception type + repr (helps classify `bridge_unreachable` / `bridge_timeout`).
- `mt5_bridge.py` clamped auto-sized lot to `MAX_LOT` to prevent `400 invalid_lot` due to float/step edge cases.
- `mt5_position_manager.py` normalized strategy keys to first 10 chars to match MT5 comment truncation, ensuring trailing allowlist works (e.g., `ny_pullback_trend` → `ny_pullbac`).
- Added hourly TF panel cron reporting TF blocks/errors/order_sent (+ top blocked symbols/strategies).

## MT5 Ops Update (2026-02-20)
- Se removió NSSM (estaba en crash-loop) y se migró autostart del stack MT5 a **Task Scheduler ONSTART como SYSTEM**:
  - Tasks: `MT5_Bridge_Forever`, `MT5_Brain_Forever`, `MT5_PositionManager_Forever`.
  - Servicios eliminados: `MT5BridgeSupervisor`, `MT5BrainSupervisor`, `MT5PositionManagerSupervisor`.
- Fixes en `run_mt5_*_forever.ps1`:
  - Corrección de escaping/redirecciones al ejecutar via `cmd.exe /c` (PowerShell no acepta `\"` como escape de comillas).
  - Brain + position manager: logs únicos por arranque (timestamp) para evitar locks de archivo bajo SYSTEM.
- Dependencias para ejecución como SYSTEM:
  - `MetaTrader5` estaba instalado per-user; se instaló también en `C:\Python313\Lib\site-packages`.
  - Se instaló `tzdata` para resolver `ZoneInfoNotFoundError: 'UTC'`.
- Verificación final: `mt5_bridge.py`, `mt5_brain.py`, `mt5_position_manager.py` corriendo bajo `C:\Python313\python.exe`.

## MT5 Audit & Robustness Pass (2026-02-17)
- Se auditó el stack completo (brain + technical_filter + market_context + market_pulse/TradingView) y se corrigieron inconsistencias silenciosas.
- `technical_filter.py`:
  - Fix crítico: normalización de dirección (`buy/sell` vs `long/short`).
  - Se cambió a filtro **por scoring** (puntos + must-have) y se agregó meta logging para diagnóstico.
- `mt5_brain.py`:
  - Loguea meta de technical filter cuando bloquea.
  - Unificación de ventanas horarias con `hhmm_in_range()` (soporta cruce de medianoche) y se aplicó a estrategias + news context.
  - News context: `context_restriction()` ahora soporta `block|sensitive|soft|normal`.
  - Medium/low impact → **soft rules** (spread/ATR guard + reducción de riesgo) sin apagar el bot.
  - `sqz_expand` ahora respeta `squeeze_n` desde config.
  - `ny_pullback_trend` parametrizado: `pullback_ema_dist_max` y `swing_lookback_bars`.
  - `breakout_london_asia_range`: fix importante para ventanas 18:00–03:30 (range construido por sesión, no solo “hoy”).
  - TPC: se fuerza **v2 only** (v1 legacy deshabilitado a nivel de ejecución).
- `mt5_brain_config.json`:
  - Se agregó `technical_filters.scoring`.
  - Se agregó `news.soft_rules.min_atr_over_spread`.
  - Se agregó `regime.sep_threshold_default` + `sep_threshold_by_symbol` para clasificación trend/range por símbolo.
  - ORB retest se hizo parametrizable (`or_windows`, `break_buffer_atr`, `max_retest_bars`, `min_after_bars`).
- `market_context_*`:
  - Se amplió universo de divisas: USD/EUR/JPY/GBP + CAD/AUD/NZD/CHF.
  - Se incluyeron eventos **medium/low** con `windows.soft` (sin bloqueo), manteniendo `block/sensitive` para high.
- TradingView pulse / market pulse:
  - Se corrigió el cron “TradingView pulse capture” para ejecutar `node tradingview_pulse_capture.js` y producir `logs/tradingview_pulse.json` con schema correcto.
  - `market_pulse_build.py` quedó robusto ante payloads placeholder.
  - Se archivaron duplicados/temporales de TradingView a `_archive\tradingview_cleanup\`.
