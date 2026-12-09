"""Main LeanEngine - third independent backtesting engine for Trishul."""

import asyncio
import json
import uuid
import tempfile
import shutil
from pathlib import Path
from dataclasses import dataclass, field
from typing import Any, Literal
from datetime import datetime

import structlog

from .config import LeanEngineConfig, SymbolLeanConfig, DEFAULT_SYMBOL_CONFIGS, load_symbol_configs_from_yaml
from .cli_wrapper import LeanCLIWrapper, LeanCLIResult
from .data_adapter import DataAdapterRegistry, create_registry_from_yaml
from .strategy_translator import get_translator, list_strategy_types
from .result_parser import LeanParseResult, parse_lean_backtest_output, metrics_to_dict

logger = structlog.get_logger(__name__)


@dataclass
class LeanBacktestConfig:
    """Configuration for a single backtest run."""

    symbol: str
    data_source: Literal["dukascopy", "nt8_export"] = "dukascopy"
    start_date: str = "2018-01-01"
    end_date: str = "2024-12-31"
    resolution: Literal["tick", "second", "minute", "hour", "daily"] = "tick"
    cash: float = 100_000.0
    leverage: float = 1.0
    commission_per_contract: float = 2.50
    slippage_ticks: int = 1
    # Strategy
    strategy_type: Literal["breakout", "trend", "mean_reversion"] = "breakout"
    strategy_params: dict[str, Any] = field(default_factory=dict)


@dataclass
class LeanBacktestResult:
    """Result of a LEAN backtest."""

    success: bool
    trade_list: Any | None = None  # TradeList from quant_dash
    metrics: dict[str, Any] = field(default_factory=dict)
    equity_curve: list[float] = field(default_factory=list)
    backtest_id: str = ""
    error: str | None = None
    config: LeanBacktestConfig | None = None
    execution_time_seconds: float = 0.0


class LeanEngine:
    """
    LEAN backtesting engine for Trishul research pipeline.

    Provides independent validation for Gate 2 (OOS) and Gate 3 (param robustness).
    Uses Trishul's existing tick data (Dukascopy/NT8 exports) - zero data cost.
    """

    def __init__(
        self,
        config: LeanEngineConfig | None = None,
        instruments_yaml: Path | None = None,
    ):
        self.config = config or LeanEngineConfig()

        # Check Docker availability before initializing CLI
        self._docker_available = self._check_docker()
        if not self._docker_available:
            logger.warning("docker_not_available", msg="Docker not found - LEAN engine will be disabled")
            self.cli = None
            self.symbol_configs = {}
            self.data_registry = None
            return

        try:
            self.cli = LeanCLIWrapper(self.config)
        except RuntimeError as e:
            logger.warning("lean_cli_not_found", error=str(e))
            self.cli = None
            self.symbol_configs = {}
            self.data_registry = None
            return

        # Load symbol configs
        if instruments_yaml and instruments_yaml.exists():
            self.symbol_configs = load_symbol_configs_from_yaml(instruments_yaml)
        else:
            self.symbol_configs = DEFAULT_SYMBOL_CONFIGS

        # Create data adapter registry
        self.data_registry = DataAdapterRegistry(self.config)
        self.data_registry.register_symbol_configs(self.symbol_configs)

        logger.info("lean_engine_initialized", symbols=len(self.symbol_configs))

    def _check_docker(self) -> bool:
        """Check if Docker is available."""
        import subprocess
        try:
            result = subprocess.run(
                ["docker", "version", "--format", "{{.Server.Version}}"],
                capture_output=True,
                text=True,
                timeout=5
            )
            return result.returncode == 0
        except (subprocess.SubprocessError, FileNotFoundError):
            return False

    async def backtest(self, config: LeanBacktestConfig) -> LeanBacktestResult:
        """
        Run a single backtest.

        Args:
            config: Backtest configuration

        Returns:
            LeanBacktestResult with TradeList, metrics, equity curve
        """
        if not self._docker_available or self.cli is None:
            return LeanBacktestResult(
                success=False,
                error="LEAN engine not available (Docker not found or lean CLI not installed)",
                config=config,
            )

        start_time = datetime.now()
        backtest_id = f"lean_{config.symbol}_{uuid.uuid4().hex[:8]}"

        logger.info("lean_backtest_start", backtest_id=backtest_id, symbol=config.symbol)

        try:
            # Validate symbol
            if config.symbol not in self.symbol_configs:
                return LeanBacktestResult(
                    success=False,
                    error=f"Unknown symbol: {config.symbol}",
                    config=config,
                )

            symbol_config = self.symbol_configs[config.symbol]

            # Create temporary project
            project_dir = self._create_project(backtest_id, config, symbol_config)

            # Generate algorithm
            await self._generate_algorithm(project_dir, config, symbol_config)

            # Write config.json with data settings
            self._write_lean_config(project_dir, config, symbol_config)

            # Run backtest
            cli_result = await self.cli.backtest(project_dir)

            # Parse results
            if cli_result.success and cli_result.results_dir:
                parse_result = parse_lean_backtest_output(cli_result.results_dir)
                if parse_result.success:
                    result = LeanBacktestResult(
                        success=True,
                        trade_list=parse_result.trade_list,
                        metrics=metrics_to_dict(parse_result.metrics),
                        equity_curve=parse_result.equity_curve,
                        backtest_id=parse_result.backtest_id,
                        config=config,
                        execution_time_seconds=(datetime.now() - start_time).total_seconds(),
                    )
                else:
                    result = LeanBacktestResult(
                        success=False,
                        error=parse_result.error,
                        config=config,
                        execution_time_seconds=(datetime.now() - start_time).total_seconds(),
                    )
            else:
                result = LeanBacktestResult(
                    success=False,
                    error=cli_result.error,
                    config=config,
                    execution_time_seconds=(datetime.now() - start_time).total_seconds(),
                )

            # Cleanup
            if self.config.cleanup_temp:
                self.cli.cleanup_project(project_dir)

            logger.info(
                "lean_backtest_complete",
                backtest_id=backtest_id,
                success=result.success,
                trades=len(result.trade_list.trades) if result.trade_list else 0,
                exec_time=result.execution_time_seconds,
            )

            return result

        except Exception as e:
            logger.exception("lean_backtest_failed", backtest_id=backtest_id, error=str(e))
            return LeanBacktestResult(
                success=False,
                error=str(e),
                config=config,
                execution_time_seconds=(datetime.now() - start_time).total_seconds(),
            )

    def _create_project(self, backtest_id: str, config: LeanBacktestConfig, symbol_config: SymbolLeanConfig) -> Path:
        """Create temporary LEAN project directory."""
        project_dir = self.config.temp_project_root / backtest_id
        project_dir.mkdir(parents=True, exist_ok=True)

        # Create basic structure
        (project_dir / "main.py").touch()

        return project_dir

    async def _generate_algorithm(
        self,
        project_dir: Path,
        config: LeanBacktestConfig,
        symbol_config: SymbolLeanConfig,
    ) -> Path:
        """Generate LEAN algorithm from strategy template."""
        # Get translator
        translator = get_translator(
            config.strategy_type,
            symbol_config.lean_symbol,
            f"{config.symbol}Data",  # Custom data class name
        )

        # Prepare template parameters
        start_dt = datetime.fromisoformat(config.start_date)
        end_dt = datetime.fromisoformat(config.end_date)

        template_params = {
            **config.strategy_params,
            "start_year": start_dt.year,
            "start_month": start_dt.month,
            "start_day": start_dt.day,
            "end_year": end_dt.year,
            "end_month": end_dt.month,
            "end_day": end_dt.day,
            "cash": config.cash,
            "resolution": config.resolution.capitalize(),
            "lean_symbol": symbol_config.lean_symbol,
        }

        # Generate and write algorithm
        algo_path = project_dir / "main.py"
        translator.write_algorithm_file(template_params, algo_path)

        # Also write custom data class file
        data_class_path = project_dir / f"{config.symbol}Data.py"
        self._write_custom_data_class(data_class_path, config, symbol_config)

        return algo_path

    def _write_custom_data_class(
        self,
        output_path: Path,
        config: LeanBacktestConfig,
        symbol_config: SymbolLeanConfig,
    ) -> None:
        """Write custom data class for the symbol."""
        if config.data_source == "dukascopy":
            class_code = self._generate_dukascopy_data_class(config, symbol_config)
        else:
            class_code = self._generate_nt8_export_data_class(config, symbol_config)

        output_path.write_text(class_code)

    def _generate_dukascopy_data_class(self, config: LeanBacktestConfig, symbol_config: SymbolLeanConfig) -> str:
        data_path = str(symbol_config.get_data_path(self.config.data_root))
        return f'''from AlgorithmImports import *
from datetime import datetime, timedelta

class {config.symbol}Data(PythonData):
    """Dukascopy custom data for {config.symbol} -> {symbol_config.lean_symbol}."""

    def GetSource(self, config, date, isLiveMode):
        return SubscriptionDataSource(
            r"{data_path}",
            SubscriptionTransportMedium.LocalFile,
            FileFormat.Csv
        )

    def Reader(self, config, line, date, isLiveMode):
        if not line.strip():
            return None

        try:
            csv = line.split(',')
            if len(csv) < 7:
                return None

            # Parse Dukascopy format: Date,Time,Open,High,Low,Close,Volume
            dt_str = csv[0] + " " + csv[1]
            time = datetime.strptime(dt_str, "%Y.%m.%d %H:%M:%S.%f")

            bar = TradeBar(
                time=time,
                symbol=config.Symbol,
                open=float(csv[2]),
                high=float(csv[3]),
                low=float(csv[4]),
                close=float(csv[5]),
                volume=float(csv[6]),
                period=timedelta(seconds=1)  # Tick data
            )
            return bar
        except:
            return None
'''

    def _generate_nt8_export_data_class(self, config: LeanBacktestConfig, symbol_config: SymbolLeanConfig) -> str:
        data_path = str(symbol_config.get_data_path(self.config.data_root))
        return f'''from AlgorithmImports import *
from datetime import datetime, timedelta

class {config.symbol}Data(PythonData):
    """NT8 export custom data for {config.symbol} (continuous contract)."""

    def GetSource(self, config, date, isLiveMode):
        return SubscriptionDataSource(
            r"{data_path}",
            SubscriptionTransportMedium.LocalFile,
            FileFormat.Csv
        )

    def Reader(self, config, line, date, isLiveMode):
        if not line.strip():
            return None

        try:
            csv = line.split(',')
            if len(csv) < 7:
                return None

            # Parse NT8 format: Date,Time,Open,High,Low,Close,Volume,OpenInterest
            dt_str = csv[0] + " " + csv[1]
            time = datetime.strptime(dt_str, "%Y.%m.%d %H:%M:%S")

            oi = float(csv[7]) if len(csv) > 7 else 0

            bar = TradeBar(
                time=time,
                symbol=config.Symbol,
                open=float(csv[2]),
                high=float(csv[3]),
                low=float(csv[4]),
                close=float(csv[5]),
                volume=float(csv[6]),
                openInterest=oi,
                period=timedelta(minutes=1)
            )
            return bar
        except:
            return None
'''

    def _write_lean_config(
        self,
        project_dir: Path,
        config: LeanBacktestConfig,
        symbol_config: SymbolLeanConfig,
    ) -> None:
        """Write LEAN config.json."""
        lean_config = {
            "algorithm-language": "Python",
            "algorithm-location": "main.py",
            "data-folder": str(self.config.data_root.resolve()),
            "debugging": False,
            "data-normalization-mode": "Raw",
            "symbol-properties-database-file": "symbol-properties.json",
        }
        (project_dir / "config.json").write_text(json.dumps(lean_config, indent=2))

    async def parameter_sweep(
        self,
        base_config: LeanBacktestConfig,
        param_grid: dict[str, list],
    ) -> list[LeanBacktestResult]:
        """
        Run parameter sweep for Gate 3 (±25% robustness).

        Args:
            base_config: Base backtest config
            param_grid: Dict of param_name -> list of values

        Returns:
            List of results for each parameter combination
        """
        if not self._docker_available or self.cli is None:
            return [LeanBacktestResult(
                success=False,
                error="LEAN engine not available (Docker not found or lean CLI not installed)",
                config=base_config,
            )]

        import itertools

        # Generate all combinations
        param_names = list(param_grid.keys())
        param_values = list(param_grid.values())
        combinations = list(itertools.product(*param_values))

        logger.info(
            "lean_param_sweep_start",
            symbol=base_config.symbol,
            combinations=len(combinations),
            params=param_names,
        )

        # Run with semaphore for parallelism
        semaphore = asyncio.Semaphore(self.config.parallel_jobs)

        async def run_combo(values):
            async with semaphore:
                params = dict(zip(param_names, values))
                combo_config = LeanBacktestConfig(
                    **{**base_config.__dict__, "strategy_params": params}
                )
                return await self.backtest(combo_config)

        tasks = [run_combo(combo) for combo in combinations]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Handle exceptions
        final_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                logger.error("param_sweep_combo_failed", combo=combinations[i], error=str(result))
                final_results.append(LeanBacktestResult(
                    success=False,
                    error=str(result),
                    config=LeanBacktestConfig(**{**base_config.__dict__, "strategy_params": dict(zip(param_names, combinations[i]))}),
                ))
            else:
                final_results.append(result)

        logger.info(
            "lean_param_sweep_complete",
            symbol=base_config.symbol,
            total=len(final_results),
            passed=sum(1 for r in final_results if r.success and r.trade_list and r.trade_list.total_pnl > 0),
        )

        return final_results


# Convenience function for ResearchPipeline integration
async def run_lean_backtest(
    symbol: str,
    strategy_type: str,
    strategy_params: dict,
    start_date: str = "2018-01-01",
    end_date: str = "2024-12-31",
    resolution: str = "tick",
    cash: float = 100_000,
    config: LeanEngineConfig | None = None,
) -> LeanBacktestResult:
    """Simple interface for running a LEAN backtest."""
    engine = LeanEngine(config)
    bt_config = LeanBacktestConfig(
        symbol=symbol,
        strategy_type=strategy_type,
        strategy_params=strategy_params,
        start_date=start_date,
        end_date=end_date,
        resolution=resolution,
        cash=cash,
    )
    return await engine.backtest(bt_config)