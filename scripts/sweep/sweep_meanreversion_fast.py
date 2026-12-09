#!/usr/bin/env python3
"""
Fast Mean Reversion parameter sweep for FX symbols on D1.
Focused grid for RSI2 Mean Reversion (Connors style).
"""

import sys
import json
from itertools import product
from pathlib import Path

sys.path.insert(0, r"c:\Users\motwa\Downloads\Trishul")

from dash.quant_dash.backtester.vectorized_engine import (
    VectorizedBacktester, BacktestConfig, DataSpec, load_data,
    MeanReversionStrategy, Rsi2MeanReversionStrategy
)
from dash.quant_dash.core.monte_carlo import MonteCarloEngine, MonteCarloConfig


# Symbols to test (4 major FX on D1)
SYMBOLS = ['EURUSD', 'GBPUSD', 'USDJPY', 'USDCHF']
TIMEFRAME = 'D1'

# Pass 1: Focused grid for RSI2 (fewer params = faster)
PASS1_PARAMS = {
    'RSI2_MeanReversion': {
        'rsi_period': [2, 3],           # 2 values
        'rsi_ob': [90, 95],             # 2 values
        'rsi_os': [5, 10],              # 2 values
        'atr_period': [10, 14],         # 2 values
        'atr_mult_sl': [1.5, 2.0],      # 2 values
        'atr_mult_tp': [2.0, 3.0],      # 2 values
        'risk_pct': [0.2, 0.3],         # 2 values
    },
    'MeanReversion': {
        'bb_period': [14, 20],          # 2 values
        'bb_deviation': [2.0, 2.5],     # 2 values
        'rsi_period': [14],             # 1 value
        'rsi_ob': [70],                 # 1 value
        'rsi_os': [30],                 # 1 value
        'atr_period': [14],             # 1 value
        'atr_mult_sl': [2.0],           # 1 value
        'atr_mult_tp': [1.5],           # 1 value
        'risk_pct': [0.3],              # 1 value
    },
}

# Pass 2: Test ±25% variations of best params
ROBUSTNESS_MULTIPLIERS = [0.75, 1.0, 1.25]


def run_backtest(symbol, timeframe, strategy_class, params):
    """Run single backtest and return metrics + trades."""
    spec = DataSpec(symbol=symbol, timeframe=timeframe, source='parquet')
    data = load_data(spec)
    data.attrs['timeframe'] = timeframe
    data.index.name = symbol

    strategy = strategy_class(**params)
    bt_config = BacktestConfig(initial_balance=100_000)
    bt = VectorizedBacktester(bt_config)
    result = bt.run(strategy, data)
    return result.trades, result.metrics


def gate_1_check(metrics):
    """Gate 1: In-sample profitable."""
    return metrics['profit_factor'] > 1.0 and metrics['total_pnl'] > 0


def run_monte_carlo(trades):
    """Gate 7: Monte Carlo - p95 DD < 5%."""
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


def test_robustness(symbol, timeframe, strategy_class, base_params):
    """Test ±25% parameter variations."""
    spec = DataSpec(symbol=symbol, timeframe=timeframe, source='parquet')
    data = load_data(spec)
    data.attrs['timeframe'] = timeframe
    data.index.name = symbol
    bt_config = BacktestConfig(initial_balance=100_000)

    param_names = list(base_params.keys())
    variations = {}
    for k, v in base_params.items():
        if isinstance(v, (int, float)):
            variations[k] = [v * m for m in ROBUSTNESS_MULTIPLIERS]
        else:
            variations[k] = [v]

    from itertools import product
    keys = list(variations.keys())
    values = list(variations.values())
    combos = list(product(*values))

    profitable = 0
    total = 0
    for combo in combos:
        params = dict(zip(keys, combo))
        try:
            strategy = strategy_class(**params)
            bt = VectorizedBacktester(bt_config)
            result = bt.run(strategy, data)
            m = result.metrics
            if m.get('profit_factor', 0) > 1.0 and m.get('total_pnl', -999) > 0:
                profitable += 1
        except:
            pass
        total += 1

    rate = profitable / total * 100 if total > 0 else 0
    return {'passed': rate >= 90, 'rate': rate, 'profitable': profitable, 'total': total}


def main():
    print("=" * 80)
    print("MEAN REVERSION FAST SWEEP (FX, D1) - RSI2 Focus")
    print("=" * 80)

    all_results = {'pass1': [], 'pass2': []}

    # ─── PASS 1: Focused grid search ───
    print("\n>>> PASS 1: Focused Grid Search")
    print("-" * 80)

    for strategy_name, param_grid in PASS1_PARAMS.items():
        strategy_class = MeanReversionStrategy if strategy_name == 'MeanReversion' else Rsi2MeanReversionStrategy

        keys = list(param_grid.keys())
        values = list(param_grid.values())
        combos = list(product(*values))

        print(f"\n{strategy_name}: {len(combos)} combinations x {len(SYMBOLS)} symbols = {len(combos) * len(SYMBOLS)} tests")

        for symbol in SYMBOLS:
            print(f"\n  === {symbol} ===")

            for i, combo in enumerate(combos):
                params = dict(zip(keys, combo))

                try:
                    trades, metrics = run_backtest(symbol, TIMEFRAME, strategy_class, params)
                    gate1 = gate_1_check(metrics)

                    if gate1:
                        mc = run_monte_carlo(trades)

                        result = {
                            'strategy': strategy_name,
                            'symbol': symbol,
                            'timeframe': TIMEFRAME,
                            'params': params,
                            'metrics': {
                                'total_trades': metrics['total_trades'],
                                'profit_factor': metrics['profit_factor'],
                                'total_pnl': metrics['total_pnl'],
                                'max_drawdown_pct': metrics['max_drawdown_pct'],
                                'win_rate': metrics.get('win_rate', 0),
                                'sharpe_ratio': metrics.get('sharpe_ratio', 0),
                            },
                            'gate1': True,
                            'gate7': mc
                        }
                        all_results['pass1'].append(result)

                        print(f"    ✅ PASS: PF={metrics['profit_factor']:.2f}, PnL=${metrics['total_pnl']:,.0f}, "
                              f"DD={metrics['max_drawdown_pct']:.1f}%, Trades={metrics['total_trades']}, "
                              f"MC_p95={mc['p95_dd']:.1f}% {'✅' if mc['passed'] else '❌'}")

                except Exception as e:
                    print(f"    ERROR {params}: {e}")

    # Save Pass 1 results
    pass1_file = Path(r"c:\Users\motwa\Downloads\Trishul\data\backtests\meanreversion_fast_pass1.json")
    pass1_file.parent.mkdir(parents=True, exist_ok=True)
    with open(pass1_file, 'w') as f:
        json.dump(all_results['pass1'], f, indent=2, default=str)

    print(f"\n{'='*80}")
    print(f"PASS 1 COMPLETE: {len(all_results['pass1'])} Gate 1 passers saved to {pass1_file}")
    print(f"{'='*80}")

    # ─── PASS 2: Robustness + Monte Carlo on best configs ───
    if all_results['pass1']:
        # Sort by profit factor, take top 3 per symbol per strategy
        from collections import defaultdict
        grouped = defaultdict(list)
        for r in all_results['pass1']:
            key = (r['strategy'], r['symbol'])
            grouped[key].append(r)

        top_configs = []
        for key, results in grouped.items():
            results.sort(key=lambda x: x['metrics']['profit_factor'], reverse=True)
            top_configs.extend(results[:3])

        print(f"\n>>> PASS 2: Robustness Test on {len(top_configs)} top configs")
        print("-" * 80)

        for result in top_configs:
            strategy_name = result['strategy']
            symbol = result['symbol']
            params = result['params']
            strategy_class = MeanReversionStrategy if strategy_name == 'MeanReversion' else Rsi2MeanReversionStrategy

            print(f"\n  Testing: {strategy_name} {symbol} D1")
            print(f"    Base params: {params}")

            rob = test_robustness(symbol, TIMEFRAME, strategy_class, params)
            print(f"    Robustness: {rob['rate']:.1f}% ({rob['profitable']}/{rob['total']}) {'✅' if rob['passed'] else '❌'}")

            # Re-run full backtest for Monte Carlo
            trades, metrics = run_backtest(symbol, TIMEFRAME, strategy_class, params)
            mc = run_monte_carlo(trades)
            print(f"    MC p95 DD: {mc['p95_dd']:.1f}% {'✅' if mc['passed'] else '❌'}")

            result['gate3'] = rob
            result['gate7'] = mc
            result['gate3_passed'] = rob['passed']
            result['gate7_passed'] = mc['passed']
            all_results['pass2'].append(result)

    # Save Pass 2 results
    pass2_file = Path(r"c:\Users\motwa\Downloads\Trishul\data\backtests\meanreversion_fast_pass2.json")
    with open(pass2_file, 'w') as f:
        json.dump(all_results['pass2'], f, indent=2, default=str)

    print(f"\n{'='*80}")
    print(f"PASS 2 COMPLETE: {len(all_results['pass2'])} configs tested")
    print(f"Results saved to {pass2_file}")
    print(f"{'='*80}")

    # Summary
    print("\nSUMMARY - Configs passing Gate 1 + Gate 3 (robustness >= 90%) + Gate 7 (MC p95 < 5%):")
    for r in all_results['pass2']:
        g3 = '✅' if r['gate3_passed'] else '❌'
        g7 = '✅' if r['gate7_passed'] else '❌'
        print(f"  {r['strategy']} {r['symbol']} D1: Gate3={g3} Gate7={g7} PF={r['metrics']['profit_factor']:.2f} PnL=${r['metrics']['total_pnl']:,.0f}")


if __name__ == "__main__":
    main()