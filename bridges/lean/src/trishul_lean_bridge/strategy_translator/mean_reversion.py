"""Mean reversion strategy translator for LEAN."""

from typing import Any
from .base import StrategyTranslator, StrategyTemplate, ParameterRegistry, ParameterSpec


class MeanReversionTranslator(StrategyTranslator):
    """
    Translates mean reversion strategies to LEAN algorithms.

    Supports:
    - RSI mean reversion
    - Bollinger Bands mean reversion
    - VWAP mean reversion
    - Keltner Channel mean reversion
    """

    def __init__(self, lean_symbol: str, data_class_name: str):
        super().__init__(lean_symbol, data_class_name)
        self._param_registry = self._build_param_registry()

    def _build_param_registry(self) -> ParameterRegistry:
        return ParameterRegistry().add(ParameterSpec(
            "mr_type", str, "rsi",
            "Mean reversion type: 'rsi', 'bollinger', 'vwap', 'keltner'",
        )).add(ParameterSpec(
            "rsi_period", int, 14, "RSI period", 5, 50
        )).add(ParameterSpec(
            "rsi_overbought", float, 70, "RSI overbought level", 50, 90
        )).add(ParameterSpec(
            "rsi_oversold", float, 30, "RSI oversold level", 10, 50
        )).add(ParameterSpec(
            "bb_period", int, 20, "Bollinger Bands period", 10, 100
        )).add(ParameterSpec(
            "bb_std", float, 2.0, "Bollinger Bands standard deviations", 1.0, 3.0
        )).add(ParameterSpec(
            "vwap_period", str, "daily", "VWAP reset period: 'daily', 'weekly', 'monthly'",
        )).add(ParameterSpec(
            "vwap_std", float, 2.0, "VWAP bands standard deviations", 1.0, 3.0
        )).add(ParameterSpec(
            "kc_period", int, 20, "Keltner Channel period", 10, 100
        )).add(ParameterSpec(
            "kc_mult", float, 2.0, "Keltner Channel ATR multiplier", 1.0, 3.0
        )).add(ParameterSpec(
            "exit_type", str, "mean_revert", "Exit: 'mean_revert', 'fixed_tp_sl', 'trailing'",
        )).add(ParameterSpec(
            "take_profit_atr", float, 2.0, "Take profit ATR (fixed_tp_sl)", 0.5, 5.0
        )).add(ParameterSpec(
            "stop_loss_atr", float, 1.5, "Stop loss ATR (fixed_tp_sl)", 0.5, 5.0
        )).add(ParameterSpec(
            "trail_atr_mult", float, 1.5, "Trailing stop ATR multiplier", 0.5, 3.0
        )).add(ParameterSpec(
            "risk_pct", float, 0.01, "Risk per trade as fraction of equity", 0.001, 0.1
        )).add(ParameterSpec(
            "max_positions", int, 1, "Max concurrent positions", 1, 10
        )).add(ParameterSpec(
            "atr_period", int, 14, "ATR period for stops", 5, 100
        )).add(ParameterSpec(
            "require_trend_filter", bool, False, "Require trend alignment (ADX > 25)",
        )).add(ParameterSpec(
            "adx_period", int, 14, "ADX period for trend filter", 5, 50
        ))

    def get_template(self) -> StrategyTemplate:
        return StrategyTemplate(
            name="mean_reversion",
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
        self.mr_type = "{mr_type}"
        self.rsi_period = {rsi_period}
        self.rsi_overbought = {rsi_overbought}
        self.rsi_oversold = {rsi_oversold}
        self.bb_period = {bb_period}
        self.bb_std = {bb_std}
        self.vwap_period = "{vwap_period}"
        self.vwap_std = {vwap_std}
        self.kc_period = {kc_period}
        self.kc_mult = {kc_mult}
        self.exit_type = "{exit_type}"
        self.take_profit_atr = {take_profit_atr}
        self.stop_loss_atr = {stop_loss_atr}
        self.trail_atr_mult = {trail_atr_mult}
        self.risk_pct = {risk_pct}
        self.max_positions = {max_positions}
        self.atr_period = {atr_period}
        self.require_trend_filter = {require_trend_filter}
        self.adx_period = {adx_period}

        # Indicators
        self.atr = self.ATR("{lean_symbol}", self.atr_period, MovingAverageType.Wilders)

        if self.mr_type == "rsi":
            self.rsi = self.RSI("{lean_symbol}", self.rsi_period, MovingAverageType.Wilders, Resolution.Daily)

        elif self.mr_type == "bollinger":
            self.bb = self.BB("{lean_symbol}", self.bb_period, self.bb_std, MovingAverageType.Simple, Resolution.Daily)

        elif self.mr_type == "vwap":
            # VWAP with bands - computed manually
            self.vwap = 0
            self.vwap_upper = 0
            self.vwap_lower = 0
            self.vwap_sum_pv = 0
            self.vwap_sum_v = 0
            self.vwap_std_dev = 0
            self.last_vwap_date = None

        elif self.mr_type == "keltner":
            self.ema = self.EMA("{lean_symbol}", self.kc_period, Resolution.Daily)
            self.kc_upper = 0
            self.kc_lower = 0

        # Trend filter
        if self.require_trend_filter:
            self.adx = self.ADX("{lean_symbol}", self.adx_period, Resolution.Daily)

        # Position tracking
        self.entry_price = 0
        self.stop_price = 0
        self.take_profit_price = 0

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

        # Trend filter check
        if self.require_trend_filter and self.adx.IsReady:
            if self.adx.Current.Value > 25:
                return  # Strong trend - don't mean revert

        # Update VWAP if needed
        if self.mr_type == "vwap":
            self._update_vwap(bar)

        # Update Keltner
        if self.mr_type == "keltner" and self.ema.IsReady and self.atr.IsReady:
            self.kc_upper = self.ema.Current.Value + self.kc_mult * self.atr.Current.Value
            self.kc_lower = self.ema.Current.Value - self.kc_mult * self.atr.Current.Value

        # Entry logic
        if self.mr_type == "rsi":
            self._rsi_entry(bar)
        elif self.mr_type == "bollinger":
            self._bollinger_entry(bar)
        elif self.mr_type == "vwap":
            self._vwap_entry(bar)
        elif self.mr_type == "keltner":
            self._keltner_entry(bar)

    def _update_vwap(self, bar):
        current_date = bar.Time.date()

        # Reset at period boundary
        if self.vwap_period == "daily" and self.last_vwap_date != current_date:
            self.vwap_sum_pv = 0
            self.vwap_sum_v = 0
            self.vwap_std_dev = 0
        elif self.vwap_period == "weekly" and (self.last_vwap_date is None or current_date.isocalendar()[1] != self.last_vwap_date.isocalendar()[1]):
            self.vwap_sum_pv = 0
            self.vwap_sum_v = 0
            self.vwap_std_dev = 0

        self.last_vwap_date = current_date

        # Typical price * volume
        tp = (bar.High + bar.Low + bar.Close) / 3
        self.vwap_sum_pv += tp * bar.Volume
        self.vwap_sum_v += bar.Volume

        if self.vwap_sum_v > 0:
            self.vwap = self.vwap_sum_pv / self.vwap_sum_v
            # Simple std dev approximation
            self.vwap_std_dev = abs(bar.Close - self.vwap)  # Simplified
            self.vwap_upper = self.vwap + self.vwap_std * self.vwap_std_dev
            self.vwap_lower = self.vwap - self.vwap_std * self.vwap_std_dev

    def _rsi_entry(self, bar):
        if not self.rsi.IsReady:
            return

        rsi_val = self.rsi.Current.Value

        if rsi_val < self.rsi_oversold:
            self._enter_long(bar)
        elif rsi_val > self.rsi_overbought:
            self._enter_short(bar)

    def _bollinger_entry(self, bar):
        if not self.bb.IsReady:
            return

        if bar.Close < self.bb.LowerBand.Current.Value:
            self._enter_long(bar)
        elif bar.Close > self.bb.UpperBand.Current.Value:
            self._enter_short(bar)

    def _vwap_entry(self, bar):
        if self.vwap == 0:
            return

        if bar.Close < self.vwap_lower:
            self._enter_long(bar)
        elif bar.Close > self.vwap_upper:
            self._enter_short(bar)

    def _keltner_entry(self, bar):
        if self.kc_upper == 0 or self.kc_lower == 0:
            return

        if bar.Close < self.kc_lower:
            self._enter_long(bar)
        elif bar.Close > self.kc_upper:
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
        stop_distance = self.atr.Current.Value * self.trail_atr_mult
        if stop_distance <= 0:
            return 0
        return int(risk_amount / stop_distance)

    def _set_stops(self, bar, direction):
        atr_val = self.atr.Current.Value if self.atr.IsReady else bar.Close * 0.01

        if direction == "long":
            if self.exit_type == "mean_revert":
                self.stop_price = bar.Close - self.stop_loss_atr * atr_val
                self.take_profit_price = self._get_mean_target(bar)
            elif self.exit_type == "fixed_tp_sl":
                self.stop_price = bar.Close - self.stop_loss_atr * atr_val
                self.take_profit_price = bar.Close + self.take_profit_atr * atr_val
            elif self.exit_type == "trailing":
                self.stop_price = bar.Close - self.trail_atr_mult * atr_val
        else:
            if self.exit_type == "mean_revert":
                self.stop_price = bar.Close + self.stop_loss_atr * atr_val
                self.take_profit_price = self._get_mean_target(bar)
            elif self.exit_type == "fixed_tp_sl":
                self.stop_price = bar.Close + self.stop_loss_atr * atr_val
                self.take_profit_price = bar.Close - self.take_profit_atr * atr_val
            elif self.exit_type == "trailing":
                self.stop_price = bar.Close + self.trail_atr_mult * atr_val

    def _get_mean_target(self, bar):
        if self.mr_type == "rsi" and self.rsi.IsReady:
            return bar.Close  # Target is mean (RSI 50) - simplified
        elif self.mr_type == "bollinger" and self.bb.IsReady:
            return self.bb.MiddleBand.Current.Value
        elif self.mr_type == "vwap":
            return self.vwap
        elif self.mr_type == "keltner" and self.ema.IsReady:
            return self.ema.Current.Value
        return bar.Close

    def _manage_position(self, bar):
        holding = self.Portfolio["{lean_symbol}"]

        if holding.IsLong:
            if self.exit_type == "trailing" and self.atr.IsReady:
                new_stop = bar.Close - self.trail_atr_mult * self.atr.Current.Value
                if new_stop > self.stop_price:
                    self.stop_price = new_stop

            if bar.Low <= self.stop_price:
                self.Liquidate("{lean_symbol}", "Stop loss hit")
            elif self.take_profit_price > 0:
                if self.exit_type == "mean_revert":
                    mean_target = self._get_mean_target(bar)
                    if bar.High >= mean_target:
                        self.Liquidate("{lean_symbol}", "Mean reversion target hit")
                elif bar.High >= self.take_profit_price:
                    self.Liquidate("{lean_symbol}", "Take profit hit")

        elif holding.IsShort:
            if self.exit_type == "trailing" and self.atr.IsReady:
                new_stop = bar.Close + self.trail_atr_mult * self.atr.Current.Value
                if new_stop < self.stop_price or self.stop_price == 0:
                    self.stop_price = new_stop

            if bar.High >= self.stop_price:
                self.Liquidate("{lean_symbol}", "Stop loss hit")
            elif self.take_profit_price > 0:
                if self.exit_type == "mean_revert":
                    mean_target = self._get_mean_target(bar)
                    if bar.Low <= mean_target:
                        self.Liquidate("{lean_symbol}", "Mean reversion target hit")
                elif bar.Low <= self.take_profit_price:
                    self.Liquidate("{lean_symbol}", "Take profit hit")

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
                "mr_type", "rsi_period", "rsi_overbought", "rsi_oversold",
                "bb_period", "bb_std", "vwap_period", "vwap_std",
                "kc_period", "kc_mult", "exit_type", "take_profit_atr",
                "stop_loss_atr", "trail_atr_mult", "risk_pct", "max_positions",
                "atr_period", "require_trend_filter", "adx_period"
            ],
            custom_data_class="{data_class}",
        )

    def validate_params(self, params: dict[str, Any]) -> dict[str, Any]:
        return self._param_registry.validate_all(params)


def create_mean_reversion_translator(lean_symbol: str, data_class_name: str) -> MeanReversionTranslator:
    return MeanReversionTranslator(lean_symbol, data_class_name)