#!/usr/bin/env python3
"""
Vectorized Backtest Engine — Fast, MT5/NT8-free strategy validation.

Design goals:
- 100-1000x faster than MT5 GUI backtesting
- Realistic cost model (spread + commission + slippage)
- Outputs TradeList directly → Quant Dash Gates 1-10
- Runs in CI/CD, tests 50 strategies in <5 minutes
- Pure Python/pandas/numpy — no external trading platform needed
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from dataclasses import dataclass, field
from typing import Literal, Callable
from pathlib import Path
import json
import sys

sys.path.insert(0, r"c:\Users\motwa\Downloads\Trishul")

from dash.quant_dash.core.trade_schema import Trade, TradeList


# ──────────────────────────────────────────────────────────────────────
# DATA LOADING
# ──────────────────────────────────────────────────────────────────────

@dataclass
class DataSpec:
    """Specification for loading market data."""
    symbol: str
    timeframe: str  # 'M1', 'M5', 'M15', 'M30', 'H1', 'H4', 'D1'
    source: Literal['dukascopy', 'cme', 'csv', 'parquet'] = 'dukascopy'
    path: str | None = None  # Override default path
    start: str | None = None  # '2022-01-01'
    end: str | None = None    # '2022-12-31'


def load_data(spec: DataSpec) -> pd.DataFrame:
    """
    Load OHLCV data from various sources.
    Returns DataFrame with columns: open, high, low, close, volume, spread (optional)
    Index: DatetimeIndex (UTC)
    """
    if spec.path:
        path = Path(spec.path)
    else:
        # Default paths
        base = Path(r"c:\Users\motwa\Downloads\Trishul\data")
        if spec.source == 'dukascopy':
            path = base / "tick" / "dukascopy" / f"{spec.symbol}_{spec.timeframe}.parquet"
        elif spec.source == 'cme':
            path = base / "tick" / "cme" / f"{spec.symbol}_{spec.timeframe}.parquet"
        elif spec.source == 'parquet':
            # Check both locations: data/tick/parquet/ and data/tick/
            path = base / "tick" / "parquet" / f"{spec.symbol}_{spec.timeframe}.parquet"
            if not path.exists():
                path = base / "tick" / f"{spec.symbol}_{spec.timeframe}.parquet"
        else:
            path = base / "tick" / f"{spec.symbol}_{spec.timeframe}.csv"

    if not path.exists():
        raise FileNotFoundError(f"Data not found: {path}. Run data pipeline first.")

    if path.suffix == '.parquet':
        df = pd.read_parquet(path)
    elif path.suffix == '.csv':
        df = pd.read_csv(path, parse_dates=['datetime'], index_col='datetime')
    else:
        raise ValueError(f"Unsupported format: {path.suffix}")

    # Ensure UTC index
    if df.index.tz is None:
        df.index = df.index.tz_localize('UTC')
    else:
        df.index = df.index.tz_convert('UTC')

    # Filter date range
    if spec.start:
        df = df[df.index >= pd.Timestamp(spec.start, tz='UTC')]
    if spec.end:
        df = df[df.index <= pd.Timestamp(spec.end, tz='UTC')]

    # Validate required columns
    required = ['open', 'high', 'low', 'close']
    for col in required:
        if col not in df.columns:
            raise ValueError(f"Missing required column: {col}")

    # Add spread if missing or all zeros (estimate from symbol type)
    if 'spread' not in df.columns or (df['spread'] == 0).all():
        # Typical spreads in POINTS (1 pip = 10 points for 5-digit brokers)
        symbol_upper = spec.symbol.upper()
        if any(s in symbol_upper for s in ['XAU', 'XAG', 'GOLD', 'SILVER']):
            spread_points = 30  # 3 pips for gold
        elif any(s in symbol_upper for s in ['US30', 'US100', 'US500', 'SPX', 'NDX', 'DJI']):
            spread_points = 100  # 10 pips for indices
        elif any(s in symbol_upper for s in ['BTC', 'ETH', 'CRYPTO']):
            spread_points = 5000  # 500 pips for crypto
        elif any(s in symbol_upper for s in ['NQ', 'ES', 'YM', 'RTY', 'GC', 'SI', 'CL', 'ZB', 'ZN']):
            spread_points = 5  # 0.5 pips for futures
        elif 'JPY' in symbol_upper:
            spread_points = 10  # 1 pip for JPY pairs (10 points)
        else:
            spread_points = 10  # 1 pip for major forex (10 points)

        # Convert to price units: 1 point = 0.00001 (non-JPY) or 0.001 (JPY)
        point = 0.001 if 'JPY' in symbol_upper else 0.00001
        df['spread'] = spread_points * point

    return df[['open', 'high', 'low', 'close', 'volume', 'spread']].copy()


# ──────────────────────────────────────────────────────────────────────
# COST MODEL
# ──────────────────────────────────────────────────────────────────────

@dataclass
class CostModel:
    """Realistic trading cost model."""
    commission_per_lot: float = 7.0       # $7 per round-trip lot (typical CFD)
    slippage_pips: float = 0.5            # 0.5 pips slippage per side
    spread_multiplier: float = 1.0        # Multiply raw spread by this
    swap_long_pips: float = 0.0           # Overnight swap (pips/day)
    swap_short_pips: float = 0.0

    def round_trip_cost(self, spread_pips: float, lots: float, pip_value_per_lot: float = 10.0) -> float:
        """Total cost for opening + closing a position."""
        spread_cost = spread_pips * self.spread_multiplier * lots * pip_value_per_lot
        commission = self.commission_per_lot * lots
        slippage = self.slippage_pips * 2 * lots * pip_value_per_lot  # Both sides
        return spread_cost + commission + slippage


# Default cost models per asset class
DEFAULT_COSTS = {
    'forex': CostModel(commission_per_lot=7.0, slippage_pips=0.5),
    'metals': CostModel(commission_per_lot=5.0, slippage_pips=1.0),
    'indices': CostModel(commission_per_lot=3.0, slippage_pips=0.5),
    'crypto': CostModel(commission_per_lot=10.0, slippage_pips=5.0),
    'futures': CostModel(commission_per_lot=2.5, slippage_pips=0.25),
}


def get_cost_model(symbol: str) -> CostModel:
    """Get appropriate cost model for symbol."""
    symbol = symbol.upper()
    if any(s in symbol for s in ['XAU', 'XAG', 'GOLD', 'SILVER']):
        return DEFAULT_COSTS['metals']
    if any(s in symbol for s in ['US30', 'US100', 'US500', 'SPX', 'NDX', 'DJI']):
        return DEFAULT_COSTS['indices']
    if any(s in symbol for s in ['BTC', 'ETH', 'CRYPTO']):
        return DEFAULT_COSTS['crypto']
    if any(s in symbol for s in ['NQ', 'ES', 'YM', 'RTY', 'GC', 'SI', 'CL', 'ZB', 'ZN']):
        return DEFAULT_COSTS['futures']
    return DEFAULT_COSTS['forex']


# ──────────────────────────────────────────────────────────────────────
# POSITION SIZING
# ──────────────────────────────────────────────────────────────────────

@dataclass
class SizingConfig:
    """Position sizing configuration."""
    method: Literal['fixed_lots', 'risk_pct', 'kelly', 'vol_target'] = 'risk_pct'
    risk_per_trade_pct: float = 1.0      # % of equity per trade
    max_lots: float = 100.0
    min_lots: float = 0.01
    lot_step: float = 0.01
    account_balance: float = 100_000.0
    leverage: float = 100.0


def calculate_margin(symbol: str, lots: float, price: float, leverage: float) -> float:
    """Calculate required margin for a position in USD."""
    symbol_upper = symbol.upper()

    # For forex pairs, determine base currency
    # Base currency is the first 3 letters (e.g., EUR in EURUSD, USD in USDJPY)
    if len(symbol_upper) >= 6:
        base_ccy = symbol_upper[:3]
        quote_ccy = symbol_upper[3:6]
    else:
        base_ccy = symbol_upper[:3]
        quote_ccy = 'USD'

    # Standard lot = 100,000 units of base currency
    contract_size = 100_000

    if base_ccy == 'USD':
        # USD is base (USDJPY, USDCHF, USDCAD, etc.)
        # Margin in USD = lots * contract_size / leverage
        margin = lots * contract_size / leverage
    elif quote_ccy == 'USD':
        # USD is quote (EURUSD, GBPUSD, AUDUSD, NZDUSD)
        # Margin in USD = lots * contract_size * price / leverage
        margin = lots * contract_size * price / leverage
    else:
        # Cross pairs or other - approximate using price
        margin = lots * contract_size * price / leverage

    # Metals (XAUUSD, XAGUSD)
    if any(s in symbol_upper for s in ['XAU', 'XAG', 'GOLD', 'SILVER']):
        # 1 lot = 100 oz, margin = lots * 100 * price / leverage
        margin = lots * 100 * price / leverage

    # Indices
    elif any(s in symbol_upper for s in ['US30', 'US100', 'US500', 'SPX', 'NDX', 'DJI']):
        # 1 lot = 1 contract, margin = lots * price * multiplier / leverage
        # Typical multiplier: 1 for US30, 20 for US500, 100 for US100
        mult = 1.0
        if 'US100' in symbol_upper or 'NDX' in symbol_upper:
            mult = 100.0
        elif 'US500' in symbol_upper or 'SPX' in symbol_upper:
            mult = 20.0
        margin = lots * price * mult / leverage

    # Crypto
    elif any(s in symbol_upper for s in ['BTC', 'ETH', 'CRYPTO']):
        # 1 lot = 1 coin (but usually micro lots)
        margin = lots * price / leverage

    # Futures
    elif any(s in symbol_upper for s in ['NQ', 'ES', 'YM', 'RTY', 'GC', 'SI', 'CL', 'ZB', 'ZN']):
        # Varies by contract - simplified
        margin = lots * 5000 / leverage  # Approximate

    return margin


def calculate_lots(
    entry_price: float,
    sl_price: float,
    symbol: str,
    config: SizingConfig,
    current_equity: float | None = None
) -> float:
    """Calculate position size based on risk."""
    equity = current_equity or config.account_balance
    risk_amount = equity * config.risk_per_trade_pct / 100.0

    # Points to SL (for non-JPY: 1 pip = 0.0001 = 1 point; for JPY: 1 pip = 0.01 = 1 point)
    point_value = 0.0001 if 'JPY' not in symbol.upper() else 0.01
    sl_points = abs(entry_price - sl_price) / point_value  # This equals pips

    # Pip value per lot (symbol-specific)
    # For forex: 1 lot = 100,000 base currency. Pip value = 100,000 * point_value / entry_price * quote_currency_to_usd
    # Simplified: for XXX/YYY pairs, pip value in USD = 10 * (1 / entry_price) * 100000 / 100000 = 10 / entry_price for direct pairs
    # For JPY pairs: 1 lot = 100,000 base, pip = 0.01, so pip value = 1000 / entry_price USD
    # For metals (XAUUSD): 1 lot = 100 oz, pip = 0.01, pip value = 100 * 0.01 = $1 per pip? No, 1 lot XAUUSD = 100 oz, $0.01 move = $1
    # Actually standard: 1 lot XAUUSD = 100 oz, $1 move = $100, so 1 pip (0.01) = $1
    # For indices (US30): 1 lot = 1 contract, 1 point = $1? Varies by broker.
    # For crypto (BTCUSD): 1 lot = 1 BTC, 1 pip = $1? Usually 0.01 BTC lots.

    symbol_upper = symbol.upper()
    if any(s in symbol_upper for s in ['XAU', 'XAG', 'GOLD', 'SILVER']):
        # Metals: 1 lot = 100 oz (XAU), pip = 0.01, pip_value = $1 per pip per lot
        pip_value = 1.0
    elif any(s in symbol_upper for s in ['US30', 'US100', 'US500', 'SPX', 'NDX', 'DJI']):
        # Indices: 1 lot = 1 contract, 1 point = $1 typically
        pip_value = 1.0
    elif any(s in symbol_upper for s in ['BTC', 'ETH', 'CRYPTO']):
        # Crypto: 1 lot = 1 coin, 1 pip = 0.01 = $0.01? Usually micro lots
        pip_value = 0.01  # 1 micro lot = 0.01 BTC, pip = $0.01
    elif any(s in symbol_upper for s in ['NQ', 'ES', 'YM', 'RTY', 'GC', 'SI', 'CL', 'ZB', 'ZN']):
        # Futures: varies by contract
        pip_value = 10.0  # Approximate
    elif 'JPY' in symbol_upper:
        # JPY pairs: 1 pip = 0.01, 1 lot = 100,000 base, pip value = 1000 / price USD
        pip_value = 1000.0 / entry_price
    else:
        # Major forex: 1 pip = 0.0001, 1 lot = 100,000 base, pip value ≈ $10
        pip_value = 10.0

    if sl_points > 0:
        # risk_amount = lots * sl_pips * pip_value
        # lots = risk_amount / (sl_pips * pip_value)
        lots = risk_amount / (sl_points * pip_value)
    else:
        lots = config.min_lots

    # Round to lot step
    lots = round(lots / config.lot_step) * config.lot_step
    lots = max(config.min_lots, min(config.max_lots, lots))

    return lots


# ──────────────────────────────────────────────────────────────────────
# STRATEGY INTERFACE
# ──────────────────────────────────────────────────────────────────────

@dataclass
class Signal:
    """Trading signal."""
    timestamp: pd.Timestamp
    symbol: str
    direction: Literal['long', 'short']
    entry_price: float
    sl_price: float
    tp_price: float
    size: float
    strategy_name: str
    metadata: dict = field(default_factory=dict)


class VectorizedStrategy:
    """
    Base class for vectorized strategies.
    Implement `generate_signals()` to return array of Signal objects.
    """
    name: str = "BaseStrategy"
    params: dict = field(default_factory=dict)

    def generate_signals(self, data: pd.DataFrame, **kwargs) -> list[Signal]:
        """Override in subclass. Return list of Signal objects."""
        raise NotImplementedError

    def get_params(self) -> dict:
        return {'name': self.name, **self.params}


# ──────────────────────────────────────────────────────────────────────
# BUILT-IN STRATEGIES
# ──────────────────────────────────────────────────────────────────────

class MACrossoverStrategy(VectorizedStrategy):
    """MA Crossover — vectorized version of TestStrategy."""
    name = "MA_Crossover"

    def __init__(
        self,
        fast_period: int = 10,
        slow_period: int = 30,
        ma_type: Literal['SMA', 'EMA'] = 'EMA',
        sl_pips: float = 200,
        tp_pips: float = 400,
        risk_pct: float = 1.0,
        max_spread_pips: float = 30.0,
        **kwargs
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

    def generate_signals(self, data: pd.DataFrame, **kwargs) -> list[Signal]:
        df = data.copy()
        p = self.params

        # Calculate MAs
        if p['ma_type'] == 'EMA':
            fast_ma = df['close'].ewm(span=p['fast_period'], adjust=False).mean()
            slow_ma = df['close'].ewm(span=p['slow_period'], adjust=False).mean()
        else:
            fast_ma = df['close'].rolling(p['fast_period']).mean()
            slow_ma = df['close'].rolling(p['slow_period']).mean()

        # Crossover signals
        fast_above = fast_ma > slow_ma
        crossover_long = (~fast_above.shift(1).fillna(False)) & fast_above
        crossover_short = fast_above.shift(1).fillna(False) & (~fast_above)

        # Spread filter
        spread_pips = df['spread'] / (0.0001 if 'JPY' not in df.index.name else 0.01)
        spread_ok = spread_pips <= p['max_spread_pips']

        signals = []
        sizing = SizingConfig(risk_per_trade_pct=p['risk_pct'])

        for idx in df.index[crossover_long | crossover_short]:
            if not spread_ok.loc[idx]:
                continue

            row = df.loc[idx]
            direction = 'long' if crossover_long.loc[idx] else 'short'
            entry = row['close']

            # SL/TP in price
            point = 0.0001 if 'JPY' not in df.index.name else 0.01
            if direction == 'long':
                sl = entry - p['sl_pips'] * point
                tp = entry + p['tp_pips'] * point
            else:
                sl = entry + p['sl_pips'] * point
                tp = entry - p['tp_pips'] * point

            # Size
            lots = calculate_lots(entry, sl, df.index.name or 'EURUSD', sizing)

            signals.append(Signal(
                timestamp=idx,
                symbol=df.index.name or 'EURUSD',
                direction=direction,
                entry_price=entry,
                sl_price=sl,
                tp_price=tp,
                size=lots,
                strategy_name=self.name,
                metadata={'fast_ma': fast_ma.loc[idx], 'slow_ma': slow_ma.loc[idx]}
            ))

        return signals


class DonchianBreakoutStrategy(VectorizedStrategy):
    """Donchian Channel Breakout — classic trend strategy with ADX filter."""
    name = "Donchian_Breakout"

    def __init__(
        self,
        entry_period: int = 20,
        exit_period: int = 10,
        atr_period: int = 14,
        atr_mult_sl: float = 2.0,
        atr_mult_tp: float = 3.0,
        risk_pct: float = 1.0,
        use_channel_exit: bool = False,  # Use ATR-based SL instead of tight channel exit
        adx_period: int = 14,
        adx_threshold: float = 25.0,  # Only trade when ADX > threshold (trending market)
        **kwargs
    ):
        self.params = {
            'entry_period': entry_period,
            'exit_period': exit_period,
            'atr_period': atr_period,
            'atr_mult_sl': atr_mult_sl,
            'atr_mult_tp': atr_mult_tp,
            'risk_pct': risk_pct,
            'use_channel_exit': use_channel_exit,
            'adx_period': adx_period,
            'adx_threshold': adx_threshold,
        }

    def generate_signals(self, data: pd.DataFrame, **kwargs) -> list[Signal]:
        df = data.copy()
        p = self.params

        # Donchian channels
        upper = df['high'].rolling(p['entry_period']).max()
        lower = df['low'].rolling(p['entry_period']).min()
        exit_upper = df['high'].rolling(p['exit_period']).max()
        exit_lower = df['low'].rolling(p['exit_period']).min()

        # ATR for SL/TP
        high_low = df['high'] - df['low']
        high_close = (df['high'] - df['close'].shift()).abs()
        low_close = (df['low'] - df['close'].shift()).abs()
        tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
        atr = tr.ewm(span=p['atr_period'], adjust=False).mean()

        # ADX filter - only trade in trending markets
        plus_dm = df['high'].diff()
        minus_dm = -df['low'].diff()
        plus_dm[plus_dm < 0] = 0
        minus_dm[minus_dm < 0] = 0
        plus_di = 100 * plus_dm.ewm(span=p['adx_period'], adjust=False).mean() / atr
        minus_di = 100 * minus_dm.ewm(span=p['adx_period'], adjust=False).mean() / atr
        dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di)
        adx = dx.ewm(span=p['adx_period'], adjust=False).mean()

        # Trend filter: ADX > threshold
        trend_up = (plus_di > minus_di) & (adx > p['adx_threshold'])
        trend_down = (minus_di > plus_di) & (adx > p['adx_threshold'])

        # Breakout signals - close breaks previous bar's channel AND trend filter
        long_break = (df['close'] > upper.shift(1)) & trend_up
        short_break = (df['close'] < lower.shift(1)) & trend_down

        signals = []
        sizing = SizingConfig(risk_per_trade_pct=p['risk_pct'])

        for idx in df.index[long_break | short_break]:
            row = df.loc[idx]
            direction = 'long' if long_break.loc[idx] else 'short'
            entry = row['close']
            atr_val = atr.loc[idx]

            # Always use ATR-based SL/TP (channel exit is too tight)
            if direction == 'long':
                sl = entry - p['atr_mult_sl'] * atr_val
                tp = entry + p['atr_mult_tp'] * atr_val
            else:
                sl = entry + p['atr_mult_sl'] * atr_val
                tp = entry - p['atr_mult_tp'] * atr_val

            lots = calculate_lots(entry, sl, df.index.name or 'EURUSD', sizing)

            signals.append(Signal(
                timestamp=idx,
                symbol=df.index.name or 'EURUSD',
                direction=direction,
                entry_price=entry,
                sl_price=sl,
                tp_price=tp,
                size=lots,
                strategy_name=self.name,
                metadata={'atr': atr_val, 'upper': upper.loc[idx], 'lower': lower.loc[idx], 'exit_upper': exit_upper.loc[idx], 'exit_lower': exit_lower.loc[idx], 'adx': adx.loc[idx]}
            ))

        return signals


class OpeningRangeBreakoutStrategy(VectorizedStrategy):
    """Opening Range Breakout — session-based strategy."""
    name = "Opening_Range_Breakout"

    def __init__(
        self,
        session_start: str = "08:00",      # UTC
        session_end: str = "09:00",        # UTC
        or_period_minutes: int = 60,
        sl_atr_mult: float = 1.5,
        tp_atr_mult: float = 2.5,
        risk_pct: float = 1.0,
        **kwargs
    ):
        self.params = {
            'session_start': session_start,
            'session_end': session_end,
            'or_period_minutes': or_period_minutes,
            'sl_atr_mult': sl_atr_mult,
            'tp_atr_mult': tp_atr_mult,
            'risk_pct': risk_pct,
        }

    def generate_signals(self, data: pd.DataFrame, **kwargs) -> list[Signal]:
        df = data.copy()
        p = self.params

        # Ensure datetime index
        if not isinstance(df.index, pd.DatetimeIndex):
            return []

        # ATR
        high_low = df['high'] - df['low']
        high_close = (df['high'] - df['close'].shift()).abs()
        low_close = (df['low'] - df['close'].shift()).abs()
        tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
        atr = tr.ewm(span=14, adjust=False).mean()

        # Group by date
        df['date'] = df.index.date
        signals = []
        sizing = SizingConfig(risk_per_trade_pct=p['risk_pct'])

        for date, day_data in df.groupby('date'):
            if len(day_data) < 10:
                continue

            # Opening range
            session_start = pd.Timestamp(f"{date} {p['session_start']}", tz='UTC')
            session_end = pd.Timestamp(f"{date} {p['session_end']}", tz='UTC')

            or_data = day_data[(day_data.index >= session_start) & (day_data.index <= session_end)]
            if len(or_data) < 2:
                continue

            or_high = or_data['high'].max()
            or_low = or_data['low'].min()

            # Breakout after OR
            post_or = day_data[day_data.index > session_end]
            if len(post_or) == 0:
                continue

            long_break = post_or['close'] > or_high
            short_break = post_or['close'] < or_low

            for idx in post_or.index[long_break | short_break]:
                row = post_or.loc[idx]
                direction = 'long' if long_break.loc[idx] else 'short'
                entry = row['close']
                atr_val = atr.loc[idx]

                if direction == 'long':
                    sl = entry - p['sl_atr_mult'] * atr_val
                    tp = entry + p['tp_atr_mult'] * atr_val
                else:
                    sl = entry + p['sl_atr_mult'] * atr_val
                    tp = entry - p['tp_atr_mult'] * atr_val

                lots = calculate_lots(entry, sl, df.index.name or 'EURUSD', sizing)

                signals.append(Signal(
                    timestamp=idx,
                    symbol=df.index.name or 'EURUSD',
                    direction=direction,
                    entry_price=entry,
                    sl_price=sl,
                    tp_price=tp,
                    size=lots,
                    strategy_name=self.name,
                    metadata={'or_high': or_high, 'or_low': or_low, 'atr': atr_val}
                ))

        return signals


# ──────────────────────────────────────────────────────────────────────
# ADDITIONAL STRATEGIES
# ──────────────────────────────────────────────────────────────────────

class MeanReversionStrategy(VectorizedStrategy):
    """Mean Reversion — Bollinger Bands + RSI for range/chop markets."""
    name = "Mean_Reversion"

    def __init__(
        self,
        bb_period: int = 20,
        bb_deviation: float = 2.0,
        rsi_period: int = 14,
        rsi_ob: float = 70.0,
        rsi_os: float = 30.0,
        atr_period: int = 14,
        atr_mult_sl: float = 2.0,
        atr_mult_tp: float = 3.0,
        risk_pct: float = 0.3,
        **kwargs
    ):
        self.params = {
            'bb_period': bb_period,
            'bb_deviation': bb_deviation,
            'rsi_period': rsi_period,
            'rsi_ob': rsi_ob,
            'rsi_os': rsi_os,
            'atr_period': atr_period,
            'atr_mult_sl': atr_mult_sl,
            'atr_mult_tp': atr_mult_tp,
            'risk_pct': risk_pct,
        }

    def generate_signals(self, data: pd.DataFrame, **kwargs) -> list[Signal]:
        df = data.copy()
        p = self.params

        # Bollinger Bands
        mid = df['close'].rolling(p['bb_period']).mean()
        std = df['close'].rolling(p['bb_period']).std()
        upper = mid + p['bb_deviation'] * std
        lower = mid - p['bb_deviation'] * std

        # RSI
        delta = df['close'].diff()
        gain = delta.where(delta > 0, 0).rolling(p['rsi_period']).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(p['rsi_period']).mean()
        rs = gain / loss.replace(0, np.nan)
        rsi = 100 - (100 / (1 + rs))

        # ATR for SL/TP
        high_low = df['high'] - df['low']
        high_close = (df['high'] - df['close'].shift()).abs()
        low_close = (df['low'] - df['close'].shift()).abs()
        tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
        atr = tr.ewm(span=p['atr_period'], adjust=False).mean()

        # Mean reversion signals: price at BB extreme + RSI extreme
        long_signal = (df['close'] <= lower) & (rsi < p['rsi_os'])
        short_signal = (df['close'] >= upper) & (rsi > p['rsi_ob'])

        signals = []
        sizing = SizingConfig(risk_per_trade_pct=p['risk_pct'])

        for idx in df.index[long_signal | short_signal]:
            row = df.loc[idx]
            direction = 'long' if long_signal.loc[idx] else 'short'
            entry = row['close']
            atr_val = atr.loc[idx]

            if direction == 'long':
                sl = entry - p['atr_mult_sl'] * atr_val
                tp = mid.loc[idx]  # Target middle band
            else:
                sl = entry + p['atr_mult_sl'] * atr_val
                tp = mid.loc[idx]

            lots = calculate_lots(entry, sl, df.index.name or 'EURUSD', sizing)

            signals.append(Signal(
                timestamp=idx,
                symbol=df.index.name or 'EURUSD',
                direction=direction,
                entry_price=entry,
                sl_price=sl,
                tp_price=tp,
                size=lots,
                strategy_name=self.name,
                metadata={'bb_upper': upper.loc[idx], 'bb_lower': lower.loc[idx], 'bb_mid': mid.loc[idx], 'rsi': rsi.loc[idx], 'atr': atr_val}
            ))

        return signals


class Rsi2MeanReversionStrategy(VectorizedStrategy):
    """RSI(2) Mean Reversion — ultra-short-term mean reversion (Connors style)."""
    name = "RSI2_MeanReversion"

    def __init__(
        self,
        rsi_period: int = 2,
        rsi_ob: float = 95.0,
        rsi_os: float = 5.0,
        atr_period: int = 14,
        atr_mult_sl: float = 2.0,
        atr_mult_tp: float = 3.0,
        risk_pct: float = 0.25,
        **kwargs
    ):
        self.params = {
            'rsi_period': rsi_period,
            'rsi_ob': rsi_ob,
            'rsi_os': rsi_os,
            'atr_period': atr_period,
            'atr_mult_sl': atr_mult_sl,
            'atr_mult_tp': atr_mult_tp,
            'risk_pct': risk_pct,
        }

    def generate_signals(self, data: pd.DataFrame, **kwargs) -> list[Signal]:
        df = data.copy()
        p = self.params

        # RSI(2)
        delta = df['close'].diff()
        gain = delta.where(delta > 0, 0).rolling(p['rsi_period']).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(p['rsi_period']).mean()
        rs = gain / loss.replace(0, np.nan)
        rsi = 100 - (100 / (1 + rs))

        # ATR for SL/TP
        high_low = df['high'] - df['low']
        high_close = (df['high'] - df['close'].shift()).abs()
        low_close = (df['low'] - df['close'].shift()).abs()
        tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
        atr = tr.ewm(span=p['atr_period'], adjust=False).mean()

        # RSI(2) extreme signals
        long_signal = rsi < p['rsi_os']
        short_signal = rsi > p['rsi_ob']

        signals = []
        sizing = SizingConfig(risk_per_trade_pct=p['risk_pct'])

        for idx in df.index[long_signal | short_signal]:
            row = df.loc[idx]
            direction = 'long' if long_signal.loc[idx] else 'short'
            entry = row['close']
            atr_val = atr.loc[idx]

            if direction == 'long':
                sl = entry - p['atr_mult_sl'] * atr_val
                tp = entry + p['atr_mult_tp'] * atr_val
            else:
                sl = entry + p['atr_mult_sl'] * atr_val
                tp = entry - p['atr_mult_tp'] * atr_val

            lots = calculate_lots(entry, sl, df.index.name or 'EURUSD', sizing)

            signals.append(Signal(
                timestamp=idx,
                symbol=df.index.name or 'EURUSD',
                direction=direction,
                entry_price=entry,
                sl_price=sl,
                tp_price=tp,
                size=lots,
                strategy_name=self.name,
                metadata={'rsi': rsi.loc[idx], 'atr': atr_val}
            ))

        return signals


class KeltnerChannelStrategy(VectorizedStrategy):
    """Keltner Channel Breakout — EMA + ATR channel."""
    name = "Keltner_Channel"

    def __init__(
        self,
        kc_period: int = 20,
        kc_atr_period: int = 10,
        kc_mult: float = 2.0,
        atr_period: int = 14,
        atr_mult_sl: float = 1.5,
        atr_mult_tp: float = 2.5,
        risk_pct: float = 0.5,
        **kwargs
    ):
        self.params = {
            'kc_period': kc_period,
            'kc_atr_period': kc_atr_period,
            'kc_mult': kc_mult,
            'atr_period': atr_period,
            'atr_mult_sl': atr_mult_sl,
            'atr_mult_tp': atr_mult_tp,
            'risk_pct': risk_pct,
        }

    def generate_signals(self, data: pd.DataFrame, **kwargs) -> list[Signal]:
        df = data.copy()
        p = self.params

        # Keltner Channel (EMA + ATR * mult)
        ema = df['close'].ewm(span=p['kc_period'], adjust=False).mean()

        # ATR for channel width
        high_low = df['high'] - df['low']
        high_close = (df['high'] - df['close'].shift()).abs()
        low_close = (df['low'] - df['close'].shift()).abs()
        tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
        atr_kc = tr.ewm(span=p['kc_atr_period'], adjust=False).mean()

        upper = ema + p['kc_mult'] * atr_kc
        lower = ema - p['kc_mult'] * atr_kc

        # ATR for SL/TP
        atr = tr.ewm(span=p['atr_period'], adjust=False).mean()

        # Breakout signals
        long_signal = df['close'] > upper.shift(1)
        short_signal = df['close'] < lower.shift(1)

        signals = []
        sizing = SizingConfig(risk_per_trade_pct=p['risk_pct'])

        for idx in df.index[long_signal | short_signal]:
            row = df.loc[idx]
            direction = 'long' if long_signal.loc[idx] else 'short'
            entry = row['close']
            atr_val = atr.loc[idx]

            if direction == 'long':
                sl = entry - p['atr_mult_sl'] * atr_val
                tp = ema.loc[idx]  # Target middle line
            else:
                sl = entry + p['atr_mult_sl'] * atr_val
                tp = ema.loc[idx]

            lots = calculate_lots(entry, sl, df.index.name or 'EURUSD', sizing)

            signals.append(Signal(
                timestamp=idx,
                symbol=df.index.name or 'EURUSD',
                direction=direction,
                entry_price=entry,
                sl_price=sl,
                tp_price=tp,
                size=lots,
                strategy_name=self.name,
                metadata={'kc_upper': upper.loc[idx], 'kc_lower': lower.loc[idx], 'kc_ema': ema.loc[idx], 'atr': atr_val}
            ))

        return signals


class SupertrendStrategy(VectorizedStrategy):
    """Supertrend — ATR-based trailing stop trend following."""
    name = "Supertrend"

    def __init__(
        self,
        st_period: int = 10,
        st_mult: float = 3.0,
        atr_period: int = 14,
        risk_pct: float = 0.5,
        adx_period: int = 14,
        adx_threshold: float = 20.0,
        **kwargs
    ):
        self.params = {
            'st_period': st_period,
            'st_mult': st_mult,
            'atr_period': atr_period,
            'risk_pct': risk_pct,
            'adx_period': adx_period,
            'adx_threshold': adx_threshold,
        }

    def generate_signals(self, data: pd.DataFrame, **kwargs) -> list[Signal]:
        df = data.copy()
        p = self.params

        # ATR
        high_low = df['high'] - df['low']
        high_close = (df['high'] - df['close'].shift()).abs()
        low_close = (df['low'] - df['close'].shift()).abs()
        tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
        atr = tr.ewm(span=p['atr_period'], adjust=False).mean()

        # Supertrend calculation
        hl2 = (df['high'] + df['low']) / 2
        basic_upper = hl2 + p['st_mult'] * atr
        basic_lower = hl2 - p['st_mult'] * atr

        supertrend = pd.Series(index=df.index, dtype=float)
        supertrend_dir = pd.Series(index=df.index, dtype=int)  # 1 = up, -1 = down

        for i in range(len(df)):
            if i == 0:
                supertrend.iloc[i] = basic_lower.iloc[i]
                supertrend_dir.iloc[i] = 1
            else:
                prev_st = supertrend.iloc[i-1]
                prev_dir = supertrend_dir.iloc[i-1]
                bu = basic_upper.iloc[i]
                bl = basic_lower.iloc[i]
                close = df['close'].iloc[i]

                if prev_dir == 1:
                    if close <= prev_st:
                        # Flip to down
                        supertrend.iloc[i] = bu
                        supertrend_dir.iloc[i] = -1
                    else:
                        # Continue up
                        supertrend.iloc[i] = max(prev_st, bl)
                        supertrend_dir.iloc[i] = 1
                else:
                    if close >= prev_st:
                        # Flip to up
                        supertrend.iloc[i] = bl
                        supertrend_dir.iloc[i] = 1
                    else:
                        # Continue down
                        supertrend.iloc[i] = min(prev_st, bu)
                        supertrend_dir.iloc[i] = -1

        # Signals on trend flip
        long_signal = (supertrend_dir.shift(1) == -1) & (supertrend_dir == 1)
        short_signal = (supertrend_dir.shift(1) == 1) & (supertrend_dir == -1)

        # ADX filter
        plus_dm = df['high'].diff()
        minus_dm = -df['low'].diff()
        plus_dm[plus_dm < 0] = 0
        minus_dm[minus_dm < 0] = 0
        plus_di = 100 * plus_dm.ewm(span=p['adx_period'], adjust=False).mean() / atr
        minus_di = 100 * minus_dm.ewm(span=p['adx_period'], adjust=False).mean() / atr
        dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di)
        adx = dx.ewm(span=p['adx_period'], adjust=False).mean()

        trend_up = (plus_di > minus_di) & (adx > p['adx_threshold'])
        trend_down = (minus_di > plus_di) & (adx > p['adx_threshold'])

        long_signal = long_signal & trend_up
        short_signal = short_signal & trend_down

        signals = []
        sizing = SizingConfig(risk_per_trade_pct=p['risk_pct'])

        for idx in df.index[long_signal | short_signal]:
            row = df.loc[idx]
            direction = 'long' if long_signal.loc[idx] else 'short'
            entry = row['close']
            st_val = supertrend.loc[idx]
            atr_val = atr.loc[idx]

            if direction == 'long':
                sl = st_val
                tp = entry + (entry - st_val) * 2  # 2R target
            else:
                sl = st_val
                tp = entry - (st_val - entry) * 2

            lots = calculate_lots(entry, sl, df.index.name or 'EURUSD', sizing)

            signals.append(Signal(
                timestamp=idx,
                symbol=df.index.name or 'EURUSD',
                direction=direction,
                entry_price=entry,
                sl_price=sl,
                tp_price=tp,
                size=lots,
                strategy_name=self.name,
                metadata={'supertrend': st_val, 'dir': supertrend_dir.loc[idx], 'atr': atr_val}
            ))

        return signals


class HeikinAshiStrategy(VectorizedStrategy):
    """Heikin Ashi Trend — HA candle color change with EMA confirmation."""
    name = "Heikin_Ashi"

    def __init__(
        self,
        ha_period: int = 20,
        atr_period: int = 14,
        atr_mult_sl: float = 2.0,
        atr_mult_tp: float = 2.5,
        risk_pct: float = 0.5,
        **kwargs
    ):
        self.params = {
            'ha_period': ha_period,
            'atr_period': atr_period,
            'atr_mult_sl': atr_mult_sl,
            'atr_mult_tp': atr_mult_tp,
            'risk_pct': risk_pct,
        }

    def generate_signals(self, data: pd.DataFrame, **kwargs) -> list[Signal]:
        df = data.copy()
        p = self.params

        # Heikin Ashi candles
        ha_close = (df['open'] + df['high'] + df['low'] + df['close']) / 4
        ha_open = (df['open'].shift(1) + df['close'].shift(1)) / 2
        ha_open.iloc[0] = (df['open'].iloc[0] + df['close'].iloc[0]) / 2
        ha_high = df[['high', 'open', 'close']].max(axis=1)
        ha_low = df[['low', 'open', 'close']].min(axis=1)

        # EMA for trend confirmation
        ema = ha_close.ewm(span=p['ha_period'], adjust=False).mean()

        # ATR for SL/TP
        high_low = df['high'] - df['low']
        high_close = (df['high'] - df['close'].shift()).abs()
        low_close = (df['low'] - df['close'].shift()).abs()
        tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
        atr = tr.ewm(span=p['atr_period'], adjust=False).mean()

        # HA color change + EMA slope
        ha_bull = ha_close > ha_open
        ha_bear = ha_close < ha_open
        ema_up = ema > ema.shift(1)
        ema_down = ema < ema.shift(1)

        long_signal = (~ha_bull.shift(1).fillna(False)) & ha_bull & ema_up
        short_signal = (~ha_bear.shift(1).fillna(False)) & ha_bear & ema_down

        signals = []
        sizing = SizingConfig(risk_per_trade_pct=p['risk_pct'])

        for idx in df.index[long_signal | short_signal]:
            row = df.loc[idx]
            direction = 'long' if long_signal.loc[idx] else 'short'
            entry = row['close']
            atr_val = atr.loc[idx]

            if direction == 'long':
                sl = entry - p['atr_mult_sl'] * atr_val
                tp = entry + p['atr_mult_tp'] * atr_val
            else:
                sl = entry + p['atr_mult_sl'] * atr_val
                tp = entry - p['atr_mult_tp'] * atr_val

            lots = calculate_lots(entry, sl, df.index.name or 'EURUSD', sizing)

            signals.append(Signal(
                timestamp=idx,
                symbol=df.index.name or 'EURUSD',
                direction=direction,
                entry_price=entry,
                sl_price=sl,
                tp_price=tp,
                size=lots,
                strategy_name=self.name,
                metadata={'ha_close': ha_close.loc[idx], 'ha_open': ha_open.loc[idx], 'ema': ema.loc[idx], 'atr': atr_val}
            ))

        return signals


class MacdDivergenceStrategy(VectorizedStrategy):
    """MACD Divergence — MACD histogram divergence with price."""
    name = "MACD_Divergence"

    def __init__(
        self,
        macd_fast: int = 12,
        macd_slow: int = 26,
        macd_signal: int = 9,
        atr_period: int = 14,
        atr_mult_sl: float = 2.0,
        atr_mult_tp: float = 2.5,
        risk_pct: float = 0.4,
        lookback: int = 5,
        **kwargs
    ):
        self.params = {
            'macd_fast': macd_fast,
            'macd_slow': macd_slow,
            'macd_signal': macd_signal,
            'atr_period': atr_period,
            'atr_mult_sl': atr_mult_sl,
            'atr_mult_tp': atr_mult_tp,
            'risk_pct': risk_pct,
            'lookback': lookback,
        }

    def generate_signals(self, data: pd.DataFrame, **kwargs) -> list[Signal]:
        df = data.copy()
        p = self.params

        # MACD
        ema_fast = df['close'].ewm(span=p['macd_fast'], adjust=False).mean()
        ema_slow = df['close'].ewm(span=p['macd_slow'], adjust=False).mean()
        macd_line = ema_fast - ema_slow
        signal_line = macd_line.ewm(span=p['macd_signal'], adjust=False).mean()
        histogram = macd_line - signal_line

        # ATR for SL/TP
        high_low = df['high'] - df['low']
        high_close = (df['high'] - df['close'].shift()).abs()
        low_close = (df['low'] - df['close'].shift()).abs()
        tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
        atr = tr.ewm(span=p['atr_period'], adjust=False).mean()

        # Divergence detection
        # Bullish: price makes lower low, MACD makes higher low
        # Bearish: price makes higher high, MACD makes lower high
        lb = p['lookback']

        price_low = df['low'].rolling(lb).min()
        price_high = df['high'].rolling(lb).max()
        hist_low = histogram.rolling(lb).min()
        hist_high = histogram.rolling(lb).max()

        # Bullish divergence
        bull_div = (df['low'] == price_low) & (histogram > hist_low.shift(1))
        # Bearish divergence
        bear_div = (df['high'] == price_high) & (histogram < hist_high.shift(1))

        signals = []
        sizing = SizingConfig(risk_per_trade_pct=p['risk_pct'])

        for idx in df.index[bull_div | bear_div]:
            row = df.loc[idx]
            direction = 'long' if bull_div.loc[idx] else 'short'
            entry = row['close']
            atr_val = atr.loc[idx]

            if direction == 'long':
                sl = entry - p['atr_mult_sl'] * atr_val
                tp = entry + p['atr_mult_tp'] * atr_val
            else:
                sl = entry + p['atr_mult_sl'] * atr_val
                tp = entry - p['atr_mult_tp'] * atr_val

            lots = calculate_lots(entry, sl, df.index.name or 'EURUSD', sizing)

            signals.append(Signal(
                timestamp=idx,
                symbol=df.index.name or 'EURUSD',
                direction=direction,
                entry_price=entry,
                sl_price=sl,
                tp_price=tp,
                size=lots,
                strategy_name=self.name,
                metadata={'macd': macd_line.loc[idx], 'signal': signal_line.loc[idx], 'hist': histogram.loc[idx], 'atr': atr_val}
            ))

        return signals


# ──────────────────────────────────────────────────────────────────────
# VOLATILITY BREAKOUT STRATEGIES
# ──────────────────────────────────────────────────────────────────────

class AtrSqueezeStrategy(VectorizedStrategy):
    """
    ATR Squeeze / Volatility Contraction Breakout.
    Identifies periods of low volatility (ATR squeeze) and trades breakouts.
    Based on concept that low volatility precedes high volatility moves.
    """
    name = "ATR_Squeeze"

    def __init__(
        self,
        atr_period: int = 14,
        squeeze_period: int = 20,        # Lookback for squeeze detection
        squeeze_mult: float = 0.5,       # ATR must be < this * max ATR over period
        breakout_period: int = 20,       # Donchian channel for breakout
        atr_mult_sl: float = 2.0,
        atr_mult_tp: float = 3.0,
        risk_pct: float = 0.5,
        adx_period: int = 14,
        adx_threshold: float = 20.0,
        **kwargs
    ):
        self.params = {
            'atr_period': atr_period,
            'squeeze_period': squeeze_period,
            'squeeze_mult': squeeze_mult,
            'breakout_period': breakout_period,
            'atr_mult_sl': atr_mult_sl,
            'atr_mult_tp': atr_mult_tp,
            'risk_pct': risk_pct,
            'adx_period': adx_period,
            'adx_threshold': adx_threshold,
        }

    def generate_signals(self, data: pd.DataFrame, **kwargs) -> list[Signal]:
        df = data.copy()
        p = self.params

        # ATR
        high_low = df['high'] - df['low']
        high_close = (df['high'] - df['close'].shift()).abs()
        low_close = (df['low'] - df['close'].shift()).abs()
        tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
        atr = tr.ewm(span=p['atr_period'], adjust=False).mean()

        # Squeeze detection: ATR is at historical low
        atr_max = atr.rolling(p['squeeze_period']).max()
        atr_min = atr.rolling(p['squeeze_period']).min()
        squeeze = atr < (p['squeeze_mult'] * atr_max)

        # Donchian channels for breakout
        upper = df['high'].rolling(p['breakout_period']).max()
        lower = df['low'].rolling(p['breakout_period']).min()

        # ADX filter for trend confirmation after breakout
        plus_dm = df['high'].diff()
        minus_dm = -df['low'].diff()
        plus_dm[plus_dm < 0] = 0
        minus_dm[minus_dm < 0] = 0
        plus_di = 100 * plus_dm.ewm(span=p['adx_period'], adjust=False).mean() / atr
        minus_di = 100 * minus_dm.ewm(span=p['adx_period'], adjust=False).mean() / atr
        dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di)
        adx = dx.ewm(span=p['adx_period'], adjust=False).mean()

        trend_up = (plus_di > minus_di) & (adx > p['adx_threshold'])
        trend_down = (minus_di > plus_di) & (adx > p['adx_threshold'])

        # Breakout signals during/after squeeze
        # Long: close breaks upper channel during squeeze + trend up
        # Short: close breaks lower channel during squeeze + trend down
        long_signal = squeeze & (df['close'] > upper.shift(1)) & trend_up
        short_signal = squeeze & (df['close'] < lower.shift(1)) & trend_down

        signals = []
        sizing = SizingConfig(risk_per_trade_pct=p['risk_pct'])

        for idx in df.index[long_signal | short_signal]:
            row = df.loc[idx]
            direction = 'long' if long_signal.loc[idx] else 'short'
            entry = row['close']
            atr_val = atr.loc[idx]

            if direction == 'long':
                sl = entry - p['atr_mult_sl'] * atr_val
                tp = entry + p['atr_mult_tp'] * atr_val
            else:
                sl = entry + p['atr_mult_sl'] * atr_val
                tp = entry - p['atr_mult_tp'] * atr_val

            lots = calculate_lots(entry, sl, df.index.name or 'EURUSD', sizing)

            signals.append(Signal(
                timestamp=idx,
                symbol=df.index.name or 'EURUSD',
                direction=direction,
                entry_price=entry,
                sl_price=sl,
                tp_price=tp,
                size=lots,
                strategy_name=self.name,
                metadata={'atr': atr_val, 'upper': upper.loc[idx], 'lower': lower.loc[idx], 'adx': adx.loc[idx], 'squeeze': squeeze.loc[idx]}
            ))

        return signals


class BollingerSqueezeStrategy(VectorizedStrategy):
    """
    Bollinger Band Squeeze (Volatility Contraction).
    BB width narrows to historical low → breakout trade.
    Classic John Bollinger squeeze setup.
    """
    name = "BB_Squeeze"

    def __init__(
        self,
        bb_period: int = 20,
        bb_dev: float = 2.0,
        squeeze_period: int = 20,        # Lookback for BB width percentile
        squeeze_pct: float = 0.1,        # BB width must be in bottom X%
        breakout_confirm: bool = True,   # Require close outside bands
        atr_period: int = 14,
        atr_mult_sl: float = 2.0,
        atr_mult_tp: float = 3.0,
        risk_pct: float = 0.5,
        **kwargs
    ):
        self.params = {
            'bb_period': bb_period,
            'bb_dev': bb_dev,
            'squeeze_period': squeeze_period,
            'squeeze_pct': squeeze_pct,
            'breakout_confirm': breakout_confirm,
            'atr_period': atr_period,
            'atr_mult_sl': atr_mult_sl,
            'atr_mult_tp': atr_mult_tp,
            'risk_pct': risk_pct,
        }

    def generate_signals(self, data: pd.DataFrame, **kwargs) -> list[Signal]:
        df = data.copy()
        p = self.params

        # Bollinger Bands
        mid = df['close'].rolling(p['bb_period']).mean()
        std = df['close'].rolling(p['bb_period']).std()
        upper = mid + p['bb_dev'] * std
        lower = mid - p['bb_dev'] * std

        # BB Width (normalized)
        bb_width = (upper - lower) / mid
        bb_width_rank = bb_width.rolling(p['squeeze_period']).rank(pct=True)
        squeeze = bb_width_rank <= p['squeeze_pct']

        # ATR for SL/TP
        high_low = df['high'] - df['low']
        high_close = (df['high'] - df['close'].shift()).abs()
        low_close = (df['low'] - df['close'].shift()).abs()
        tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
        atr = tr.ewm(span=p['atr_period'], adjust=False).mean()

        # Breakout signals
        if p['breakout_confirm']:
            # Close breaks bands
            long_signal = squeeze & (df['close'] > upper.shift(1))
            short_signal = squeeze & (df['close'] < lower.shift(1))
        else:
            # Touch bands
            long_signal = squeeze & (df['high'] >= upper.shift(1))
            short_signal = squeeze & (df['low'] <= lower.shift(1))

        signals = []
        sizing = SizingConfig(risk_per_trade_pct=p['risk_pct'])

        for idx in df.index[long_signal | short_signal]:
            row = df.loc[idx]
            direction = 'long' if long_signal.loc[idx] else 'short'
            entry = row['close']
            atr_val = atr.loc[idx]

            if direction == 'long':
                sl = entry - p['atr_mult_sl'] * atr_val
                tp = entry + p['atr_mult_tp'] * atr_val
            else:
                sl = entry + p['atr_mult_sl'] * atr_val
                tp = entry - p['atr_mult_tp'] * atr_val

            lots = calculate_lots(entry, sl, df.index.name or 'EURUSD', sizing)

            signals.append(Signal(
                timestamp=idx,
                symbol=df.index.name or 'EURUSD',
                direction=direction,
                entry_price=entry,
                sl_price=sl,
                tp_price=tp,
                size=lots,
                strategy_name=self.name,
                metadata={'bb_upper': upper.loc[idx], 'bb_lower': lower.loc[idx], 'bb_mid': mid.loc[idx], 'bb_width': bb_width.loc[idx], 'atr': atr_val, 'squeeze': squeeze.loc[idx]}
            ))

        return signals


class NR7InsideDayStrategy(VectorizedStrategy):
    """
    NR7 (Narrow Range 7) / Inside Day Breakout.
    NR7: Current bar has smallest range of last 7 bars.
    Inside Day: Current bar completely inside previous bar.
    Trade breakout of NR7/Inside day high/low.
    """
    name = "NR7_InsideDay"

    def __init__(
        self,
        nr_period: int = 7,              # NR7 lookback
        use_inside_day: bool = True,     # Also trade inside days
        breakout_offset: float = 0.0,    # Points above/below for entry
        atr_period: int = 14,
        atr_mult_sl: float = 1.5,
        atr_mult_tp: float = 2.5,
        risk_pct: float = 0.5,
        adx_period: int = 14,
        adx_threshold: float = 15.0,     # Lower ADX - want breakout from consolidation
        **kwargs
    ):
        self.params = {
            'nr_period': nr_period,
            'use_inside_day': use_inside_day,
            'breakout_offset': breakout_offset,
            'atr_period': atr_period,
            'atr_mult_sl': atr_mult_sl,
            'atr_mult_tp': atr_mult_tp,
            'risk_pct': risk_pct,
            'adx_period': adx_period,
            'adx_threshold': adx_threshold,
        }

    def generate_signals(self, data: pd.DataFrame, **kwargs) -> list[Signal]:
        df = data.copy()
        p = self.params

        # Range of each bar
        bar_range = df['high'] - df['low']

        # NR7: current range is smallest of last nr_period bars
        min_range = bar_range.rolling(p['nr_period']).min()
        nr7 = bar_range == min_range

        # Inside Day: current bar completely inside previous bar
        inside_day = (df['high'] < df['high'].shift(1)) & (df['low'] > df['low'].shift(1))

        # Combine patterns
        pattern = nr7 | (p['use_inside_day'] & inside_day)

        # ATR for SL/TP
        high_low = df['high'] - df['low']
        high_close = (df['high'] - df['close'].shift()).abs()
        low_close = (df['low'] - df['close'].shift()).abs()
        tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
        atr = tr.ewm(span=p['atr_period'], adjust=False).mean()

        # ADX filter
        plus_dm = df['high'].diff()
        minus_dm = -df['low'].diff()
        plus_dm[plus_dm < 0] = 0
        minus_dm[minus_dm < 0] = 0
        plus_di = 100 * plus_dm.ewm(span=p['adx_period'], adjust=False).mean() / atr
        minus_di = 100 * minus_dm.ewm(span=p['adx_period'], adjust=False).mean() / atr
        dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di)
        adx = dx.ewm(span=p['adx_period'], adjust=False).mean()

        # Breakout next bar - enter on break of pattern bar's high/low
        # Long: next bar breaks pattern bar's high
        # Short: next bar breaks pattern bar's low
        pattern_high = df['high'].where(pattern).ffill()
        pattern_low = df['low'].where(pattern).ffill()

        long_signal = (df['high'] > pattern_high.shift(1)) & pattern.shift(1).fillna(False)
        short_signal = (df['low'] < pattern_low.shift(1)) & pattern.shift(1).fillna(False)

        # ADX filter - want breakout from low volatility (lower ADX can work here)
        trend_up = (plus_di > minus_di)
        trend_down = (minus_di > plus_di)

        long_signal = long_signal & trend_up
        short_signal = short_signal & trend_down

        signals = []
        sizing = SizingConfig(risk_per_trade_pct=p['risk_pct'])

        for idx in df.index[long_signal | short_signal]:
            row = df.loc[idx]
            direction = 'long' if long_signal.loc[idx] else 'short'
            entry = row['close']
            atr_val = atr.loc[idx]

            # SL at pattern bar's opposite extreme
            if direction == 'long':
                sl = pattern_low.shift(1).loc[idx]  # Pattern bar's low
                if pd.isna(sl) or sl >= entry:
                    sl = entry - p['atr_mult_sl'] * atr_val
                tp = entry + p['atr_mult_tp'] * atr_val
            else:
                sl = pattern_high.shift(1).loc[idx]  # Pattern bar's high
                if pd.isna(sl) or sl <= entry:
                    sl = entry + p['atr_mult_sl'] * atr_val
                tp = entry - p['atr_mult_tp'] * atr_val

            lots = calculate_lots(entry, sl, df.index.name or 'EURUSD', sizing)

            signals.append(Signal(
                timestamp=idx,
                symbol=df.index.name or 'EURUSD',
                direction=direction,
                entry_price=entry,
                sl_price=sl,
                tp_price=tp,
                size=lots,
                strategy_name=self.name,
                metadata={'pattern_high': pattern_high.loc[idx], 'pattern_low': pattern_low.loc[idx], 'nr7': nr7.loc[idx], 'inside_day': inside_day.loc[idx], 'atr': atr_val}
            ))

        return signals


# ──────────────────────────────────────────────────────────────────────
# SCALPING STRATEGIES
# ──────────────────────────────────────────────────────────────────────

class ScalpingStrategy(VectorizedStrategy):
    """
    High-frequency scalping — fast MA crossover with tight stops.
    Designed for M5/M15 timeframes. Uses EMA ribbon for trend + RSI for entry timing.
    """
    name = "Scalping_EMA_RSI"

    def __init__(
        self,
        ema_fast: int = 9,
        ema_medium: int = 21,
        ema_slow: int = 50,
        rsi_period: int = 7,
        rsi_ob: float = 70.0,
        rsi_os: float = 30.0,
        sl_pips: float = 8.0,
        tp_pips: float = 12.0,
        risk_pct: float = 0.3,
        max_spread_pips: float = 2.0,
        session_filter: bool = True,  # Only trade London/NY overlap
        **kwargs
    ):
        self.params = {
            'ema_fast': ema_fast,
            'ema_medium': ema_medium,
            'ema_slow': ema_slow,
            'rsi_period': rsi_period,
            'rsi_ob': rsi_ob,
            'rsi_os': rsi_os,
            'sl_pips': sl_pips,
            'tp_pips': tp_pips,
            'risk_pct': risk_pct,
            'max_spread_pips': max_spread_pips,
            'session_filter': session_filter,
        }

    def generate_signals(self, data: pd.DataFrame, **kwargs) -> list[Signal]:
        df = data.copy()
        p = self.params

        # EMA ribbon
        ema_f = df['close'].ewm(span=p['ema_fast'], adjust=False).mean()
        ema_m = df['close'].ewm(span=p['ema_medium'], adjust=False).mean()
        ema_s = df['close'].ewm(span=p['ema_slow'], adjust=False).mean()

        # RSI
        delta = df['close'].diff()
        gain = delta.where(delta > 0, 0).rolling(p['rsi_period']).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(p['rsi_period']).mean()
        rs = gain / loss.replace(0, np.nan)
        rsi = 100 - (100 / (1 + rs))

        # Trend direction from EMA ribbon
        trend_up = (ema_f > ema_m) & (ema_m > ema_s)
        trend_down = (ema_f < ema_m) & (ema_m < ema_s)

        # Pullback entries: RSI oversold in uptrend, overbought in downtrend
        long_signal = trend_up & (rsi < p['rsi_os']) & (rsi.shift(1) >= p['rsi_os'])
        short_signal = trend_down & (rsi > p['rsi_ob']) & (rsi.shift(1) <= p['rsi_ob'])

        # Spread filter
        point = 0.0001 if 'JPY' not in (df.index.name or '') else 0.01
        spread_pips = df['spread'] / point
        spread_ok = spread_pips <= p['max_spread_pips']

        # Session filter: London/NY overlap (13:00-17:00 UTC)
        if p['session_filter'] and isinstance(df.index, pd.DatetimeIndex):
            hour = df.index.hour
            session_ok = (hour >= 13) & (hour <= 17)
            long_signal = long_signal & session_ok & spread_ok
            short_signal = short_signal & session_ok & spread_ok
        else:
            long_signal = long_signal & spread_ok
            short_signal = short_signal & spread_ok

        signals = []
        sizing = SizingConfig(risk_per_trade_pct=p['risk_pct'])

        for idx in df.index[long_signal | short_signal]:
            row = df.loc[idx]
            direction = 'long' if long_signal.loc[idx] else 'short'
            entry = row['close']

            point = 0.0001 if 'JPY' not in (df.index.name or '') else 0.01
            if direction == 'long':
                sl = entry - p['sl_pips'] * point
                tp = entry + p['tp_pips'] * point
            else:
                sl = entry + p['sl_pips'] * point
                tp = entry - p['tp_pips'] * point

            lots = calculate_lots(entry, sl, df.index.name or 'EURUSD', sizing)

            signals.append(Signal(
                timestamp=idx,
                symbol=df.index.name or 'EURUSD',
                direction=direction,
                entry_price=entry,
                sl_price=sl,
                tp_price=tp,
                size=lots,
                strategy_name=self.name,
                metadata={'ema_f': ema_f.loc[idx], 'ema_m': ema_m.loc[idx], 'ema_s': ema_s.loc[idx], 'rsi': rsi.loc[idx]}
            ))

        return signals


class ScalpingBollingerStrategy(VectorizedStrategy):
    """
    Bollinger Band scalping — mean reversion on M5/M15.
    Price touches outer band + RSI extreme → fade with tight target.
    """
    name = "Scalping_BB"

    def __init__(
        self,
        bb_period: int = 20,
        bb_dev: float = 2.0,
        rsi_period: int = 7,
        rsi_ob: float = 80.0,
        rsi_os: float = 20.0,
        sl_pips: float = 10.0,
        tp_pips: float = 8.0,  # Target middle band (tighter than SL)
        risk_pct: float = 0.25,
        max_spread_pips: float = 2.0,
        **kwargs
    ):
        self.params = {
            'bb_period': bb_period,
            'bb_dev': bb_dev,
            'rsi_period': rsi_period,
            'rsi_ob': rsi_ob,
            'rsi_os': rsi_os,
            'sl_pips': sl_pips,
            'tp_pips': tp_pips,
            'risk_pct': risk_pct,
            'max_spread_pips': max_spread_pips,
        }

    def generate_signals(self, data: pd.DataFrame, **kwargs) -> list[Signal]:
        df = data.copy()
        p = self.params

        # Bollinger Bands
        mid = df['close'].rolling(p['bb_period']).mean()
        std = df['close'].rolling(p['bb_period']).std()
        upper = mid + p['bb_dev'] * std
        lower = mid - p['bb_dev'] * std

        # RSI
        delta = df['close'].diff()
        gain = delta.where(delta > 0, 0).rolling(p['rsi_period']).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(p['rsi_period']).mean()
        rs = gain / loss.replace(0, np.nan)
        rsi = 100 - (100 / (1 + rs))

        # Mean reversion signals: touch outer band + RSI extreme
        long_signal = (df['close'] <= lower) & (rsi < p['rsi_os'])
        short_signal = (df['close'] >= upper) & (rsi > p['rsi_ob'])

        # Spread filter
        point = 0.0001 if 'JPY' not in (df.index.name or '') else 0.01
        spread_pips = df['spread'] / point
        spread_ok = spread_pips <= p['max_spread_pips']

        long_signal = long_signal & spread_ok
        short_signal = short_signal & spread_ok

        signals = []
        sizing = SizingConfig(risk_per_trade_pct=p['risk_pct'])

        for idx in df.index[long_signal | short_signal]:
            row = df.loc[idx]
            direction = 'long' if long_signal.loc[idx] else 'short'
            entry = row['close']

            point = 0.0001 if 'JPY' not in (df.index.name or '') else 0.01
            if direction == 'long':
                sl = entry - p['sl_pips'] * point
                tp = mid.loc[idx]  # Target middle band
            else:
                sl = entry + p['sl_pips'] * point
                tp = mid.loc[idx]

            lots = calculate_lots(entry, sl, df.index.name or 'EURUSD', sizing)

            signals.append(Signal(
                timestamp=idx,
                symbol=df.index.name or 'EURUSD',
                direction=direction,
                entry_price=entry,
                sl_price=sl,
                tp_price=tp,
                size=lots,
                strategy_name=self.name,
                metadata={'bb_upper': upper.loc[idx], 'bb_lower': lower.loc[idx], 'bb_mid': mid.loc[idx], 'rsi': rsi.loc[idx]}
            ))

        return signals


# ──────────────────────────────────────────────────────────────────────
# MULTI-TIMEFRAME STRATEGIES (Gate 4)
# ──────────────────────────────────────────────────────────────────────

class MultiTimeframeTrendStrategy(VectorizedStrategy):
    """
    Multi-Timeframe Trend Following — D1 trend filter, H4 entry.
    Gate 4 requirement: directional consistency across timeframes.
    Uses higher TF for trend direction, lower TF for pullback entries.
    """
    name = "MultiTF_Trend"

    def __init__(
        self,
        # Higher TF (trend)
        trend_tf: str = 'D1',
        trend_fast: int = 20,
        trend_slow: int = 50,
        trend_ma_type: Literal['SMA', 'EMA'] = 'EMA',
        # Lower TF (entry)
        entry_tf: str = 'H4',
        entry_fast: int = 10,
        entry_slow: int = 20,
        entry_ma_type: Literal['SMA', 'EMA'] = 'EMA',
        # Risk
        atr_period: int = 14,
        atr_mult_sl: float = 1.5,
        atr_mult_tp: float = 2.5,
        risk_pct: float = 0.5,
        max_spread_pips: float = 30.0,
        **kwargs
    ):
        self.params = {
            'trend_tf': trend_tf,
            'trend_fast': trend_fast,
            'trend_slow': trend_slow,
            'trend_ma_type': trend_ma_type,
            'entry_tf': entry_tf,
            'entry_fast': entry_fast,
            'entry_slow': entry_slow,
            'entry_ma_type': entry_ma_type,
            'atr_period': atr_period,
            'atr_mult_sl': atr_mult_sl,
            'atr_mult_tp': atr_mult_tp,
            'risk_pct': risk_pct,
            'max_spread_pips': max_spread_pips,
        }

    def generate_signals(self, data: pd.DataFrame, **kwargs) -> list[Signal]:
        """
        This strategy requires external data loading for the higher TF.
        The trend direction is passed via kwargs['trend_data'].
        """
        df = data.copy()
        p = self.params

        # Get trend direction from higher TF data (passed in kwargs)
        trend_data = kwargs.get('trend_data')
        if trend_data is None:
            return []

        # Calculate trend MAs on higher TF
        if p['trend_ma_type'] == 'EMA':
            trend_fast_ma = trend_data['close'].ewm(span=p['trend_fast'], adjust=False).mean()
            trend_slow_ma = trend_data['close'].ewm(span=p['trend_slow'], adjust=False).mean()
        else:
            trend_fast_ma = trend_data['close'].rolling(p['trend_fast']).mean()
            trend_slow_ma = trend_data['close'].rolling(p['trend_slow']).mean()

        trend_up = trend_fast_ma > trend_slow_ma
        trend_down = trend_fast_ma < trend_slow_ma

        # Resample trend to entry TF (forward fill)
        trend_up_resampled = trend_up.reindex(df.index, method='ffill')
        trend_down_resampled = trend_down.reindex(df.index, method='ffill')

        # Entry MAs on current TF
        if p['entry_ma_type'] == 'EMA':
            entry_fast_ma = df['close'].ewm(span=p['entry_fast'], adjust=False).mean()
            entry_slow_ma = df['close'].ewm(span=p['entry_slow'], adjust=False).mean()
        else:
            entry_fast_ma = df['close'].rolling(p['entry_fast']).mean()
            entry_slow_ma = df['close'].rolling(p['entry_slow']).mean()

        # Pullback entry: price pulls back to entry MA in trend direction
        entry_fast_above = entry_fast_ma > entry_slow_ma
        entry_crossover_long = (~entry_fast_above.shift(1).fillna(False)) & entry_fast_above
        entry_crossover_short = entry_fast_above.shift(1).fillna(False) & (~entry_fast_above)

        # ATR for SL/TP
        high_low = df['high'] - df['low']
        high_close = (df['high'] - df['close'].shift()).abs()
        low_close = (df['low'] - df['close'].shift()).abs()
        tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
        atr = tr.ewm(span=p['atr_period'], adjust=False).mean()

        # Spread filter
        point = 0.0001 if 'JPY' not in (df.index.name or '') else 0.01
        spread_pips = df['spread'] / point
        spread_ok = spread_pips <= p['max_spread_pips']

        # Combined signals: trend direction + entry crossover + spread
        long_signal = trend_up_resampled & entry_crossover_long & spread_ok
        short_signal = trend_down_resampled & entry_crossover_short & spread_ok

        signals = []
        sizing = SizingConfig(risk_per_trade_pct=p['risk_pct'])

        for idx in df.index[long_signal | short_signal]:
            row = df.loc[idx]
            direction = 'long' if long_signal.loc[idx] else 'short'
            entry = row['close']
            atr_val = atr.loc[idx]

            if direction == 'long':
                sl = entry - p['atr_mult_sl'] * atr_val
                tp = entry + p['atr_mult_tp'] * atr_val
            else:
                sl = entry + p['atr_mult_sl'] * atr_val
                tp = entry - p['atr_mult_tp'] * atr_val

            lots = calculate_lots(entry, sl, df.index.name or 'EURUSD', sizing)

            signals.append(Signal(
                timestamp=idx,
                symbol=df.index.name or 'EURUSD',
                direction=direction,
                entry_price=entry,
                sl_price=sl,
                tp_price=tp,
                size=lots,
                strategy_name=self.name,
                metadata={
                    'trend_fast': trend_fast_ma.iloc[-1] if len(trend_fast_ma) > 0 else 0,
                    'trend_slow': trend_slow_ma.iloc[-1] if len(trend_slow_ma) > 0 else 0,
                    'entry_fast': entry_fast_ma.loc[idx],
                    'entry_slow': entry_slow_ma.loc[idx],
                    'atr': atr_val
                }
            ))

        return signals


class MultiTimeframeDonchianStrategy(VectorizedStrategy):
    """
    Multi-Timeframe Donchian — D1 trend (ADX), H4 breakout entry.
    Higher TF confirms trend, lower TF times breakout.
    """
    name = "MultiTF_Donchian"

    def __init__(
        self,
        trend_tf: str = 'D1',
        trend_adx_period: int = 14,
        trend_adx_threshold: float = 25.0,
        entry_tf: str = 'H4',
        entry_period: int = 20,
        exit_period: int = 10,
        atr_period: int = 14,
        atr_mult_sl: float = 1.5,
        atr_mult_tp: float = 2.5,
        risk_pct: float = 0.5,
        **kwargs
    ):
        self.params = {
            'trend_tf': trend_tf,
            'trend_adx_period': trend_adx_period,
            'trend_adx_threshold': trend_adx_threshold,
            'entry_tf': entry_tf,
            'entry_period': entry_period,
            'exit_period': exit_period,
            'atr_period': atr_period,
            'atr_mult_sl': atr_mult_sl,
            'atr_mult_tp': atr_mult_tp,
            'risk_pct': risk_pct,
        }

    def generate_signals(self, data: pd.DataFrame, **kwargs) -> list[Signal]:
        df = data.copy()
        p = self.params

        # Get trend data from higher TF
        trend_data = kwargs.get('trend_data')
        if trend_data is None:
            return []

        # Calculate ADX on higher TF
        high_low = trend_data['high'] - trend_data['low']
        high_close = (trend_data['high'] - trend_data['close'].shift()).abs()
        low_close = (trend_data['low'] - trend_data['close'].shift()).abs()
        tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
        atr_trend = tr.ewm(span=p['trend_adx_period'], adjust=False).mean()

        plus_dm = trend_data['high'].diff()
        minus_dm = -trend_data['low'].diff()
        plus_dm[plus_dm < 0] = 0
        minus_dm[minus_dm < 0] = 0
        plus_di = 100 * plus_dm.ewm(span=p['trend_adx_period'], adjust=False).mean() / atr_trend
        minus_di = 100 * minus_dm.ewm(span=p['trend_adx_period'], adjust=False).mean() / atr_trend
        dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di)
        adx = dx.ewm(span=p['trend_adx_period'], adjust=False).mean()

        trend_up = (plus_di > minus_di) & (adx > p['trend_adx_threshold'])
        trend_down = (minus_di > plus_di) & (adx > p['trend_adx_threshold'])

        # Resample to entry TF
        trend_up_resampled = trend_up.reindex(df.index, method='ffill')
        trend_down_resampled = trend_down.reindex(df.index, method='ffill')

        # Donchian channels on entry TF
        upper = df['high'].rolling(p['entry_period']).max()
        lower = df['low'].rolling(p['entry_period']).min()

        # ATR for SL/TP
        high_low = df['high'] - df['low']
        high_close = (df['high'] - df['close'].shift()).abs()
        low_close = (df['low'] - df['close'].shift()).abs()
        tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
        atr = tr.ewm(span=p['atr_period'], adjust=False).mean()

        # Breakout signals with trend filter
        long_signal = trend_up_resampled & (df['close'] > upper.shift(1))
        short_signal = trend_down_resampled & (df['close'] < lower.shift(1))

        signals = []
        sizing = SizingConfig(risk_per_trade_pct=p['risk_pct'])

        for idx in df.index[long_signal | short_signal]:
            row = df.loc[idx]
            direction = 'long' if long_signal.loc[idx] else 'short'
            entry = row['close']
            atr_val = atr.loc[idx]

            if direction == 'long':
                sl = entry - p['atr_mult_sl'] * atr_val
                tp = entry + p['atr_mult_tp'] * atr_val
            else:
                sl = entry + p['atr_mult_sl'] * atr_val
                tp = entry - p['atr_mult_tp'] * atr_val

            lots = calculate_lots(entry, sl, df.index.name or 'EURUSD', sizing)

            signals.append(Signal(
                timestamp=idx,
                symbol=df.index.name or 'EURUSD',
                direction=direction,
                entry_price=entry,
                sl_price=sl,
                tp_price=tp,
                size=lots,
                strategy_name=self.name,
                metadata={
                    'trend_adx': adx.iloc[-1] if len(adx) > 0 else 0,
                    'upper': upper.loc[idx],
                    'lower': lower.loc[idx],
                    'atr': atr_val
                }
            ))

        return signals


def _get_pip_info(symbol: str, entry_price: float = None):
    """Get pip size and pip value per lot for a symbol."""
    symbol_upper = symbol.upper()
    if any(s in symbol_upper for s in ['XAU', 'XAG', 'GOLD', 'SILVER']):
        return 0.01, 1.0
    elif any(s in symbol_upper for s in ['US30', 'US100', 'US500', 'SPX', 'NDX', 'DJI']):
        return 1.0, 1.0
    elif any(s in symbol_upper for s in ['BTC', 'ETH', 'CRYPTO']):
        return 1.0, 1.0
    elif any(s in symbol_upper for s in ['NQ', 'ES', 'YM', 'RTY', 'GC', 'SI', 'CL', 'ZB', 'ZN']):
        return 1.0, 10.0
    elif 'JPY' in symbol_upper:
        price = entry_price or 100.0
        return 0.01, 1000.0 / price
    else:
        return 0.0001, 10.0


# ──────────────────────────────────────────────────────────────────────
# VECTORIZED BACKTEST ENGINE
# ──────────────────────────────────────────────────────────────────────

@dataclass
class BacktestConfig:
    """Backtest configuration."""
    initial_balance: float = 100_000.0
    leverage: float = 100.0
    margin_call_pct: float = 50.0
    stop_out_pct: float = 20.0
    max_positions: int = 10
    allow_hedging: bool = False


@dataclass
class BacktestResult:
    """Complete backtest result."""
    trades: TradeList
    equity_curve: pd.Series
    daily_returns: pd.Series
    config: BacktestConfig
    strategy_name: str
    symbol: str
    timeframe: str
    data_period: tuple[pd.Timestamp, pd.Timestamp]
    metrics: dict = field(default_factory=dict)


class VectorizedBacktester:
    """
    High-performance vectorized backtest engine.
    Processes signals bar-by-bar with realistic execution simulation.
    """

    def __init__(self, config: BacktestConfig | None = None):
        self.config = config or BacktestConfig()

    def run(
        self,
        strategy: VectorizedStrategy,
        data: pd.DataFrame,
        cost_model: CostModel | None = None,
        sizing: SizingConfig | None = None,
        progress: bool = True
    ) -> BacktestResult:
        """
        Run vectorized backtest.

        Args:
            strategy: Strategy instance with generate_signals()
            data: OHLCV DataFrame with DatetimeIndex
            cost_model: Cost model (auto-selected if None)
            sizing: Position sizing config
            progress: Show progress

        Returns:
            BacktestResult with trades, equity curve, metrics
        """
        symbol = data.index.name or 'UNKNOWN'
        cost_model = cost_model or get_cost_model(symbol)
        sizing = sizing or SizingConfig(account_balance=self.config.initial_balance)

        # Generate all signals upfront (pass any extra attributes from strategy)
        signals = strategy.generate_signals(data, **getattr(strategy, '_extra_signal_kwargs', {}))
        if not signals:
            return self._empty_result(strategy, data, symbol)

        # Sort signals by time
        signals.sort(key=lambda s: s.timestamp)

        # Convert data to arrays for speed
        timestamps = data.index.values
        opens = data['open'].values
        highs = data['high'].values
        lows = data['low'].values
        closes = data['close'].values
        spreads = data['spread'].values

        # State
        balance = self.config.initial_balance
        equity = balance
        positions: list[dict] = []  # Open positions
        trades_list: list[Trade] = []
        equity_curve = []
        daily_pnl = {}

        # Signal pointer
        sig_idx = 0
        n_signals = len(signals)

        # Symbol-specific pip calculation
        pip_size, pip_value_per_lot = _get_pip_info(symbol)

        # Bar-by-bar simulation
        for i, ts in enumerate(timestamps):
            ts_pd = pd.Timestamp(ts)
            # Ensure timezone-aware for comparison with signals
            if ts_pd.tz is None:
                ts_pd = ts_pd.tz_localize('UTC')
            date_key = ts_pd.date()

            # Check exits for open positions FIRST (using current bar's high/low)
            remaining = []
            for pos in positions:
                exit_price = None
                exit_reason = None

                if pos['direction'] == 'long':
                    # Check SL
                    if lows[i] <= pos['sl']:
                        exit_price = pos['sl']
                        exit_reason = 'SL'
                    # Check TP
                    elif highs[i] >= pos['tp']:
                        exit_price = pos['tp']
                        exit_reason = 'TP'
                else:  # short
                    # Check SL
                    if highs[i] >= pos['sl']:
                        exit_price = pos['sl']
                        exit_reason = 'SL'
                    # Check TP
                    elif lows[i] <= pos['tp']:
                        exit_price = pos['tp']
                        exit_reason = 'TP'

                if exit_price is not None:
                    # Calculate P&L
                    if pos['direction'] == 'long':
                        pips = (exit_price - pos['entry_price']) / pip_size
                    else:
                        pips = (pos['entry_price'] - exit_price) / pip_size

                    gross_pnl = pips * pos['size'] * pip_value_per_lot

                    # Costs
                    spread_pips = spreads[i] / pip_size
                    costs = cost_model.round_trip_cost(spread_pips, pos['size'])
                    net_pnl = gross_pnl - costs

                    # Commission + swap (simplified)
                    commission = cost_model.commission_per_lot * pos['size']
                    swap = 0  # Could add overnight swap

                    balance += net_pnl

                    trade = Trade(
                        entry_time=pos['entry_time'],
                        exit_time=ts_pd if ts_pd.tz is not None else ts_pd.tz_localize('UTC'),
                        symbol=symbol,
                        direction=pos['direction'],
                        entry_price=pos['entry_price'],
                        exit_price=exit_price,
                        size=pos['size'],
                        pnl=net_pnl,
                        commission=commission,
                        swap=swap,
                        strategy=strategy.name,
                        account=str(self.config.initial_balance),
                        ticket=str(pos['ticket'])
                    )
                    trades_list.append(trade)

                    daily_pnl[date_key] = daily_pnl.get(date_key, 0) + net_pnl
                else:
                    remaining.append(pos)

            positions = remaining

            # THEN process new signals at this bar (execute at NEXT bar open)
            # We queue them for next iteration
            while sig_idx < n_signals and signals[sig_idx].timestamp <= ts_pd:
                sig = signals[sig_idx]

                # Handle 'close' signals - close matching position at next bar open
                if sig.direction == 'close':
                    # Find position to close (match by symbol and optionally direction)
                    target_direction = sig.metadata.get('position_side') if sig.metadata else None
                    for pos in positions:
                        if target_direction is None or pos['direction'] == target_direction:
                            # Close at next bar open
                            if i + 1 < len(timestamps):
                                exit_price = opens[i + 1]
                            else:
                                exit_price = closes[i]
                            _, pip_val = _get_pip_info(symbol, pos['entry_price'])
                            if pos['direction'] == 'long':
                                pips = (exit_price - pos['entry_price']) / pip_size
                            else:
                                pips = (pos['entry_price'] - exit_price) / pip_size
                            gross_pnl = pips * pos['size'] * pip_val
                            spread_pips = spreads[i] / pip_size
                            costs = cost_model.round_trip_cost(spread_pips, pos['size'])
                            net_pnl = gross_pnl - costs
                            balance += net_pnl

                            trade = Trade(
                                entry_time=pos['entry_time'],
                                exit_time=pd.Timestamp(timestamps[i + 1]).tz_localize('UTC') if i + 1 < len(timestamps) else ts_pd,
                                symbol=symbol,
                                direction=pos['direction'],
                                entry_price=pos['entry_price'],
                                exit_price=exit_price,
                                size=pos['size'],
                                pnl=net_pnl,
                                commission=cost_model.commission_per_lot * pos['size'],
                                swap=0,
                                strategy=strategy.name,
                                account=str(self.config.initial_balance),
                                ticket=str(pos['ticket'])
                            )
                            trades_list.append(trade)
                            daily_pnl[date_key] = daily_pnl.get(date_key, 0) + net_pnl
                            positions.remove(pos)
                            break
                    sig_idx += 1
                    continue

                # Store entry signal for execution at next bar
                if i + 1 < len(timestamps):
                    # Execute at next bar's open
                    next_open = opens[i + 1]
                    # Recalculate SL/TP based on next open
                    if sig.direction == 'long':
                        sl = next_open - (sig.entry_price - sig.sl_price)  # Same distance
                        tp = next_open + (sig.tp_price - sig.entry_price)
                    else:
                        sl = next_open + (sig.sl_price - sig.entry_price)
                        tp = next_open - (sig.entry_price - sig.tp_price)

                    if len(positions) < self.config.max_positions:
                        margin_req = calculate_margin(symbol, sig.size, next_open, self.config.leverage)
                        if margin_req <= equity * (1 - self.config.margin_call_pct / 100):
                            positions.append({
                                'ticket': len(trades_list) + 1,
                                'direction': sig.direction,
                                'entry_price': next_open,
                                'sl': sl,
                                'tp': tp,
                                'size': sig.size,
                                'entry_time': pd.Timestamp(timestamps[i + 1]).tz_localize('UTC') if pd.Timestamp(timestamps[i + 1]).tz is None else pd.Timestamp(timestamps[i + 1]),
                                'entry_idx': i + 1,
                                'cost_paid': False
                            })
                sig_idx += 1

            # Update equity (mark-to-market)
            unrealized = 0
            for pos in positions:
                _, pip_val = _get_pip_info(symbol, pos['entry_price'])
                if pos['direction'] == 'long':
                    pips = (closes[i] - pos['entry_price']) / pip_size
                else:
                    pips = (pos['entry_price'] - closes[i]) / pip_size
                unrealized += pips * pos['size'] * pip_val

            equity = balance + unrealized
            equity_curve.append(equity)

            # Margin call / stop out check
            if equity < balance * self.config.stop_out_pct / 100:
                # Liquidate all
                for pos in positions:
                    exit_price = closes[i]
                    _, pip_val = _get_pip_info(symbol, pos['entry_price'])
                    if pos['direction'] == 'long':
                        pips = (exit_price - pos['entry_price']) / pip_size
                    else:
                        pips = (pos['entry_price'] - exit_price) / pip_size
                    gross_pnl = pips * pos['size'] * pip_val
                    spread_pips = spreads[i] / pip_size
                    costs = cost_model.round_trip_cost(spread_pips, pos['size'])
                    net_pnl = gross_pnl - costs
                    balance += net_pnl

                    trade = Trade(
                        entry_time=pos['entry_time'],
                        exit_time=ts_pd if ts_pd.tz is not None else ts_pd.tz_localize('UTC'),
                        symbol=symbol,
                        direction=pos['direction'],
                        entry_price=pos['entry_price'],
                        exit_price=exit_price,
                        size=pos['size'],
                        pnl=net_pnl,
                        commission=cost_model.commission_per_lot * pos['size'],
                        swap=0,
                        strategy=strategy.name,
                        account=str(self.config.initial_balance),
                        ticket=str(pos['ticket'])
                    )
                    trades_list.append(trade)
                    daily_pnl[date_key] = daily_pnl.get(date_key, 0) + net_pnl
                positions = []
                equity = balance

        # Close any remaining positions at end
        final_price = closes[-1]
        final_ts = pd.Timestamp(timestamps[-1])
        if final_ts.tz is None:
            final_ts = final_ts.tz_localize('UTC')
        for pos in positions:
            _, pip_val = _get_pip_info(symbol, pos['entry_price'])
            if pos['direction'] == 'long':
                pips = (final_price - pos['entry_price']) / pip_size
            else:
                pips = (pos['entry_price'] - final_price) / pip_size
            gross_pnl = pips * pos['size'] * pip_val
            spread_pips = spreads[-1] / pip_size
            costs = cost_model.round_trip_cost(spread_pips, pos['size'])
            net_pnl = gross_pnl - costs
            balance += net_pnl

            trade = Trade(
                entry_time=pos['entry_time'],
                exit_time=final_ts,
                symbol=symbol,
                direction=pos['direction'],
                entry_price=pos['entry_price'],
                exit_price=final_price,
                size=pos['size'],
                pnl=net_pnl,
                commission=cost_model.commission_per_lot * pos['size'],
                swap=0,
                strategy=strategy.name,
                account=str(self.config.initial_balance),
                ticket=str(pos['ticket'])
            )
            trades_list.append(trade)
            daily_pnl[final_ts.date()] = daily_pnl.get(final_ts.date(), 0) + net_pnl

        # Build result
        trade_list = TradeList(trades_list)
        equity_series = pd.Series(equity_curve, index=timestamps, name='equity')
        daily_series = pd.Series(daily_pnl, name='daily_pnl')

        return BacktestResult(
            trades=trade_list,
            equity_curve=equity_series,
            daily_returns=daily_series / self.config.initial_balance,
            config=self.config,
            strategy_name=strategy.name,
            symbol=symbol,
            timeframe=data.attrs.get('timeframe', 'UNKNOWN'),
            data_period=(pd.Timestamp(timestamps[0]), pd.Timestamp(timestamps[-1])),
            metrics=trade_list.summary_stats()
        )

    def _empty_result(self, strategy, data, symbol) -> BacktestResult:
        return BacktestResult(
            trades=TradeList([]),
            equity_curve=pd.Series([self.config.initial_balance] * len(data), index=data.index),
            daily_returns=pd.Series([0.0] * len(data), index=data.index),
            config=self.config,
            strategy_name=strategy.name,
            symbol=symbol,
            timeframe=data.attrs.get('timeframe', 'UNKNOWN'),
            data_period=(data.index[0], data.index[-1]),
            metrics={}
        )


# ──────────────────────────────────────────────────────────────────────
# PARAMETER SWEEP / OPTIMIZATION
# ──────────────────────────────────────────────────────────────────────

from itertools import product
from concurrent.futures import ProcessPoolExecutor, as_completed


def _run_one_sweep(args_tuple):
    """Module-level function for pickling in multiprocessing."""
    strategy_class, config, data, params_dict = args_tuple
    strategy = strategy_class(**params_dict)
    bt = VectorizedBacktester(config)
    result = bt.run(strategy, data)
    stats = result.trades.summary_stats()
    return {**params_dict, **stats}


def run_param_sweep(
    strategy_class: type,
    param_grid: dict[str, list],
    data: pd.DataFrame,
    config: BacktestConfig | None = None,
    n_jobs: int = 4,
    metric: str = 'profit_factor'
) -> pd.DataFrame:
    """
    Run parameter sweep in parallel.

    Args:
        strategy_class: VectorizedStrategy subclass
        param_grid: Dict of param_name -> list of values
        data: OHLCV data
        config: Backtest config
        n_jobs: Parallel workers
        metric: Metric to optimize ('profit_factor', 'sharpe', 'total_pnl', 'max_dd')

    Returns:
        DataFrame with params + metrics for each combination
    """
    keys = list(param_grid.keys())
    values = list(param_grid.values())
    combinations = list(product(*values))

    # Prepare arguments for parallel execution
    args_list = [(strategy_class, config, data, dict(zip(keys, combo))) for combo in combinations]

    results = []
    with ProcessPoolExecutor(max_workers=n_jobs) as executor:
        futures = [executor.submit(_run_one_sweep, args) for args in args_list]
        for fut in as_completed(futures):
            results.append(fut.result())

    df = pd.DataFrame(results)
    df = df.sort_values(metric, ascending=False)
    return df


# ──────────────────────────────────────────────────────────────────────
# CLI ENTRY POINT
# ──────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Vectorized Backtest Engine")
    parser.add_argument('--symbol', default='EURUSD', help='Symbol to test')
    parser.add_argument('--timeframe', default='M15', help='Timeframe')
    parser.add_argument('--source', default='dukascopy', choices=['dukascopy', 'cme', 'parquet', 'csv'])
    parser.add_argument('--start', default='2022-01-01', help='Start date')
    parser.add_argument('--end', default='2022-12-31', help='End date')
    parser.add_argument('--strategy', default='ma_cross', choices=['ma_cross', 'donchian', 'orb', 'atr_squeeze', 'bb_squeeze', 'nr7', 'scalping_ema', 'scalping_bb'])
    parser.add_argument('--balance', type=float, default=100000, help='Initial balance')
    parser.add_argument('--sweep', action='store_true', help='Run parameter sweep')
    parser.add_argument('--output', help='Output JSON path')

    args = parser.parse_args()

    # Load data
    spec = DataSpec(
        symbol=args.symbol,
        timeframe=args.timeframe,
        source=args.source,
        start=args.start,
        end=args.end
    )
    data = load_data(spec)
    data.attrs['timeframe'] = args.timeframe
    data.index.name = args.symbol

    print(f"Loaded {len(data)} bars for {args.symbol} {args.timeframe} ({args.start} to {args.end})")

    # Select strategy
    if args.strategy == 'ma_cross':
        strategy = MACrossoverStrategy()
    elif args.strategy == 'donchian':
        strategy = DonchianBreakoutStrategy()
    elif args.strategy == 'orb':
        strategy = OpeningRangeBreakoutStrategy()
    elif args.strategy == 'atr_squeeze':
        strategy = AtrSqueezeStrategy()
    elif args.strategy == 'bb_squeeze':
        strategy = BollingerSqueezeStrategy()
    elif args.strategy == 'nr7':
        strategy = NR7InsideDayStrategy()
    elif args.strategy == 'scalping_ema':
        strategy = ScalpingStrategy()
    elif args.strategy == 'scalping_bb':
        strategy = ScalpingBollingerStrategy()
    else:
        raise ValueError(f"Unknown strategy: {args.strategy}")

    # Run backtest
    config = BacktestConfig(initial_balance=args.balance)
    bt = VectorizedBacktester(config)
    result = bt.run(strategy, data)

    # Print results
    stats = result.metrics
    print(f"\n=== {strategy.name} Backtest Results ===")
    print(f"Trades: {stats.get('total_trades', 0)}")
    print(f"Win Rate: {stats.get('win_rate', 0):.2f}%")
    print(f"Profit Factor: {stats.get('profit_factor', 0):.2f}")
    print(f"Total P&L: ${stats.get('total_pnl', 0):,.2f}")
    print(f"Max Drawdown: {stats.get('max_drawdown_pct', 0):.2f}%")
    print(f"Sharpe: {stats.get('sharpe_ratio', 0):.3f}")

    # Save if requested
    if args.output:
        output = {
            'strategy': strategy.name,
            'params': strategy.get_params(),
            'symbol': args.symbol,
            'timeframe': args.timeframe,
            'period': f"{args.start} to {args.end}",
            'metrics': stats,
            'equity_final': float(result.equity_curve.iloc[-1])
        }
        with open(args.output, 'w') as f:
            json.dump(output, f, indent=2, default=str)
        print(f"\nSaved to {args.output}")

    # Parameter sweep
    if args.sweep:
        print("\nRunning parameter sweep...")
        if args.strategy == 'ma_cross':
            param_grid = {
                'fast_period': [5, 10, 15, 20],
                'slow_period': [20, 30, 40, 50, 60],
                'sl_pips': [100, 150, 200, 250],
                'tp_pips': [200, 300, 400, 500],
            }
            strategy_class = MACrossoverStrategy
        elif args.strategy == 'donchian':
            param_grid = {
                'entry_period': [10, 20, 30, 40],
                'exit_period': [5, 10, 15, 20],
                'atr_mult_sl': [1.0, 1.5, 2.0, 2.5],
                'atr_mult_tp': [2.0, 3.0, 4.0, 5.0],
            }
            strategy_class = DonchianBreakoutStrategy
        elif args.strategy == 'orb':
            param_grid = {}
            strategy_class = OpeningRangeBreakoutStrategy
        elif args.strategy == 'atr_squeeze':
            param_grid = {
                'squeeze_mult': [0.3, 0.5, 0.7],
                'breakout_period': [10, 20, 30],
                'atr_mult_sl': [1.5, 2.0, 2.5],
                'atr_mult_tp': [2.0, 3.0, 4.0],
            }
            strategy_class = AtrSqueezeStrategy
        elif args.strategy == 'bb_squeeze':
            param_grid = {
                'squeeze_pct': [0.05, 0.1, 0.15, 0.2],
                'breakout_confirm': [True, False],
                'atr_mult_sl': [1.5, 2.0, 2.5],
                'atr_mult_tp': [2.0, 3.0, 4.0],
            }
            strategy_class = BollingerSqueezeStrategy
        elif args.strategy == 'nr7':
            param_grid = {
                'use_inside_day': [True, False],
                'atr_mult_sl': [1.0, 1.5, 2.0],
                'atr_mult_tp': [2.0, 2.5, 3.0],
            }
            strategy_class = NR7InsideDayStrategy
        elif args.strategy == 'scalping_ema':
            param_grid = {
                'ema_fast': [5, 9, 12],
                'ema_medium': [21, 26],
                'ema_slow': [50, 60],
                'rsi_period': [7, 9],
                'sl_pips': [6, 8, 10],
                'tp_pips': [10, 12, 15],
                'risk_pct': [0.2, 0.3],
                'max_spread_pips': [1.5, 2.0],
            }
            strategy_class = ScalpingStrategy
        elif args.strategy == 'scalping_bb':
            param_grid = {
                'bb_period': [20],
                'bb_dev': [2.0, 2.5],
                'rsi_period': [7, 9],
                'rsi_ob': [75, 80, 85],
                'rsi_os': [15, 20, 25],
                'sl_pips': [8, 10, 12],
                'tp_pips': [6, 8, 10],
                'risk_pct': [0.2, 0.25],
                'max_spread_pips': [1.5, 2.0],
            }
            strategy_class = ScalpingBollingerStrategy
        else:
            param_grid = {}
            strategy_class = None

        if strategy_class and param_grid:
            sweep_results = run_param_sweep(
                strategy_class,
                param_grid,
                data,
                config,
                n_jobs=4
            )
            print(f"\nTop 10 by profit_factor:")
            available_cols = [c for c in ['profit_factor', 'total_pnl', 'max_drawdown_pct', 'win_rate', 'total_trades', 'largest_loss'] if c in sweep_results.columns]
            print(sweep_results.head(10)[list(param_grid.keys()) + available_cols].to_string())