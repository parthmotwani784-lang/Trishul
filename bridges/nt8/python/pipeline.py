"""
NT8 Autonomous Backtesting Pipeline
Based on tradesdontlie/auto-ninja-trader pattern
"""

import os
import sys
import json
import time
import shutil
import logging
import subprocess
from pathlib import Path
from dataclasses import dataclass, asdict
from typing import Optional, Dict, Any, List
from datetime import datetime

# Add project root for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

try:
    import pywinauto
    from pywinauto.application import Application
    from pywinauto.timings import Timings
    PYWINAUTO_AVAILABLE = True
except ImportError:
    PYWINAUTO_AVAILABLE = False
    pywinauto = None

# Quant Dash integration
try:
    from dash.quant_dash.core.trade_schema import TradeList
    QUANT_DASH_AVAILABLE = True
except ImportError:
    QUANT_DASH_AVAILABLE = False
    TradeList = None

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Paths
NT8_DOCUMENTS = Path(os.path.expanduser(r"~\Documents\NinjaTrader 8"))
NT8_CUSTOM_STRATEGIES = NT8_DOCUMENTS / "bin" / "Custom" / "Strategies"
NT8_ADDONS_DIR = NT8_DOCUMENTS / "bin" / "Custom" / "AddOns" / "TrishulBridge"
NT8_BACKTEST_DIR = NT8_DOCUMENTS / "db" / "backtest"
BRIDGE_DIR = Path(__file__).parent
STRATEGIES_SOURCE_DIR = BRIDGE_DIR.parent / "strategies_source"
CONFIG_PATH = BRIDGE_DIR / "config.json"
COMPILE_SIGNAL = STRATEGIES_SOURCE_DIR / "compile_signal.txt"
COMPILE_RESULT = STRATEGIES_SOURCE_DIR / "compile_signal.txt.result"
RESULTS_DIR = NT8_ADDONS_DIR / "Results"
LOGS_DIR = BRIDGE_DIR / "Logs"

# Ensure directories exist
for d in [STRATEGIES_SOURCE_DIR, NT8_ADDONS_DIR, RESULTS_DIR, LOGS_DIR]:
    d.mkdir(parents=True, exist_ok=True)


@dataclass
class BacktestConfig:
    """Configuration for a backtest run"""
    strategy_name: str
    symbol: str
    timeframe: str
    start_date: str
    end_date: str
    parameters: Dict[str, Any]
    commission: float = 2.50
    slippage: int = 1
    session_template: str = "CME US Index Futures RTH"
    starting_capital: float = 100000.0


@dataclass
class BacktestResult:
    """Result of a backtest run"""
    success: bool
    strategy_name: str
    compile_success: bool
    backtest_success: bool
    metrics: Dict[str, Any]
    equity_curve: List[float]
    trades: List[Dict[str, Any]]
    result_file_path: Optional[str] = None
    error: Optional[str] = None
    timestamp: str = ""


def load_config() -> Dict[str, Any]:
    """Load bridge configuration from JSON"""
    if CONFIG_PATH.exists():
        with open(CONFIG_PATH) as f:
            return json.load(f)
    return {}


def write_compile_signal(config: BacktestConfig) -> None:
    """Write compile signal file for NT8 addon"""
    signal = {
        "strategy_name": config.strategy_name,
        "symbol": config.symbol,
        "timeframe": config.timeframe,
        "start_date": config.start_date,
        "end_date": config.end_date,
        "parameters": config.parameters,
        "commission": config.commission,
        "slippage": config.slippage,
        "session_template": config.session_template,
        "starting_capital": config.starting_capital,
    }
    with open(COMPILE_SIGNAL, "w") as f:
        json.dump(signal, f, indent=2)
    logger.info(f"Wrote compile signal for {config.strategy_name}")


def read_compile_result(timeout: int = 300) -> Optional[Dict[str, Any]]:
    """Poll for compile result from NT8 addon"""
    start = time.time()
    while time.time() - start < timeout:
        if COMPILE_RESULT.exists():
            try:
                with open(COMPILE_RESULT) as f:
                    result = json.load(f)
                COMPILE_RESULT.unlink()  # Clean up
                return result
            except (json.JSONDecodeError, IOError):
                pass
        time.sleep(1)
    return None


def deploy_strategy(strategy_name: str, source_code: str) -> bool:
    """Deploy strategy .cs file to NT8 strategies source folder"""
    try:
        strategy_file = STRATEGIES_SOURCE_DIR / f"{strategy_name}.cs"
        with open(strategy_file, "w") as f:
            f.write(source_code)
        logger.info(f"Deployed strategy to {strategy_file}")
        return True
    except Exception as e:
        logger.error(f"Failed to deploy strategy: {e}")
        return False


def ensure_nt8_running() -> bool:
    """Check if NT8 is running with our addon loaded"""
    try:
        # Check for NT8 process
        result = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq NinjaTrader*"],
            capture_output=True, text=True
        )
        if "NinjaTrader" not in result.stdout:
            logger.warning("NinjaTrader process not found")
            return False
        return True
    except Exception as e:
        logger.error(f"Error checking NT8 process: {e}")
        return False


def run_backtest_gui_automation(config: BacktestConfig, gui_timeout: int = 600) -> bool:
    """
    Run backtest via GUI automation (pywinauto)
    This is the tradesdontlie pattern - controlling Strategy Analyzer directly
    """
    if not PYWINAUTO_AVAILABLE:
        logger.error("pywinauto not available - cannot run GUI automation")
        return False

    try:
        # Connect to NT8
        app = Application(backend="uia").connect(
            title_re=".*NinjaTrader.*", timeout=10
        )
        main_window = app.window(title_re=".*NinjaTrader.*")

        # Open Strategy Analyzer (Ctrl+Alt+S or menu)
        main_window.type_keys("^%s")  # Ctrl+Alt+S
        time.sleep(2)

        sa = app.window(title_re=".*Strategy Analyzer.*")
        sa.wait("ready", timeout=10)

        # Select strategy
        strategy_combo = sa.child_window(auto_id="NinjaScriptSelector", control_type="ComboBox")
        strategy_combo.select(config.strategy_name)
        time.sleep(1)

        # Set instrument
        instrument_combo = sa.child_window(auto_id="InstrumentSelector", control_type="ComboBox")
        instrument_combo.select(config.symbol)
        time.sleep(0.5)

        # Set bars period
        bars_period_combo = sa.child_window(auto_id="BarsPeriodSelector", control_type="ComboBox")
        bars_period_combo.select(config.timeframe)
        time.sleep(0.5)

        # Set date range
        start_date_edit = sa.child_window(auto_id="StartDateEditor", control_type="Edit")
        start_date_edit.set_text(config.start_date)
        time.sleep(0.2)

        end_date_edit = sa.child_window(auto_id="EndDateEditor", control_type="Edit")
        end_date_edit.set_text(config.end_date)
        time.sleep(0.2)

        # Set starting capital
        capital_edit = sa.child_window(auto_id="StartingCapitalEditor", control_type="Edit")
        capital_edit.set_text(str(config.starting_capital))
        time.sleep(0.2)

        # Set commission
        commission_edit = sa.child_window(auto_id="CommissionEditor", control_type="Edit")
        commission_edit.set_text(str(config.commission))
        time.sleep(0.2)

        # Set slippage
        slippage_edit = sa.child_window(auto_id="SlippageEditor", control_type="Edit")
        slippage_edit.set_text(str(config.slippage))
        time.sleep(0.2)

        # Set session template
        session_combo = sa.child_window(auto_id="SessionTemplateSelector", control_type="ComboBox")
        session_combo.select(config.session_template)
        time.sleep(0.5)

        # Set strategy parameters via property grid
        for param_name, param_value in config.parameters.items():
            auto_id = f"{config.strategy_name}PropertyGridEditorPDEX_{param_name}"
            try:
                param_edit = sa.child_window(auto_id=auto_id, control_type="Edit")
                param_edit.set_text(str(param_value))
                time.sleep(0.1)
            except Exception:
                logger.warning(f"Could not set parameter {param_name}")

        # Run backtest
        run_button = sa.child_window(auto_id="RunButton", control_type="Button")
        run_button.click()
        logger.info("Backtest started, waiting for completion...")

        # Wait for completion (poll results folder)
        start_wait = time.time()
        result_pattern = f"{config.strategy_name}_{config.symbol}_*.json"
        while time.time() - start_wait < gui_timeout:
            results = list(NT8_BACKTEST_DIR.glob(result_pattern))
            if results:
                latest = max(results, key=lambda p: p.stat().st_mtime)
                # Wait for file to stabilize
                time.sleep(2)
                if latest.stat().st_size > 0:
                    logger.info(f"Backtest completed: {latest}")
                    return True
            time.sleep(5)

        logger.error("Backtest timeout")
        return False

    except Exception as e:
        logger.error(f"GUI automation error: {e}")
        return False


def parse_nt8_results(config: BacktestConfig) -> Optional[BacktestResult]:
    """Parse NT8 backtest results JSON"""
    result_pattern = f"{config.strategy_name}_{config.symbol}_*.json"
    results = list(NT8_BACKTEST_DIR.glob(result_pattern))
    if not results:
        return None

    latest = max(results, key=lambda p: p.stat().st_mtime)
    try:
        with open(latest) as f:
            data = json.load(f)

        # Copy to our results folder with timestamp
        dest = RESULTS_DIR / f"{config.strategy_name}_{datetime.now():%Y%m%d_%H%M%S}.json"
        shutil.copy2(latest, dest)

        perf = data.get("Performance", {})
        trades = data.get("Trades", [])

        # Convert to TradeList for Quant Dash
        tradelist = None
        if QUANT_DASH_AVAILABLE and trades:
            try:
                tradelist = TradeList.from_nt8_backtest(
                    latest,
                    strategy=config.strategy_name,
                    symbol=config.symbol
                )
            except Exception as e:
                logger.warning(f"Could not convert to TradeList: {e}")

        result = BacktestResult(
            success=True,
            strategy_name=config.strategy_name,
            compile_success=True,
            backtest_success=True,
            metrics={
                "net_profit": perf.get("NetProfit", 0),
                "total_trades": perf.get("TotalTrades", 0),
                "win_rate": perf.get("WinRate", 0),
                "profit_factor": perf.get("ProfitFactor", 0),
                "sharpe_ratio": perf.get("SharpeRatio", 0),
                "max_drawdown": perf.get("MaxDrawdown", 0),
                "avg_trade": perf.get("AvgTrade", 0),
            },
            equity_curve=[p.get("Equity", 0) for p in data.get("EquityCurve", [])],
            trades=trades,
            result_file_path=str(dest),
            timestamp=datetime.now().isoformat()
        )

        # Attach tradelist for downstream use
        if tradelist:
            result.tradelist = tradelist

        return result
    except Exception as e:
        logger.error(f"Failed to parse results: {e}")
        return None


# =============================================================================
# Mock Mode for Testing
# =============================================================================

def generate_mock_backtest_result(config: BacktestConfig) -> BacktestResult:
    """Generate realistic mock backtest results for testing."""
    import random

    # Seed for reproducible results based on strategy name
    random.seed(hash(config.strategy_name) % 2**32)

    # Generate metrics
    total_trades = random.randint(150, 400)
    win_rate = random.uniform(45, 65)
    profit_factor = random.uniform(1.1, 2.5)
    net_profit = random.uniform(10000, 100000)
    max_drawdown = random.uniform(2000, 15000)
    sharpe_ratio = random.uniform(0.8, 2.5)
    avg_trade = net_profit / total_trades if total_trades > 0 else 0

    # Generate equity curve
    equity = config.starting_capital
    equity_curve = [equity]
    for _ in range(total_trades):
        trade_pnl = random.uniform(-500, 800)
        equity += trade_pnl
        equity_curve.append(equity)

    # Generate trades
    trades = []
    from datetime import timedelta
    current_date = datetime.fromisoformat(config.start_date)
    end_date = datetime.fromisoformat(config.end_date)

    for i in range(total_trades):
        if current_date >= end_date:
            break
        direction = random.choice(["Long", "Short"])
        entry_price = random.uniform(1800, 2100) if config.symbol == "XAUUSD" else random.uniform(4000, 6000)
        pnl = random.uniform(-1000, 2000)
        trades.append({
            "entry_time": (current_date + timedelta(days=random.randint(0, 3))).isoformat(),
            "exit_time": (current_date + timedelta(days=random.randint(3, 10))).isoformat(),
            "direction": direction,
            "entry_price": round(entry_price, 2),
            "exit_price": round(entry_price + (pnl / 100), 2),
            "quantity": random.randint(1, 5),
            "profit": round(pnl, 2),
            "commission": round(config.commission * random.randint(1, 5), 2),
            "exit_reason": random.choice(["Target", "Stop", "Trail", "Session Close"])
        })
        current_date += timedelta(days=random.randint(5, 15))

    return BacktestResult(
        success=True,
        strategy_name=config.strategy_name,
        compile_success=True,
        backtest_success=True,
        metrics={
            "net_profit": round(net_profit, 2),
            "total_trades": total_trades,
            "win_rate": round(win_rate, 1),
            "profit_factor": round(profit_factor, 2),
            "sharpe_ratio": round(sharpe_ratio, 2),
            "max_drawdown": round(max_drawdown, 2),
            "avg_trade": round(avg_trade, 2),
        },
        equity_curve=equity_curve,
        trades=trades,
        result_file_path=f"mock://{config.strategy_name}_{datetime.now():%Y%m%d_%H%M%S}.json",
        timestamp=datetime.now().isoformat()
    )


async def run_backtest_pipeline(config: BacktestConfig, use_gui: bool = True, mock: bool = False) -> BacktestResult:
    """
    Full autonomous backtest pipeline:
    1. Deploy strategy
    2. Write compile signal
    3. Wait for compile result
    4. Run backtest (GUI automation or signal-based)
    5. Parse and return results
    """
    logger.info(f"Starting backtest pipeline for {config.strategy_name}")

    # Mock mode - return fake results immediately
    if mock:
        logger.info("MOCK MODE: Returning simulated backtest results")
        return generate_mock_backtest_result(config)

    # Step 1: Deploy strategy (source code should already be in strategies_source/)
    # In practice, the strategy .cs file is placed there beforehand

    # Step 2: Write compile signal
    write_compile_signal(config)

    # Step 3: Wait for compile
    compile_result = read_compile_result(timeout=60)
    if not compile_result:
        return BacktestResult(
            success=False,
            strategy_name=config.strategy_name,
            compile_success=False,
            backtest_success=False,
            metrics={},
            equity_curve=[],
            trades=[],
            error="Compile timeout - no result from NT8 addon",
            timestamp=datetime.now().isoformat()
        )

    if not compile_result.get("success", False):
        errors = compile_result.get("errors", [])
        return BacktestResult(
            success=False,
            strategy_name=config.strategy_name,
            compile_success=False,
            backtest_success=False,
            metrics={},
            equity_curve=[],
            trades=[],
            error=f"Compile failed: {errors}",
            timestamp=datetime.now().isoformat()
        )

    logger.info("Compile successful, starting backtest...")

    # Step 4: Run backtest
    if use_gui:
        backtest_ok = run_backtest_gui_automation(config)
    else:
        # Signal-based: NT8 addon runs backtest and writes result
        # This requires the addon to be enhanced to run backtests automatically
        backtest_ok = False
        logger.warning("Signal-based backtest not yet implemented")

    if not backtest_ok:
        return BacktestResult(
            success=False,
            strategy_name=config.strategy_name,
            compile_success=True,
            backtest_success=False,
            metrics={},
            equity_curve=[],
            trades=[],
            error="Backtest failed or timed out",
            timestamp=datetime.now().isoformat()
        )

    # Step 5: Parse results
    result = parse_nt8_results(config)
    if result:
        logger.info(f"Backtest completed: Net Profit=${result.metrics.get('net_profit', 0):,.2f}, "
                   f"Trades={result.metrics.get('total_trades', 0)}, "
                   f"PF={result.metrics.get('profit_factor', 0):.2f}")
    return result


# CLI Entry Point
def main():
    import argparse

    parser = argparse.ArgumentParser(description="NT8 Autonomous Backtesting Pipeline")
    parser.add_argument("strategy", help="Strategy name (without .cs)")
    parser.add_argument("--symbol", default="NQ", help="Instrument symbol")
    parser.add_argument("--timeframe", default="Minute15", help="Timeframe")
    parser.add_argument("--start", default="2020-01-01", help="Start date (YYYY-MM-DD)")
    parser.add_argument("--end", default="2024-12-31", help="End date (YYYY-MM-DD)")
    parser.add_argument("--params", default="{}", help="Strategy parameters as JSON")
    parser.add_argument("--commission", type=float, default=2.50, help="Commission per trade")
    parser.add_argument("--slippage", type=int, default=1, help="Slippage in ticks")
    parser.add_argument("--session", default="CME US Index Futures RTH", help="Session template")
    parser.add_argument("--capital", type=float, default=100000, help="Starting capital")
    parser.add_argument("--no-gui", action="store_true", help="Use signal-based (not GUI) backtest")
    parser.add_argument("--mock", action="store_true", help="Mock mode - return fake results for testing")
    parser.add_argument("--inspect", action="store_true", help="Inspect NT8 UI tree")
    parser.add_argument("--compile-only", action="store_true", help="Only deploy and compile")

    args = parser.parse_args()

    if args.inspect:
        if PYWINAUTO_AVAILABLE:
            app = Application(backend="uia").connect(title_re=".*NinjaTrader.*")
            main_window = app.window(title_re=".*NinjaTrader.*")
            main_window.print_control_identifiers()
        return

    config = BacktestConfig(
        strategy_name=args.strategy,
        symbol=args.symbol,
        timeframe=args.timeframe,
        start_date=args.start,
        end_date=args.end,
        parameters=json.loads(args.params),
        commission=args.commission,
        slippage=args.slippage,
        session_template=args.session,
        starting_capital=args.capital
    )

    if args.compile_only:
        write_compile_signal(config)
        result = read_compile_result(timeout=60)
        if result and result.get("success"):
            print("Compile: OK")
            sys.exit(0)
        else:
            print(f"Compile failed: {result}")
            sys.exit(1)

    # Run full pipeline
    import asyncio
    result = asyncio.run(run_backtest_pipeline(config, use_gui=not args.no_gui, mock=args.mock))

    # Output JSON for programmatic consumption
    output = {
        "success": result.success,
        "strategy_name": result.strategy_name,
        "compile_success": result.compile_success,
        "backtest_success": result.backtest_success,
        "metrics": result.metrics,
        "equity_curve": result.equity_curve,
        "trades": result.trades,
        "result_file_path": result.result_file_path,
        "error": result.error,
        "timestamp": result.timestamp,
    }
    print(json.dumps(output))

    if result.success:
        print(f"\n{'='*60}", file=sys.stderr)
        print(f"BACKTEST RESULT: {config.strategy_name}", file=sys.stderr)
        print(f"{'='*60}", file=sys.stderr)
        print(f"  Net Profit:    ${result.metrics.get('net_profit', 0):,.2f}", file=sys.stderr)
        print(f"  Total Trades:  {result.metrics.get('total_trades', 0)}", file=sys.stderr)
        print(f"  Win Rate:      {result.metrics.get('win_rate', 0):.1f}%", file=sys.stderr)
        print(f"  Profit Factor: {result.metrics.get('profit_factor', 0):.2f}", file=sys.stderr)
        print(f"  Sharpe Ratio:  {result.metrics.get('sharpe_ratio', 0):.2f}", file=sys.stderr)
        print(f"  Max Drawdown:  ${result.metrics.get('max_drawdown', 0):,.2f}", file=sys.stderr)
        print(f"  Avg Trade:     ${result.metrics.get('avg_trade', 0):,.2f}", file=sys.stderr)
        print(f"\nResult file: {result.result_file_path}", file=sys.stderr)
        sys.exit(0)
    else:
        print(f"\nBACKTEST FAILED: {result.error}", file=sys.stderr)
        sys.exit(1)


# =============================================================================
# NT8Bridge Class - Programmatic API for Quant Dash integration
# =============================================================================

@dataclass
class BacktestRequest:
    """Programmatic backtest request"""
    strategy_name: str
    source_code: str
    symbol: str
    timeframe: str
    start_date: str
    end_date: str
    parameters: Dict[str, Any]
    commission: float = 2.50
    slippage_ticks: int = 1
    session_template: str = "CME US Index Futures RTH"
    starting_capital: float = 100000.0


class NT8Bridge:
    """
    High-level bridge for NT8 backtesting.

    Usage:
        bridge = NT8Bridge()

        request = BacktestRequest(
            strategy_name="MyStrategy",
            source_code=open("MyStrategy.cs").read(),
            symbol="NQ",
            timeframe="Minute15",
            start_date="2020-01-01",
            end_date="2024-12-31",
            parameters={"Period": 20, "Multiplier": 2.0}
        )

        result = bridge.run_backtest(request)

        if result.success:
            trades = result.to_tradelist()  # TradeList for Quant Dash
            print(trades.summary_stats())
    """

    def __init__(self):
        self.config = load_config()

    def deploy_strategy(self, strategy_name: str, source_code: str) -> bool:
        """Deploy strategy source code to NT8 strategies folder"""
        return deploy_strategy(strategy_name, source_code)

    def run_backtest(self, request: BacktestRequest, use_gui: bool = True) -> BacktestResult:
        """Run full backtest pipeline"""
        # Deploy strategy
        self.deploy_strategy(request.strategy_name, request.source_code)

        # Create config
        config = BacktestConfig(
            strategy_name=request.strategy_name,
            symbol=request.symbol,
            timeframe=request.timeframe,
            start_date=request.start_date,
            end_date=request.end_date,
            parameters=request.parameters,
            commission=request.commission,
            slippage=request.slippage_ticks,
            session_template=request.session_template,
            starting_capital=request.starting_capital
        )

        # Run pipeline
        import asyncio
        return asyncio.run(run_backtest_pipeline(config, use_gui=use_gui))

    def compile_only(self, strategy_name: str, source_code: str) -> bool:
        """Deploy and compile only (no backtest)"""
        self.deploy_strategy(strategy_name, source_code)

        config = BacktestConfig(
            strategy_name=strategy_name,
            symbol="NQ",
            timeframe="Minute15",
            start_date="2020-01-01",
            end_date="2024-12-31",
            parameters={}
        )

        write_compile_signal(config)
        result = read_compile_result(timeout=60)
        return result and result.get("success", False)


# Add to_tradelist method to BacktestResult
def _backtest_result_to_tradelist(self) -> "TradeList":
    """Convert backtest result to TradeList for Quant Dash"""
    if not QUANT_DASH_AVAILABLE:
        raise RuntimeError("Quant Dash not available - install dash.quant_dash")

    if hasattr(self, 'tradelist') and self.tradelist:
        return self.tradelist

    if not self.trades:
        return TradeList()

    # Try to load from result file
    if self.result_file_path and Path(self.result_file_path).exists():
        return TradeList.from_nt8_backtest(
            self.result_file_path,
            strategy=self.strategy_name
        )

    # Fallback: create from trades list
    return TradeList.from_nt8_backtest(
        {"Trades": self.trades, "Strategy": self.strategy_name},
        strategy=self.strategy_name
    )

BacktestResult.to_tradelist = _backtest_result_to_tradelist


if __name__ == "__main__":
    main()