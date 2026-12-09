#!/usr/bin/env python3
"""Test USDJPY backtest after fix."""

import sys
sys.path.insert(0, r"c:\Users\motwa\Downloads\Trishul")

from dash.quant_dash.backtester.vectorized_engine import load_data, DataSpec, VectorizedBacktester, BacktestConfig, DonchianBreakoutStrategy

spec = DataSpec(symbol='USDJPY', timeframe='H1', source='parquet', start='2018-01-01', end='2023-12-31')
data = load_data(spec)
data.attrs['timeframe'] = 'H1'
data.index.name = 'USDJPY'

config = BacktestConfig(initial_balance=100_000)
params = {'entry_period': 20, 'exit_period': 10, 'atr_period': 14, 'atr_mult_sl': 2.0, 'atr_mult_tp': 4.0, 'risk_pct': 0.5, 'adx_period': 14, 'adx_threshold': 20}
strategy = DonchianBreakoutStrategy(**params)
bt = VectorizedBacktester(config)
result = bt.run(strategy, data)

m = result.metrics
print(f'Trades: {m.get("total_trades", 0)}')
print(f'PF: {m.get("profit_factor", 0):.2f}')
print(f'DD: {m.get("max_drawdown_pct", 0):.1f}%')
print(f'WR: {m.get("win_rate", 0):.1f}%')
print(f'PnL: ${m.get("total_pnl", 0):,.0f}')