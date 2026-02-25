import json
import pandas as pd
from datetime import datetime
import os
from collections import defaultdict

def load_mt5_deals(date_str):
    """Load MT5 deals for a specific date"""
    filename = f"logs/mt5_deals_{date_str}.json"
    if os.path.exists(filename):
        with open(filename, 'r') as f:
            data = json.load(f)
            return data.get('deals', [])
    return []

def analyze_losing_patterns():
    """Analyze losing patterns across all available data"""
    # Find all available deal files
    import glob
    deal_files = glob.glob("logs/mt5_deals_*.json")
    
    # Extract dates from filenames
    dates = []
    for file in deal_files:
        date_part = file.split('_')[-1].replace('.json', '')
        dates.append(date_part)
    
    dates.sort()  # Sort chronologically
    
    all_positions = []
    
    # Process each date
    for date in dates:
        deals = load_mt5_deals(date)
        
        if not deals:
            continue
            
        # Group deals by position_id to form complete trades
        positions = defaultdict(list)
        for deal in deals:
            positions[deal['position_id']].append(deal)
        
        # Calculate profit/loss per position
        for pos_id, pos_deals in positions.items():
            # Sort deals by time
            pos_deals.sort(key=lambda x: x['time'])
            
            symbol = pos_deals[0]['symbol']
            volume = pos_deals[0]['volume']
            entry_time = datetime.fromtimestamp(pos_deals[0]['time']).strftime('%H:%M:%S')
            entry_timestamp = pos_deals[0]['time']
            
            # Calculate total profit/loss for this position
            total_profit = sum(d['profit'] for d in pos_deals)
            total_commission = sum(d['commission'] for d in pos_deals)
            net_pnl = total_profit + total_commission
            
            # Find exit time (last deal in position)
            exit_time = datetime.fromtimestamp(pos_deals[-1]['time']).strftime('%H:%M:%S') if len(pos_deals) > 1 else 'OPEN'
            
            # Determine if it was a winning or losing trade
            is_winner = net_pnl > 0
            
            # Extract strategy from comment
            comment = pos_deals[0].get('comment', '')
            strategy = 'unknown'
            if '|' in comment:
                strategy = comment.split('|')[1] if len(comment.split('|')) > 1 else 'unknown'
            elif comment.startswith('brain'):
                strategy = comment.replace('brain|', '') if 'brain|' in comment else 'unknown'
            else:
                strategy = comment
            
            all_positions.append({
                'date': date,
                'position_id': pos_id,
                'symbol': symbol,
                'volume': volume,
                'entry_time': entry_time,
                'exit_time': exit_time,
                'gross_pnl': total_profit,
                'commission': total_commission,
                'net_pnl': net_pnl,
                'is_winner': is_winner,
                'deals_count': len(pos_deals),
                'comment': comment,
                'strategy': strategy,
                'timestamp': entry_timestamp
            })
    
    df = pd.DataFrame(all_positions)
    
    print("=== ANÁLISIS DETALLADO DE TRADES PERDEDORES ===\n")
    
    # Overall statistics
    total_trades = len(df)
    winning_trades = len(df[df['is_winner']])
    losing_trades = len(df[~df['is_winner']])
    
    print(f"Total trades analizados: {total_trades}")
    print(f"Trades ganadores: {winning_trades} ({winning_trades/total_trades*100:.1f}%)")
    print(f"Trades perdedores: {losing_trades} ({losing_trades/total_trades*100:.1f}%)")
    print(f"Pérdida total acumulada: ${df[~df['is_winner']]['net_pnl'].sum():.2f}")
    print(f"Ganancia total acumulada: ${df[df['is_winner']]['net_pnl'].sum():.2f}")
    print()
    
    # Analyze by strategy
    print("--- ANÁLISIS POR ESTRATEGIA ---")
    strategy_stats = df.groupby('strategy').agg({
        'net_pnl': ['count', 'sum', 'mean'],
        'is_winner': lambda x: (x == True).sum()
    }).round(2)
    
    strategy_stats.columns = ['total_trades', 'total_pnl', 'avg_pnl', 'winners']
    strategy_stats['win_rate'] = (strategy_stats['winners'] / strategy_stats['total_trades'] * 100).round(1)
    strategy_stats['losers'] = strategy_stats['total_trades'] - strategy_stats['winners']
    
    print(strategy_stats.sort_values('avg_pnl', ascending=True))
    print()
    
    # Analyze by symbol
    print("--- ANÁLISIS POR SÍMBOLO ---")
    symbol_stats = df.groupby('symbol').agg({
        'net_pnl': ['count', 'sum', 'mean'],
        'is_winner': lambda x: (x == True).sum()
    }).round(2)
    
    symbol_stats.columns = ['total_trades', 'total_pnl', 'avg_pnl', 'winners']
    symbol_stats['win_rate'] = (symbol_stats['winners'] / symbol_stats['total_trades'] * 100).round(1)
    symbol_stats['losers'] = symbol_stats['total_trades'] - symbol_stats['winners']
    
    print(symbol_stats.sort_values('avg_pnl', ascending=True))
    print()
    
    # Analyze by day of week
    print("--- ANÁLISIS POR DÍA ---")
    df['datetime'] = pd.to_datetime(df['date'])
    df['day_of_week'] = df['datetime'].dt.day_name()
    day_stats = df.groupby('day_of_week').agg({
        'net_pnl': ['count', 'sum', 'mean'],
        'is_winner': lambda x: (x == True).sum()
    }).round(2)
    
    day_stats.columns = ['total_trades', 'total_pnl', 'avg_pnl', 'winners']
    day_stats['win_rate'] = (day_stats['winners'] / day_stats['total_trades'] * 100).round(1)
    day_stats['losers'] = day_stats['total_trades'] - day_stats['winners']
    
    print(day_stats.sort_values('avg_pnl', ascending=True))
    print()
    
    # Worst performing trades
    print("--- MEJORES Y PEORES TRADES ---")
    worst_trades = df.nsmallest(5, 'net_pnl')
    best_trades = df.nlargest(5, 'net_pnl')
    
    print("Peores 5 trades:")
    for _, trade in worst_trades.iterrows():
        print(f"  {trade['date']} {trade['symbol']} {trade['strategy']}: ${trade['net_pnl']:.2f}")
    
    print("\nMejores 5 trades:")
    for _, trade in best_trades.iterrows():
        print(f"  {trade['date']} {trade['symbol']} {trade['strategy']}: ${trade['net_pnl']:.2f}")
    print()
    
    # Losing streak analysis
    print("--- PATRONES DE RACHAS ---")
    df_sorted = df.sort_values('timestamp')
    df_sorted['is_loser'] = ~df_sorted['is_winner']
    
    # Calculate consecutive losing streaks
    df_sorted['streak_group'] = (df_sorted['is_loser'] != df_sorted['is_loser'].shift()).cumsum()
    streaks = df_sorted[df_sorted['is_loser']].groupby('streak_group').size().reset_index(name='streak_length')
    
    if not streaks.empty:
        longest_streak = streaks['streak_length'].max()
        print(f"Racha de pérdidas más larga: {longest_streak} trades")
        
        avg_streak = streaks['streak_length'].mean() if len(streaks) > 0 else 0
        print(f"Promedio de rachas de pérdidas: {avg_streak:.1f} trades")
    else:
        print("No se encontraron rachas de pérdidas.")
    
    # Time-based analysis
    print("\n--- ANÁLISIS POR HORA DEL DÍA ---")
    df['hour'] = pd.to_datetime(df['entry_time'], format='%H:%M:%S').dt.hour
    hourly_stats = df.groupby('hour').agg({
        'net_pnl': ['count', 'sum', 'mean'],
        'is_winner': lambda x: (x == True).sum()
    }).round(2)
    
    hourly_stats.columns = ['total_trades', 'total_pnl', 'avg_pnl', 'winners']
    hourly_stats['win_rate'] = (hourly_stats['winners'] / hourly_stats['total_trades'] * 100).round(1)
    hourly_stats['losers'] = hourly_stats['total_trades'] - hourly_stats['winners']
    
    print(hourly_stats.sort_values('avg_pnl', ascending=True))
    
    return df

if __name__ == "__main__":
    df = analyze_losing_patterns()