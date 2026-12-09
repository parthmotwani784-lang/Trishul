"""Trend strategy translator for LEAN."""

from typing import Any
from .base import StrategyTranslator, StrategyTemplate, ParameterRegistry, ParameterSpec


class TrendTranslator(StrategyTranslator):
    """
    Translates trend-following strategies to LEAN algorithms.

    Supports:
    - MA Crossover (EMA/SMA)
    - SuperTrend
    - Chandelier Exit
    - MACD Trend
    """

    def __init__(self, lean_symbol: str, data_class_name: str):
        super().__init__(lean_symbol, data_class_name)
        self._param_registry = self._build_param_registry()

    def _build_param_registry(self) -> ParameterRegistry:
        return ParameterRegistry().add(ParameterSpec(
            "trend_type", str, "ma_crossover",
            "Trend type: 'ma_crossover', 'supertrend', 'chandelier', 'macd'",
        )).add(ParameterSpec(
            "fast_period", int, 20, "Fast MA period (ma_crossover)", 5, 200
        )).add(ParameterSpec(
            "slow_period", int, 50, "Slow MA period (ma_crossover)", 10, 500
        )).add(ParameterSpec(
            "ma_type", str, "ema", "MA type: 'ema', 'sma'",
        )).add(ParameterSpec(
            "supertrend_period", int, 10, "SuperTrend ATR period", 5, 50
        )).add(ParameterSpec(
            "supertrend_mult", float, 3.0, "SuperTrend multiplier", 1.0, 5.0
        )).add(ParameterSpec(
            "chandelier_period", int, 22, "Chandelier lookback period", 10, 100
        )).add(ParameterSpec(
            "chandelier_mult", float, 3.0, "Chandelier ATR multiplier", 1.0, 5.0
        )).add(ParameterSpec(
            "macd_fast", int, 12, "MACD fast period", 5, 50
        )).add(ParameterSpec(
            "macd_slow", int, 26, "MACD slow period", 10, 100
        )).add(ParameterSpec(
            "macd_signal", int, 9, "MACD signal period", 5, 50
        )).add(ParameterSpec(
            "exit_type", str, "trailing", "Exit: 'trailing', 'opposite_signal', 'fixed_tp_sl'",
        )).add(ParameterSpec(
            "trail_atr_mult", float, 2.0, "Trailing stop ATR multiplier", 0.5, 5.0
        )).add(ParameterSpec(
            "take_profit_atr", float, 3.0, "Take profit ATR (fixed_tp_sl)", 0.5, 10.0
        )).add(ParameterSpec(
            "stop_loss_atr", float, 1.5, "Stop loss ATR (fixed_tp_sl)", 0.5, 5.0
        )).add(ParameterSpec(
            "risk_pct", float, 0.01, "Risk per trade as fraction of equity", 0.001, 0.1
        )).add(ParameterSpec(
            "max_positions", int, 1, "Max concurrent positions", 1, 10
        )).add(ParameterSpec(
            "atr_period", int, 14, "ATR period for stops", 5, 100
        ))

    def get_template(self) -> StrategyTemplate:
        return StrategyTemplate(
            name="trend",
            python_code='''
from AlgorithmImports import *
from datetime import timedelta

class {data_class}(QCAlgorithm):
    def Initialize(self):
        self.SetStartDate({start_year}, {start_month}, {start_day})
        self.SetEndDate({end_year}, {end_month}, {end_day})
        self.SetCash({cash})

        self.AddData({data_class}, "{lean_symbol}", Resolution.{resolution})
        self.symbol = self.Securities["{lean_symbol}"]

        # Parameters
        self.trend_type = "{trend_type}"
        self.fast_period = {fast_period}
        self.slow_period = {slow_period}
        self.ma_type = "{ma_type}"
        self.supertrend_period = {supertrend_period}
        self.supertrend_mult = {supertrend_mult}
        self.chandelier_period = {chandelier_period}
        self.chandelier_mult = {chandelier_mult}
        self.macd_fast = {macd_fast}
        self.macd_slow = {macd_slow}
        self.macd_signal = {macd_signal}
        self.exit_type = "{exit_type}"
        self.trail_atr_mult = {trail_atr_mult}
        self.take_profit_atr = {take_profit_atr}
        self.stop_loss_atr = {stop_loss_atr}
        self.risk_pct = {risk_pct}
        self.max_positions = {max_positions}
        self.atr_period = {atr_period}

        # Indicators
        self.atr = self.ATR("{lean_symbol}", self.atr_period, MovingAverageType.Wilders)

        if self.trend_type == "ma_crossover":
            if self.ma_type == "ema":
                self.fast_ma = self.EMA("{lean_symbol}", self.fast_period, Resolution.Daily)
                self.slow_ma = self.EMA("{lean_symbol}", self.slow_period, Resolution.Daily)
            else:
                self.fast_ma = self.SMA("{lean_symbol}", self.fast_period, Resolution.Daily)
                self.slow_ma = self.SMA("{lean_symbol}", self.slow_period, Resolution.Daily)

        elif self.trend_type == "supertrend":
            self.supertrend = None  # Computed manually
            self.st_long = 0
            self.st_short = 0
            self.st_dir = 0  # 1 = long, -1 = short

        elif self.trend_type == "chandelier":
            self.highest_high = self.MAX("{lean_symbol}", self.chandelier_period, Resolution.Daily)
            self.lowest_low = self.MIN("{lean_symbol}", self.chandelier_period, Resolution.Daily)

        elif self.trend_type == "macd":
            self.macd = self.MACD("{lean_symbol}", self.macd_fast, self.macd_slow, self.macd_signal,
                                  MovingAverageType.Exponential, Resolution.Daily)

        # Position tracking
        self.entry_price = 0
        self.stop_price = 0
        self.take_profit_price = 0
        self.in_trend = 0  # 1 = long, -1 = short, 0 = flat

    def OnData(self, data):
        if not data.ContainsKey("{lean_symbol}"): return
        bar = data["{lean_symbol}"]

        # Manage existing positions
        if self.Portfolio.Invested:
            self._manage_position(bar)
            return

        # Check max positions
        if len([h for h in self.Portfolio.Values if h.Invested]) >= self.max_positions:
            return

        # Entry logic
        if self.trend_type == "ma_crossover":
            self._ma_crossover_entry(bar)
        elif self.trend_type == "supertrend":
            self._supertrend_entry(bar)
        elif self.trend_type == "chandelier":
            self._chandelier_entry(bar)
        elif self.trend_type == "macd":
            self._macd_entry(bar)

    def _ma_crossover_entry(self, bar):
        if not self.fast_ma.IsReady or not self.slow_ma.IsReady:
            return

        fast_val = self.fast_ma.Current.Value
        slow_val = self.slow_ma.Current.Value

        if fast_val > slow_val and self.in_trend <= 0:
            self._enter_long(bar)
            self.in_trend = 1
        elif fast_val < slow_val and self.in_trend >= 0:
            self._enter_short(bar)
            self.in_trend = -1

    def _supertrend_entry(self, bar):
        if not self.atr.IsReady:
            return

        hl2 = (bar.High + bar.Low) / 2
        basic_upper = hl2 + self.supertrend_mult * self.atr.Current.Value
        basic_lower = hl2 - self.supertrend_mult * self.atr.Current.Value

        if self.st_long == 0:  # First bar
            self.st_long = basic_lower
            self.st_short = basic_upper
            self.st_dir = 1

        # Update SuperTrend
        if bar.Close > self.st_short:
            self.st_dir = 1
        elif bar.Close < self.st_long:
            self.st_dir = -1

        if self.st_dir == 1:
            self.st_long = max(self.st_long, basic_lower)
        else:
            self.st_short = min(self.st_short, basic_upper)

        if self.st_dir == 1 and self.in_trend <= 0:
            self._enter_long(bar)
            self.in_trend = 1
        elif self.st_dir == -1 and self.in_trend >= 0:
            self._enter_short(bar)
            self.in_trend = -1

    def _chandelier_entry(self, bar):
        if not self.highest_high.IsReady or not self.lowest_low.IsReady or not self.atr.IsReady:
            return

        long_stop = self.highest_high.Current.Value - self.chandelier_mult * self.atr.Current.Value
        short_stop = self.lowest_low.Current.Value + self.chandelier_mult * self.atr.Current.Value

        if bar.Close > long_stop and self.in_trend <= 0:
            self._enter_long(bar)
            self.in_trend = 1
            self.stop_price = long_stop
        elif bar.Close < short_stop and self.in_trend >= 0:
            self._enter_short(bar)
            self.in_trend = -1
            self.stop_price = short_stop

    def _macd_entry(self, bar):
        if not self.macd.IsReady:
            return

        macd_val = self.macd.Current.Value
        signal_val = self.macd.Signal.Current.Value
        histogram = macd_val - signal_val

        if histogram > 0 and self.in_trend <= 0:
            self._enter_long(bar)
            self.in_trend = 1
        elif histogram < 0 and self.in_trend >= 0:
            self._enter_short(bar)
            self.in_trend = -1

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
        stop_distance = self.atr.Current.Value * self.trail_atr_mult
        if stop_distance <= 0:
            return 0
        return int(risk_amount / stop_distance)

    def _set_stops(self, bar, direction):
        atr_val = self.atr.Current.Value if self.atr.IsReady else bar.Close * 0.01

        if direction == "long":
            if self.exit_type == "trailing":
                self.stop_price = bar.Close - self.trail_atr_mult * atr_val
            elif self.exit_type == "fixed_tp_sl":
                self.stop_price = bar.Close - self.stop_loss_atr * atr_val
                self.take_profit_price = bar.Close + self.take_profit_atr * atr_val
        else:
            if self.exit_type == "trailing":
                self.stop_price = bar.Close + self.trail_atr_mult * atr_val
            elif self.exit_type == "fixed_tp_sl":
                self.stop_price = bar.Close + self.stop_loss_atr * atr_val
                self.take_profit_price = bar.Close - self.take_profit_atr * atr_val

    def _manage_position(self, bar):
        holding = self.Portfolio["{lean_symbol}"]

        if holding.IsLong:
            if self.exit_type == "trailing" and self.atr.IsReady:
                new_stop = bar.Close - self.trail_atr_mult * self.atr.Current.Value
                if new_stop > self.stop_price:
                    self.stop_price = new_stop

            if bar.Low <= self.stop_price:
                self.Liquidate("{lean_symbol}", "Stop loss hit")
                self.in_trend = 0
            elif self.take_profit_price > 0 and bar.High >= self.take_profit_price:
                self.Liquidate("{lean_symbol}", "Take profit hit")
                self.in_trend = 0
            elif self.exit_type == "opposite_signal":
                if self.trend_type == "ma_crossover" and self.fast_ma.Current.Value < self.slow_ma.Current.Value:
                    self.Liquidate("{lean_symbol}", "MA crossover exit")
                    self.in_trend = 0
                elif self.trend_type == "supertrend" and self.st_dir == -1:
                    self.Liquidate("{lean_symbol}", "SuperTrend flip")
                    self.in_trend = 0
                elif self.trend_type == "chandelier" and bar.Close < self.stop_price:
                    self.Liquidate("{lean_symbol}", "Chandelier exit")
                    self.in_trend = 0
                elif self.trend_type == "macd" and (self.macd.Current.Value - self.macd.Signal.Current.Value) < 0:
                    self.Liquidate("{lean_symbol}", "MACD exit")
                    self.in_trend = 0

        elif holding.IsShort:
            if self.exit_type == "trailing" and self.atr.IsReady:
                new_stop = bar.Close + self.trail_atr_mult * self.atr.Current.Value
                if new_stop < self.stop_price or self.stop_price == 0:
                    self.stop_price = new_stop

            if bar.High >= self.stop_price:
                self.Liquidate("{lean_symbol}", "Stop loss hit")
                self.in_trend = 0
            elif self.take_profit_price > 0 and bar.Low <= self.take_profit_price:
                self.Liquidate("{lean_symbol}", "Take profit hit")
                self.in_trend = 0
            elif self.exit_type == "opposite_signal":
                if self.trend_type == "ma_crossover" and self.fast_ma.Current.Value > self.slow_ma.Current.Value:
                    self.Liquidate("{lean_symbol}", "MA crossover exit")
                    self.in_trend = 0
                elif self.trend_type == "supertrend" and self.st_dir == 1:
                    self.Liquidate("{lean_symbol}", "SuperTrend flip")
                    self.in_trend = 0
                elif self.trend_type == "chandelier" and bar.Close > self.stop_price:
                    self.Liquidate("{lean_symbol}", "Chandelier exit")
                    self.in_trend = 0
                elif self.trend_type == "macd" and (self.macd.Current.Value - self.macd.Signal.Current.Value) > 0:
                    self.Liquidate("{lean_symbol}", "MACD exit")
                    self.in_trend = 0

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
                "trend_type", "fast_period", "slow_period", "ma_type",
                "supertrend_period", "supertrend_mult", "chandelier_period",
                "chandelier_mult", "macd_fast", "macd_slow", "macd_signal",
                "exit_type", "trail_atr_mult", "take_profit_atr", "stop_loss_atr",
                "risk_pct", "max_positions", "atr_period"
            ],
            custom_data_class="{data_class}",
        )

    def validate_params(self, params: dict[str, Any]) -> dict[str, Any]:
        return self._param_registry.validate_all(params)


def create_trend_translator(lean_symbol: str, data_class_name: str) -> TrendTranslator:
    return TrendTranslator(lean_symbol, data_class_name)