import re, json, sys, datetime
import requests

def fetch(url):
    r = requests.get(url, headers={
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36',
        'Accept-Language': 'en-US,en;q=0.9'
    }, timeout=30)
    r.raise_for_status()
    return r.text

def norm_minus(s: str) -> str:
    return s.replace('−','-')

def parse_float(s: str):
    if s is None: return None
    s = norm_minus(s)
    s = s.replace(',', '')
    try:
        return float(s)
    except Exception:
        return None

def extract_from_html(html: str, ticker: str):
    # Best effort: use a window.__initialState / embedded JSON if present.
    # Fallback: regex on compacted text around the ticker.
    # We try multiple patterns.

    # 1) Look for a JSON blob that contains "symbol":"TVC:DXY" and fields like "lp" (last price), "ch" (change), "chp" (change percent)
    # TradingView often uses quote data keys lp/ch/chp.
    ticker_norm = ticker.upper()
    candidates = []

    # Common quote packet keys: lp, ch, chp
    for sym in [f'TVC:{ticker_norm}', f'CBOE:{ticker_norm}']:
        # Find a nearby JSON object containing sym and lp/ch/chp
        # Grab up to ~1200 chars window and regex out values.
        for m in re.finditer(re.escape(sym), html):
            start = max(0, m.start()-800)
            end = min(len(html), m.end()+800)
            window = html[start:end]
            # lp
            lp = re.search(r'"lp"\s*:\s*([-+\d\.]+)', window)
            ch = re.search(r'"ch"\s*:\s*([-+\d\.]+)', window)
            chp = re.search(r'"chp"\s*:\s*([-+\d\.]+)', window)
            if lp and ch and chp:
                candidates.append((lp.group(1), ch.group(1), chp.group(1)))
                break
        if candidates:
            break

    if candidates:
        last_s, change_s, chp_s = candidates[0]
        return {
            'last': parse_float(last_s),
            'change': parse_float(change_s),
            'change_pct': parse_float(chp_s),
        }

    # 2) Regex on visible-like text: find ticker then three values
    # We'll strip tags to simplify.
    text = re.sub(r'<[^>]+>', ' ', html)
    text = re.sub(r'\s+', ' ', text)
    text = norm_minus(text)

    # percent pattern
    pct_pat = r'[-+]?\d+(?:\.\d+)?%'
    num_pat = r'[-+]?\d+(?:\.\d+)?'

    # Look for: TICKER ... last ... change ... change% (order)
    rgx = re.compile(rf'\b{re.escape(ticker_norm)}\b[^\d\-\+]*({num_pat})[^\d\-\+]*({num_pat})[^%]*({pct_pat})')
    m = rgx.search(text)
    if m:
        return {
            'last': parse_float(m.group(1)),
            'change': parse_float(m.group(2)),
            'change_pct': parse_float(m.group(3).replace('%','')),
        }

    return {'last': None, 'change': None, 'change_pct': None}


def main():
    urls = {
        'DXY': 'https://www.tradingview.com/symbols/TVC-DXY/',
        'VIX': 'https://www.tradingview.com/symbols/CBOE-VIX/',
    }
    out = {
        'ts': datetime.datetime.utcnow().replace(microsecond=0).isoformat()+'Z',
        'source': 'tradingview',
        'symbols': {}
    }

    for ticker, url in urls.items():
        try:
            html = fetch(url)
            out['symbols'][ticker] = extract_from_html(html, ticker)
        except Exception:
            out['symbols'][ticker] = {'last': None, 'change': None, 'change_pct': None}

    print(json.dumps(out, indent=2))

if __name__ == '__main__':
    main()
