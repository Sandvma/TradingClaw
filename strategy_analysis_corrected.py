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
        strategy_data = df[df['strategy'] == strategy].copy()  # Explicit copy to avoid warnings
        
        print(f"--- ESTRATEGIA: {strategy.upper()} ---")
        print(f"Total trades: {len(strategy_data)}")
        print(f"Winners: {len(strategy_data[strategy_data['is_winner']])} ({len(strategy_data[strategy_data['is_winner']])/len(strategy_data)*100:.1f}%)")
        print(f"Losers: {len(strategy_data[~strategy_data['is_winner']])} ({len(strategy_data[~strategy_data['is_winner']])/len(strategy_data)*100:.1f}%)")
        print(f"Net P&L: ${strategy_data['net_pnl'].sum():.2f}")
        print(f"Avg P&L per trade: ${strategy_data['net_pnl'].mean():.2f}")
        
        # Calculate profit factor
        winning_pnl = strategy_data[strategy_data['is_winner']]['net_pnl'].sum()
        losing_pnl = abs(strategy_data[~strategy_data['is_winner']]['net_pnl'].sum())
        profit_factor = winning_pnl / losing_pnl if losing_pnl > 0 else float('inf')
        print(f"Profit factor: {profit_factor:.2f}")
        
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
        
        print()
    
    # Compare strategies side by side
    print("--- COMPARACIÓN DE ESTRATEGIAS ---")
    comparison_data = []
    for strategy in strategies:
        strategy_data = df[df['strategy'] == strategy]
        total_trades = len(strategy_data)
        total_pnl = strategy_data['net_pnl'].sum()
        avg_pnl = strategy_data['net_pnl'].mean()
        winners = len(strategy_data[strategy_data['is_winner']])
        win_rate = (winners / total_trades * 100) if total_trades > 0 else 0
        
        # Calculate profit factor
        winning_pnl = strategy_data[strategy_data['is_winner']]['net_pnl'].sum()
        losing_pnl = abs(strategy_data[~strategy_data['is_winner']]['net_pnl'].sum())
        profit_factor = winning_pnl / losing_pnl if losing_pnl > 0 else float('inf')
        
        comparison_data.append({
            'strategy': strategy,
            'total_trades': total_trades,
            'total_pnl': total_pnl,
            'avg_pnl': avg_pnl,
            'winners': winners,
            'win_rate': win_rate,
            'profit_factor': profit_factor
        })
    
    comparison_df = pd.DataFrame(comparison_data)
    print(comparison_df.sort_values('avg_pnl', ascending=False).to_string(index=False))

if __name__ == "__main__":
    analyze_strategy_details()