#!/usr/bin/env python3
"""
Scalping Two-Pass Sweep — EMA Ribbon + RSI and Bollinger Band Scalping
Tests on 8 major FX pairs on M5 and M15 timeframes.

Pass 1: Gate 1 filter (PF>1, PnL>0, trades>=100 for scalping)
Pass 2: Full 10-gate validation (robustness ±25%, Monte Carlo 2000 sims, etc.)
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
    ScalpingStrategy, ScalpingBollingerStrategy,
)
from dash.quant_dash.core.statistics import StatisticsEngine
from dash.quant_dash.core.monte_carlo import MonteCarloEngine, run_prop_simulation, MonteCarloConfig


# ──────────────────────────────────────────────────────────────────────
# CONFIGURATION
# ──────────────────────────────────────────────────────────────────────

SYMBOLS = [
    'EURUSD', 'GBPUSD', 'USDJPY', 'USDCHF',  # Majors
    'AUDUSD', 'NZDUSD', 'USDCAD', 'EURJPY',  # Crosses + JPY
]

TIMEFRAMES = ['M5', 'M15']  # Scalping timeframes

# Date range - use recent data for scalping (last 2 years for M5, 4 years for M15)
START_DATE_M5 = '2022-01-01'
START_DATE_M15 = '2020-01-01'
END_DATE = '2024-12-31'

# Gate 1 thresholds - higher trade count for scalping
MIN_PROFIT_FACTOR = 1.0
MIN_TOTAL_PNL = 0
MIN_TRADES_M5 = 200
MIN_TRADES_M15 = 100

# Output
OUTPUT_DIR = Path(r"c:\Users\motwa\Downloads\Trishul\data\backtests\scalping_sweep")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

FINAL_DIR = Path(r"c:\Users\motwa\Downloads\Trishul\data\backtests\final_strategies")
FINAL_DIR.mkdir(parents=True, exist_ok=True)


# ──────────────────────────────────────────────────────────────────────
# PARAMETER GRIDS (REDUCED for faster testing)
# ──────────────────────────────────────────────────────────────────────

SCALPING_EMA_GRID = {
    'ema_fast': [9],           # 1 value
    'ema_medium': [21],        # 1 value
    'ema_slow': [50],          # 1 value
    'rsi_period': [7],         # 1 value
    'rsi_ob': [70.0],
    'rsi_os': [30.0],
    'sl_pips': [8, 10],        # 2 values
    'tp_pips': [12, 15],       # 2 values
    'risk_pct': [0.25],        # 1 value
    'max_spread_pips': [1.5, 2.0],
    'session_filter': [True],
}
# 1 × 1 × 1 × 1 × 2 × 2 × 1 × 2 × 1 = 8 combos per symbol/timeframe

SCALPING_BB_GRID = {
    'bb_period': [20],
    'bb_dev': [2.0, 2.5],      # 2 values
    'rsi_period': [7],         # 1 value
    'rsi_ob': [80.0],          # 1 value
    'rsi_os': [20.0],          # 1 value
    'sl_pips': [8, 10, 12],    # 3 values
    'tp_pips': [6, 8],         # 2 values
    'risk_pct': [0.25],        # 1 value
    'max_spread_pips': [1.5, 2.0],
}
# 1 × 2 × 1 × 1 × 1 × 3 × 2 × 1 × 2 = 24 combos per symbol/timeframe


# ──────────────────────────────────────────────────────────────────────
# STRATEGY CLASS MAP
# ──────────────────────────────────────────────────────────────────────

STRATEGIES = {
    'Scalping_EMA_RSI': (ScalpingStrategy, SCALPING_EMA_GRID),
    'Scalping_BB': (ScalpingBollingerStrategy, SCALPING_BB_GRID),
}


# ──────────────────────────────────────────────────────────────────────
# HELPER FUNCTIONS
# ──────────────────────────────────────────────────────────────────────

def load_symbol_data(symbol: str, timeframe: str) -> pd.DataFrame:
    """Load data for a symbol/timeframe."""
    start = START_DATE_M5 if timeframe == 'M5' else START_DATE_M15
    spec = DataSpec(
        symbol=symbol,
        timeframe=timeframe,
        source='parquet',
        start=start,
        end=END_DATE,
    )
    df = load_data(spec)
    df.attrs['timeframe'] = timeframe
    df.index.name = symbol
    return df


def run_backtest(strategy_class, params, data, config):
    """Run single backtest."""
    strategy = strategy_class(**params)
    bt = VectorizedBacktester(config)
    result = bt.run(strategy, data)
    stats = result.trades.summary_stats()
    return {**params, **stats, 'trades_list': result.trades}


def test_combination(args):
    """Test one parameter combination - for parallel execution."""
    strategy_class, params, data, config = args
    try:
        return run_backtest(strategy_class, params, data, config)
    except Exception as e:
        return {**params, 'error': str(e)}


def run_pass1(strategy_name, strategy_class, param_grid, data, config, timeframe):
    """Pass 1: Fast filter - Gate 1 only."""
    keys = list(param_grid.keys())
    values = list(param_grid.values())
    combinations = list(product(*values))

    min_trades = MIN_TRADES_M5 if timeframe == 'M5' else MIN_TRADES_M15
    print(f"  Pass 1: Testing {len(combinations)} combinations (min trades: {min_trades})...")

    args_list = [(strategy_class, dict(zip(keys, combo)), data, config) for combo in combinations]

    results = []
    with ProcessPoolExecutor(max_workers=4) as executor:
        futures = [executor.submit(test_combination, args) for args in args_list]
        for fut in as_completed(futures):
            results.append(fut.result())

    df = pd.DataFrame(results)

    # Gate 1 filter
    gate1 = df[
        (df.get('profit_factor', 0) > MIN_PROFIT_FACTOR) &
        (df.get('total_pnl', 0) > MIN_TOTAL_PNL) &
        (df.get('total_trades', 0) >= min_trades)
    ].copy()

    print(f"  Pass 1: {len(gate1)} / {len(df)} passed Gate 1")
    return gate1


def run_pass2(strategy_name, strategy_class, gate1_results, data, config, symbol, timeframe):
    """Pass 2: Full 10-gate validation on Gate 1 passers."""
    if len(gate1_results) == 0:
        return []

    print(f"  Pass 2: Full validation on {len(gate1_results)} configs...")

    stats_engine = StatisticsEngine()
    mc_engine = MonteCarloEngine(n_simulations=2000)

    final_results = []

    min_trades = MIN_TRADES_M5 if timeframe == 'M5' else MIN_TRADES_M15

    for _, row in gate1_results.iterrows():
        params = row.to_dict()
        # Remove metric columns
        for k in ['profit_factor', 'total_pnl', 'total_trades', 'win_rate', 'max_drawdown_pct',
                  'sharpe_ratio', 'avg_win', 'avg_loss', 'largest_win', 'largest_loss',
                  'consecutive_wins', 'consecutive_losses', 'expectancy', 'error', 'trades_list']:
            params.pop(k, None)

        try:
            strategy = strategy_class(**params)
            bt = VectorizedBacktester(config)
            result = bt.run(strategy, data)
            trades = result.trades

            if len(trades) < min_trades:
                continue

            metrics = trades.summary_stats()

            # ── GATE 1: In-Sample (already passed) ──
            gate1_pass = True

            # ── GATE 2: Out-of-Sample (last 25%) ──
            n = len(trades)
            split_idx = int(n * 0.75)
            oos_trades = trades.trades[split_idx:] if split_idx < n else trades.trades
            gate2_pass = len(oos_trades) >= 20 and sum(t.pnl for t in oos_trades) > 0

            # ── GATE 3: Parameter Robustness (±25% on core params) ──
            core_params = {k: v for k, v in params.items()
                          if k in ['ema_fast', 'ema_medium', 'ema_slow', 'rsi_period',
                                   'sl_pips', 'tp_pips', 'risk_pct', 'max_spread_pips',
                                   'bb_period', 'bb_dev', 'rsi_ob', 'rsi_os']}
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
            gate3_pass = robustness_pass_rate >= 0.8  # 80% of variations must be profitable

            # ── GATE 4: Multi-Timeframe (test M15 if M5, M5 if M15) ──
            gate4_pass = False  # Requires loading different timeframe

            # ── GATE 5: Multi-Instrument (test on 2+ other symbols same class) ──
            gate5_pass = False  # Requires cross-symbol testing

            # ── GATE 6: Statistical Significance ──
            stat_result = stats_engine.analyze(trades, config.initial_balance)
            p_value = stat_result.p_value
            gate6_pass = p_value < 0.05

            # ── GATE 7: Monte Carlo (p95 DD < 5% for prop) ──
            mc_config = MonteCarloConfig(
                n_simulations=2000,
                method="shuffle",
                starting_balance=config.initial_balance,
                ruin_threshold=0.05,  # 5% max DD
                blowup_threshold=0.10,
            )
            try:
                mc_result = mc_engine.run(trades, mc_config)
                p95_dd = mc_result.max_drawdown_pct.get(95, 100) * 100  # Convert to percentage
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

            # ── GATE 8: Portfolio Fit (DD correlation < 0.5) ──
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

            # Save if passes 3+ extra gates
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
    print("SCALPING TWO-PASS SWEEP (M5/M15)")
    print(f"Symbols: {SYMBOLS}")
    print(f"Timeframes: {TIMEFRAMES}")
    print(f"Period M5: {START_DATE_M5} to {END_DATE}")
    print(f"Period M15: {START_DATE_M15} to {END_DATE}")
    print("=" * 70)

    config = BacktestConfig(initial_balance=100_000)

    all_final_results = []

    for strategy_name, (strategy_class, param_grid) in STRATEGIES.items():
        print(f"\n{'='*70}")
        print(f"STRATEGY: {strategy_name}")
        print(f"Grid size: {np.prod([len(v) for v in param_grid.values()])} combos")
        print(f"{'='*70}")

        for symbol in SYMBOLS:
            for timeframe in TIMEFRAMES:
                print(f"\n--- {symbol} {timeframe} ---")

                try:
                    data = load_symbol_data(symbol, timeframe)
                    print(f"  Loaded {len(data)} bars")

                    # Skip if too little data
                    if len(data) < 1000:
                        print(f"  SKIP: Insufficient data ({len(data)} bars)")
                        continue

                    # Pass 1
                    gate1_results = run_pass1(strategy_name, strategy_class, param_grid, data, config, timeframe)

                    # Pass 2
                    final_results = run_pass2(strategy_name, strategy_class, gate1_results, data, config, symbol, timeframe)
                    all_final_results.extend(final_results)

                    # Save Pass 1 results
                    if len(gate1_results) > 0:
                        fname = OUTPUT_DIR / f"pass1_{strategy_name}_{symbol}_{timeframe}.csv"
                        gate1_results.to_csv(fname, index=False)
                        print(f"  Saved Pass 1 to {fname}")

                except FileNotFoundError:
                    print(f"  SKIP: Data not found for {symbol} {timeframe}")
                except Exception as e:
                    print(f"  ERROR: {e}")

    # Summary
    print("\n" + "=" * 70)
    print("SUMMARY")
    print("=" * 70)

    if all_final_results:
        summary_df = pd.DataFrame([{
            'Strategy': r['strategy_name'],
            'Symbol': r['symbol'],
            'TF': r['timeframe'],
            'PF': r['metrics'].get('profit_factor', 0),
            'PnL': r['metrics'].get('total_pnl', 0),
            'Trades': r['metrics'].get('total_trades', 0),
            'MaxDD%': r['metrics'].get('max_drawdown_pct', 0),
            'MC_p95DD%': r['monte_carlo'].get('p95_max_drawdown_pct', 100),
            'PropPass%': r['prop_firm_sim'].get('pass_rate', 0),
            'Robust%': r['robustness'].get('pass_rate_pct', 0),
            'ExtraGates': r['extra_gates_passed'],
        } for r in all_final_results])

        summary_df = summary_df.sort_values('ExtraGates', ascending=False)
        print(summary_df.to_string(index=False))

        # Save summary
        summary_path = OUTPUT_DIR / "summary_all.csv"
        summary_df.to_csv(summary_path, index=False)
        print(f"\nSummary saved to {summary_path}")
    else:
        print("No configurations passed Pass 2 validation.")

    print(f"\nFinal strategies saved to: {FINAL_DIR}")


if __name__ == "__main__":
    main()