# tradingview_pulse.json schema (local)

File: `logs/tradingview_pulse.json`

Purpose: lightweight hourly snapshot from TradingView symbol pages (browser automation). Used as *complementary* macro context when broker quotes are missing or for sanity checks.

## Example
```json
{
  "ts": "2026-02-03T12:05:00Z",
  "source": "tradingview",
  "symbols": {
    "DXY": {"last": 97.622, "change": 0.018, "change_pct": 0.02},
    "VIX": {"last": 16.23, "change": -0.11, "change_pct": -0.67}
  }
}
```

Notes:
- `change_pct` is percent units (e.g. 0.02 means 0.02%).
- Values may be `null` if extraction fails.
