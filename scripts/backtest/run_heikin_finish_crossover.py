#!/usr/bin/env python3
"""
Run Heikin Ashi on all FX D1 + Finish MA Crossover Pass 2 validation
"""

import sys
import json
import numpy as np
from itertools import product
from pathlib import Path
from collections import defaultdict

sys.path.insert(0, r"c:\Users\motwa\Downloads\Trishul")

from dash.quant_dash.backtester.vectorized_engine import (
    VectorizedBacktester, BacktestConfig, DataSpec, load_data,
    MACrossoverStrategy, HeikinAshiStrategy
)
from dash.quant_dash.core.monte_carlo import MonteCarloEngine, MonteCarloConfig
from dash.quant_dash.core.statistics import StatisticsEngine


SYMBOLS = ['EURUSD', 'GBPUSD', 'USDJPY', 'USDCHF', 'AUDUSD', 'NZDUSD', 'USDCAD', 'GBPJPY']
TIMEFRAME = 'D1'

HEIKIN_PARAMS = {
    'ha_period': [10, 20, 30],
    'atr_period': [14],
    'atr_mult_sl': [1.5, 2.0],
    'atr_mult_tp': [2.0, 2.5, 3.0],
    'risk_pct': [0.5],
}

ROBUSTNESS_HEIKIN = {
    'ha_period': [0.75, 1.0, 1.25],
    'atr_mult_sl': [0.75, 1.0, 1.25],
    'atr_mult_tp': [0.75, 1.0, 1.25],
    'risk_pct': [0.75, 1.0, 1.25],
}

ROBUSTNESS_MA = {
    'fast_period': [0.75, 1.0, 1.25],
    'slow_period': [0.75, 1.0, 1.25],
    'sl_pips': [0.75, 1.0, 1.25],
    'tp_pips': [0.75, 1.0, 1.25],
    'risk_pct': [0.75, 1.0, 1.25],
}

STRATEGY_CLASSES = {
    'MA_Crossover': MACrossoverStrategy,
    'Heikin_Ashi': HeikinAshiStrategy,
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
    if not metrics or 'profit_factor' not in metrics:
        return False
    return metrics['profit_factor'] > 1.0 and metrics['total_pnl'] > 0


def run_monte_carlo(trades):
    if not trades or len(trades) == 0:
        return {'p95_dd': 100, 'median_dd': 100, 'profit_prob': 0, 'ruin_prob': 100, 'blowup_prob': 100, 'passed': False}
    config = MonteCarloConfig(n_simulations=2000, method='block_bootstrap', block_size=5, starting_balance=100000, ruin_threshold=0.05, blowup_threshold=0.10)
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


def test_robustness(symbol, timeframe, strategy_class, base_params, strategy_name):
    spec = DataSpec(symbol=symbol, timeframe=timeframe, source='parquet')
    data = load_data(spec)
    data.attrs['timeframe'] = timeframe
    data.index.name = symbol
    bt_config = BacktestConfig(initial_balance=100_000)
    core_params = ROBUSTNESS_HEIKIN if strategy_name == 'Heikin_Ashi' else ROBUSTNESS_MA
    variations = {}
    for k in core_params:
        if k in base_params and isinstance(base_params[k], (int, float)):
            variations[k] = [base_params[k] * m for m in core_params[k]]
        else:
            variations[k] = [base_params[k]]
    fixed_params = {k: v for k, v in base_params.items() if k not in variations}
    keys = list(variations.keys())
    values = list(variations.values())
    combos = list(product(*values))
    profitable = 0
    total = 0
    for combo in combos:
        params = dict(zip(keys, combo))
        params.update(fixed_params)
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
    return {'passed': rate >= 90, 'rate': rate, 'profitable': profitable, 'total': total, 'varied_params': keys}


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
    if not m or 'profit_factor' not in m:
        return {'passed': False}
    passed = m['profit_factor'] > 1.0 and m['total_pnl'] > 0
    return {'passed': passed, 'profit_factor': m.get('profit_factor', 0), 'total_pnl': m.get('total_pnl', 0), 'total_trades': m.get('total_trades', 0), 'max_drawdown_pct': m.get('max_drawdown_pct', 0), 'win_rate': m.get('win_rate', 0)}


def gate_6_statistical_significance(trades, metrics):
    from dash.quant_dash.core.trade_schema import TradeList
    if not trades or len(trades) == 0:
        return {'passed': False, 'p_value': 1.0, 't_stat': 0, 'sharpe': 0, 'n_trades': 0}
    if not isinstance(trades, TradeList):
        tl = TradeList()
        for t in trades:
            tl.add(t)
        trades = tl
    engine = StatisticsEngine()
    result = engine.analyze(trades, starting_balance=100000)
    return {'passed': result.significant_at_05, 'p_value': result.p_value, 't_stat': result.t_statistic, 'sharpe': result.sharpe_annualized, 'n_trades': result.n_trades}


def gate_9_prop_firm_sim(trades, metrics, symbol):
    from dash.quant_dash.core.trade_schema import TradeList
    if not trades or len(trades) == 0:
        return {'passed': False, 'pass_rate': 0, 'ev_per_ticket': -100}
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
    return {'passed': ev > 0 and pass_rate > 0.1, 'pass_rate': pass_rate, 'avg_payout': avg_payout, 'ev_per_ticket': ev, 'cost_per_attempt': cost_per_attempt}


def run_strategy(strategy_name, param_grid, strategy_class):
    print(f"\n{'='*80}")
    print(f"{strategy_name} SWEEP - ALL FX SYMBOLS (D1)")
    print(f"{'='*80}")

    all_results = {'pass1': [], 'pass2': []}
    keys = list(param_grid.keys())
    values = list(param_grid.values())
    combos = list(product(*values))
    print(f"{strategy_name}: {len(combos)} combinations x {len(SYMBOLS)} symbols = {len(combos) * len(SYMBOLS)} tests")

    for symbol in SYMBOLS:
        print(f"\n  === {symbol} ===")
        for combo in combos:
            params = dict(zip(keys, combo))
            try:
                trades, metrics, equity = run_backtest(symbol, TIMEFRAME, strategy_class, params)
                gate1 = gate_1_check(metrics)
                if gate1:
                    mc = run_monte_carlo(trades)
                    result = {'strategy': strategy_name, 'symbol': symbol, 'timeframe': TIMEFRAME, 'params': params,
                        'metrics': {'total_trades': metrics.get('total_trades', 0), 'profit_factor': metrics.get('profit_factor', 0), 'total_pnl': metrics.get('total_pnl', 0), 'max_drawdown_pct': metrics.get('max_drawdown_pct', 0), 'win_rate': metrics.get('win_rate', 0), 'sharpe_ratio': metrics.get('sharpe_ratio', 0)},
                        'gate1': True, 'gate7': mc}
                    all_results['pass1'].append(result)
                    print(f"    ✅ PASS: PF={metrics['profit_factor']:.2f}, PnL=${metrics['total_pnl']:,.0f}, DD={metrics['max_drawdown_pct']:.1f}%, Trades={metrics['total_trades']}, MC_p95={mc['p95_dd']:.1f}% {'✅' if mc['passed'] else '❌'}")
            except Exception as e:
                print(f"    ERROR {params}: {e}")

    pass1_file = Path(f"c:\\Users\\motwa\\Downloads\\Trishul\\data\\backtests\\{strategy_name.lower()}_all_fx_pass1.json")
    pass1_file.parent.mkdir(parents=True, exist_ok=True)
    with open(pass1_file, 'w') as f:
        json.dump(all_results['pass1'], f, indent=2, default=str)
    print(f"\n{'='*80}")
    print(f"PASS 1 COMPLETE: {len(all_results['pass1'])} Gate 1 passers")
    print(f"{'='*80}")

    if all_results['pass1']:
        grouped = defaultdict(list)
        for r in all_results['pass1']:
            key = (r['strategy'], r['symbol'])
            grouped[key].append(r)
        top_configs = []
        for key, results in grouped.items():
            results.sort(key=lambda x: x['metrics']['profit_factor'], reverse=True)
            top_configs.extend(results[:3])
        print(f"\n>>> PASS 2: Full Gates on {len(top_configs)} top configs")
        print("-" * 80)

        for result in top_configs:
            strategy_name = result['strategy']
            symbol = result['symbol']
            params = result['params']
            strategy_class = STRATEGY_CLASSES[strategy_name]
            print(f"\n  Testing: {strategy_name} {symbol} {TIMEFRAME}")
            print(f"    Base params: {params}")
            rob = test_robustness(symbol, TIMEFRAME, strategy_class, params, strategy_name)
            print(f"    Robustness: {rob['rate']:.1f}% ({rob['profitable']}/{rob['total']}) {'✅' if rob['passed'] else '❌'} (varied: {rob['varied_params']})")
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

    pass2_file = Path(f"c:\\Users\\motwa\\Downloads\\Trishul\\data\\backtests\\{strategy_name.lower()}_all_fx_pass2.json")
    with open(pass2_file, 'w') as f:
        json.dump(all_results['pass2'], f, indent=2, default=str)
    print(f"\n{'='*80}")
    print(f"PASS 2 COMPLETE: {len(all_results['pass2'])} configs tested")
    print(f"Results saved to {pass2_file}")
    print(f"{'='*80}")
    print("\nFINAL SUMMARY:")
    for r in all_results['pass2']:
        gates = ['gate1', 'gate2', 'gate3', 'gate6', 'gate7', 'gate9']
        g_str = ' '.join([f"{g[4:]}={'✅' if r.get(f'{g}_passed', False) else '❌'}" for g in gates])
        print(f"  {r['strategy']} {r['symbol']} {TIMEFRAME}: {g_str} | PF={r['metrics']['profit_factor']:.2f} PnL=${r['metrics']['total_pnl']:,.0f} Trades={r['metrics']['total_trades']} MC={r['gate7']['p95_dd']:.1f}%")
    best = sorted(all_results['pass2'], key=lambda x: sum(1 for g in ['gate2_passed','gate3_passed','gate6_passed','gate7_passed','gate9_passed'] if x.get(g, False)), reverse=True)
    print("\n>>> TOP CONFIGS:")
    for r in best[:5]:
        passed = sum(1 for g in ['gate2_passed','gate3_passed','gate6_passed','gate7_passed','gate9_passed'] if r.get(g, False))
        print(f"  {r['symbol']} D1: {passed}/5 extra gates | PF={r['metrics']['profit_factor']:.2f} PnL=${r['metrics']['total_pnl']:,.0f} MC={r['gate7']['p95_dd']:.1f}%")
    return all_results


def finish_ma_crossover_pass2():
    """Load MA_Crossover pass1 and run pass2 on top configs"""
    print(f"\n{'='*80}")
    print("FINISHING MA_Crossover PASS 2")
    print(f"{'='*80}")

    pass1_file = Path("c:\\Users\\motwa\\Downloads\\Trishul\\data\\backtests\\ma_crossover_all_fx_pass1.json")
    with open(pass1_file, 'r') as f:
        pass1_results = json.load(f)

    print(f"Loaded {len(pass1_results)} Gate 1 passers")

    grouped = defaultdict(list)
    for r in pass1_results:
        key = (r['strategy'], r['symbol'])
        grouped[key].append(r)
    top_configs = []
    for key, results in grouped.items():
        results.sort(key=lambda x: x['metrics']['profit_factor'], reverse=True)
        top_configs.extend(results[:3])

    print(f"Running Pass 2 on {len(top_configs)} top configs")
    print("-" * 80)

    all_pass2 = []
    for result in top_configs:
        strategy_name = result['strategy']
        symbol = result['symbol']
        params = result['params']
        strategy_class = STRATEGY_CLASSES[strategy_name]
        print(f"\n  Testing: {strategy_name} {symbol} {TIMEFRAME}")
        print(f"    Base params: {params}")
        rob = test_robustness(symbol, TIMEFRAME, strategy_class, params, strategy_name)
        print(f"    Robustness: {rob['rate']:.1f}% ({rob['profitable']}/{rob['total']}) {'✅' if rob['passed'] else '❌'} (varied: {rob['varied_params']})")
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
        all_pass2.append(result)

    pass2_file = Path(f"c:\\Users\\motwa\\Downloads\\Trishul\\data\\backtests\\ma_crossover_all_fx_pass2.json")
    with open(pass2_file, 'w') as f:
        json.dump(all_pass2, f, indent=2, default=str)
    print(f"\n{'='*80}")
    print(f"MA_Crossover PASS 2 COMPLETE: {len(all_pass2)} configs tested")
    print(f"Results saved to {pass2_file}")
    print(f"{'='*80}")
    return all_pass2


def main():
    # Run Heikin Ashi
    heikin_results = run_strategy('Heikin_Ashi', HEIKIN_PARAMS, HeikinAshiStrategy)

    # Finish MA Crossover Pass 2
    ma_pass2 = finish_ma_crossover_pass2()

    # Combined summary
    print("\n" + "="*80)
    print("COMBINED TOP CONFIGS ACROSS BOTH STRATEGIES")
    print("="*80)
    all_pass2 = []
    all_pass2.extend(heikin_results['pass2'])
    all_pass2.extend(ma_pass2)
    best = sorted(all_pass2, key=lambda x: sum(1 for g in ['gate2_passed','gate3_passed','gate6_passed','gate7_passed','gate9_passed'] if x.get(g, False)), reverse=True)
    for r in best[:15]:
        passed = sum(1 for g in ['gate2_passed','gate3_passed','gate6_passed','gate7_passed','gate9_passed'] if r.get(g, False))
        print(f"  {r['strategy']} {r['symbol']} D1: {passed}/5 extra gates | PF={r['metrics']['profit_factor']:.2f} PnL=${r['metrics']['total_pnl']:,.0f} MC={r['gate7']['p95_dd']:.1f}%")


if __name__ == "__main__":
    main()