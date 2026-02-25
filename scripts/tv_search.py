import requests,sys
url=sys.argv[1]
term=sys.argv[2]
html=requests.get(url,headers={'User-Agent':'Mozilla/5.0'},timeout=30).text
print('count', html.count(term))
idx=html.find(term)
print('first',idx)
if idx!=-1:
    print(html[idx-200:idx+600])
