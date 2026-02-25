import requests
html=requests.get('https://www.tradingview.com/symbols/TVC-DXY/',headers={'User-Agent':'Mozilla/5.0'}).text
keys=['"lp"','"ch"','"chp"','last_price','lastPrice','price','change','percent']
for k in keys:
    print(k, html.find(k))
