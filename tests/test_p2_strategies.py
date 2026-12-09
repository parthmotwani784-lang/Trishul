import sys
sys.path.insert(0, r'C:\Users\motwa\Downloads\Trishul')

import numpy as np
import pandas as pd
import tempfile
import os

from dash.quant_dash.backtester import (
    create_strategy,
    run_prop_compliant_backtest,
)

np.random.seed(42)
n = 5000
times = pd.date_range('2024-01-01', periods=n, freq='15min', tz='UTC')
chop = np.sin(np.linspace(0, 40*np.pi, n)) * 0.006
close = 1.09 + chop + np.random.randn(n) * 0.0004

df = pd.DataFrame({
    'open': close + np.random.randn(n) * 0.0001,
    'high': close + abs(np.random.randn(n)) * 0.0004,
    'low': close - abs(np.random.randn(n)) * 0.0004,
    'close': close,
    'volume': np.random.randint(100, 1000, n),
    'spread': np.full(n, 0.00010),
}, index=times)
df.index.name = 'EURUSD'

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
    print('=== RSI BB Reversion Prop Backtest ===')
    rsi_bb = create_strategy('rsi_bb_reversion', rsi_period=14, bb_period=20, bb_std=2.0, rsi_oversold=30, rsi_overbought=70, sl_pips=20, tp_pips=25)
    result = run_prop_compliant_backtest(
        strategy=rsi_bb, data=df, firm_key='Apex_100K_2Step',
        initial_balance=100000.0, per_trade_risk_pct=1.0, safety_margin=0.5,
        pip_value_per_lot=10.0, spread_pips=1.0, config_path=config_path, symbol='EURUSD'
    )
    m = result.metrics
    print(f'Trades: {m.get("total_trades", 0)}')
    print(f'Net P&L: ${m.get("net_profit", 0):,.2f}')
    print(f'Profit Factor: {m.get("profit_factor", 0):.2f}')
    print(f'Max DD: {m.get("max_drawdown", 0):.2f}%')
    print(f'Win Rate: {m.get("win_rate", 0):.1f}%')
    print(f'Halted: {result.halted_reason or "NO"}')

    print()
    print('=== ATR Vol Scalp Prop Backtest ===')
    atr_scalp = create_strategy('atr_scalp', ema_period=10, atr_period=14, atr_mult_sl=1.0, atr_mult_tp=1.5, atr_min_pips=3, atr_max_pips=25, deviation_threshold_pips=4)
    result = run_prop_compliant_backtest(
        strategy=atr_scalp, data=df, firm_key='Apex_100K_2Step',
        initial_balance=100000.0, per_trade_risk_pct=1.0, safety_margin=0.5,
        pip_value_per_lot=10.0, spread_pips=1.0, config_path=config_path, symbol='EURUSD'
    )
    m = result.metrics
    print(f'Trades: {m.get("total_trades", 0)}')
    print(f'Net P&L: ${m.get("net_profit", 0):,.2f}')
    print(f'Profit Factor: {m.get("profit_factor", 0):.2f}')
    print(f'Max DD: {m.get("max_drawdown", 0):.2f}%')
    print(f'Win Rate: {m.get("win_rate", 0):.1f}%')
    print(f'Halted: {result.halted_reason or "NO"}')
finally:
    os.unlink(config_path)