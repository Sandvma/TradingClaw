from __future__ import annotations

import json
import os
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, WebSocket, HTTPException
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="MT5 Panel API", version="0.1.0")

# Allow the local PWA dev/prod servers to call this API.
# If you keep everything on Tailscale, this is safe enough for read-only.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET"],
    allow_headers=["*"],
)

ROOT = Path(__file__).resolve().parents[2]
LOGS = ROOT / "logs"
BRAIN_JSONL = LOGS / "mt5_brain.jsonl"
TRADES_JSONL = LOGS / f"mt5_trades_{datetime.now().date().isoformat()}.jsonl"

BRIDGE_URL = f"http://{os.environ.get('MT5_BRIDGE_HOST','127.0.0.1')}:{os.environ.get('MT5_BRIDGE_PORT','8787')}"
TOKEN = os.environ.get("MT5_BRIDGE_TOKEN", "")

POSITIONS_SNAPSHOT = LOGS / "mt5_positions_snapshot.json"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


@app.get("/")
def root():
    return {
        "name": "MT5 Panel API",
        "ok": True,
        "ts": now_iso(),
        "endpoints": ["/health", "/bridge/status", "/positions", "/tf/panel", "/events/recent", "/ws/events"],
    }


@app.get("/health")
def health():
    return {"ok": True, "ts": now_iso()}


@app.get("/bridge/status")
def bridge_status() -> Dict[str, Any]:
    if not TOKEN:
        raise HTTPException(status_code=500, detail="MT5_BRIDGE_TOKEN not set in API environment")
    req = urllib.request.Request(
        f"{BRIDGE_URL}/status",
        headers={"Authorization": f"Bearer {TOKEN}"},
    )
    try:
        raw = urllib.request.urlopen(req, timeout=5).read().decode("utf-8")
        return json.loads(raw)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"bridge_unreachable: {e}")


@app.get("/positions")
def positions() -> Dict[str, Any]:
    # Read-only proxy to the MT5 bridge (single MT5 connection owner).
    if not TOKEN:
        raise HTTPException(status_code=500, detail="MT5_BRIDGE_TOKEN not set in API environment")
    req = urllib.request.Request(
        f"{BRIDGE_URL}/positions",
        headers={"Authorization": f"Bearer {TOKEN}"},
    )
    try:
        raw = urllib.request.urlopen(req, timeout=5).read().decode("utf-8")
        return json.loads(raw)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"bridge_unreachable: {e}")


@app.get("/tf/panel")
def tf_panel(minutes: int = 60) -> Dict[str, Any]:
    # Read-only quick aggregation from brain jsonl
    p = BRAIN_JSONL
    if not p.exists():
        return {"ts": now_iso(), "window_minutes": minutes, "error": "no_brain_jsonl"}

    cut = time.time() - minutes * 60

    def parse_ts(s: str) -> Optional[float]:
        try:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
            return dt.timestamp()
        except Exception:
            return None

    blocks = 0
    errors = 0
    sent = 0
    top_sym: Dict[str, int] = {}
    top_strat: Dict[str, int] = {}
    top_must: Dict[str, int] = {}

    with p.open("r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                o = json.loads(line)
            except Exception:
                continue
            ts = o.get("ts")
            if isinstance(ts, str):
                tsv = parse_ts(ts)
                if tsv is not None and tsv < cut:
                    continue

            k = o.get("kind")
            if k == "order_sent":
                sent += 1
            elif k == "error" and o.get("msg") == "technical_filter_error":
                errors += 1
            elif k == "info" and o.get("msg") == "technical_filter_block":
                blocks += 1
                sym = (o.get("symbol") or "NA")
                strat = (o.get("strategy") or "NA")
                top_sym[sym] = top_sym.get(sym, 0) + 1
                top_strat[strat] = top_strat.get(strat, 0) + 1
                tf = o.get("tf")
                if isinstance(tf, dict):
                    for m in (tf.get("must_failed") or []):
                        m = str(m)
                        top_must[m] = top_must.get(m, 0) + 1

    def _top3(d: Dict[str, int]) -> List[list]:
        return sorted([[k, v] for k, v in d.items()], key=lambda kv: kv[1], reverse=True)[:3]

    return {
        "ts": now_iso(),
        "window_minutes": minutes,
        "tf_blocks": blocks,
        "tf_errors": errors,
        "order_sent": sent,
        "top_blocked_symbols": _top3(top_sym),
        "top_blocked_strategies": _top3(top_strat),
        "top_must_failed": _top3(top_must),
    }


@app.get("/events/recent")
def events_recent(limit: int = 200) -> Dict[str, Any]:
    limit = max(1, min(2000, int(limit)))
    p = BRAIN_JSONL
    if not p.exists():
        return {"ts": now_iso(), "events": [], "error": "no_brain_jsonl"}
    lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()[-limit:]
    out = []
    for ln in lines:
        ln = ln.strip()
        if not ln:
            continue
        try:
            out.append(json.loads(ln))
        except Exception:
            continue
    return {"ts": now_iso(), "events": out}


@app.websocket("/ws/events")
async def ws_events(ws: WebSocket):
    import asyncio

    await ws.accept()

    # Minimal tail-follow of brain jsonl.
    p = BRAIN_JSONL
    if not p.exists():
        await ws.send_json({"ts": now_iso(), "error": "no_brain_jsonl"})
        await ws.close()
        return

    # Start at end
    with p.open("r", encoding="utf-8", errors="ignore") as f:
        f.seek(0, 2)
        while True:
            chunk = f.readline()
            if not chunk:
                await ws.send_json({"ts": now_iso(), "kind": "heartbeat"})
                await asyncio.sleep(1)
                continue
            chunk = chunk.strip()
            if not chunk:
                continue
            try:
                await ws.send_json(json.loads(chunk))
            except Exception:
                # ignore malformed lines
                continue
