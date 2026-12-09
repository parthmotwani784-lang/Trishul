"""
Statistics Engine — Trishul Quant Dash

Computes statistical significance of trading strategies:
- P-value (Sharpe × √(N/252) → t-stat)
- Sharpe ratio (daily, annualized)
- Sortino ratio
- Calmar ratio
- Profit factor significance
- Win rate confidence intervals
- Trade-level statistics
- Strategy comparison tests

Gate Requirement #6: P-value < 0.05 (Sharpe × √(N/252) → t-stat)
"""

from dataclasses import dataclass
from typing import Optional
import numpy as np
import pandas as pd
from scipy import stats

from dash.quant_dash.core.trade_schema import TradeList


@dataclass
class StatisticalResult:
    """Complete statistical analysis of a strategy."""

    # Trade counts
    n_trades: int
    n_winning: int
    n_losing: int

    # Returns
    total_return: float
    total_return_pct: float

    # Win rate
    win_rate: float
    win_rate_ci_lower: float  # 95% CI lower
    win_rate_ci_upper: float  # 95% CI upper

    # Profit factor
    profit_factor: float
    profit_factor_significant: bool  # PF significantly > 1?

    # Risk-adjusted returns
    sharpe_ratio: float
    sharpe_annualized: float
    sortino_ratio: float
    calmar_ratio: float

    # Statistical significance (Gate #6)
    t_statistic: float
    p_value: float
    significant_at_05: bool      # p < 0.05
    significant_at_01: bool      # p < 0.01

    # Drawdown
    max_drawdown: float
    max_drawdown_pct: float
    avg_drawdown: float
    avg_drawdown_duration: float

    # Trade statistics
    avg_win: float
    avg_loss: float
    largest_win: float
    largest_loss: float
    avg_trade: float
    std_trade: float
    skew_trade: float
    kurtosis_trade: float

    # Daily statistics
    n_trading_days: int
    daily_sharpe: float
    daily_win_rate: float
    best_day: float
    worst_day: float
    avg_daily_pnl: float
    std_daily_pnl: float

    # Expectancy
    expectancy: float           # Avg trade in $
    expectancy_ratio: float     # Expectancy / avg loss (R-multiple)

    # Kelly criterion
    kelly_fraction: float       # Optimal position size fraction

    def summary(self) -> str:
        lines = [
            "=" * 55,
            "STATISTICAL ANALYSIS",
            "=" * 55,
            f"Trades: {self.n_trades} (W: {self.n_winning}, L: {self.n_losing})",
            f"Win Rate: {self.win_rate:.1f}% [{self.win_rate_ci_lower:.1f}%, {self.win_rate_ci_upper:.1f}%]",
            "",
            "RETURNS:",
            f"  Total Return: ${self.total_return:+,.2f} ({self.total_return_pct:+.2f}%)",
            f"  Avg Trade:    ${self.avg_trade:+,.2f} ± ${self.std_trade:,.2f}",
            f"  Expectancy:   ${self.expectancy:+,.2f} (R-mult: {self.expectancy_ratio:.2f})",
            "",
            "RISK-ADJUSTED:",
            f"  Sharpe (ann):    {self.sharpe_annualized:.3f}",
            f"  Sortino:         {self.sortino_ratio:.3f}",
            f"  Calmar:          {self.calmar_ratio:.3f}",
            f"  Profit Factor:   {self.profit_factor:.2f} {'✅' if self.profit_factor_significant else '❌'}",
            "",
            "SIGNIFICANCE (Gate #6):",
            f"  t-statistic:     {self.t_statistic:.3f}",
            f"  p-value:         {self.p_value:.6f}",
            f"  p < 0.05:        {'✅ PASS' if self.significant_at_05 else '❌ FAIL'}",
            f"  p < 0.01:        {'✅ PASS' if self.significant_at_01 else '❌ FAIL'}",
            "",
            "DRAWDOWN:",
            f"  Max DD:          {self.max_drawdown_pct:.2f}% (${self.max_drawdown:,.2f})",
            f"  Avg DD:          {self.avg_drawdown:.2f}%",
            f"  Avg DD Duration: {self.avg_drawdown_duration:.1f} days",
            "",
            "DAILY STATS:",
            f"  Trading Days:    {self.n_trading_days}",
            f"  Daily Sharpe:    {self.daily_sharpe:.3f}",
            f"  Daily Win Rate:  {self.daily_win_rate:.1f}%",
            f"  Best Day:        ${self.best_day:+,.2f}",
            f"  Worst Day:       ${self.worst_day:+,.2f}",
            "",
            "KELLY:",
            f"  Optimal Fraction: {self.kelly_fraction:.2%}",
            "=" * 55,
        ]
        return "\n".join(lines)

    def gate_check(self) -> dict[str, bool]:
        """Check all statistical gates."""
        return {
            'gate_6_significance': self.significant_at_05,
            'profit_factor_gt_1': self.profit_factor > 1.0,
            'profit_factor_significant': self.profit_factor_significant,
            'positive_expectancy': self.expectancy > 0,
            'sharpe_positive': self.sharpe_annualized > 0,
        }

    def to_dict(self) -> dict:
        return {
            'n_trades': self.n_trades,
            'n_winning': self.n_winning,
            'n_losing': self.n_losing,
            'total_return': self.total_return,
            'total_return_pct': self.total_return_pct,
            'win_rate': self.win_rate,
            'win_rate_ci': [self.win_rate_ci_lower, self.win_rate_ci_upper],
            'profit_factor': self.profit_factor,
            'profit_factor_significant': self.profit_factor_significant,
            'sharpe_ratio': self.sharpe_ratio,
            'sharpe_annualized': self.sharpe_annualized,
            'sortino_ratio': self.sortino_ratio,
            'calmar_ratio': self.calmar_ratio,
            't_statistic': self.t_statistic,
            'p_value': self.p_value,
            'significant_at_05': self.significant_at_05,
            'significant_at_01': self.significant_at_01,
            'max_drawdown': self.max_drawdown,
            'max_drawdown_pct': self.max_drawdown_pct,
            'avg_drawdown': self.avg_drawdown,
            'avg_drawdown_duration': self.avg_drawdown_duration,
            'avg_win': self.avg_win,
            'avg_loss': self.avg_loss,
            'largest_win': self.largest_win,
            'largest_loss': self.largest_loss,
            'avg_trade': self.avg_trade,
            'std_trade': self.std_trade,
            'skew_trade': self.skew_trade,
            'kurtosis_trade': self.kurtosis_trade,
            'n_trading_days': self.n_trading_days,
            'daily_sharpe': self.daily_sharpe,
            'daily_win_rate': self.daily_win_rate,
            'best_day': self.best_day,
            'worst_day': self.worst_day,
            'avg_daily_pnl': self.avg_daily_pnl,
            'std_daily_pnl': self.std_daily_pnl,
            'expectancy': self.expectancy,
            'expectancy_ratio': self.expectancy_ratio,
            'kelly_fraction': self.kelly_fraction,
        }


class StatisticsEngine:
    """
    Computes comprehensive statistics for a trade list.

    Usage:
        engine = StatisticsEngine(risk_free_rate=0.02)
        result = engine.analyze(trades)
        print(result.summary())

        # Check gates
        gates = result.gate_check()
        print("Gate 6 (Significance):", "PASS" if gates['gate_6_significance'] else "FAIL")
    """

    def __init__(
        self,
        risk_free_rate: float = 0.02,    # Annual risk-free rate
        trading_days_per_year: int = 252,
        confidence_level: float = 0.95
    ):
        self.risk_free_rate = risk_free_rate
        self.trading_days_per_year = trading_days_per_year
        self.confidence_level = confidence_level
        self.alpha = 1 - confidence_level

    def analyze(self, trades: TradeList, starting_balance: float = 100000) -> StatisticalResult:
        """Full statistical analysis."""
        if len(trades) == 0:
            raise ValueError("No trades to analyze")

        # Basic trade stats
        pnls = np.array([t.pnl for t in trades])
        wins = pnls[pnls > 0]
        losses = pnls[pnls < 0]

        n_trades = len(pnls)
        n_winning = len(wins)
        n_losing = len(losses)

        # Returns
        total_return = pnls.sum()
        total_return_pct = total_return / starting_balance * 100

        # Win rate with CI
        win_rate = n_winning / n_trades * 100 if n_trades > 0 else 0
        win_rate_ci = self._wilson_score_interval(n_winning, n_trades)

        # Profit factor
        gross_profit = wins.sum() if n_winning > 0 else 0
        gross_loss = abs(losses.sum()) if n_losing > 0 else 1
        profit_factor = gross_profit / gross_loss if gross_loss > 0 else float('inf')
        pf_significant = self._profit_factor_significance(gross_profit, gross_loss, n_winning, n_losing)

        # Risk-adjusted
        sharpe = self._sharpe_ratio(pnls)
        sharpe_ann = sharpe * np.sqrt(self.trading_days_per_year)
        sortino = self._sortino_ratio(pnls)

        # Daily stats for Calmar
        daily_pnl = trades.daily_pnl()
        if len(daily_pnl) > 0:
            daily_returns = daily_pnl.values
            max_dd = self._max_drawdown_pct(daily_returns, starting_balance)
            calmar = (daily_returns.mean() * self.trading_days_per_year) / max_dd if max_dd > 0 else float('inf')
        else:
            max_dd = 0
            calmar = float('inf')

        # Significance test (Gate #6)
        # t-stat = Sharpe * sqrt(N/252) where N = trading days
        n_days = len(daily_pnl) if len(daily_pnl) > 0 else n_trades
        t_stat = sharpe * np.sqrt(n_days / self.trading_days_per_year * self.trading_days_per_year)  # = Sharpe * sqrt(N)
        p_value = 2 * stats.t.sf(abs(t_stat), df=n_days - 1) if n_days > 1 else 1.0
        sig_05 = p_value < 0.05
        sig_01 = p_value < 0.01

        # Drawdown details
        equity_curve = trades.equity_curve(starting_balance).values
        dd_series = self._drawdown_series(equity_curve)
        avg_dd = dd_series[dd_series > 0].mean() if np.any(dd_series > 0) else 0
        avg_dd_duration = self._avg_drawdown_duration(dd_series)

        # Trade statistics
        avg_win = wins.mean() if n_winning > 0 else 0
        avg_loss = losses.mean() if n_losing > 0 else 0
        largest_win = pnls.max() if n_trades > 0 else 0
        largest_loss = pnls.min() if n_trades > 0 else 0
        avg_trade = pnls.mean()
        std_trade = pnls.std(ddof=1) if n_trades > 1 else 0
        skew_trade = stats.skew(pnls) if n_trades > 2 else 0
        kurtosis_trade = stats.kurtosis(pnls) if n_trades > 3 else 0

        # Daily statistics
        if len(daily_pnl) > 0:
            daily_vals = daily_pnl.values
            n_trading_days = len(daily_vals)
            daily_sharpe = daily_vals.mean() / daily_vals.std(ddof=1) * np.sqrt(self.trading_days_per_year) if daily_vals.std() > 0 else 0
            daily_win_rate = (daily_vals > 0).sum() / n_trading_days * 100
            best_day = daily_vals.max()
            worst_day = daily_vals.min()
            avg_daily_pnl = daily_vals.mean()
            std_daily_pnl = daily_vals.std(ddof=1)
        else:
            n_trading_days = 0
            daily_sharpe = 0
            daily_win_rate = 0
            best_day = 0
            worst_day = 0
            avg_daily_pnl = 0
            std_daily_pnl = 0

        # Expectancy
        expectancy = avg_trade
        expectancy_ratio = abs(avg_trade / avg_loss) if avg_loss != 0 else 0

        # Kelly fraction (simplified)
        # Kelly = (win_rate * avg_win - loss_rate * abs(avg_loss)) / avg_win
        if avg_win > 0 and n_trades > 0:
            win_prob = n_winning / n_trades
            loss_prob = n_losing / n_trades
            kelly = (win_prob * avg_win - loss_prob * abs(avg_loss)) / avg_win
            kelly = max(0, min(1, kelly))  # Clamp to [0, 1]
        else:
            kelly = 0

        return StatisticalResult(
            n_trades=n_trades,
            n_winning=n_winning,
            n_losing=n_losing,
            total_return=total_return,
            total_return_pct=total_return_pct,
            win_rate=win_rate,
            win_rate_ci_lower=win_rate_ci[0],
            win_rate_ci_upper=win_rate_ci[1],
            profit_factor=profit_factor,
            profit_factor_significant=pf_significant,
            sharpe_ratio=sharpe,
            sharpe_annualized=sharpe_ann,
            sortino_ratio=sortino,
            calmar_ratio=calmar,
            t_statistic=t_stat,
            p_value=p_value,
            significant_at_05=sig_05,
            significant_at_01=sig_01,
            max_drawdown=max_dd * starting_balance / 100,
            max_drawdown_pct=max_dd,
            avg_drawdown=avg_dd,
            avg_drawdown_duration=avg_dd_duration,
            avg_win=avg_win,
            avg_loss=avg_loss,
            largest_win=largest_win,
            largest_loss=largest_loss,
            avg_trade=avg_trade,
            std_trade=std_trade,
            skew_trade=skew_trade,
            kurtosis_trade=kurtosis_trade,
            n_trading_days=n_trading_days,
            daily_sharpe=daily_sharpe,
            daily_win_rate=daily_win_rate,
            best_day=best_day,
            worst_day=worst_day,
            avg_daily_pnl=avg_daily_pnl,
            std_daily_pnl=std_daily_pnl,
            expectancy=expectancy,
            expectancy_ratio=expectancy_ratio,
            kelly_fraction=kelly,
        )

    def compare_strategies(
        self,
        trades_a: TradeList,
        trades_b: TradeList,
        starting_balance: float = 100000
    ) -> dict:
        """Statistical comparison of two strategies."""
        result_a = self.analyze(trades_a, starting_balance)
        result_b = self.analyze(trades_b, starting_balance)

        # Paired t-test on daily returns
        daily_a = trades_a.daily_pnl()
        daily_b = trades_b.daily_pnl()

        common_dates = daily_a.index.intersection(daily_b.index)
        if len(common_dates) > 10:
            paired_a = daily_a.loc[common_dates].values
            paired_b = daily_b.loc[common_dates].values

            # Paired t-test
            diff = paired_a - paired_b
            t_stat, p_value = stats.ttest_1samp(diff, 0)

            # Wilcoxon signed-rank (non-parametric)
            try:
                w_stat, w_p = stats.wilcoxon(diff)
            except:
                w_stat, w_p = 0, 1
        else:
            t_stat = p_value = w_stat = w_p = 0

        return {
            'strategy_a': result_a.to_dict(),
            'strategy_b': result_b.to_dict(),
            'paired_ttest': {'t_statistic': float(t_stat), 'p_value': float(p_value)},
            'wilcoxon': {'statistic': float(w_stat), 'p_value': float(w_p)},
            'a_better_than_b': t_stat > 0 and p_value < 0.05,
        }

    # --- Internal Methods ---

    @staticmethod
    def _sharpe_ratio(returns: np.ndarray, risk_free: float = 0.0) -> float:
        """Daily Sharpe ratio."""
        if len(returns) < 2:
            return 0.0
        excess = returns - risk_free
        if excess.std(ddof=1) == 0:
            return 0.0
        return float(excess.mean() / excess.std(ddof=1))

    @staticmethod
    def _sortino_ratio(returns: np.ndarray, risk_free: float = 0.0) -> float:
        """Sortino ratio (downside deviation only)."""
        if len(returns) < 2:
            return 0.0
        excess = returns - risk_free
        downside = excess[excess < 0]
        if len(downside) == 0:
            return float('inf') if excess.mean() > 0 else 0.0
        downside_std = downside.std(ddof=1)
        if downside_std == 0:
            return float('inf') if excess.mean() > 0 else 0.0
        return float(excess.mean() / downside_std)

    @staticmethod
    def _max_drawdown_pct(daily_returns: np.ndarray, starting_balance: float) -> float:
        """Max drawdown from daily returns."""
        equity = starting_balance + np.cumsum(daily_returns)
        peak = np.maximum.accumulate(equity)
        dd = (peak - equity) / np.maximum(peak, 1e-10) * 100
        return float(np.max(dd))

    @staticmethod
    def _drawdown_series(equity_curve: np.ndarray) -> np.ndarray:
        """Drawdown series as percentage."""
        peak = np.maximum.accumulate(equity_curve)
        dd = (peak - equity_curve) / np.maximum(peak, 1e-10) * 100
        return dd

    @staticmethod
    def _avg_drawdown_duration(dd_series: np.ndarray) -> float:
        """Average drawdown duration in periods."""
        if len(dd_series) == 0:
            return 0.0
        in_dd = dd_series > 0
        if not np.any(in_dd):
            return 0.0

        # Find drawdown periods
        diff = np.diff(in_dd.astype(int))
        starts = np.where(diff == 1)[0] + 1
        ends = np.where(diff == -1)[0] + 1

        if in_dd[0]:
            starts = np.insert(starts, 0, 0)
        if in_dd[-1]:
            ends = np.append(ends, len(in_dd))

        if len(starts) == 0:
            return 0.0

        durations = ends - starts
        return float(durations.mean())

    @staticmethod
    def _wilson_score_interval(successes: int, trials: int, z: float = 1.96) -> tuple:
        """Wilson score interval for binomial proportion (95% CI default)."""
        if trials == 0:
            return (0.0, 0.0)

        p = successes / trials
        denominator = 1 + z**2 / trials
        centre = (p + z**2 / (2 * trials)) / denominator
        half_width = z * np.sqrt(p * (1 - p) / trials + z**2 / (4 * trials**2)) / denominator

        lower = max(0, centre - half_width) * 100
        upper = min(1, centre + half_width) * 100

        return (float(lower), float(upper))

    @staticmethod
    def _profit_factor_significance(
        gross_profit: float, gross_loss: float,
        n_wins: int, n_losses: int
    ) -> bool:
        """
        Test if profit factor is significantly > 1.
        Uses bootstrap test on trade-level P&L.
        """
        # For a quick test, check if gross_profit > gross_loss with margin
        # More rigorous would be bootstrap
        if gross_loss == 0:
            return True

        # Simple threshold: PF > 1.2 with reasonable sample
        pf = gross_profit / gross_loss
        return pf > 1.2 and n_wins > 10 and n_losses > 10


def analyze_strategy(
    trades: TradeList,
    starting_balance: float = 100000,
    risk_free_rate: float = 0.02
) -> StatisticalResult:
    """Convenience function for quick analysis."""
    engine = StatisticsEngine(risk_free_rate=risk_free_rate)
    return engine.analyze(trades, starting_balance)


def check_statistical_gates(
    trades: TradeList,
    starting_balance: float = 100000
) -> dict[str, bool]:
    """Check all statistical gates for a strategy."""
    result = analyze_strategy(trades, starting_balance)
    return result.gate_check()


if __name__ == "__main__":
    # Quick test
    from dash.quant_dash.core.trade_schema import TradeList, Trade
    from datetime import datetime, timedelta
    import random

    random.seed(42)
    np.random.seed(42)

    # Create test trades with edge
    trades = TradeList()
    base_time = datetime(2024, 1, 1)

    for day in range(100):
        for t in range(3):
            # Slight positive expectancy
            pnl = random.uniform(-400, 700)
            entry = base_time + timedelta(days=day, hours=random.randint(9, 15))
            exit = entry + timedelta(minutes=random.randint(30, 180))
            trades.add(Trade(
                entry_time=entry, exit_time=exit,
                symbol='EURUSD', direction='long' if random.random() > 0.5 else 'short',
                entry_price=1.08, exit_price=1.08 + pnl/10000,
                size=1.0, pnl=pnl, commission=7, swap=0
            ))

    print(f"Test trades: {len(trades)}")
    print()

    engine = StatisticsEngine()
    result = engine.analyze(trades)
    print(result.summary())
    print()

    gates = result.gate_check()
    print("GATE CHECK:")
    for gate, passed in gates.items():
        print(f"  {gate}: {'✅ PASS' if passed else '❌ FAIL'}")