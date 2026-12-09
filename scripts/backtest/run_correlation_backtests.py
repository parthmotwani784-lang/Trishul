#!/usr/bin/env python3
"""
Run backtests for top Donchian/Supertrend D1 configs to get trade lists for correlation analysis.
"""

import sys
sys.path.insert(0, r"c:\Users\motwa\Downloads\Trishul")

import json
import pandas as pd
from dash.quant_dash.backtester.vectorized_engine import (
    VectorizedBacktester, BacktestConfig, DataSpec, load_data,
    DonchianBreakoutStrategy, SupertrendStrategy, get_cost_model
)
from dash.quant_dash.core.trade_schema import TradeList
from dash.quant_dash.core.correlation import CorrelationEngine


# Top configs from sweeps
DONCHIAN_CONFIGS = [
    {
        'name': 'Donchian_NZDUSD_D1',
        'symbol': 'NZDUSD',
        'timeframe': 'D1',
        'strategy_class': DonchianBreakoutStrategy,
        'params': {
            'entry_period': 10,
            'exit_period': 5,
            'atr_period': 10,
            'atr_mult_sl': 1.5,
            'atr_mult_tp': 2.5,
            'risk_pct': 0.3,
            'adx_period': 14,
            'adx_threshold': 25.0,
        }
    },
    {
        'name': 'Donchian_GBPUSD_D1',
        'symbol': 'GBPUSD',
        'timeframe': 'D1',
        'strategy_class': DonchianBreakoutStrategy,
        'params': {
            'entry_period': 20,
            'exit_period': 5,
            'atr_period': 10,
            'atr_mult_sl': 2.5,
            'atr_mult_tp': 3.0,
            'risk_pct': 0.3,
            'adx_period': 14,
            'adx_threshold': 25.0,
        }
    },
    {
        'name': 'Donchian_USDCHF_D1',
        'symbol': 'USDCHF',
        'timeframe': 'D1',
        'strategy_class': DonchianBreakoutStrategy,
        'params': {
            'entry_period': 10,
            'exit_period': 5,
            'atr_period': 14,
            'atr_mult_sl': 1.5,
            'atr_mult_tp': 2.5,
            'risk_pct': 0.4,
            'adx_period': 14,
            'adx_threshold': 25.0,
        }
    },
    {
        'name': 'Donchian_USDJPY_D1',
        'symbol': 'USDJPY',
        'timeframe': 'D1',
        'strategy_class': DonchianBreakoutStrategy,
        'params': {
            'entry_period': 10,
            'exit_period': 5,
            'atr_period': 10,
            'atr_mult_sl': 2.5,
            'atr_mult_tp': 4.0,
            'risk_pct': 0.3,
            'adx_period': 14,
            'adx_threshold': 25.0,
        }
    },
]

SUPER_TREND_CONFIGS = [
    {
        'name': 'Supertrend_EURUSD_D1',
        'symbol': 'EURUSD',
        'timeframe': 'D1',
        'strategy_class': SupertrendStrategy,
        'params': {
            'st_period': 7,
            'st_mult': 2.0,
            'atr_period': 14,
            'risk_pct': 0.4,
            'adx_period': 14,
            'adx_threshold': 20.0,
        }
    },
    {
        'name': 'Supertrend_USDCHF_D1',
        'symbol': 'USDCHF',
        'timeframe': 'D1',
        'strategy_class': SupertrendStrategy,
        'params': {
            'st_period': 7,
            'st_mult': 2.0,
            'atr_period': 20,
            'risk_pct': 0.4,
            'adx_period': 10,
            'adx_threshold': 30.0,
        }
    },
    {
        'name': 'Supertrend_GBPUSD_D1',
        'symbol': 'GBPUSD',
        'timeframe': 'D1',
        'strategy_class': SupertrendStrategy,
        'params': {
            'st_period': 7,
            'st_mult': 1.5,
            'atr_period': 10,
            'risk_pct': 0.5,
            'adx_period': 10,
            'adx_threshold': 15.0,
        }
    },
    {
        'name': 'Supertrend_USDJPY_D1',
        'symbol': 'USDJPY',
        'timeframe': 'D1',
        'strategy_class': SupertrendStrategy,
        'params': {
            'st_period': 7,
            'st_mult': 1.5,
            'atr_period': 14,
            'risk_pct': 0.3,
            'adx_period': 10,
            'adx_threshold': 15.0,
        }
    },
    {
        'name': 'Supertrend_NZDUSD_D1',
        'symbol': 'NZDUSD',
        'timeframe': 'D1',
        'strategy_class': SupertrendStrategy,
        'params': {
            'st_period': 7,
            'st_mult': 2.0,
            'atr_period': 10,
            'risk_pct': 0.3,
            'adx_period': 10,
            'adx_threshold': 15.0,
        }
    },
]

ALL_CONFIGS = DONCHIAN_CONFIGS + SUPER_TREND_CONFIGS


def run_backtest(config):
    """Run backtest and return TradeList."""
    print(f"\n{'='*60}")
    print(f"Running: {config['name']} on {config['symbol']} {config['timeframe']}")
    print(f"Params: {config['params']}")

    # Load data
    spec = DataSpec(
        symbol=config['symbol'],
        timeframe=config['timeframe'],
        source='parquet',
    )

    try:
        data = load_data(spec)
        data.attrs['timeframe'] = config['timeframe']
        data.index.name = config['symbol']
        print(f"Loaded {len(data)} bars from {data.index[0]} to {data.index[-1]}")
    except FileNotFoundError as e:
        print(f"ERROR: {e}")
        return None

    # Create strategy
    strategy = config['strategy_class'](**config['params'])

    # Run backtest
    bt_config = BacktestConfig(initial_balance=100_000.0)
    bt = VectorizedBacktester(bt_config)
    result = bt.run(strategy, data)

    # Print summary
    stats = result.metrics
    print(f"Trades: {stats.get('total_trades', 0)}")
    print(f"Win Rate: {stats.get('win_rate', 0):.2f}%")
    print(f"Profit Factor: {stats.get('profit_factor', 0):.2f}")
    print(f"Total P&L: ${stats.get('total_pnl', 0):,.2f}")
    print(f"Max Drawdown: {stats.get('max_drawdown_pct', 0):.2f}%")

    return result.trades


def main():
    print("="*60)
    print("RUNNING BACKTESTS FOR CORRELATION ANALYSIS")
    print("="*60)

    # Run all backtests
    trade_lists = {}

    for config in ALL_CONFIGS:
        trades = run_backtest(config)
        if trades and len(trades) > 0:
            trade_lists[config['name']] = trades
            # Save trade list
            output_path = f"data/backtests/trades_{config['name']}.json"
            trades.to_json(output_path)
            print(f"Saved trades to {output_path}")
        else:
            print(f"WARNING: No trades generated for {config['name']}")

    print(f"\n{'='*60}")
    print(f"COMPLETED: {len(trade_lists)}/{len(ALL_CONFIGS)} strategies have trades")
    print("="*60)

    # Compute correlation matrix
    if len(trade_lists) >= 2:
        print("\n\nCOMPUTING CORRELATION MATRIX...")
        print("="*60)

        engine = CorrelationEngine()
        report = engine.portfolio_correlation_report(trade_lists)
        print(report)

        # Find diverse pairs
        print("\nDIVERSE PAIRS (DD corr < 0.5):")
        pairs = engine.find_diverse_pairs(trade_lists)
        for a, b, r in pairs:
            print(f"  {a} + {b}: DD corr = {r.drawdown_corr:.3f}, Returns corr = {r.returns_corr:.3f}")

        # Save correlation matrix
        import numpy as np
        names = list(trade_lists.keys())
        n = len(names)
        dd_matrix = np.zeros((n, n))
        ret_matrix = np.zeros((n, n))

        for i, name_a in enumerate(names):
            for j, name_b in enumerate(names):
                if i == j:
                    dd_matrix[i, j] = 1.0
                    ret_matrix[i, j] = 1.0
                elif i < j:
                    result = engine.compute(trade_lists[name_a], trade_lists[name_b], name_a, name_b)
                    dd_matrix[i, j] = result.drawdown_corr
                    dd_matrix[j, i] = result.drawdown_corr
                    ret_matrix[i, j] = result.returns_corr
                    ret_matrix[j, i] = result.returns_corr

        dd_df = pd.DataFrame(dd_matrix, index=names, columns=names)
        ret_df = pd.DataFrame(ret_matrix, index=names, columns=names)

        dd_df.to_csv("data/backtests/correlation_drawdown.csv")
        ret_df.to_csv("data/backtests/correlation_returns.csv")
        print("\nSaved correlation matrices to data/backtests/")

        # Also save as JSON for easy reading
        corr_data = {
            'drawdown_correlation': dd_df.to_dict(),
            'returns_correlation': ret_df.to_dict(),
            'strategies': names,
        }
        with open("data/backtests/correlation_matrix.json", 'w') as f:
            json.dump(corr_data, f, indent=2, default=str)
        print("Saved correlation_matrix.json")

    print("\nDONE!")


if __name__ == "__main__":
    main()