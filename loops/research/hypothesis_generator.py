"""
Hypothesis Generator — Generates strategy hypotheses from vault patterns,
verified edges, and regime definitions.

Reads from vault/obsidian/01_Hypotheses/, 03_Patterns/verified_edges.md, and
04_Regimes/regime_detection.md to generate Hypothesis objects for the research
pipeline (Loop 3).

Integrates with existing pipeline.py ResearchPipeline interface.
"""

import json
import logging
import random
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

# Import Hypothesis from gate_validator module (shared structure)
import sys
sys.path.insert(0, str(Path(__file__).parent))
from gate_validator import Hypothesis as GateHypothesis

logger = logging.getLogger(__name__)


@dataclass
class PatternInfo:
    """Metadata for a verified pattern."""
    name: str
    logic: str
    best_config: str
    instruments: list[str]
    timeframes: list[str]
    stats: str
    kill_conditions: str


@dataclass
class RegimeInfo:
    """Metadata for a market regime."""
    name: str
    characteristics: str
    detection: str
    favorable_strategies: list[str]
    unfavorable_strategies: list[str]


class HypothesisGenerator:
    """
    Generates strategy hypotheses from:
    1. Verified patterns in vault/obsidian/03_Patterns/verified_edges.md
    2. Regime definitions in vault/obsidian/04_Regimes/regime_detection.md
    3. Existing strategy library (propfirm300)
    4. Random parameter combinations for exploration
    """

    def __init__(self, vault_path: str = "vault/obsidian"):
        self.vault_path = Path(vault_path)
        self.patterns = self._load_patterns()
        self.regimes = self._load_regimes()
        self.gate_validator = None  # Set by orchestrator if needed

    def _load_patterns(self) -> List[PatternInfo]:
        """Load verified patterns from vault."""
        patterns = []
        pattern_file = self.vault_path / "03_Patterns" / "verified_edges.md"
        if pattern_file.exists():
            content = pattern_file.read_text()
            # Parse markdown for pattern sections
            current_pattern = None
            current_field = None
            for line in content.split('\n'):
                stripped = line.strip()

                # Start of a new pattern section (### or ## under a main ##)
                if stripped.startswith('### '):
                    pattern_name = stripped.replace('###', '').strip()
                    if current_pattern:
                        patterns.append(current_pattern)
                    current_pattern = PatternInfo(
                        name=pattern_name,
                        logic="",
                        best_config="",
                        instruments=[],
                        timeframes=[],
                        stats="",
                        kill_conditions=""
                    )
                    current_field = None
                elif stripped.startswith('## ') and current_pattern is not None:
                    # This is a sub-section within patterns, skip the main ## headers
                    pass
                elif current_pattern is not None:
                    # Parse key-value pairs within pattern
                    # Handle bullet format: - **Key:** value
                    if stripped.startswith('- **'):
                        # Extract key and value from "- **Key:** value"
                        try:
                            # Remove leading "- **" and split on ":**"
                            content_part = stripped[4:]  # Remove "- **"
                            if ':**' in content_part:
                                key, value = content_part.split(':**', 1)
                                key = key.strip()
                                value = value.strip()
                                field_map = {
                                    'Logic': 'logic',
                                    'Best Config': 'best_config',
                                    'Instruments': 'instruments',
                                    'Timeframes': 'timeframes',
                                    'Stats': 'stats',
                                    'Kill Conditions': 'kill_conditions',
                                }
                                if key in field_map:
                                    attr = field_map[key]
                                    if attr in ['instruments', 'timeframes']:
                                        # Parse comma-separated list
                                        val = [v.strip() for v in value.split(',')]
                                        setattr(current_pattern, attr, val)
                                    else:
                                        setattr(current_pattern, attr, value)
                                    current_field = attr
                        except (ValueError, IndexError):
                            pass
                    # Handle continuation lines (indented content)
                    elif current_field and stripped and not stripped.startswith('-') and not stripped.startswith('#'):
                        # Append to current field
                        current_val = getattr(current_pattern, current_field)
                        if isinstance(current_val, list):
                            # Split comma-separated
                            current_val.extend([v.strip() for v in stripped.split(',') if v.strip()])
                        elif isinstance(current_val, str):
                            setattr(current_pattern, current_field, current_val + ' ' + stripped)
                    elif ':' in stripped and not stripped.startswith('---') and not stripped.startswith('-'):
                        # Key: value format (no bullet)
                        try:
                            key, value = stripped.split(':', 1)
                            key = key.strip().rstrip('*')
                            value = value.strip()
                            if key.lower() in ['logic', 'best config', 'instruments',
                                               'timeframes', 'stats', 'kill conditions']:
                                field_map = {
                                    'logic': 'logic',
                                    'best config': 'best_config',
                                    'instruments': 'instruments',
                                    'timeframes': 'timeframes',
                                    'stats': 'stats',
                                    'kill conditions': 'kill_conditions',
                                }
                                attr = field_map.get(key.lower())
                                if attr:
                                    if attr in ['instruments', 'timeframes']:
                                        val = [v.strip() for v in value.split(',')]
                                        setattr(current_pattern, attr, val)
                                    else:
                                        setattr(current_pattern, attr, value)
                        except ValueError:
                            pass

            # Don't forget the last pattern
            if current_pattern:
                patterns.append(current_pattern)

        logger.info(f"Loaded {len(patterns)} verified patterns from vault")
        return patterns

    def _load_regimes(self) -> Dict[str, RegimeInfo]:
        """Load regime definitions from vault."""
        regimes = {}
        regime_file = self.vault_path / "04_Regimes" / "regime_detection.md"
        if regime_file.exists():
            content = regime_file.read_text()
            current_regime = None
            for line in content.split('\n'):
                stripped = line.strip()
                if stripped.startswith('### '):
                    # Start of a new regime section
                    regime_name = stripped.replace('###', '').strip()
                    current_regime = {'name': regime_name, 'characteristics': '',
                                     'detection': '', 'favorable': [],
                                     'unfavorable': []}
                    regimes[regime_name] = current_regime
                elif current_regime and stripped.startswith('- '):
                    # Parse regime sub-items
                    item = stripped[2:].strip()
                    if ':' in item:
                        key, value = item.split(':', 1)
                        key = key.strip().lower()
                        value = value.strip()
                        if key == 'characteristics':
                            current_regime['characteristics'] = value
                        elif key == 'detection':
                            current_regime['detection'] = value
                        elif key == 'favorable':
                            # Could be comma-separated
                            current_regime['favorable'] = [v.strip() for v in value.split(',')]
                        elif key == 'unfavorable':
                            current_regime['unfavorable'] = [v.strip() for v in value.split(',')]

        logger.info(f"Loaded {len(regimes)} regime definitions from vault")
        return regimes

    def generate_from_pattern(self, pattern_name: str, symbol: str,
                              asset_class: str, timeframe: str,
                              **kwargs) -> Optional[GateHypothesis]:
        """Generate a hypothesis from a verified pattern name."""
        pattern = self._find_pattern(pattern_name)
        if not pattern:
            logger.warning(f"Pattern not found: {pattern_name}")
            return None

        # Build hypothesis from pattern defaults + overrides
        entry_logic = pattern.logic or self._default_entry(pattern)
        exit_logic = self._default_exit(pattern)
        stop_logic = self._default_stop(pattern)
        sizing_logic = self._default_sizing(pattern)

        # Override with kwargs if provided
        if 'entry_logic' in kwargs:
            entry_logic = kwargs['entry_logic']
        if 'exit_logic' in kwargs:
            exit_logic = kwargs['exit_logic']
        if 'stop_logic' in kwargs:
            stop_logic = kwargs['stop_logic']
        if 'sizing_logic' in kwargs:
            sizing_logic = kwargs['sizing_logic']

        hypothesis_name = f"{pattern.name}_{symbol}_{timeframe}"

        hypothesis = GateHypothesis(
            name=hypothesis_name,
            asset_class=asset_class,
            symbols=[symbol] if isinstance(symbol, str) else symbol,
            timeframe=timeframe,
            entry_rule=entry_logic,
            exit_rule=exit_logic,
            stop_rule=stop_logic,
            sizing_logic=sizing_logic,
            params=self._build_default_params(pattern, symbol, asset_class, timeframe),
            regime_filter=kwargs.get('regime_filter'),
            kill_conditions=self._build_kill_conditions(pattern),
            target_firm=kwargs.get('target_firm', 'Apex_100K_2Step'),
            strategy_type=self._infer_strategy_type(pattern),
        )

        logger.info(f"Generated hypothesis from pattern: {hypothesis_name}")
        return hypothesis

    def _find_pattern(self, pattern_name: str) -> Optional[PatternInfo]:
        """Find a pattern by name (case-insensitive)."""
        pattern_name_lower = pattern_name.lower()
        for pattern in self.patterns:
            if pattern.name.lower() == pattern_name_lower:
                return pattern
        # Try partial match
        for pattern in self.patterns:
            if pattern_name_lower in pattern.name.lower():
                return pattern
        return None

    def _default_entry(self, pattern: PatternInfo) -> str:
        """Default entry logic for a pattern."""
        logic = pattern.logic.lower()
        if 'donchian' in logic or 'channel' in logic:
            return "Price breaks N-period high/low → enter in breakout direction"
        elif 'keltner' in logic:
            return "Price breaks EMA ± 2×ATR bands"
        elif 'opening range' in logic or 'orb' in logic:
            return "First 15-30 min range break → direction trade"
        elif 'ema' in logic and 'cross' in logic:
            return "EMA9 crosses EMA21 → trend direction"
        elif 'supertrend' in logic:
            return "Supertrend(10,3) flip → trend direction"
        elif 'vwap' in logic:
            return "Price deviates >2σ from VWAP → fade to VWAP"
        elif 'rsi' in logic:
            return "RSI(2) < 10 / > 90 → counter-trend scalp"
        elif 'bollinger' in logic and 'squeeze' in logic:
            return "BB width < 0.05% → breakout imminent"
        else:
            return "Price breaks 20-period Donchian high/low"

    def _default_exit(self, pattern: PatternInfo) -> str:
        """Default exit logic for a pattern."""
        logic = pattern.logic.lower()
        if '2r' in logic or '2 × risk' in logic:
            return "2R target (2× risk) or trailing stop"
        elif 'trailing' in logic:
            return "Trailing stop at 10-period Donchian opposite direction"
        elif 'target' in logic:
            return "Fixed target based on ATR multiples"
        elif 'mean reversion' in logic:
            return "Fade to VWAP / mean reversion"
        else:
            return "2R target or trailing stop at 10-period Donchian"

    def _default_stop(self, pattern: PatternInfo) -> str:
        """Default stop logic for a pattern."""
        logic = pattern.logic.lower()
        if 'atr' in logic:
            return "1.5× ATR(14) from entry"
        elif 'pip' in logic:
            return "Fixed pip stop (8-12 pips)"
        else:
            return "1.5× ATR(14) from entry"

    def _default_sizing(self, pattern: PatternInfo) -> str:
        """Default sizing logic for a pattern."""
        return "0.5% risk per trade, max 2 concurrent positions"

    def _build_default_params(self, pattern: PatternInfo, symbol: str,
                              asset_class: str, timeframe: str) -> dict:
        """Build default parameters for a hypothesis."""
        # Determine typical parameters based on pattern and asset class
        params = {}

        # Pattern-specific defaults
        logic = pattern.logic.lower() if pattern.logic else ""

        if 'donchian' in logic or 'channel' in logic:
            entry_period = 20
            exit_period = 10
            atr_mult = 1.5
            params = {
                'EntryPeriod': entry_period,
                'ExitPeriod': exit_period,
                'AtrMultiplier': atr_mult,
                'RiskPerTradePct': 0.5,
            }
        elif 'ema' in logic and 'cross' in logic:
            params = {
                'FastPeriod': 10,
                'SlowPeriod': 30,
                'AtrMultiplier': 2.0,
                'RiskPerTradePct': 0.5,
            }
        elif 'keltner' in logic:
            params = {
                'KCPeriod': 20,
                'KCMultiplier': 2.0,
                'RiskPerTradePct': 0.5,
            }
        elif 'opening range' in logic or 'orb' in logic:
            params = {
                'OrMinutes': 30,
                'AtrMultiplier': 1.5,
                'RiskPerTradePct': 0.5,
            }
        elif 'supertrend' in logic:
            params = {
                'StPeriod': 10,
                'StMultiplier': 3.0,
                'RiskPerTradePct': 0.5,
            }
        elif 'vwap' in logic:
            params = {
                'Period': 20,
                'RiskPerTradePct': 0.3,
            }
        elif 'rsi' in logic:
            params = {
                'RSIPeriod': 2,
                'RiskPerTradePct': 0.25,
            }
        elif 'bollinger' in logic and 'squeeze' in logic:
            params = {
                'BBPeriod': 20,
                'BBDviation': 2.0,
                'RiskPerTradePct': 0.3,
            }
        else:
            # Generic defaults
            params = {
                'EntryPeriod': 20,
                'ExitPeriod': 10,
                'AtrMultiplier': 1.5,
                'RiskPerTradePct': 0.5,
            }

        # Override with symbol/timeframe if relevant
        if asset_class == 'futures' and symbol in ['NQ', 'ES', 'YM']:
            params['RiskPerTradePct'] = 0.5  # Higher risk for futures

        return params

    def _build_kill_conditions(self, pattern: PatternInfo) -> dict:
        """Build kill conditions for a hypothesis based on pattern stats."""
        logic = pattern.logic.lower() if pattern.logic else ""

        # Base kill conditions applicable to all strategies
        kills = {
            "max_drawdown_multiple": "2.0",  # 2x backtest max DD
            "win_rate_drop_pct": "15",       # 15% below backtest WR
            "profit_factor_threshold": "1.0 for 60 trades",  # PF < 1.0 for 60 trades
        }

        # Add regime-specific kill conditions
        if 'trend' in logic or 'breakout' in logic:
            kills["regime_change_detection"] = "ADX drops below 20 for 10 consecutive days"

        if 'mean reversion' in logic or 'vwap' in logic or 'rsi' in logic:
            kills["regime_change_detection"] = kills.get("regime_change_detection", "ADX > 35 indicates strong trend")
            # Mean reversion strategies should not run in trend regime

        return kills

    def _infer_strategy_type(self, pattern: PatternInfo) -> str:
        """Infer the strategy type from the pattern for prop-compliant backtesting."""
        logic = pattern.logic.lower() if pattern.logic else ""

        if 'donchian' in logic or 'channel' in logic:
            return "donchian"
        elif 'ema' in logic and 'cross' in logic:
            return "ma_crossover"
        elif 'keltner' in logic:
            return "ma_crossover"
        elif 'supertrend' in logic:
            return "ma_crossover"
        elif 'vwap' in logic:
            return "vectorized_adapter"
        elif 'bollinger' in logic:
            return "vectorized_adapter"
        elif 'rsi' in logic:
            return "vectorized_adapter"
        else:
            return "ma_crossover"  # Default

    def generate_from_library(self, symbols: List[str], asset_class: str,
                              timeframe: str, family: str = "trend") -> List[GateHypothesis]:
        """Generate hypotheses from the strategy family templates."""
        hypotheses = []

        # Strategy family templates
        strategy_families = {
            'trend': [
                ('donchian_breakout', {'entry_period': 20, 'exit_period': 10, 'atr_mult': 1.5}),
                ('ema_crossover', {'fast': 10, 'slow': 30, 'atr_mult': 2.0}),
                ('supertrend', {'period': 10, 'mult': 3.0}),
                ('keltner_channel', {'period': 20, 'mult': 2.0}),
                ('heikin_ashi', {'period': 20}),
                ('adx_trend', {'period': 14, 'threshold': 25}),
            ],
            'breakout': [
                ('opening_range_breakout', {'or_minutes': 30, 'atr_mult': 1.5}),
                ('atr_squeeze', {'squeeze_mult': 0.5, 'breakout_period': 20}),
                ('bb_squeeze', {'squeeze_pct': 0.1}),
            ],
            'mean_reversion': [
                ('bollinger_mean_reversion', {'period': 20, 'dev': 2.0, 'rsi_ob': 70, 'rsi_os': 30}),
                ('rsi2_mean_reversion', {'rsi_period': 2, 'rsi_ob': 95, 'rsi_os': 5}),
                ('vwap_reversion', {'period': 20}),
                ('keltner_reversion', {'period': 20, 'mult': 1.5}),
            ],
            'scalping': [
                ('ema_rsi_scalp', {'ema_fast': 9, 'ema_medium': 21, 'ema_slow': 50, 'rsi_period': 7, 'sl_pips': 8, 'tp_pips': 12}),
                ('bb_scalp', {'bb_period': 20, 'bb_dev': 2.0, 'rsi_period': 7, 'rsi_ob': 80, 'rsi_os': 20, 'sl_pips': 10, 'tp_pips': 8}),
            ],
        }

        # Generate hypotheses for each symbol
        for symbol in symbols:
            if family in strategy_families:
                for strat_name, params in strategy_families[family]:
                    hyp_name = f"{strat_name}_{symbol}_{timeframe}"

                    if 'donchian' in strat_name:
                        hyp = GateHypothesis(
                            name=hyp_name,
                            asset_class=asset_class,
                            symbols=[symbol],
                            timeframe=timeframe,
                            entry_rule=f"Price breaks {params.get('entry_period', 20)}-period Donchian high/low",
                            exit_rule=f"{params.get('exit_period', 10)}-period Donchian trailing stop or 2R target",
                            stop_rule=f"{params.get('atr_mult', 1.5)}× ATR(14) from entry",
                            sizing_logic="0.5% risk per trade, max 2 positions",
                            params={
                                'EntryPeriod': params.get('entry_period', 20),
                                'ExitPeriod': params.get('exit_period', 10),
                                'AtrMultiplier': params.get('atr_mult', 1.5),
                                'RiskPerTradePct': 0.5,
                            },
                            regime_filter="ADX > 25",
                            kill_conditions={
                                "max_drawdown_multiple": "2.0",
                                "win_rate_drop_pct": "15",
                                "profit_factor_threshold": "1.0 for 60 trades",
                                "regime_change_detection": "ADX drops below 20",
                            },
                            target_firm="Apex_100K_2Step",
                            strategy_type="donchian",
                        )
                        hypotheses.append(hyp)

                    elif 'ema_cross' in strat_name or 'ema' in strat_name:
                        params = params if 'params' in dir() else {}
                        hyp = GateHypothesis(
                            name=hyp_name,
                            asset_class=asset_class,
                            symbols=[symbol],
                            timeframe=timeframe,
                            entry_rule=f"EMA{params.get('fast', 10)} crosses EMA{params.get('slow', 30)}",
                            exit_rule="2R target or trailing stop",
                            stop_rule=f"{params.get('atr_mult', 2.0)}× ATR(14) from entry",
                            sizing_logic="0.5% risk per trade, max 2 positions",
                            params={
                                'FastPeriod': params.get('fast', 10),
                                'SlowPeriod': params.get('slow', 30),
                                'AtrMultiplier': params.get('atr_mult', 2.0),
                                'RiskPerTradePct': 0.5,
                            },
                            regime_filter="ADX > 20",
                            kill_conditions={
                                "max_drawdown_multiple": "2.0",
                                "win_rate_drop_pct": "15",
                                "profit_factor_threshold": "1.0 for 60 trades",
                            },
                            target_firm="Apex_100K_2Step",
                            strategy_type="ma_crossover",
                        )
                        hypotheses.append(hyp)

                    elif 'supertrend' in strat_name:
                        params = params if 'params' in dir() else {}
                        hyp = GateHypothesis(
                            name=hyp_name,
                            asset_class=asset_class,
                            symbols=[symbol],
                            timeframe=timeframe,
                            entry_rule="Supertrend(10,3) flip → trend direction",
                            exit_rule="2R target or trailing stop at Supertrend line",
                            stop_rule="1.5× ATR(14) from entry",
                            sizing_logic="0.5% risk per trade, max 2 positions",
                            params={
                                'StPeriod': params.get('period', 10),
                                'StMultiplier': params.get('mult', 3.0),
                                'RiskPerTradePct': 0.5,
                            },
                            regime_filter="ADX > 25",
                            kill_conditions={
                                "max_drawdown_multiple": "2.0",
                                "win_rate_drop_pct": "15",
                                "profit_factor_threshold": "1.0 for 60 trades",
                                "regime_change_detection": "regime shift to chop",
                            },
                            target_firm="Apex_100K_2Step",
                            strategy_type="ma_crossover",
                        )
                        hypotheses.append(hyp)

                    elif 'keltner' in strat_name:
                        params = params if 'params' in dir() else {}
                        hyp = GateHypothesis(
                            name=hyp_name,
                            asset_class=asset_class,
                            symbols=[symbol],
                            timeframe=timeframe,
                            entry_rule=f"Price breaks EMA ± {params.get('mult', 2.0)}×ATR bands",
                            exit_rule="2R target or trailing stop",
                            stop_rule=f"{params.get('mult', 2.0)}× ATR(14) from entry",
                            sizing_logic="0.5% risk per trade, max 2 positions",
                            params={
                                'KCPeriod': params.get('period', 20),
                                'KCMultiplier': params.get('mult', 2.0),
                                'RiskPerTradePct': 0.5,
                            },
                            regime_filter="ADX > 25",
                            kill_conditions={
                                "max_drawdown_multiple": "2.0",
                                "win_rate_drop_pct": "15",
                                "profit_factor_threshold": "1.0 for 60 trades",
                            },
                            target_firm="Apex_100K_2Step",
                            strategy_type="ma_crossover",
                        )
                        hypotheses.append(hyp)

                    elif 'opening_range' in strat_name or 'orb' in strat_name:
                        params = params if 'params' in dir() else {}
                        hyp = GateHypothesis(
                            name=hyp_name,
                            asset_class=asset_class,
                            symbols=[symbol],
                            timeframe=timeframe,
                            entry_rule=f"First {params.get('or_minutes', 30)} min range break → direction trade",
                            exit_rule="2R target or trailing stop",
                            stop_rule=f"{params.get('atr_mult', 1.5)}× ATR(14) from entry",
                            sizing_logic="0.5% risk per trade, max 2 positions",
                            params={
                                'OrMinutes': params.get('or_minutes', 30),
                                'AtrMultiplier': params.get('atr_mult', 1.5),
                                'RiskPerTradePct': 0.5,
                            },
                            regime_filter="Volatile or trend regime",
                            kill_conditions={
                                "max_drawdown_multiple": "2.0",
                                "win_rate_drop_pct": "15",
                                "profit_factor_threshold": "1.0 for 60 trades",
                            },
                            target_firm="Apex_100K_2Step",
                            strategy_type="ma_crossover",
                        )
                        hypotheses.append(hyp)

                    elif 'bollinger' in strat_name and 'mean_rev' in strat_name:
                        params = params if 'params' in dir() else {}
                        hyp = GateHypothesis(
                            name=hyp_name,
                            asset_class=asset_class,
                            symbols=[symbol],
                            timeframe=timeframe,
                            entry_rule=f"Price deviates >2σ from VWAP / BB, fade to mean",
                            exit_rule="Target at mean / 2R",
                            stop_rule="1.5× ATR(14) from entry",
                            sizing_logic="0.3% risk per trade",
                            params={
                                'BBPeriod': params.get('period', 20),
                                'BBDeviation': params.get('dev', 2.0),
                                'RSIOb': params.get('rsi_ob', 70),
                                'RSIOS': params.get('rsi_os', 30),
                                'RiskPerTradePct': 0.3,
                            },
                            regime_filter="ADX < 20 (chop regime)",
                            kill_conditions={
                                "max_drawdown_multiple": "2.0",
                                "win_rate_drop_pct": "15",
                                "profit_factor_threshold": "1.0 for 60 trades",
                                "regime_change_detection": "ADX > 30 indicates trend",
                            },
                            target_firm="Apex_100K_2Step",
                            strategy_type="vectorized_adapter",
                        )
                        hypotheses.append(hyp)

                    elif 'rsi2' in strat_name:
                        hyp = GateHypothesis(
                            name=hyp_name,
                            asset_class=asset_class,
                            symbols=[symbol],
                            timeframe=timeframe,
                            entry_rule="RSI(2) < 10 / > 90 → counter-trend scalp",
                            exit_rule="Target at extreme / 2R",
                            stop_rule="1.5× ATR(14) from entry",
                            sizing_logic="0.25% risk per trade",
                            params={
                                'RSIPeriod': params.get('rsi_period', 2),
                                'RiskPerTradePct': 0.25,
                            },
                            regime_filter="ADX < 20 (chop regime)",
                            kill_conditions={
                                "max_drawdown_multiple": "2.0",
                                "win_rate_drop_pct": "15",
                                "profit_factor_threshold": "1.0 for 60 trades",
                                "regime_change_detection": "ADX > 35 indicates strong trend",
                            },
                            target_firm="Apex_100K_2Step",
                            strategy_type="vectorized_adapter",
                        )
                        hypotheses.append(hyp)

                    elif 'vwap' in strat_name:
                        params = params if 'params' in dir() else {}
                        hyp = GateHypothesis(
                            name=hyp_name,
                            asset_class=asset_class,
                            symbols=[symbol],
                            timeframe=timeframe,
                            entry_rule=f"Price deviates >2σ from VWAP (session VWAP)",
                            exit_rule="Fade to VWAP / target at mean",
                            stop_rule="1.5× ATR(14) from entry",
                            sizing_logic="0.3% risk per trade",
                            params={
                                'VWAPPeriod': params.get('period', 20),
                                'RiskPerTradePct': 0.3,
                            },
                            regime_filter="ADX < 20 (chop regime)",
                            kill_conditions={
                                "max_drawdown_multiple": "2.0",
                                "win_rate_drop_pct": "15",
                                "profit_factor_threshold": "1.0 for 60 trades",
                                "regime_change_detection": "ADX > 30 indicates trend",
                            },
                            target_firm="Apex_100K_2Step",
                            strategy_type="vectorized_adapter",
                        )
                        hypotheses.append(hyp)

                    elif 'bb_squeeze' in strat_name:
                        params = params if 'params' in dir() else {}
                        hyp = GateHypothesis(
                            name=hyp_name,
                            asset_class=asset_class,
                            symbols=[symbol],
                            timeframe=timeframe,
                            entry_rule=f"BB width < {params.get('squeeze_pct', 0.1)}% price → breakout imminent",
                            exit_rule="2R target at breakout direction",
                            stop_rule="1× ATR(14) from entry",
                            sizing_logic="0.5% risk per trade",
                            params={
                                'BBPeriod': params.get('BBPeriod', 20),
                                'BBDeviation': params.get('BBDeviation', 2.0),
                                'RiskPerTradePct': 0.5,
                            },
                            regime_filter="Volatile regime (BB expanding)",
                            kill_conditions={
                                "max_drawdown_multiple": "2.0",
                                "win_rate_drop_pct": "15",
                                "profit_factor_threshold": "1.0 for 60 trades",
                            },
                            target_firm="Apex_100K_2Step",
                            strategy_type="vectorized_adapter",
                        )
                        hypotheses.append(hyp)

                    elif 'ema_rsi' in strat_name or 'scalp' in strat_name:
                        params = params if 'params' in dir() else {}
                        hyp = GateHypothesis(
                            name=hyp_name,
                            asset_class=asset_class,
                            symbols=[symbol],
                            timeframe=timeframe,
                            entry_rule=f"EMA{params.get('ema_fast', 9)}/{params.get('ema_medium', 21)} crossover + RSI{params.get('rsi_period', 7)} filter",
                            exit_rule=f"TP: {params.get('tp_pips', 12)} pips, SL: {params.get('sl_pips', 8)} pips",
                            stop_rule=f"SL: {params.get('sl_pips', 8)} pips, TP: {params.get('tp_pips', 12)} pips",
                            sizing_logic=f"{params.get('risk_pct', 0.5)}% risk per trade",
                            params={
                                'EMAFast': params.get('ema_fast', 9),
                                'EMAMedium': params.get('ema_medium', 21),
                                'RSIPeriod': params.get('rsi_period', 7),
                                'RiskPerTradePct': params.get('risk_pct', 0.5),
                            },
                            regime_filter="ADX < 20 (chop regime) for mean reversion",
                            kill_conditions={
                                "max_drawdown_multiple": "2.0",
                                "win_rate_drop_pct": "15",
                                "profit_factor_threshold": "1.0 for 60 trades",
                            },
                            target_firm="Apex_100K_2Step",
                            strategy_type="vectorized_adapter",
                        )
                        hypotheses.append(hyp)

        return hypotheses

    def generate_exploratory(self, symbols: List[str], asset_class: str,
                             timeframe: str, count: int = 50) -> List[GateHypothesis]:
        """Generate exploratory hypotheses with random parameter variations."""
        import itertools

        hypotheses = []

        base_templates = [
            ('donchian_breakout', {'entry_period': [10, 15, 20, 30, 40], 'exit_period': [5, 10, 15, 20], 'atr_mult': [1.0, 1.5, 2.0, 2.5, 3.0]}),
            ('ema_crossover', {'fast': [5, 8, 10, 12, 15, 20], 'slow': [20, 30, 40, 50, 60], 'atr_mult': [1.5, 2.0, 2.5, 3.0]}),
            ('opening_range_breakout', {'or_minutes': [15, 30, 45, 60], 'atr_mult': [1.0, 1.5, 2.0]}),
        ]

        for _ in range(count):
            template_name, param_ranges = random.choice(base_templates)
            symbol = random.choice(symbols)

            if template_name == 'donchian_breakout':
                hyp = GateHypothesis(
                    name=f"explore_donchian_{symbol}_{timeframe}_{random.randint(1000,9999)}",
                    asset_class=asset_class,
                    symbols=[symbol],
                    timeframe=timeframe,
                    entry_rule=f"Price breaks {random.choice(param_ranges['entry_period'])}-period Donchian high/low",
                    exit_rule=f"{random.choice(param_ranges['exit_period'])}-period Donchian trailing stop or 2R target",
                    stop_rule=f"{random.choice(param_ranges['atr_mult'])}× ATR(14) from entry",
                    sizing_logic="0.5% risk per trade, max 2 positions",
                    params={
                        'EntryPeriod': random.choice(param_ranges['entry_period']),
                        'ExitPeriod': random.choice(param_ranges['exit_period']),
                        'AtrMultiplier': random.choice(param_ranges['atr_mult']),
                        'RiskPerTradePct': 0.5,
                    },
                    regime_filter="ADX > 25",
                    kill_conditions={
                        "max_drawdown_multiple": "2.0",
                        "win_rate_drop_pct": "15",
                        "profit_factor_threshold": "1.0 for 60 trades",
                        "regime_change_detection": "ADX drops below 20",
                    },
                    target_firm="Apex_100K_2Step",
                    strategy_type="donchian",
                )
                hypotheses.append(hyp)

            elif template_name == 'ema_crossover':
                fast = random.choice(param_ranges['fast'])
                slow = random.choice([s for s in param_ranges['slow'] if s > fast])
                hyp = GateHypothesis(
                    name=f"explore_ema_{symbol}_{timeframe}_{random.randint(1000,9999)}",
                    asset_class=asset_class,
                    symbols=[symbol],
                    timeframe=timeframe,
                    entry_rule=f"EMA{fast} crosses EMA{slow}",
                    exit_rule="2R target or trailing stop",
                    stop_rule=f"{random.choice(param_ranges['atr_mult'])}× ATR(14) from entry",
                    sizing_logic="0.5% risk per trade, max 2 positions",
                    params={
                        'FastPeriod': fast,
                        'SlowPeriod': slow,
                        'AtrMultiplier': random.choice(param_ranges['atr_mult']),
                        'RiskPerTradePct': 0.5,
                    },
                    regime_filter="ADX > 20",
                    kill_conditions={
                        "max_drawdown_multiple": "2.0",
                        "win_rate_drop_pct": "15",
                        "profit_factor_threshold": "1.0 for 60 trades",
                    },
                    target_firm="Apex_100K_2Step",
                    strategy_type="ma_crossover",
                )
                hypotheses.append(hyp)

            elif template_name == 'opening_range_breakout':
                hyp = GateHypothesis(
                    name=f"explore_orb_{symbol}_{timeframe}_{random.randint(1000,9999)}",
                    asset_class=asset_class,
                    symbols=[symbol],
                    timeframe=timeframe,
                    entry_rule=f"First {random.choice(param_ranges['or_minutes'])} min range break → direction trade",
                    exit_rule="2R target or trailing stop",
                    stop_rule=f"{random.choice(param_ranges['atr_mult'])}× ATR(14) from entry",
                    sizing_logic="0.5% risk per trade, max 2 positions",
                    params={
                        'OrMinutes': random.choice(param_ranges['or_minutes']),
                        'AtrMultiplier': random.choice(param_ranges['atr_mult']),
                        'RiskPerTradePct': 0.5,
                    },
                    regime_filter="Volatile or trend regime",
                    kill_conditions={
                        "max_drawdown_multiple": "2.0",
                        "win_rate_drop_pct": "15",
                        "profit_factor_threshold": "1.0 for 60 trades",
                    },
                    target_firm="Apex_100K_2Step",
                    strategy_type="ma_crossover",
                )
                hypotheses.append(hyp)

        return hypotheses

    def generate_from_regime(self, regime_name: str, symbol: str,
                             asset_class: str, timeframe: str) -> Optional[GateHypothesis]:
        """Generate a hypothesis optimized for a specific market regime."""
        regime = self.regimes.get(regime_name)
        if not regime:
            logger.warning(f"Regime not found: {regime_name}")
            return None

        # Get favorable strategies for this regime
        favorable = regime.get('favorable', [])
        unfavorable = regime.get('unfavorable', [])

        # Build hypothesis based on regime-favorable strategies
        if 'rsi2' in favorable or 'rsi' in favorable:
            # RSI(2) mean reversion in chop
            hyp = GateHypothesis(
                name=f"regime_{regime_name}_{symbol}_{timeframe}",
                asset_class=asset_class,
                symbols=[symbol],
                timeframe=timeframe,
                entry_rule="RSI(2) < 10 / > 90 → counter-trend scalp",
                exit_rule="Target at extreme / 2R",
                stop_rule="1.5× ATR(14) from entry",
                sizing_logic="0.25% risk per trade",
                params={
                    'RSIPeriod': 2,
                    'RiskPerTradePct': 0.25,
                },
                regime_filter=f"ADX < 20 ({regime_name} regime)",
                kill_conditions={
                    "max_drawdown_multiple": "2.0",
                    "win_rate_drop_pct": "15",
                    "profit_factor_threshold": "1.0 for 60 trades",
                    "regime_change_detection": "ADX > 35 indicates strong trend",
                },
                target_firm="Apex_100K_2Step",
                strategy_type="vectorized_adapter",
            )
        elif 'donchian' in favorable or 'breakout' in favorable:
            # Donchian breakout in trend
            hyp = GateHypothesis(
                name=f"regime_{regime_name}_{symbol}_{timeframe}",
                asset_class=asset_class,
                symbols=[symbol],
                timeframe=timeframe,
                entry_rule="Price breaks 20-period Donchian high/low → trend follow",
                exit_rule="2R target or 10-period Donchian trailing stop",
                stop_rule="1.5× ATR(14) from entry",
                sizing_logic="0.5% risk per trade, max 2 positions",
                params={
                    'EntryPeriod': 20,
                    'ExitPeriod': 10,
                    'AtrMultiplier': 1.5,
                    'RiskPerTradePct': 0.5,
                },
                regime_filter=f"ADX > 25 ({regime_name} regime)",
                kill_conditions={
                    "max_drawdown_multiple": "2.0",
                    "win_rate_drop_pct": "15",
                    "profit_factor_threshold": "1.0 for 60 trades",
                    "regime_change_detection": "ADX drops below 20",
                },
                target_firm="Apex_100K_2Step",
                strategy_type="donchian",
            )
        elif 'supertrend' in favorable or 'trend' in favorable:
            # Trend follow strategies
            hyp = GateHypothesis(
                name=f"regime_{regime_name}_{symbol}_{timeframe}",
                asset_class=asset_class,
                symbols=[symbol],
                timeframe=timeframe,
                entry_rule="Supertrend(10,3) flip → trend direction",
                exit_rule="2R target or trailing stop at Supertrend line",
                stop_rule="1.5× ATR(14) from entry",
                sizing_logic="0.5% risk per trade, max 2 positions",
                params={
                    'StPeriod': 10,
                    'StMultiplier': 3.0,
                    'RiskPerTradePct': 0.5,
                },
                regime_filter=f"ADX > 25 ({regime_name} regime)",
                kill_conditions={
                    "max_drawdown_multiple": "2.0",
                    "win_rate_drop_pct": "15",
                    "profit_factor_threshold": "1.0 for 60 trades",
                    "regime_change_detection": "regime shift to chop",
                },
                target_firm="Apex_100K_2Step",
                strategy_type="ma_crossover",
            )
        elif 'keltner' in favorable or 'volatility' in favorable:
            # Keltner channel breakout
            hyp = GateHypothesis(
                name=f"regime_{regime_name}_{symbol}_{timeframe}",
                asset_class=asset_class,
                symbols=[symbol],
                timeframe=timeframe,
                entry_rule=f"Price breaks EMA ± {random.choice([2, 2.5])}×ATR bands",
                exit_rule="2R target or trailing stop",
                stop_rule="2.0× ATR(14) from entry",
                sizing_logic="0.5% risk per trade, max 2 positions",
                params={
                    'KCPeriod': 20,
                    'KCMultiplier': random.choice([2.0, 2.5]),
                    'RiskPerTradePct': 0.5,
                },
                regime_filter=f"ADX > 25 ({regime_name} regime) or volatile BB",
                kill_conditions={
                    "max_drawdown_multiple": "2.0",
                    "win_rate_drop_pct": "15",
                    "profit_factor_threshold": "1.0 for 60 trades",
                },
                target_firm="Apex_100K_2Step",
                strategy_type="ma_crossover",
            )
        else:
            # Default to a balanced hypothesis
            hyp = GateHypothesis(
                name=f"regime_{regime_name}_{symbol}_{timeframe}",
                asset_class=asset_class,
                symbols=[symbol],
                timeframe=timeframe,
                entry_rule="Price breaks 20-period Donchian high/low with ADX > 25 filter",
                exit_rule="2R target or 10-period Donchian trailing stop",
                stop_rule="1.5× ATR(14) from entry",
                sizing_logic="0.5% risk per trade, max 2 positions",
                params={
                    'EntryPeriod': 20,
                    'ExitPeriod': 10,
                    'AtrMultiplier': 1.5,
                    'RiskPerTradePct': 0.5,
                },
                regime_filter=f"ADX > 25 ({regime_name} regime)",
                kill_conditions={
                    "max_drawdown_multiple": "2.0",
                    "win_rate_drop_pct": "15",
                    "profit_factor_threshold": "1.0 for 60 trades",
                    "regime_change_detection": "ADX drops below 20",
                },
                target_firm="Apex_100K_2Step",
                strategy_type="donchian",
            )

        logger.info(f"Generated regime-optimized hypothesis: {hyp.name}")
        return hyp

    def generate_comprehensive(self, symbols: List[str], asset_class: str,
                               timeframe: str, families: List[str] = None,
                               count_per_family: int = 5,
                               regime_optimized: bool = True) -> List[GateHypothesis]:
        """Generate a comprehensive batch of hypotheses across families and regimes."""
        hypotheses = []

        if families is None:
            families = ['trend', 'breakout', 'mean_reversion']

        # Generate from families
        for family in families:
            family_hypotheses = self.generate_from_library(
                symbols[:3], asset_class, timeframe, family
            )
            hypotheses.extend(family_hypotheses[:count_per_family])

        # Generate exploratory
        explore = self.generate_exploratory(symbols, asset_class, timeframe, count=20)
        hypotheses.extend(explore)

        # Add regime-optimized if requested
        if regime_optimized:
            for regime_name in self.regimes.keys():
                for symbol in symbols[:2]:
                    regime_hyp = self.generate_from_regime(
                        regime_name, symbol, asset_class, timeframe
                    )
                    if regime_hyp:
                        hypotheses.append(regime_hyp)

        # Deduplicate by name
        seen = set()
        unique = []
        for h in hypotheses:
            if h.name not in seen:
                seen.add(h.name)
                unique.append(h)

        logger.info(f"Generated {len(unique)} comprehensive hypotheses "
                    f"(from {len(families)} families + exploratory + regime-optimized)")
        return unique


def create_donchian_breakout_hypothesis(name: str, symbols: List[str],
                                        asset_class: str, timeframe: str,
                                        entry_period: int = 20,
                                        exit_period: int = 10,
                                        atr_multiplier: float = 1.5,
                                        regime_filter: str = "ADX > 25",
                                        **kwargs) -> GateHypothesis:
    """Convenience function to create a Donchian Breakout hypothesis."""
    return GateHypothesis(
        name=name,
        asset_class=asset_class,
        symbols=symbols,
        timeframe=timeframe,
        entry_rule=f"Price breaks {entry_period}-period Donchian high/low",
        exit_rule=f"{exit_period}-period Donchian trailing stop or 2R target",
        stop_rule=f"{atr_multiplier}× ATR(14) from entry",
        sizing_logic="0.5% risk per trade, max 2 positions",
        params={
            'EntryPeriod': entry_period,
            'ExitPeriod': exit_period,
            'AtrMultiplier': atr_multiplier,
            'RiskPerTradePct': 0.5,
        },
        regime_filter=regime_filter,
        kill_conditions={
            "max_drawdown_multiple": "2.0",
            "win_rate_drop_pct": "15",
            "profit_factor_threshold": "1.0 for 60 trades",
            "regime_change_detection": "ADX drops below 20",
        },
        target_firm=kwargs.get('target_firm', 'Apex_100K_2Step'),
        strategy_type="donchian",
    )


def create_ema_crossover_hypothesis(name: str, symbols: List[str],
                                    asset_class: str, timeframe: str,
                                    fast_period: int = 10,
                                    slow_period: int = 30,
                                    atr_multiplier: float = 2.0,
                                    regime_filter: str = "ADX > 20",
                                    **kwargs) -> GateHypothesis:
    """Convenience function to create an EMA Crossover hypothesis."""
    return GateHypothesis(
        name=name,
        asset_class=asset_class,
        symbols=symbols,
        timeframe=timeframe,
        entry_rule=f"EMA{fast_period} crosses EMA{slow_period}",
        exit_rule="2R target or trailing stop",
        stop_rule=f"{atr_multiplier}× ATR(14) from entry",
        sizing_logic="0.5% risk per trade, max 2 positions",
        params={
            'FastPeriod': fast_period,
            'SlowPeriod': slow_period,
            'AtrMultiplier': atr_multiplier,
            'RiskPerTradePct': 0.5,
        },
        regime_filter=regime_filter,
        kill_conditions={
            "max_drawdown_multiple": "2.0",
            "win_rate_drop_pct": "15",
            "profit_factor_threshold": "1.0 for 60 trades",
        },
        target_firm=kwargs.get('target_firm', 'Apex_100K_2Step'),
        strategy_type="ma_crossover",
    )


def create_opening_range_breakout_hypothesis(name: str, symbols: List[str],
                                             asset_class: str, timeframe: str,
                                             or_minutes: int = 30,
                                             atr_multiplier: float = 1.5,
                                             regime_filter: str = "Volatile or trend",
                                             **kwargs) -> GateHypothesis:
    """Convenience function to create an Opening Range Breakout hypothesis."""
    return GateHypothesis(
        name=name,
        asset_class=asset_class,
        symbols=symbols,
        timeframe=timeframe,
        entry_rule=f"First {or_minutes} min range break → direction trade",
        exit_rule="2R target or trailing stop",
        stop_rule=f"{atr_multiplier}× ATR(14) from entry",
        sizing_logic="0.5% risk per trade, max 2 positions",
        params={
            'OrMinutes': or_minutes,
            'AtrMultiplier': atr_multiplier,
            'RiskPerTradePct': 0.5,
        },
        regime_filter=regime_filter,
        kill_conditions={
            "max_drawdown_multiple": "2.0",
            "win_rate_drop_pct": "15",
            "profit_factor_threshold": "1.0 for 60 trades",
        },
        target_firm=kwargs.get('target_firm', 'Apex_100K_2Step'),
        strategy_type="ma_crossover",
    )


def main():
    """CLI entry point for testing."""
    import argparse

    parser = argparse.ArgumentParser(description="Trishul Hypothesis Generator")
    parser.add_argument('--mode', choices=['patterns', 'regime', 'library', 'exploratory',
                                           'comprehensive', 'from-pattern'],
                       default='library', help='Generation mode')
    parser.add_argument('--symbol', default='EURUSD', help='Primary symbol')
    parser.add_argument('--asset-class', choices=['cfd', 'forex', 'futures', 'crypto'],
                       default='cfd', help='Asset class')
    parser.add_argument('--timeframe', default='M15', help='Timeframe')
    parser.add_argument('--pattern', help='Specific pattern name (for from-pattern mode)')
    parser.add_argument('--regime', help='Specific regime name (for regime mode)')
    parser.add_argument('--families', nargs='+', default=['trend', 'breakout'],
                       help='Strategy families to generate (for library/comprehensive)')
    parser.add_argument('--count', type=int, default=50,
                       help='Number of exploratory hypotheses')
    parser.add_argument('--output', default='generated_hypotheses.json',
                       help='Output file path')

    args = parser.parse_args()

    generator = HypothesisGenerator()

    if args.mode == 'patterns':
        if args.pattern:
            hyp = generator.generate_from_pattern(
                args.pattern, args.symbol, args.asset_class, args.timeframe
            )
            if hyp:
                print(json.dumps(hyp.to_dict(), indent=2))
        else:
            print("Available patterns:")
            for p in generator.patterns[:5]:
                print(f"  - {p.name}")

    elif args.mode == 'regime':
        if args.regime:
            hyp = generator.generate_from_regime(
                args.regime, args.symbol, args.asset_class, args.timeframe
            )
            if hyp:
                print(json.dumps(hyp.to_dict(), indent=2))
        else:
            print("Available regimes:")
            for r in generator.regimes.keys():
                print(f"  - {r}")

    elif args.mode == 'library':
        symbols = [args.symbol] if args.symbol != 'EURUSD' else ['EURUSD', 'GBPUSD', 'USDJPY']
        hypotheses = generator.generate_from_library(
            symbols, args.asset_class, args.timeframe, args.families[0]
        )
        print(f"Generated {len(hypotheses)} hypotheses from {args.families[0]} family")
        for h in hypotheses[:3]:
            print(f"  - {h.name}: {h.entry_rule[:60]}...")

    elif args.mode == 'exploratory':
        symbols = [args.symbol] if args.symbol != 'EURUSD' else ['EURUSD', 'GBPUSD']
        hypotheses = generator.generate_exploratory(symbols, args.asset_class, args.timeframe, count=args.count)
        print(f"Generated {len(hypotheses)} exploratory hypotheses")
        for h in hypotheses[:3]:
            print(f"  - {h.name}: entry={h.entry_rule[:50]}...")

    elif args.mode == 'comprehensive':
        symbols = [args.symbol] if args.symbol != 'EURUSD' else ['EURUSD', 'GBPUSD', 'USDJPY', 'NQ', 'ES']
        hypotheses = generator.generate_comprehensive(
            symbols, args.asset_class, args.timeframe, families=args.families,
            count_per_family=3, regime_optimized=True
        )
        print(f"Generated {len(hypotheses)} comprehensive hypotheses")
        for h in hypotheses[:5]:
            print(f"  - {h.name}: {h.strategy_type} on {h.symbols[0]} {h.timeframe}")

    elif args.mode == 'from-pattern':
        if not args.pattern:
            print("Error: --pattern required for from-pattern mode")
            return
        hyp = generator.generate_from_pattern(
            args.pattern, args.symbol, args.asset_class, args.timeframe
        )
        if hyp:
            print(json.dumps(hyp.to_dict(), indent=2))
            # Save to file
            output_path = Path(args.output)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(json.dumps(hyp.to_dict(), indent=2))
            print(f"\nSaved to {args.output}")


if __name__ == "__main__":
    main()