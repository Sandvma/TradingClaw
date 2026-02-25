import requests, sys
url=sys.argv[1]
pat=sys.argv[2]
html=requests.get(url,headers={'User-Agent':'Mozilla/5.0'},timeout=30).text
idx=html.find(pat)
print('idx',idx)
if idx!=-1:
    print(html[idx:idx+1200])
