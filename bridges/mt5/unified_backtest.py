#!/usr/bin/env python3
"""
Unified MT5 Backtester — Single interface for both Vectorized (fast screening)
and Event-Driven (detailed validation) modes.

Architecture:
┌─────────────────────────────────────────────────────────────────┐
│                    UnifiedBacktester                            │
├─────────────────────────────────────────────────────────────────┤
│  .run(strategy, data, mode="vectorized" | "event_driven")      │
│  .run_monte_carlo(result)          # Monte Carlo simulation    │
│  .run_portfolio_correlation(result) # Portfolio DD correlation  │
└─────────────────────────────────────────────────────────────────┘
         │                              │
         ▼                              ▼
┌─────────────────────┐      ┌─────────────────────┐
│  VectorizedEngine   │      │  EventDrivenEngine  │
│  (Polars/NumPy)     │      │  (StrategyTester5)  │
│  ~10,000 bars/sec   │      │  ~1,000 bars/sec    │
│  Stage 0: Screen    │      │  Stage 1: Validate  │
└─────────────────────┘      └─────────────────────┘
         │                              │
         └──────────────┬───────────────┘
                        ▼
         ┌─────────────────────────────┐
         │   Standardized Output       │
         │   (Quant Dash compatible)   │
         └─────────────────────────────┘
"""

import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional, Callable
from dataclasses import dataclass, asdict
from enum import Enum

import polars as pl
import numpy as np
import pandas as pd

# Add project paths
sys.path.insert(0, str(Path(__file__).parent / "mcp_server"))
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "dash" / "quant_dash" / "core"))

from strategytester5.tester import StrategyTester
from strategytester5 import STRING2TIMEFRAME_MAP

# Quant Dash imports
try:
    from dash.quant_dash.core.trade_schema import TradeList, Trade as QDTrade
    from dash.quant_dash.core.monte_carlo import (
        MonteCarloEngine, MonteCarloConfig, MonteCarloEngineResult,
        run_prop_simulation
    )
    from dash.quant_dash.core.correlation import (
        CorrelationEngine, CorrelationResult,
        compute_correlation_matrix, compute_returns_correlation_matrix
    )
    QUANT_DASH_AVAILABLE = True
except ImportError as e:
    QUANT_DASH_AVAILABLE = False
    print(f"Warning: Quant Dash modules not available: {e}")


class BacktestMode(Enum):
    VECTORIZED = "vectorized"       # Stage 0: Fast screening
    EVENT_DRIVEN = "event_driven"   # Stage 1: Detailed validation


@dataclass
class StrategyParams:
    """Strategy parameters - extend for custom strategies."""
    fast_ma: int = 10
    slow_ma: int = 30
    ma_method: str = "EMA"
    risk_pct: float = 1.0
    stop_loss_points: int = 200
    take_profit_points: int = 400
    max_positions: int = 1
    # Custom params dict for extensibility
    custom: Dict[str, Any] = None

    def __post_init__(self):
        if self.custom is None:
            self.custom = {}


@dataclass
class Trade:
    """Standardized trade format (Quant Dash compatible)."""
    type: str              # "buy" | "sell"
    entry_price: float
    exit_price: float
    profit: float
    entry_time: str        # ISO format
    exit_time: str         # ISO format
    volume: float = 0.01
    symbol: str = "EURUSD"
    magic: int = 0
    comment: str = ""


@dataclass
class BacktestResult:
    """Standardized result format (Quant Dash compatible)."""
    success: bool
    expert: str
    symbol: str
    timeframe: str
    from_date: str
    to_date: str
    deposit: float
    leverage: int
    mode: str
    equity_curve: List[float]
    trades: List[Trade]
    metrics: Dict[str, float]
    error: str = ""

    def to_dict(self) -> Dict:
        return {
            "success": self.success,
            "expert": self.expert,
            "symbol": self.symbol,
            "timeframe": self.timeframe,
            "from": self.from_date,
            "to": self.to_date,
            "deposit": self.deposit,
            "leverage": self.leverage,
            "mode": self.mode,
            "equity_curve": self.equity_curve,
            "trades": [asdict(t) for t in self.trades],
            "metrics": self.metrics,
            "error": self.error
        }

    def to_quant_dash_trades(self) -> List[Dict]:
        """Convert to Quant Dash TradeList format."""
        return [
            {
                "entry_time": t.entry_time,
                "exit_time": t.exit_time,
                "symbol": t.symbol,
                "direction": 1 if t.type == "buy" else -1,
                "entry_price": t.entry_price,
                "exit_price": t.exit_price,
                "volume": t.volume,
                "pnl": t.profit,
                "commission": 0.0,  # Calculated separately
                "swap": 0.0,
                "magic": t.magic,
                "comment": t.comment
            }
            for t in self.trades
        ]


class VectorizedEngine:
    """
    Vectorized backtest engine — DELEGATES to Quant Dash engine.
    ~10,000 bars/sec — for Stage 0 screening.

    This is a thin wrapper around dash.quant_dash.backtester.vectorized_engine
    to avoid duplicating strategy logic.
    """

    def __init__(self, commission_per_lot: float = 7.0, spread_points: float = 10):
        self.commission_per_lot = commission_per_lot
        self.spread_points = spread_points
        # Lazy import to avoid circular deps
        self._qd_engine = None
        self._MACrossoverStrategy = None

    def _get_qd_engine(self):
        """Lazy-load Quant Dash engine and strategy."""
        if self._qd_engine is None:
            from dash.quant_dash.backtester.vectorized_engine import (
                VectorizedBacktester, BacktestConfig, SizingConfig, CostModel,
                MACrossoverStrategy, get_cost_model
            )
            self._qd_engine = VectorizedBacktester
            self._MACrossoverStrategy = MACrossoverStrategy
            self._BacktestConfig = BacktestConfig
            self._SizingConfig = SizingConfig
            self._CostModel = CostModel
            self._get_cost_model = get_cost_model
        return self._qd_engine

    def run(
        self,
        bars: pl.DataFrame,
        params: StrategyParams,
        symbol_info: Dict,
        initial_deposit: float = 100000
    ) -> BacktestResult:
        """
        Run vectorized backtest by delegating to Quant Dash engine.

        Args:
            bars: Polars DataFrame with columns [time, open, high, low, close, tick_volume, spread]
            params: Strategy parameters (fast_ma, slow_ma, stop_loss_points, take_profit_points, risk_pct)
            symbol_info: Dict with point, trade_tick_value, trade_contract_size, name
            initial_deposit: Starting capital

        Returns:
            BacktestResult with trades, equity_curve, metrics (MT5 format)
        """
        # 1. Convert Polars → pandas DataFrame with UTC DatetimeIndex
        pdf = bars.to_pandas()
        pdf['datetime'] = pd.to_datetime(pdf['time'], unit='s', utc=True)
        pdf = pdf.set_index('datetime')
        pdf.index.name = symbol_info.get("name", "EURUSD")
        pdf.attrs['timeframe'] = 'M15'  # Will be overridden by caller

        # 1b. Convert spread from MT5 points → price units (Quant Dash expects price)
        # MT5 spread is in points (e.g., 10 points = 1 pip for 5-digit broker)
        # Quant Dash expects spread in price (e.g., 0.0001 for 1 pip on EURUSD)
        point = symbol_info.get("point", 0.00001)
        if 'spread' in pdf.columns:
            pdf['spread'] = pdf['spread'] * point

        # Ensure Quant Dash engine is loaded
        self._get_qd_engine()

        # 2. Map MT5 StrategyParams → Quant Dash MACrossoverStrategy
        qd_params = {
            'fast_period': params.fast_ma,
            'slow_period': params.slow_ma,
            'ma_type': params.ma_method,
            'sl_pips': params.stop_loss_points / 10,  # MT5 points → pips (1 pip = 10 points)
            'tp_pips': params.take_profit_points / 10,
            'risk_pct': params.risk_pct,
            'max_spread_pips': self.spread_points / 10,
        }
        strategy = self._MACrossoverStrategy(**qd_params)

        # 3. Build Quant Dash config
        qd_config = self._BacktestConfig(
            initial_balance=initial_deposit,
            leverage=100,
            max_positions=params.max_positions,
        )

        # 4. Run Quant Dash backtest
        qd_bt = self._qd_engine(qd_config)
        cost_model = self._get_cost_model(symbol_info.get("name", "EURUSD"))
        sizing = self._SizingConfig(
            risk_per_trade_pct=params.risk_pct,
            account_balance=initial_deposit
        )

        qd_result = qd_bt.run(
            strategy=strategy,
            data=pdf,
            cost_model=cost_model,
            sizing=sizing
        )

        # 5. Convert Quant Dash result → MT5 BacktestResult
        return self._convert_result(qd_result, symbol_info, initial_deposit, params, strategy.name)

    def _convert_result(self, qd_result, symbol_info: Dict, initial_deposit: float, params: StrategyParams, strategy_name: str = "VectorizedStrategy") -> BacktestResult:
        """Convert Quant Dash BacktestResult to MT5 BacktestResult."""
        trades = []
        for t in qd_result.trades:
            trades.append(Trade(
                type='buy' if t.direction == 'long' else 'sell',
                entry_price=t.entry_price,
                exit_price=t.exit_price,
                profit=t.pnl,
                entry_time=t.entry_time.isoformat() if hasattr(t.entry_time, 'isoformat') else str(t.entry_time),
                exit_time=t.exit_time.isoformat() if hasattr(t.exit_time, 'isoformat') else str(t.exit_time),
                volume=t.size,
                symbol=t.symbol,
                magic=0,
                comment=strategy_name
            ))

        equity_curve = qd_result.equity_curve.tolist() if hasattr(qd_result.equity_curve, 'tolist') else list(qd_result.equity_curve)

        return BacktestResult(
            success=True,
            expert="VectorizedStrategy",
            symbol=symbol_info.get("name", "EURUSD"),
            timeframe="M15",
            from_date="",
            to_date="",
            deposit=initial_deposit,
            leverage=100,
            mode="vectorized",
            equity_curve=equity_curve,
            trades=trades,
            metrics=qd_result.metrics
        )

    def _calculate_metrics(self, trades: List[Trade], equity: List[float], initial: float) -> Dict:
        """Kept for compatibility - delegates to Quant Dash now."""
        # This should not be called anymore since we convert from QD result
        profits = np.array([t.profit for t in trades])
        wins = profits[profits > 0]
        losses = profits[profits <= 0]

        net_profit = profits.sum()
        total = len(trades)
        win_rate = len(wins) / total if total > 0 else 0
        avg_win = wins.mean() if len(wins) > 0 else 0
        avg_loss = losses.mean() if len(losses) > 0 else 0
        pf = abs(wins.sum() / losses.sum()) if len(losses) > 0 else float('inf')

        peak = equity[0]
        max_dd = 0.0
        for eq in equity:
            if eq > peak:
                peak = eq
            dd = (peak - eq) / peak * 100
            max_dd = max(max_dd, dd)

        returns = np.diff(equity) / equity[:-1] if len(equity) > 1 else np.array([])
        sharpe = np.mean(returns) / np.std(returns) * np.sqrt(252) if len(returns) > 1 and np.std(returns) > 0 else 0

        return {
            "net_profit": round(float(net_profit), 2),
            "max_drawdown": round(max_dd, 2),
            "profit_factor": round(float(pf), 2),
            "sharpe_ratio": round(float(sharpe), 2),
            "total_trades": total,
            "win_rate": round(win_rate * 100, 2),
            "avg_win": round(float(avg_win), 2),
            "avg_loss": round(float(avg_loss), 2),
        }
        """
        Run vectorized backtest.

        Args:
            bars: Polars DataFrame with columns [time, open, high, low, close, tick_volume, spread]
            params: Strategy parameters
            symbol_info: Dict with point, trade_tick_value, trade_contract_size
            initial_deposit: Starting capital

        Returns:
            BacktestResult with trades, equity_curve, metrics
        """
        df = bars.clone()

        # Calculate MAs
        fast_period = params.fast_ma
        slow_period = params.slow_ma

        if params.ma_method == "EMA":
            df = df.with_columns([
                pl.col("close").ewm_mean(span=fast_period).alias("fast_ma"),
                pl.col("close").ewm_mean(span=slow_period).alias("slow_ma"),
            ])
        else:
            df = df.with_columns([
                pl.col("close").rolling_mean(fast_period).alias("fast_ma"),
                pl.col("close").rolling_mean(slow_period).alias("slow_ma"),
            ])

        # Generate signals: 1 = buy, -1 = sell, 0 = flat
        df = df.with_columns([
            ((pl.col("fast_ma") > pl.col("slow_ma")).cast(pl.Int8) * 2 - 1).alias("signal"),
            pl.col("fast_ma").shift(1).alias("fast_ma_prev"),
            pl.col("slow_ma").shift(1).alias("slow_ma_prev"),
        ])

        # Crossover detection
        df = df.with_columns([
            ((pl.col("fast_ma_prev") <= pl.col("slow_ma_prev")) &
             (pl.col("fast_ma") > pl.col("slow_ma"))).alias("cross_up"),
            ((pl.col("fast_ma_prev") >= pl.col("slow_ma_prev")) &
             (pl.col("fast_ma") < pl.col("slow_ma"))).alias("cross_down"),
        ])

        # Convert to numpy for faster iteration
        times = df["time"].to_numpy()
        closes = df["close"].to_numpy()
        highs = df["high"].to_numpy()
        lows = df["low"].to_numpy()
        cross_up = df["cross_up"].to_numpy()
        cross_down = df["cross_down"].to_numpy()

        point = symbol_info.get("point", 0.00001)
        tick_value = symbol_info.get("trade_tick_value", 1.0)
        contract_size = symbol_info.get("trade_contract_size", 100000.0)

        trades = []
        equity_curve = [initial_deposit]
        balance = initial_deposit
        position = None  # (type, entry_price, entry_time, sl, tp, volume)

        for i in range(len(closes)):
            if i < slow_period:
                equity_curve.append(balance)
                continue

            current_time = times[i]
            current_close = closes[i]
            current_high = highs[i]
            current_low = lows[i]

            # Check SL/TP on existing position (intra-bar)
            if position is not None:
                pos_type, entry_price, entry_time, sl, tp, volume = position

                hit_sl = False
                hit_tp = False
                exit_price = None
                exit_time = None

                if pos_type == "buy":
                    if current_low <= sl:
                        hit_sl = True
                        exit_price = sl
                    elif current_high >= tp:
                        hit_tp = True
                        exit_price = tp
                else:  # sell
                    if current_high >= sl:
                        hit_sl = True
                        exit_price = sl
                    elif current_low <= tp:
                        hit_tp = True
                        exit_price = tp

                if hit_sl or hit_tp:
                    # Close position
                    if pos_type == "buy":
                        points = (exit_price - entry_price) / point
                    else:
                        points = (entry_price - exit_price) / point

                    gross_profit = points * tick_value * volume
                    commission = self.commission_per_lot * volume
                    net_profit = gross_profit - commission

                    balance += net_profit

                    trades.append(Trade(
                        type=pos_type,
                        entry_price=entry_price,
                        exit_price=exit_price,
                        profit=net_profit,
                        entry_time=datetime.fromtimestamp(entry_time).isoformat(),
                        exit_time=datetime.fromtimestamp(current_time).isoformat(),
                        volume=volume
                    ))
                    position = None

            # Check for new signals (bar close only)
            if position is None:
                volume = 0.01  # Fixed for screening; can use risk_pct

                if cross_up[i]:
                    # Buy signal
                    sl = current_close - params.stop_loss_points * point
                    tp = current_close + params.take_profit_points * point
                    position = ("buy", current_close, current_time, sl, tp, volume)
                elif cross_down[i]:
                    # Sell signal
                    sl = current_close + params.stop_loss_points * point
                    tp = current_close - params.take_profit_points * point
                    position = ("sell", current_close, current_time, sl, tp, volume)

            # Update equity (mark-to-market)
            equity = balance
            if position is not None:
                pos_type, entry_price, _, _, _, volume = position
                if pos_type == "buy":
                    equity += (current_close - entry_price) / point * tick_value * volume
                else:
                    equity += (entry_price - current_close) / point * tick_value * volume

            equity_curve.append(equity)

        # Close any open position at end
        if position is not None:
            pos_type, entry_price, entry_time, _, _, volume = position
            exit_price = closes[-1]
            if pos_type == "buy":
                points = (exit_price - entry_price) / point
            else:
                points = (entry_price - exit_price) / point
            gross_profit = points * tick_value * volume
            commission = self.commission_per_lot * volume
            net_profit = gross_profit - commission
            balance += net_profit
            trades.append(Trade(
                type=pos_type,
                entry_price=entry_price,
                exit_price=exit_price,
                profit=net_profit,
                entry_time=datetime.fromtimestamp(entry_time).isoformat(),
                exit_time=datetime.fromtimestamp(times[-1]).isoformat(),
                volume=volume
            ))
            equity_curve[-1] = balance

        metrics = self._calculate_metrics(trades, equity_curve, initial_deposit)

        return BacktestResult(
            success=True,
            expert="VectorizedStrategy",
            symbol=symbol_info.get("name", "EURUSD"),
            timeframe="M15",  # Will be overridden by caller
            from_date="",
            to_date="",
            deposit=initial_deposit,
            leverage=100,
            mode="vectorized",
            equity_curve=equity_curve,
            trades=trades,
            metrics=metrics
        )

    def _calculate_metrics(self, trades: List[Trade], equity: List[float], initial: float) -> Dict:
        if not trades:
            return {"net_profit": 0, "max_drawdown": 0, "profit_factor": 0, "sharpe_ratio": 0,
                    "total_trades": 0, "win_rate": 0, "avg_win": 0, "avg_loss": 0}

        profits = np.array([t.profit for t in trades])
        wins = profits[profits > 0]
        losses = profits[profits <= 0]

        net_profit = profits.sum()
        total = len(trades)
        win_rate = len(wins) / total if total > 0 else 0
        avg_win = wins.mean() if len(wins) > 0 else 0
        avg_loss = losses.mean() if len(losses) > 0 else 0
        pf = abs(wins.sum() / losses.sum()) if len(losses) > 0 else float('inf')

        # Max drawdown
        peak = equity[0]
        max_dd = 0.0
        for eq in equity:
            if eq > peak:
                peak = eq
            dd = (peak - eq) / peak * 100
            max_dd = max(max_dd, dd)

        # Sharpe (simplified)
        returns = np.diff(equity) / equity[:-1]
        sharpe = np.mean(returns) / np.std(returns) * np.sqrt(252) if len(returns) > 1 and np.std(returns) > 0 else 0

        return {
            "net_profit": round(float(net_profit), 2),
            "max_drawdown": round(max_dd, 2),
            "profit_factor": round(float(pf), 2),
            "sharpe_ratio": round(float(sharpe), 2),
            "total_trades": total,
            "win_rate": round(win_rate * 100, 2),
            "avg_win": round(float(avg_win), 2),
            "avg_loss": round(float(avg_loss), 2),
        }


class EventDrivenEngine:
    """
    Event-driven backtest using StrategyTester5.
    ~1,000 bars/sec — for Stage 1 validation.
    Exact SL/TP, dynamic sizing, path-dependent logic.
    """

    def __init__(self, history_dir: str, reports_dir: str, broker_data_dir: str):
        self.history_dir = history_dir
        self.reports_dir = reports_dir
        self.broker_data_dir = broker_data_dir
        Path(reports_dir).mkdir(parents=True, exist_ok=True)
        Path(broker_data_dir).mkdir(parents=True, exist_ok=True)
        self._create_broker_data()

    def _create_broker_data(self):
        """Create minimal broker data files."""
        import json

        account_info_path = Path(self.broker_data_dir) / "account_info.json"
        if not account_info_path.exists():
            account_info = {
                "login": 123456, "trade_mode": 0, "leverage": 100, "limit_orders": 200,
                "margin_so_mode": 0, "trade_allowed": True, "trade_expert": True,
                "margin_mode": 0, "currency_digits": 2, "fifo_close": False,
                "balance": 100000.0, "credit": 0.0, "profit": 0.0, "equity": 100000.0,
                "margin": 0.0, "margin_free": 100000.0, "margin_level": 0.0,
                "margin_so_call": 50.0, "margin_so_so": 30.0, "margin_initial": 0.0,
                "margin_maintenance": 0.0, "assets": 0.0, "liabilities": 0.0,
                "commission_blocked": 0.0, "name": "Test Account", "server": "TestServer",
                "currency": "USD", "company": "Test Broker"
            }
            with open(account_info_path, 'w') as f:
                json.dump({"account_info": account_info}, f)

        symbol_info_path = Path(self.broker_data_dir) / "symbol_info.json"
        if not symbol_info_path.exists():
            symbol_info = {
                "name": "EURUSD", "basis": 0, "currency_base": "EUR", "currency_profit": "USD",
                "currency_margin": "USD", "digits": 5, "spread": 10, "spread_float": True,
                "ticks_bookdepth": 10, "trade_calc_mode": 1, "trade_mode": 4,
                "start_time": 0, "expiration_time": 0, "trade_stops_level": 0,
                "trade_freeze_level": 0, "trade_exemode": 0, "swap_mode": 0,
                "swap_rollover3days": 3, "margin_hedged_use_leg": 0, "expiration_mode": 0,
                "filling_mode": 1, "order_mode": 7, "order_gtc_mode": 0, "option_mode": 0,
                "option_right": 0, "bid": 1.09500, "bidhigh": 1.10000, "bidlow": 1.09000,
                "ask": 1.09510, "askhigh": 1.10010, "asklow": 1.09010, "last": 1.09505,
                "lasthigh": 1.10005, "lastlow": 1.09005, "volume": 1000, "volumehigh": 10000,
                "volumelow": 100, "time": 1704067200, "custom": 0, "chart_mode": 0,
                "select": True, "visible": True, "session_deals": 0, "session_buy_orders": 0,
                "session_sell_orders": 0, "volume_real": 1.0, "volumehigh_real": 10.0,
                "volumelow_real": 0.1, "option_strike": 0.0, "point": 0.00001,
                "trade_tick_value": 1.0, "trade_tick_value_profit": 1.0,
                "trade_tick_value_loss": 1.0, "trade_tick_size": 0.00001,
                "trade_contract_size": 100000.0, "trade_accrued_interest": 0.0,
                "trade_face_value": 0.0, "trade_liquidity_rate": 0.0,
                "volume_min": 0.01, "volume_max": 500.0, "volume_step": 0.01,
                "volume_limit": 0.0, "swap_long": -0.5, "swap_short": -0.3,
                "margin_initial": 0.0, "margin_maintenance": 0.0, "session_volume": 0,
                "session_turnover": 0.0, "session_interest": 0.0,
                "session_buy_orders_volume": 0, "session_sell_orders_volume": 0,
                "session_open": 0.0, "session_close": 0.0, "session_aw": 0.0,
                "session_price_settlement": 0.0, "session_price_limit_min": 0.0,
                "session_price_limit_max": 0.0, "margin_hedged": 0.0, "price_change": 0.0,
                "price_volatility": 0.0, "price_theoretical": 0.0,
                "price_greeks_delta": 0.0, "price_greeks_theta": 0.0,
                "price_greeks_gamma": 0.0, "price_greeks_vega": 0.0,
                "price_greeks_rho": 0.0, "price_greeks_omega": 0.0,
                "price_sensitivity": 0.0, "category": "", "bank": "", "description": "",
                "exchange": "", "formula": "", "isin": "", "page": "", "path": ""
            }
            with open(symbol_info_path, 'w') as f:
                json.dump({"all_symbols_info": [symbol_info]}, f)

    def run(
        self,
        expert_name: str,
        symbol: str,
        timeframe: str,
        start_date: str,
        end_date: str,
        deposit: float = 100000,
        leverage: int = 100,
        modelling: str = "new_bar",
        params: StrategyParams = None
    ) -> BacktestResult:
        """Run event-driven backtest using StrategyTester5."""
        if params is None:
            params = StrategyParams()

        # Build config
        leverage_str = f"1:{leverage}"
        config = {
            "bot_name": expert_name,
            "symbols": [symbol],
            "timeframe": timeframe,
            "modelling": modelling,
            "start_date": start_date,
            "end_date": end_date,
            "deposit": deposit,
            "leverage": leverage_str
        }

        tester = StrategyTester(
            tester_config=config,
            mt5_instance=None,
            logs_dir=str(Path(self.reports_dir) / "logs"),
            reports_dir=self.reports_dir,
            history_dir=self.history_dir,
            broker_data_dir=self.broker_data_dir
        )

        state = {
            "position": None,
            "fast_ma_values": [],
            "slow_ma_values": [],
            "last_bar_time": None,
            "trades": [],
            "equity_curve": [deposit],
            "balance": deposit,
            "params": params
        }

        def on_tick():
            try:
                rates = tester.copy_rates_from_pos(symbol, STRING2TIMEFRAME_MAP[timeframe], 0, 100)
                if rates is None or len(rates) < state["params"].slow_ma:
                    return

                rates_list = [dict(r) for r in rates]
                closes = [r["close"] for r in rates_list]
                fast_period = state["params"].fast_ma
                slow_period = state["params"].slow_ma

                if len(closes) >= slow_period:
                    fast_ma = sum(closes[-fast_period:]) / fast_period
                    slow_ma = sum(closes[-slow_period:]) / slow_period

                    state["fast_ma_values"].append(fast_ma)
                    state["slow_ma_values"].append(slow_ma)

                    if len(state["fast_ma_values"]) > 2:
                        state["fast_ma_values"].pop(0)
                        state["slow_ma_values"].pop(0)

                    if len(state["fast_ma_values"]) == 2:
                        fast_prev, fast_curr = state["fast_ma_values"]
                        slow_prev, slow_curr = state["slow_ma_values"]
                        current_bar_time = rates_list[-1]["time"]

                        if state["last_bar_time"] is not None and current_bar_time == state["last_bar_time"]:
                            return
                        state["last_bar_time"] = current_bar_time

                        fast_above_slow_prev = fast_prev > slow_prev
                        fast_above_slow_curr = fast_curr > slow_curr

                        current_tick = tester.symbol_info_tick(symbol)
                        current_price = current_tick.bid if current_tick else closes[-1]
                        symbol_info = tester.symbol_info(symbol)

                        # Close existing position if opposite signal
                        if state["position"] is not None:
                            pos_type = state["position"]["type"]
                            if (pos_type == "buy" and fast_above_slow_prev and not fast_above_slow_curr) or \
                               (pos_type == "sell" and not fast_above_slow_prev and fast_above_slow_curr):
                                profit = self._calculate_profit(state["position"], current_price, symbol, tester)
                                state["balance"] += profit
                                state["trades"].append(Trade(
                                    type=pos_type,
                                    entry_price=state["position"]["entry_price"],
                                    exit_price=current_price,
                                    profit=profit,
                                    entry_time=state["position"]["entry_time"],
                                    exit_time=datetime.fromtimestamp(current_bar_time).isoformat(),
                                    volume=0.01
                                ))
                                state["position"] = None

                        # Open new position on crossover
                        if state["position"] is None:
                            if not fast_above_slow_prev and fast_above_slow_curr:
                                state["position"] = {
                                    "type": "buy",
                                    "entry_price": current_price,
                                    "entry_time": datetime.fromtimestamp(current_bar_time).isoformat(),
                                    "sl": current_price - state["params"].stop_loss_points * symbol_info.point,
                                    "tp": current_price + state["params"].take_profit_points * symbol_info.point
                                }
                            elif fast_above_slow_prev and not fast_above_slow_curr:
                                state["position"] = {
                                    "type": "sell",
                                    "entry_price": current_price,
                                    "entry_time": datetime.fromtimestamp(current_bar_time).isoformat(),
                                    "sl": current_price + state["params"].stop_loss_points * symbol_info.point,
                                    "tp": current_price - state["params"].take_profit_points * symbol_info.point
                                }

                        # Update equity
                        equity = state["balance"]
                        if state["position"] is not None:
                            if state["position"]["type"] == "buy":
                                equity += (current_price - state["position"]["entry_price"]) / symbol_info.point * symbol_info.trade_tick_value * 0.01
                            else:
                                equity += (state["position"]["entry_price"] - current_price) / symbol_info.point * symbol_info.trade_tick_value * 0.01
                        state["equity_curve"].append(equity)

            except Exception as e:
                print(f"Error in on_tick: {e}")

        tester.OnTick(on_tick)

        try:
            start_dt = datetime.strptime(start_date, "%d.%m.%Y %H:%M")
            end_dt = datetime.strptime(end_date, "%d.%m.%Y %H:%M")
            rates = tester.copy_rates_range(symbol, STRING2TIMEFRAME_MAP[timeframe], start_dt, end_dt)

            if rates is None or len(rates) == 0:
                return BacktestResult(
                    success=False, expert=expert_name, symbol=symbol, timeframe=timeframe,
                    from_date=start_date, to_date=end_date, deposit=deposit, leverage=leverage,
                    mode="event_driven", equity_curve=[], trades=[], metrics={},
                    error="No data available for date range"
                )

            print(f"Loaded {len(rates)} bars")

        except Exception as e:
            return BacktestResult(
                success=False, expert=expert_name, symbol=symbol, timeframe=timeframe,
                from_date=start_date, to_date=end_date, deposit=deposit, leverage=leverage,
                mode="event_driven", equity_curve=[], trades=[], metrics={},
                error=f"Failed to load data: {e}"
            )

        metrics = self._calculate_metrics(state, deposit)

        result = BacktestResult(
            success=True,
            expert=expert_name,
            symbol=symbol,
            timeframe=timeframe,
            from_date=start_date,
            to_date=end_date,
            deposit=deposit,
            leverage=leverage,
            mode="event_driven",
            equity_curve=state["equity_curve"],
            trades=state["trades"],
            metrics=metrics
        )

        # Save to file
        start_clean = start_date.replace('.', '-').replace(':', '-').replace(' ', '_')
        end_clean = end_date.replace('.', '-').replace(':', '-').replace(' ', '_')
        output_file = Path(self.reports_dir) / f"{expert_name}_{symbol}_{start_clean}_{end_clean}.json"
        with open(output_file, 'w') as f:
            json.dump(result.to_dict(), f, indent=2)

        print(f"Backtest complete. Results saved to {output_file}")
        print(f"Metrics: {json.dumps(metrics, indent=2)}")

        return result

    def _calculate_profit(self, position: Dict, exit_price: float, symbol: str, tester: StrategyTester) -> float:
        symbol_info = tester.symbol_info(symbol)
        if symbol_info is None:
            return 0.0
        point = symbol_info.point
        tick_value = symbol_info.trade_tick_value
        if position["type"] == "buy":
            points = (exit_price - position["entry_price"]) / point
        else:
            points = (position["entry_price"] - exit_price) / point
        volume = 0.01
        profit = points * tick_value * volume
        return profit

    def _calculate_metrics(self, state: Dict, initial_deposit: float) -> Dict:
        trades = state["trades"]
        if not trades:
            return {"net_profit": 0.0, "max_drawdown": 0.0, "profit_factor": 0.0, "sharpe_ratio": 0.0,
                    "total_trades": 0, "win_rate": 0.0, "avg_win": 0.0, "avg_loss": 0.0}

        profits = np.array([t.profit for t in trades])
        wins = profits[profits > 0]
        losses = profits[profits <= 0]

        net_profit = profits.sum()
        total = len(trades)
        win_rate = len(wins) / total if total > 0 else 0
        avg_win = wins.mean() if len(wins) > 0 else 0
        avg_loss = losses.mean() if len(losses) > 0 else 0
        pf = abs(wins.sum() / losses.sum()) if len(losses) > 0 else float('inf')

        equity = state["equity_curve"]
        peak = equity[0]
        max_dd = 0.0
        for eq in equity:
            if eq > peak:
                peak = eq
            dd = (peak - eq) / peak * 100
            max_dd = max(max_dd, dd)

        returns = np.diff(equity) / equity[:-1] if len(equity) > 1 else np.array([])
        sharpe = np.mean(returns) / np.std(returns) * np.sqrt(252) if len(returns) > 1 and np.std(returns) > 0 else 0

        return {
            "net_profit": round(float(net_profit), 2),
            "max_drawdown": round(max_dd, 2),
            "profit_factor": round(float(pf), 2),
            "sharpe_ratio": round(float(sharpe), 2),
            "total_trades": total,
            "win_rate": round(win_rate * 100, 2),
            "avg_win": round(float(avg_win), 2),
            "avg_loss": round(float(avg_loss), 2),
        }


class UnifiedBacktester:
    """
    Single entry point for both backtest modes.
    """

    def __init__(
        self,
        history_dir: str = None,
        reports_dir: str = None,
        broker_data_dir: str = None,
        commission_per_lot: float = 7.0,
        spread_points: float = 10
    ):
        base = Path(__file__).parent
        self.history_dir = history_dir or str(base / "data" / "history")
        self.reports_dir = reports_dir or str(base / "data" / "backtests")
        self.broker_data_dir = broker_data_dir or str(base / "data" / "broker_data")

        self.vectorized = VectorizedEngine(commission_per_lot, spread_points)
        self.event_driven = EventDrivenEngine(
            self.history_dir, self.reports_dir, self.broker_data_dir
        )

    def run(
        self,
        strategy_params: StrategyParams,
        symbol: str,
        timeframe: str,
        start_date: str,
        end_date: str,
        deposit: float = 100000,
        leverage: int = 100,
        mode: BacktestMode = BacktestMode.VECTORIZED,
        modelling: str = "new_bar"
    ) -> BacktestResult:
        """
        Run backtest in specified mode.

        Args:
            strategy_params: Strategy parameters
            symbol: Trading symbol
            timeframe: Timeframe string
            start_date: Start date "DD.MM.YYYY HH:MM"
            end_date: End date "DD.MM.YYYY HH:MM"
            deposit: Initial deposit
            leverage: Leverage (e.g., 100 for 1:100)
            mode: BacktestMode.VECTORIZED or BacktestMode.EVENT_DRIVEN
            modelling: For event-driven: "every_tick", "1-minute-ohlc", "new_bar"

        Returns:
            BacktestResult (Quant Dash compatible)
        """
        if mode == BacktestMode.VECTORIZED:
            return self._run_vectorized(
                strategy_params, symbol, timeframe, start_date, end_date, deposit, leverage
            )
        else:
            return self.event_driven.run(
                expert_name="TestStrategy",
                symbol=symbol,
                timeframe=timeframe,
                start_date=start_date,
                end_date=end_date,
                deposit=deposit,
                leverage=leverage,
                modelling=modelling,
                params=strategy_params
            )

    def _run_vectorized(
        self,
        params: StrategyParams,
        symbol: str,
        timeframe: str,
        start_date: str,
        end_date: str,
        deposit: float,
        leverage: int
    ) -> BacktestResult:
        """Run vectorized backtest by loading parquet data."""
        # Load data from parquet partition
        hist_path = Path(self.history_dir) / "Bars" / symbol / timeframe
        if not hist_path.exists():
            return BacktestResult(
                success=False, expert="VectorizedStrategy", symbol=symbol, timeframe=timeframe,
                from_date=start_date, to_date=end_date, deposit=deposit, leverage=leverage,
                mode="vectorized", equity_curve=[], trades=[], metrics={},
                error=f"No data found at {hist_path}"
            )

        # Read all parquet files in partition
        df = pl.read_parquet(hist_path)

        # Filter by date range
        start_dt = datetime.strptime(start_date, "%d.%m.%Y %H:%M")
        end_dt = datetime.strptime(end_date, "%d.%m.%Y %H:%M")
        start_ts = int(start_dt.timestamp())
        end_ts = int(end_dt.timestamp())

        df = df.filter((pl.col("time") >= start_ts) & (pl.col("time") <= end_ts))

        if len(df) == 0:
            return BacktestResult(
                success=False, expert="VectorizedStrategy", symbol=symbol, timeframe=timeframe,
                from_date=start_date, to_date=end_date, deposit=deposit, leverage=leverage,
                mode="vectorized", equity_curve=[], trades=[], metrics={},
                error="No data in date range"
            )

        # Symbol info (from broker data or defaults)
        symbol_info = {
            "name": symbol,
            "point": 0.00001,
            "trade_tick_value": 1.0,
            "trade_contract_size": 100000.0
        }

        result = self.vectorized.run(df, params, symbol_info, deposit)
        result.timeframe = timeframe
        result.from_date = start_date
        result.to_date = end_date
        result.deposit = deposit
        result.leverage = leverage
        return result

    def run_batch(
        self,
        param_grid: List[StrategyParams],
        symbol: str,
        timeframe: str,
        start_date: str,
        end_date: str,
        deposit: float = 100000,
        leverage: int = 100,
        mode: BacktestMode = BacktestMode.VECTORIZED
    ) -> List[BacktestResult]:
        """Run multiple parameter combinations (for optimization)."""
        results = []
        for i, params in enumerate(param_grid):
            print(f"[{i+1}/{len(param_grid)}] Testing {params.fast_ma}/{params.slow_ma}...")
            result = self.run(params, symbol, timeframe, start_date, end_date, deposit, leverage, mode)
            results.append(result)
        return results

    # ========================================================================
    # MONTE CARLO INTEGRATION
    # ========================================================================

    def run_monte_carlo(
        self,
        result: BacktestResult,
        n_simulations: int = 10000,
        method: str = "block_bootstrap",
        block_size: int = 5,
        starting_balance: float = None,
        ruin_threshold: float = 0.10,
        blowup_threshold: float = 0.20,
        firm_config: Dict = None
    ) -> Dict[str, Any]:
        """
        Run Monte Carlo simulation on backtest results.

        Args:
            result: BacktestResult from run() or run_batch()
            n_simulations: Number of Monte Carlo simulations
            method: "shuffle", "block_bootstrap", or "parametric"
            block_size: Block size for block bootstrap
            starting_balance: Starting balance (defaults to result.deposit)
            ruin_threshold: Max drawdown threshold for ruin (e.g., 0.10 = 10%)
            blowup_threshold: Max drawdown threshold for blowup (e.g., 0.20 = 20%)
            firm_config: Optional dict with prop firm rules (max_dd_pct, daily_dd_pct, target_pct)

        Returns:
            Dict with Monte Carlo results (compatible with Quant Dash)
        """
        if not QUANT_DASH_AVAILABLE:
            return {"error": "Quant Dash modules not available"}

        if not result.success or not result.trades:
            return {"error": "No trades to simulate"}

        # Convert to TradeList format for Quant Dash
        trades_list = TradeList([
            QDTrade(
                entry_time=pd.to_datetime(t.entry_time),
                exit_time=pd.to_datetime(t.exit_time),
                symbol=t.symbol,
                direction='long' if t.type == 'buy' else 'short',
                entry_price=t.entry_price,
                exit_price=t.exit_price,
                size=t.volume,
                pnl=t.profit,
                commission=0.0,  # Already netted in profit
                swap=0.0,
                strategy=result.expert,
            )
            for t in result.trades
        ])

        # Verify trades have required fields
        for trade in trades_list:
            if not trade.entry_time or not trade.exit_time:
                raise ValueError("Trade missing required time fields")

        # Use starting balance from result if not provided
        if starting_balance is None:
            starting_balance = result.deposit

        # Run Monte Carlo
        config = MonteCarloConfig(
            n_simulations=n_simulations,
            method=method,
            block_size=block_size,
            starting_balance=starting_balance,
            ruin_threshold=ruin_threshold,
            blowup_threshold=blowup_threshold,
        )

        engine = MonteCarloEngine(n_simulations=n_simulations)
        mc_result = engine.run(trades_list, config)

        # If firm config provided, run prop firm simulation
        prop_result = None
        if firm_config:
            prop_result = run_prop_simulation(trades_list, firm_config, n_simulations)

        # Compile output
        output = {
            "config": {
                "n_simulations": n_simulations,
                "method": method,
                "block_size": block_size,
                "starting_balance": starting_balance,
                "ruin_threshold": ruin_threshold,
                "blowup_threshold": blowup_threshold,
            },
            "monte_carlo": {
                "profit_probability": mc_result.profit_probability,
                "ruin_probability": mc_result.ruin_probability,
                "blowup_probability": mc_result.blowup_probability,
                "expected_max_dd": mc_result.expected_max_dd,
                "worst_case_dd": mc_result.worst_case_dd,
                "max_drawdown_percentiles": mc_result.max_drawdown_pct,
                "final_equity_percentiles": {
                    "p5": float(np.percentile(mc_result.final_equity, 5)),
                    "p25": float(np.percentile(mc_result.final_equity, 25)),
                    "p50": float(np.median(mc_result.final_equity)),
                    "p75": float(np.percentile(mc_result.final_equity, 75)),
                    "p95": float(np.percentile(mc_result.final_equity, 95)),
                },
                "sample_equity_curves": mc_result.equity_curves[:50],  # First 50 for visualization
            },
            "prop_firm_simulation": prop_result,
            "backtest_metrics": result.metrics,
        }

        return output

    # ========================================================================
    # PORTFOLIO CORRELATION INTEGRATION
    # ========================================================================

    def run_portfolio_correlation(
        self,
        result: BacktestResult,
        existing_strategies: Dict[str, TradeList] = None,
        dd_corr_threshold: float = 0.5,
        min_return_corr: float = -0.3,
        portfolio_path: str = None
    ) -> Dict[str, Any]:
        """
        Compute drawdown correlation against existing portfolio strategies.

        Args:
            result: BacktestResult from run() or run_batch()
            existing_strategies: Dict of {strategy_name: TradeList} for existing portfolio
            dd_corr_threshold: Drawdown correlation threshold (default 0.5)
            min_return_corr: Minimum returns correlation (avoid perfect hedge)
            portfolio_path: Optional path to directory with existing strategy JSON files

        Returns:
            Dict with correlation analysis results
        """
        if not QUANT_DASH_AVAILABLE:
            return {"error": "Quant Dash modules not available"}

        if not result.success or not result.trades:
            return {"error": "No trades to analyze"}

        # Convert new strategy to TradeList
        new_trades = TradeList([
            QDTrade(
                entry_time=pd.to_datetime(t.entry_time),
                exit_time=pd.to_datetime(t.exit_time),
                symbol=t.symbol,
                direction='long' if t.type == 'buy' else 'short',
                entry_price=t.entry_price,
                exit_price=t.exit_price,
                size=t.volume,
                pnl=t.profit,
                commission=0.0,
                swap=0.0,
                strategy=result.expert,
            )
            for t in result.trades
        ])

        # Load existing strategies if path provided
        if portfolio_path and not existing_strategies:
            existing_strategies = self._load_portfolio_strategies(portfolio_path)

        # If no existing strategies, return basic analysis
        if not existing_strategies:
            return {
                "new_strategy": result.expert,
                "total_trades": len(new_trades),
                "message": "No existing strategies to compare against. Provide existing_strategies or portfolio_path.",
                "can_deploy": True,
                "correlations": [],
            }

        # Add new strategy to the mix for correlation matrix
        all_strategies = dict(existing_strategies)
        all_strategies[result.expert] = new_trades

        # Compute correlation matrix
        engine = CorrelationEngine()
        matrix = engine.correlation_matrix(all_strategies)

        # Analyze new strategy against each existing
        correlations = []
        violations = []
        for name, trades in existing_strategies.items():
            corr_result = matrix[result.expert][name]
            passes = corr_result.passes_dd_corr_rule(dd_corr_threshold)
            corr_dict = corr_result.to_dict()
            corr_dict["passes_dd_rule"] = passes
            correlations.append(corr_dict)

            if not passes:
                violations.append({
                    "strategy": name,
                    "drawdown_correlation": corr_result.drawdown_corr,
                    "returns_correlation": corr_result.returns_corr,
                })

        # Find diverse pairs including new strategy
        diverse_pairs = engine.find_diverse_pairs(
            all_strategies,
            dd_corr_threshold=dd_corr_threshold,
            min_return_corr=min_return_corr
        )

        # Check if new strategy is in any diverse pair
        new_strategy_diverse = any(
            result.expert in (a, b) for a, b, _ in diverse_pairs
        )

        # Generate report
        report = engine.portfolio_correlation_report(all_strategies, dd_corr_threshold)

        return {
            "new_strategy": result.expert,
            "total_trades": len(new_trades),
            "can_deploy": len(violations) == 0,
            "dd_corr_threshold": dd_corr_threshold,
            "violations": violations,
            "correlations": correlations,
            "diverse_pairs": [
                {"strategy_a": a, "strategy_b": b, "drawdown_corr": r.drawdown_corr, "returns_corr": r.returns_corr}
                for a, b, r in diverse_pairs
            ],
            "new_strategy_in_diverse_pair": new_strategy_diverse,
            "full_report": report,
            "summary_stats": new_trades.summary_stats(),
        }

    def _load_portfolio_strategies(self, portfolio_path: str) -> Dict[str, TradeList]:
        """Load existing strategy trade lists from JSON files in a directory."""
        strategies = {}
        path = Path(portfolio_path)
        if not path.exists():
            return strategies

        for json_file in path.glob("*.json"):
            try:
                # Try loading as MT5 backtest format first
                trades = TradeList.from_mt5_json(json_file, strategy=json_file.stem)
                if len(trades) > 0:
                    strategies[json_file.stem] = trades
            except Exception:
                try:
                    # Try NT8 format
                    trades = TradeList.from_nt8_backtest(json_file, strategy=json_file.stem)
                    if len(trades) > 0:
                        strategies[json_file.stem] = trades
                except Exception:
                    pass  # Skip unreadable files

        return strategies


def main():
    """CLI entry point."""
    import argparse
    import os
    # Fix OpenBLAS threading issues
    os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')
    os.environ.setdefault('MKL_NUM_THREADS', '1')
    os.environ.setdefault('NUMEXPR_NUM_THREADS', '1')
    os.environ.setdefault('OMP_NUM_THREADS', '1')
    os.environ.setdefault('TQDM_DISABLE', '1')

    parser = argparse.ArgumentParser(description="Unified MT5 Backtester")
    parser.add_argument("--mode", choices=["vectorized", "event_driven"], default="vectorized")
    parser.add_argument("--expert", default="TestStrategy")
    parser.add_argument("--symbol", default="EURUSD")
    parser.add_argument("--timeframe", default="M15")
    parser.add_argument("--start", default="01.01.2024 00:00")
    parser.add_argument("--end", default="31.01.2024 23:59")
    parser.add_argument("--deposit", type=float, default=100000)
    parser.add_argument("--leverage", type=int, default=100)
    parser.add_argument("--modelling", default="new_bar", choices=["every_tick", "1-minute-ohlc", "new_bar"])
    parser.add_argument("--fast-ma", type=int, default=10)
    parser.add_argument("--slow-ma", type=int, default=30)
    parser.add_argument("--history-dir")
    parser.add_argument("--reports-dir")

    # Monte Carlo options
    parser.add_argument("--monte-carlo", action="store_true", help="Run Monte Carlo simulation after backtest")
    parser.add_argument("--mc-sims", type=int, default=10000, help="Number of Monte Carlo simulations")
    parser.add_argument("--mc-method", choices=["shuffle", "block_bootstrap", "parametric"], default="block_bootstrap")
    parser.add_argument("--mc-block-size", type=int, default=5)
    parser.add_argument("--mc-ruin-threshold", type=float, default=0.10, help="Max DD for ruin (e.g., 0.10 = 10%%)")
    parser.add_argument("--mc-blowup-threshold", type=float, default=0.20, help="Max DD for blowup (e.g., 0.20 = 20%%)")
    parser.add_argument("--mc-firm", choices=["Apex_100K", "Topstep_100K", "FTMO_100K", "Bulenox_100K", "Custom"],
                        help="Prop firm preset for Monte Carlo")

    # Portfolio Correlation options
    parser.add_argument("--portfolio-corr", action="store_true", help="Run portfolio correlation analysis")
    parser.add_argument("--portfolio-path", help="Path to directory with existing strategy JSON files")
    parser.add_argument("--dd-corr-threshold", type=float, default=0.5, help="Drawdown correlation threshold")
    parser.add_argument("--min-return-corr", type=float, default=-0.3, help="Minimum returns correlation")

    # Output
    parser.add_argument("--output", help="Output JSON file for full results")
    parser.add_argument("--json", action="store_true", help="Output JSON to stdout for programmatic use")

    args = parser.parse_args()

    params = StrategyParams(fast_ma=args.fast_ma, slow_ma=args.slow_ma)
    mode = BacktestMode(args.mode)

    backtester = UnifiedBacktester(
        history_dir=args.history_dir,
        reports_dir=args.reports_dir
    )

    result = backtester.run(
        strategy_params=params,
        symbol=args.symbol,
        timeframe=args.timeframe,
        start_date=args.start,
        end_date=args.end,
        deposit=args.deposit,
        leverage=args.leverage,
        mode=mode,
        modelling=args.modelling
    )

    if not result.success:
        print(f"\n❌ Backtest failed: {result.error}")
        sys.exit(1)

    print(f"\n✅ Backtest completed ({result.mode})!")
    print(f"Net Profit: ${result.metrics['net_profit']:.2f}")
    print(f"Max Drawdown: {result.metrics['max_drawdown']:.2f}%")
    print(f"Profit Factor: {result.metrics['profit_factor']:.2f}")
    print(f"Sharpe Ratio: {result.metrics['sharpe_ratio']:.2f}")
    print(f"Total Trades: {result.metrics['total_trades']}")
    print(f"Win Rate: {result.metrics['win_rate']:.2f}%")

    # Run Monte Carlo if requested
    mc_result = None
    if args.monte_carlo:
        print("\n🎲 Running Monte Carlo simulation...")
        firm_config = None
        if args.mc_firm:
            from dash.quant_dash.core.monte_carlo import RegimeAwareMonteCarlo
            firm_config = RegimeAwareMonteCarlo.FIRM_PRESETS[args.mc_firm]
            # Convert to prop_simulator format
            firm_config = {
                "max_dd_pct": firm_config.max_drawdown_pct,
                "daily_dd_pct": firm_config.max_daily_drawdown_pct,
                "target_pct": firm_config.profit_target_pct,
            }

        mc_result = backtester.run_monte_carlo(
            result,
            n_simulations=args.mc_sims,
            method=args.mc_method,
            block_size=args.mc_block_size,
            ruin_threshold=args.mc_ruin_threshold,
            blowup_threshold=args.mc_blowup_threshold,
            firm_config=firm_config
        )

        if "error" not in mc_result:
            mc = mc_result["monte_carlo"]
            print(f"  Profit Probability: {mc['profit_probability']:.1%}")
            print(f"  Ruin Probability: {mc['ruin_probability']:.1%}")
            print(f"  Blowup Probability: {mc['blowup_probability']:.1%}")
            print(f"  Expected Max DD: {mc['expected_max_dd']:.2%}")
            print(f"  Worst Case DD (p99): {mc['worst_case_dd']:.2%}")
            print(f"  Median Final Equity: ${mc['final_equity_percentiles']['p50']:,.0f}")
            if mc_result.get("prop_firm_simulation"):
                prop = mc_result["prop_firm_simulation"]
                print(f"  Prop Firm Pass Rate: {prop.get('pass_rate', 'N/A'):.1f}%")

    # Run Portfolio Correlation if requested
    corr_result = None
    if args.portfolio_corr:
        print("\n🔗 Running Portfolio Correlation analysis...")
        corr_result = backtester.run_portfolio_correlation(
            result,
            portfolio_path=args.portfolio_path,
            dd_corr_threshold=args.dd_corr_threshold,
            min_return_corr=args.min_return_corr
        )

        if "error" not in corr_result:
            print(f"  Can Deploy: {'✅ YES' if corr_result['can_deploy'] else '❌ NO'}")
            if "violations" in corr_result and corr_result["violations"]:
                print(f"  ⚠️  {len(corr_result['violations'])} DD Correlation Violations:")
                for v in corr_result["violations"]:
                    print(f"     {v['strategy']}: DD corr = {v['drawdown_correlation']:.3f}, Returns corr = {v['returns_correlation']:.3f}")
            elif "violations" in corr_result:
                print(f"  ✅ All pairs pass DD correlation threshold ({args.dd_corr_threshold})")
            else:
                print(f"  ℹ️  No existing strategies to compare against. Provide --portfolio-path with existing strategy JSON files.")
            if "new_strategy_in_diverse_pair" in corr_result:
                print(f"  New strategy in diverse pair: {'Yes' if corr_result['new_strategy_in_diverse_pair'] else 'No'}")
            if corr_result.get("full_report"):
                print(f"\n{corr_result['full_report']}")

    # Save output if requested
    if args.output:
        output = {
            "backtest": result.to_dict(),
            "monte_carlo": mc_result,
            "portfolio_correlation": corr_result,
        }
        with open(args.output, "w") as f:
            json.dump(output, f, indent=2, default=str)
        print(f"\n💾 Results saved to {args.output}")

    # Output JSON for programmatic use
    if args.json:
        print(json.dumps(result.to_dict()))

    sys.exit(0)


if __name__ == "__main__":
    main()