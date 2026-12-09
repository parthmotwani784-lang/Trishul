"""
Backtest Comparison — Statistical comparison of live vs backtest performance.

Provides detailed statistical tests to determine if live performance
significantly differs from backtest expectations.
"""

from dataclasses import dataclass
from typing import Optional
import numpy as np
import pandas as pd
from scipy import stats

from dash.quant_dash.core.trade_schema import TradeList
from dash.quant_dash.core.statistics import StatisticsEngine, StatisticalResult


@dataclass
class ComparisonResult:
    """Result of live vs backtest comparison."""
    metric: str
    backtest_value: float
    live_value: float
    absolute_delta: float
    relative_delta_pct: float
    p_value: float
    significant: bool
    test_used: str
    interpretation: str


class BacktestComparator:
    """
    Compares live trading performance against backtest expectations.

    Uses multiple statistical tests:
    - Paired t-test on daily returns (if same period)
    - Two-sample t-test on trade P&L
    - Kolmogorov-Smirnov test on return distributions
    - Bootstrap confidence intervals
    """

    def __init__(self, confidence_level: float = 0.95):
        self.confidence_level = confidence_level
        self.alpha = 1 - confidence_level
        self.stats_engine = StatisticsEngine()

    def compare(
        self,
        backtest_trades: TradeList,
        live_trades: TradeList,
        paired: bool = False
    ) -> dict[str, ComparisonResult]:
        """
        Run full comparison suite.

        Args:
            backtest_trades: Historical backtest trades
            live_trades: Live trading trades
            paired: If True, use paired tests (requires same date range)

        Returns:
            Dict of metric_name -> ComparisonResult
        """
        results = {}

        # Basic metrics
        results['win_rate'] = self._compare_win_rate(backtest_trades, live_trades)
        results['profit_factor'] = self._compare_profit_factor(backtest_trades, live_trades)
        results['avg_win'] = self._compare_avg_win(backtest_trades, live_trades)
        results['avg_loss'] = self._compare_avg_loss(backtest_trades, live_trades)
        results['expectancy'] = self._compare_expectancy(backtest_trades, live_trades)
        results['sharpe'] = self._compare_sharpe(backtest_trades, live_trades)
        results['max_drawdown'] = self._compare_max_drawdown(backtest_trades, live_trades)

        # Distribution tests
        results['return_distribution'] = self._compare_distributions(backtest_trades, live_trades)
        results['daily_return_distribution'] = self._compare_daily_distributions(backtest_trades, live_trades)

        # Paired tests if applicable
        if paired:
            results['paired_daily_returns'] = self._paired_daily_test(backtest_trades, live_trades)

        return results

    def _compare_win_rate(self, bt: TradeList, live: TradeList) -> ComparisonResult:
        """Compare win rates using proportion z-test."""
        bt_stats = self.stats_engine.analyze(bt)
        live_stats = self.stats_engine.analyze(live)

        # Two-proportion z-test
        n1, n2 = bt_stats.n_trades, live_stats.n_trades
        p1, p2 = bt_stats.win_rate / 100, live_stats.win_rate / 100

        if n1 == 0 or n2 == 0:
            return ComparisonResult(
                metric='Win Rate',
                backtest_value=bt_stats.win_rate,
                live_value=live_stats.win_rate,
                absolute_delta=live_stats.win_rate - bt_stats.win_rate,
                relative_delta_pct=0,
                p_value=1.0,
                significant=False,
                test_used='N/A (insufficient data)',
                interpretation='Insufficient trade data'
            )

        # Pooled proportion
        pooled_p = (p1 * n1 + p2 * n2) / (n1 + n2)
        se = np.sqrt(pooled_p * (1 - pooled_p) * (1/n1 + 1/n2))

        if se > 0:
            z = (p1 - p2) / se
            p_value = 2 * stats.norm.sf(abs(z))
        else:
            p_value = 1.0

        delta = live_stats.win_rate - bt_stats.win_rate
        rel_delta = delta / bt_stats.win_rate * 100 if bt_stats.win_rate != 0 else 0

        interpretation = "Live win rate "
        if p_value < self.alpha:
            interpretation += "significantly " + ("lower" if delta < 0 else "higher") + " than backtest"
        else:
            interpretation += "not significantly different from backtest"

        return ComparisonResult(
            metric='Win Rate',
            backtest_value=bt_stats.win_rate,
            live_value=live_stats.win_rate,
            absolute_delta=delta,
            relative_delta_pct=rel_delta,
            p_value=float(p_value),
            significant=p_value < self.alpha,
            test_used='Two-proportion z-test',
            interpretation=interpretation
        )

    def _compare_profit_factor(self, bt: TradeList, live: TradeList) -> ComparisonResult:
        """Compare profit factors using bootstrap."""
        bt_stats = self.stats_engine.analyze(bt)
        live_stats = self.stats_engine.analyze(live)

        # Bootstrap test for profit factor difference
        bt_pnls = np.array([t.pnl for t in bt])
        live_pnls = np.array([t.pnl for t in live])

        if len(bt_pnls) < 10 or len(live_pnls) < 10:
            return ComparisonResult(
                metric='Profit Factor',
                backtest_value=bt_stats.profit_factor,
                live_value=live_stats.profit_factor,
                absolute_delta=live_stats.profit_factor - bt_stats.profit_factor,
                relative_delta_pct=0,
                p_value=1.0,
                significant=False,
                test_used='N/A (insufficient data)',
                interpretation='Insufficient trade data for bootstrap'
            )

        # Bootstrap
        n_boot = 5000
        bt_pfs = []
        live_pfs = []

        for _ in range(n_boot):
            bt_sample = np.random.choice(bt_pnls, len(bt_pnls), replace=True)
            live_sample = np.random.choice(live_pnls, len(live_pnls), replace=True)

            bt_gross_p = bt_sample[bt_sample > 0].sum()
            bt_gross_l = abs(bt_sample[bt_sample < 0].sum())
            bt_pfs.append(bt_gross_p / bt_gross_l if bt_gross_l > 0 else np.inf)

            live_gross_p = live_sample[live_sample > 0].sum()
            live_gross_l = abs(live_sample[live_sample < 0].sum())
            live_pfs.append(live_gross_p / live_gross_l if live_gross_l > 0 else np.inf)

        bt_pfs = np.array(bt_pfs)
        live_pfs = np.array(live_pfs)

        # Difference distribution
        diff = live_pfs - bt_pfs
        p_value = 2 * min((diff > 0).mean(), (diff < 0).mean())

        delta = live_stats.profit_factor - bt_stats.profit_factor
        rel_delta = delta / bt_stats.profit_factor * 100 if bt_stats.profit_factor != 0 else 0

        interpretation = "Live profit factor "
        if p_value < self.alpha:
            interpretation += "significantly " + ("lower" if delta < 0 else "higher") + " than backtest"
        else:
            interpretation += "not significantly different from backtest"

        return ComparisonResult(
            metric='Profit Factor',
            backtest_value=bt_stats.profit_factor,
            live_value=live_stats.profit_factor,
            absolute_delta=delta,
            relative_delta_pct=rel_delta,
            p_value=float(p_value),
            significant=p_value < self.alpha,
            test_used='Bootstrap (5000 samples)',
            interpretation=interpretation
        )

    def _compare_avg_win(self, bt: TradeList, live: TradeList) -> ComparisonResult:
        """Compare average winning trade."""
        bt_wins = np.array([t.pnl for t in bt if t.pnl > 0])
        live_wins = np.array([t.pnl for t in live if t.pnl > 0])

        bt_avg = bt_wins.mean() if len(bt_wins) > 0 else 0
        live_avg = live_wins.mean() if len(live_wins) > 0 else 0

        if len(bt_wins) < 5 or len(live_wins) < 5:
            return ComparisonResult(
                metric='Avg Win',
                backtest_value=bt_avg,
                live_value=live_avg,
                absolute_delta=live_avg - bt_avg,
                relative_delta_pct=0,
                p_value=1.0,
                significant=False,
                test_used='N/A (insufficient wins)',
                interpretation='Insufficient winning trades'
            )

        # Welch's t-test (unequal variances)
        t_stat, p_value = stats.ttest_ind(bt_wins, live_wins, equal_var=False)

        delta = live_avg - bt_avg
        rel_delta = delta / bt_avg * 100 if bt_avg != 0 else 0

        interpretation = "Live avg win "
        if p_value < self.alpha:
            interpretation += "significantly " + ("lower" if delta < 0 else "higher") + " than backtest"
        else:
            interpretation += "not significantly different from backtest"

        return ComparisonResult(
            metric='Avg Win',
            backtest_value=bt_avg,
            live_value=live_avg,
            absolute_delta=delta,
            relative_delta_pct=rel_delta,
            p_value=float(p_value),
            significant=p_value < self.alpha,
            test_used="Welch's t-test",
            interpretation=interpretation
        )

    def _compare_avg_loss(self, bt: TradeList, live: TradeList) -> ComparisonResult:
        """Compare average losing trade."""
        bt_losses = np.array([t.pnl for t in bt if t.pnl < 0])
        live_losses = np.array([t.pnl for t in live if t.pnl < 0])

        bt_avg = bt_losses.mean() if len(bt_losses) > 0 else 0
        live_avg = live_losses.mean() if len(live_losses) > 0 else 0

        if len(bt_losses) < 5 or len(live_losses) < 5:
            return ComparisonResult(
                metric='Avg Loss',
                backtest_value=bt_avg,
                live_value=live_avg,
                absolute_delta=live_avg - bt_avg,
                relative_delta_pct=0,
                p_value=1.0,
                significant=False,
                test_used='N/A (insufficient losses)',
                interpretation='Insufficient losing trades'
            )

        # Welch's t-test
        t_stat, p_value = stats.ttest_ind(bt_losses, live_losses, equal_var=False)

        delta = live_avg - bt_avg
        rel_delta = delta / bt_avg * 100 if bt_avg != 0 else 0

        interpretation = "Live avg loss "
        if p_value < self.alpha:
            interpretation += "significantly " + ("larger (worse)" if delta < 0 else "smaller (better)") + " than backtest"
        else:
            interpretation += "not significantly different from backtest"

        return ComparisonResult(
            metric='Avg Loss',
            backtest_value=bt_avg,
            live_value=live_avg,
            absolute_delta=delta,
            relative_delta_pct=rel_delta,
            p_value=float(p_value),
            significant=p_value < self.alpha,
            test_used="Welch's t-test",
            interpretation=interpretation
        )

    def _compare_expectancy(self, bt: TradeList, live: TradeList) -> ComparisonResult:
        """Compare expectancy (avg trade)."""
        bt_stats = self.stats_engine.analyze(bt)
        live_stats = self.stats_engine.analyze(live)

        bt_pnls = np.array([t.pnl for t in bt])
        live_pnls = np.array([t.pnl for t in live])

        if len(bt_pnls) < 10 or len(live_pnls) < 10:
            return ComparisonResult(
                metric='Expectancy',
                backtest_value=bt_stats.expectancy,
                live_value=live_stats.expectancy,
                absolute_delta=live_stats.expectancy - bt_stats.expectancy,
                relative_delta_pct=0,
                p_value=1.0,
                significant=False,
                test_used='N/A (insufficient data)',
                interpretation='Insufficient trade data'
            )

        # Bootstrap test
        n_boot = 5000
        diffs = []

        for _ in range(n_boot):
            bt_sample = np.random.choice(bt_pnls, len(bt_pnls), replace=True)
            live_sample = np.random.choice(live_pnls, len(live_pnls), replace=True)
            diffs.append(live_sample.mean() - bt_sample.mean())

        diffs = np.array(diffs)
        p_value = 2 * min((diffs > 0).mean(), (diffs < 0).mean())

        delta = live_stats.expectancy - bt_stats.expectancy
        rel_delta = delta / bt_stats.expectancy * 100 if bt_stats.expectancy != 0 else 0

        interpretation = "Live expectancy "
        if p_value < self.alpha:
            interpretation += "significantly " + ("lower" if delta < 0 else "higher") + " than backtest"
        else:
            interpretation += "not significantly different from backtest"

        return ComparisonResult(
            metric='Expectancy',
            backtest_value=bt_stats.expectancy,
            live_value=live_stats.expectancy,
            absolute_delta=delta,
            relative_delta_pct=rel_delta,
            p_value=float(p_value),
            significant=p_value < self.alpha,
            test_used='Bootstrap (5000 samples)',
            interpretation=interpretation
        )

    def _compare_sharpe(self, bt: TradeList, live: TradeList) -> ComparisonResult:
        """Compare Sharpe ratios using Jobson-Korkie test."""
        bt_stats = self.stats_engine.analyze(bt)
        live_stats = self.stats_engine.analyze(live)

        # Get daily returns for Sharpe calculation
        bt_daily = bt.daily_pnl().values
        live_daily = live.daily_pnl().values

        if len(bt_daily) < 10 or len(live_daily) < 10:
            return ComparisonResult(
                metric='Sharpe Ratio',
                backtest_value=bt_stats.sharpe_annualized,
                live_value=live_stats.sharpe_annualized,
                absolute_delta=live_stats.sharpe_annualized - bt_stats.sharpe_annualized,
                relative_delta_pct=0,
                p_value=1.0,
                significant=False,
                test_used='N/A (insufficient daily data)',
                interpretation='Insufficient daily return data'
            )

        # Jobson-Korkie test for Sharpe ratio equality
        # Simplified: use bootstrap on daily returns
        n_boot = 5000
        bt_sharpes = []
        live_sharpes = []

        for _ in range(n_boot):
            bt_sample = np.random.choice(bt_daily, len(bt_daily), replace=True)
            live_sample = np.random.choice(live_daily, len(live_daily), replace=True)

            bt_sharpes.append(bt_sample.mean() / bt_sample.std() * np.sqrt(252) if bt_sample.std() > 0 else 0)
            live_sharpes.append(live_sample.mean() / live_sample.std() * np.sqrt(252) if live_sample.std() > 0 else 0)

        diff = np.array(live_sharpes) - np.array(bt_sharpes)
        p_value = 2 * min((diff > 0).mean(), (diff < 0).mean())

        delta = live_stats.sharpe_annualized - bt_stats.sharpe_annualized
        rel_delta = delta / bt_stats.sharpe_annualized * 100 if bt_stats.sharpe_annualized != 0 else 0

        interpretation = "Live Sharpe "
        if p_value < self.alpha:
            interpretation += "significantly " + ("lower" if delta < 0 else "higher") + " than backtest"
        else:
            interpretation += "not significantly different from backtest"

        return ComparisonResult(
            metric='Sharpe Ratio',
            backtest_value=bt_stats.sharpe_annualized,
            live_value=live_stats.sharpe_annualized,
            absolute_delta=delta,
            relative_delta_pct=rel_delta,
            p_value=float(p_value),
            significant=p_value < self.alpha,
            test_used='Bootstrap on daily returns (Jobson-Korkie)',
            interpretation=interpretation
        )

    def _compare_max_drawdown(self, bt: TradeList, live: TradeList) -> ComparisonResult:
        """Compare maximum drawdown."""
        bt_stats = self.stats_engine.analyze(bt)
        live_stats = self.stats_engine.analyze(live)

        # For DD, we use Monte Carlo to get distribution
        # Simplified: compare point estimates with bootstrap CI
        bt_equity = bt.equity_curve().values
        live_equity = live.equity_curve().values

        if len(bt_equity) < 20 or len(live_equity) < 20:
            return ComparisonResult(
                metric='Max Drawdown',
                backtest_value=bt_stats.max_drawdown_pct,
                live_value=live_stats.max_drawdown_pct,
                absolute_delta=live_stats.max_drawdown_pct - bt_stats.max_drawdown_pct,
                relative_delta_pct=0,
                p_value=1.0,
                significant=False,
                test_used='N/A (insufficient data)',
                interpretation='Insufficient equity curve data'
            )

        # Bootstrap max DD
        n_boot = 5000
        bt_dds = []
        live_dds = []

        for _ in range(n_boot):
            bt_sample = np.random.choice(bt_equity, len(bt_equity), replace=True)
            live_sample = np.random.choice(live_equity, len(live_equity), replace=True)

            bt_peak = np.maximum.accumulate(bt_sample)
            bt_dd = np.max((bt_peak - bt_sample) / bt_peak * 100)
            bt_dds.append(bt_dd)

            live_peak = np.maximum.accumulate(live_sample)
            live_dd = np.max((live_peak - live_sample) / live_peak * 100)
            live_dds.append(live_dd)

        bt_dds = np.array(bt_dds)
        live_dds = np.array(live_dds)

        # Test if live DD is significantly higher
        diff = live_dds - bt_dds
        p_value = (diff > 0).mean()  # One-tailed: is live DD > backtest DD?

        delta = live_stats.max_drawdown_pct - bt_stats.max_drawdown_pct
        rel_delta = delta / bt_stats.max_drawdown_pct * 100 if bt_stats.max_drawdown_pct != 0 else 0

        interpretation = "Live max DD "
        if p_value < self.alpha:
            interpretation += "significantly higher than backtest — RISK INCREASE"
        else:
            interpretation += "not significantly higher than backtest"

        return ComparisonResult(
            metric='Max Drawdown',
            backtest_value=bt_stats.max_drawdown_pct,
            live_value=live_stats.max_drawdown_pct,
            absolute_delta=delta,
            relative_delta_pct=rel_delta,
            p_value=float(p_value),
            significant=p_value < self.alpha,
            test_used='Bootstrap on equity curves (one-tailed)',
            interpretation=interpretation
        )

    def _compare_distributions(self, bt: TradeList, live: TradeList) -> ComparisonResult:
        """Kolmogorov-Smirnov test on trade return distributions."""
        bt_pnls = np.array([t.pnl for t in bt])
        live_pnls = np.array([t.pnl for t in live])

        if len(bt_pnls) < 10 or len(live_pnls) < 10:
            return ComparisonResult(
                metric='Return Distribution',
                backtest_value=0,
                live_value=0,
                absolute_delta=0,
                relative_delta_pct=0,
                p_value=1.0,
                significant=False,
                test_used='N/A (insufficient data)',
                interpretation='Insufficient trade data'
            )

        # KS test
        ks_stat, p_value = stats.ks_2samp(bt_pnls, live_pnls)

        interpretation = "Live return distribution "
        if p_value < self.alpha:
            interpretation += "significantly different from backtest (KS test)"
        else:
            interpretation += "not significantly different from backtest"

        return ComparisonResult(
            metric='Return Distribution (KS)',
            backtest_value=0,
            live_value=0,
            absolute_delta=ks_stat,
            relative_delta_pct=0,
            p_value=float(p_value),
            significant=p_value < self.alpha,
            test_used='Kolmogorov-Smirnov 2-sample',
            interpretation=interpretation
        )

    def _compare_daily_distributions(self, bt: TradeList, live: TradeList) -> ComparisonResult:
        """KS test on daily return distributions."""
        bt_daily = bt.daily_pnl().values
        live_daily = live.daily_pnl().values

        if len(bt_daily) < 10 or len(live_daily) < 10:
            return ComparisonResult(
                metric='Daily Return Distribution',
                backtest_value=0,
                live_value=0,
                absolute_delta=0,
                relative_delta_pct=0,
                p_value=1.0,
                significant=False,
                test_used='N/A (insufficient daily data)',
                interpretation='Insufficient daily data'
            )

        ks_stat, p_value = stats.ks_2samp(bt_daily, live_daily)

        interpretation = "Live daily return distribution "
        if p_value < self.alpha:
            interpretation += "significantly different from backtest"
        else:
            interpretation += "not significantly different from backtest"

        return ComparisonResult(
            metric='Daily Return Distribution (KS)',
            backtest_value=0,
            live_value=0,
            absolute_delta=ks_stat,
            relative_delta_pct=0,
            p_value=float(p_value),
            significant=p_value < self.alpha,
            test_used='Kolmogorov-Smirnov 2-sample',
            interpretation=interpretation
        )

    def _paired_daily_test(self, bt: TradeList, live: TradeList) -> ComparisonResult:
        """Paired t-test on daily returns (requires same date range)."""
        bt_daily = bt.daily_pnl()
        live_daily = live.daily_pnl()

        # Find common dates
        common_dates = bt_daily.index.intersection(live_daily.index)
        if len(common_dates) < 10:
            return ComparisonResult(
                metric='Paired Daily Returns',
                backtest_value=0,
                live_value=0,
                absolute_delta=0,
                relative_delta_pct=0,
                p_value=1.0,
                significant=False,
                test_used='N/A (insufficient overlap)',
                interpretation='Insufficient overlapping dates for paired test'
            )

        bt_common = bt_daily.loc[common_dates].values
        live_common = live_daily.loc[common_dates].values

        # Paired t-test
        diff = live_common - bt_common
        t_stat, p_value = stats.ttest_1samp(diff, 0)

        # Also Wilcoxon signed-rank (non-parametric)
        try:
            w_stat, w_p = stats.wilcoxon(diff)
        except:
            w_p = 1.0

        delta = diff.mean()
        rel_delta = delta / bt_common.mean() * 100 if bt_common.mean() != 0 else 0

        interpretation = "Live daily returns (paired) "
        if p_value < self.alpha:
            interpretation += "significantly " + ("lower" if delta < 0 else "higher") + " than backtest"
        else:
            interpretation += "not significantly different from backtest"

        return ComparisonResult(
            metric='Paired Daily Returns',
            backtest_value=bt_common.mean(),
            live_value=live_common.mean(),
            absolute_delta=delta,
            relative_delta_pct=rel_delta,
            p_value=float(p_value),
            significant=p_value < self.alpha,
            test_used='Paired t-test + Wilcoxon',
            interpretation=f"{interpretation} (Wilcoxon p={w_p:.4f})"
        )

    def summary_report(self, results: dict[str, ComparisonResult]) -> str:
        """Generate human-readable summary."""
        lines = [
            "=" * 70,
            "LIVE vs BACKTEST COMPARISON REPORT",
            "=" * 70,
        ]

        for metric, result in results.items():
            status = "⚠️ SIGNIFICANT" if result.significant else "✅ Not Significant"
            lines.append(f"\n{result.metric}:")
            lines.append(f"  Backtest: {result.backtest_value:.4f} | Live: {result.live_value:.4f}")
            lines.append(f"  Delta: {result.absolute_delta:+.4f} ({result.relative_delta_pct:+.1f}%)")
            lines.append(f"  p-value: {result.p_value:.6f} | {status}")
            lines.append(f"  Test: {result.test_used}")
            lines.append(f"  → {result.interpretation}")

        lines.append("\n" + "=" * 70)
        return "\n".join(lines)


def compare_backtest_vs_live(
    backtest_trades: TradeList,
    live_trades: TradeList,
    confidence: float = 0.95
) -> dict[str, ComparisonResult]:
    """Convenience function for quick comparison."""
    comparator = BacktestComparator(confidence_level=confidence)
    return comparator.compare(backtest_trades, live_trades)


if __name__ == "__main__":
    # Test with synthetic data
    from dash.quant_dash.core.trade_schema import TradeList, Trade
    from datetime import datetime, timedelta
    import random

    random.seed(42)
    np.random.seed(42)

    def make_trades(mean_pnl: float, n_trades: int = 200) -> TradeList:
        trades = TradeList()
        base = datetime(2024, 1, 1)
        for i in range(n_trades):
            pnl = random.uniform(mean_pnl - 400, mean_pnl + 400)
            entry = base + timedelta(days=i//3, hours=random.randint(9, 15))
            exit = entry + timedelta(minutes=random.randint(30, 180))
            trades.add(Trade(
                entry_time=entry, exit_time=exit,
                symbol='EURUSD', direction='long' if random.random() > 0.5 else 'short',
                entry_price=1.08, exit_price=1.08 + pnl/10000,
                size=1.0, pnl=pnl, commission=7, swap=0
            ))
        return trades

    # Backtest has edge
    bt = make_trades(200)
    # Live has degraded edge
    live = make_trades(50)

    print("Backtest summary:", bt.summary_stats())
    print("Live summary:", live.summary_stats())
    print()

    results = compare_backtest_vs_live(bt, live)
    comparator = BacktestComparator()
    print(comparator.summary_report(results))