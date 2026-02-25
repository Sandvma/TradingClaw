# MT5 Panel API (FastAPI)

Read-only API for monitoring the MT5 trading system (bridge/brain/PM).

## Endpoints (planned)
- `GET /health`
- `GET /bridge/status`
- `GET /positions`
- `GET /tf/panel?minutes=60`
- `GET /events/recent?limit=200`
- `WS /ws/events` (tail brain + trades journals)

## Security
For out-of-home access, prefer a private overlay network:
- Tailscale (recommended)
- WireGuard

Expose the API only on the private network (no public internet) or behind a reverse proxy with auth.

## Run
Install deps:

```bat
C:\Python313\python.exe -m pip install -r requirements.txt
```

Start:

```bat
C:\Python313\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8788
```
