"""
Regime Detection — Identify market regime from price data or trade patterns.

Regimes:
- TREND: Strong directional movement (ADX > 25)
- CHOP: Range-bound, low directional movement (ADX < 20)
- VOLATILE: High volatility, large swings (ATR > 2x median)
- MIXED: Transitional/unclear
"""

from dataclasses import dataclass
from datetime import datetime, date, timedelta
from typing import Optional
from pathlib import Path
import numpy as np
import pandas as pd
import logging

logger = logging.getLogger(__name__)


@dataclass
class RegimeResult:
    """Result of regime detection."""
    regime: str                    # 'TREND', 'CHOP', 'VOLATILE', 'MIXED', 'UNKNOWN'
    confidence: float              # 0-1 confidence score
    adx: float                     # Average Directional Index
    atr_ratio: float               # Current ATR / median ATR
    directional_consistency: float # Fraction of days with same direction
    volatility_percentile: float   # Current vol percentile vs history
    details: dict                  # Additional metrics


class RegimeDetector:
    """
    Detects market regime from price data or trade characteristics.

    Usage:
        detector = RegimeDetector()

        # From OHLC price data (preferred)
        result = detector.detect_from_price(ohlc_df)

        # From trade P&L patterns (fallback)
        result = detector.detect_from_trades(trade_list)
    """

    def __init__(
        self,
        adx_period: int = 14,
        atr_period: int = 14,
        lookback_days: int = 60,
        trend_threshold: float = 25.0,
        chop_threshold: float = 20.0,
        volatile_atr_multiple: float = 2.0
    ):
        self.adx_period = adx_period
        self.atr_period = atr_period
        self.lookback_days = lookback_days
        self.trend_threshold = trend_threshold
        self.chop_threshold = chop_threshold
        self.volatile_atr_multiple = volatile_atr_multiple

    def detect_from_price(
        self,
        ohlc: pd.DataFrame,
        symbol: str = "UNKNOWN"
    ) -> RegimeResult:
        """
        Detect regime from OHLC price data.

        Args:
            ohlc: DataFrame with columns ['open', 'high', 'low', 'close'] and datetime index
            symbol: Symbol name for logging

        Returns:
            RegimeResult with regime classification
        """
        if len(ohlc) < self.adx_period + 10:
            return RegimeResult(
                regime='UNKNOWN',
                confidence=0.0,
                adx=0.0,
                atr_ratio=0.0,
                directional_consistency=0.0,
                volatility_percentile=0.0,
                details={'reason': 'Insufficient data'}
            )

        # Ensure we have required columns
        required = ['open', 'high', 'low', 'close']
        for col in required:
            if col not in ohlc.columns:
                # Try case variations
                for c in ohlc.columns:
                    if c.lower() == col:
                        ohlc[col] = ohlc[c]
                        break

        # Calculate ADX
        adx = self._calculate_adx(ohlc)
        current_adx = adx.iloc[-1] if len(adx) > 0 else 0

        # Calculate ATR ratio
        atr = self._calculate_atr(ohlc)
        current_atr = atr.iloc[-1] if len(atr) > 0 else 0
        median_atr = atr.rolling(self.lookback_days).median().iloc[-1] if len(atr) >= self.lookback_days else current_atr
        atr_ratio = current_atr / median_atr if median_atr > 0 else 1.0

        # Directional consistency
        returns = ohlc['close'].pct_change().dropna()
        directional = np.sum(np.diff(np.sign(returns)) == 0) / max(1, len(returns) - 1)

        # Volatility percentile
        vol = returns.rolling(20).std()
        current_vol = vol.iloc[-1] if len(vol) > 0 else 0
        vol_percentile = (vol < current_vol).mean() if len(vol) > 20 else 0.5

        # Classify regime
        regime, confidence = self._classify_regime(
            current_adx, atr_ratio, directional, vol_percentile
        )

        return RegimeResult(
            regime=regime,
            confidence=confidence,
            adx=float(current_adx),
            atr_ratio=float(atr_ratio),
            directional_consistency=float(directional),
            volatility_percentile=float(vol_percentile),
            details={
                'symbol': symbol,
                'adx_series': adx.tail(10).to_dict(),
                'atr_series': atr.tail(10).to_dict(),
                'returns_stats': {
                    'mean': float(returns.mean()),
                    'std': float(returns.std()),
                    'skew': float(returns.skew()),
                }
            }
        )

    def detect_from_trades(
        self,
        trades,
        lookback_days: int = 30
    ) -> RegimeResult:
        """
        Detect regime from trade P&L patterns (fallback when no price data).

        Args:
            trades: TradeList or list of trades with pnl and exit_time
            lookback_days: Days to look back for recent regime

        Returns:
            RegimeResult with regime classification
        """
        # Convert to TradeList if needed
        if hasattr(trades, 'trades'):
            trade_list = trades
        else:
            from dash.quant_dash.core.trade_schema import TradeList
            trade_list = TradeList(trades) if isinstance(trades, list) else trades

        if len(trade_list) < 10:
            return RegimeResult(
                regime='UNKNOWN',
                confidence=0.0,
                adx=0.0,
                atr_ratio=0.0,
                directional_consistency=0.0,
                volatility_percentile=0.0,
                details={'reason': 'Insufficient trades'}
            )

        # Get recent trades
        cutoff = datetime.now() - timedelta(days=lookback_days)
        recent = trade_list.filter(date_from=cutoff.strftime('%Y-%m-%d'))
        if len(recent) < 10:
            recent = trade_list

        # Daily P&L
        daily = recent.daily_pnl()
        if len(daily) < 5:
            return RegimeResult(
                regime='UNKNOWN',
                confidence=0.0,
                adx=0.0,
                atr_ratio=0.0,
                directional_consistency=0.0,
                volatility_percentile=0.0,
                details={'reason': 'Insufficient daily data'}
            )

        returns = daily.values

        # Proxy ADX from directional consistency
        directional = np.sum(np.diff(np.sign(returns)) == 0) / max(1, len(returns) - 1)
        proxy_adx = directional * 100  # Scale to ADX-like range

        # Volatility proxy
        vol = np.std(returns) / max(1e-6, np.mean(np.abs(returns)))
        median_vol = np.median([np.std(returns[max(0, i-20):i]) for i in range(20, len(returns))]) if len(returns) > 20 else vol
        atr_ratio = vol / max(1e-6, median_vol)

        # Volatility percentile
        if len(returns) > 20:
            rolling_vol = pd.Series(returns).rolling(20).std()
            vol_percentile = (rolling_vol < vol).mean()
        else:
            vol_percentile = 0.5

        # Classify
        regime, confidence = self._classify_regime(
            proxy_adx, atr_ratio, directional, vol_percentile
        )

        return RegimeResult(
            regime=regime,
            confidence=confidence,
            adx=float(proxy_adx),
            atr_ratio=float(atr_ratio),
            directional_consistency=float(directional),
            volatility_percentile=float(vol_percentile),
            details={
                'n_trades': len(recent),
                'n_days': len(daily),
                'win_rate': float((returns > 0).mean()),
                'avg_daily_pnl': float(returns.mean()),
                'std_daily_pnl': float(returns.std()),
            }
        )

    def _calculate_adx(self, ohlc: pd.DataFrame) -> pd.Series:
        """Calculate Average Directional Index (ADX)."""
        high = ohlc['high']
        low = ohlc['low']
        close = ohlc['close']

        # True Range
        tr1 = high - low
        tr2 = abs(high - close.shift(1))
        tr3 = abs(low - close.shift(1))
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)

        # Directional Movement
        up_move = high - high.shift(1)
        down_move = low.shift(1) - low

        plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0)
        minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0)

        # Smoothed TR and DM (Wilder's smoothing)
        atr = tr.ewm(alpha=1/self.atr_period, adjust=False).mean()
        plus_di = 100 * pd.Series(plus_dm, index=ohlc.index).ewm(alpha=1/self.adx_period, adjust=False).mean() / atr
        minus_di = 100 * pd.Series(minus_dm, index=ohlc.index).ewm(alpha=1/self.adx_period, adjust=False).mean() / atr

        # DX
        dx = 100 * abs(plus_di - minus_di) / (plus_di + minus_di)
        dx = dx.replace([np.inf, -np.inf], 0).fillna(0)

        # ADX
        adx = dx.ewm(alpha=1/self.adx_period, adjust=False).mean()

        return adx

    def _calculate_atr(self, ohlc: pd.DataFrame) -> pd.Series:
        """Calculate Average True Range (ATR)."""
        high = ohlc['high']
        low = ohlc['low']
        close = ohlc['close']

        tr1 = high - low
        tr2 = abs(high - close.shift(1))
        tr3 = abs(low - close.shift(1))
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)

        atr = tr.ewm(alpha=1/self.atr_period, adjust=False).mean()
        return atr

    def _classify_regime(
        self,
        adx: float,
        atr_ratio: float,
        directional: float,
        vol_percentile: float
    ) -> tuple[str, float]:
        """Classify regime based on indicators."""
        scores = {
            'TREND': 0.0,
            'CHOP': 0.0,
            'VOLATILE': 0.0,
            'MIXED': 0.0
        }

        # ADX-based scoring
        if adx >= self.trend_threshold:
            scores['TREND'] += (adx - self.trend_threshold) / 25.0
        elif adx <= self.chop_threshold:
            scores['CHOP'] += (self.chop_threshold - adx) / 20.0
        else:
            scores['MIXED'] += 1.0

        # Directional consistency
        if directional > 0.6:
            scores['TREND'] += directional
        elif directional < 0.4:
            scores['CHOP'] += (1 - directional)
        else:
            scores['MIXED'] += 1.0

        # Volatility
        if atr_ratio > self.volatile_atr_multiple:
            scores['VOLATILE'] += min(atr_ratio / self.volatile_atr_multiple, 3.0)
        elif atr_ratio < 0.5:
            scores['CHOP'] += 1.0

        # Volatility percentile
        if vol_percentile > 0.9:
            scores['VOLATILE'] += 1.0
        elif vol_percentile < 0.1:
            scores['CHOP'] += 0.5

        # Normalize and pick max
        total = sum(scores.values())
        if total > 0:
            for k in scores:
                scores[k] /= total

        regime = max(scores, key=scores.get)
        confidence = scores[regime]

        # Minimum confidence threshold
        if confidence < 0.3:
            regime = 'MIXED'
            confidence = max(confidence, 0.3)

        return regime, confidence

    def detect_regime_shift(
        self,
        current: RegimeResult,
        previous: RegimeResult
    ) -> Optional[dict]:
        """
        Detect if regime has shifted between two periods.

        Returns dict with shift details or None if no significant shift.
        """
        if current.regime == previous.regime:
            return None

        # Significant shifts
        shift_types = {
            ('TREND', 'CHOP'): 'TREND_TO_CHOP',
            ('CHOP', 'TREND'): 'CHOP_TO_TREND',
            ('TREND', 'VOLATILE'): 'TREND_TO_VOLATILE',
            ('VOLATILE', 'TREND'): 'VOLATILE_TO_TREND',
            ('CHOP', 'VOLATILE'): 'CHOP_TO_VOLATILE',
            ('VOLATILE', 'CHOP'): 'VOLATILE_TO_CHOP',
        }

        shift_key = (previous.regime, current.regime)
        shift_type = shift_types.get(shift_key, 'REGIME_CHANGE')

        return {
            'shift_type': shift_type,
            'from_regime': previous.regime,
            'to_regime': current.regime,
            'from_confidence': previous.confidence,
            'to_confidence': current.confidence,
            'adx_change': current.adx - previous.adx,
            'atr_ratio_change': current.atr_ratio - previous.atr_ratio,
            'severity': 'HIGH' if shift_type in ['TREND_TO_CHOP', 'CHOP_TO_TREND'] else 'MEDIUM'
        }


class MultiTimeframeRegimeDetector:
    """
    Detects regime across multiple timeframes for consensus.

    Useful for Gate 4 (Multi-Timeframe) validation.
    """

    def __init__(self, detector: RegimeDetector = None):
        self.detector = detector or RegimeDetector()

    def detect_consensus(
        self,
        price_data: dict[str, pd.DataFrame]  # {timeframe: OHLC DataFrame}
    ) -> dict:
        """
        Detect regime on each timeframe and check consistency.

        Args:
            price_data: Dict of timeframe -> OHLC DataFrame

        Returns:
            Dict with per-timeframe results and consensus
        """
        results = {}

        for tf, ohlc in price_data.items():
            results[tf] = self.detector.detect_from_price(ohlc)

        # Consensus: majority regime
        regimes = [r.regime for r in results.values()]
        regime_counts = pd.Series(regimes).value_counts()

        consensus = regime_counts.index[0] if len(regime_counts) > 0 else 'UNKNOWN'
        consensus_strength = regime_counts.iloc[0] / len(regimes) if len(regimes) > 0 else 0

        # Directional consistency check (Gate 4)
        # All timeframes should have same directional bias (all profitable or all losing)
        returns_by_tf = {}
        for tf, ohlc in price_data.items():
            ret = ohlc['close'].pct_change().dropna()
            returns_by_tf[tf] = ret.mean()

        signs = {tf: np.sign(v) for tf, v in returns_by_tf.items() if v != 0}
        directional_consistent = len(set(signs.values())) <= 1 if signs else False

        return {
            'timeframe_results': results,
            'consensus_regime': consensus,
            'consensus_strength': consensus_strength,
            'directional_consistent': directional_consistent,
            'mean_returns': returns_by_tf,
            'gate_4_pass': directional_consistent and consensus_strength > 0.5
        }


if __name__ == "__main__":
    # Test with synthetic data
    import random
    from datetime import datetime, timedelta

    random.seed(42)
    np.random.seed(42)

    # Create synthetic trending data
    dates = pd.date_range('2024-01-01', periods=100, freq='h')
    # Trending up with noise
    trend = np.linspace(100, 120, 100)
    noise = np.random.normal(0, 0.5, 100)
    close = trend + noise
    high = close + np.abs(np.random.normal(0, 0.3, 100))
    low = close - np.abs(np.random.normal(0, 0.3, 100))
    open_ = close + np.random.normal(0, 0.2, 100)

    ohlc_trend = pd.DataFrame({
        'open': open_,
        'high': high,
        'low': low,
        'close': close
    }, index=dates)

    # Create synthetic chop data
    close_chop = 100 + np.random.normal(0, 0.5, 100).cumsum() * 0.1
    high_chop = close_chop + np.abs(np.random.normal(0, 0.3, 100))
    low_chop = close_chop - np.abs(np.random.normal(0, 0.3, 100))
    open_chop = close_chop + np.random.normal(0, 0.2, 100)

    ohlc_chop = pd.DataFrame({
        'open': open_chop,
        'high': high_chop,
        'low': low_chop,
        'close': close_chop
    }, index=dates)

    # Create synthetic volatile data
    close_vol = 100 + np.random.normal(0, 2.0, 100).cumsum() * 0.05
    high_vol = close_vol + np.abs(np.random.normal(0, 1.0, 100))
    low_vol = close_vol - np.abs(np.random.normal(0, 1.0, 100))
    open_vol = close_vol + np.random.normal(0, 0.5, 100)

    ohlc_vol = pd.DataFrame({
        'open': open_vol,
        'high': high_vol,
        'low': low_vol,
        'close': close_vol
    }, index=dates)

    detector = RegimeDetector()

    print("=" * 60)
    print("REGIME DETECTION TEST")
    print("=" * 60)

    for name, ohlc in [("TRENDING", ohlc_trend), ("CHOPPY", ohlc_chop), ("VOLATILE", ohlc_vol)]:
        result = detector.detect_from_price(ohlc, name)
        print(f"\n{name}:")
        print(f"  Regime: {result.regime} (confidence: {result.confidence:.2f})")
        print(f"  ADX: {result.adx:.1f}")
        print(f"  ATR Ratio: {result.atr_ratio:.2f}")
        print(f"  Directional Consistency: {result.directional_consistency:.2f}")
        print(f"  Vol Percentile: {result.volatility_percentile:.2f}")

    # Multi-timeframe test
    print("\n" + "=" * 60)
    print("MULTI-TIMEFRAME CONSENSUS")
    print("=" * 60)

    mtf_detector = MultiTimeframeRegimeDetector(detector)
    price_data = {
        '15m': ohlc_trend.resample('15min').last().ffill().dropna(),
        '1h': ohlc_trend,
        '4h': ohlc_trend.resample('4h').last().ffill().dropna(),
    }
    consensus = mtf_detector.detect_consensus(price_data)
    print(f"Consensus: {consensus['consensus_regime']} ({consensus['consensus_strength']:.0%})")
    print(f"Directional Consistent: {consensus['directional_consistent']}")
    print(f"Gate 4 Pass: {consensus['gate_4_pass']}")