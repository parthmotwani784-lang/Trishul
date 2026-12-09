#!/usr/bin/env python3
"""
Parameter Sweeps for Promising Strategies — Find optimal parameters for
strategies that showed positive expectancy in initial screening.
"""

import sys
sys.path.insert(0, r"c:\Users\motwa\Downloads\Trishul")

import json
from pathlib import Path
import pandas as pd
import numpy as np

from dash.quant_dash.backtester.vectorized_engine import (
    load_data, DataSpec, VectorizedBacktester, BacktestConfig,
    run_param_sweep, DonchianBreakoutStrategy, MACrossoverStrategy,
    OpeningRangeBreakoutStrategy
)


# ──────────────────────────────────────────────────────────────────────
# PROMISING STRATEGY CANDIDATES FROM INITIAL SCREEN
# ──────────────────────────────────────────────────────────────────────

# Strategy configs to sweep - each with (symbol, timeframe, strategy_class, param_grid)
# Only using symbols with available data: XAUUSD, EURUSD, GBPUSD, USDJPY, AUDUSD, NZDUSD, USDCAD, USDCHF
SWEEP_CONFIGS = [
    # Breakout on EURUSD H4 - showed PF ~1.3
    {
        'name': 'DonchianBreakout_EURUSD_H4',
        'symbol': 'EURUSD',
        'timeframe': 'H4',
        'strategy_class': DonchianBreakoutStrategy,
        'param_grid': {
            'entry_period': [10, 15, 20, 25, 30, 40],
            'exit_period': [5, 8, 10, 12, 15],
            'atr_mult_sl': [1.0, 1.2, 1.5, 1.8, 2.0, 2.5],
            'atr_mult_tp': [2.0, 2.5, 3.0, 3.5, 4.0, 5.0],
            'risk_pct': [0.3, 0.5, 0.7],
        }
    },
    # Breakout on USDCHF H4 - showed PF ~1.3
    {
        'name': 'DonchianBreakout_USDCHF_H4',
        'symbol': 'USDCHF',
        'timeframe': 'H4',
        'strategy_class': DonchianBreakoutStrategy,
        'param_grid': {
            'entry_period': [10, 15, 20, 25, 30, 40],
            'exit_period': [5, 8, 10, 12, 15],
            'atr_mult_sl': [1.0, 1.2, 1.5, 1.8, 2.0, 2.5],
            'atr_mult_tp': [2.0, 2.5, 3.0, 3.5, 4.0, 5.0],
            'risk_pct': [0.3, 0.5, 0.7],
        }
    },
    # MA Crossover on XAUUSD M15 - trend following
    {
        'name': 'MACrossover_XAUUSD_M15',
        'symbol': 'XAUUSD',
        'timeframe': 'M15',
        'strategy_class': MACrossoverStrategy,
        'param_grid': {
            'fast_period': [8, 10, 12, 15, 20],
            'slow_period': [20, 21, 25, 30, 40, 50],
            'sl_pips': [150, 200, 250, 300],
            'tp_pips': [300, 400, 500, 600],
            'risk_pct': [0.5, 1.0],
            'ma_type': ['EMA', 'SMA'],
        }
    },
    # MA Crossover on XAUUSD H1
    {
        'name': 'MACrossover_XAUUSD_H1',
        'symbol': 'XAUUSD',
        'timeframe': 'H1',
        'strategy_class': MACrossoverStrategy,
        'param_grid': {
            'fast_period': [8, 10, 12, 15, 20],
            'slow_period': [20, 21, 25, 30, 40, 50],
            'sl_pips': [150, 200, 250, 300],
            'tp_pips': [300, 400, 500, 600],
            'risk_pct': [0.5, 1.0],
            'ma_type': ['EMA', 'SMA'],
        }
    },
    # MA Crossover on XAUUSD H4
    {
        'name': 'MACrossover_XAUUSD_H4',
        'symbol': 'XAUUSD',
        'timeframe': 'H4',
        'strategy_class': MACrossoverStrategy,
        'param_grid': {
            'fast_period': [8, 10, 12, 15, 20],
            'slow_period': [20, 21, 25, 30, 40, 50],
            'sl_pips': [150, 200, 250, 300],
            'tp_pips': [300, 400, 500, 600],
            'risk_pct': [0.5, 1.0],
            'ma_type': ['EMA', 'SMA'],
        }
    },
    # Opening Range Breakout on EURUSD H1
    {
        'name': 'ORB_EURUSD_H1',
        'symbol': 'EURUSD',
        'timeframe': 'H1',
        'strategy_class': OpeningRangeBreakoutStrategy,
        'param_grid': {
            'session_start': ['07:00', '08:00', '09:00'],
            'session_end': ['08:00', '09:00', '10:00'],
            'or_period_minutes': [30, 60, 90],
            'sl_atr_mult': [1.0, 1.5, 2.0],
            'tp_atr_mult': [2.0, 2.5, 3.0, 4.0],
            'risk_pct': [0.5, 1.0],
        }
    },
    # Donchian on GBPUSD H4
    {
        'name': 'DonchianBreakout_GBPUSD_H4',
        'symbol': 'GBPUSD',
        'timeframe': 'H4',
        'strategy_class': DonchianBreakoutStrategy,
        'param_grid': {
            'entry_period': [10, 15, 20, 25, 30, 40],
            'exit_period': [5, 8, 10, 12, 15],
            'atr_mult_sl': [1.0, 1.2, 1.5, 1.8, 2.0, 2.5],
            'atr_mult_tp': [2.0, 2.5, 3.0, 3.5, 4.0, 5.0],
            'risk_pct': [0.3, 0.5, 0.7],
        }
    },
    # Donchian on AUDUSD H4
    {
        'name': 'DonchianBreakout_AUDUSD_H4',
        'symbol': 'AUDUSD',
        'timeframe': 'H4',
        'strategy_class': DonchianBreakoutStrategy,
        'param_grid': {
            'entry_period': [10, 15, 20, 25, 30, 40],
            'exit_period': [5, 8, 10, 12, 15],
            'atr_mult_sl': [1.0, 1.2, 1.5, 1.8, 2.0, 2.5],
            'atr_mult_tp': [2.0, 2.5, 3.0, 3.5, 4.0, 5.0],
            'risk_pct': [0.3, 0.5, 0.7],
        }
    },
    # MA Crossover on EURUSD H1
    {
        'name': 'MACrossover_EURUSD_H1',
        'symbol': 'EURUSD',
        'timeframe': 'H1',
        'strategy_class': MACrossoverStrategy,
        'param_grid': {
            'fast_period': [8, 10, 12, 15, 20],
            'slow_period': [20, 21, 25, 30, 40, 50],
            'sl_pips': [100, 150, 200, 250],
            'tp_pips': [200, 300, 400, 500],
            'risk_pct': [0.5, 1.0],
            'ma_type': ['EMA', 'SMA'],
        }
    },
    # MA Crossover on GBPUSD H1
    {
        'name': 'MACrossover_GBPUSD_H1',
        'symbol': 'GBPUSD',
        'timeframe': 'H1',
        'strategy_class': MACrossoverStrategy,
        'param_grid': {
            'fast_period': [8, 10, 12, 15, 20],
            'slow_period': [20, 21, 25, 30, 40, 50],
            'sl_pips': [100, 150, 200, 250],
            'tp_pips': [200, 300, 400, 500],
            'risk_pct': [0.5, 1.0],
            'ma_type': ['EMA', 'SMA'],
        }
    },
    # Donchian on USDJPY H4
    {
        'name': 'DonchianBreakout_USDJPY_H4',
        'symbol': 'USDJPY',
        'timeframe': 'H4',
        'strategy_class': DonchianBreakoutStrategy,
        'param_grid': {
            'entry_period': [10, 15, 20, 25, 30, 40],
            'exit_period': [5, 8, 10, 12, 15],
            'atr_mult_sl': [1.0, 1.2, 1.5, 1.8, 2.0, 2.5],
            'atr_mult_tp': [2.0, 2.5, 3.0, 3.5, 4.0, 5.0],
            'risk_pct': [0.3, 0.5, 0.7],
        }
    },
    # MA Crossover on USDJPY H1
    {
        'name': 'MACrossover_USDJPY_H1',
        'symbol': 'USDJPY',
        'timeframe': 'H1',
        'strategy_class': MACrossoverStrategy,
        'param_grid': {
            'fast_period': [8, 10, 12, 15, 20],
            'slow_period': [20, 21, 25, 30, 40, 50],
            'sl_pips': [100, 150, 200, 250],
            'tp_pips': [200, 300, 400, 500],
            'risk_pct': [0.5, 1.0],
            'ma_type': ['EMA', 'SMA'],
        }
    },
    # Donchian on NZDUSD H4
    {
        'name': 'DonchianBreakout_NZDUSD_H4',
        'symbol': 'NZDUSD',
        'timeframe': 'H4',
        'strategy_class': DonchianBreakoutStrategy,
        'param_grid': {
            'entry_period': [10, 15, 20, 25, 30, 40],
            'exit_period': [5, 8, 10, 12, 15],
            'atr_mult_sl': [1.0, 1.2, 1.5, 1.8, 2.0, 2.5],
            'atr_mult_tp': [2.0, 2.5, 3.0, 3.5, 4.0, 5.0],
            'risk_pct': [0.3, 0.5, 0.7],
        }
    },
    # MA Crossover on AUDUSD H1
    {
        'name': 'MACrossover_AUDUSD_H1',
        'symbol': 'AUDUSD',
        'timeframe': 'H1',
        'strategy_class': MACrossoverStrategy,
        'param_grid': {
            'fast_period': [8, 10, 12, 15, 20],
            'slow_period': [20, 21, 25, 30, 40, 50],
            'sl_pips': [100, 150, 200, 250],
            'tp_pips': [200, 300, 400, 500],
            'risk_pct': [0.5, 1.0],
            'ma_type': ['EMA', 'SMA'],
        }
    },
]


def run_sweep(config: dict) -> pd.DataFrame:
    """Run parameter sweep for a single config."""
    print(f"\n{'='*60}")
    print(f"Running sweep: {config['name']}")
    print(f"{'='*60}")

    # Load data
    spec = DataSpec(
        symbol=config['symbol'],
        timeframe=config['timeframe'],
        source='parquet',
        start='2022-01-01',
        end='2022-12-31'
    )
    data = load_data(spec)
    data.attrs['timeframe'] = config['timeframe']
    data.index.name = config['symbol']
    print(f"Loaded {len(data)} bars")

    # Run sweep
    config_obj = BacktestConfig(initial_balance=100_000)
    results_df = run_param_sweep(
        config['strategy_class'],
        config['param_grid'],
        data,
        config_obj,
        n_jobs=4,
        metric='profit_factor'
    )

    # Save results
    output_path = Path(f"data/backtests/sweep_{config['name']}.csv")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    results_df.to_csv(output_path, index=False)
    print(f"Saved to {output_path}")

    # Show top 10
    print(f"\nTop 10 by profit_factor:")
    param_cols = list(config['param_grid'].keys())
    metric_cols = [c for c in ['profit_factor', 'total_pnl', 'max_drawdown_pct', 'win_rate', 'total_trades', 'sharpe_ratio'] if c in results_df.columns]
    print(results_df.head(10)[param_cols + metric_cols].to_string())

    return results_df


def main():
    all_results = {}

    for config in SWEEP_CONFIGS:
        try:
            df = run_sweep(config)
            all_results[config['name']] = df
        except Exception as e:
            print(f"ERROR in {config['name']}: {e}")
            import traceback
            traceback.print_exc()

    # Summary
    print(f"\n{'='*60}")
    print("SWEEP SUMMARY")
    print(f"{'='*60}")

    for name, df in all_results.items():
        if len(df) == 0:
            print(f"{name}: No results")
            continue

        best = df.iloc[0]
        param_cols = [c for c in df.columns if c not in ['profit_factor', 'total_pnl', 'max_drawdown_pct', 'win_rate', 'total_trades', 'sharpe_ratio', 'avg_win', 'avg_loss', 'largest_win', 'largest_loss', 'avg_trade', 'std_pnl', 'total_commission', 'total_swap', 'symbols', 'trading_days']]
        params_str = ', '.join([f"{c}={best[c]}" for c in param_cols[:5]])

        print(f"\n{name}:")
        print(f"  Best PF: {best['profit_factor']:.3f}")
        print(f"  PnL: ${best['total_pnl']:,.0f}")
        print(f"  Max DD: {best.get('max_drawdown_pct', 0):.1f}%")
        print(f"  Win Rate: {best['win_rate']:.1f}%")
        print(f"  Trades: {int(best['total_trades'])}")
        print(f"  Params: {params_str}")

    # Save combined summary
    summary = {}
    for name, df in all_results.items():
        if len(df) > 0:
            best = df.iloc[0]
            summary[name] = {
                'profit_factor': float(best['profit_factor']),
                'total_pnl': float(best['total_pnl']),
                'max_drawdown_pct': float(best.get('max_drawdown_pct', 0)),
                'win_rate': float(best['win_rate']),
                'total_trades': int(best['total_trades']),
                'best_params': {c: best[c] for c in df.columns if c in best.index and c not in ['profit_factor', 'total_pnl', 'max_drawdown_pct', 'win_rate', 'total_trades', 'sharpe_ratio', 'avg_win', 'avg_loss', 'largest_win', 'largest_loss', 'avg_trade', 'std_pnl', 'total_commission', 'total_swap', 'symbols', 'trading_days']}
            }

    with open('data/backtests/sweep_summary.json', 'w') as f:
        json.dump(summary, f, indent=2)
    print(f"\nSaved summary to data/backtests/sweep_summary.json")


if __name__ == '__main__':
    main()