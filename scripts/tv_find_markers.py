import requests,sys
url=sys.argv[1]
html=requests.get(url,headers={'User-Agent':'Mozilla/5.0'},timeout=30).text
markers=['__initialState','initialState','window.initData','"quotes"','"quote"','symbol":','"symbol"']
for m in markers:
    print(m, html.find(m))
