#!/usr/bin/env python3
"""
Quick Donchian Breakout sweep for XAUUSD M15 with reduced parameter grid.
"""

import sys
sys.path.insert(0, r"c:\Users\motwa\Downloads\Trishul")

import json
import pandas as pd
import numpy as np
from pathlib import Path

from dash.quant_dash.backtester.vectorized_engine import (
    load_data, DataSpec, VectorizedBacktester, BacktestConfig,
    DonchianBreakoutStrategy
)
from dash.quant_dash.core.monte_carlo import MonteCarloEngine, MonteCarloConfig


# Reduced parameter grid for quick testing
entry_periods = [10, 15, 20, 30, 40, 50]
exit_periods = [5, 10, 15, 20]
atr_periods = [10, 14, 20]
atr_mult_sl_list = [1.0, 1.5, 2.0, 2.5]
atr_mult_tp_list = [2.0, 3.0, 4.0]
risk_pcts = [0.5, 0.7]


def run_sweep(symbol: str, timeframe: str = 'M15', n_mc_sims: int = 50, n_robust: int = 5):
    """Two-pass sweep for a single symbol/timeframe."""

    config = BacktestConfig(initial_balance=100_000)

    # Build all valid combos
    combos = []
    for ep in entry_periods:
        for xp in exit_periods:
            if xp >= ep:
                continue
            for ap in atr_periods:
                for sl_mult in atr_mult_sl_list:
                    for tp_mult in atr_mult_tp_list:
                        if tp_mult <= sl_mult:
                            continue
                        for risk in risk_pcts:
                            combos.append((ep, xp, ap, sl_mult, tp_mult, risk))

    total_combos = len(combos)
    print(f"[{symbol} {timeframe}] Total combinations: {total_combos}")

    # Load data
    spec = DataSpec(symbol=symbol, timeframe=timeframe, source='parquet', start='2018-01-01', end='2023-12-31')
    try:
        data = load_data(spec)
        data.attrs['timeframe'] = timeframe
        data.index.name = symbol
        print(f"[{symbol} {timeframe}] Loaded {len(data)} bars")
    except Exception as e:
        print(f"[{symbol} {timeframe}] Failed to load: {e}")
        return []

    # ========== PASS 1: All backtests, Gate 1 filter ==========
    print(f"\n[{symbol} {timeframe}] PASS 1: Running {total_combos} backtests...")
    gate1_passers = []

    for i, (ep, xp, ap, sl_mult, tp_mult, risk) in enumerate(combos):
        params = {
            'entry_period': ep,
            'exit_period': xp,
            'atr_period': ap,
            'atr_mult_sl': sl_mult,
            'atr_mult_tp': tp_mult,
            'risk_pct': risk,
        }

        strategy = DonchianBreakoutStrategy(**params)
        bt = VectorizedBacktester(config)
        result = bt.run(strategy, data)

        trades = result.trades
        metrics = result.metrics

        pf = metrics.get('profit_factor', 0)
        dd = metrics.get('max_drawdown_pct', 100)
        wr = metrics.get('win_rate', 0)
        total_trades = metrics.get('total_trades', 0)
        pnl = metrics.get('total_pnl', 0)

        # Gate 1 check
        gate1_pass = pf > 1.0 and dd < 50 and 20 <= wr <= 80 and total_trades >= 30 and pnl > 0

        if gate1_pass:
            gate1_passers.append({
                'params': params,
                'trades': trades,
                'metrics': metrics,
                'pf': pf,
                'dd': dd,
                'wr': wr,
                'total_trades': total_trades,
                'pnl': pnl,
            })

        # Progress
        if (i + 1) % 50 == 0:
            print(f"  [{symbol} {timeframe}] {i+1}/{total_combos} processed, {len(gate1_passers)} Gate-1 passers")

    print(f"\n[{symbol} {timeframe}] PASS 1 COMPLETE: {len(gate1_passers)} / {total_combos} passed Gate 1")

    if not gate1_passers:
        print(f"[{symbol} {timeframe}] No Gate 1 passers, skipping Pass 2")
        return []

    # ========== PASS 2: Robustness + Monte Carlo on Gate 1 passers ==========
    print(f"\n[{symbol} {timeframe}] PASS 2: Running robustness ({n_robust} variations) + Monte Carlo ({n_mc_sims} sims) on {len(gate1_passers)} configs...")

    final_results = []

    for j, passer in enumerate(gate1_passers):
        params = passer['params']
        trades = passer['trades']

        # Robustness test
        robust_count = 0
        for _ in range(n_robust):
            test_params = params.copy()
            test_params['entry_period'] = max(5, int(params['entry_period'] * np.random.uniform(0.75, 1.25)))
            test_params['exit_period'] = max(3, int(params['exit_period'] * np.random.uniform(0.75, 1.25)))
            if test_params['exit_period'] >= test_params['entry_period']:
                test_params['exit_period'] = test_params['entry_period'] - 1
            test_params['atr_period'] = max(5, int(params['atr_period'] * np.random.uniform(0.75, 1.25)))
            test_params['atr_mult_sl'] = max(0.5, params['atr_mult_sl'] * np.random.uniform(0.75, 1.25))
            test_params['atr_mult_tp'] = max(test_params['atr_mult_sl'] + 0.5, params['atr_mult_tp'] * np.random.uniform(0.75, 1.25))
            test_params['risk_pct'] = max(0.1, params['risk_pct'] * np.random.uniform(0.75, 1.25))

            test_strategy = DonchianBreakoutStrategy(**test_params)
            test_bt = VectorizedBacktester(config)
            test_result = test_bt.run(test_strategy, data)
            test_pf = test_result.metrics.get('profit_factor', 0)
            if test_pf > 1.0:
                robust_count += 1

        robust_rate = robust_count / n_robust

        # Monte Carlo
        mc_config = MonteCarloConfig(
            n_simulations=n_mc_sims,
            method="block_bootstrap",
            block_size=5,
            starting_balance=100_000,
        )
        mc_engine = MonteCarloEngine()
        mc_result = mc_engine.run(trades, mc_config)
        p95_dd = mc_result.max_drawdown_pct[95]

        final_results.append({
            'params': params,
            'pf': passer['pf'],
            'dd': passer['dd'],
            'wr': passer['wr'],
            'trades': passer['total_trades'],
            'pnl': passer['pnl'],
            'robust_rate': robust_rate,
            'p95_dd': p95_dd,
            'median_dd': mc_result.max_drawdown_pct[50],
            'profit_prob': mc_result.profit_probability,
            'ruin_prob': mc_result.ruin_probability,
        })

        # Progress
        if (j + 1) % 3 == 0:
            print(f"  [{symbol} {timeframe}] Pass 2: {j+1}/{len(gate1_passers)} processed")

    # Sort by combined score
    final_results.sort(key=lambda x: x['robust_rate'] * x['profit_prob'], reverse=True)

    # Save
    output_dir = Path(f'data/backtests')
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f'donchian_{symbol}_{timeframe}_sweep.json'
    with open(output_path, 'w') as f:
        json.dump(final_results, f, indent=2, default=str)

    print(f"\n[{symbol} {timeframe}] COMPLETE: {len(final_results)} final results saved to {output_path}")

    # Show top 10
    print(f"\n[{symbol} {timeframe}] TOP 10:")
    for i, r in enumerate(final_results[:10]):
        p = r['params']
        passed_both = r['robust_rate'] >= 0.8 and r['p95_dd'] < 0.15
        status = "✓✓" if passed_both else ("✓" if r['robust_rate'] >= 0.8 else ("✓" if r['p95_dd'] < 0.15 else "✗"))
        print(f"  {i+1:2d}. {status} ep={p['entry_period']} xp={p['exit_period']} ap={p['atr_period']} sl={p['atr_mult_sl']} tp={p['atr_mult_tp']} risk={p['risk_pct']}: "
              f"PF={r['pf']:.2f} DD={r['dd']:.1f}% WR={r['wr']:.1f}% Trades={r['trades']} "
              f"PnL=${r['pnl']:,.0f} Robust={r['robust_rate']:.0%} P95DD={r['p95_dd']:.1%} "
              f"ProfitProb={r['profit_prob']:.0%}")

    return final_results


if __name__ == '__main__':
    run_sweep("XAUUSD", "M15", 50, 5)