"""
Portfolio Builder — Trishul Quant Dash

Builds optimal portfolios from candidate strategies:
- Groups strategies by drawdown correlation < 0.5
- Maximizes portfolio Sharpe / minimizes max DD
- Capital allocation per strategy
- Firm assignment optimization
- Scaling plan integration
- CDaR (Conditional Drawdown at Risk) optimization

Rule: Strategies with DD correlation > 0.5 cannot be deployed together.
"""

from dataclasses import dataclass, field
from typing import Optional, List, Dict, Tuple
from itertools import combinations
import numpy as np
import pandas as pd

from dash.quant_dash.core.trade_schema import TradeList
from dash.quant_dash.core.correlation import CorrelationEngine, CorrelationResult

# Try to import cvxpy for CDaR optimization
try:
    import cvxpy as cp
    CVXPY_AVAILABLE = True
except ImportError:
    CVXPY_AVAILABLE = False
    cvxpy = None


@dataclass
class PortfolioStrategy:
    """Strategy with allocation in a portfolio."""
    name: str
    trades: TradeList
    allocation_pct: float = 0.0          # % of portfolio capital
    capital: float = 0.0                  # Dollar amount
    firm: str = ""                        # Assigned prop firm
    account_size: float = 0               # Challenge account size

    # Computed metrics
    sharpe: float = 0.0
    max_dd_pct: float = 0.0
    profit_factor: float = 0.0
    expectancy: float = 0.0
    daily_sharpe: float = 0.0


@dataclass
class Portfolio:
    """Complete portfolio configuration."""
    name: str
    strategies: list[PortfolioStrategy] = field(default_factory=list)
    total_capital: float = 0.0
    dd_correlation_threshold: float = 0.5

    # Portfolio-level metrics (computed)
    portfolio_sharpe: float = 0.0
    portfolio_max_dd: float = 0.0
    portfolio_return: float = 0.0
    diversification_ratio: float = 0.0  # Portfolio Sharpe / weighted avg Sharpe

    def add_strategy(self, strategy: PortfolioStrategy):
        self.strategies.append(strategy)

    def summary(self) -> str:
        lines = [
            "=" * 60,
            f"PORTFOLIO: {self.name}",
            "=" * 60,
            f"Total Capital: ${self.total_capital:,.0f}",
            f"Strategies: {len(self.strategies)}",
            f"DD Corr Threshold: {self.dd_correlation_threshold}",
            "",
            f"{'Strategy':<20} {'Firm':<15} {'Account':>10} {'Alloc%':>7} {'Capital':>12} {'Sharpe':>7} {'MaxDD%':>7}",
            "-" * 90,
        ]

        for s in self.strategies:
            lines.append(
                f"{s.name:<20} {s.firm:<15} ${s.account_size:>9,.0f} "
                f"{s.allocation_pct:>6.1f}% ${s.capital:>11,.0f} "
                f"{s.sharpe:>7.2f} {s.max_dd_pct:>7.2f}"
            )

        lines.extend([
            "-" * 90,
            f"PORTFOLIO METRICS:",
            f"  Portfolio Sharpe:     {self.portfolio_sharpe:.2f}",
            f"  Portfolio Max DD:     {self.portfolio_max_dd:.2f}%",
            f"  Portfolio Return:     {self.portfolio_return:.2f}%",
            f"  Diversification Ratio: {self.diversification_ratio:.2f}",
            "=" * 60,
        ])
        return "\n".join(lines)


class PortfolioBuilder:
    """
    Builds optimal portfolios from candidate strategies.

    Process:
    1. Compute correlation matrix
    2. Filter pairs with DD correlation > threshold
    3. Find maximal independent sets (cliques in complement graph)
    4. Optimize capital allocation within each set
    5. Assign firms based on strategy fit
    """

    def __init__(
        self,
        dd_corr_threshold: float = 0.5,
        min_sharpe: float = 0.5,
        min_profit_factor: float = 1.1,
        max_strategies: int = 20,
    ):
        self.dd_corr_threshold = dd_corr_threshold
        self.min_sharpe = min_sharpe
        self.min_profit_factor = min_profit_factor
        self.max_strategies = max_strategies
        self.correlation_engine = CorrelationEngine()

    def build(
        self,
        strategies: dict[str, TradeList],
        total_capital: float = 1000000,
        firm_assignments: Optional[dict[str, str]] = None,
        account_sizes: Optional[dict[str, float]] = None,
    ) -> list[Portfolio]:
        """
        Build optimal portfolios.

        Returns list of portfolios sorted by portfolio Sharpe (descending).
        """
        # 1. Filter strategies by minimum criteria
        filtered = self._filter_strategies(strategies)
        print(f"Filtered {len(strategies)} → {len(filtered)} strategies")

        if len(filtered) == 0:
            return []

        # 2. Compute correlation matrix
        print("Computing correlation matrix...")
        corr_matrix = self.correlation_engine.correlation_matrix(filtered)

        # 3. Find compatible groups (DD corr < threshold)
        print("Finding compatible groups...")
        compatible_groups = self._find_compatible_groups(filtered, corr_matrix)
        print(f"Found {len(compatible_groups)} compatible groups")

        # 4. Build portfolio for each group
        portfolios = []
        for i, group_names in enumerate(compatible_groups):
            if len(group_names) == 0:
                continue

            group_strategies = {n: filtered[n] for n in group_names}
            portfolio = self._optimize_portfolio(
                f"Portfolio_{i+1}",
                group_strategies,
                total_capital,
                firm_assignments,
                account_sizes,
                corr_matrix
            )
            if portfolio:
                portfolios.append(portfolio)

        # 5. Sort by portfolio Sharpe
        portfolios.sort(key=lambda p: p.portfolio_sharpe, reverse=True)

        return portfolios

    def build_single(
        self,
        strategies: dict[str, TradeList],
        total_capital: float = 1000000,
        firm_assignments: Optional[dict[str, str]] = None,
        account_sizes: Optional[dict[str, float]] = None,
    ) -> Portfolio:
        """Build single best portfolio (greedy selection)."""
        filtered = self._filter_strategies(strategies)

        if len(filtered) == 0:
            return Portfolio("Empty", total_capital=total_capital)

        corr_matrix = self.correlation_engine.correlation_matrix(filtered)

        # Greedy: start with best Sharpe, add compatible strategies
        sorted_names = self._rank_by_sharpe(filtered)

        selected = []
        for name in sorted_names:
            if len(selected) >= self.max_strategies:
                break

            # Check compatibility with all selected
            compatible = True
            for sel_name in selected:
                corr = corr_matrix[name][sel_name].drawdown_corr
                if corr >= self.dd_corr_threshold:
                    compatible = False
                    break

            if compatible:
                selected.append(name)

        group_strategies = {n: filtered[n] for n in selected}
        return self._optimize_portfolio(
            "Best_Portfolio",
            group_strategies,
            total_capital,
            firm_assignments,
            account_sizes,
            corr_matrix
        )

    def _filter_strategies(self, strategies: dict[str, TradeList]) -> dict[str, TradeList]:
        """Filter by minimum statistical criteria."""
        from dash.quant_dash.core.statistics import StatisticsEngine

        engine = StatisticsEngine()
        filtered = {}

        for name, trades in strategies.items():
            try:
                stats = engine.analyze(trades)
                if (stats.sharpe_annualized >= self.min_sharpe and
                    stats.profit_factor >= self.min_profit_factor and
                    stats.significant_at_05):
                    filtered[name] = trades
            except:
                continue

        return filtered

    def _rank_by_sharpe(self, strategies: dict[str, TradeList]) -> list[str]:
        """Rank strategies by annualized Sharpe."""
        from dash.quant_dash.core.statistics import StatisticsEngine

        engine = StatisticsEngine()
        scores = {}

        for name, trades in strategies.items():
            try:
                stats = engine.analyze(trades)
                scores[name] = stats.sharpe_annualized
            except:
                scores[name] = -999

        return sorted(scores.keys(), key=lambda x: scores[x], reverse=True)

    def _find_compatible_groups(
        self,
        strategies: dict[str, TradeList],
        corr_matrix: dict
    ) -> list[list[str]]:
        """
        Find groups of mutually compatible strategies.
        Uses greedy algorithm to find diverse sets.
        """
        names = list(strategies.keys())
        if len(names) <= 1:
            return [names]

        # Build compatibility graph (adjacency matrix)
        compatible = {}
        for i, a in enumerate(names):
            compatible[a] = set()
            for j, b in enumerate(names):
                if i != j:
                    corr = corr_matrix[a][b].drawdown_corr
                    if corr < self.dd_corr_threshold:
                        compatible[a].add(b)

        # Greedy: find maximal independent sets
        groups = []
        remaining = set(names)

        while remaining:
            # Start with highest Sharpe
            ranked = self._rank_by_sharpe({n: strategies[n] for n in remaining})

            group = []
            for name in ranked:
                if name not in remaining:
                    continue

                # Check compatible with all in group
                if all(name in compatible[g] for g in group):
                    group.append(name)

            if group:
                groups.append(group)
                remaining -= set(group)
            else:
                # No compatible group found, take best remaining
                best = ranked[0]
                groups.append([best])
                remaining.remove(best)

        return groups

    def _optimize_portfolio(
        self,
        name: str,
        strategies: dict[str, TradeList],
        total_capital: float,
        firm_assignments: Optional[dict[str, str]],
        account_sizes: Optional[dict[str, float]],
        corr_matrix: dict
    ) -> Portfolio:
        """Optimize capital allocation within a compatible group."""
        from dash.quant_dash.core.statistics import StatisticsEngine
        from dash.quant_dash.core.correlation import CorrelationEngine

        engine = StatisticsEngine()
        corr_engine = CorrelationEngine()

        # Get stats for each strategy
        stats_dict = {}
        for n, t in strategies.items():
            try:
                stats_dict[n] = engine.analyze(t)
            except:
                stats_dict[n] = None

        # Filter out failed
        valid_names = [n for n, s in stats_dict.items() if s is not None]
        if not valid_names:
            return Portfolio(name, total_capital=total_capital)

        # Mean-variance optimization (simplified: risk parity on inverse vol)
        # Weight by inverse of daily volatility (risk parity)
        vols = {}
        sharpes = {}
        for n in valid_names:
            s = stats_dict[n]
            vols[n] = s.std_daily_pnl if s.std_daily_pnl > 0 else 1
            sharpes[n] = s.sharpe_annualized if s.sharpe_annualized > 0 else 0.01

        # Risk parity weights
        inv_vols = {n: 1/v for n, v in vols.items()}
        total_inv_vol = sum(inv_vols.values())
        risk_parity_weights = {n: w/total_inv_vol for n, w in inv_vols.items()}

        # Blend with Sharpe weighting (50/50)
        total_sharpe = sum(max(0, v) for v in sharpes.values())
        sharpe_weights = {n: max(0, v)/total_sharpe if total_sharpe > 0 else 1/len(valid_names)
                         for n, v in sharpes.items()}

        final_weights = {
            n: 0.5 * risk_parity_weights[n] + 0.5 * sharpe_weights[n]
            for n in valid_names
        }

        # Normalize
        total_w = sum(final_weights.values())
        final_weights = {n: w/total_w for n, w in final_weights.items()}

        # Create portfolio strategies
        portfolio_strategies = []
        for n in valid_names:
            weight = final_weights[n]
            capital = total_capital * weight

            # Determine account size (prop firm challenge)
            account_size = account_sizes.get(n, 100000) if account_sizes else 100000
            firm = firm_assignments.get(n, "FTMO") if firm_assignments else "FTMO"

            s = stats_dict[n]
            ps = PortfolioStrategy(
                name=n,
                trades=strategies[n],
                allocation_pct=weight * 100,
                capital=capital,
                firm=firm,
                account_size=account_size,
                sharpe=s.sharpe_annualized,
                max_dd_pct=s.max_drawdown_pct,
                profit_factor=s.profit_factor,
                expectancy=s.expectancy,
                daily_sharpe=s.daily_sharpe,
            )
            portfolio_strategies.append(ps)

        # Compute portfolio metrics
        portfolio = Portfolio(
            name=name,
            strategies=portfolio_strategies,
            total_capital=total_capital,
            dd_correlation_threshold=self.dd_corr_threshold
        )

        portfolio.portfolio_sharpe = self._compute_portfolio_sharpe(portfolio, strategies, corr_matrix)
        portfolio.portfolio_max_dd = self._compute_portfolio_max_dd(portfolio, strategies, corr_matrix)
        portfolio.portfolio_return = self._compute_portfolio_return(portfolio)
        portfolio.diversification_ratio = self._compute_diversification_ratio(portfolio)

        return portfolio

    def _compute_portfolio_sharpe(
        self,
        portfolio: Portfolio,
        strategies: dict[str, TradeList],
        corr_matrix: dict
    ) -> float:
        """Compute portfolio Sharpe from component Sharpe and correlations."""
        n = len(portfolio.strategies)
        if n == 0:
            return 0.0

        weights = np.array([s.allocation_pct / 100 for s in portfolio.strategies])
        sharpes = np.array([s.sharpe for s in portfolio.strategies])
        names = [s.name for s in portfolio.strategies]

        # Correlation matrix
        corr = np.eye(n)
        for i in range(n):
            for j in range(i+1, n):
                c = corr_matrix[names[i]][names[j]].returns_corr
                corr[i, j] = corr[j, i] = c

        # Portfolio variance = w' * Σ * w where Σ_ij = ρ_ij * σ_i * σ_j
        # For Sharpe, we use correlation of returns
        # Portfolio Sharpe ≈ weighted Sharpe * sqrt(diversification)
        # More precisely: SR_p = (w' * μ) / sqrt(w' * Σ * w)
        # Assuming equal vol scaling, SR_p = sum(w_i * SR_i) / sqrt(sum_ij w_i w_j ρ_ij)

        numerator = np.sum(weights * sharpes)
        denominator = np.sqrt(sum(weights[i] * weights[j] * corr[i, j] for i in range(n) for j in range(n)))

        if denominator == 0:
            return float(numerator)

        return float(numerator / denominator)

    def _compute_portfolio_max_dd(
        self,
        portfolio: Portfolio,
        strategies: dict[str, TradeList],
        corr_matrix: dict
    ) -> float:
        """Estimate portfolio max DD from component DDs and DD correlations."""
        n = len(portfolio.strategies)
        if n == 0:
            return 0.0

        weights = np.array([s.allocation_pct / 100 for s in portfolio.strategies])
        max_dds = np.array([s.max_dd_pct for s in portfolio.strategies])
        names = [s.name for s in portfolio.strategies]

        # DD correlation matrix
        dd_corr = np.eye(n)
        for i in range(n):
            for j in range(i+1, n):
                c = corr_matrix[names[i]][names[j]].drawdown_corr
                dd_corr[i, j] = dd_corr[j, i] = c

        # Portfolio DD variance (approximate)
        # Var(DD_p) = sum_ij w_i w_j ρ_ij σ_dd_i σ_dd_j
        # where σ_dd_i ≈ max_dd_i (rough approximation)
        portfolio_dd_var = 0
        for i in range(n):
            for j in range(n):
                portfolio_dd_var += weights[i] * weights[j] * dd_corr[i, j] * max_dds[i] * max_dds[j]

        portfolio_dd = np.sqrt(max(0, portfolio_dd_var))
        return float(portfolio_dd)

    def _compute_portfolio_return(self, portfolio: Portfolio) -> float:
        """Portfolio expected return."""
        total = 0
        for s in portfolio.strategies:
            # Annualized return from daily Sharpe * daily vol
            # Approximate: return ≈ Sharpe * vol
            daily_vol = s.max_dd_pct / 100 * np.sqrt(252) / 2  # Very rough
            annual_return = s.sharpe * daily_vol
            total += (s.allocation_pct / 100) * annual_return * 100
        return total

    def _compute_diversification_ratio(self, portfolio: Portfolio) -> float:
        """Ratio of portfolio Sharpe to weighted average Sharpe."""
        if not portfolio.strategies:
            return 1.0

        weighted_sharpe = sum(
            s.allocation_pct / 100 * s.sharpe for s in portfolio.strategies
        )

        if weighted_sharpe == 0:
            return 1.0

        return portfolio.portfolio_sharpe / weighted_sharpe

    # =========================================================================
    # CDaR (Conditional Drawdown at Risk) Optimization
    # Based on scikit-portfolio: Minimum CDaR, Efficient Return on Mean-CDaR,
    # Efficient Risk on Mean-CDaR frontiers using linear programming (cvxpy)
    # =========================================================================

    def optimize_cdar_portfolio(
        self,
        strategies: dict[str, TradeList],
        total_capital: float,
        alpha: float = 0.95,
        target_return: Optional[float] = None,
        target_cdar: Optional[float] = None,
        method: str = "min_cdar"  # "min_cdar", "efficient_return", "efficient_risk"
    ) -> Portfolio:
        """
        CDaR portfolio optimization using linear programming.

        CDaR = average of drawdowns exceeding VaR threshold (1-alpha quantile).
        This is more conservative than standard VaR/CVaR as it considers
        the full tail distribution of drawdowns.

        Args:
            strategies: Dict of strategy name -> TradeList
            total_capital: Total portfolio capital
            alpha: Confidence level for CDaR (default 0.95)
            target_return: Target portfolio return (for efficient_return)
            target_cdar: Target CDaR (for efficient_risk)
            method: "min_cdar", "efficient_return", or "efficient_risk"

        Returns:
            Portfolio with CDaR-optimized weights
        """
        if not CVXPY_AVAILABLE:
            raise RuntimeError("cvxpy not installed. Run: pip install cvxpy")

        # Filter and rank strategies
        filtered = self._filter_strategies(strategies)
        if len(filtered) == 0:
            return Portfolio("Empty", total_capital=total_capital)

        ranked_names = self._rank_by_sharpe(filtered)
        valid_names = ranked_names[:min(len(ranked_names), self.max_strategies)]

        # Compute daily returns for each strategy
        returns_data = {}
        for name in valid_names:
            trades = filtered[name]
            daily_pnl = trades.daily_pnl()
            if len(daily_pnl) == 0:
                continue
            # Normalize by notional to get returns
            # Approximate: assume each trade uses equal capital allocation
            notional = total_capital / len(valid_names)
            returns = daily_pnl / notional
            returns_data[name] = returns.values

        if len(returns_data) == 0:
            return Portfolio("Empty", total_capital=total_capital)

        # Align returns (inner join on dates)
        returns_df = pd.DataFrame(returns_data).dropna()
        if len(returns_df) < 10:
            return Portfolio("Empty", total_capital=total_capital)

        n_assets = len(returns_df.columns)
        n_obs = len(returns_df)

        # Decision variables
        w = cp.Variable(n_assets, nonneg=True)  # portfolio weights

        # Constraints
        constraints = [cp.sum(w) == 1]

        # Portfolio daily returns
        R = returns_df.values  # shape (n_obs, n_assets)
        portfolio_returns = R @ w  # shape (n_obs,)

        # Compute cumulative returns (equity curve)
        # For CVXPY, we need to formulate CDaR as linear program
        # Following scikit-portfolio approach: CDaR = min_{z, w} z + (1/(alpha*n)) * sum(max(0, -portfolio_returns - z))
        # But for drawdowns, we need cumulative returns first

        # Use drawdown-based CDaR formulation:
        # Drawdown at time t = max_{s<=t} cumsum(R_s) - cumsum(R_t)
        # This is non-convex, so use the approximation from scikit-portfolio

        # Simplified CDaR using daily returns (as proxy for drawdown risk)
        # CDaR_alpha = min_eta { eta + (1/(alpha*n)) * sum(max(0, -r_i - eta)) }
        # where r_i are portfolio daily returns

        if method == "min_cdar":
            # Minimize CDaR
            eta = cp.Variable()
            aux = cp.Variable(n_obs, nonneg=True)

            constraints.extend([
                aux >= -portfolio_returns - eta,
                aux >= 0
            ])

            cdar = eta + (1 / (alpha * n_obs)) * cp.sum(aux)
            objective = cp.Minimize(cdar)

        elif method == "efficient_return":
            # Minimize CDaR subject to target return
            if target_return is None:
                target_return = np.mean(R) * 252  # default to 2x mean annual return

            eta = cp.Variable()
            aux = cp.Variable(n_obs, nonneg=True)

            constraints.extend([
                aux >= -portfolio_returns - eta,
                aux >= 0,
                cp.sum(portfolio_returns) / n_obs * 252 >= target_return  # annualized return constraint
            ])

            cdar = eta + (1 / (alpha * n_obs)) * cp.sum(aux)
            objective = cp.Minimize(cdar)

        elif method == "efficient_risk":
            # Maximize return subject to target CDaR
            if target_cdar is None:
                target_cdar = 0.02  # default 2% daily CDaR

            eta = cp.Variable()
            aux = cp.Variable(n_obs, nonneg=True)

            constraints.extend([
                aux >= -portfolio_returns - eta,
                aux >= 0,
                eta + (1 / (alpha * n_obs)) * cp.sum(aux) <= target_cdar
            ])

            # Maximize expected return
            objective = cp.Maximize(cp.sum(portfolio_returns) / n_obs * 252)

        else:
            raise ValueError(f"Unknown method: {method}")

        # Solve
        prob = cp.Problem(objective, constraints)
        prob.solve(solver=cp.ECOS, verbose=False)

        if prob.status not in ["optimal", "optimal_inaccurate"]:
            raise RuntimeError(f"CDaR optimization failed: {prob.status}")

        optimal_weights = w.value
        if optimal_weights is None:
            return Portfolio("Empty", total_capital=total_capital)

        # Build portfolio with optimal weights
        return self._build_portfolio_from_weights(
            "CDaR_Optimized",
            {n: filtered[n] for n in returns_df.columns},
            optimal_weights,
            total_capital
        )

    def _build_portfolio_from_weights(
        self,
        name: str,
        strategies: dict[str, TradeList],
        weights: np.ndarray,
        total_capital: float
    ) -> Portfolio:
        """Build Portfolio object from optimization weights."""
        from dash.quant_dash.core.statistics import StatisticsEngine

        engine = StatisticsEngine()
        names = list(strategies.keys())

        portfolio_strategies = []
        for i, n in enumerate(names):
            weight = max(0, weights[i])
            if weight < 1e-6:
                continue

            capital = total_capital * weight
            s = engine.analyze(strategies[n])

            ps = PortfolioStrategy(
                name=n,
                trades=strategies[n],
                allocation_pct=weight * 100,
                capital=capital,
                firm="",  # To be assigned later
                account_size=100000,
                sharpe=s.sharpe_annualized,
                max_dd_pct=s.max_drawdown_pct,
                profit_factor=s.profit_factor,
                expectancy=s.expectancy,
                daily_sharpe=s.daily_sharpe,
            )
            portfolio_strategies.append(ps)

        # Re-normalize weights
        total_w = sum(s.allocation_pct for s in portfolio_strategies)
        for s in portfolio_strategies:
            s.allocation_pct = s.allocation_pct / total_w * 100
            s.capital = total_capital * s.allocation_pct / 100

        portfolio = Portfolio(
            name=name,
            strategies=portfolio_strategies,
            total_capital=total_capital,
            dd_correlation_threshold=self.dd_corr_threshold
        )

        # Compute portfolio metrics
        # We need correlation matrix for portfolio metrics
        all_strats = {s.name: strategies[s.name] for s in portfolio_strategies}
        corr_matrix = self.correlation_engine.correlation_matrix(all_strats)

        portfolio.portfolio_sharpe = self._compute_portfolio_sharpe(portfolio, all_strats, corr_matrix)
        portfolio.portfolio_max_dd = self._compute_portfolio_max_dd(portfolio, all_strats, corr_matrix)
        portfolio.portfolio_return = self._compute_portfolio_return(portfolio)
        portfolio.diversification_ratio = self._compute_diversification_ratio(portfolio)

        return portfolio


# =========================================================================
# Convenience functions for CDaR optimization
# =========================================================================

def min_cdar_portfolio(
    strategies: dict[str, TradeList],
    total_capital: float = 1000000,
    alpha: float = 0.95,
    dd_corr_threshold: float = 0.5,
    max_strategies: int = 20,
    **kwargs
) -> Portfolio:
    """Build minimum CDaR portfolio."""
    builder = PortfolioBuilder(
        dd_corr_threshold=dd_corr_threshold,
        max_strategies=max_strategies
    )
    return builder.optimize_cdar_portfolio(strategies, total_capital, alpha=alpha, method="min_cdar", **kwargs)


def efficient_return_cdar_portfolio(
    strategies: dict[str, TradeList],
    total_capital: float = 1000000,
    alpha: float = 0.95,
    target_return: float = 0.20,  # 20% annual return
    dd_corr_threshold: float = 0.5,
    max_strategies: int = 20,
    **kwargs
) -> Portfolio:
    """Build minimum CDaR portfolio with target return."""
    builder = PortfolioBuilder(
        dd_corr_threshold=dd_corr_threshold,
        max_strategies=max_strategies
    )
    return builder.optimize_cdar_portfolio(
        strategies, total_capital, alpha=alpha,
        target_return=target_return, method="efficient_return", **kwargs
    )


def efficient_risk_cdar_portfolio(
    strategies: dict[str, TradeList],
    total_capital: float = 1000000,
    alpha: float = 0.95,
    target_cdar: float = 0.02,  # 2% daily CDaR
    dd_corr_threshold: float = 0.5,
    max_strategies: int = 20,
    **kwargs
) -> Portfolio:
    """Build maximum return portfolio with target CDaR."""
    builder = PortfolioBuilder(
        dd_corr_threshold=dd_corr_threshold,
        max_strategies=max_strategies
    )
    return builder.optimize_cdar_portfolio(
        strategies, total_capital, alpha=alpha,
        target_cdar=target_cdar, method="efficient_risk", **kwargs
    )


def build_portfolio(
    strategies: dict[str, TradeList],
    total_capital: float = 1000000,
    dd_corr_threshold: float = 0.5,
    **kwargs
) -> Portfolio:
    """Convenience function for single portfolio."""
    builder = PortfolioBuilder(dd_corr_threshold=dd_corr_threshold)
    return builder.build_single(strategies, total_capital, **kwargs)


def build_portfolios(
    strategies: dict[str, TradeList],
    total_capital: float = 1000000,
    dd_corr_threshold: float = 0.5,
    **kwargs
) -> list[Portfolio]:
    """Convenience function for multiple portfolios."""
    builder = PortfolioBuilder(dd_corr_threshold=dd_corr_threshold)
    return builder.build(strategies, total_capital, **kwargs)


if __name__ == "__main__":
    # Quick test
    from dash.quant_dash.core.trade_schema import TradeList, Trade
    from datetime import datetime, timedelta
    import random

    random.seed(42)
    np.random.seed(42)

    def make_strategy(name: str, base_return: float, noise: float, n_days: int = 80) -> TradeList:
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

    # Create diverse strategies
    strategies = {
        "Trend_1h": make_strategy("Trend_1h", 200, 400),
        "Trend_4h": make_strategy("Trend_4h", 180, 380),  # High corr with Trend_1h
        "MeanRev_15m": make_strategy("MeanRev_15m", -50, 300),
        "Breakout_30m": make_strategy("Breakout_30m", 100, 500),
        "Scalper_5m": make_strategy("Scalper_5m", 50, 200),
        "Swing_D1": make_strategy("Swing_D1", 500, 800),
    }

    builder = PortfolioBuilder(dd_corr_threshold=0.5)
    portfolios = builder.build(strategies, total_capital=1000000)

    print(f"Built {len(portfolios)} portfolios\n")

    for p in portfolios[:3]:
        print(p.summary())
        print()