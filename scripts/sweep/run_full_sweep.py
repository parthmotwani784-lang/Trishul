#!/usr/bin/env python3
"""
Run parameter sweeps on full 2018-2023 data for most promising strategy types.
"""

import sys
sys.path.insert(0, r"c:\Users\motwa\Downloads\Trishul")

import pandas as pd
import numpy as np
from dash.quant_dash.backtester.vectorized_engine import (
    load_data, DataSpec, VectorizedBacktester, BacktestConfig,
    MACrossoverStrategy, DonchianBreakoutStrategy, OpeningRangeBreakoutStrategy,
    run_param_sweep
)

# Define parameter grids for each strategy type
SWEEPS = [
    {
        'name': 'MACrossover_EURUSD_H1',
        'symbol': 'EURUSD',
        'timeframe': 'H1',
        'strategy_class': MACrossoverStrategy,
        'param_grid': {
            'fast_period': [8, 10, 12, 15, 20],
            'slow_period': [30, 40, 50, 60],
            'sl_pips': [150, 200, 250],
            'tp_pips': [400, 500, 600],
            'risk_pct': [0.5],
            'ma_type': ['EMA', 'SMA'],
        },
        'data_range': ('2018-01-01', '2023-12-31'),
    },
    {
        'name': 'MACrossover_GBPUSD_H1',
        'symbol': 'GBPUSD',
        'timeframe': 'H1',
        'strategy_class': MACrossoverStrategy,
        'param_grid': {
            'fast_period': [10, 12, 15, 20],
            'slow_period': [30, 40, 50, 60],
            'sl_pips': [150, 200, 250],
            'tp_pips': [400, 500, 600],
            'risk_pct': [0.5],
            'ma_type': ['EMA', 'SMA'],
        },
        'data_range': ('2018-01-01', '2023-12-31'),
    },
    {
        'name': 'MACrossover_XAUUSD_H1',
        'symbol': 'XAUUSD',
        'timeframe': 'H1',
        'strategy_class': MACrossoverStrategy,
        'param_grid': {
            'fast_period': [8, 10, 12, 15, 20],
            'slow_period': [21, 30, 40, 50],
            'sl_pips': [100, 150, 200],
            'tp_pips': [300, 400, 500],
            'risk_pct': [0.5, 0.7],
            'ma_type': ['EMA'],
        },
        'data_range': ('2018-01-01', '2023-12-31'),
    },
    {
        'name': 'DonchianBreakout_USDCHF_H4',
        'symbol': 'USDCHF',
        'timeframe': 'H4',
        'strategy_class': DonchianBreakoutStrategy,
        'param_grid': {
            'entry_period': [15, 20, 30, 40],
            'exit_period': [8, 10, 12, 15],
            'atr_mult_sl': [2.0, 2.5, 3.0],
            'atr_mult_tp': [2.5, 3.0, 4.0, 5.0],
            'risk_pct': [0.5, 0.7],
            'atr_period': [14],
        },
        'data_range': ('2018-01-01', '2023-12-31'),
    },
    {
        'name': 'DonchianBreakout_EURUSD_H4',
        'symbol': 'EURUSD',
        'timeframe': 'H4',
        'strategy_class': DonchianBreakoutStrategy,
        'param_grid': {
            'entry_period': [10, 15, 20, 30],
            'exit_period': [8, 10, 12, 15],
            'atr_mult_sl': [2.0, 2.5, 3.0],
            'atr_mult_tp': [3.0, 4.0, 5.0],
            'risk_pct': [0.5],
            'atr_period': [14],
        },
        'data_range': ('2018-01-01', '2023-12-31'),
    },
    {
        'name': 'DonchianBreakout_NZDUSD_H4',
        'symbol': 'NZDUSD',
        'timeframe': 'H4',
        'strategy_class': DonchianBreakoutStrategy,
        'param_grid': {
            'entry_period': [15, 20, 30, 40],
            'exit_period': [8, 10, 12, 15],
            'atr_mult_sl': [2.0, 2.5, 3.0],
            'atr_mult_tp': [3.0, 4.0, 5.0],
            'risk_pct': [0.3, 0.5],
            'atr_period': [14],
        },
        'data_range': ('2018-01-01', '2023-12-31'),
    },
    {
        'name': 'ORB_EURUSD_H1',
        'symbol': 'EURUSD',
        'timeframe': 'H1',
        'strategy_class': OpeningRangeBreakoutStrategy,
        'param_grid': {
            'session_start': ['07:00', '08:00', '09:00'],
            'session_end': ['09:00', '10:00', '11:00'],
            'or_period_minutes': [30, 60, 90],
            'sl_atr_mult': [1.0, 1.5, 2.0],
            'tp_atr_mult': [2.0, 2.5, 3.0],
            'risk_pct': [0.5],
        },
        'data_range': ('2018-01-01', '2023-12-31'),
    },
]


def main():
    all_results = []

    for sweep in SWEEPS:
        print(f"\n{'='*70}")
        print(f"SWEEP: {sweep['name']}")
        print(f"{'='*70}")

        # Load data
        spec = DataSpec(
            symbol=sweep['symbol'],
            timeframe=sweep['timeframe'],
            source='parquet',
            start=sweep['data_range'][0],
            end=sweep['data_range'][1]
        )
        data = load_data(spec)
        data.attrs['timeframe'] = sweep['timeframe']
        data.index.name = sweep['symbol']
        print(f"Loaded {len(data)} bars")

        # Run parameter sweep
        result_df = run_param_sweep(
            sweep['strategy_class'],
            sweep['param_grid'],
            data,
            config=BacktestConfig(initial_balance=100_000),
            n_jobs=4
        )

        # Save
        output_path = f"data/backtests/sweep_full_{sweep['name']}.csv"
        result_df.to_csv(output_path, index=False)
        print(f"Saved {len(result_df)} results to {output_path}")

        # Filter and show top
        df = result_df[
            (result_df['profit_factor'] > 1.0) &
            (result_df['profit_factor'] < 10) &
            (result_df['total_trades'] >= 50) &
            (result_df['win_rate'] >= 25) &
            (result_df['win_rate'] <= 75) &
            (result_df['total_pnl'] > 0)
        ].copy()

        if len(df) > 0:
            df = df.nlargest(10, 'profit_factor')
            print(f"\nTop 10 by Profit Factor:")
            for _, row in df.iterrows():
                print(f"  PF={row['profit_factor']:.3f}, Trades={row['total_trades']:.0f}, "
                      f"WR={row['win_rate']:.1f}%, PnL=${row['total_pnl']:,.0f}, "
                      f"DD={row['max_drawdown_pct']:.1f}%")
                params = {k: row[k] for k in row.index
                          if k not in ['total_trades','winning_trades','losing_trades','win_rate',
                                       'total_pnl','gross_profit','gross_loss','profit_factor',
                                       'avg_win','avg_loss','largest_win','largest_loss',
                                       'avg_trade','std_pnl','total_commission','total_swap',
                                       'symbols','date_range','trading_days','max_drawdown_pct']}
                print(f"    Params: {params}")
        else:
            print("No profitable configurations found!")

        all_results.append({'sweep': sweep['name'], 'results': result_df})

    print("\n\nAll sweeps complete!")


if __name__ == '__main__':
    main()