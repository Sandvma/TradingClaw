import json, re, math
from datetime import datetime, timezone
import requests

URLS = {
    'DXY': 'https://www.tradingview.com/symbols/TVC-DXY/',
    'VIX': 'https://www.tradingview.com/symbols/CBOE-VIX/',
}

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36',
    'Accept-Language': 'en-US,en;q=0.9',
}

num = r'[-+]?\d+(?:\.\d+)?'

# Best-effort extraction from embedded initial data.
PRICE_RE = re.compile(r'"trade"\s*:\s*\{\s*"price"\s*:\s*(' + num + r')')
CHANGE_RE = re.compile(r'"change"\s*:\s*(' + num + r')')
CHANGE_PCT_RE = re.compile(r'"change_percent"\s*:\s*(' + num + r')')


def ffloat(x):
    if x is None:
        return None
    try:
        # normalize Unicode minus just in case (though HTML tends to use '-')
        x = str(x).replace('−', '-').strip()
        return float(x)
    except Exception:
        return None


def extract(url: str):
    last = change = change_pct = None
    try:
        html = requests.get(url, headers=HEADERS, timeout=30).text
    except Exception:
        return last, change, change_pct

    m = PRICE_RE.search(html)
    if m:
        last = ffloat(m.group(1))

    # change_percent key is often absent; try anyway
    m = CHANGE_PCT_RE.search(html)
    if m:
        change_pct = ffloat(m.group(1))

    # change appears in performance_data; grab first numeric occurrence (usually the daily change)
    m = CHANGE_RE.search(html)
    if m:
        change = ffloat(m.group(1))

    # Derive pct if missing and we have last+change
    if change_pct is None and last is not None and change is not None:
        prev = last - change
        if prev not in (0.0, None) and not math.isclose(prev, 0.0):
            change_pct = (change / prev) * 100.0

    return last, change, change_pct


def main():
    out = {
        'ts': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
        'source': 'tradingview',
        'symbols': {},
    }

    for label, url in URLS.items():
        last, change, change_pct = extract(url)
        out['symbols'][label] = {
            'last': last,
            'change': change,
            'change_pct': change_pct,
            'label': label,
        }

    path = r'C:\Users\svmal\clawd\logs\tradingview_pulse.json'
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, separators=(',', ':'))


if __name__ == '__main__':
    main()
