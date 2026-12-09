"""
Trishul Quant Dash Backtester Package

Three-tier backtest pipeline:
- Stage 0: VectorizedEngine (fast screening, 10k bars/sec)
- Stage 1: EventDrivenEngine (MT5 exact validation, 1k bars/sec)
- Stage 2: PropCompliantEngine (prop firm rules, 500 bars/sec)
"""

# Stage 0: Fast Vectorized Screening
from .vectorized_engine import (
    VectorizedBacktester,
    BacktestConfig,
    SizingConfig,
    CostModel,
    DataSpec,
    load_data,
    get_cost_model,
    calculate_lots,
    calculate_margin,
    Signal,
    VectorizedStrategy,
    MACrossoverStrategy,
    DonchianBreakoutStrategy,
    OpeningRangeBreakoutStrategy,
    MeanReversionStrategy,
    Rsi2MeanReversionStrategy,
    KeltnerChannelStrategy,
    SupertrendStrategy,
    HeikinAshiStrategy,
    MacdDivergenceStrategy,
    AtrSqueezeStrategy,
    BollingerSqueezeStrategy,
    NR7InsideDayStrategy,
    ScalpingStrategy,
    ScalpingBollingerStrategy,
    MultiTimeframeTrendStrategy,
    MultiTimeframeDonchianStrategy,
    run_param_sweep,
    BacktestResult,
)

# Stage 2: Prop-Compliant Engine (NEW)
from .rules_engine import RulesEngine, AccountState, create_rules_engine
from .risk_manager import RiskManager, RiskConfig, create_risk_manager
from .strategy_interface import (
    Signal, SignalType, Strategy,
    VectorizedStrategyAdapter,
    MACrossoverPropStrategy,
    DonchianBreakoutPropStrategy,
    SessionOpeningRangeBreakoutPropStrategy,
    EMACrossoverADXPropStrategy,
    Fib0000V3PropStrategy,
    OTESMCPropStrategy,
    RSIBollingerReversionPropStrategy,
    ATRVolatilityScalpPropStrategy,
    create_strategy,
)
from .prop_compliant_engine import (
    PropCompliantEngine,
    PropCompliantConfig,
    PropBacktestResult,
    run_prop_compliant_backtest,
)

__all__ = [
    # Stage 0
    "VectorizedBacktester",
    "BacktestConfig",
    "SizingConfig",
    "CostModel",
    "DataSpec",
    "load_data",
    "get_cost_model",
    "calculate_lots",
    "calculate_margin",
    "Signal",
    "VectorizedStrategy",
    "MACrossoverStrategy",
    "DonchianBreakoutStrategy",
    "OpeningRangeBreakoutStrategy",
    "MeanReversionStrategy",
    "Rsi2MeanReversionStrategy",
    "KeltnerChannelStrategy",
    "SupertrendStrategy",
    "HeikinAshiStrategy",
    "MacdDivergenceStrategy",
    "AtrSqueezeStrategy",
    "BollingerSqueezeStrategy",
    "NR7InsideDayStrategy",
    "ScalpingStrategy",
    "ScalpingBollingerStrategy",
    "MultiTimeframeTrendStrategy",
    "MultiTimeframeDonchianStrategy",
    "run_param_sweep",
    "BacktestResult",
    # Stage 2
    "RulesEngine",
    "AccountState",
    "create_rules_engine",
    "RiskManager",
    "RiskConfig",
    "create_risk_manager",
    "Signal",
    "SignalType",
    "Strategy",
    "VectorizedStrategyAdapter",
    "MACrossoverPropStrategy",
    "DonchianBreakoutPropStrategy",
    "SessionOpeningRangeBreakoutPropStrategy",
    "EMACrossoverADXPropStrategy",
    "Fib0000V3PropStrategy",
    "OTESMCPropStrategy",
    "RSIBollingerReversionPropStrategy",
    "ATRVolatilityScalpPropStrategy",
    "create_strategy",
    "PropCompliantEngine",
    "PropCompliantConfig",
    "PropBacktestResult",
    "run_prop_compliant_backtest",
]

__version__ = "2.0.0"