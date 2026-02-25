import requests, re, sys
url=sys.argv[1]
html=requests.get(url,headers={'User-Agent':'Mozilla/5.0'},timeout=30).text
idx=html.find('"lp"')
print('idx',idx)
print(html[idx-200:idx+200] if idx!=-1 else 'not found')
for pat in ['"symbol":"TVC:DXY"','TVC:DXY','DXY']:
    i=html.find(pat)
    print('pat',pat,'->',i)
