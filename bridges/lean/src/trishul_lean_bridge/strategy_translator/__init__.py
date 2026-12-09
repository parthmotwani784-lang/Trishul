"""Strategy translators: Trishul strategy DSL → LEAN algorithm templates."""

from .base import StrategyTranslator, StrategyTemplate, ParameterRegistry, ParameterSpec
from .breakout import BreakoutTranslator, create_breakout_translator
from .trend import TrendTranslator, create_trend_translator
from .mean_reversion import MeanReversionTranslator, create_mean_reversion_translator


STRATEGY_TRANSLATORS = {
    "breakout": create_breakout_translator,
    "trend": create_trend_translator,
    "mean_reversion": create_mean_reversion_translator,
}


def get_translator(strategy_type: str, lean_symbol: str, data_class_name: str) -> StrategyTranslator:
    """Factory to get translator for strategy type."""
    if strategy_type not in STRATEGY_TRANSLATORS:
        raise ValueError(
            f"Unknown strategy type: {strategy_type}. "
            f"Available: {list(STRATEGY_TRANSLATORS.keys())}"
        )
    return STRATEGY_TRANSLATORS[strategy_type](lean_symbol, data_class_name)


def list_strategy_types() -> list[str]:
    return list(STRATEGY_TRANSLATORS.keys())


__all__ = [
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
    "STRATEGY_TRANSLATORS",
]