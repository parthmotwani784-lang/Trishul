"""
Prop-Compliant Bar-by-Bar Backtest Engine — Stage 2 Validation Gate

Ports Rolex Bot's BacktestEngine + RulesEngine + RiskManager to Trishul.
Exact live replay: daily reset, trailing DD, kill switch, safety margin.

Architecture:
┌─────────────────────────────────────────────────────────────────┐
│ PropCompliantEngine                                             │
├─────────────────────────────────────────────────────────────────┤
│ .run(strategy, data, firm_key, initial_balance) → BacktestResult│
│                                                                 │
│ Uses:                                                           │
│   - RulesEngine (config/firms.yaml) — daily reset, DD, trailing │
│     peak, safety margin, pre-trade checks                      │
│   - RiskManager — position sizing, kill switch                 │
│   - Strategy Interface — Signal(Type, SL, TP, metadata)        │
│                                                                 │
│ Output: TradeList + equity_curve + halted_reason + challenge_status│
└─────────────────────────────────────────────────────────────────┘
"""

from __future__ import annotations

import pandas as pd
import numpy as np
from dataclasses import dataclass, field
from typing import Optional
from pathlib import Path

from .rules_engine import RulesEngine
from .risk_manager import RiskManager, RiskConfig
from .strategy_interface import Strategy, Signal, SignalType


@dataclass
class PropCompliantConfig:
    """Configuration for prop-compliant backtest."""
    firm_key: str                      # e.g., "Apex_100K_2Step", "FTMO_100K"
    initial_balance: float = 100000.0
    config_path: Optional[str] = None  # Path to firms.yaml
    per_trade_risk_pct: float = 0.5    # % of initial balance per trade
    safety_margin: float = 0.5         # Fraction of daily budget to risk
    pip_value_per_lot: float = 10.0    # $ per pip per lot (symbol-specific override in strategy)
    spread_pips: float = 1.0           # Spread in pips for entry simulation
    max_concurrent_trades: int = 1     # Max open positions (1 for prop firms usually)
    daily_reset_hour_utc: int = 17     # Daily reset hour (17:00 UTC = 5pm NY)


@dataclass
class PropBacktestResult:
    """Complete prop-compliant backtest result."""
    success: bool
    trades: list[dict]                 # Trade records
    equity_curve: list[float]          # Equity at each bar
    halted_reason: Optional[str] = None
    challenge_status: Optional[dict] = None
    metrics: dict = field(default_factory=dict)
    config: Optional[PropCompliantConfig] = None
    strategy_name: str = ""
    symbol: str = ""
    timeframe: str = ""
    data_period: tuple = ()


class PropCompliantEngine:
    """
    Bar-by-bar backtest engine with exact prop firm rule enforcement.

    Replays historical OHLCV data through Strategy + RulesEngine + RiskManager
    exactly like the live loop does, so results reflect what the bot would
    actually have been ALLOWED to do under the firm's constraints.

    Key features:
    - Daily reset at exact bar timestamp (configurable hour)
    - Trailing or static drawdown tracking
    - Pre-trade checks with safety margin (trade can't itself breach limit)
    - Kill switch on hard violations (daily DD / max DD breached)
    - Entry at NEXT bar open (no look-ahead)
    - Exit on current bar high/low vs SL/TP
    """

    def __init__(self, config: PropCompliantConfig):
        self.config = config
        self.rules_engine: Optional[RulesEngine] = None
        self.risk_manager: Optional[RiskManager] = None
        self.trades: list[dict] = []
        self.halted_reason: Optional[str] = None
        self.equity_curve: list[float] = []

    def run(
        self,
        strategy: Strategy,
        data: pd.DataFrame,
        symbol: str = "BACKTEST"
    ) -> PropBacktestResult:
        """
        Run prop-compliant backtest.

        Args:
            strategy: Strategy instance with required_bars() and analyze()
            data: OHLCV DataFrame with DatetimeIndex (UTC), sorted ascending.
                  Required columns: open, high, low, close, volume, spread
            symbol: Trading symbol

        Returns:
            PropBacktestResult with trades, equity curve, challenge status
        """
        # Validate data
        self._validate_data(data)

        # Initialize engines
        self.rules_engine = RulesEngine(
            firm_key=self.config.firm_key,
            initial_balance=self.config.initial_balance,
            config_path=self.config.config_path
        )

        risk_config = RiskConfig(
            per_trade_risk_pct=self.config.per_trade_risk_pct,
            max_concurrent_trades=self.config.max_concurrent_trades,
            safety_margin=self.config.safety_margin
        )
        self.risk_manager = RiskManager(self.rules_engine, risk_config)

        # State
        self.trades = []
        self.halted_reason = None
        self.equity_curve = [self.config.initial_balance]
        self.current_symbol = symbol
        self._strategy_name = strategy.name
        open_position: Optional[dict] = None

        # Pip size for symbol
        pip_size = self._get_pip_size(symbol)

        # Bar-by-bar replay
        min_bars = strategy.required_bars()

        for i in range(min_bars, len(data) - 1):
            window = data.iloc[:i + 1]
            bar = window.iloc[-1]
            next_bar = data.iloc[i + 1]

            # 1. DAILY RESET — exact live behavior
            self.rules_engine.maybe_reset_day(now_utc=bar.name.to_pydatetime())

            # 2. MANAGE OPEN POSITION — check SL/TP on THIS bar's high/low
            if open_position:
                pos = open_position
                hit_sl = (pos["side"] == "BUY" and bar["low"] <= pos["sl"]) or \
                         (pos["side"] == "SELL" and bar["high"] >= pos["sl"])
                hit_tp = (pos["side"] == "BUY" and bar["high"] >= pos["tp"]) or \
                         (pos["side"] == "SELL" and bar["low"] <= pos["tp"])

                if hit_sl or hit_tp:
                    exit_price = pos["sl"] if hit_sl else pos["tp"]
                    price_diff = (exit_price - pos["entry_price"]) if pos["side"] == "BUY" else (pos["entry_price"] - exit_price)
                    pnl = (price_diff / pip_size) * self.config.pip_value_per_lot * pos["lots"]

                    # Update balance and rules engine
                    new_balance = self.rules_engine.state.balance + pnl
                    self.rules_engine.update(balance=new_balance, equity=new_balance)

                    self.trades.append({
                        "entry_time": pos["entry_time"],
                        "exit_time": bar.name,
                        "side": pos["side"],
                        "lots": pos["lots"],
                        "pnl": round(pnl, 2),
                        "exit_reason": "SL" if hit_sl else "TP",
                        "strategy": strategy.name,
                        "entry_price": pos["entry_price"],
                        "exit_price": exit_price,
                        "sl": pos["sl"],
                        "tp": pos["tp"],
                    })
                    open_position = None

            # 3. KILL SWITCH — check BEFORE new trade
            triggered, violations = self.risk_manager.kill_switch_triggered()
            if triggered:
                self.halted_reason = f"Hard violation: {', '.join(violations)}"
                # Close any open position at current close
                if open_position:
                    self._close_position_at(open_position, bar["close"], bar.name, "KILL_SWITCH")
                break

            # 4. LOOK FOR NEW ENTRY — only if flat
            if not open_position:
                signal = strategy.analyze(window, symbol)

                if signal.type in (SignalType.BUY, SignalType.SELL):
                    # Calculate position size
                    lots = self.risk_manager.position_size_lots(
                        stop_loss_pips=signal.stop_loss_pips,
                        pip_value_per_lot=self.config.pip_value_per_lot,
                        symbol=symbol
                    )

                    if lots > 0:
                        # Pre-trade check with rules engine
                        est_risk = lots * signal.stop_loss_pips * self.config.pip_value_per_lot
                        ok, reason = self.rules_engine.can_open_trade(
                            estimated_risk_amount=est_risk,
                            symbol=symbol,
                            is_news_time=False,  # Could add news calendar
                            is_weekend_hold=self._is_weekend_hold(bar.name),
                            safety_margin=0.8
                        )

                        if ok:
                            # Execute at NEXT bar open (no look-ahead)
                            spread_price = (self.config.spread_pips * pip_size) if signal.type == SignalType.BUY else 0
                            entry_price = next_bar["open"] + spread_price

                            if signal.type == SignalType.BUY:
                                sl = entry_price - signal.stop_loss_pips * pip_size
                                tp = entry_price + signal.take_profit_pips * pip_size
                            else:
                                sl = entry_price + signal.stop_loss_pips * pip_size
                                tp = entry_price - signal.take_profit_pips * pip_size

                            open_position = {
                                "side": signal.type.value,
                                "entry_price": entry_price,
                                "sl": sl,
                                "tp": tp,
                                "lots": lots,
                                "entry_time": next_bar.name,
                            }

            # 5. UPDATE EQUITY (mark-to-market)
            unrealized = 0.0
            if open_position:
                pos = open_position
                if pos["side"] == "BUY":
                    pips = (bar["close"] - pos["entry_price"]) / pip_size
                else:
                    pips = (pos["entry_price"] - bar["close"]) / pip_size
                unrealized = pips * pos["lots"] * self.config.pip_value_per_lot

            equity = self.rules_engine.state.balance + unrealized
            self.equity_curve.append(equity)
            self.rules_engine.update(balance=self.rules_engine.state.balance, equity=equity)

        # Store data reference for metrics
        self._data_ref = data

        # Close any remaining position at end
        if open_position:
            final_bar = data.iloc[-1]
            self._close_position_at(open_position, final_bar["close"], final_bar.name, "END_OF_DATA")

        # Build result
        return self._build_result(strategy, data, symbol)

    def _close_position_at(self, position: dict, exit_price: pd.Timestamp, exit_time: pd.Timestamp, reason: str):
        """Close position at given price."""
        pos = position
        price_diff = (exit_price - pos["entry_price"]) if pos["side"] == "BUY" else (pos["entry_price"] - exit_price)
        pip_size = self._get_pip_size(self.current_symbol)
        pnl = (price_diff / pip_size) * self.config.pip_value_per_lot * pos["lots"]

        new_balance = self.rules_engine.state.balance + pnl
        self.rules_engine.update(balance=new_balance, equity=new_balance)

        self.trades.append({
            "entry_time": pos["entry_time"],
            "exit_time": exit_time,
            "side": pos["side"],
            "lots": pos["lots"],
            "pnl": round(pnl, 2),
            "exit_reason": reason,
            "strategy": getattr(self, "_strategy_name", ""),
            "entry_price": pos["entry_price"],
            "exit_price": exit_price,
            "sl": pos["sl"],
            "tp": pos["tp"],
        })

    def _is_weekend_hold(self, timestamp: pd.Timestamp) -> bool:
        """Check if holding through weekend (Friday after daily reset hour)."""
        # Simplified: Friday 17:00+ UTC would hold through weekend
        return timestamp.weekday() == 4 and timestamp.hour >= self.config.daily_reset_hour_utc

    def _get_pip_size(self, symbol: str) -> float:
        """Get pip size for symbol."""
        symbol_upper = symbol.upper()
        if 'JPY' in symbol_upper:
            return 0.01
        return 0.0001

    def _validate_data(self, data: pd.DataFrame):
        """Validate input data."""
        required_cols = ['open', 'high', 'low', 'close', 'volume']
        for col in required_cols:
            if col not in data.columns:
                raise ValueError(f"Missing required column: {col}")

        if not isinstance(data.index, pd.DatetimeIndex):
            raise ValueError("Data must have DatetimeIndex")

        if data.index.tz is None:
            # Assume UTC if no timezone
            data.index = data.index.tz_localize('UTC')

        # Ensure sorted
        if not data.index.is_monotonic_increasing:
            raise ValueError("Data must be sorted ascending by time")

    def _build_result(
        self,
        strategy: Strategy,
        data: pd.DataFrame,
        symbol: str
    ) -> PropBacktestResult:
        """Build final result object."""
        # Calculate metrics
        metrics = self._calculate_metrics()

        # Final challenge status
        challenge_status = self.rules_engine.challenge_status() if self.rules_engine else None

        return PropBacktestResult(
            success=self.halted_reason is None,
            trades=self.trades,
            equity_curve=self.equity_curve,
            halted_reason=self.halted_reason,
            challenge_status=challenge_status,
            metrics=metrics,
            config=self.config,
            strategy_name=strategy.name,
            symbol=symbol,
            timeframe=data.attrs.get('timeframe', 'UNKNOWN'),
            data_period=(data.index[0], data.index[-1])
        )

    def _calculate_metrics(self) -> dict:
        """Calculate performance metrics."""
        if not self.trades:
            return {
                "total_trades": 0,
                "win_rate": 0.0,
                "profit_factor": 0.0,
                "net_profit": 0.0,
                "max_drawdown": 0.0,
                "sharpe_ratio": 0.0,
            }

        pnls = np.array([t["pnl"] for t in self.trades])
        wins = pnls[pnls > 0]
        losses = pnls[pnls <= 0]

        net_profit = float(pnls.sum())
        total_trades = len(self.trades)
        win_rate = len(wins) / total_trades * 100 if total_trades > 0 else 0
        profit_factor = abs(wins.sum() / losses.sum()) if len(losses) > 0 else float('inf')

        # Max drawdown from equity curve
        equity = np.array(self.equity_curve)
        peak = np.maximum.accumulate(equity)
        dd = (peak - equity) / np.maximum(peak, 1) * 100
        max_dd = float(dd.max())

        # Sharpe (daily returns from equity curve)
        if hasattr(self, '_data_ref') and self._data_ref is not None:
            data_ref = self._data_ref
            daily_equity = pd.Series(self.equity_curve, index=data_ref.index[:len(self.equity_curve)])
            daily_returns = daily_equity.resample('D').last().pct_change().dropna()
        else:
            daily_returns = pd.Series(dtype=float)
        sharpe = 0.0
        if len(daily_returns) > 1 and daily_returns.std() > 0:
            sharpe = float(daily_returns.mean() / daily_returns.std() * np.sqrt(252))

        return {
            "total_trades": total_trades,
            "winning_trades": len(wins),
            "losing_trades": len(losses),
            "win_rate": round(win_rate, 2),
            "profit_factor": round(float(profit_factor), 2),
            "net_profit": round(net_profit, 2),
            "max_drawdown": round(max_dd, 2),
            "sharpe_ratio": round(sharpe, 2),
            "avg_win": round(float(wins.mean()), 2) if len(wins) > 0 else 0,
            "avg_loss": round(float(losses.mean()), 2) if len(losses) > 0 else 0,
        }

    def get_challenge_summary(self) -> str:
        """Human-readable challenge summary."""
        if not self.rules_engine:
            return "No challenge data"

        status = self.rules_engine.challenge_status()
        lines = [
            f"Firm: {status['firm']}",
            f"Equity: ${status['equity']:,.2f}",
            f"Progress: {status['progress_to_target_pct']:.1f}%",
            f"Daily Budget: ${status['remaining_daily_budget']:,.2f} / ${status['daily_loss_limit']:,.2f}",
            f"DD Budget: ${status['remaining_drawdown_budget']:,.2f} / ${status['max_drawdown_limit']:,.2f}",
            f"Trading Days: {status['trading_days_completed']} / {status['trading_days_required']}",
        ]

        if self.halted_reason:
            lines.append(f"HALTED: {self.halted_reason}")

        return "\n".join(lines)


def run_prop_compliant_backtest(
    strategy: Strategy,
    data: pd.DataFrame,
    firm_key: str,
    initial_balance: float = 100000.0,
    per_trade_risk_pct: float = 0.5,
    safety_margin: float = 0.5,
    pip_value_per_lot: float = 10.0,
    spread_pips: float = 1.0,
    config_path: str = None,
    symbol: str = "EURUSD"
) -> PropBacktestResult:
    """
    Convenience function for running prop-compliant backtest.

    Args:
        strategy: Strategy instance
        data: OHLCV DataFrame with DatetimeIndex
        firm_key: Firm key from firms.yaml
        initial_balance: Starting capital
        per_trade_risk_pct: Risk % per trade
        safety_margin: Fraction of daily budget to risk
        pip_value_per_lot: $ per pip per lot
        spread_pips: Spread in pips
        config_path: Path to firms.yaml
        symbol: Trading symbol

    Returns:
        PropBacktestResult
    """
    config = PropCompliantConfig(
        firm_key=firm_key,
        initial_balance=initial_balance,
        config_path=config_path,
        per_trade_risk_pct=per_trade_risk_pct,
        safety_margin=safety_margin,
        pip_value_per_lot=pip_value_per_lot,
        spread_pips=spread_pips
    )

    engine = PropCompliantEngine(config)
    return engine.run(strategy, data, symbol)


if __name__ == "__main__":
    # Quick test with synthetic data
    import numpy as np

    np.random.seed(42)
    n = 500
    times = pd.date_range('2024-01-01', periods=n, freq='15min', tz='UTC')
    trend = np.concatenate([np.linspace(0, 0.02, 250), np.linspace(0.02, -0.01, 250)])
    close = 1.09 + trend + np.random.randn(n) * 0.0003

    df = pd.DataFrame({
        'open': close + np.random.randn(n) * 0.0001,
        'high': close + abs(np.random.randn(n)) * 0.0003,
        'low': close - abs(np.random.randn(n)) * 0.0003,
        'close': close,
        'volume': np.random.randint(100, 1000, n),
        'spread': np.full(n, 0.00010),  # 1 pip
    }, index=times)
    df.index.name = 'EURUSD'
    df.attrs['timeframe'] = 'M15'

    # Test with temp firms.yaml
    import tempfile
    test_yaml = """
firms:
  Apex_100K_2Step:
    display_name: "Apex 100K 2-Step"
    max_daily_loss_pct: 5
    max_total_drawdown_pct: 10
    profit_target_pct: 8
    min_trading_days: 4
    drawdown_type: "trailing"
    news_trading_allowed: true
    weekend_holding_allowed: true
"""
    with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as f:
        f.write(test_yaml)
        config_path = f.name

    try:
        from .strategy_interface import MACrossoverPropStrategy

        strategy = MACrossoverPropStrategy(fast_period=10, slow_period=30, sl_pips=20, tp_pips=40)
        result = run_prop_compliant_backtest(
            strategy=strategy,
            data=df,
            firm_key="Apex_100K_2Step",
            initial_balance=100000,
            per_trade_risk_pct=1.0,
            pip_value_per_lot=10.0,
            config_path=config_path
        )

        print(f"Success: {result.success}")
        print(f"Trades: {result.metrics['total_trades']}")
        print(f"Win Rate: {result.metrics['win_rate']:.1f}%")
        print(f"Net Profit: ${result.metrics['net_profit']:,.2f}")
        print(f"Max DD: {result.metrics['max_drawdown']:.2f}%")
        print(f"Halted: {result.halted_reason}")
        print("\nChallenge Status:")
        print(result.challenge_status)

    finally:
        import os
        os.unlink(config_path)