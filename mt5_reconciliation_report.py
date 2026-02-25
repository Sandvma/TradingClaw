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

def reconcile_daily_performance(date_str):
    """Reconcile and analyze daily performance"""
    deals = load_mt5_deals(date_str)
    
    if not deals:
        print(f"No deals found for {date_str}")
        return None
    
    # Group deals by position_id to form complete trades
    positions = defaultdict(list)
    for deal in deals:
        positions[deal['position_id']].append(deal)
    
    # Calculate profit/loss per position
    position_summary = []
    for pos_id, pos_deals in positions.items():
        # Sort deals by time
        pos_deals.sort(key=lambda x: x['time'])
        
        symbol = pos_deals[0]['symbol']
        volume = pos_deals[0]['volume']
        entry_time = datetime.fromtimestamp(pos_deals[0]['time']).strftime('%H:%M:%S')
        
        # Calculate total profit/loss for this position
        total_profit = sum(d['profit'] for d in pos_deals)
        total_commission = sum(d['commission'] for d in pos_deals)
        
        # Find exit time (last deal in position)
        exit_time = datetime.fromtimestamp(pos_deals[-1]['time']).strftime('%H:%M:%S') if len(pos_deals) > 1 else 'OPEN'
        
        # Determine if it was a winning or losing trade
        is_winner = total_profit + total_commission > 0
        
        position_summary.append({
            'position_id': pos_id,
            'symbol': symbol,
            'volume': volume,
            'entry_time': entry_time,
            'exit_time': exit_time,
            'gross_pnl': total_profit,
            'commission': total_commission,
            'net_pnl': total_profit + total_commission,
            'is_winner': is_winner,
            'deals_count': len(pos_deals),
            'comment': pos_deals[0].get('comment', '')
        })
    
    df = pd.DataFrame(position_summary)
    
    # Calculate daily summary
    daily_summary = {
        'date': date_str,
        'total_positions': len(df),
        'winners': len(df[df['is_winner'] == True]),
        'losers': len(df[df['is_winner'] == False]),
        'gross_pnl': df['gross_pnl'].sum(),
        'total_commission': df['commission'].sum(),
        'net_pnl': df['net_pnl'].sum(),
        'win_rate': len(df[df['is_winner'] == True]) / len(df) if len(df) > 0 else 0,
        'avg_win': df[df['is_winner']]['net_pnl'].mean() if len(df[df['is_winner']]) > 0 else 0,
        'avg_loss': df[~df['is_winner']]['net_pnl'].mean() if len(df[~df['is_winner']]) > 0 else 0,
        'positions': position_summary
    }
    
    return daily_summary

def generate_full_reconciliation_report():
    """Generate reconciliation report for all available dates"""
    # Find all available deal files
    import glob
    deal_files = glob.glob("logs/mt5_deals_*.json")
    
    # Extract dates from filenames
    dates = []
    for file in deal_files:
        date_part = file.split('_')[-1].replace('.json', '')
        dates.append(date_part)
    
    dates.sort()  # Sort chronologically
    
    print("=== MT5 Reconciliation and Performance Report ===\n")
    print(f"Total days with data: {len(dates)}")
    print(f"Date range: {dates[0]} to {dates[-1] if dates else 'N/A'}\n")
    
    daily_summaries = []
    for date in dates:
        summary = reconcile_daily_performance(date)
        if summary:
            daily_summaries.append(summary)
            
            # Print daily summary
            print(f"--- {date} ---")
            print(f"Positions: {summary['total_positions']} (Winners: {summary['winners']}, Losers: {summary['losers']})")
            print(f"Gross P&L: {summary['gross_pnl']:.2f}, Commission: {summary['total_commission']:.2f}, Net P&L: {summary['net_pnl']:.2f}")
            print(f"Win Rate: {summary['win_rate']*100:.1f}%")
            if summary['winners'] > 0:
                print(f"Avg Win: {summary['avg_win']:.2f}")
            if summary['losers'] > 0:
                print(f"Avg Loss: {summary['avg_loss']:.2f}")
            print()
    
    # Overall summary
    if daily_summaries:
        overall = {
            'total_days': len(daily_summaries),
            'total_positions': sum(s['total_positions'] for s in daily_summaries),
            'total_net_pnl': sum(s['net_pnl'] for s in daily_summaries),
            'positive_days': sum(1 for s in daily_summaries if s['net_pnl'] > 0),
            'negative_days': sum(1 for s in daily_summaries if s['net_pnl'] < 0),
            'break_even_days': sum(1 for s in daily_summaries if s['net_pnl'] == 0)
        }
        
        print("=== OVERALL SUMMARY ===")
        print(f"Total Days: {overall['total_days']}")
        print(f"Positive Days: {overall['positive_days']}")
        print(f"Negative Days: {overall['negative_days']}")
        print(f"Break-even Days: {overall['break_even_days']}")
        print(f"Total Net P&L: {overall['total_net_pnl']:.2f}")
        print(f"Average Daily P&L: {overall['total_net_pnl']/overall['total_days']:.2f}")
        
        # Find the worst performing days
        if daily_summaries:
            worst_days = sorted(daily_summaries, key=lambda x: x['net_pnl'])[:3]
            print("\nWorst Performing Days:")
            for day in worst_days:
                print(f"  {day['date']}: {day['net_pnl']:.2f}")
                
            positive_days = [day for day in daily_summaries if day['net_pnl'] > 0]
            if positive_days:
                best_days = sorted(positive_days, key=lambda x: x['net_pnl'], reverse=True)[:3]
                print("\nBest Performing Days:")
                for day in best_days:
                    print(f"  {day['date']}: {day['net_pnl']:.2f}")
            else:
                print("\nNo positive days found!")

if __name__ == "__main__":
    generate_full_reconciliation_report()