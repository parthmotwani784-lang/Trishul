"""
Quant Dash Optimizer — Trishul

Portfolio construction and router simulation.

Modules:
- portfolio_builder: Groups strategies by DD correlation < 0.5, optimizes allocation
- router_sim: Simulates Meta EA router logic (trade routing, firm rules, kill switches)

Usage:
    from dash.quant_dash.optimizer import PortfolioBuilder, RouterSimulator

    portfolios = PortfolioBuilder().build(strategies, total_capital=1_000_000)
    result = RouterSimulator(config).run(strategy_trades)
"""

from dash.quant_dash.optimizer.portfolio_builder import (
    PortfolioBuilder,
    Portfolio,
    PortfolioStrategy,
    build_portfolio,
    build_portfolios,
)
from dash.quant_dash.optimizer.router_sim import (
    RouterSimulator,
    RouterConfig,
    RouterAccount,
    AccountStatus,
    RouterSimulationResult,
    simulate_router,
)

__all__ = [
    # Portfolio builder
    'PortfolioBuilder',
    'Portfolio',
    'PortfolioStrategy',
    'build_portfolio',
    'build_portfolios',

    # Router simulator
    'RouterSimulator',
    'RouterConfig',
    'RouterAccount',
    'AccountStatus',
    'RouterSimulationResult',
    'simulate_router',
]

__version__ = '1.0.0'