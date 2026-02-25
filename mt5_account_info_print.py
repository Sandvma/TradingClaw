import os
import MetaTrader5 as mt5

MT5_PATH = os.environ.get('MT5_PATH','')
LOGIN=os.environ.get('MT5_LOGIN')
PASSWORD=os.environ.get('MT5_PASSWORD')
SERVER=os.environ.get('MT5_SERVER')

ok = mt5.initialize(path=MT5_PATH or None, login=int(LOGIN), password=PASSWORD, server=SERVER)
print('initialize', ok, mt5.last_error())
ai = mt5.account_info()
if ai:
    print('login', ai.login)
    print('equity', ai.equity)
    print('balance', ai.balance)
else:
    print('account_info None')
mt5.shutdown()
