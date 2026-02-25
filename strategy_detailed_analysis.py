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

def analyze_strategy_details():
    """Analyze detailed performance of each strategy"""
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
    
    print("=== ANÁLISIS DETALLADO DE ESTRATEGIAS ===\n")
    
    # Get all strategies
    strategies = df['strategy'].unique()
    
    for strategy in strategies:
        strategy_data = df[df['strategy'] == strategy]
        
        print(f"--- ESTRATEGIA: {strategy.upper()} ---")
        print(f"Total trades: {len(strategy_data)}")
        print(f"Winners: {len(strategy_data[strategy_data['is_winner']])} ({len(strategy_data[strategy_data['is_winner']])/len(strategy_data)*100:.1f}%)")
        print(f"Losers: {len(strategy_data[~strategy_data['is_winner']])} ({len(strategy_data[~strategy_data['is_winner']])/len(strategy_data)*100:.1f}%)")
        print(f"Net P&L: ${strategy_data['net_pnl'].sum():.2f}")
        print(f"Avg P&L per trade: ${strategy_data['net_pnl'].mean():.2f}")
        print(f"Profit factor: {abs(strategy_data[strategy_data['is_winner']]['net_pnl'].sum()) / abs(strategy_data[~strategy_data['is_winner']]['net_pnl'].sum()):.2f}" if len(strategy_data[~strategy_data['is_winner']]) > 0 else "N/A")
        
        # Best and worst trades for this strategy
        best_trade = strategy_data.loc[strategy_data['net_pnl'].idxmax()] if len(strategy_data) > 0 else None
        worst_trade = strategy_data.loc[strategy_data['net_pnl'].idxmin()] if len(strategy_data) > 0 else None
        
        if best_trade is not None:
            print(f"Best trade: {best_trade['date']} {best_trade['symbol']}: ${best_trade['net_pnl']:.2f}")
        if worst_trade is not None:
            print(f"Worst trade: {worst_trade['date']} {worst_trade['symbol']}: ${worst_trade['net_pnl']:.2f}")
        
        # Analyze by symbol for this strategy
        print("\n  Análisis por símbolo:")
        symbol_stats = strategy_data.groupby('symbol').agg({
            'net_pnl': ['count', 'sum', 'mean'],
            'is_winner': lambda x: (x == True).sum()
        }).round(2)
        
        symbol_stats.columns = ['trades', 'total_pnl', 'avg_pnl', 'winners']
        symbol_stats['win_rate'] = (symbol_stats['winners'] / symbol_stats['trades'] * 100).round(1)
        symbol_stats['losers'] = symbol_stats['trades'] - symbol_stats['winners']
        
        for symbol in symbol_stats.index:
            row = symbol_stats.loc[symbol]
            print(f"    {symbol}: {row['trades']} trades, {row['win_rate']}% win rate, ${row['avg_pnl']:.2f} avg P&L")
        
        # Analyze by time of day for this strategy
        print("  Análisis por hora del día:")
        strategy_data['hour'] = pd.to_datetime(strategy_data['entry_time'], format='%H:%M:%S').dt.hour
        hourly_stats = strategy_data.groupby('hour').agg({
            'net_pnl': ['count', 'sum', 'mean'],
            'is_winner': lambda x: (x == True).sum()
        }).round(2)
        
        hourly_stats.columns = ['trades', 'total_pnl', 'avg_pnl', 'winners']
        hourly_stats['win_rate'] = (hourly_stats['winners'] / hourly_stats['trades'] * 100).round(1)
        hourly_stats['losers'] = hourly_stats['trades'] - hourly_stats['winners']
        
        for hour in sorted(hourly_stats.index):
            row = hourly_stats.loc[hour]
            print(f"    {hour:02d}h: {row['trades']} trades, {row['win_rate']}% win rate, ${row['avg_pnl']:.2f} avg P&L")
        
        print()
    
    # Compare strategies side by side
    print("--- COMPARACIÓN DE ESTRATEGIAS ---")
    comparison = df.groupby('strategy').agg({
        'net_pnl': ['count', 'sum', 'mean'],
        'is_winner': lambda x: (x == True).sum()
    }).round(2)
    
    comparison.columns = ['total_trades', 'total_pnl', 'avg_pnl', 'winners']
    comparison['win_rate'] = (comparison['winners'] / comparison['total_trades'] * 100).round(1)
    comparison['losers'] = comparison['total_trades'] - comparison['winners']
    comparison['profit_factor'] = abs(df[df['strategy'] == comparison.index][df[df['strategy'] == comparison.index]['is_winner']]['net_pnl'].sum()) / abs(df[df['strategy'] == comparison.index][~df[df['strategy'] == comparison.index]['is_winner']]['net_pnl'].sum()) if len(df[df['strategy'] == comparison.index][~df[df['strategy'] == comparison.index]['is_winner']]) > 0 else 0
    
    print(comparison.sort_values('avg_pnl', ascending=False))

if __name__ == "__main__":
    analyze_strategy_details()