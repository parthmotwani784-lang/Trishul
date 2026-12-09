#!/usr/bin/env python3
"""
Auto Backtest CLI — Standalone script for running StrategyTester5 backtests.
Called by MCP Server as subprocess.

Usage:
    python auto_backtest.py --expert TestStrategy --symbol EURUSD --timeframe M15 \
        --start "01.01.2024 00:00" --end "31.12.2024 23:59" \
        --deposit 100000 --leverage 100 --modelling new_bar \
        --history-dir <path> --reports-dir <path>
"""

import argparse
import sys
import json
from pathlib import Path

# Add project paths
sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "dash" / "quant_dash" / "core"))

from unified_backtest import (
    UnifiedBacktester, BacktestMode, StrategyParams, BacktestResult,
    EventDrivenEngine
)


def parse_args():
    parser = argparse.ArgumentParser(description="Auto Backtest using StrategyTester5")
    parser.add_argument("--expert", required=True, help="Expert/Strategy name")
    parser.add_argument("--symbol", required=True, help="Trading symbol (e.g., EURUSD)")
    parser.add_argument("--timeframe", required=True, help="Timeframe (M1, M5, M15, M30, H1, H4, D1)")
    parser.add_argument("--start", required=True, help="Start date DD.MM.YYYY HH:MM")
    parser.add_argument("--end", required=True, help="End date DD.MM.YYYY HH:MM")
    parser.add_argument("--deposit", type=float, default=100000, help="Initial deposit")
    parser.add_argument("--leverage", type=int, default=100, help="Leverage (e.g., 100 for 1:100)")
    parser.add_argument("--modelling", default="new_bar", choices=["every_tick", "1-minute-ohlc", "new_bar"],
                        help="Modelling quality")
    parser.add_argument("--history-dir", required=True, help="History data directory")
    parser.add_argument("--reports-dir", required=True, help="Reports output directory")
    parser.add_argument("--fast-ma", type=int, default=10, help="Fast MA period")
    parser.add_argument("--slow-ma", type=int, default=30, help="Slow MA period")
    parser.add_argument("--stop-loss", type=int, default=200, help="Stop loss in points")
    parser.add_argument("--take-profit", type=int, default=400, help="Take profit in points")
    parser.add_argument("--risk-pct", type=float, default=1.0, help="Risk per trade percent")
    return parser.parse_args()


def main():
    args = parse_args()

    # Create strategy parameters
    params = StrategyParams(
        fast_ma=args.fast_ma,
        slow_ma=args.slow_ma,
        stop_loss_points=args.stop_loss,
        take_profit_points=args.take_profit,
        risk_pct=args.risk_pct
    )

    # Run backtest
    try:
        engine = EventDrivenEngine(
            history_dir=args.history_dir,
            reports_dir=args.reports_dir,
            broker_data_dir=str(Path(args.reports_dir).parent / "broker_data")
        )

        result = engine.run(
            expert_name=args.expert,
            symbol=args.symbol,
            timeframe=args.timeframe,
            start_date=args.start,
            end_date=args.end,
            deposit=args.deposit,
            leverage=args.leverage,
            modelling=args.modelling,
            params=params
        )

        # Output JSON result for MCP server to parse
        print(json.dumps(result.to_dict(), indent=2))
        sys.exit(0 if result.success else 1)

    except Exception as e:
        error_result = {
            "success": False,
            "error": str(e),
            "equity_curve": [],
            "trades": [],
            "metrics": {}
        }
        print(json.dumps(error_result, indent=2))
        sys.exit(1)


if __name__ == "__main__":
    main()