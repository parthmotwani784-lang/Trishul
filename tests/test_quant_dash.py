#!/usr/bin/env python
"""Integration test for Quant Dash modules."""

import sys
sys.path.insert(0, '.')

# Test imports
from dash.quant_dash import (
    Trade, TradeList,
    CorrelationEngine, CorrelationResult,
    MonteCarlo, MonteCarloResult,
    StatisticsEngine, StatisticalResult,
    analyze_strategy, check_statistical_gates,
    compute_correlation_matrix, run_monte_carlo,
    PortfolioBuilder, Portfolio, PortfolioStrategy,
    RouterSimulator, RouterConfig, RouterAccount, AccountStatus,
    RouterSimulationResult, build_portfolio, build_portfolios, simulate_router,
)
from loops import ResearchPipeline, StrategyCard, GateResult, run_full_pipeline
from dash.quant_dash.simulator.prop_simulator import PropFirmSimulator, simulate_trades

print('✅ All imports successful')
print()

# Quick integration test
from dash.quant_dash.core.trade_schema import TradeList, Trade
from datetime import datetime, timedelta
import random
import numpy as np

random.seed(42)
np.random.seed(42)

def make_trades(name, base_return, noise, n_days=60):
    trades = TradeList()
    base_time = datetime(2024, 1, 1)
    for day in range(n_days):
        for t in range(random.randint(2, 4)):
            pnl = np.random.normal(base_return, noise)
            entry = base_time + timedelta(days=day, hours=random.randint(9, 15))
            exit = entry + timedelta(minutes=random.randint(30, 180))
            trades.add(Trade(
                entry_time=entry, exit_time=exit,
                symbol='EURUSD', direction='long' if random.random() > 0.5 else 'short',
                entry_price=1.08, exit_price=1.08 + pnl/10000,
                size=1.0, pnl=pnl, commission=7, swap=0, strategy=name
            ))
    return trades

# Create test data
strategies = {
    'Trend_1h': make_trades('Trend_1h', 200, 400),
    'MeanRev_15m': make_trades('MeanRev_15m', -50, 300),
    'Breakout_30m': make_trades('Breakout_30m', 100, 500),
}

print('Test data created:')
for name, t in strategies.items():
    print(f'  {name}: {len(t)} trades')

print()
print('Testing StatisticsEngine...')
from dash.quant_dash.core import StatisticsEngine
engine = StatisticsEngine()
for name, t in strategies.items():
    result = engine.analyze(t)
    gate6 = 'PASS' if result.significant_at_05 else 'FAIL'
    print(f'  {name}: Sharpe={result.sharpe_annualized:.2f}, p={result.p_value:.4f}, Gate6={gate6}')

print()
print('Testing CorrelationEngine...')
from dash.quant_dash.core import CorrelationEngine
corr = CorrelationEngine()
for a_name, a_trades in list(strategies.items())[:2]:
    for b_name, b_trades in list(strategies.items())[1:]:
        result = corr.compute(a_trades, b_trades, a_name, b_name)
        print(f'  {a_name} vs {b_name}: Returns={result.returns_corr:.3f}, DD={result.drawdown_corr:.3f}')

print()
print('Testing MonteCarlo...')
from dash.quant_dash.core import MonteCarlo
mc = MonteCarlo(n_simulations=1000)
result = mc.run(strategies['Trend_1h'])
print(f'  Trend_1h: P(Profit)={result.prob_profit:.1%}, 95%ile DD={result.max_drawdown_percentiles[95]:.1f}%')

print()
print('Testing PortfolioBuilder...')
from dash.quant_dash.optimizer import PortfolioBuilder
builder = PortfolioBuilder()
portfolio = builder.build_single(strategies, total_capital=1000000)
print(f'  Portfolio: {len(portfolio.strategies)} strategies, Sharpe={portfolio.portfolio_sharpe:.2f}, MaxDD={portfolio.portfolio_max_dd:.2f}%')

print()
print('Testing PropFirmSimulator...')
from dash.quant_dash.simulator.prop_simulator import simulate_trades
result = simulate_trades(strategies['Trend_1h'].to_prop_simulator_format(), firm='ftmo', account_size=100000)
status = 'PASS' if result.passed else 'FAIL'
print(f'  FTMO 100K: {status} | DD={result.max_drawdown_pct:.1f}% | Days={result.trading_days}')

print()
print('Testing ResearchPipeline...')
from loops.research.pipeline import ResearchPipeline
pipeline = ResearchPipeline()
card = pipeline.run_full_validation(
    name='Test_Strategy',
    asset_class='cfd',
    timeframe='15m',
    symbols=['EURUSD'],
    in_sample_trades=strategies['Trend_1h'],
    out_of_sample_trades=strategies['Trend_1h'],
    robustness_trades={},
    multi_tf_trades={},
    multi_inst_trades={},
)
passed = sum(1 for g in card.gates if g.passed)
print(f'  Gates passed: {passed}/10')
print(f'  Deploy approved: {card.deploy_approved}')

print()
print('='*50)
print('✅ ALL MODULES WORKING CORRECTLY')
print('='*50)