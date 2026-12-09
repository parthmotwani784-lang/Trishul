#!/usr/bin/env python3
"""Test Supertrend on XAUUSD with the 2 base configs from generate_all_strategies.py."""

import sys
sys.path.insert(0, r"c:\Users\motwa\Downloads\Trishul")

from dash.quant_dash.backtester.vectorized_engine import load_data, DataSpec, VectorizedBacktester, BacktestConfig, SupertrendStrategy

# Base configs from generate_all_strategies.py
st_params_base = [
    {"st_period": 10, "st_mult": 3.0, "atr_period": 14, "risk_pct": 0.5},
    {"st_period": 14, "st_mult": 2.5, "atr_period": 14, "risk_pct": 0.5},
]

config = BacktestConfig(initial_balance=100_000)

# Test on XAUUSD M15 (2023 synthetic data)
spec = DataSpec(symbol='XAUUSD', timeframe='M15', source='parquet', start='2023-01-01', end='2023-12-31')
data = load_data(spec)
data.attrs['timeframe'] = 'M15'
data.index.name = 'XAUUSD'
print(f'XAUUSD M15 2023: {len(data)} bars')
print(f'Price range: {data["close"].min():.2f} - {data["close"].max():.2f}')
print(f'Spread range: {data["spread"].min():.2f} - {data["spread"].max():.2f}')

for params in st_params_base:
    strategy = SupertrendStrategy(**params)
    bt = VectorizedBacktester(config)
    result = bt.run(strategy, data)
    m = result.metrics
    print(f"  st_p={params['st_period']} st_m={params['st_mult']}: Trades={m.get('total_trades', 0)} PF={m.get('profit_factor', 0):.2f} DD={m.get('max_drawdown_pct', 0):.1f}% WR={m.get('win_rate', 0):.1f}% PnL=${m.get('total_pnl', 0):,.0f}")

# Test on XAUUSD H1
spec = DataSpec(symbol='XAUUSD', timeframe='H1', source='parquet', start='2023-01-01', end='2023-12-31')
data = load_data(spec)
data.attrs['timeframe'] = 'H1'
data.index.name = 'XAUUSD'
print(f'\nXAUUSD H1 2023: {len(data)} bars')

for params in st_params_base:
    strategy = SupertrendStrategy(**params)
    bt = VectorizedBacktester(config)
    result = bt.run(strategy, data)
    m = result.metrics
    print(f"  st_p={params['st_period']} st_m={params['st_mult']}: Trades={m.get('total_trades', 0)} PF={m.get('profit_factor', 0):.2f} DD={m.get('max_drawdown_pct', 0):.1f}% WR={m.get('win_rate', 0):.1f}% PnL=${m.get('total_pnl', 0):,.0f}")