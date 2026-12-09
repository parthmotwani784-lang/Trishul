#!/usr/bin/env python3
"""
Quick sweep on multiple symbols with reduced combos.
"""

import sys
sys.path.insert(0, r"c:\Users\motwa\Downloads\Trishul")

import json
import pandas as pd
import numpy as np
from pathlib import Path

from dash.quant_dash.backtester.vectorized_engine import (
    load_data, DataSpec, VectorizedBacktester, BacktestConfig,
    DonchianBreakoutStrategy, SupertrendStrategy
)
from dash.quant_dash.core.monte_carlo import MonteCarloEngine, MonteCarloConfig


# Reduced param grids
donchian_grid = [
    {'entry_period': 20, 'exit_period': 10, 'atr_period': 14, 'atr_mult_sl': 2.0, 'atr_mult_tp': 4.0, 'risk_pct': 0.5, 'adx_period': 14, 'adx_threshold': 20},
    {'entry_period': 30, 'exit_period': 15, 'atr_period': 14, 'atr_mult_sl': 2.5, 'atr_mult_tp': 5.0, 'risk_pct': 0.5, 'adx_period': 14, 'adx_threshold': 20},
    {'entry_period': 50, 'exit_period': 20, 'atr_period': 14, 'atr_mult_sl': 3.0, 'atr_mult_tp': 6.0, 'risk_pct': 0.5, 'adx_period': 14, 'adx_threshold': 15},
]

supertrend_grid = [
    {'st_period': 10, 'st_mult': 3.0, 'atr_period': 14, 'risk_pct': 0.5},
    {'st_period': 14, 'st_mult': 2.5, 'atr_period': 14, 'risk_pct': 0.5},
    {'st_period': 20, 'st_mult': 2.0, 'atr_period': 14, 'risk_pct': 0.5},
]

symbols = [
    ("EURUSD", "H1", "2018-01-01", "2023-12-31"),
    ("GBPUSD", "H1", "2018-01-01", "2023-12-31"),
    ("USDJPY", "H1", "2018-01-01", "2023-12-31"),
    ("AUDUSD", "H1", "2018-01-01", "2023-12-31"),
    ("USDCAD", "H1", "2018-01-01", "2023-12-31"),
    ("XAUUSD", "H1", "2023-01-01", "2023-12-31"),  # synthetic
]


def test_strategy_on_symbol(strategy_class, param_grid, symbol, timeframe, start, end):
    spec = DataSpec(symbol=symbol, timeframe=timeframe, source='parquet', start=start, end=end)
    try:
        data = load_data(spec)
        data.attrs['timeframe'] = timeframe
        data.index.name = symbol
    except Exception as e:
        print(f"  {symbol}: Failed to load - {e}")
        return []

    config = BacktestConfig(initial_balance=100_000)
    results = []

    for params in param_grid:
        strategy = strategy_class(**params)
        bt = VectorizedBacktester(config)
        result = bt.run(strategy, data)

        trades = result.trades
        metrics = result.metrics

        pf = metrics.get('profit_factor', 0)
        dd = metrics.get('max_drawdown_pct', 100)
        wr = metrics.get('win_rate', 0)
        total_trades = metrics.get('total_trades', 0)
        pnl = metrics.get('total_pnl', 0)

        gate1_pass = pf > 1.0 and dd < 50 and 20 <= wr <= 80 and total_trades >= 30 and pnl > 0

        results.append({
            'symbol': symbol,
            'timeframe': timeframe,
            'params': params,
            'pf': pf,
            'dd': dd,
            'wr': wr,
            'trades': total_trades,
            'pnl': pnl,
            'gate1': gate1_pass,
        })

        status = "✓" if gate1_pass else "✗"
        print(f"  {symbol} {timeframe} {params}: PF={pf:.2f} DD={dd:.1f}% WR={wr:.1f}% Trades={total_trades} PnL=${pnl:,.0f} {status}")

    return results


def main():
    print("=== Donchian Breakout ===")
    all_results = []
    for symbol, tf, start, end in symbols:
        print(f"\n{symbol} {tf}:")
        res = test_strategy_on_symbol(DonchianBreakoutStrategy, donchian_grid, symbol, tf, start, end)
        all_results.extend(res)

    print("\n=== Supertrend ===")
    for symbol, tf, start, end in symbols:
        print(f"\n{symbol} {tf}:")
        res = test_strategy_on_symbol(SupertrendStrategy, supertrend_grid, symbol, tf, start, end)
        all_results.extend(res)

    # Save
    output_dir = Path('data/backtests')
    output_dir.mkdir(parents=True, exist_ok=True)
    with open(output_dir / 'quick_sweep_results.json', 'w') as f:
        json.dump(all_results, f, indent=2, default=str)

    print("\n=== GATE 1 PASSERS ===")
    passers = [r for r in all_results if r['gate1']]
    if passers:
        for r in passers:
            print(f"  {r['symbol']} {r['timeframe']} {r['params']}: PF={r['pf']:.2f} DD={r['dd']:.1f}% WR={r['wr']:.1f}% Trades={r['trades']} PnL=${r['pnl']:,.0f}")
    else:
        print("  None passed Gate 1")


if __name__ == '__main__':
    main()