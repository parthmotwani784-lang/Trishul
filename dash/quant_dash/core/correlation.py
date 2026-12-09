"""
Correlation Engine — 5 Correlation Types for Trishul Quant Dash

Implements the correlation metrics needed for portfolio construction:
1. Returns Correlation (Pearson) — linear relationship of daily returns
2. Drawdown Correlation — co-occurrence of drawdowns (critical for prop firms)
3. Tail Correlation — correlation during worst 10% days (extreme events)
4. Regime Correlation — correlation conditioned on market regime
5. Rolling Correlation — time-varying correlation for monitoring

Rule: Strategies with drawdown correlation > 0.5 should NOT be deployed together.
"""

from dataclasses import dataclass
from datetime import date
from typing import Optional
import numpy as np
import pandas as pd
from scipy import stats

from dash.quant_dash.core.trade_schema import TradeList


@dataclass
class CorrelationResult:
    """Result of correlation computation between two trade lists."""
    strategy_a: str
    strategy_b: str

    # Core correlations
    returns_corr: float          # Pearson correlation of daily returns
    drawdown_corr: float         # Correlation of drawdown series
    tail_corr: float             # Correlation during worst 10% days

    # Regime-conditional (optional)
    regime_corr: Optional[dict[str, float]] = None  # {'trend': 0.3, 'chop': 0.7, ...}

    # Rolling (optional)
    rolling_corr: Optional[pd.Series] = None  # time-indexed rolling correlation

    # Metadata
    n_days: int = 0
    overlapping_days: int = 0

    def summary(self) -> str:
        lines = [
            f"Correlation: {self.strategy_a} vs {self.strategy_b}",
            f"  Returns Corr:     {self.returns_corr:+.3f}",
            f"  Drawdown Corr:    {self.drawdown_corr:+.3f} {'⚠️ HIGH' if self.drawdown_corr > 0.5 else '✅ OK'}",
            f"  Tail Corr:        {self.tail_corr:+.3f}",
            f"  Overlapping Days: {self.overlapping_days}",
        ]
        if self.regime_corr:
            lines.append("  Regime Corr:")
            for regime, corr in self.regime_corr.items():
                lines.append(f"    {regime}: {corr:+.3f}")
        return "\n".join(lines)

    def passes_dd_corr_rule(self, threshold: float = 0.5) -> bool:
        """Check if drawdown correlation is below threshold."""
        return self.drawdown_corr < threshold

    def to_dict(self) -> dict:
        return {
            'strategy_a': self.strategy_a,
            'strategy_b': self.strategy_b,
            'returns_corr': self.returns_corr,
            'drawdown_corr': self.drawdown_corr,
            'tail_corr': self.tail_corr,
            'regime_corr': self.regime_corr,
            'n_days': self.n_days,
            'overlapping_days': self.overlapping_days,
            'passes_dd_corr_rule': self.passes_dd_corr_rule(),
        }


class CorrelationEngine:
    """
    Computes all 5 correlation types between strategy trade lists.

    Usage:
        engine = CorrelationEngine(window=60, tail_pct=0.1)

        # Single pair
        result = engine.compute(strategy_a_trades, strategy_b_trades,
                                name_a='Breakout_15m', name_b='Trend_1h')

        # Full matrix
        matrix = engine.correlation_matrix({
            'Breakout_15m': trades1,
            'Trend_1h': trades2,
            'MeanRev_4h': trades3,
        })
    """

    def __init__(
        self,
        window: int = 60,          # Rolling window (days)
        tail_pct: float = 0.1,     # Tail percentile (10% = worst days)
        min_overlap_days: int = 20 # Minimum overlapping days for valid correlation
    ):
        self.window = window
        self.tail_pct = tail_pct
        self.min_overlap_days = min_overlap_days

    def compute(
        self,
        trades_a: TradeList,
        trades_b: TradeList,
        name_a: str = "A",
        name_b: str = "B",
        regime_labels: Optional[pd.Series] = None
    ) -> CorrelationResult:
        """
        Compute all correlation types between two trade lists.

        Args:
            trades_a, trades_b: TradeList objects
            name_a, name_b: Strategy names for labeling
            regime_labels: Optional pd.Series indexed by date with regime labels
                          (e.g., 'trend', 'chop', 'volatile')
        """
        # Get daily P&L series
        daily_a = trades_a.daily_pnl()
        daily_b = trades_b.daily_pnl()

        # Align on common dates
        common_dates = daily_a.index.intersection(daily_b.index)

        if len(common_dates) < self.min_overlap_days:
            return CorrelationResult(
                strategy_a=name_a,
                strategy_b=name_b,
                returns_corr=0.0,
                drawdown_corr=0.0,
                tail_corr=0.0,
                n_days=len(daily_a),
                overlapping_days=len(common_dates),
            )

        aligned_a = daily_a.loc[common_dates]
        aligned_b = daily_b.loc[common_dates]

        # Convert to returns (P&L as % of starting equity that day)
        # For correlation, we use daily P&L directly (not % returns)
        # since strategies may have different position sizing
        returns_a = aligned_a.values
        returns_b = aligned_b.values

        # 1. Returns Correlation (Pearson)
        returns_corr = self._pearson_corr(returns_a, returns_b)

        # 2. Drawdown Correlation
        dd_a = self._drawdown_series(returns_a)
        dd_b = self._drawdown_series(returns_b)
        drawdown_corr = self._pearson_corr(dd_a, dd_b)

        # 3. Tail Correlation (worst 10% days)
        tail_corr = self._tail_correlation(returns_a, returns_b, self.tail_pct)

        # 4. Regime Correlation (optional)
        regime_corr = None
        if regime_labels is not None:
            regime_corr = self._regime_correlation(
                aligned_a, aligned_b, regime_labels.loc[common_dates]
            )

        # 5. Rolling Correlation (optional, computed on demand)
        # We return the series for the caller to use
        rolling_corr = self._rolling_correlation(returns_a, returns_b, common_dates)

        return CorrelationResult(
            strategy_a=name_a,
            strategy_b=name_b,
            returns_corr=returns_corr,
            drawdown_corr=drawdown_corr,
            tail_corr=tail_corr,
            regime_corr=regime_corr,
            rolling_corr=rolling_corr,
            n_days=max(len(daily_a), len(daily_b)),
            overlapping_days=len(common_dates),
        )

    def correlation_matrix(
        self,
        strategies: dict[str, TradeList],
        regime_labels: Optional[pd.Series] = None
    ) -> dict[str, dict[str, CorrelationResult]]:
        """
        Compute full correlation matrix for a dict of strategies.

        Returns:
            Nested dict: {strategy_a: {strategy_b: CorrelationResult}}
        """
        names = list(strategies.keys())
        # Pre-initialize matrix for all names
        matrix = {name: {} for name in names}

        for i, name_a in enumerate(names):
            for j, name_b in enumerate(names):
                if i == j:
                    # Self-correlation
                    matrix[name_a][name_b] = CorrelationResult(
                        strategy_a=name_a,
                        strategy_b=name_b,
                        returns_corr=1.0,
                        drawdown_corr=1.0,
                        tail_corr=1.0,
                        n_days=len(strategies[name_a].daily_pnl()),
                        overlapping_days=len(strategies[name_a].daily_pnl()),
                    )
                elif i < j:
                    # Compute once, mirror
                    result = self.compute(
                        strategies[name_a], strategies[name_b],
                        name_a=name_a, name_b=name_b,
                        regime_labels=regime_labels
                    )
                    matrix[name_a][name_b] = result
                    matrix[name_b][name_a] = CorrelationResult(
                        strategy_a=name_b,
                        strategy_b=name_a,
                        returns_corr=result.returns_corr,
                        drawdown_corr=result.drawdown_corr,
                        tail_corr=result.tail_corr,
                        regime_corr=result.regime_corr,
                        rolling_corr=result.rolling_corr,
                        n_days=result.n_days,
                        overlapping_days=result.overlapping_days,
                    )

        return matrix

    def find_diverse_pairs(
        self,
        strategies: dict[str, TradeList],
        dd_corr_threshold: float = 0.5,
        min_return_corr: float = -0.3
    ) -> list[tuple[str, str, CorrelationResult]]:
        """
        Find strategy pairs that are diverse enough to deploy together.

        Criteria:
        - Drawdown correlation < threshold (default 0.5)
        - Returns correlation not too negative (avoids perfect hedge = no profit)

        Returns list of (name_a, name_b, result) sorted by drawdown correlation ascending.
        """
        matrix = self.correlation_matrix(strategies)
        pairs = []

        names = list(strategies.keys())
        for i, name_a in enumerate(names):
            for j, name_b in enumerate(names):
                if i < j:
                    result = matrix[name_a][name_b]
                    if (result.drawdown_corr < dd_corr_threshold and
                        result.returns_corr > min_return_corr):
                        pairs.append((name_a, name_b, result))

        # Sort by drawdown correlation (most diverse first)
        pairs.sort(key=lambda x: x[2].drawdown_corr)
        return pairs

    def portfolio_correlation_report(
        self,
        strategies: dict[str, TradeList],
        dd_corr_threshold: float = 0.5
    ) -> str:
        """Generate human-readable correlation report for portfolio."""
        matrix = self.correlation_matrix(strategies)
        names = list(strategies.keys())

        lines = [
            "=" * 60,
            "PORTFOLIO CORRELATION REPORT",
            "=" * 60,
            "",
            f"{'Pair':<40} {'Returns':>8} {'DD':>8} {'Tail':>8} {'Status'}",
            "-" * 80,
        ]

        violations = []
        for i, name_a in enumerate(names):
            for j, name_b in enumerate(names):
                if i < j:
                    result = matrix[name_a][name_b]
                    status = "✅" if result.drawdown_corr < dd_corr_threshold else "❌ VIOLATION"
                    if result.drawdown_corr >= dd_corr_threshold:
                        violations.append((name_a, name_b, result.drawdown_corr))

                    pair_name = f"{name_a[:18]} / {name_b[:18]}"
                    lines.append(
                        f"{pair_name:<40} "
                        f"{result.returns_corr:>+8.3f} "
                        f"{result.drawdown_corr:>+8.3f} "
                        f"{result.tail_corr:>+8.3f} "
                        f"{status}"
                    )

        lines.append("-" * 80)
        if violations:
            lines.append(f"\n⚠️  {len(violations)} DD CORRELATION VIOLATIONS (threshold: {dd_corr_threshold}):")
            for a, b, corr in violations:
                lines.append(f"    {a} + {b}: DD corr = {corr:.3f}")
        else:
            lines.append(f"\n✅ All pairs pass DD correlation threshold ({dd_corr_threshold})")

        lines.append("=" * 60)
        return "\n".join(lines)

    # --- Internal Computation Methods ---

    @staticmethod
    def _pearson_corr(a: np.ndarray, b: np.ndarray) -> float:
        """Safe Pearson correlation."""
        if len(a) < 2 or len(b) < 2:
            return 0.0
        # Remove NaN
        mask = ~(np.isnan(a) | np.isnan(b))
        if mask.sum() < 2:
            return 0.0
        a_clean = a[mask]
        b_clean = b[mask]
        if np.std(a_clean) == 0 or np.std(b_clean) == 0:
            return 0.0
        return float(np.corrcoef(a_clean, b_clean)[0, 1])

    @staticmethod
    def _drawdown_series(returns: np.ndarray) -> np.ndarray:
        """Compute running drawdown series from daily returns."""
        if len(returns) == 0:
            return np.array([])

        # Equity curve
        equity = np.cumsum(returns)
        # Running peak
        peak = np.maximum.accumulate(equity)
        # Drawdown from peak
        dd = (peak - equity) / np.maximum(peak, 1)  # Avoid div by zero
        return dd

    def _tail_correlation(
        self,
        returns_a: np.ndarray,
        returns_b: np.ndarray,
        tail_pct: float
    ) -> float:
        """Correlation during worst tail_pct of days (by combined loss)."""
        n = len(returns_a)
        if n < 10:
            return 0.0

        # Combined loss (more negative = worse)
        combined = returns_a + returns_b

        # Find threshold for worst tail_pct
        n_tail = max(2, int(n * tail_pct))
        tail_threshold = np.percentile(combined, tail_pct * 100)

        # Mask for tail days
        tail_mask = combined <= tail_threshold

        if tail_mask.sum() < 2:
            return 0.0

        return self._pearson_corr(returns_a[tail_mask], returns_b[tail_mask])

    def _regime_correlation(
        self,
        daily_a: pd.Series,
        daily_b: pd.Series,
        regime_labels: pd.Series
    ) -> dict[str, float]:
        """Correlation conditioned on market regime."""
        regimes = regime_labels.unique()
        result = {}

        for regime in regimes:
            mask = regime_labels == regime
            if mask.sum() < 5:  # Need minimum days per regime
                result[str(regime)] = 0.0
                continue

            ra = daily_a[mask].values
            rb = daily_b[mask].values
            result[str(regime)] = self._pearson_corr(ra, rb)

        return result

    def _rolling_correlation(
        self,
        returns_a: np.ndarray,
        returns_b: np.ndarray,
        dates: pd.Index
    ) -> pd.Series:
        """Rolling Pearson correlation over window."""
        if len(returns_a) < self.window:
            return pd.Series(dtype=float)

        # Compute rolling correlation using pandas
        df = pd.DataFrame({'a': returns_a, 'b': returns_b}, index=dates)
        rolling = df['a'].rolling(self.window, min_periods=self.window//2).corr(df['b'])
        return rolling


def compute_correlation_matrix(
    strategies: dict[str, TradeList],
    window: int = 60,
    tail_pct: float = 0.1
) -> pd.DataFrame:
    """
    Convenience function: returns correlation matrix as DataFrame.

    Returns DataFrame with strategies as both rows and columns,
    values = drawdown correlation (primary metric for portfolio).
    """
    engine = CorrelationEngine(window=window, tail_pct=tail_pct)
    matrix = engine.correlation_matrix(strategies)

    names = list(strategies.keys())
    data = np.zeros((len(names), len(names)))

    for i, name_a in enumerate(names):
        for j, name_b in enumerate(names):
            data[i, j] = matrix[name_a][name_b].drawdown_corr

    return pd.DataFrame(data, index=names, columns=names)


def compute_returns_correlation_matrix(
    strategies: dict[str, TradeList],
    window: int = 60
) -> pd.DataFrame:
    """Returns correlation matrix (Pearson of daily returns)."""
    engine = CorrelationEngine(window=window)
    matrix = engine.correlation_matrix(strategies)

    names = list(strategies.keys())
    data = np.zeros((len(names), len(names)))

    for i, name_a in enumerate(names):
        for j, name_b in enumerate(names):
            data[i, j] = matrix[name_a][name_b].returns_corr

    return pd.DataFrame(data, index=names, columns=names)


if __name__ == "__main__":
    # Quick test with synthetic data
    from dash.quant_dash.core.trade_schema import TradeList, Trade
    from datetime import datetime, timedelta
    import random

    random.seed(42)
    np.random.seed(42)

    def make_trades(name: str, base_return: float, noise: float, n_days: int = 100) -> TradeList:
        trades = []
        base_time = datetime(2024, 1, 1)
        for day in range(n_days):
            # 2-3 trades per day
            for t in range(random.randint(2, 4)):
                pnl = np.random.normal(base_return, noise)
                entry = base_time + timedelta(days=day, hours=random.randint(9, 15))
                exit = entry + timedelta(minutes=random.randint(30, 180))
                trades.append(Trade(
                    entry_time=entry, exit_time=exit,
                    symbol='EURUSD', direction='long' if random.random() > 0.5 else 'short',
                    entry_price=1.08, exit_price=1.08 + pnl/10000,
                    size=1.0, pnl=pnl, commission=7, swap=0, strategy=name
                ))
        return TradeList(trades)

    # Create correlated and uncorrelated strategies
    strat_a = make_trades("Trend_1h", 200, 400)      # Positive expectancy
    strat_b = make_trades("Trend_4h", 180, 380)      # Similar to A (high corr)
    strat_c = make_trades("MeanRev_15m", -50, 300)   # Different profile
    strat_d = make_trades("Breakout_30m", 100, 500)  # Different profile

    strategies = {
        "Trend_1h": strat_a,
        "Trend_4h": strat_b,
        "MeanRev_15m": strat_c,
        "Breakout_30m": strat_d,
    }

    engine = CorrelationEngine()

    print("Single pair (Trend_1h vs Trend_4h - should be high corr):")
    result = engine.compute(strat_a, strat_b, "Trend_1h", "Trend_4h")
    print(result.summary())
    print()

    print("Single pair (Trend_1h vs MeanRev_15m - should be low corr):")
    result = engine.compute(strat_a, strat_c, "Trend_1h", "MeanRev_15m")
    print(result.summary())
    print()

    print("Full portfolio report:")
    print(engine.portfolio_correlation_report(strategies))
    print()

    print("Diverse pairs (DD corr < 0.5):")
    pairs = engine.find_diverse_pairs(strategies)
    for a, b, r in pairs:
        print(f"  {a} + {b}: DD corr = {r.drawdown_corr:.3f}")