"""
Strategy Interface: Base interface for all strategies compatible with both
Vectorized and Prop-Compliant backtest engines.

Adapted from Rolex Bot's propfirm-Full/core/strategy_base.py and
Quant Dash's VectorizedStrategy.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Literal

import numpy as np
import pandas as pd


class SignalType(Enum):
    """Trade signal types."""
    BUY = "BUY"
    SELL = "SELL"
    CLOSE = "CLOSE"
    HOLD = "HOLD"


@dataclass
class Signal:
    """
    Trading signal returned by strategy.analyze().

    Used by PropCompliantEngine for bar-by-bar execution.
    """
    type: SignalType
    symbol: str
    stop_loss_pips: float | None = None
    take_profit_pips: float | None = None
    confidence: float = 0.5          # 0-1, used for scoring/selection
    reason: str = ""                 # Human-readable signal reason
    metadata: dict = field(default_factory=dict)  # Extra data (indicators, etc.)

    @classmethod
    def hold(cls, symbol: str, reason: str = "") -> Signal:
        return cls(type=SignalType.HOLD, symbol=symbol, reason=reason)

    @classmethod
    def buy(cls, symbol: str, sl_pips: float, tp_pips: float,
            confidence: float = 0.5, reason: str = "", **metadata) -> Signal:
        return cls(
            type=SignalType.BUY, symbol=symbol,
            stop_loss_pips=sl_pips, take_profit_pips=tp_pips,
            confidence=confidence, reason=reason, metadata=metadata
        )

    @classmethod
    def sell(cls, symbol: str, sl_pips: float, tp_pips: float,
             confidence: float = 0.5, reason: str = "", **metadata) -> Signal:
        return cls(
            type=SignalType.SELL, symbol=symbol,
            stop_loss_pips=sl_pips, take_profit_pips=tp_pips,
            confidence=confidence, reason=reason, metadata=metadata
        )

    @classmethod
    def close(cls, symbol: str, reason: str = "") -> Signal:
        return cls(type=SignalType.CLOSE, symbol=symbol, reason=reason)


class Strategy(ABC):
    """
    Base strategy interface for Prop-Compliant Engine.

    Every strategy must implement:
    - required_bars(): Minimum history needed
    - analyze(): Return Signal for current bar

    For Vectorized Engine, also implement:
    - generate_signals(): Return all signals at once (vectorized)
    """

    name: str = "base_strategy"
    params: dict = field(default_factory=dict)

    @abstractmethod
    def required_bars(self) -> int:
        """Minimum number of OHLCV bars of history needed to produce a signal."""
        ...

    @abstractmethod
    def analyze(self, df: pd.DataFrame, symbol: str) -> Signal:
        """
        Analyze current market state and return a signal.

        Args:
            df: OHLCV dataframe with DatetimeIndex, most recent bar LAST.
                Required columns: open, high, low, close, volume, spread (optional)
            symbol: Trading symbol (e.g., "EURUSD", "XAUUSD")

        Returns:
            Signal with type, SL/TP in pips, confidence, and metadata
        """
        ...

    # Optional: Vectorized interface for fast screening
    def generate_signals(self, data: pd.DataFrame, **kwargs) -> list[Signal]:
        """
        Vectorized signal generation (for fast screening).
        Default implementation falls back to bar-by-bar analyze().
        Override for performance.
        """
        signals = []
        min_bars = self.required_bars()

        for i in range(min_bars, len(data)):
            window = data.iloc[:i+1]
            signal = self.analyze(window, data.index.name or "UNKNOWN")
            if signal.type in (SignalType.BUY, SignalType.SELL):
                signal.metadata['bar_index'] = i
                signals.append(signal)

        return signals

    def get_params(self) -> dict:
        """Return strategy parameters for logging/optimization."""
        return {'name': self.name, **self.params}

    def __repr__(self):
        return f"{self.name}({self.get_params()})"


# ──────────────────────────────────────────────────────────────────────
# ADAPTER: VectorizedStrategy (Quant Dash) → Strategy (Prop Engine)
# ──────────────────────────────────────────────────────────────────────

class VectorizedStrategyAdapter(Strategy):
    """
    Adapter to use Quant Dash VectorizedStrategy in Prop-Compliant Engine.

    Quant Dash strategies generate all signals upfront via generate_signals().
    This adapter stores them and returns the appropriate one per bar.
    """

    def __init__(self, vectorized_strategy):
        self._vd_strategy = vectorized_strategy
        self.name = vectorized_strategy.name
        self.params = vectorized_strategy.get_params() if hasattr(vectorized_strategy, 'get_params') else {}
        self._signals_cache: list[Signal] = []
        self._signal_index = 0
        self._last_data_len = 0

    def required_bars(self) -> int:
        # Estimate from vectorized strategy params
        if hasattr(self._vd_strategy, 'params'):
            p = self._vd_strategy.params
            return max(p.get('slow_period', 50), p.get('entry_period', 50),
                      p.get('bb_period', 50), p.get('atr_period', 50), 30)
        return 50

    def analyze(self, df: pd.DataFrame, symbol: str) -> Signal:
        # Regenerate signals if data length changed
        if len(df) != self._last_data_len:
            self._signals_cache = self._vd_strategy.generate_signals(df, **getattr(self._vd_strategy, '_extra_signal_kwargs', {}))
            self._signal_index = 0
            self._last_data_len = len(df)

        # Find signal for current bar (last bar in df)
        current_time = df.index[-1]

        while self._signal_index < len(self._signals_cache):
            sig = self._signals_cache[self._signal_index]
            if sig.timestamp <= current_time:
                self._signal_index += 1
                if sig.timestamp == current_time:
                    return Signal(
                        type=SignalType.BUY if sig.direction == 'long' else SignalType.SELL,
                        symbol=sig.symbol,
                        stop_loss_pips=abs(sig.entry_price - sig.sl_price) / self._get_pip_size(sig.symbol),
                        take_profit_pips=abs(sig.tp_price - sig.entry_price) / self._get_pip_size(sig.symbol),
                        confidence=0.7,
                        reason=f"{self.name} vectorized signal",
                        metadata=sig.metadata
                    )
            else:
                break

        return Signal.hold(symbol)

    def _get_pip_size(self, symbol: str) -> float:
        """Get pip size for symbol."""
        if 'JPY' in symbol.upper():
            return 0.01
        return 0.0001

    def generate_signals(self, data: pd.DataFrame, **kwargs) -> list[Signal]:
        """Delegate to vectorized strategy."""
        vd_signals = self._vd_strategy.generate_signals(data, **kwargs)
        # Convert to Prop Engine Signal format
        signals = []
        for vs in vd_signals:
            signals.append(Signal(
                type=SignalType.BUY if vs.direction == 'long' else SignalType.SELL,
                symbol=vs.symbol,
                stop_loss_pips=abs(vs.entry_price - vs.sl_price) / self._get_pip_size(vs.symbol),
                take_profit_pips=abs(vs.tp_price - vs.entry_price) / self._get_pip_size(vs.symbol),
                confidence=0.7,
                reason=f"{self.name} vectorized",
                metadata=vs.metadata
            ))
        return signals


# ──────────────────────────────────────────────────────────────────────
# BUILT-IN PROP-COMPLIANT STRATEGIES (Portable)
# ──────────────────────────────────────────────────────────────────────

class MACrossoverPropStrategy(Strategy):
    """MA Crossover strategy for Prop-Compliant Engine (bar-by-bar)."""

    name = "MA_Crossover_Prop"

    def __init__(
        self,
        fast_period: int = 10,
        slow_period: int = 30,
        ma_type: Literal['SMA', 'EMA'] = 'EMA',
        sl_pips: float = 20,
        tp_pips: float = 40,
        risk_pct: float = 1.0,
        max_spread_pips: float = 30.0,
    ):
        self.params = {
            'fast_period': fast_period,
            'slow_period': slow_period,
            'ma_type': ma_type,
            'sl_pips': sl_pips,
            'tp_pips': tp_pips,
            'risk_pct': risk_pct,
            'max_spread_pips': max_spread_pips,
        }

    def required_bars(self) -> int:
        return self.params['slow_period'] + 5

    def analyze(self, df: pd.DataFrame, symbol: str) -> Signal:
        if len(df) < self.required_bars():
            return Signal.hold(symbol, "Insufficient bars")

        # Calculate MAs
        p = self.params
        close = df['close']

        if p['ma_type'] == 'EMA':
            fast_ma = close.ewm(span=p['fast_period'], adjust=False).mean()
            slow_ma = close.ewm(span=p['slow_period'], adjust=False).mean()
        else:
            fast_ma = close.rolling(p['fast_period']).mean()
            slow_ma = close.rolling(p['slow_period']).mean()

        # Current and previous
        fast_curr, fast_prev = fast_ma.iloc[-1], fast_ma.iloc[-2]
        slow_curr, slow_prev = slow_ma.iloc[-1], slow_ma.iloc[-2]

        # Check crossover
        cross_up = (fast_prev <= slow_prev) and (fast_curr > slow_curr)
        cross_down = (fast_prev >= slow_prev) and (fast_curr < slow_curr)

        # Spread filter
        spread_pips = df['spread'].iloc[-1] / self._get_pip_size(symbol)
        if spread_pips > p['max_spread_pips']:
            return Signal.hold(symbol, f"Spread too high: {spread_pips:.1f} pips")

        if cross_up:
            return Signal.buy(
                symbol=symbol,
                sl_pips=p['sl_pips'],
                tp_pips=p['tp_pips'],
                reason=f"EMA cross up: {fast_curr:.5f} > {slow_curr:.5f}",
                fast_ma=fast_curr, slow_ma=slow_curr
            )
        elif cross_down:
            return Signal.sell(
                symbol=symbol,
                sl_pips=p['sl_pips'],
                tp_pips=p['tp_pips'],
                reason=f"EMA cross down: {fast_curr:.5f} < {slow_curr:.5f}",
                fast_ma=fast_curr, slow_ma=slow_curr
            )

        return Signal.hold(symbol)

    def _get_pip_size(self, symbol: str) -> float:
        if 'JPY' in symbol.upper():
            return 0.01
        return 0.0001


class DonchianBreakoutPropStrategy(Strategy):
    """Donchian Channel Breakout with ADX filter for Prop-Compliant Engine."""

    name = "Donchian_Breakout_Prop"

    def __init__(
        self,
        entry_period: int = 20,
        exit_period: int = 10,
        atr_period: int = 14,
        atr_mult_sl: float = 2.0,
        atr_mult_tp: float = 3.0,
        risk_pct: float = 1.0,
        adx_period: int = 14,
        adx_threshold: float = 25.0,
    ):
        self.params = {
            'entry_period': entry_period,
            'exit_period': exit_period,
            'atr_period': atr_period,
            'atr_mult_sl': atr_mult_sl,
            'atr_mult_tp': atr_mult_tp,
            'risk_pct': risk_pct,
            'adx_period': adx_period,
            'adx_threshold': adx_threshold,
        }

    def required_bars(self) -> int:
        return max(self.params['entry_period'], self.params['adx_period']) + 5

    def analyze(self, df: pd.DataFrame, symbol: str) -> Signal:
        if len(df) < self.required_bars():
            return Signal.hold(symbol, "Insufficient bars")

        p = self.params
        high, low, close = df['high'], df['low'], df['close']

        # Donchian channels
        upper = high.rolling(p['entry_period']).max()
        lower = low.rolling(p['entry_period']).min()

        # ATR
        tr = self._true_range(high, low, close)
        atr = tr.ewm(span=p['atr_period'], adjust=False).mean()

        # ADX
        plus_dm = high.diff()
        minus_dm = -low.diff()
        plus_dm[plus_dm < 0] = 0
        minus_dm[minus_dm < 0] = 0
        plus_di = 100 * plus_dm.ewm(span=p['adx_period'], adjust=False).mean() / atr
        minus_di = 100 * minus_dm.ewm(span=p['adx_period'], adjust=False).mean() / atr
        dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di)
        adx = dx.ewm(span=p['adx_period'], adjust=False).mean()

        # Current values
        close_curr = close.iloc[-1]
        upper_prev = upper.iloc[-2]
        lower_prev = lower.iloc[-2]
        atr_curr = atr.iloc[-1]
        adx_curr = adx.iloc[-1]
        plus_di_curr = plus_di.iloc[-1]
        minus_di_curr = minus_di.iloc[-1]

        trend_up = (plus_di_curr > minus_di_curr) and (adx_curr > p['adx_threshold'])
        trend_down = (minus_di_curr > plus_di_curr) and (adx_curr > p['adx_threshold'])

        long_break = (close_curr > upper_prev) and trend_up
        short_break = (close_curr < lower_prev) and trend_down

        sl_pips = p['atr_mult_sl'] * atr_curr / self._get_pip_size(symbol)
        tp_pips = p['atr_mult_tp'] * atr_curr / self._get_pip_size(symbol)

        if long_break:
            return Signal.buy(
                symbol=symbol,
                sl_pips=sl_pips,
                tp_pips=tp_pips,
                reason=f"Donchian break up: {close_curr:.5f} > {upper_prev:.5f} (ADX={adx_curr:.1f})",
                atr=atr_curr, adx=adx_curr, upper=upper_prev
            )
        elif short_break:
            return Signal.sell(
                symbol=symbol,
                sl_pips=sl_pips,
                tp_pips=tp_pips,
                reason=f"Donchian break down: {close_curr:.5f} < {lower_prev:.5f} (ADX={adx_curr:.1f})",
                atr=atr_curr, adx=adx_curr, lower=lower_prev
            )

        return Signal.hold(symbol)

    def _true_range(self, high: pd.Series, low: pd.Series, close: pd.Series) -> pd.Series:
        hl = high - low
        hc = (high - close.shift()).abs()
        lc = (low - close.shift()).abs()
        return pd.concat([hl, hc, lc], axis=1).max(axis=1)

    def _get_pip_size(self, symbol: str) -> float:
        if 'JPY' in symbol.upper():
            return 0.01
        return 0.0001


class SessionOpeningRangeBreakoutPropStrategy(Strategy):
    """
    Session Opening Range Breakout for Prop-Compliant Engine.

    Defines a range from the first N bars after a session opens (e.g., London 07:00 UTC),
    then trades the FIRST breakout of that range within a fixed session window.
    Avoids overnight/illiquid hours — useful for firms restricting weekend holding.

    Ported from Rolex Bot's SessionOpeningRangeBreakout.
    """

    name = "Session_ORB_Prop"

    def __init__(
        self,
        session_start_hour_utc: int = 7,       # London open
        range_bars: int = 4,                    # 4 x 15min = 1 hour range
        session_length_hours: int = 6,          # Trade first 6 hours of session
        bar_minutes: int = 15,                  # Bar timeframe in minutes
        sl_pips: float = 20,
        tp_pips: float = 40,
    ):
        self.params = {
            'session_start_hour_utc': session_start_hour_utc,
            'range_bars': range_bars,
            'session_length_hours': session_length_hours,
            'bar_minutes': bar_minutes,
            'sl_pips': sl_pips,
            'tp_pips': tp_pips,
        }

    def required_bars(self) -> int:
        return self.params['range_bars'] + 20

    def analyze(self, df: pd.DataFrame, symbol: str) -> Signal:
        if len(df) < self.required_bars():
            return Signal.hold(symbol, "Insufficient bars")

        p = self.params
        now = df.index[-1]  # DatetimeIndex (UTC)

        # Session open/close times for today
        session_open = now.replace(hour=p['session_start_hour_utc'], minute=0, second=0, microsecond=0)
        session_close = session_open + pd.Timedelta(hours=p['session_length_hours'])

        if not (session_open <= now <= session_close):
            return Signal.hold(symbol, f"Outside session window ({session_open.hour:02d}-{session_close.hour:02d} UTC)")

        # Opening range end time
        range_end = session_open + pd.Timedelta(minutes=p['bar_minutes'] * p['range_bars'])

        # Get range bars
        range_mask = (df.index >= session_open) & (df.index < range_end)
        range_df = df[range_mask]

        if len(range_df) < p['range_bars']:
            return Signal.hold(symbol, "Opening range not yet formed")

        range_high = range_df['high'].max()
        range_low = range_df['low'].min()
        price = df['close'].iloc[-1]

        # Only take FIRST breakout after range forms
        post_range_mask = (df.index >= range_end) & (df.index <= now)
        post_range = df[post_range_mask]

        if len(post_range) > 1:
            already_broke_up = (post_range['high'].iloc[:-1] > range_high).any()
            already_broke_down = (post_range['low'].iloc[:-1] < range_low).any()
        else:
            already_broke_up = False
            already_broke_down = False

        if price > range_high and not already_broke_up:
            return Signal.buy(
                symbol=symbol,
                sl_pips=p['sl_pips'],
                tp_pips=p['tp_pips'],
                confidence=0.55,
                reason=f"ORB breakout UP: {price:.5f} > {range_high:.5f} (session {session_open.hour:02d}UTC)"
            )
        if price < range_low and not already_broke_down:
            return Signal.sell(
                symbol=symbol,
                sl_pips=p['sl_pips'],
                tp_pips=p['tp_pips'],
                confidence=0.55,
                reason=f"ORB breakout DOWN: {price:.5f} < {range_low:.5f} (session {session_open.hour:02d}UTC)"
            )

        return Signal.hold(symbol, f"Inside ORB range: {range_low:.5f} - {range_high:.5f}")


class EMACrossoverADXPropStrategy(Strategy):
    """
    EMA Crossover with ADX Trend Filter for Prop-Compliant Engine.

    EMA fast/slow crossover with ADX confirming trend strength.
    Only trades in direction of strong trend (ADX > threshold).

    Ported from Rolex Bot's EMACrossoverTrend.
    """

    name = "EMA_ADX_Trend_Prop"

    def __init__(
        self,
        fast_period: int = 20,
        slow_period: int = 50,
        adx_period: int = 14,
        adx_threshold: float = 25.0,
        sl_pips: float = 30,
        tp_pips: float = 60,
    ):
        self.params = {
            'fast_period': fast_period,
            'slow_period': slow_period,
            'adx_period': adx_period,
            'adx_threshold': adx_threshold,
            'sl_pips': sl_pips,
            'tp_pips': tp_pips,
        }

    def required_bars(self) -> int:
        return max(self.params['slow_period'], self.params['adx_period']) + 10

    def _calculate_adx(self, high: pd.Series, low: pd.Series, close: pd.Series, period: int) -> pd.Series:
        """Calculate ADX using Wilder's smoothing."""
        plus_dm = high.diff().clip(lower=0)
        minus_dm = (-low.diff()).clip(lower=0)
        tr = pd.concat([
            high - low,
            (high - close.shift()).abs(),
            (low - close.shift()).abs()
        ], axis=1).max(axis=1)

        atr = tr.rolling(period).mean()  # Simple mean for ADX components
        plus_di = 100 * (plus_dm.rolling(period).mean() / atr)
        minus_di = 100 * (minus_dm.rolling(period).mean() / atr)
        dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
        return dx.rolling(period).mean()

    def analyze(self, df: pd.DataFrame, symbol: str) -> Signal:
        if len(df) < self.required_bars():
            return Signal.hold(symbol, "Insufficient bars")

        p = self.params
        close = df['close']
        high = df['high']
        low = df['low']

        # EMAs
        ema_fast = close.ewm(span=p['fast_period'], adjust=False).mean()
        ema_slow = close.ewm(span=p['slow_period'], adjust=False).mean()

        # ADX
        adx = self._calculate_adx(high, low, close, p['adx_period'])

        # Current values
        adx_curr = adx.iloc[-1]
        ema_fast_curr = ema_fast.iloc[-1]
        ema_fast_prev = ema_fast.iloc[-2]
        ema_slow_curr = ema_slow.iloc[-1]
        ema_slow_prev = ema_slow.iloc[-2]

        trending = adx_curr > p['adx_threshold']
        bullish_cross = (ema_fast_prev <= ema_slow_prev) and (ema_fast_curr > ema_slow_curr)
        bearish_cross = (ema_fast_prev >= ema_slow_prev) and (ema_fast_curr < ema_slow_curr)

        if trending and bullish_cross:
            # Confidence scaled by ADX (capped at 1.0)
            confidence = min(1.0, adx_curr / 50.0)
            return Signal.buy(
                symbol=symbol,
                sl_pips=p['sl_pips'],
                tp_pips=p['tp_pips'],
                confidence=confidence,
                reason=f"EMA bullish cross + trend (ADX={adx_curr:.1f})",
                adx=adx_curr, ema_fast=ema_fast_curr, ema_slow=ema_slow_curr
            )
        if trending and bearish_cross:
            confidence = min(1.0, adx_curr / 50.0)
            return Signal.sell(
                symbol=symbol,
                sl_pips=p['sl_pips'],
                tp_pips=p['tp_pips'],
                confidence=confidence,
                reason=f"EMA bearish cross + trend (ADX={adx_curr:.1f})",
                adx=adx_curr, ema_fast=ema_fast_curr, ema_slow=ema_slow_curr
            )

        return Signal.hold(symbol, f"No trend signal (ADX={adx_curr:.1f})")


# ──────────────────────────────────────────────────────────────────────
# P1 STRATEGIES (Ported from Rolex Bot)
# ──────────────────────────────────────────────────────────────────────

class Fib0000V3PropStrategy(Strategy):
    """
    Fibonacci 00:00 V3 Strategy for Prop-Compliant Engine.

    UTC-4 fixed timezone, XAUUSD M1, minor Fib zone only (-2.0 to -2.5).
    Confirmation candle close entry, one play per UTC-4 day.
    10-pip buffer, 4R defaults.

    Fitted filters:
    1) Entry by 01:59 UTC-4
    2) Confirmation within 2 zone-overlap candles
    3) Skip rallies with normalized 00:00 size strictly between 0.04%-0.06%

    Ported from Rolex Bot's BRAINSTORM_FIB_V3_MT5_FITTED.
    """

    name = "Fib_0000_V3_Prop"

    def __init__(
        self,
        buffer_pips: float = 10.0,
        rr: float = 4.0,
        risk_pct: float = 0.25,
        slippage_pips: float = 0.0,
        commission_per_lot_side: float = 0.0,
        entry_window_end_minute: int = 119,  # 01:59 UTC-4
        max_zone_overlap_bars: int = 2,
        dead_band_low_pct: float = 0.04,
        dead_band_high_pct: float = 0.06,
        fib_near: float = -2.0,
        fib_far: float = -2.5,
        timezone_offset_hours: int = -4,  # UTC-4
    ):
        self.params = {
            'buffer_pips': buffer_pips,
            'rr': rr,
            'risk_pct': risk_pct,
            'slippage_pips': slippage_pips,
            'commission_per_lot_side': commission_per_lot_side,
            'entry_window_end_minute': entry_window_end_minute,
            'max_zone_overlap_bars': max_zone_overlap_bars,
            'dead_band_low_pct': dead_band_low_pct,
            'dead_band_high_pct': dead_band_high_pct,
            'fib_near': fib_near,
            'fib_far': fib_far,
            'timezone_offset_hours': timezone_offset_hours,
        }
        # State for tracking daily setup
        self._daily_state: dict = {}

    def required_bars(self) -> int:
        # Need enough bars for rally detection (00:00-02:00 UTC-4 = ~120 M1 bars)
        # plus some history for ATR if needed
        return 500

    def _get_local_time(self, utc_time: pd.Timestamp) -> pd.Timestamp:
        """Convert UTC to local time (UTC-4)."""
        return utc_time + pd.Timedelta(hours=self.params['timezone_offset_hours'])

    def _get_local_date(self, utc_time: pd.Timestamp) -> pd.Timestamp:
        """Get local date from UTC time."""
        return self._get_local_time(utc_time).date()

    def _get_local_hour_minute(self, utc_time: pd.Timestamp) -> tuple:
        """Get local hour and minute from UTC time."""
        local = self._get_local_time(utc_time)
        return local.hour, local.minute

    def _candle_color(self, open_price: float, close_price: float) -> int:
        if close_price > open_price:
            return 1
        if close_price < open_price:
            return -1
        return 0

    def _engulfed(self, so, sc, sh, sl, oo, oc, oh, ol, mode="body") -> bool:
        if mode == "range":
            return sh >= oh and sl <= ol
        successor_hi = max(so, sc)
        successor_lo = min(so, sc)
        opposite_hi = max(oo, oc)
        opposite_lo = min(oo, oc)
        return successor_hi >= opposite_hi and successor_lo <= opposite_lo

    def _detect_rally(self, df: pd.DataFrame) -> dict | None:
        """
        Detect the 00:00 UTC-4 rally and compute Fib levels.
        Returns rally dict with fib0, fib1, direction, confirm_idx, etc.
        """
        p = self.params
        n = len(df)
        if n < 120:
            return None

        # Get local times for all bars
        local_times = df.index.to_series().apply(self._get_local_time)
        hours = local_times.dt.hour.values
        minutes = local_times.dt.minute.values

        # Find 00:00 UTC-4 bars
        starts = np.flatnonzero((hours == 0) & (minutes == 0))
        if len(starts) == 0:
            return None

        s = int(starts[0])
        o = df['open'].values
        h = df['high'].values
        l = df['low'].values
        c = df['close'].values

        direction = self._candle_color(o[s], c[s])
        if direction == 0:
            return None

        included = [s]
        j = s + 1
        confirm_idx = None
        ignored = 0
        engulf_mode = "body"

        while j < n:
            col = self._candle_color(o[j], c[j])

            if col == direction:
                included.append(j)
                j += 1
                continue

            if col == 0:
                confirm_idx = j
                break

            if j + 1 < n:
                nxt = self._candle_color(o[j + 1], c[j + 1])
                if nxt == direction and self._engulfed(
                    o[j + 1], c[j + 1], h[j + 1], l[j + 1],
                    o[j], c[j], h[j], l[j],
                    engulf_mode,
                ):
                    ignored += 1
                    included.append(j + 1)
                    j += 2
                    continue

                confirm_idx = j + 1
                break

            confirm_idx = j
            break

        if confirm_idx is None:
            return None

        idx = np.asarray(included, dtype=int)

        if direction == 1:
            fib0 = float(np.min(l[idx]))
            fib1 = float(np.max(h[idx]))
            direction_name = "BULLISH"
        else:
            fib0 = float(np.max(h[idx]))
            fib1 = float(np.min(l[idx]))
            direction_name = "BEARISH"

        if fib0 == fib1:
            return None

        midpoint = (fib0 + fib1) / 2.0
        rally_range = abs(fib1 - fib0)
        rally_range_pct = rally_range / midpoint * 100.0 if midpoint else 0.0

        return {
            "direction": direction_name,
            "sign": direction,
            "fib0": fib0,
            "fib1": fib1,
            "confirm_idx": int(confirm_idx),
            "rally_start_time": str(local_times.iloc[s]),
            "rally_end_time": str(local_times.iloc[included[-1]]),
            "included_bars": len(included),
            "ignored_engulfed_opposite": ignored,
            "rally_range": rally_range,
            "rally_range_pct": rally_range_pct,
            "midpoint": midpoint,
        }

    def _minor_zone(self, rally: dict) -> dict:
        """Compute minor Fib zone (-2.0 to -2.5)."""
        p = self.params
        near = rally['fib0'] + p['fib_near'] * (rally['fib1'] - rally['fib0'])
        far = rally['fib0'] + p['fib_far'] * (rally['fib1'] - rally['fib0'])
        zone_low, zone_high = sorted((near, far))

        return {
            "near": near,
            "far": far,
            "zone_low": zone_low,
            "zone_high": zone_high,
            "side": "BUY" if rally["sign"] == 1 else "SELL",
        }

    def _rally_regime_allowed(self, rally_range_pct: float) -> bool:
        """Check if rally size passes dead band filter."""
        p = self.params
        # Allow <= low OR >= high; reject the middle "dead band"
        return rally_range_pct <= p['dead_band_low_pct'] or rally_range_pct >= p['dead_band_high_pct']

    def _get_pip_size(self, symbol: str) -> float:
        if 'JPY' in symbol.upper() or 'XAU' in symbol.upper() or 'XAG' in symbol.upper():
            return 0.01
        return 0.0001

    def analyze(self, df: pd.DataFrame, symbol: str) -> Signal:
        if len(df) < self.required_bars():
            return Signal.hold(symbol, "Insufficient bars")

        p = self.params
        current_time = df.index[-1]
        current_date = self._get_local_date(current_time)
        current_hour, current_minute = self._get_local_hour_minute(current_time)
        minute_of_day = current_hour * 60 + current_minute

        # Initialize daily state
        if current_date not in self._daily_state:
            self._daily_state[current_date] = {
                'rally': None,
                'zone': None,
                'spent': False,
                'active_trade': None,
                'overlap_count': 0,
                'rejected_slow': False,
                'rejected_geometry': False,
            }

        day_state = self._daily_state[current_date]

        # Detect rally at 00:00 UTC-4 if not already done
        if day_state['rally'] is None and current_hour == 0 and current_minute == 0:
            rally = self._detect_rally(df)
            if rally is not None:
                # Check dead band filter
                if self._rally_regime_allowed(rally['rally_range_pct']):
                    day_state['rally'] = rally
                    day_state['zone'] = self._minor_zone(rally)
                else:
                    return Signal.hold(symbol, f"Rally dead band reject: {rally['rally_range_pct']:.3f}%")

        # No valid rally today
        if day_state['rally'] is None or day_state['zone'] is None:
            return Signal.hold(symbol, "No valid rally/zone today")

        # Check if already spent (trade taken or rejected)
        if day_state['spent']:
            return Signal.hold(symbol, "Daily setup spent")

        # Check entry window cutoff (02:00 UTC-4)
        if minute_of_day > p['entry_window_end_minute']:
            day_state['spent'] = True
            return Signal.hold(symbol, "Entry window closed")

        # Check for zone overlap
        zone = day_state['zone']
        current_low = df['low'].iloc[-1]
        current_high = df['high'].iloc[-1]
        current_close = df['close'].iloc[-1]
        current_open = df['open'].iloc[-1]

        overlap = current_low <= zone['zone_high'] and current_high >= zone['zone_low']

        if not overlap:
            return Signal.hold(symbol, "Price not in zone")

        day_state['overlap_count'] += 1

        # Fast confirmation rule: must confirm within max_zone_overlap_bars
        if day_state['overlap_count'] > p['max_zone_overlap_bars']:
            day_state['spent'] = True
            day_state['rejected_slow'] = True
            return Signal.hold(symbol, f"Slow confirmation reject (> {p['max_zone_overlap_bars']} overlap bars)")

        # Check candle color matches zone side
        candle_col = self._candle_color(current_open, current_close)
        correct_color = (zone['side'] == 'BUY' and candle_col == 1) or (zone['side'] == 'SELL' and candle_col == -1)

        if not correct_color:
            return Signal.hold(symbol, f"Wrong candle color for {zone['side']}")

        # Calculate entry, stop, target
        pip_size = self._get_pip_size(symbol)
        entry = float(current_close)
        slippage = p['slippage_pips'] * pip_size
        entry += slippage if zone['side'] == 'BUY' else -slippage

        buffer_price = p['buffer_pips'] * pip_size

        if zone['side'] == 'BUY':
            stop = zone['zone_low'] - buffer_price
        else:
            stop = zone['zone_high'] + buffer_price

        # Validate geometry
        valid_geometry = (zone['side'] == 'BUY' and stop < entry) or (zone['side'] == 'SELL' and stop > entry)

        if not valid_geometry:
            day_state['spent'] = True
            day_state['rejected_geometry'] = True
            return Signal.hold(symbol, "Invalid geometry (stop beyond entry)")

        risk_distance = abs(entry - stop)
        target = entry + risk_distance * p['rr'] if zone['side'] == 'BUY' else entry - risk_distance * p['rr']

        # Mark as spent
        day_state['spent'] = True
        day_state['active_trade'] = {
            'entry': entry,
            'stop': stop,
            'target': target,
            'side': zone['side'],
            'entry_time': current_time,
        }

        # Return signal
        sl_pips = risk_distance / pip_size
        tp_pips = risk_distance * p['rr'] / pip_size

        if zone['side'] == 'BUY':
            return Signal.buy(
                symbol=symbol,
                sl_pips=sl_pips,
                tp_pips=tp_pips,
                confidence=0.7,
                reason=f"Fib V3 BUY: zone {zone['zone_low']:.5f}-{zone['zone_high']:.5f}, rally {day_state['rally']['direction']}",
                rally_range_pct=day_state['rally']['rally_range_pct'],
                zone_low=zone['zone_low'],
                zone_high=zone['zone_high'],
            )
        else:
            return Signal.sell(
                symbol=symbol,
                sl_pips=sl_pips,
                tp_pips=tp_pips,
                confidence=0.7,
                reason=f"Fib V3 SELL: zone {zone['zone_low']:.5f}-{zone['zone_high']:.5f}, rally {day_state['rally']['direction']}",
                rally_range_pct=day_state['rally']['rally_range_pct'],
                zone_low=zone['zone_low'],
                zone_high=zone['zone_high'],
            )


class OTESMCPropStrategy(Strategy):
    """
    OTE SMC Strategy for Prop-Compliant Engine.

    SMC POI + Fibonacci OTE (Optimal Trade Entry).
    Confirmed pivots, trend bias from structure breaks.
    Fib overlap check for OTE zones (0.5-0.2 ATR for bull, -0.5 to -0.2 ATR for bear).
    Entry at zone midpoint on touch.
    SL buffer = atr * sl_buffer_atr.
    Trailing stop to 1R (move stop to entry + 0.01*ATR).
    Structural POI invalidation on close beyond zone.

    Ported from Rolex Bot's engine_6_ote_smc.py.
    """

    name = "OTE_SMC_Prop"

    def __init__(
        self,
        swing_len: int = 3,
        atr_period: int = 14,
        fib_ote_low: float = 0.2,
        fib_ote_high: float = 0.5,
        rr: float = 2.0,
        sl_buffer_atr: float = 1.0,
        risk_pct: float = 1.0,
        max_pois: int = 5,
        max_dd_halt_pct: float = 10.0,
    ):
        self.params = {
            'swing_len': swing_len,
            'atr_period': atr_period,
            'fib_ote_low': fib_ote_low,
            'fib_ote_high': fib_ote_high,
            'rr': rr,
            'sl_buffer_atr': sl_buffer_atr,
            'risk_pct': risk_pct,
            'max_pois': max_pois,
            'max_dd_halt_pct': max_dd_halt_pct,
        }
        # State
        self._last_sh = None
        self._last_sl = None
        self._trend_bias = 0
        self._pois: list = []
        self._trailing_activated = False

    def required_bars(self) -> int:
        return max(self.params['swing_len'], self.params['atr_period']) * 2 + 50

    def _confirmed_pivots(self, high: pd.Series, low: pd.Series, left: int, right: int) -> tuple:
        """Calculate confirmed pivot highs and lows."""
        hi = high.to_numpy()
        lo = low.to_numpy()
        ph = np.full(len(hi), np.nan)
        pl = np.full(len(lo), np.nan)
        for i in range(left, len(hi) - right):
            if hi[i] == np.max(hi[i-left:i+right+1]):
                ph[i] = hi[i]
            if lo[i] == np.min(lo[i-left:i+right+1]):
                pl[i] = lo[i]
        return pd.Series(ph, index=high.index), pd.Series(pl, index=low.index)

    def _atr(self, df: pd.DataFrame, n: int) -> pd.Series:
        h, l, c = df['high'], df['low'], df['close']
        prev = c.shift(1)
        tr = pd.concat([(h-l), (h-prev).abs(), (l-prev).abs()], axis=1).max(axis=1)
        return tr.rolling(n).mean()

    def _fib_overlap(self, zone_bot, zone_top, origin, end, side, lo, hi) -> bool:
        """Check if Fib OTE zone overlaps with POI zone."""
        rng = abs(end - origin)
        if side == 1:  # Bullish
            ote_top = end - rng * lo
            ote_bot = end - rng * hi
        else:  # Bearish
            ote_bot = end + rng * lo
            ote_top = end + rng * hi
        return zone_top >= ote_bot and zone_bot <= ote_top

    def _get_pip_size(self, symbol: str) -> float:
        if 'JPY' in symbol.upper() or 'XAU' in symbol.upper() or 'XAG' in symbol.upper():
            return 0.01
        return 0.0001

    def analyze(self, df: pd.DataFrame, symbol: str) -> Signal:
        if len(df) < self.required_bars():
            return Signal.hold(symbol, "Insufficient bars")

        p = self.params
        i = len(df) - 1  # Current bar index

        # Calculate ATR
        atr_series = self._atr(df, p['atr_period'])
        if pd.isna(atr_series.iloc[-1]):
            return Signal.hold(symbol, "ATR not ready")
        atrv = float(atr_series.iloc[-1])

        # Calculate confirmed pivots
        ph, pl = self._confirmed_pivots(df['high'], df['low'], p['swing_len'], p['swing_len'])

        # Update swing high/low
        if not pd.isna(ph.iloc[-1]):
            self._last_sh = float(ph.iloc[-1])
        if not pd.isna(pl.iloc[-1]):
            self._last_sl = float(pl.iloc[-1])

        close = float(df['close'].iloc[-1])
        bull = bear = False

        # Structure break detection
        if self._last_sh is not None and close > self._last_sh:
            bull = self._trend_bias >= 0
            self._trend_bias = 1
        if self._last_sl is not None and close < self._last_sl:
            bear = self._trend_bias <= 0
            self._trend_bias = -1

        # Create POIs on structure breaks with Fib OTE overlap
        if bull and self._last_sl is not None and self._last_sh is not None:
            origin = self._last_sl
            end = self._last_sh
            top = origin + atrv * 0.5
            bot = origin - atrv * 0.2
            if self._fib_overlap(bot, top, origin, end, 1, p['fib_ote_low'], p['fib_ote_high']):
                if len(self._pois) >= p['max_pois']:
                    self._pois.pop(0)
                self._pois.append({
                    'side': 1,
                    'top': top,
                    'bot': bot,
                    'origin': origin,
                    'end': end,
                    'valid': True,
                })

        if bear and self._last_sh is not None and self._last_sl is not None:
            origin = self._last_sh
            end = self._last_sl
            bot = origin - atrv * 0.5
            top = origin + atrv * 0.2
            if self._fib_overlap(bot, top, origin, end, -1, p['fib_ote_low'], p['fib_ote_high']):
                if len(self._pois) >= p['max_pois']:
                    self._pois.pop(0)
                self._pois.append({
                    'side': -1,
                    'top': top,
                    'bot': bot,
                    'origin': origin,
                    'end': end,
                    'valid': True,
                })

        # Check for entry on POI touch
        current_high = float(df['high'].iloc[-1])
        current_low = float(df['low'].iloc[-1])

        for poi in self._pois:
            if not poi['valid']:
                continue

            # Check if price touched the POI zone
            touched = current_low <= poi['top'] and current_high >= poi['bot']
            if not touched:
                continue

            # Invalidate POI after touch
            poi['valid'] = False

            # Entry at zone midpoint
            entry = poi['bot'] + (poi['top'] - poi['bot']) * 0.5
            slbuf = atrv * p['sl_buffer_atr']

            if poi['side'] == 1:  # LONG
                stop = poi['bot'] - slbuf
                risk = entry - stop
                target = entry + risk * p['rr']
                if risk > 0:
                    # Check drawdown halt (will be enforced by engine)
                    sl_pips = risk / self._get_pip_size(symbol)
                    tp_pips = risk * p['rr'] / self._get_pip_size(symbol)
                    self._trailing_activated = False
                    return Signal.buy(
                        symbol=symbol,
                        sl_pips=sl_pips,
                        tp_pips=tp_pips,
                        confidence=0.7,
                        reason=f"OTE SMC LONG: POI touch at midpoint {entry:.5f}",
                        poi_top=poi['top'], poi_bot=poi['bot'], atr=atrv,
                    )
            else:  # SHORT
                stop = poi['top'] + slbuf
                risk = stop - entry
                target = entry - risk * p['rr']
                if risk > 0:
                    sl_pips = risk / self._get_pip_size(symbol)
                    tp_pips = risk * p['rr'] / self._get_pip_size(symbol)
                    self._trailing_activated = False
                    return Signal.sell(
                        symbol=symbol,
                        sl_pips=sl_pips,
                        tp_pips=tp_pips,
                        confidence=0.7,
                        reason=f"OTE SMC SHORT: POI touch at midpoint {entry:.5f}",
                        poi_top=poi['top'], poi_bot=poi['bot'], atr=atrv,
                    )

        # Structural POI invalidation: close beyond zone
        for poi in self._pois:
            if not poi['valid']:
                continue
            if poi['side'] == 1 and close < poi['bot']:
                poi['valid'] = False
            if poi['side'] == -1 and close > poi['top']:
                poi['valid'] = False

        return Signal.hold(symbol, f"No POI touch (trend_bias={self._trend_bias}, POIs={len([p for p in self._pois if p['valid']])})")


# ──────────────────────────────────────────────────────────────────────
# P2 STRATEGIES (Ported from Rolex Bot)
# ──────────────────────────────────────────────────────────────────────

class RSIBollingerReversionPropStrategy(Strategy):
    """
    RSI + Bollinger Bands Mean Reversion for Prop-Compliant Engine.

    Buys oversold at lower band, sells overbought at upper band.
    Confidence scales with RSI extremity.

    Ported from Rolex Bot's RSIBollingerReversion (mean_reversion.py).
    """

    name = "RSI_BB_Reversion_Prop"

    def __init__(
        self,
        rsi_period: int = 14,
        bb_period: int = 20,
        bb_std: float = 2.0,
        rsi_oversold: float = 30.0,
        rsi_overbought: float = 70.0,
        sl_pips: float = 20,
        tp_pips: float = 25,
    ):
        self.params = {
            'rsi_period': rsi_period,
            'bb_period': bb_period,
            'bb_std': bb_std,
            'rsi_oversold': rsi_oversold,
            'rsi_overbought': rsi_overbought,
            'sl_pips': sl_pips,
            'tp_pips': tp_pips,
        }

    def required_bars(self) -> int:
        return max(self.params['rsi_period'], self.params['bb_period']) + 10

    def _rsi(self, close: pd.Series, period: int) -> pd.Series:
        """RSI using simple rolling mean (matches Rolex implementation)."""
        delta = close.diff()
        gain = delta.clip(lower=0).rolling(period).mean()
        loss = (-delta.clip(upper=0)).rolling(period).mean()
        rs = gain / loss.replace(0, np.nan)
        return 100 - (100 / (1 + rs))

    def _get_pip_size(self, symbol: str) -> float:
        if 'JPY' in symbol.upper() or 'XAU' in symbol.upper() or 'XAG' in symbol.upper():
            return 0.01
        return 0.0001

    def analyze(self, df: pd.DataFrame, symbol: str) -> Signal:
        if len(df) < self.required_bars():
            return Signal.hold(symbol, "Insufficient bars")

        p = self.params
        close = df['close']

        rsi = self._rsi(close, p['rsi_period'])
        mid = close.rolling(p['bb_period']).mean()
        std = close.rolling(p['bb_period']).std()
        upper = mid + p['bb_std'] * std
        lower = mid - p['bb_std'] * std

        price = close.iloc[-1]
        rsi_curr = rsi.iloc[-1]

        if price <= lower.iloc[-1] and rsi_curr < p['rsi_oversold']:
            # Confidence scales with RSI extremity below oversold
            confidence = (p['rsi_oversold'] - rsi_curr) / p['rsi_oversold']
            return Signal.buy(
                symbol=symbol,
                sl_pips=p['sl_pips'],
                tp_pips=p['tp_pips'],
                confidence=max(0.0, min(1.0, confidence)),
                reason=f"Oversold at lower band (RSI={rsi_curr:.1f})",
                rsi=rsi_curr, lower_band=lower.iloc[-1],
            )
        if price >= upper.iloc[-1] and rsi_curr > p['rsi_overbought']:
            # Confidence scales with RSI extremity above overbought
            confidence = (rsi_curr - p['rsi_overbought']) / (100.0 - p['rsi_overbought'])
            return Signal.sell(
                symbol=symbol,
                sl_pips=p['sl_pips'],
                tp_pips=p['tp_pips'],
                confidence=max(0.0, min(1.0, confidence)),
                reason=f"Overbought at upper band (RSI={rsi_curr:.1f})",
                rsi=rsi_curr, upper_band=upper.iloc[-1],
            )

        return Signal.hold(symbol, f"Within bands (RSI={rsi_curr:.1f})")


class ATRVolatilityScalpPropStrategy(Strategy):
    """
    ATR Volatility Scalp for Prop-Compliant Engine.

    Quick mean-reversion scalp around a short EMA, with stops/targets sized
    off ATR (not fixed pips) so they adapt to current volatility. Only trades
    when ATR sits in a 'sweet spot' band — too quiet and the move won't cover
    spread/costs, too wild and stops get blown through.

    NOTE: Many prop firms restrict scalping (min hold-time rules). Check
    firm rules before enabling.

    Ported from Rolex Bot's ATRVolatilityScalp (volatility_scalp.py).
    """

    name = "ATR_Vol_Scalp_Prop"

    def __init__(
        self,
        ema_period: int = 10,
        atr_period: int = 14,
        atr_mult_sl: float = 1.0,
        atr_mult_tp: float = 1.5,
        atr_min_pips: float = 3.0,
        atr_max_pips: float = 25.0,
        deviation_threshold_pips: float = 4.0,
    ):
        self.params = {
            'ema_period': ema_period,
            'atr_period': atr_period,
            'atr_mult_sl': atr_mult_sl,
            'atr_mult_tp': atr_mult_tp,
            'atr_min_pips': atr_min_pips,
            'atr_max_pips': atr_max_pips,
            'deviation_threshold_pips': deviation_threshold_pips,
        }

    def required_bars(self) -> int:
        return max(self.params['ema_period'], self.params['atr_period']) + 10

    def _get_pip_size(self, symbol: str) -> float:
        if 'JPY' in symbol.upper() or 'XAU' in symbol.upper() or 'XAG' in symbol.upper():
            return 0.01
        return 0.0001

    def analyze(self, df: pd.DataFrame, symbol: str) -> Signal:
        if len(df) < self.required_bars():
            return Signal.hold(symbol, "Insufficient bars")

        p = self.params
        pip = self._get_pip_size(symbol)

        high, low, close = df['high'], df['low'], df['close']
        ema = close.ewm(span=p['ema_period'], adjust=False).mean()

        # ATR in pips
        tr = pd.concat([
            high - low,
            (high - close.shift()).abs(),
            (low - close.shift()).abs()
        ], axis=1).max(axis=1)
        atr = tr.rolling(p['atr_period']).mean()
        atr_pips = atr / pip
        current_atr = atr_pips.iloc[-1]

        # ATR sweet-spot filter
        if not (p['atr_min_pips'] <= current_atr <= p['atr_max_pips']):
            return Signal.hold(
                symbol,
                f"ATR {current_atr:.1f}p outside scalp sweet spot "
                f"({p['atr_min_pips']}-{p['atr_max_pips']}p)"
            )

        price = close.iloc[-1]
        deviation_pips = (price - ema.iloc[-1]) / pip
        sl_pips = round(current_atr * p['atr_mult_sl'], 1)
        tp_pips = round(current_atr * p['atr_mult_tp'], 1)

        if deviation_pips <= -p['deviation_threshold_pips']:
            confidence = min(1.0, abs(deviation_pips) / (p['deviation_threshold_pips'] * 2))
            return Signal.buy(
                symbol=symbol,
                sl_pips=sl_pips,
                tp_pips=tp_pips,
                confidence=confidence,
                reason=f"{abs(deviation_pips):.1f}p below EMA{p['ema_period']}, ATR ok ({current_atr:.1f}p)",
                atr_pips=current_atr, deviation_pips=deviation_pips,
            )
        if deviation_pips >= p['deviation_threshold_pips']:
            confidence = min(1.0, abs(deviation_pips) / (p['deviation_threshold_pips'] * 2))
            return Signal.sell(
                symbol=symbol,
                sl_pips=sl_pips,
                tp_pips=tp_pips,
                confidence=confidence,
                reason=f"{abs(deviation_pips):.1f}p above EMA{p['ema_period']}, ATR ok ({current_atr:.1f}p)",
                atr_pips=current_atr, deviation_pips=deviation_pips,
            )

        return Signal.hold(symbol, f"Within normal deviation band ({deviation_pips:.1f}p)")


def create_strategy(strategy_name: str, **params) -> Strategy:
    """Factory function for creating strategies by name."""
    strategies = {
        'ma_crossover': MACrossoverPropStrategy,
        'ma_cross': MACrossoverPropStrategy,
        'donchian': DonchianBreakoutPropStrategy,
        'donchian_breakout': DonchianBreakoutPropStrategy,
        'session_orb': SessionOpeningRangeBreakoutPropStrategy,
        'opening_range_breakout': SessionOpeningRangeBreakoutPropStrategy,
        'ema_adx': EMACrossoverADXPropStrategy,
        'ema_crossover_adx': EMACrossoverADXPropStrategy,
        'fib_v3': Fib0000V3PropStrategy,
        'fib_0000_v3': Fib0000V3PropStrategy,
        'ote_smc': OTESMCPropStrategy,
        'rsi_bb_reversion': RSIBollingerReversionPropStrategy,
        'mean_reversion': RSIBollingerReversionPropStrategy,
        'atr_scalp': ATRVolatilityScalpPropStrategy,
        'volatility_scalp': ATRVolatilityScalpPropStrategy,
    }

    if strategy_name not in strategies:
        raise ValueError(f"Unknown strategy: {strategy_name}. Available: {list(strategies.keys())}")

    return strategies[strategy_name](**params)


if __name__ == "__main__":
    # Quick test
    import numpy as np

    np.random.seed(42)
    n = 200
    times = pd.date_range('2024-01-01', periods=n, freq='15min', tz='UTC')
    trend = np.concatenate([np.linspace(0, 0.01, 100), np.linspace(0.01, -0.005, 100)])
    close = 1.09 + trend + np.random.randn(n) * 0.0003

    df = pd.DataFrame({
        'open': close + np.random.randn(n) * 0.0001,
        'high': close + abs(np.random.randn(n)) * 0.0003,
        'low': close - abs(np.random.randn(n)) * 0.0003,
        'close': close,
        'volume': np.random.randint(100, 1000, n),
        'spread': np.full(n, 0.00010),
    }, index=times)
    df.index.name = 'EURUSD'

    # Test MA Crossover
    strat = MACrossoverPropStrategy(fast_period=10, slow_period=30, sl_pips=20, tp_pips=40)
    print(f"Required bars: {strat.required_bars()}")

    signals = []
    for i in range(strat.required_bars(), len(df)):
        sig = strat.analyze(df.iloc[:i+1], 'EURUSD')
        if sig.type != SignalType.HOLD:
            signals.append((df.index[i], sig))

    print(f"Signals generated: {len(signals)}")
    for ts, sig in signals[:5]:
        print(f"  {ts} {sig.type.value} SL={sig.stop_loss_pips:.1f} TP={sig.take_profit_pips:.1f} {sig.reason}")