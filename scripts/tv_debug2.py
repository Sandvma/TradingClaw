import requests,re,html as h
url='https://www.tradingview.com/symbols/TVC-DXY/'
text=requests.get(url,headers={'User-Agent':'Mozilla/5.0'},timeout=30).text
m=re.search(r'<meta[^>]+property="og:description"[^>]+content="([^"]+)"', text)
print('og:description', m.group(1)[:300] if m else None)
m2=re.search(r'<meta[^>]+name="description"[^>]+content="([^"]+)"', text)
print('description', m2.group(1)[:300] if m2 else None)
# also try twitter:description
m3=re.search(r'<meta[^>]+name="twitter:description"[^>]+content="([^"]+)"', text)
print('twitter:description', m3.group(1)[:300] if m3 else None)
