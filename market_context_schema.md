# Market Context Layer (local, no transformers)

## Goal
Provide the MT5 brain with daily context:
- High-impact macro events (by currency)
- Per-asset restriction windows around events
- A "sensitive mode" after events (A+ only)

## Output
`C:\Users\svmal\clawd\logs\market_context.json`

### Structure (v1)
```json
{
  "ts": "2026-02-03T00:00:00Z",
  "source": "manual_or_tradingeconomics",
  "tz": "America/Costa_Rica",
  "events": [
    {
      "time": "08:30",
      "ccy": "USD",
      "impact": "high",
      "title": "CPI m/m",
      "windows": {
        "block": ["08:15", "09:00"],
        "sensitive": ["09:00", "10:00"]
      }
    }
  ]
}
```

## Policy
For each event `impact=high`:
- Block window: -15 min to +30 min
- Sensitive window: +60 min after block ends

For `impact=medium`:
- Soft window (no block): -10 min to +15 min

For `impact=low`:
- Soft window (no block): -5 min to +10 min

Apply only to affected symbols.

## Currency universe
Current allowlist (should match your trading universe):
- USD, EUR, JPY, GBP, CAD, AUD, NZD, CHF
