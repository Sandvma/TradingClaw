import requests, re, json, sys

def fetch_html(url: str) -> str:
    r = requests.get(url, headers={
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36'
    }, timeout=30)
    r.raise_for_status()
    return r.text

def extract_lp_ch_chp(html: str):
    # TradingView often embeds symbol quote data with short keys:
    # lp = last price, ch = change, chp = change percent
    def first_float(key):
        m = re.search(rf'"{re.escape(key)}":(-?\d+(?:\.\d+)?)', html)
        return float(m.group(1)) if m else None

    lp = first_float('lp')
    ch = first_float('ch')
    chp = first_float('chp')
    return lp, ch, chp

if __name__ == '__main__':
    url = sys.argv[1]
    html = fetch_html(url)
    lp, ch, chp = extract_lp_ch_chp(html)
    print(json.dumps({'lp': lp, 'ch': ch, 'chp': chp}))
