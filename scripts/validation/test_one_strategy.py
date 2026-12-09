#!/usr/bin/env python3
"""Test one strategy for gates 3,4,5"""

import sys
sys.path.insert(0, r"c:\Users\motwa\Downloads\Trishul")

import json
import numpy as np
import pandas as pd
from itertools import product

from dash.quant_dash.backtester.vectorized_engine import (
    VectorizedBacktester, BacktestConfig, DataSpec, load_data,
    DonchianBreakoutStrategy
)

# Test Donchian USDJPY D1
config = {
    'name': 'Donchian_USDJPY_D1',
    'symbol': 'USDJPY',
    'timeframe': 'D1',
    'strategy_class': DonchianBreakoutStrategy,
    'params': {
        'entry_period': 10, 'exit_period': 5, 'atr_period': 10,
        'atr_mult_sl': 2.5, 'atr_mult_tp': 4.0, 'risk_pct': 0.3,
        'adx_period': 14, 'adx_threshold': 25.0,
    }
}

def run_backtest(strategy, data, initial_balance=100_000):
    bt_config = BacktestConfig(initial_balance=initial_balance)
    bt = VectorizedBacktester(bt_config)
    result = bt.run(strategy, data)
    return result.trades, result.metrics

# Gate 3: Param Robustness
print("GATE 3: Param Robustness")
spec = DataSpec(symbol=config['symbol'], timeframe=config['timeframe'], source='parquet')
data = load_data(spec)
data.attrs['timeframe'] = config['timeframe']
data.index.name = config['symbol']

base_params = config['params']
param_variations = {}
for key, value in base_params.items():
    if isinstance(value, (int, float)):
        param_variations[key] = [
            round(value * 0.75, 2) if isinstance(value, float) else int(value * 0.75),
            value,
            round(value * 1.25, 2) if isinstance(value, float) else int(value * 1.25),
        ]
    else:
        param_variations[key] = [value]

keys = list(param_variations.keys())
values = list(param_variations.values())
total_combos = 1
for v in values:
    total_combos *= len(v)
print(f"  Total combinations: {total_combos}")

# Test all
profitable = 0
total = 0
for combo in product(*values):
    params = dict(zip(keys, combo))
    total += 1
    try:
        strategy = config['strategy_class'](**params)
        trades, metrics = run_backtest(strategy, data)
        pf = metrics.get('profit_factor', 0)
        pnl = metrics.get('total_pnl', -999999)
        if pf > 1.0 and pnl > 0:
            profitable += 1
    except:
        pass

rate = profitable / total * 100 if total > 0 else 0
print(f"  Profitable: {profitable}/{total} ({rate:.1f}%)")
print(f"  Result: {'PASS' if rate >= 90 else 'FAIL'}")

# Save result
result = {'name': config['name'], 'gate_3': {'robustness_rate': rate, 'profitable': profitable, 'total': total}}
with open("data/backtests/test_gate3.json", 'w') as f:
    json.dump(result, f, indent=2)
print("Saved test_gate3.json")