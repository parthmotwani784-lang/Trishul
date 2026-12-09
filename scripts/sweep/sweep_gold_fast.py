#!/usr/bin/env python3
"""
Fast parameter sweep for XAUUSD (Gold) on D1.
Test MeanReversion, Donchian, Keltner strategies.
"""

import sys
import json
import numpy as np
from itertools import product
from pathlib import Path

sys.path.insert(0, r"c:\Users\motwa\Downloads\Trishul")

from dash.quant_dash.backtester.vectorized_engine import (
    VectorizedBacktester, BacktestConfig, DataSpec, load_data,
    MeanReversionStrategy, DonchianBreakoutStrategy, KeltnerChannelStrategy
)
from dash.quant_dash.core.monte_carlo import MonteCarloEngine, MonteCarloConfig
from dash.quant_dash.core.statistics import StatisticsEngine


SYMBOLS = ['XAUUSD']
TIMEFRAME = 'D1'

PASS1_PARAMS = {
    'MeanReversion': {
        'bb_period': [14, 20],
        'bb_deviation': [2.0, 2.5],
        'rsi_period': [14],
        'rsi_ob': [70],
        'rsi_os': [30],
        'atr_period': [14],
        'atr_mult_sl': [2.0],
        'atr_mult_tp': [1.5],
        'risk_pct': [0.3],
    },
    'Donchian_Breakout': {
        'entry_period': [20, 55],
        'exit_period': [10, 20],
        'atr_period': [14],
        'atr_mult_sl': [2.0],
        'atr_mult_tp': [2.0, 3.0],
        'risk_pct': [0.5, 1.0],
        'use_channel_exit': [False],
        'adx_period': [14],
        'adx_threshold': [20, 25],
    },
    'Keltner_Channel': {
        'kc_period': [20],
        'kc_atr_period': [10],
        'kc_mult': [2.0],
        'atr_period': [14],
        'atr_mult_sl': [1.5, 2.0],
        'atr_mult_tp': [2.0, 2.5],
        'risk_pct': [0.5],
    },
}

ROBUSTNESS_MULTIPLIERS = [0.75, 1.0, 1.25]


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


def test_robustness(symbol, timeframe, strategy_class, base_params):
    spec = DataSpec(symbol=symbol, timeframe=timeframe, source='parquet')
    data = load_data(spec)
    data.attrs['timeframe'] = timeframe
    data.index.name = symbol
    bt_config = BacktestConfig(initial_balance=100_000)

    variations = {}
    for k, v in base_params.items():
        if isinstance(v, (int, float)):
            variations[k] = [v * m for m in ROBUSTNESS_MULTIPLIERS]
        else:
            variations[k] = [v]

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


def gate_2_oos(symbol, timeframe, params, strategy_class):
    spec = DataSpec(symbol=symbol, timeframe=timeframe, source='parquet')
    data = load_data(spec)
    data.attrs['timeframe'] = timeframe
    data.index.name = symbol

    n = len(data)
    split_idx = int(n * 0.75)
    oos_data = data.iloc[split_idx:].copy()

    if len(oos_data) < 50:
        return {'passed': False, 'reason': 'Insufficient OOS data'}

    strategy = strategy_class(**params)
    bt_config = BacktestConfig(initial_balance=100_000)
    bt = VectorizedBacktester(bt_config)
    result = bt.run(strategy, oos_data)
    m = result.metrics

    passed = m['profit_factor'] > 1.0 and m['total_pnl'] > 0
    return {
        'passed': passed,
        'profit_factor': m['profit_factor'],
        'total_pnl': m['total_pnl'],
        'total_trades': m['total_trades'],
        'max_drawdown_pct': m['max_drawdown_pct'],
        'win_rate': m.get('win_rate', 0),
    }


def gate_6_statistical_significance(trades, metrics):
    from dash.quant_dash.core.trade_schema import TradeList

    if not isinstance(trades, TradeList):
        tl = TradeList()
        for t in trades:
            tl.add(t)
        trades = tl

    engine = StatisticsEngine()
    result = engine.analyze(trades, starting_balance=100000)

    return {
        'passed': result.significant_at_05,
        'p_value': result.p_value,
        't_stat': result.t_statistic,
        'sharpe': result.sharpe_annualized,
        'n_trades': result.n_trades
    }


def gate_9_prop_firm_sim(trades, metrics, symbol):
    from dash.quant_dash.core.trade_schema import TradeList

    if not isinstance(trades, TradeList):
        tl = TradeList()
        for t in trades:
            tl.add(t)
        trades = tl

    pnls = np.array([t.pnl for t in trades])
    if len(pnls) < 10:
        return {'passed': False, 'reason': 'Insufficient trade data'}

    initial_balance = 100000
    max_dd_limit = 0.10 * initial_balance
    target = 0.08 * initial_balance

    n_sims = 2000
    n_trades = len(pnls)
    passed_count = 0
    total_payout = 0

    for _ in range(n_sims):
        sampled = np.random.choice(pnls, size=n_trades, replace=True)
        balance = initial_balance
        peak = initial_balance

        for pnl in sampled:
            balance += pnl
            peak = max(peak, balance)
            dd = peak - balance

            if dd > max_dd_limit:
                break
            if balance - initial_balance >= target:
                passed_count += 1
                total_payout += target * 0.8
                break

    pass_rate = passed_count / n_sims
    avg_payout = total_payout / n_sims if n_sims > 0 else 0
    cost_per_attempt = 100
    ev = pass_rate * avg_payout - cost_per_attempt

    return {
        'passed': ev > 0 and pass_rate > 0.1,
        'pass_rate': pass_rate,
        'avg_payout': avg_payout,
        'ev_per_ticket': ev,
        'cost_per_attempt': cost_per_attempt
    }


def main():
    print("=" * 80)
    print("GOLD (XAUUSD) FAST SWEEP (D1)")
    print("=" * 80)

    all_results = {'pass1': [], 'pass2': []}

    strategy_classes = {
        'MeanReversion': MeanReversionStrategy,
        'Donchian_Breakout': DonchianBreakoutStrategy,
        'Keltner_Channel': KeltnerChannelStrategy,
    }

    for strategy_name, param_grid in PASS1_PARAMS.items():
        strategy_class = strategy_classes[strategy_name]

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

    pass1_file = Path(r"c:\Users\motwa\Downloads\Trishul\data\backtests\gold_fast_pass1.json")
    pass1_file.parent.mkdir(parents=True, exist_ok=True)
    with open(pass1_file, 'w') as f:
        json.dump(all_results['pass1'], f, indent=2, default=str)

    print(f"\n{'='*80}")
    print(f"PASS 1 COMPLETE: {len(all_results['pass1'])} Gate 1 passers")
    print(f"{'='*80}")

    if all_results['pass1']:
        from collections import defaultdict
        grouped = defaultdict(list)
        for r in all_results['pass1']:
            key = (r['strategy'], r['symbol'])
            grouped[key].append(r)

        top_configs = []
        for key, results in grouped.items():
            results.sort(key=lambda x: x['metrics']['profit_factor'], reverse=True)
            top_configs.extend(results[:3])

        print(f"\n>>> PASS 2: Robustness + Full Gates on {len(top_configs)} top configs")
        print("-" * 80)

        for result in top_configs:
            strategy_name = result['strategy']
            symbol = result['symbol']
            params = result['params']
            strategy_class = strategy_classes[strategy_name]

            print(f"\n  Testing: {strategy_name} {symbol} {TIMEFRAME}")
            print(f"    Base params: {params}")

            rob = test_robustness(symbol, TIMEFRAME, strategy_class, params)
            print(f"    Robustness: {rob['rate']:.1f}% ({rob['profitable']}/{rob['total']}) {'✅' if rob['passed'] else '❌'}")

            trades, metrics, equity = run_backtest(symbol, TIMEFRAME, strategy_class, params)
            mc = run_monte_carlo(trades)

            g2 = gate_2_oos(symbol, TIMEFRAME, params, strategy_class)
            g6 = gate_6_statistical_significance(trades, metrics)
            g9 = gate_9_prop_firm_sim(trades, metrics, symbol)

            print(f"    MC p95 DD: {mc['p95_dd']:.1f}% {'✅' if mc['passed'] else '❌'}")
            print(f"    Gate 2 (OOS): {'✅' if g2['passed'] else '❌'} - PF={g2.get('profit_factor', 'N/A')}, PnL=${g2.get('total_pnl', 'N/A'):,.0f}")
            print(f"    Gate 6 (Significance): {'✅' if g6['passed'] else '❌'} - p={g6['p_value']:.4f}")
            print(f"    Gate 9 (Prop Firm): {'✅' if g9['passed'] else '❌'} - Pass={g9['pass_rate']:.1%}, EV=${g9['ev_per_ticket']:,.0f}")

            result['gate3'] = rob
            result['gate7'] = mc
            result['gate2'] = g2
            result['gate6'] = g6
            result['gate9'] = g9
            result['gate3_passed'] = rob['passed']
            result['gate7_passed'] = mc['passed']
            result['gate2_passed'] = g2['passed']
            result['gate6_passed'] = g6['passed']
            result['gate9_passed'] = g9['passed']
            all_results['pass2'].append(result)

    pass2_file = Path(r"c:\Users\motwa\Downloads\Trishul\data\backtests\gold_fast_pass2.json")
    with open(pass2_file, 'w') as f:
        json.dump(all_results['pass2'], f, indent=2, default=str)

    print(f"\n{'='*80}")
    print(f"PASS 2 COMPLETE: {len(all_results['pass2'])} configs tested")
    print(f"Results saved to {pass2_file}")
    print(f"{'='*80}")

    print("\nSUMMARY:")
    for r in all_results['pass2']:
        g2 = '✅' if r['gate2_passed'] else '❌'
        g3 = '✅' if r['gate3_passed'] else '❌'
        g6 = '✅' if r['gate6_passed'] else '❌'
        g7 = '✅' if r['gate7_passed'] else '❌'
        g9 = '✅' if r['gate9_passed'] else '❌'
        print(f"  {r['strategy']} {r['symbol']} {TIMEFRAME}: "
              f"G2={g2} G3={g3} G6={g6} G7={g7} G9={g9} "
              f"PF={r['metrics']['profit_factor']:.2f} PnL=${r['metrics']['total_pnl']:,.0f}")


if __name__ == "__main__":
    main()