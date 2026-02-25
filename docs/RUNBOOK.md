# MT5 Trading Stack — Runbook (Sandro/Bill)

## Components
- **mt5_bridge.py**: execution gateway + risk guardrails (armed/kill_switch, DD limit, circuit breakers)
- **mt5_brain.py**: signal generation + candidate selection (uses market_pulse + market_context)
- **market_pulse_build.py**: hourly pulse (risk_mode/usd_bias/stress_mode + microstructure)
- **market_context_build.py + market_context_normalize.py**: daily macro calendar windows (currently FX high-impact)

## Start/Stop
### Start
- Bridge: `start_mt5_bridge.ps1`
- Brain: `start_mt5_brain.ps1`

### Stop
- Bridge: `stop_mt5_bridge.ps1`
- Brain: `stop_mt5_brain.ps1`

## Health checks
- MT5 status line: `python mt5_hourly_status.py`
- Positions: `python mt5_positions_now.py`
- Deals snapshot (MT5 API): `python mt5_deals_snapshot.py`

## Monitoring (alert-only)
- `mt5_status_monitor_alert.py` (hourly): alerts only on material change / OFFLINE / kill_switch / disarmed
- `mt5_brain_watchdog.py` (*/5m): restarts brain if down; alerts only when restarted/down
- `mt5_bridge_watchdog.py` (*/5m): restarts bridge if down; alerts only when restarted/down

## Risk / gates (high level)
- **kill_switch**: no new orders for the day.
- **stress_mode=deleveraging**: defensive posture.
- **JPY rule (added 2026-02-04):**
  - If deleveraging (conf>=0.7): block all JPY FX pairs.
  - Otherwise: widen JPY SL/TP ATR multipliers by **+30%** (autosize reduces lot).

## Logs & audit
- Bridge log: `logs/mt5_bridge_YYYY-MM-DD.log`
- Brain log: `logs/mt5_brain_YYYY-MM-DD.log`
- Trade journal (bridge): `logs/mt5_trades_YYYY-MM-DD.jsonl`
- Deals snapshot: `logs/mt5_deals_YYYY-MM-DD.json`
- VIP action register: `logs/vip_actions.jsonl`

## Telegram (Noticias VIP)
- Group triage is filtered into: **OPERATIVE / ROBUSTNESS / DISCARD**.
- OPERATIVE must include **verification (multi-source when feasible)**.
- DISCARD items are not DM-relayed.
