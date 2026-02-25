# vip_actions.jsonl schema

One JSON object per line. Append-only.

## Required fields
- `ts` (string, UTC ISO Z): timestamp when triage/action was recorded.
- `source` (object): where the item came from.
  - `channel` (string): e.g. `telegram`.
  - `chat_id` (string|number): e.g. `-5266469214`.
  - `message_id` (string|number|null)
  - `author` (string|null)
- `tag` (string): `OPERATIVE` | `ROBUSTNESS`.
- `title` (string): short label.
- `summary` (array of strings): 1–5 bullets.
- `verification` (object):
  - `status` (string): `verified` | `unverified` | `partial`.
  - `sources` (array of objects): each `{name,url,notes}` (url optional).
- `stance` (array of strings): 0–3 action bullets or `No action needed`.
- `decision` (object):
  - `action_taken` (string): `none` | `config_change` | `risk_adjust` | `freeze_symbol` | `kill_switch` | `backlog`.
  - `details` (object): free-form.
  - `owner_confirmed` (boolean): whether Sandro explicitly ok'd taking the action.

## Optional fields
- `gates` (object): `{risk_mode, usd_bias, stress_mode, news_windows, already_accounted}`
- `files_touched` (array of strings)
- `followups` (array of strings)
- `result` (object): post-action outcome if known.

## Example
```json
{"ts":"2026-02-04T15:48:00Z","source":{"channel":"telegram","chat_id":-5266469214,"message_id":123,"author":"user"},"tag":"OPERATIVE","title":"XAU > 5000","summary":["Gold crossed 5000"],"verification":{"status":"verified","sources":[{"name":"MT5","notes":"XAUUSD bid 5050.48 ask 5050.60"},{"name":"TradingView","url":"https://www.tradingview.com/symbols/XAUUSD/","notes":"~5051"}]},"stance":["Mark metals sensitive","No meanrev if deleveraging"],"decision":{"action_taken":"risk_adjust","details":{"sensitive_symbols":["XAUUSD","XAGUSD"]},"owner_confirmed":true}}
```
