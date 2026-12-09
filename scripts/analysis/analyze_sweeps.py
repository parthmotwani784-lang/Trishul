import pandas as pd
import glob

# Read all sweep CSVs and find top strategies
best = []
for f in glob.glob('data/backtests/sweep_*.csv'):
    df = pd.read_csv(f)
    if len(df) == 0:
        continue
    # Filter for profitable with reasonable metrics
    df['net_pnl'] = df['total_pnl']
    df = df[(df['profit_factor'] > 1.0) & (df['profit_factor'] < 10) & (df['total_trades'] >= 30) & (df['win_rate'] >= 25) & (df['win_rate'] <= 75) & (df['net_pnl'] > 0)]
    if len(df) == 0:
        continue
    best_row = df.nlargest(1, 'profit_factor').iloc[0]
    name = f.replace('data/backtests/sweep_', '').replace('.csv', '')
    best.append({
        'name': name,
        'pf': best_row['profit_factor'],
        'pnl': best_row['total_pnl'],
        'dd': best_row['max_drawdown_pct'],
        'wr': best_row['win_rate'],
        'trades': best_row['total_trades'],
        'params': {k: best_row[k] for k in df.columns if k not in ['total_trades','winning_trades','losing_trades','win_rate','total_pnl','gross_profit','gross_loss','profit_factor','avg_win','avg_loss','largest_win','largest_loss','avg_trade','std_pnl','total_commission','total_swap','symbols','date_range','trading_days','max_drawdown_pct']}
    })

for b in sorted(best, key=lambda x: x['pf'], reverse=True):
    print(f"{b['name']}: PF={b['pf']:.3f}, PnL={b['pnl']:.0f}, DD={b['dd']:.1f}%, WR={b['wr']:.1f}%, Trades={b['trades']:.0f}")
    print(f"  Params: {b['params']}")