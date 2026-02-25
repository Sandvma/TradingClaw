import json
import datetime
import requests


def fetch_quotes():
    """Fetch quote data from TradingView's scanner endpoint.

    Observed column semantics:
      - close: last
      - change: change percent
      - change_abs: absolute change
    """
    url = "https://scanner.tradingview.com/global/scan"
    payload = {
        "symbols": {"tickers": ["TVC:DXY", "CBOE:VIX"], "query": {"types": []}},
        "columns": ["close", "change", "change_abs"],
    }
    r = requests.post(url, json=payload, headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
    r.raise_for_status()
    data = r.json()

    out = {}
    for row in (data.get("data") or []):
        sym = row.get("s")
        d = row.get("d") or []
        last = d[0] if len(d) > 0 else None
        change_pct = d[1] if len(d) > 1 else None
        change = d[2] if len(d) > 2 else None
        out[sym] = {
            "last": float(last) if last is not None else None,
            "change": float(change) if change is not None else None,
            "change_pct": float(change_pct) if change_pct is not None else None,
        }
    return out


def main():
    ts = (
        datetime.datetime.now(datetime.timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )

    symbols = {
        "DXY": {"last": None, "change": None, "change_pct": None},
        "VIX": {"last": None, "change": None, "change_pct": None},
    }

    try:
        quotes = fetch_quotes()
        symbols["DXY"] = quotes.get("TVC:DXY", symbols["DXY"])
        symbols["VIX"] = quotes.get("CBOE:VIX", symbols["VIX"])
    except Exception:
        # Per spec: write nulls if extraction fails.
        pass

    out = {"ts": ts, "source": "tradingview", "symbols": symbols}

    path = r"C:\Users\svmal\clawd\logs\tradingview_pulse.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
