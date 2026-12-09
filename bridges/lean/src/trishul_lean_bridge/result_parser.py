"""Parse LEAN backtest results into unified TradeList format."""

import json
import re
from pathlib import Path
from typing import Any
from dataclasses import dataclass
from datetime import datetime

import pandas as pd
import structlog

from dash.quant_dash.core.trade_schema import TradeList, Trade

logger = structlog.get_logger(__name__)


@dataclass
class LeanBacktestMetrics:
    """Extracted metrics from LEAN results.json."""

    total_trades: int = 0
    win_rate: float = 0.0
    profit_loss_ratio: float = 0.0
    sharpe_ratio: float = 0.0
    sortino_ratio: float = 0.0
    max_drawdown: float = 0.0
    total_profit: float = 0.0
    total_fees: float = 0.0
    average_win: float = 0.0
    average_loss: float = 0.0
    profit_factor: float = 0.0
    expectancy: float = 0.0


@dataclass
class LeanParseResult:
    """Result of parsing LEAN backtest output."""

    trade_list: TradeList
    metrics: LeanBacktestMetrics
    equity_curve: list[float]
    backtest_id: str
    success: bool
    error: str | None = None


def normalize_symbol(lean_symbol: str) -> str:
    """
    Normalize LEAN symbol to Trishul symbol.

    LEAN: "GC 02-24", "ES 03-24", "6E 03-24"
    Trishul: "GC", "ES", "6E"
    """
    # Remove contract month suffix
    normalized = re.sub(r'\s+\d{2}-\d{2}$', '', lean_symbol)
    # Remove any remaining spaces
    normalized = normalized.replace(" ", "")
    return normalized


def parse_lean_trades(trades_json_path: Path) -> list[Trade]:
    """
    Parse LEAN trades.json into list of Trade objects.

    LEAN trade format:
    {
        "EntryTime": "2024-01-02T09:30:00Z",
        "ExitTime": "2024-01-02T10:15:00Z",
        "Symbol": "GC 02-24",
        "Direction": 1,  # 1 = long, -1 = short
        "EntryPrice": 2040.20,
        "ExitPrice": 2045.50,
        "Quantity": 2,
        "Commission": 5.00,
        "Slippage": 0.20,
        "ProfitLoss": 1054.60,
        "MAE": -200.00,
        "MFE": 1200.00,
        "StrategyId": "breakout_gc",
        "BacktestId": "bt_123"
    }
    """
    if not trades_json_path.exists():
        logger.warning("trades_file_not_found", path=str(trades_json_path))
        return []

    with open(trades_json_path) as f:
        trades_data = json.load(f)

    trades = []
    for i, t in enumerate(trades_data):
        try:
            # Parse timestamps
            entry_time = pd.Timestamp(t["EntryTime"])
            exit_time = pd.Timestamp(t["ExitTime"])

            # Normalize symbol
            symbol = normalize_symbol(t["Symbol"])

            # Direction
            direction = "long" if t.get("Direction", 1) == 1 else "short"

            # Prices
            entry_price = float(t["EntryPrice"])
            exit_price = float(t["ExitPrice"])

            # Quantity
            quantity = abs(float(t.get("Quantity", 1)))

            # Commission & slippage
            commission = float(t.get("Commission", 0))
            slippage = float(t.get("Slippage", 0))

            # PnL
            pnl = float(t.get("ProfitLoss", 0))

            # MAE/MFE
            mae = float(t.get("MAE", 0))
            mfe = float(t.get("MFE", 0))

            # IDs
            strategy_id = t.get("StrategyId", "lean_backtest")
            backtest_id = t.get("BacktestId", "")

            trade = Trade(
                entry_time=entry_time,
                exit_time=exit_time,
                symbol=symbol,
                direction=direction,
                entry_price=entry_price,
                exit_price=exit_price,
                quantity=quantity,
                commission=commission,
                slippage=slippage,
                pnl=pnl,
                mae=mae,
                mfe=mfe,
                strategy_id=strategy_id,
                backtest_id=backtest_id,
            )
            trades.append(trade)

        except Exception as e:
            logger.warning("trade_parse_failed", index=i, error=str(e), trade=t)

    return trades


def parse_lean_results(results_json_path: Path) -> tuple[LeanBacktestMetrics, list[float]]:
    """
    Parse LEAN results.json for metrics and equity curve.

    Returns:
        (metrics, equity_curve)
    """
    metrics = LeanBacktestMetrics()
    equity_curve = []

    if not results_json_path.exists():
        logger.warning("results_file_not_found", path=str(results_json_path))
        return metrics, equity_curve

    with open(results_json_path) as f:
        results = json.load(f)

    # Extract statistics
    stats = results.get("Statistics", {})
    if stats:
        metrics.total_trades = int(stats.get("Total Trades", 0))
        metrics.win_rate = float(stats.get("Win Rate", 0.0))
        metrics.profit_loss_ratio = float(stats.get("Profit-Loss Ratio", 0.0))
        metrics.sharpe_ratio = float(stats.get("Sharpe Ratio", 0.0))
        metrics.sortino_ratio = float(stats.get("Sortino Ratio", 0.0))
        metrics.max_drawdown = float(stats.get("Maximum Drawdown", 0.0))
        metrics.total_profit = float(stats.get("Total Profit", 0.0))
        metrics.total_fees = float(stats.get("Total Fees", 0.0))
        metrics.average_win = float(stats.get("Average Win", 0.0))
        metrics.average_loss = float(stats.get("Average Loss", 0.0))

        # Calculate derived metrics
        if metrics.average_loss != 0:
            metrics.profit_factor = abs(metrics.average_win / metrics.average_loss) * (metrics.win_rate / (1 - metrics.win_rate)) if metrics.win_rate < 1 else float('inf')
        if metrics.total_trades > 0:
            metrics.expectancy = metrics.total_profit / metrics.total_trades

    # Extract equity curve
    charts = results.get("Charts", {})
    equity_chart = charts.get("Strategy Equity", {})
    series = equity_chart.get("Series", {})
    equity_series = series.get("Equity", {})
    values = equity_series.get("Values", [])

    for v in values:
        if isinstance(v, dict) and "y" in v:
            equity_curve.append(float(v["y"]))
        elif isinstance(v, (int, float)):
            equity_curve.append(float(v))

    return metrics, equity_curve


def find_latest_backtest_dir(output_dir: Path) -> Path | None:
    """Find the most recent backtest subdirectory."""
    if not output_dir.exists():
        return None

    backtest_dirs = [d for d in output_dir.iterdir() if d.is_dir()]
    if not backtest_dirs:
        return None

    return max(backtest_dirs, key=lambda d: d.stat().st_mtime)


def parse_lean_backtest_output(output_dir: Path) -> LeanParseResult:
    """
    Parse complete LEAN backtest output directory.

    Args:
        output_dir: Directory containing backtest results (e.g., project/backtests/bt_xxx/)

    Returns:
        LeanParseResult with TradeList, metrics, equity curve
    """
    # Find latest backtest directory
    backtest_dir = find_latest_backtest_dir(output_dir)
    if not backtest_dir:
        return LeanParseResult(
            trade_list=TradeList(trades=[]),
            metrics=LeanBacktestMetrics(),
            equity_curve=[],
            backtest_id="",
            success=False,
            error="No backtest directory found",
        )

    trades_file = backtest_dir / "trades.json"
    results_file = backtest_dir / "results.json"

    # Parse trades
    trades = parse_lean_trades(trades_file)
    trade_list = TradeList(trades=trades)

    # Parse metrics and equity curve
    metrics, equity_curve = parse_lean_results(results_file)

    # Extract backtest ID from directory name
    backtest_id = backtest_dir.name

    return LeanParseResult(
        trade_list=trade_list,
        metrics=metrics,
        equity_curve=equity_curve,
        backtest_id=backtest_id,
        success=True,
    )


def metrics_to_dict(metrics: LeanBacktestMetrics) -> dict[str, Any]:
    """Convert metrics to dictionary for LeanBacktestResult."""
    return {
        "total_trades": metrics.total_trades,
        "win_rate": metrics.win_rate,
        "profit_loss_ratio": metrics.profit_loss_ratio,
        "sharpe_ratio": metrics.sharpe_ratio,
        "sortino_ratio": metrics.sortino_ratio,
        "max_drawdown": metrics.max_drawdown,
        "total_profit": metrics.total_profit,
        "total_fees": metrics.total_fees,
        "average_win": metrics.average_win,
        "average_loss": metrics.average_loss,
        "profit_factor": metrics.profit_factor,
        "expectancy": metrics.expectancy,
    }