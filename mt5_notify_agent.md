Cron agentTurn instructions (template):
1) Run `python mt5_notifier.py`.
2) Parse JSON output.
3) For each notification:
   - If kind=open: send Telegram: "📥 OPEN <symbol> <side> <vol> @ <price> (ts)"
   - If kind=close: send Telegram: "📤 CLOSE <symbol> <side> <vol> @ <price> | PnL: <pnl> USD (ts)"
4) If error, post a single alert to main session.
