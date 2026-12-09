"""Breakout strategy translator for LEAN."""

from typing import Any
from .base import StrategyTranslator, StrategyTemplate, ParameterRegistry, ParameterSpec


class BreakoutTranslator(StrategyTranslator):
    """
    Translates breakout strategies to LEAN algorithms.

    Supports:
    - Donchian Channel breakout
    - Keltner Channel breakout
    - Opening Range breakout
    """

    def __init__(self, lean_symbol: str, data_class_name: str):
        super().__init__(lean_symbol, data_class_name)
        self._param_registry = self._build_param_registry()

    def _build_param_registry(self) -> ParameterRegistry:
        return ParameterRegistry().add(ParameterSpec(
            "lookback", int, 20, "Donchian channel lookback period", 5, 500
        )).add(ParameterSpec(
            "entry_type", str, "donchian", "Entry type: 'donchian', 'keltner', 'opening_range'",
            min_val=None, max_val=None
        )).add(ParameterSpec(
            "atr_period", int, 14, "ATR period for Keltner/volatility", 5, 100
        )).add(ParameterSpec(
            "atr_mult", float, 2.0, "ATR multiplier for Keltner channels", 0.5, 5.0
        )).add(ParameterSpec(
            "opening_range_minutes", int, 30, "Opening range duration in minutes", 5, 120
        )).add(ParameterSpec(
            "exit_type", str, "atr_trailing", "Exit type: 'atr_trailing', 'fixed_tp_sl', 'opposite_breakout'",
        )).add(ParameterSpec(
            "atr_trail_mult", float, 2.0, "ATR trailing stop multiplier", 0.5, 5.0
        )).add(ParameterSpec(
            "take_profit_atr", float, 3.0, "Take profit in ATR units (fixed_tp_sl)", 0.5, 10.0
        )).add(ParameterSpec(
            "stop_loss_atr", float, 1.5, "Stop loss in ATR units (fixed_tp_sl)", 0.5, 5.0
        )).add(ParameterSpec(
            "risk_pct", float, 0.01, "Risk per trade as fraction of equity", 0.001, 0.1
        )).add(ParameterSpec(
            "max_positions", int, 1, "Max concurrent positions", 1, 10
        )).add(ParameterSpec(
            "session_filter", str, "all", "Session filter: 'all', 'rth', 'eth'",
        ))

    def get_template(self) -> StrategyTemplate:
        return StrategyTemplate(
            name="breakout",
            python_code='''
from AlgorithmImports import *
from datetime import timedelta

class {data_class}(QCAlgorithm):
    def Initialize(self):
        self.SetStartDate({start_year}, {start_month}, {start_day})
        self.SetEndDate({end_year}, {end_month}, {end_day})
        self.SetCash({cash})

        # Add custom data
        self.AddData({data_class}, "{lean_symbol}", Resolution.{resolution})
        self.symbol = self.Securities["{lean_symbol}"]

        # Parameters
        self.lookback = {lookback}
        self.entry_type = "{entry_type}"
        self.atr_period = {atr_period}
        self.atr_mult = {atr_mult}
        self.opening_range_minutes = {opening_range_minutes}
        self.exit_type = "{exit_type}"
        self.atr_trail_mult = {atr_trail_mult}
        self.take_profit_atr = {take_profit_atr}
        self.stop_loss_atr = {stop_loss_atr}
        self.risk_pct = {risk_pct}
        self.max_positions = {max_positions}
        self.session_filter = "{session_filter}"

        # Indicators
        self.atr = self.ATR("{lean_symbol}", self.atr_period, MovingAverageType.Wilders)

        if self.entry_type in ["donchian", "opening_range"]:
            self.highest = self.MAX("{lean_symbol}", self.lookback, Resolution.Daily)
            self.lowest = self.MIN("{lean_symbol}", self.lookback, Resolution.Daily)

        if self.entry_type == "keltner":
            self.ema = self.EMA("{lean_symbol}", self.atr_period, Resolution.Daily)
            self.keltner_upper = None
            self.keltner_lower = None

        # Opening range tracking
        self.opening_high = 0
        self.opening_low = float('inf')
        self.opening_range_set = False

        # Position tracking
        self.entry_price = 0
        self.stop_price = 0
        self.take_profit_price = 0

    def OnData(self, data):
        if not data.ContainsKey("{lean_symbol}"): return
        bar = data["{lean_symbol}"]

        # Session filter
        if not self._is_valid_session(bar):
            return

        # Update opening range
        self._update_opening_range(bar)

        # Manage existing positions
        if self.Portfolio.Invested:
            self._manage_position(bar)
            return

        # Check max positions
        if len([h for h in self.Portfolio.Values if h.Invested]) >= self.max_positions:
            return

        # Entry logic
        if self.entry_type == "donchian":
            self._donchian_entry(bar)
        elif self.entry_type == "keltner":
            self._keltner_entry(bar)
        elif self.entry_type == "opening_range":
            self._opening_range_entry(bar)

    def _is_valid_session(self, bar):
        if self.session_filter == "all":
            return True
        elif self.session_filter == "rth":
            # Regular trading hours: 9:30-16:00 ET
            return 9 <= bar.Time.hour < 16
        elif self.session_filter == "eth":
            # Extended hours
            return True
        return True

    def _update_opening_range(self, bar):
        if self.entry_type != "opening_range":
            return

        # Reset at midnight
        if bar.Time.hour == 0 and bar.Time.minute == 0:
            self.opening_high = 0
            self.opening_low = float('inf')
            self.opening_range_set = False

        # Track opening range
        if not self.opening_range_set and bar.Time.hour < 12:
            self.opening_high = max(self.opening_high, bar.High)
            self.opening_low = min(self.opening_low, bar.Low)

            # Set after opening_range_minutes
            if bar.Time.hour == 9 and bar.Time.minute >= self.opening_range_minutes:
                self.opening_range_set = True

    def _donchian_entry(self, bar):
        if bar.Close > self.highest.Current.Value:
            self._enter_long(bar)
        elif bar.Close < self.lowest.Current.Value:
            self._enter_short(bar)

    def _keltner_entry(self, bar):
        if self.ema.IsReady and self.atr.IsReady:
            self.keltner_upper = self.ema.Current.Value + self.atr_mult * self.atr.Current.Value
            self.keltner_lower = self.ema.Current.Value - self.atr_mult * self.atr.Current.Value

            if bar.Close > self.keltner_upper:
                self._enter_long(bar)
            elif bar.Close < self.keltner_lower:
                self._enter_short(bar)

    def _opening_range_entry(self, bar):
        if not self.opening_range_set:
            return

        if bar.Close > self.opening_high:
            self._enter_long(bar)
        elif bar.Close < self.opening_low:
            self._enter_short(bar)

    def _enter_long(self, bar):
        self.entry_price = bar.Close
        qty = self._calculate_position_size(bar)
        if qty > 0:
            self.Buy("{lean_symbol}", qty)
            self._set_stops(bar, "long")

    def _enter_short(self, bar):
        self.entry_price = bar.Close
        qty = self._calculate_position_size(bar)
        if qty > 0:
            self.Sell("{lean_symbol}", qty)
            self._set_stops(bar, "short")

    def _calculate_position_size(self, bar):
        if not self.atr.IsReady:
            return 0
        risk_amount = self.Portfolio.TotalPortfolioValue * self.risk_pct
        stop_distance = self.atr.Current.Value * self.atr_trail_mult
        if stop_distance <= 0:
            return 0
        return int(risk_amount / stop_distance)

    def _set_stops(self, bar, direction):
        atr_val = self.atr.Current.Value if self.atr.IsReady else bar.Close * 0.01

        if direction == "long":
            if self.exit_type == "atr_trailing":
                self.stop_price = bar.Close - self.atr_trail_mult * atr_val
            elif self.exit_type == "fixed_tp_sl":
                self.stop_price = bar.Close - self.stop_loss_atr * atr_val
                self.take_profit_price = bar.Close + self.take_profit_atr * atr_val
        else:
            if self.exit_type == "atr_trailing":
                self.stop_price = bar.Close + self.atr_trail_mult * atr_val
            elif self.exit_type == "fixed_tp_sl":
                self.stop_price = bar.Close + self.stop_loss_atr * atr_val
                self.take_profit_price = bar.Close - self.take_profit_atr * atr_val

    def _manage_position(self, bar):
        holding = self.Portfolio["{lean_symbol}"]

        if holding.IsLong:
            # Update trailing stop
            if self.exit_type == "atr_trailing" and self.atr.IsReady:
                new_stop = bar.Close - self.atr_trail_mult * self.atr.Current.Value
                if new_stop > self.stop_price:
                    self.stop_price = new_stop

            # Check exits
            if bar.Low <= self.stop_price:
                self.Liquidate("{lean_symbol}", "Stop loss hit")
            elif self.take_profit_price > 0 and bar.High >= self.take_profit_price:
                self.Liquidate("{lean_symbol}", "Take profit hit")
            elif self.exit_type == "opposite_breakout" and bar.Close < self.lowest.Current.Value:
                self.Liquidate("{lean_symbol}", "Opposite breakout")

        elif holding.IsShort:
            if self.exit_type == "atr_trailing" and self.atr.IsReady:
                new_stop = bar.Close + self.atr_trail_mult * self.atr.Current.Value
                if new_stop < self.stop_price or self.stop_price == 0:
                    self.stop_price = new_stop

            if bar.High >= self.stop_price:
                self.Liquidate("{lean_symbol}", "Stop loss hit")
            elif self.take_profit_price > 0 and bar.Low <= self.take_profit_price:
                self.Liquidate("{lean_symbol}", "Take profit hit")
            elif self.exit_type == "opposite_breakout" and bar.Close > self.highest.Current.Value:
                self.Liquidate("{lean_symbol}", "Opposite breakout")

    def OnOrderEvent(self, orderEvent):
        if orderEvent.Status == OrderStatus.Filled:
            if orderEvent.FillQuantity > 0:
                self.entry_price = orderEvent.FillPrice
                self._set_stops(
                    self.Securities["{lean_symbol}"].GetLastData(),
                    "long" if orderEvent.FillQuantity > 0 else "short"
                )
''',
            required_params=[
                "lookback", "entry_type", "atr_period", "atr_mult",
                "opening_range_minutes", "exit_type", "atr_trail_mult",
                "take_profit_atr", "stop_loss_atr", "risk_pct",
                "max_positions", "session_filter"
            ],
            custom_data_class="{data_class}",
        )

    def validate_params(self, params: dict[str, Any]) -> dict[str, Any]:
        return self._param_registry.validate_all(params)


# Convenience function
def create_breakout_translator(lean_symbol: str, data_class_name: str) -> BreakoutTranslator:
    return BreakoutTranslator(lean_symbol, data_class_name)