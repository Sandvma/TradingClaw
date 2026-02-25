import io,re,json
html=io.open('C:/Users/svmal/clawd/tmp_dxy.html',encoding='utf-8').read()
ms=list(re.finditer(r'<script[^>]+type="application/prs\.init-data\+json"[^>]*>(.*?)</script>', html, re.S))
print('count', len(ms))
for idx,m in enumerate(ms[:20]):
    raw=m.group(1)
    try:
        obj=json.loads(raw)
    except Exception:
        continue
    keys=set(obj.keys())
    interesting=[k for k in keys if any(s in k.lower() for s in ['symbol','quote','data','price','market','ticker','last','change'])]
    if interesting:
        print('idx',idx,'interesting_keys',interesting[:30])
        # dump small
        for k in interesting[:5]:
            v=obj.get(k)
            t=str(v)
            print(' ',k,'->',t[:200].replace('\n',' '))

# also search for strings in html
for needle in ['"last"', '"price"', '"change"', '"symbol":"TVC:DXY"', 'TVC:DXY', 'CBOE:VIX']:
    print(needle, html.find(needle))
