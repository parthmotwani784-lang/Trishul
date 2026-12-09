#!/usr/bin/env python3
"""
H4 Timeframe Sweep for Remaining Strategies (Optimized)
Tests Heikin_Ashi, Donchian, Supertrend, MeanReversion
on 8 major FX pairs on H4 timeframe.
"""

import sys
sys.path.insert(0, r"c:\Users\motwa\Downloads\Trishul")

import pandas as pd
import numpy as np
import json
from pathlib import Path
from datetime import datetime
from concurrent.futures import ProcessPoolExecutor, as_completed
from itertools import product

from dash.quant_dash.backtester.vectorized_engine import (
    DataSpec, load_data, VectorizedBacktester, BacktestConfig, get_cost_model, SizingConfig,
    HeikinAshiStrategy, DonchianBreakoutStrategy,
    SupertrendStrategy, MeanReversionStrategy,
)
from dash.quant_dash.core.statistics import StatisticsEngine
from dash.quant_dash.core.monte_carlo import MonteCarloEngine, run_prop_simulation, MonteCarloConfig


# ──────────────────────────────────────────────────────────────────────
# CONFIGURATION
# ──────────────────────────────────────────────────────────────────────

SYMBOLS_FX = [
    'EURUSD', 'GBPUSD', 'USDJPY', 'USDCHF',
    'AUDUSD', 'NZDUSD', 'USDCAD', 'EURJPY',
]

TIMEFRAMES = ['H4']

START_DATE = '2018-01-01'
END_DATE = '2024-12-31'

MIN_PROFIT_FACTOR = 1.0
MIN_TOTAL_PNL = 0
MIN_TRADES = 30

OUTPUT_DIR = Path(r"c:\Users\motwa\Downloads\Trishul\data\backtests\h4_sweep")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

FINAL_DIR = Path(r"c:\Users\motwa\Downloads\Trishul\data\backtests\final_strategies")
FINAL_DIR.mkdir(parents=True, exist_ok=True)


# ──────────────────────────────────────────────────────────────────────
# PARAMETER GRIDS (OPTIMIZED - smaller grids for speed)
# ──────────────────────────────────────────────────────────────────────

HEIKIN_ASHI_GRID = {
    'ha_period': [15, 20, 25, 30],
    'atr_period': [14],
    'atr_mult_sl': [1.5, 2.0, 2.5],
    'atr_mult_tp': [2.0, 2.5, 3.0],
    'risk_pct': [0.5, 1.0],
}
# 4 × 3 × 3 × 2 = 72 combos

DONCHIAN_GRID = {
    'entry_period': [10, 20, 30],
    'exit_period': [5, 10, 15],
    'atr_period': [14],
    'atr_mult_sl': [1.5, 2.0, 2.5],
    'atr_mult_tp': [2.0, 2.5, 3.0],
    'risk_pct': [0.5, 1.0],
    'use_channel_exit': [False],
    'adx_period': [14],
    'adx_threshold': [20.0, 25.0],
}
# 3 × 3 × 3 × 3 × 2 × 1 × 1 × 2 = 324 combos

SUPERTREND_GRID = {
    'st_period': [10, 12, 15],
    'st_mult': [2.0, 3.0, 4.0],
    'atr_period': [14],
    'risk_pct': [0.5, 1.0],
    'adx_period': [14],
    'adx_threshold': [20.0, 25.0],
}
# 3 × 3 × 1 × 2 × 1 × 2 = 36 combos

MEAN_REVERSION_GRID = {
    'bb_period': [20],
    'bb_deviation': [2.0, 2.5],
    'rsi_period': [14],
    'rsi_ob': [70.0],
    'rsi_os': [30.0],
    'atr_period': [14],
    'atr_mult_sl': [1.5, 2.0, 2.5],
    'atr_mult_tp': [2.0, 2.5, 3.0],
    'risk_pct': [0.3, 0.5],
}
# 1 × 2 × 1 × 1 × 1 × 1 × 3 × 3 × 2 = 36 combos


# ──────────────────────────────────────────────────────────────────────
# STRATEGY CLASS MAP (SKIP MA_Crossover - already done)
# ──────────────────────────────────────────────────────────────────────

STRATEGIES = {
    'Heikin_Ashi': (HeikinAshiStrategy, HEIKIN_ASHI_GRID),
    'Donchian_Breakout': (DonchianBreakoutStrategy, DONCHIAN_GRID),
    'Supertrend': (SupertrendStrategy, SUPERTREND_GRID),
    'Mean_Reversion': (MeanReversionStrategy, MEAN_REVERSION_GRID),
}


# ──────────────────────────────────────────────────────────────────────
# HELPER FUNCTIONS
# ──────────────────────────────────────────────────────────────────────

def load_symbol_data(symbol: str, timeframe: str) -> pd.DataFrame:
    spec = DataSpec(
        symbol=symbol,
        timeframe=timeframe,
        source='parquet',
        start=START_DATE,
        end=END_DATE,
    )
    df = load_data(spec)
    df.attrs['timeframe'] = timeframe
    df.index.name = symbol
    return df


def run_backtest(strategy_class, params, data, config):
    strategy = strategy_class(**params)
    bt = VectorizedBacktester(config)
    result = bt.run(strategy, data)
    stats = result.trades.summary_stats()
    return {**params, **stats, 'trades_list': result.trades}


def test_combination(args):
    strategy_class, params, data, config = args
    try:
        return run_backtest(strategy_class, params, data, config)
    except Exception as e:
        return {**params, 'error': str(e)}


def run_pass1(strategy_name, strategy_class, param_grid, data, config):
    keys = list(param_grid.keys())
    values = list(param_grid.values())
    combinations = list(product(*values))

    print(f"  Pass 1: Testing {len(combinations)} combinations...")

    args_list = [(strategy_class, dict(zip(keys, combo)), data, config) for combo in combinations]

    results = []
    with ProcessPoolExecutor(max_workers=4) as executor:
        futures = [executor.submit(test_combination, args) for args in args_list]
        for fut in as_completed(futures):
            results.append(fut.result())

    df = pd.DataFrame(results)

    gate1 = df[
        (df.get('profit_factor', 0) > MIN_PROFIT_FACTOR) &
        (df.get('total_pnl', 0) > MIN_TOTAL_PNL) &
        (df.get('total_trades', 0) >= MIN_TRADES)
    ].copy()

    print(f"  Pass 1: {len(gate1)} / {len(df)} passed Gate 1")
    return gate1


def run_pass2(strategy_name, strategy_class, gate1_results, data, config, symbol, timeframe):
    if len(gate1_results) == 0:
        return []

    print(f"  Pass 2: Full validation on {len(gate1_results)} configs...")

    stats_engine = StatisticsEngine()
    mc_engine = MonteCarloEngine(n_simulations=2000)

    final_results = []

    for _, row in gate1_results.iterrows():
        params = row.to_dict()
        for k in ['profit_factor', 'total_pnl', 'total_trades', 'win_rate', 'max_drawdown_pct',
                  'sharpe_ratio', 'avg_win', 'avg_loss', 'largest_win', 'largest_loss',
                  'consecutive_wins', 'consecutive_losses', 'expectancy', 'error', 'trades_list']:
            params.pop(k, None)

        try:
            strategy = strategy_class(**params)
            bt = VectorizedBacktester(config)
            result = bt.run(strategy, data)
            trades = result.trades

            if len(trades) < MIN_TRADES:
                continue

            metrics = trades.summary_stats()

            # ── GATE 1: In-Sample ──
            gate1_pass = True

            # ── GATE 2: Out-of-Sample ──
            n = len(trades)
            split_idx = int(n * 0.75)
            oos_trades = trades.trades[split_idx:] if split_idx < n else trades.trades
            gate2_pass = len(oos_trades) >= 10 and sum(t.pnl for t in oos_trades) > 0

            # ── GATE 3: Parameter Robustness (±25% on core params) ──
            core_params = {k: v for k, v in params.items()
                          if k in ['ha_period', 'atr_mult_sl', 'atr_mult_tp',
                                   'entry_period', 'exit_period', 'atr_mult_sl', 'atr_mult_tp',
                                   'st_period', 'st_mult',
                                   'bb_deviation', 'atr_mult_sl', 'atr_mult_tp', 'risk_pct']}
            robustness_results = []
            for param_name, base_val in core_params.items():
                if isinstance(base_val, bool):
                    test_vals = [not base_val]
                elif isinstance(base_val, int):
                    test_vals = [max(1, int(base_val * 0.75)), int(base_val * 1.25)]
                else:
                    test_vals = [base_val * 0.75, base_val * 1.25]

                for test_val in test_vals:
                    test_params = params.copy()
                    test_params[param_name] = test_val
                    try:
                        test_strat = strategy_class(**test_params)
                        test_result = bt.run(test_strat, data)
                        test_metrics = test_result.trades.summary_stats()
                        robustness_results.append(test_metrics.get('profit_factor', 0) > 1.0 and test_metrics.get('total_pnl', 0) > 0)
                    except:
                        robustness_results.append(False)

            robustness_pass_rate = sum(robustness_results) / len(robustness_results) if robustness_results else 0
            gate3_pass = robustness_pass_rate >= 0.8

            # ── GATE 4: Multi-Timeframe ──
            gate4_pass = False

            # ── GATE 5: Multi-Instrument ──
            gate5_pass = False

            # ── GATE 6: Statistical Significance ──
            stat_result = stats_engine.analyze(trades, config.initial_balance)
            p_value = stat_result.p_value
            gate6_pass = p_value < 0.05

            # ── GATE 7: Monte Carlo ──
            mc_config = MonteCarloConfig(
                n_simulations=2000,
                method="shuffle",
                starting_balance=config.initial_balance,
                ruin_threshold=0.05,
                blowup_threshold=0.10,
            )
            try:
                mc_result = mc_engine.run(trades, mc_config)
                p95_dd = mc_result.max_drawdown_pct.get(95, 100) * 100
                gate7_pass = p95_dd < 5.0
                mc_result_dict = {
                    'p95_max_drawdown_pct': p95_dd,
                    'median_max_drawdown_pct': mc_result.max_drawdown_pct.get(50, 0) * 100,
                    'profit_prob_pct': mc_result.profit_probability * 100,
                    'ruin_prob_pct': mc_result.ruin_probability * 100,
                    'blowup_prob_pct': mc_result.blowup_probability * 100,
                }
            except Exception as e:
                print(f"    MC error: {e}")
                p95_dd = 100
                gate7_pass = False
                mc_result_dict = {'p95_max_drawdown_pct': 100}

            # ── GATE 8: Portfolio Fit ──
            gate8_pass = False

            # ── GATE 9: Prop Firm Simulation ──
            firm_config = {
                'max_dd_pct': 0.10,
                'daily_dd_pct': 0.05,
                'target_pct': 0.10,
            }
            try:
                prop_result = run_prop_simulation(trades, firm_config, n_simulations=2000)
                gate9_pass = prop_result.get('pass_rate', 0) > 50
            except Exception as e:
                print(f"    Prop sim error: {e}")
                prop_result = {'pass_rate': 0}
                gate9_pass = False

            # ── GATE 10: Paper → Live ──
            gate10_pass = False

            gates = {
                'gate1_in_sample': gate1_pass,
                'gate2_oos': gate2_pass,
                'gate3_robustness': gate3_pass,
                'gate4_multi_tf': gate4_pass,
                'gate5_multi_instrument': gate5_pass,
                'gate6_significance': gate6_pass,
                'gate7_monte_carlo': gate7_pass,
                'gate8_portfolio_fit': gate8_pass,
                'gate9_prop_firm': gate9_pass,
                'gate10_paper_live': gate10_pass,
            }

            extra_gates_passed = sum([gate2_pass, gate3_pass, gate6_pass, gate7_pass, gate9_pass])

            final_result = {
                'strategy_name': strategy_name,
                'symbol': symbol,
                'timeframe': timeframe,
                'params': params,
                'gates_passed': gates,
                'metrics': metrics,
                'monte_carlo': mc_result_dict,
                'prop_firm_sim': prop_result,
                'robustness': {
                    'pass_rate_pct': robustness_pass_rate * 100,
                    'profitable_combos': sum(robustness_results),
                    'total_combos': len(robustness_results),
                },
                'extra_gates_passed': extra_gates_passed,
                'notes': f"Extra gates: {extra_gates_passed}/5. MC p95 DD: {p95_dd:.1f}%. Prop pass: {prop_result.get('pass_rate', 0):.1f}%."
            }

            final_results.append(final_result)

            if extra_gates_passed >= 3:
                fname = f"{strategy_name}_{symbol}_{timeframe}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
                with open(FINAL_DIR / fname, 'w') as f:
                    json.dump(final_result, f, indent=2, default=str)
                print(f"    ✓ SAVED: {fname} (extra gates: {extra_gates_passed})")

        except Exception as e:
            print(f"    ✗ Error on {params}: {e}")

    return final_results


def main():
    print("=" * 70)
    print("H4 TIMEFRAME SWEEP - REMAINING STRATEGIES (v2 - MA_Crossover skipped)")
    print(f"Symbols: {SYMBOLS_FX}")
    print(f"Timeframes: {TIMEFRAMES}")
    print(f"Period: {START_DATE} to {END_DATE}")
    print("=" * 70)

    config = BacktestConfig(initial_balance=100_000)

    all_final_results = []

    for strategy_name, (strategy_class, param_grid) in STRATEGIES.items():
        print(f"\n{'='*70}")
        print(f"STRATEGY: {strategy_name}")
        print(f"Grid size: {np.prod([len(v) for v in param_grid.values()])} combos")
        print(f"{'='*70}")

        for symbol in SYMBOLS_FX:
            for timeframe in TIMEFRAMES:
                print(f"\n--- {symbol} {timeframe} ---")

                try:
                    data = load_symbol_data(symbol, timeframe)
                    print(f"  Loaded {len(data)} bars")

                    if len(data) < 100:
                        print(f"  SKIP: Insufficient data ({len(data)} bars)")
                        continue

                    gate1_results = run_pass1(strategy_name, strategy_class, param_grid, data, config)
                    final_results = run_pass2(strategy_name, strategy_class, gate1_results, data, config, symbol, timeframe)
                    all_final_results.extend(final_results)

                    if len(gate1_results) > 0:
                        fname = OUTPUT_DIR / f"pass1_{strategy_name}_{symbol}_{timeframe}.csv"
                        gate1_results.to_csv(fname, index=False)
                        print(f"  Saved Pass 1 to {fname}")

                except FileNotFoundError:
                    print(f"  SKIP: Data not found for {symbol} {timeframe}")

    print("\n" + "=" * 70)
    print("SWEEP COMPLETE")
    print("=" * 70)
    print(f"Total final strategies saved: {len(all_final_results)}")

    if all_final_results:
        all_final_results.sort(key=lambda x: x['extra_gates_passed'], reverse=True)
        print("\nTop results:")
        for r in all_final_results[:10]:
            print(f"  {r['strategy_name']}_{r['symbol']}_{r['timeframe']}: "
                  f"ExtraGates={r['extra_gates_passed']}/5, PF={r['metrics'].get('profit_factor',0):.2f}, "
                  f"MC_p95_DD={r['monte_carlo'].get('p95_max_drawdown_pct',0):.1f}%, "
                  f"Prop={r['prop_firm_sim'].get('pass_rate',0):.1f}%")


if __name__ == "__main__":
    main()