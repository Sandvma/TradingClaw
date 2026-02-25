# Changelog — Trading stack (high level)

## 2026-02-03
- Added TradingView pulse capture (hourly) -> `logs/tradingview_pulse.json`.
- Integrated TradingView DXY/VIX as complementary input in `market_pulse_build.py` (with freshness checks + warnings).
- Added sources/confidence fields to market_pulse output.
- Implemented circuit breakers (symbol/strategy) in `mt5_bridge.py` based on intraday history deals.
- Restricted strategies (e.g., ny_pullback/meanrev) to FX-only; added macro gate vs high-confidence USD bias.
- Added symbol universe updates (indices names, metals incl. XAGUSD) and cluster-based selection in brain.
- Set up Telegram group “Noticias VIP” workflow (triage + DM relay).

## 2026-02-04
- Hardened VIP triage: multi-source verification + filter OPERATIVE/ROBUSTNESS/DISCARD; DISCARD not DM-relayed.
- Fixed noisy status reporting: switched to alert-only via `mt5_status_monitor_alert.py`.
- Added watchdogs:
  - `mt5_brain_watchdog.py` (5m alert-only)
  - `mt5_bridge_watchdog.py` (5m alert-only)
- Added VIP action register (JSONL): `logs/vip_actions.jsonl` + schema + append helper.
- JPY volatility mitigation:
  - Block JPY FX pairs when `stress_mode=deleveraging` (conf>=0.7).
  - Widen JPY SL/TP ATR multipliers by +30%.
- Added energy instruments (WTI/Brent) to trading universe: `XTIUSD`, `XBRUSD`.
- Added rule-based specs for 3 candidate strategies (docs/strategies): Trend Pullback Continuation, ORB+Retest, Squeeze→Expansion.
