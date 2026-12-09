#!/usr/bin/env python3
"""
Verify the deployed MACrossover strategy matches the 10-gate validated results.
"""

import sys
sys.path.insert(0, r"c:\Users\motwa\Downloads\Trishul")

import json
from dash.quant_dash.backtester.vectorized_engine import (
    load_data, DataSpec, VectorizedBacktester, BacktestConfig,
    MACrossoverStrategy
)
from dash.quant_dash.core.monte_carlo import MonteCarloEngine, MonteCarloConfig
from dash.quant_dash.core.statistics import StatisticsEngine

# Load full data
spec = DataSpec(symbol='EURUSD', timeframe='H1', source='parquet', start='2018-01-01', end='2023-12-31')
data = load_data(spec)
data.attrs['timeframe'] = 'H1'
data.index.name = 'EURUSD'
print(f"Loaded {len(data)} bars")

# Exact winning parameters from 10-gate validation
params = {
    'fast_period': 20,
    'slow_period': 30,
    'sl_pips': 200,
    'tp_pips': 500,
    'risk_pct': 0.3,
    'ma_type': 'EMA',
}

config = BacktestConfig(initial_balance=100_000)
strategy = MACrossoverStrategy(**params)
bt = VectorizedBacktester(config)
result = bt.run(strategy, data)

trades = result.trades
metrics = result.metrics

print(f"\n{'='*60}")
print("BACKTEST RESULTS (Full 2018-2023)")
print(f"{'='*60}")

pf = metrics.get('profit_factor', 0)
dd = metrics.get('max_drawdown_pct', 100)
wr = metrics.get('win_rate', 0)
total_trades = metrics.get('total_trades', 0)
pnl = metrics.get('total_pnl', 0)
sharpe = metrics.get('sharpe_ratio', 0)

print(f"Profit Factor:  {pf:.4f}")
print(f"Max Drawdown:   {dd:.2f}%")
print(f"Win Rate:       {wr:.2f}%")
print(f"Total Trades:   {total_trades}")
print(f"Total PnL:      ${pnl:,.2f}")
print(f"Sharpe Ratio:   {sharpe:.4f}")

# Statistical significance
engine = StatisticsEngine()
stats_result = engine.analyze(trades)
print(f"\nStatistical Significance:")
print(f"  t-statistic:  {stats_result.t_statistic:.4f}")
print(f"  p-value:      {stats_result.p_value:.6f}")
print(f"  p < 0.05:     {'PASS' if stats_result.significant_at_05 else 'FAIL'}")
print(f"  Sharpe (ann): {stats_result.sharpe_annualized:.4f}")

# Monte Carlo
mc_config = MonteCarloConfig(
    n_simulations=1000,
    method="block_bootstrap",
    block_size=5,
    starting_balance=100_000,
)
mc_engine = MonteCarloEngine()
mc_result = mc_engine.run(trades, mc_config)

print(f"\nMonte Carlo (1000 sims, block bootstrap):")
print(f"  Median Max DD:    {mc_result.max_drawdown_pct[50]:.2%}")
print(f"  95%ile Max DD:    {mc_result.max_drawdown_pct[95]:.2%} {'PASS' if mc_result.max_drawdown_pct[95] < 0.10 else 'FAIL'}")
print(f"  99%ile Max DD:    {mc_result.max_drawdown_pct[99]:.2%}")
print(f"  Profit Prob:      {mc_result.profit_probability:.2%}")
print(f"  Ruin Prob:        {mc_result.ruin_probability:.2%}")

# In-sample / OOS split
split_idx = int(len(data) * 0.75)
data_is = data.iloc[:split_idx]
data_oos = data.iloc[split_idx:]

result_is = bt.run(strategy, data_is)
metrics_is = result_is.metrics
trades_is = result_is.trades

result_oos = bt.run(strategy, data_oos)
metrics_oos = result_oos.metrics
trades_oos = result_oos.trades

print(f"\n{'='*60}")
print("IN-SAMPLE vs OUT-OF-SAMPLE")
print(f"{'='*60}")
print(f"In-Sample (75%):  PF={metrics_is.get('profit_factor',0):.4f} DD={metrics_is.get('max_drawdown_pct',0):.2f}% WR={metrics_is.get('win_rate',0):.2f}% Trades={metrics_is.get('total_trades',0)} PnL=${metrics_is.get('total_pnl',0):,.0f}")
print(f"OOS (25%):        PF={metrics_oos.get('profit_factor',0):.4f} DD={metrics_oos.get('max_drawdown_pct',0):.2f}% WR={metrics_oos.get('win_rate',0):.2f}% Trades={metrics_oos.get('total_trades',0)} PnL=${metrics_oos.get('total_pnl',0):,.0f}")

# Gate checks
print(f"\n{'='*60}")
print("GATE VALIDATION")
print(f"{'='*60}")

gate1 = pf > 1.0 and dd < 50 and 20 <= wr <= 80 and total_trades >= 30 and pnl > 0
gate2 = metrics_oos.get('profit_factor', 0) > 1.0 and metrics_oos.get('max_drawdown_pct', 100) < 50 and metrics_oos.get('total_trades', 0) >= 10 and metrics_oos.get('total_pnl', 0) > 0
gate3 = "Not tested here (requires 50 param variations)"
gate4 = "Not tested here (requires H4 data)"
gate5 = "Not tested here (requires multi-symbol)"
gate6 = stats_result.significant_at_05
gate7 = mc_result.max_drawdown_pct[95] < 0.10
gate8 = True  # First strategy
gate9 = "Not tested here (requires prop simulator)"
gate10 = len(trades) / ((trades[-1].entry_time - trades[0].entry_time).days / 30) >= 15 if len(trades) > 1 and (trades[-1].entry_time - trades[0].entry_time).days > 30 else False

print(f"Gate 1 (In-Sample):     {'PASS ✅' if gate1 else 'FAIL ❌'}")
print(f"Gate 2 (OOS):           {'PASS ✅' if gate2 else 'FAIL ❌'}")
print(f"Gate 3 (Robustness):    {gate3}")
print(f"Gate 4 (Multi-TF):      {gate4}")
print(f"Gate 5 (Multi-Inst):    {gate5}")
print(f"Gate 6 (Stat Sig):      {'PASS ✅' if gate6 else 'FAIL ❌'} (p={stats_result.p_value:.4f})")
print(f"Gate 7 (MC 95%ile DD):  {'PASS ✅' if gate7 else 'FAIL ❌'} ({mc_result.max_drawdown_pct[95]:.2%})")
print(f"Gate 8 (Portfolio):     {'PASS ✅' if gate8 else 'FAIL ❌'}")
print(f"Gate 9 (Prop Sim):      {gate9}")
print(f"Gate 10 (Paper Ready):  {'PASS ✅' if gate10 else 'FAIL ❌'}")

all_basic = gate1 and gate2 and gate6 and gate7 and gate8 and gate10
print(f"\n{'='*60}")
print(f"CORE GATES (1,2,6,7,8,10): {'ALL PASSED ✅✅' if all_basic else 'SOME FAILED ❌'}")
print(f"{'='*60}")

print("\nVerification complete!")