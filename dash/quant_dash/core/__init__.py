"""
Quant Dash Core — Trishul

Core analytical engines for strategy validation and portfolio construction.

Modules:
- trade_schema: Unified TradeList class (NT8/MT5/TV normalization)
- correlation: 5 correlation types (returns, DD, tail, regime, rolling)
- monte_carlo: Shuffle/bootstrap simulation for risk distributions
- statistics: Statistical significance (Gate #6: p < 0.05)

Usage:
    from dash.quant_dash.core import TradeList, CorrelationEngine, MonteCarlo, StatisticsEngine

    trades = TradeList.from_nt8_csv('backtest.csv')
    stats = StatisticsEngine().analyze(trades)
    print(stats.summary())
"""

from dash.quant_dash.core.trade_schema import Trade, TradeList
from dash.quant_dash.core.correlation import (
    CorrelationEngine,
    CorrelationResult,
    compute_correlation_matrix,
    compute_returns_correlation_matrix,
)
from dash.quant_dash.core.monte_carlo import (
    RegimeAwareMonteCarlo,
    MonteCarloEngine,
    MonteCarloEngineResult,
    MonteCarloConfig,
    MonteCarloResult,
    run_monte_carlo,
    run_prop_simulation,
)
from dash.quant_dash.core.statistics import (
    StatisticsEngine,
    StatisticalResult,
    analyze_strategy,
    check_statistical_gates,
)


# Alias for backward compatibility - MonteCarloEngine provides the old API
MonteCarlo = MonteCarloEngine

__all__ = [
    # Trade schema
    'Trade',
    'TradeList',

    # Correlation
    'CorrelationEngine',
    'CorrelationResult',
    'compute_correlation_matrix',
    'compute_returns_correlation_matrix',

    # Monte Carlo
    'MonteCarlo',
    'MonteCarloEngine',
    'MonteCarloEngineResult',
    'MonteCarloConfig',
    'MonteCarloResult',
    'RegimeAwareMonteCarlo',
    'run_monte_carlo',
    'run_prop_simulation',

    # Statistics
    'StatisticsEngine',
    'StatisticalResult',
    'analyze_strategy',
    'check_statistical_gates',
]

__version__ = '1.0.0'