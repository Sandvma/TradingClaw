import requests, json
url='https://scanner.tradingview.com/global/scan'
payload={
  'symbols': {'tickers':['TVC:DXY','CBOE:VIX'], 'query': {'types':[]}},
  'columns':['close','change','change_abs']
}
r=requests.post(url,json=payload,headers={'User-Agent':'Mozilla/5.0'},timeout=30)
print('status',r.status_code)
print(r.text[:1000])
