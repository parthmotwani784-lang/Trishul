"""Trishul LEAN Bridge — Independent backtesting validator for research pipeline.

This module provides LeanEngine, a third backtesting engine alongside NT8 and MT5,
using QuantConnect's LEAN engine with Trishul's existing tick data (Dukascopy for
CFD proxies, NT8 exports for futures) — zero data cost.
"""

from .lean_engine import LeanEngine, LeanBacktestConfig, LeanBacktestResult, run_lean_backtest
from .config import LeanEngineConfig, SymbolLeanConfig, DEFAULT_SYMBOL_CONFIGS, load_symbol_configs_from_yaml
from .cli_wrapper import LeanCLIWrapper, LeanCLIResult
from .data_adapter import (
    LeanCustomData,
    TimeframeResampler,
    DukascopyCustomData,
    create_dukascopy_adapter,
    NT8ExportCustomData,
    create_nt8_export_adapter,
    DataAdapterRegistry,
    create_registry_from_yaml,
)
from .strategy_translator import (
    StrategyTranslator,
    StrategyTemplate,
    ParameterRegistry,
    ParameterSpec,
    BreakoutTranslator,
    create_breakout_translator,
    TrendTranslator,
    create_trend_translator,
    MeanReversionTranslator,
    create_mean_reversion_translator,
    get_translator,
    list_strategy_types,
)
from .result_parser import (
    LeanBacktestMetrics,
    LeanParseResult,
    parse_lean_trades,
    parse_lean_results,
    parse_lean_backtest_output,
    normalize_symbol,
    metrics_to_dict,
)

__all__ = [
    # Main engine
    "LeanEngine",
    "LeanBacktestConfig",
    "LeanBacktestResult",
    "run_lean_backtest",
    # Config
    "LeanEngineConfig",
    "SymbolLeanConfig",
    "DEFAULT_SYMBOL_CONFIGS",
    "load_symbol_configs_from_yaml",
    # CLI wrapper
    "LeanCLIWrapper",
    "LeanCLIResult",
    # Data adapters
    "LeanCustomData",
    "TimeframeResampler",
    "DukascopyCustomData",
    "create_dukascopy_adapter",
    "NT8ExportCustomData",
    "create_nt8_export_adapter",
    "DataAdapterRegistry",
    "create_registry_from_yaml",
    # Strategy translators
    "StrategyTranslator",
    "StrategyTemplate",
    "ParameterRegistry",
    "ParameterSpec",
    "BreakoutTranslator",
    "create_breakout_translator",
    "TrendTranslator",
    "create_trend_translator",
    "MeanReversionTranslator",
    "create_mean_reversion_translator",
    "get_translator",
    "list_strategy_types",
    # Result parser
    "LeanBacktestMetrics",
    "LeanParseResult",
    "parse_lean_trades",
    "parse_lean_results",
    "parse_lean_backtest_output",
    "normalize_symbol",
    "metrics_to_dict",
]

__version__ = "0.1.0"