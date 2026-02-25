import json
import yfinance as yf
from datetime import datetime
import os

def get_tradingview_pulse():
    # DXY and VIX symbols for Yahoo Finance
    # DXY: DX-Y.NYB (Dollar Index)
    # VIX: ^VIX (CBOE Volatility Index)
    
    symbols = {
        'DXY': 'DX-Y.NYB',  # Dollar Index
        'VIX': '^VIX'       # CBOE Volatility Index
    }
    
    result = {
        'ts': datetime.utcnow().isoformat() + 'Z',
        'source': 'yfinance',  # Using yfinance as source since we're getting from Yahoo Finance
        'symbols': {}
    }
    
    for key, symbol in symbols.items():
        try:
            ticker = yf.Ticker(symbol)
            info = ticker.history(period='1d')
            
            if not info.empty:
                current_data = info.iloc[-1]
                last = float(current_data['Close'])
                
                # Calculate change from previous close
                if len(info) > 1:
                    prev_close = float(info.iloc[-2]['Close'])
                    change = last - prev_close
                    change_pct = (change / prev_close) * 100
                else:
                    change = 0.0
                    change_pct = 0.0
                
                result['symbols'][key] = {
                    'last': last,
                    'change': round(change, 4),
                    'change_pct': round(change_pct, 4)
                }
            else:
                # If unable to fetch data, set to null
                result['symbols'][key] = {
                    'last': None,
                    'change': None,
                    'change_pct': None
                }
        except Exception as e:
            print(f"Error fetching data for {key}: {str(e)}")
            # On error, set to null
            result['symbols'][key] = {
                'last': None,
                'change': None,
                'change_pct': None
            }
    
    return result

if __name__ == "__main__":
    # Ensure logs directory exists
    os.makedirs('C:\\Users\\svmal\\clawd\\logs', exist_ok=True)
    
    # Get the pulse data
    pulse_data = get_tradingview_pulse()
    
    # Write to the required file
    output_file = 'C:\\Users\\svmal\\clawd\\logs\\tradingview_pulse.json'
    with open(output_file, 'w') as f:
        json.dump(pulse_data, f, indent=2)
    
    print(f"TradingView pulse data written to {output_file}")
    print(json.dumps(pulse_data, indent=2))