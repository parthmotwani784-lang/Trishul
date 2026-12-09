#!/usr/bin/env python3
"""
Volatility Breakout Two-Pass Sweep — ATR Squeeze, BB Squeeze, NR7/Inside Day
Tests on XAUUSD (Gold) and 8 major FX pairs on D1 and H4 timeframes.

Pass 1: Gate 1 filter (PF>1, PnL>0, trades>=30)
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
    AtrSqueezeStrategy, BollingerSqueezeStrategy, NR7InsideDayStrategy,
)
from dash.quant_dash.core.statistics import StatisticsEngine
from dash.quant_dash.core.monte_carlo import MonteCarloEngine, run_prop_simulation, MonteCarloConfig


# ──────────────────────────────────────────────────────────────────────
# CONFIGURATION
# ──────────────────────────────────────────────────────────────────────

SYMBOLS = [
    'XAUUSD',  # Gold - primary target
    'EURUSD', 'GBPUSD', 'USDJPY', 'USDCHF',  # Majors
]

TIMEFRAMES = ['D1']  # Start with D1 only for speed

# Date range - use full available data
START_DATE = '2018-01-01'
END_DATE = '2024-12-31'

# Gate 1 thresholds
MIN_PROFIT_FACTOR = 1.0
MIN_TOTAL_PNL = 0
MIN_TRADES = 30

# Output
OUTPUT_DIR = Path(r"c:\Users\motwa\Downloads\Trishul\data\backtests\volatility_breakout_sweep")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

FINAL_DIR = Path(r"c:\Users\motwa\Downloads\Trishul\data\backtests\final_strategies")
FINAL_DIR.mkdir(parents=True, exist_ok=True)


# ──────────────────────────────────────────────────────────────────────
# PARAMETER GRIDS (FOCUSED - avoiding exponential explosion)
# ──────────────────────────────────────────────────────────────────────

ATR_SQUEEZE_GRID = {
    'atr_period': [14],
    'squeeze_period': [20],
    'squeeze_mult': [0.3, 0.5, 0.7],
    'breakout_period': [10, 20, 30],
    'atr_mult_sl': [1.5, 2.0, 2.5],
    'atr_mult_tp': [2.0, 3.0, 4.0],
    'risk_pct': [0.5],
    'adx_period': [14],
    'adx_threshold': [20.0],
}
# 3 × 3 × 3 × 3 = 81 combos per symbol/timeframe

BB_SQUEEZE_GRID = {
    'bb_period': [20],
    'bb_dev': [2.0],
    'squeeze_period': [20],
    'squeeze_pct': [0.05, 0.1, 0.15, 0.2],
    'breakout_confirm': [True, False],
    'atr_period': [14],
    'atr_mult_sl': [1.5, 2.0, 2.5],
    'atr_mult_tp': [2.0, 3.0, 4.0],
    'risk_pct': [0.5],
}
# 4 × 2 × 3 × 3 = 72 combos per symbol/timeframe

NR7_GRID = {
    'nr_period': [7],
    'use_inside_day': [True, False],
    'breakout_offset': [0.0],
    'atr_period': [14],
    'atr_mult_sl': [1.0, 1.5, 2.0],
    'atr_mult_tp': [2.0, 2.5, 3.0],
    'risk_pct': [0.5],
    'adx_period': [14],
    'adx_threshold': [15.0],
}
# 2 × 3 × 3 = 18 combos per symbol/timeframe


# ──────────────────────────────────────────────────────────────────────
# STRATEGY CLASS MAP
# ──────────────────────────────────────────────────────────────────────

STRATEGIES = {
    'ATR_Squeeze': (AtrSqueezeStrategy, ATR_SQUEEZE_GRID),
    'BB_Squeeze': (BollingerSqueezeStrategy, BB_SQUEEZE_GRID),
    'NR7_InsideDay': (NR7InsideDayStrategy, NR7_GRID),
}


# ──────────────────────────────────────────────────────────────────────
# HELPER FUNCTIONS
# ──────────────────────────────────────────────────────────────────────

def load_symbol_data(symbol: str, timeframe: str) -> pd.DataFrame:
    """Load data for a symbol/timeframe."""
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


def run_pass1(strategy_name, strategy_class, param_grid, data, config):
    """Pass 1: Fast filter - Gate 1 only."""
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

    # Gate 1 filter
    gate1 = df[
        (df.get('profit_factor', 0) > MIN_PROFIT_FACTOR) &
        (df.get('total_pnl', 0) > MIN_TOTAL_PNL) &
        (df.get('total_trades', 0) >= MIN_TRADES)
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

            if len(trades) < MIN_TRADES:
                continue

            metrics = trades.summary_stats()

            # ── GATE 1: In-Sample (already passed) ──
            gate1_pass = True

            # ── GATE 2: Out-of-Sample (last 25%) ──
            n = len(trades)
            split_idx = int(n * 0.75)
            oos_trades = trades.trades[split_idx:] if split_idx < n else trades.trades
            gate2_pass = len(oos_trades) >= 10 and sum(t.pnl for t in oos_trades) > 0

            # ── GATE 3: Parameter Robustness (±25% on core params) ──
            core_params = {k: v for k, v in params.items()
                          if k in ['squeeze_mult', 'breakout_period', 'atr_mult_sl', 'atr_mult_tp',
                                   'squeeze_pct', 'breakout_confirm', 'use_inside_day']}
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

            # ── GATE 4: Multi-Timeframe (test H1 if D1, D1 if H4) ──
            # Skip for now - requires loading different timeframe data
            gate4_pass = False

            # ── GATE 5: Multi-Instrument (test on 2+ other symbols same class) ──
            # Skip for now - requires cross-symbol testing
            gate5_pass = False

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
            # Skip for now - requires portfolio context
            gate8_pass = False

            # ── GATE 9: Prop Firm Simulation ──
            # Use FTMO-like rules: 10% max DD, 5% daily DD, 10% target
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
            gate10_pass = False  # Requires live deployment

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
    print("VOLATILITY BREAKOUT TWO-PASS SWEEP")
    print(f"Symbols: {SYMBOLS}")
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

        for symbol in SYMBOLS:
            for timeframe in TIMEFRAMES:
                print(f"\n--- {symbol} {timeframe} ---")

                try:
                    data = load_symbol_data(symbol, timeframe)
                    print(f"  Loaded {len(data)} bars")

                    # Skip if too little data
                    if len(data) < 100:
                        print(f"  SKIP: Insufficient data ({len(data)} bars)")
                        continue

                    # Pass 1
                    gate1_results = run_pass1(strategy_name, strategy_class, param_grid, data, config)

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
            'PropPass%': r['prop_firm_sim'].get('pass_rate_pct', 0),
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