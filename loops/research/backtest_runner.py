"""
Backtest Runner — Connects NT8/MT5 bridges to Research Pipeline (Loop 3)
Provides unified interface for running backtests on either platform.
"""

import asyncio
import json
import logging
import os
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Union
import ruamel.yaml as yaml

# Import bridge clients
import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "bridges" / "nt8" / "python"))
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "bridges" / "mt5" / "mcp_server"))

try:
    from pipeline import NT8Bridge, BacktestRequest as NT8BacktestRequest, BacktestResult as NT8BacktestResult
except ImportError:
    NT8Bridge = None
    NT8BacktestRequest = None
    NT8BacktestResult = None

try:
    from mcp_server import MT5BridgeMCP, BacktestResult as MT5BacktestResult
except ImportError:
    MT5BridgeMCP = None
    MT5BacktestResult = None

from dash.quant_dash.core.trade_schema import TradeList, Trade

logger = logging.getLogger(__name__)


@dataclass
class BacktestConfig:
    """Unified backtest configuration."""
    strategy_name: str
    source_code: str
    symbol: str
    timeframe: str
    start_date: str
    end_date: str
    parameters: Dict[str, Any] = field(default_factory=dict)
    commission: float = 2.50
    slippage: float = 1
    session_template: str = "CME US Index Futures RTH"
    deposit: float = 100000
    leverage: int = 100
    platform: str = "auto"  # "nt8", "mt5", "auto"


@dataclass
class BacktestExecutionResult:
    """Unified backtest result."""
    success: bool
    platform: str
    strategy_name: str
    symbol: str
    timeframe: str
    start_date: str
    end_date: str
    metrics: Dict[str, float]
    equity_curve: List[float]
    trades: List[Dict[str, Any]]
    error: str = ""
    raw_result: Any = None
    execution_time_seconds: float = 0.0


class BacktestRunner:
    """
    Unified backtest runner for NT8 and MT5.
    Automatically selects platform based on asset class or explicit config.
    """

    # Platform selection by asset class
    FUTURES_SYMBOLS = {"NQ", "ES", "YM", "RTY", "GC", "SI", "CL", "ZB", "ZN", "6E", "6J", "6A", "6B", "6C"}
    CFD_SYMBOLS = {"XAUUSD", "US30", "US100", "US500", "BTCUSD", "ETHUSD",
                   "EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "NZDUSD", "USDCAD", "USDCHF"}

    def __init__(self, config_path: Optional[str] = None):
        self.config = self._load_config(config_path)
        self.nt8_bridge: Optional[NT8Bridge] = None
        self.mt5_bridge: Optional[MT5BridgeMCP] = None
        self._initialize_bridges()

    def _load_config(self, config_path: Optional[str]) -> Dict:
        """Load system configuration."""
        default_config = {
            "nt8": {
                "enabled": True,
                "nt8_path": r"C:\Program Files\NinjaTrader 8\bin64\NinjaTrader.exe",
                "nt8_data_dir": "",
                "compile_timeout": 60,
                "backtest_timeout": 300,
            },
            "mt5": {
                "enabled": True,
                "mt5_terminal_path": r"C:\Program Files\MetaTrader 5\terminal64.exe",
                "connector_port": 5555,
                "bridge_ea_path": "",
                "results_dir": "data/backtests",
                "timeout_compile": 60,
                "timeout_backtest": 300,
            },
            "defaults": {
                "commission": 2.50,
                "slippage_ticks": 1,
                "starting_balance": 100000,
            }
        }

        if config_path and Path(config_path).exists():
            yaml_loader = yaml.YAML(typ='safe')
            with open(config_path) as f:
                user_config = yaml_loader.load(f)
                # Deep merge
                for key, value in user_config.items():
                    if key in default_config and isinstance(value, dict):
                        default_config[key].update(value)
                    else:
                        default_config[key] = value

        return default_config

    def _initialize_bridges(self):
        """Initialize bridge connections."""
        # NT8 Bridge
        if self.config["nt8"]["enabled"] and NT8Bridge:
            try:
                from pipeline import NT8Config
                nt8_config = NT8Config(
                    nt8_path=self.config["nt8"]["nt8_path"],
                    nt8_data_dir=self.config["nt8"]["nt8_data_dir"] or None,
                    compile_timeout=self.config["nt8"]["compile_timeout"],
                    backtest_timeout=self.config["nt8"]["backtest_timeout"],
                )
                self.nt8_bridge = NT8Bridge(nt8_config)
                logger.info("NT8 Bridge initialized")
            except Exception as e:
                logger.warning(f"NT8 Bridge init failed: {e}")

        # MT5 Bridge
        if self.config["mt5"]["enabled"] and MT5BridgeMCP:
            try:
                self.mt5_bridge = MT5BridgeMCP()
                logger.info("MT5 Bridge initialized")
            except Exception as e:
                logger.warning(f"MT5 Bridge init failed: {e}")

    def _select_platform(self, symbol: str, explicit_platform: str) -> str:
        """Select platform based on symbol or explicit choice."""
        if explicit_platform in ("nt8", "mt5"):
            return explicit_platform

        # Auto-select by asset class
        if symbol in self.FUTURES_SYMBOLS:
            return "nt8"
        elif symbol in self.CFD_SYMBOLS:
            return "mt5"

        # Default to NT8 for futures-like symbols
        return "nt8"

    async def run_backtest(self, config: BacktestConfig) -> BacktestExecutionResult:
        """Run backtest on appropriate platform."""
        import time
        start_time = time.time()

        platform = self._select_platform(config.symbol, config.platform)
        logger.info(f"Running backtest for {config.strategy_name} on {platform.upper()} ({config.symbol} {config.timeframe})")

        if platform == "nt8":
            result = await self._run_nt8_backtest(config)
        elif platform == "mt5":
            result = await self._run_mt5_backtest(config)
        else:
            result = BacktestExecutionResult(
                success=False,
                platform=platform,
                strategy_name=config.strategy_name,
                symbol=config.symbol,
                timeframe=config.timeframe,
                start_date=config.start_date,
                end_date=config.end_date,
                metrics={},
                equity_curve=[],
                trades=[],
                error=f"Unknown platform: {platform}"
            )

        result.execution_time_seconds = time.time() - start_time
        return result

    async def _run_nt8_backtest(self, config: BacktestConfig) -> BacktestExecutionResult:
        """Run backtest via NT8 Bridge."""
        if not self.nt8_bridge:
            return BacktestExecutionResult(
                success=False,
                platform="nt8",
                strategy_name=config.strategy_name,
                symbol=config.symbol,
                timeframe=config.timeframe,
                start_date=config.start_date,
                end_date=config.end_date,
                metrics={},
                equity_curve=[],
                trades=[],
                error="NT8 Bridge not initialized"
            )

        try:
            request = NT8BacktestRequest(
                strategy_name=config.strategy_name,
                source_code=config.source_code,
                symbol=config.symbol,
                timeframe=config.timeframe,
                start_date=config.start_date,
                end_date=config.end_date,
                parameters=config.parameters,
                commission=config.commission,
                slippage=config.slippage,
            )

            nt8_result = await self.nt8_bridge.run_backtest(request)

            return BacktestExecutionResult(
                success=nt8_result.success,
                platform="nt8",
                strategy_name=nt8_result.strategy_name,
                symbol=nt8_result.symbol,
                timeframe=nt8_result.timeframe,
                start_date=nt8_result.start_date,
                end_date=nt8_result.end_date,
                metrics=nt8_result.metrics,
                equity_curve=nt8_result.equity_curve,
                trades=nt8_result.trades,
                error=nt8_result.error,
                raw_result=nt8_result
            )
        except Exception as e:
            logger.error(f"NT8 backtest failed: {e}")
            return BacktestExecutionResult(
                success=False,
                platform="nt8",
                strategy_name=config.strategy_name,
                symbol=config.symbol,
                timeframe=config.timeframe,
                start_date=config.start_date,
                end_date=config.end_date,
                metrics={},
                equity_curve=[],
                trades=[],
                error=str(e)
            )

    async def _run_mt5_backtest(self, config: BacktestConfig) -> BacktestExecutionResult:
        """Run backtest via MT5 Bridge."""
        if not self.mt5_bridge:
            return BacktestExecutionResult(
                success=False,
                platform="mt5",
                strategy_name=config.strategy_name,
                symbol=config.symbol,
                timeframe=config.timeframe,
                start_date=config.start_date,
                end_date=config.end_date,
                metrics={},
                equity_curve=[],
                trades=[],
                error="MT5 Bridge not initialized"
            )

        try:
            # Start connector if not running
            if self.mt5_bridge.status.value != "connected":
                await self.mt5_bridge.start_connector()

            # First compile the strategy
            compile_result = await self.mt5_bridge.compile_strategy(config.source_code, config.strategy_name)
            if not compile_result.success:
                return BacktestExecutionResult(
                    success=False,
                    platform="mt5",
                    strategy_name=config.strategy_name,
                    symbol=config.symbol,
                    timeframe=config.timeframe,
                    start_date=config.start_date,
                    end_date=config.end_date,
                    metrics={},
                    equity_curve=[],
                    trades=[],
                    error=f"Compile failed: {compile_result.errors}"
                )

            # Convert timeframe to MT5 format
            mt5_tf = self._convert_timeframe_mt5(config.timeframe)

            # Run backtest
            mt5_result = await self.mt5_bridge.run_backtest(
                expert_name=config.strategy_name,
                symbol=config.symbol,
                timeframe=mt5_tf,
                start_date=config.start_date.replace("-", "."),
                end_date=config.end_date.replace("-", "."),
                parameters=config.parameters,
                deposit=config.deposit,
                leverage=config.leverage
            )

            return BacktestExecutionResult(
                success=mt5_result.success,
                platform="mt5",
                strategy_name=config.strategy_name,
                symbol=config.symbol,
                timeframe=config.timeframe,
                start_date=config.start_date,
                end_date=config.end_date,
                metrics=mt5_result.metrics,
                equity_curve=mt5_result.equity_curve,
                trades=mt5_result.trades,
                error=mt5_result.error,
                raw_result=mt5_result
            )
        except Exception as e:
            logger.error(f"MT5 backtest failed: {e}")
            return BacktestExecutionResult(
                success=False,
                platform="mt5",
                strategy_name=config.strategy_name,
                symbol=config.symbol,
                timeframe=config.timeframe,
                start_date=config.start_date,
                end_date=config.end_date,
                metrics={},
                equity_curve=[],
                trades=[],
                error=str(e)
            )

    def _convert_timeframe_mt5(self, timeframe: str) -> str:
        """Convert timeframe string to MT5 format."""
        tf_map = {
            "Tick": "TICK",
            "Second": "S30",
            "Second30": "S30",
            "Minute": "M1",
            "Minute1": "M1",
            "Minute5": "M5",
            "Minute15": "M15",
            "Minute30": "M30",
            "Hour": "H1",
            "Hour1": "H1",
            "Hour4": "H4",
            "Day": "D1",
            "Week": "W1",
            "Month": "MN1",
        }
        return tf_map.get(timeframe, "M15")

    def to_tradelist(self, result: BacktestExecutionResult) -> TradeList:
        """Convert unified result to TradeList."""
        trades = []
        for t in result.trades:
            # Normalize trade format
            entry_time = t.get("entry_time", t.get("EntryTime", t.get("Entry Time", "")))
            exit_time = t.get("exit_time", t.get("ExitTime", t.get("Exit Time", "")))

            if isinstance(entry_time, str):
                entry_time = datetime.fromisoformat(entry_time.replace("Z", "+00:00"))
            if isinstance(exit_time, str):
                exit_time = datetime.fromisoformat(exit_time.replace("Z", "+00:00"))

            trades.append(Trade(
                entry_time=entry_time,
                exit_time=exit_time,
                symbol=t.get("symbol", result.symbol),
                direction=t.get("direction", t.get("Direction", "long")).lower(),
                entry_price=float(t.get("entry_price", t.get("EntryPrice", t.get("Entry Price", 0)))),
                exit_price=float(t.get("exit_price", t.get("ExitPrice", t.get("Exit Price", 0)))),
                size=float(t.get("size", t.get("quantity", t.get("Quantity", t.get("Qty", t.get("Contracts", 1)))))),
                pnl=float(t.get("pnl", t.get("profit", t.get("NetProfit", t.get("PnL", t.get("Net Profit", 0)))))),
                commission=float(t.get("commission", t.get("Commission", 0))),
                swap=float(t.get("swap", t.get("slippage", t.get("Slippage", t.get("Swap", 0))))),
                strategy=result.strategy_name,
                account=f"{result.platform.upper()}_Backtest",
                ticket=str(t.get("ticket", t.get("Ticket", ""))),
                tags=[result.timeframe, result.platform]
            ))
        return TradeList(trades)

    async def run_multi_symbol_backtest(
        self,
        strategy_name: str,
        source_code: str,
        symbols: List[str],
        timeframe: str,
        start_date: str,
        end_date: str,
        parameters: Dict[str, Any] = None,
        platform: str = "auto"
    ) -> Dict[str, BacktestExecutionResult]:
        """Run backtest on multiple symbols (for Gate 5: Multi-Instrument)."""
        results = {}
        parameters = parameters or {}

        for symbol in symbols:
            logger.info(f"Running multi-symbol backtest: {symbol}")
            config = BacktestConfig(
                strategy_name=f"{strategy_name}_{symbol}",
                source_code=source_code,
                symbol=symbol,
                timeframe=timeframe,
                start_date=start_date,
                end_date=end_date,
                parameters=parameters,
                platform=platform
            )
            results[symbol] = await self.run_backtest(config)

        return results

    async def run_multi_timeframe_backtest(
        self,
        strategy_name: str,
        source_code: str,
        symbol: str,
        timeframes: List[str],
        start_date: str,
        end_date: str,
        parameters: Dict[str, Any] = None,
        platform: str = "auto"
    ) -> Dict[str, BacktestExecutionResult]:
        """Run backtest on multiple timeframes (for Gate 4: Multi-Timeframe)."""
        results = {}
        parameters = parameters or {}

        for tf in timeframes:
            logger.info(f"Running multi-timeframe backtest: {tf}")
            config = BacktestConfig(
                strategy_name=f"{strategy_name}_{tf}",
                source_code=source_code,
                symbol=symbol,
                timeframe=tf,
                start_date=start_date,
                end_date=end_date,
                parameters=parameters,
                platform=platform
            )
            results[tf] = await self.run_backtest(config)

        return results

    async def run_param_robustness_backtest(
        self,
        strategy_name: str,
        source_code: str,
        symbol: str,
        timeframe: str,
        start_date: str,
        end_date: str,
        base_parameters: Dict[str, Any],
        param_variations: Dict[str, List[Any]],
        platform: str = "auto"
    ) -> Dict[str, BacktestExecutionResult]:
        """Run backtest with parameter variations (for Gate 3: Param Robustness).

        Args:
            param_variations: {param_name: [value1, value2, ...]}
                            Will test each param at each value while keeping others at base.
        """
        results = {}

        # Test each parameter variation
        for param_name, values in param_variations.items():
            for value in values:
                params = base_parameters.copy()
                params[param_name] = value

                var_name = f"{param_name}_{value}"
                logger.info(f"Running robustness test: {var_name}")

                config = BacktestConfig(
                    strategy_name=f"{strategy_name}_{var_name}",
                    source_code=source_code,
                    symbol=symbol,
                    timeframe=timeframe,
                    start_date=start_date,
                    end_date=end_date,
                    parameters=params,
                    platform=platform
                )
                results[var_name] = await self.run_backtest(config)

        return results


async def main():
    """CLI entry point for testing."""
    import argparse

    parser = argparse.ArgumentParser(description="Unified Backtest Runner")
    parser.add_argument("--strategy", required=True, help="Strategy name")
    parser.add_argument("--source", required=True, help="Path to strategy source")
    parser.add_argument("--symbol", default="NQ")
    parser.add_argument("--timeframe", default="Minute15")
    parser.add_argument("--start", default="2020-01-01")
    parser.add_argument("--end", default="2024-12-31")
    parser.add_argument("--params", default="{}", help="JSON parameters")
    parser.add_argument("--platform", default="auto", choices=["nt8", "mt5", "auto"])
    parser.add_argument("--config", help="Config YAML path")

    args = parser.parse_args()

    source_code = Path(args.source).read_text()

    runner = BacktestRunner(args.config)

    config = BacktestConfig(
        strategy_name=args.strategy,
        source_code=source_code,
        symbol=args.symbol,
        timeframe=args.timeframe,
        start_date=args.start,
        end_date=args.end,
        parameters=json.loads(args.params),
        platform=args.platform
    )

    result = await runner.run_backtest(config)

    print(json.dumps({
        "success": result.success,
        "platform": result.platform,
        "strategy_name": result.strategy_name,
        "symbol": result.symbol,
        "timeframe": result.timeframe,
        "metrics": result.metrics,
        "num_trades": len(result.trades),
        "execution_time": result.execution_time_seconds,
        "error": result.error
    }, indent=2, default=str))


if __name__ == "__main__":
    asyncio.run(main())