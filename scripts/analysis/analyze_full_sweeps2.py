import pandas as pd
import glob

# Read all sweep CSVs and find top 3 strategies for each
for f in glob.glob('data/backtests/sweep_full_*.csv'):
    df = pd.read_csv(f)
    if len(df) == 0:
        continue
    # Filter for profitable with reasonable metrics
    df = df[(df['profit_factor'] > 1.0) & (df['profit_factor'] < 10) & (df['total_trades'] >= 50) & (df['win_rate'] >= 25) & (df['win_rate'] <= 75) & (df['total_pnl'] > 0)]
    if len(df) == 0:
        continue
    name = f.replace('data/backtests/sweep_full_', '').replace('.csv', '')
    top3 = df.nlargest(3, 'profit_factor')
    print(f"\n{name}:")
    for _, row in top3.iterrows():
        print(f"  PF={row['profit_factor']:.3f}, PnL={row['total_pnl']:.0f}, DD={row['max_drawdown_pct']:.1f}%, WR={row['win_rate']:.1f}%, Trades={row['total_trades']:.0f}")
        params = {k: row[k] for k in row.index if k not in ['total_trades','winning_trades','losing_trades','win_rate','total_pnl','gross_profit','gross_loss','profit_factor','avg_win','avg_loss','largest_win','largest_loss','avg_trade','std_pnl','total_commission','total_swap','symbols','date_range','trading_days','max_drawdown_pct']}
        print(f"    Params: {params}")