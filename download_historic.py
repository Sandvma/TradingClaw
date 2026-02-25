import os, datetime, csv, MetaTrader5 as mt5

# Credentials (already set in env when script runs)
login = int(os.getenv('MT5_LOGIN','52718884'))
password = os.getenv('MT5_PASSWORD','OF5$FdDqUUEfqO')
server = os.getenv('MT5_SERVER','ICMarketsSC-Demo')

if not mt5.initialize(login=login,password=password,server=server):
    print('Failed to init MT5:', mt5.last_error())
    raise SystemExit(1)

symbols = [
    'EURUSD','GBPUSD','USDJPY','USDCAD','USDCHF','AUDUSD','NZDUSD','EURJPY','GBPJPY',
    'XAUUSD','XAGUSD','XTIUSD','XBRUSD','US30','US500','USTEC','DE40','UK100','STOXX50','BTCUSD'
]

# 5 years back from today
end_dt = datetime.datetime.now()
start_dt = end_dt - datetime.timedelta(days=5*365)
# Convert to Unix timestamps
start_ts = int(start_dt.timestamp())
end_ts = int(end_dt.timestamp())

out_dir = os.path.join(os.getcwd(),'data','historic')
os.makedirs(out_dir, exist_ok=True)

for sym in symbols:
    rates = mt5.copy_rates_range(sym, mt5.TIMEFRAME_M5, start_dt, end_dt)
    if rates is None or len(rates)==0:
        print(f'No data for {sym}')
        continue
    csv_path = os.path.join(out_dir, f'{sym}_M5.csv')
    with open(csv_path, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['time','open','high','low','close','tick_volume','spread','real_volume'])
        for r in rates:
            # r.time is seconds since epoch
            writer.writerow([datetime.datetime.fromtimestamp(r.time).isoformat(), r.open, r.high, r.low, r.close, r.tick_volume, r.spread, r.real_volume])
    print(f'Saved {sym} to {csv_path}')

mt5.shutdown()
