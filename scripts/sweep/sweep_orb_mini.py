#!/usr/bin/env python3
"""
Mini Opening Range Breakout test - just a few combos to see if it works.
"""

import sys
import json
from itertools import product
from pathlib import Path

sys.path.insert(0, r"c:\Users\motwa\Downloads\Trishul")

from dash.quant_dash.backtester.vectorized_engine import (
    VectorizedBacktester, BacktestConfig, DataSpec, load_data,
    OpeningRangeBreakoutStrategy
)
from dash.quant_dash.core.monte_carlo import MonteCarloEngine, MonteCarloConfig
from dash.quant_dash.core.statistics import StatisticsEngine


# Test just EURUSD on H1 with 4 combos
SYMBOLS = ['EURUSD']
TIMEFRAME = 'H1'

PASS1_PARAMS = {
    'Opening_Range_Breakout': {
        'session_start': ['08:00'],      # London open
        'session_end': ['09:00'],        # 1-hour OR window
        'or_period_minutes': [60],
        'sl_atr_mult': [1.5, 2.0],
        'tp_atr_mult': [2.0, 3.0],
        'risk_pct': [0.3],
    },
}


def run_backtest(symbol, timeframe, strategy_class, params):
    spec = DataSpec(symbol=symbol, timeframe=timeframe, source='parquet')
    data = load_data(spec)
    data.attrs['timeframe'] = timeframe
    data.index.name = symbol

    strategy = strategy_class(**params)
    bt_config = BacktestConfig(initial_balance=100_000)
    bt = VectorizedBacktester(bt_config)
    result = bt.run(strategy, data)
    return result.trades, result.metrics, result.equity_curve


def gate_1_check(metrics):
    return metrics['profit_factor'] > 1.0 and metrics['total_pnl'] > 0


def run_monte_carlo(trades):
    config = MonteCarloConfig(
        n_simulations=2000,
        method='block_bootstrap',
        block_size=5,
        starting_balance=100000,
        ruin_threshold=0.05,
        blowup_threshold=0.10
    )
    engine = MonteCarloEngine()
    result = engine.run(trades, config)
    return {
        'p95_dd': result.max_drawdown_pct[95] * 100,
        'median_dd': result.max_drawdown_pct[50] * 100,
        'profit_prob': result.profit_probability * 100,
        'ruin_prob': result.ruin_probability * 100,
        'blowup_prob': result.blowup_probability * 100,
        'passed': result.max_drawdown_pct[95] < 0.05
    }


def main():
    print("=" * 80)
    print("ORB MINI TEST (EURUSD, H1)")
    print("=" * 80)

    for strategy_name, param_grid in PASS1_PARAMS.items():
        strategy_class = OpeningRangeBreakoutStrategy

        keys = list(param_grid.keys())
        values = list(param_grid.values())
        combos = list(product(*values))

        print(f"\n{strategy_name}: {len(combos)} combinations x {len(SYMBOLS)} symbols = {len(combos) * len(SYMBOLS)} tests")

        for symbol in SYMBOLS:
            print(f"\n  === {symbol} ===")

            for i, combo in enumerate(combos):
                params = dict(zip(keys, combo))

                try:
                    trades, metrics, equity = run_backtest(symbol, TIMEFRAME, strategy_class, params)
                    gate1 = gate_1_check(metrics)

                    if gate1:
                        mc = run_monte_carlo(trades)

                        print(f"    ✅ PASS: PF={metrics['profit_factor']:.2f}, PnL=${metrics['total_pnl']:,.0f}, "
                              f"DD={metrics['max_drawdown_pct']:.1f}%, Trades={metrics['total_trades']}, "
                              f"MC_p95={mc['p95_dd']:.1f}% {'✅' if mc['passed'] else '❌'}")
                    else:
                        print(f"    ❌ FAIL: PF={metrics['profit_factor']:.2f}, PnL=${metrics['total_pnl']:,.0f}, "
                              f"DD={metrics['max_drawdown_pct']:.1f}%, Trades={metrics['total_trades']}")

                except Exception as e:
                    print(f"    ERROR {params}: {e}")

    print(f"\n{'='*80}")
    print("MINI TEST COMPLETE")
    print(f"{'='*80}")


if __name__ == "__main__":
    main()