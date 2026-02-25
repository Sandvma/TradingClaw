import json
from datetime import datetime, timezone

import requests

SYMBOLS = {
    "DXY": "TVC:DXY",
    "VIX": "CBOE:VIX",
}
FIELDS = "close,change,change_abs"


def fetch_symbol(tv_symbol: str):
    url = f"https://scanner.tradingview.com/symbol?symbol={tv_symbol}&fields={FIELDS}"
    try:
        r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
        r.raise_for_status()
        data = r.json()
        last = float(data["close"]) if "close" in data and data["close"] is not None else None
        change = float(data["change_abs"]) if "change_abs" in data and data["change_abs"] is not None else None
        change_pct = float(data["change"]) if "change" in data and data["change"] is not None else None
        return {"last": last, "change": change, "change_pct": change_pct}
    except Exception:
        return {"last": None, "change": None, "change_pct": None}


def main(out_path: str):
    payload = {
        "ts": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "source": "tradingview",
        "symbols": {},
    }
    for k, tv in SYMBOLS.items():
        payload["symbols"][k] = fetch_symbol(tv)

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)


if __name__ == "__main__":
    main(r"C:\Users\svmal\clawd\logs\tradingview_pulse.json")
