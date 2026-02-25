import json, os, urllib.request
TOKEN_PATH = os.path.join(os.path.dirname(__file__), 'mt5_bridge_token.txt')
with open(TOKEN_PATH,'r',encoding='utf-8') as f: tok=f.read().strip()
url='http://127.0.0.1:8787/day_stats?symbol=XAUUSD'
req=urllib.request.Request(url, headers={'Authorization':'Bearer '+tok})
raw=urllib.request.urlopen(req, timeout=10).read().decode('utf-8')
print(raw)
