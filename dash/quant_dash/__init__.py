"""
Quant Dash — Trishul's Analytical Brain

The core analytical engine for the Trishul trading factory.
Combines correlation analysis, Monte Carlo simulation, statistical validation,
portfolio optimization, and router simulation.

Architecture:
    dash.quant_dash.core
        ├── trade_schema      # Unified TradeList (NT8/MT5/TV → standard format)
        ├── correlation       # 5 correlation types (returns, DD, tail, regime, rolling)
        ├── monte_carlo       # Shuffle/bootstrap for risk distributions
        └── statistics        # Gate #6: p-value < 0.05 (Sharpe × √(N/252) → t-stat)

    dash.quant_dash.optimizer
        ├── portfolio_builder # DD correlation < 0.5 grouping, capital allocation
        └── router_sim        # Meta EA router simulation (firm rules, kill switches)

    dash.quant_dash.simulator
        └── prop_simulator    # Prop firm challenge rule engine

Usage:
    # Quick strategy validation
    from dash.quant_dash import TradeList, analyze_strategy, check_statistical_gates

    trades = TradeList.from_nt8_csv('backtest.csv')
    result = analyze_strategy(trades)
    print(result.summary())

    gates = check_statistical_gates(trades)
    print("Gate 6 (Significance):", "PASS" if gates['gate_6_significance'] else "FAIL")

    # Full pipeline
    from dash.quant_dash import run_full_pipeline

    results = run_full_pipeline({
        'strategy_a': trades_a,
        'strategy_b': trades_b,
    })
"""

from dash.quant_dash.core import (
    Trade,
    TradeList,
    CorrelationEngine,
    CorrelationResult,
    MonteCarlo,
    MonteCarloResult,
    StatisticsEngine,
    StatisticalResult,
    analyze_strategy,
    check_statistical_gates,
    compute_correlation_matrix,
    run_monte_carlo,
)
from dash.quant_dash.optimizer import (
    PortfolioBuilder,
    Portfolio,
    PortfolioStrategy,
    RouterSimulator,
    RouterConfig,
    RouterAccount,
    AccountStatus,
    RouterSimulationResult,
    build_portfolio,
    build_portfolios,
    simulate_router,
)

__all__ = [
    # Core
    'Trade',
    'TradeList',
    'CorrelationEngine',
    'CorrelationResult',
    'MonteCarlo',
    'MonteCarloResult',
    'StatisticsEngine',
    'StatisticalResult',
    'analyze_strategy',
    'check_statistical_gates',
    'compute_correlation_matrix',
    'run_monte_carlo',

    # Optimizer
    'PortfolioBuilder',
    'Portfolio',
    'PortfolioStrategy',
    'RouterSimulator',
    'RouterConfig',
    'RouterAccount',
    'AccountStatus',
    'RouterSimulationResult',
    'build_portfolio',
    'build_portfolios',
    'simulate_router',
]

__version__ = '1.0.0'