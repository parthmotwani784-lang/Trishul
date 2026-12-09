import sys
sys.path.insert(0, r'C:\Users\motwa\Downloads\Trishul')
import numpy as np
import pandas as pd
import tempfile
import os

# Create data that will cause repeated SL hits (tight SL, wide TP in chop)
np.random.seed(999)
n = 2000
times = pd.date_range('2024-01-01', periods=n, freq='15min', tz='UTC')
# Tight chop - price oscillates within 20 pips
chop = np.sin(np.linspace(0, 60*np.pi, n)) * 0.0015  # ~15 pip oscillations
close = 1.09 + chop + np.random.randn(n) * 0.0002

df = pd.DataFrame({
    'open': close + np.random.randn(n) * 0.00005,
    'high': close + abs(np.random.randn(n)) * 0.0002 + 0.00015,  # Add noise for SL hits
    'low': close - abs(np.random.randn(n)) * 0.0002 - 0.00015,
    'close': close,
    'volume': np.random.randint(100, 1000, n),
    'spread': np.full(n, 0.00010),
}, index=times)
df.index.name = 'EURUSD'
df.attrs['timeframe'] = 'M15'

test_yaml = """
firms:
  Apex_100K_2Step:
    display_name: 'Apex 100K 2-Step'
    max_daily_loss_pct: 5
    max_total_drawdown_pct: 10
    profit_target_pct: 8
    min_trading_days: 4
    drawdown_type: 'trailing'
    news_trading_allowed: true
    weekend_holding_allowed: true
"""

with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as f:
    f.write(test_yaml)
    config_path = f.name

try:
    from dash.quant_dash.backtester import MACrossoverPropStrategy, run_prop_compliant_backtest

    # Tight SL (20 pips), wide TP (40 pips) - in tight chop, SL will hit often
    strategy = MACrossoverPropStrategy(fast_period=10, slow_period=30, sl_pips=20, tp_pips=40)
    result = run_prop_compliant_backtest(
        strategy=strategy,
        data=df,
        firm_key='Apex_100K_2Step',
        initial_balance=100000,
        per_trade_risk_pct=2.0,  # Higher risk to hit daily limit faster
        pip_value_per_lot=10.0,
        spread_pips=1.0,
        config_path=config_path,
        symbol='EURUSD'
    )

    print('=== Prop-Compliant Backtest (Tight chop - SL hits) ===')
    print('Success:', result.success)
    print('Trades:', result.metrics['total_trades'])
    print('Win Rate:', result.metrics['win_rate'])
    print('Net Profit:', result.metrics['net_profit'])
    print('Max DD:', result.metrics['max_drawdown'])
    print('Halted:', result.halted_reason)
    print()
    cs = result.challenge_status
    print('Equity:', cs['equity'])
    print('Progress:', cs['progress_to_target_pct'], '%')
    print('DD Budget Left:', cs['remaining_drawdown_budget'])
    print('Daily Budget Left:', cs['remaining_daily_budget'])
    print('Trading Days:', cs['trading_days_completed'], '/', cs['trading_days_required'])
    print()
    if result.trades:
        wins = sum(1 for t in result.trades if t['pnl'] > 0)
        losses = sum(1 for t in result.trades if t['pnl'] <= 0)
        print('Wins:', wins, 'Losses:', losses)
        print()
        print('First 15 trades:')
        for t in result.trades[:15]:
            et = t['entry_time'].strftime('%Y-%m-%d %H:%M') if hasattr(t['entry_time'], 'strftime') else t['entry_time']
            xt = t['exit_time'].strftime('%Y-%m-%d %H:%M') if hasattr(t['exit_time'], 'strftime') else t['exit_time']
            print('  %s -> %s %s %.2f lots pnl=%.2f (%s)' % (et, xt, t['side'], t['lots'], t['pnl'], t['exit_reason']))
finally:
    os.unlink(config_path)