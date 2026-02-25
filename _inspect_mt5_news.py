import MetaTrader5 as mt5

print('mt5 __version__', getattr(mt5,'__version__',None))

keys = [n for n in dir(mt5) if ('news' in n.lower() or 'calendar' in n.lower())]
print('candidates', keys)
