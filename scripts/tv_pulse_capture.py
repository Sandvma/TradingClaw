import json, datetime, re
from pathlib import Path
import requests

OUT_PATH = Path(r"C:\Users\svmal\clawd\logs\tradingview_pulse.json")

URLS = {
    'DXY': 'https://www.tradingview.com/symbols/TVC-DXY/',
    'VIX': 'https://www.tradingview.com/symbols/CBOE-VIX/',
}

HEADERS = {'User-Agent': 'Mozilla/5.0'}


def _pick_first(patterns, text):
    for pat in patterns:
        m = re.search(pat, text)
        if m:
            try:
                return float(m.group(1))
            except Exception:
                pass
    return None


def extract(html: str):
    # TradingView pages are heavily dynamic; we do best-effort from embedded JSON/meta.
    last = _pick_first([
        r'"last"\s*:\s*([-+]?\d+(?:\.\d+)?)',
        r'"lp"\s*:\s*([-+]?\d+(?:\.\d+)?)',
    ], html)

    change = _pick_first([
        r'"change"\s*:\s*([-+]?\d+(?:\.\d+)?)',
        r'"ch"\s*:\s*([-+]?\d+(?:\.\d+)?)',
    ], html)

    change_pct = _pick_first([
        r'"changePercent"\s*:\s*([-+]?\d+(?:\.\d+)?)',
        r'"chp"\s*:\s*([-+]?\d+(?:\.\d+)?)',
    ], html)

    # Fallback: og:description often includes: "... 104.12 +0.12 (+0.12%)"
    if last is None or change is None or change_pct is None:
        md = re.search(r'<meta[^>]+property="og:description"[^>]+content="([^"]+)"', html)
        if md:
            t = md.group(1)
            mm = re.search(r'([-+]?\d+(?:\.\d+)?)\s+([-+]?\d+(?:\.\d+)?)\s*\(([-+]?\d+(?:\.\d+)?)%\)', t)
            if mm:
                if last is None:
                    last = float(mm.group(1))
                if change is None:
                    change = float(mm.group(2))
                if change_pct is None:
                    change_pct = float(mm.group(3))

    return {'last': last, 'change': change, 'change_pct': change_pct}


def main():
    symbols = {}
    for sym, url in URLS.items():
        try:
            r = requests.get(url, headers=HEADERS, timeout=30)
            r.raise_for_status()
            symbols[sym] = extract(r.text)
        except Exception:
            symbols[sym] = {'last': None, 'change': None, 'change_pct': None}

    payload = {
        'ts': datetime.datetime.now(datetime.UTC).isoformat().replace('+00:00', 'Z'),
        'source': 'tradingview',
        'symbols': symbols,
    }

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(payload, ensure_ascii=False), encoding='utf-8')


if __name__ == '__main__':
    main()
