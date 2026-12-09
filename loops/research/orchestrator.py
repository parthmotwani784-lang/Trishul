#!/usr/bin/env python3
"""
Trishul Automated Research Orchestrator — Main Entry Point

This is the continuous research engine that:
1. Loads existing 300-strategy library (propfirm300)
2. Evaluates each against 10 validation gates
3. Generates new hypotheses from verified patterns
4. Creates strategy code (NT8 C# / MT5 MQL5)
5. Runs backtests via bridges
6. Validates through all 10 gates
7. Stores results in vault/obsidian and Strategy factory
8. Repeats until 10 strategies/symbol (80 total) achieved

Usage:
    python -m loops.research.orchestrator --mode continuous --target 80
    python -m loops.research.orchestrator --mode single --hypothesis "donchian_nq_15m"
    python -m loops.research.orchestrator --mode audit --report-only
"""

import asyncio
import json
import logging
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Set
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, r"c:\Users\motwa\Downloads\Trishul")

from loops.research.auto_pipeline import (
    AutomatedResearchPipeline,
    AutomatedStrategyHypothesis,
    create_donchian_breakout_hypothesis,
    create_ema_crossover_hypothesis,
    create_opening_range_breakout_hypothesis,
)
from loops.research.pipeline import ResearchPipeline, GateResult
from loops.research.backtest_runner import BacktestRunner, BacktestConfig
from loops.research.code_generator import StrategyCodeGenerator, StrategyHypothesis
from dash.quant_dash.core.trade_schema import TradeList
from dash.quant_dash.simulator.propfirm300.signals import generate_all_signals
from dash.quant_dash.simulator.propfirm300.backtest import BacktestEngine, RiskProfile
from dash.quant_dash.simulator.propfirm300.indicators import add_all_indicators

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)-8s | %(name)s | %(message)s',
    handlers=[
        logging.FileHandler('logs/orchestrator.log'),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)


# ──────────────────────────────────────────────────────────────────────
# DATA STRUCTURES
# ──────────────────────────────────────────────────────────────────────

@dataclass
class StrategyTarget:
    """Target for strategy discovery per symbol."""
    symbol: str
    asset_class: str  # 'futures' or 'cfd'
    timeframe: str
    target_count: int = 10
    achieved_count: int = 0
    validated_strategies: List[str] = field(default_factory=list)


@dataclass
class OrchestratorState:
    """Persistent state of the orchestrator."""
    targets: Dict[str, StrategyTarget] = field(default_factory=dict)
    evaluated_strategies: Dict[str, Dict] = field(default_factory=dict)
    rejected_strategies: Dict[str, Dict] = field(default_factory=dict)
    last_run: Optional[str] = None
    total_cycles: int = 0
    total_strategies_tested: int = 0
    total_strategies_passed: int = 0


@dataclass
class EvaluationResult:
    """Result of evaluating a strategy through all gates."""
    strategy_name: str
    symbol: str
    timeframe: str
    gates_passed: int
    gate_results: List[GateResult]
    metrics: Dict[str, Any]
    deploy_approved: bool
    kill_conditions: List[str]
    backtest_data_path: str


# ──────────────────────────────────────────────────────────────────────
# SYMBOL GROUPS (8 forex pairs + futures)
# ──────────────────────────────────────────────────────────────────────

# Primary 8 forex pairs (MT5 CFDs)
FOREX_PAIRS = [
    "EURUSD", "GBPUSD", "USDJPY", "AUDUSD",
    "NZDUSD", "USDCAD", "USDCHF", "EURJPY"
]

# Futures symbols (NT8)
FUTURES_SYMBOLS = ["NQ", "ES", "YM", "RTY", "GC", "SI", "CL", "ZB", "ZN", "6E", "6J", "6A", "6B", "6C"]

# All symbols for strategy factory
ALL_SYMBOLS = FOREX_PAIRS + FUTURES_SYMBOLS


# ──────────────────────────────────────────────────────────────────────
# HYPOTHESIS GENERATOR — Creates new hypotheses from patterns
# ──────────────────────────────────────────────────────────────────────

class HypothesisGenerator:
    """
    Generates strategy hypotheses from:
    1. Existing propfirm300 strategy library
    2. Verified patterns in vault/obsidian/03_Patterns/
    3. Regime-specific edges from vault/obsidian/04_Regimes/
    4. Random parameter combinations for exploration
    """

    def __init__(self, vault_path: Path = Path("vault/obsidian")):
        self.vault_path = vault_path
        self.patterns = self._load_patterns()
        self.regimes = self._load_regimes()

    def _load_patterns(self) -> List[Dict]:
        """Load verified patterns from vault."""
        patterns = []
        pattern_file = self.vault_path / "03_Patterns" / "verified_edges.md"
        if pattern_file.exists():
            content = pattern_file.read_text()
            # Parse markdown for pattern names
            for line in content.split('\n'):
                if line.startswith('## ') or line.startswith('### '):
                    pattern_name = line.replace('#', '').strip()
                    patterns.append({'name': pattern_name, 'source': 'vault'})
        return patterns

    def _load_regimes(self) -> Dict:
        """Load regime definitions."""
        regime_file = self.vault_path / "04_Regimes" / "regime_detection.md"
        if regime_file.exists():
            return {'file': str(regime_file), 'loaded': True}
        return {}

    def generate_from_library(self, symbols: List[str], asset_class: str, timeframe: str) -> List[AutomatedStrategyHypothesis]:
        """Generate hypotheses from the 300-strategy library."""
        hypotheses = []

        # Strategy family templates from propfirm300
        strategy_families = {
            'trend': [
                ('donchian_breakout', {'entry_period': 20, 'exit_period': 10, 'atr_mult': 1.5}),
                ('ema_crossover', {'fast': 10, 'slow': 30, 'atr_mult': 2.0}),
                ('supertrend', {'period': 10, 'mult': 3.0}),
                ('keltner_channel', {'period': 20, 'mult': 2.0}),
                ('heikin_ashi', {'period': 20}),
                ('macd_trend', {'fast': 12, 'slow': 26, 'signal': 9}),
                ('adx_trend', {'period': 14, 'threshold': 25}),
            ],
            'breakout': [
                ('opening_range_breakout', {'or_minutes': 30, 'atr_mult': 1.5}),
                ('atr_squeeze', {'squeeze_mult': 0.5, 'breakout_period': 20}),
                ('bb_squeeze', {'squeeze_pct': 0.1}),
                ('nr7_insideday', {'nr_period': 7}),
                ('volatility_breakout', {'atr_period': 14, 'mult': 2.0}),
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
            for family_name, strategies in strategy_families.items():
                for strat_name, params in strategies:
                    hyp_name = f"{strat_name}_{symbol}_{timeframe}"

                    if family_name == 'trend':
                        if 'donchian' in strat_name:
                            hypotheses.append(create_donchian_breakout_hypothesis(
                                name=hyp_name,
                                symbols=[symbol],
                                asset_class=asset_class,
                                timeframe=timeframe,
                                entry_period=params.get('entry_period', 20),
                                exit_period=params.get('exit_period', 10),
                                atr_multiplier=params.get('atr_mult', 1.5),
                            ))
                        elif 'ema_cross' in strat_name:
                            hypotheses.append(create_ema_crossover_hypothesis(
                                name=hyp_name,
                                symbols=[symbol],
                                asset_class=asset_class,
                                timeframe=timeframe,
                                fast_period=params.get('fast', 10),
                                slow_period=params.get('slow', 30),
                                atr_multiplier=params.get('atr_mult', 2.0),
                            ))
                        # Add other trend strategies similarly
                    elif family_name == 'breakout':
                        if 'opening_range' in strat_name:
                            hypotheses.append(create_opening_range_breakout_hypothesis(
                                name=hyp_name,
                                symbols=[symbol],
                                asset_class=asset_class,
                                timeframe=timeframe,
                                or_minutes=params.get('or_minutes', 30),
                                atr_multiplier=params.get('atr_mult', 1.5),
                            ))
                    # Add more families as needed

        return hypotheses

    def generate_exploratory(self, symbols: List[str], asset_class: str, timeframe: str, count: int = 50) -> List[AutomatedStrategyHypothesis]:
        """Generate exploratory hypotheses with random parameter variations."""
        import random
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
                hyp = create_donchian_breakout_hypothesis(
                    name=f"explore_donchian_{symbol}_{timeframe}_{random.randint(1000,9999)}",
                    symbols=[symbol],
                    asset_class=asset_class,
                    timeframe=timeframe,
                    entry_period=random.choice(param_ranges['entry_period']),
                    exit_period=random.choice(param_ranges['exit_period']),
                    atr_multiplier=random.choice(param_ranges['atr_mult']),
                )
            elif template_name == 'ema_crossover':
                fast = random.choice(param_ranges['fast'])
                slow = random.choice([s for s in param_ranges['slow'] if s > fast])
                hyp = create_ema_crossover_hypothesis(
                    name=f"explore_ema_{symbol}_{timeframe}_{random.randint(1000,9999)}",
                    symbols=[symbol],
                    asset_class=asset_class,
                    timeframe=timeframe,
                    fast_period=fast,
                    slow_period=slow,
                    atr_multiplier=random.choice(param_ranges['atr_mult']),
                )
            elif template_name == 'opening_range_breakout':
                hyp = create_opening_range_breakout_hypothesis(
                    name=f"explore_orb_{symbol}_{timeframe}_{random.randint(1000,9999)}",
                    symbols=[symbol],
                    asset_class=asset_class,
                    timeframe=timeframe,
                    or_minutes=random.choice(param_ranges['or_minutes']),
                    atr_multiplier=random.choice(param_ranges['atr_mult']),
                )
            else:
                continue

            hypotheses.append(hyp)

        return hypotheses


# ──────────────────────────────────────────────────────────────────────
# VECTORIZED EVALUATOR — Fast screening using vectorized engine
# ──────────────────────────────────────────────────────────────────────

class VectorizedEvaluator:
    """
    Fast pre-screening using the vectorized backtest engine (dash/quant_dash/backtester/vectorized_engine.py).
    Runs 100-1000x faster than MT5/NT8 for initial filtering.
    """

    def __init__(self, data_path: Path = Path("data/tick/parquet")):
        self.data_path = data_path
        self.results_cache = {}

    def _load_data(self, symbol: str, timeframe: str, start: str, end: str):
        """Load data using vectorized engine's DataSpec."""
        from dash.quant_dash.backtester.vectorized_engine import DataSpec, load_data
        spec = DataSpec(
            symbol=symbol,
            timeframe=timeframe,
            source='parquet',
            start=start,
            end=end
        )
        return load_data(spec)

    async def quick_screen(
        self,
        hypothesis: AutomatedStrategyHypothesis,
        in_sample_start: str = "2022-01-01",
        in_sample_end: str = "2023-12-31",
    ) -> Dict[str, Any]:
        """
        Quick vectorized backtest for initial screening.
        Returns basic metrics to filter obvious failures before full bridge backtest.
        """
        from dash.quant_dash.backtester.vectorized_engine import (
            VectorizedBacktester, BacktestConfig,
            DonchianBreakoutStrategy, MACrossoverStrategy,
            OpeningRangeBreakoutStrategy, MeanReversionStrategy,
            Rsi2MeanReversionStrategy, KeltnerChannelStrategy,
            SupertrendStrategy, HeikinAshiStrategy,
            ScalpingStrategy, ScalpingBollingerStrategy,
            AtrSqueezeStrategy, BollingerSqueezeStrategy,
            NR7InsideDayStrategy
        )

        symbol = hypothesis.symbols[0]
        timeframe_map = {
            'Minute1': 'M1', 'Minute5': 'M5', 'Minute15': 'M15',
            'Minute30': 'M30', 'Hour': 'H1', 'Hour4': 'H4', 'Daily': 'D1'
        }
        tf = timeframe_map.get(hypothesis.timeframe, 'M15')

        try:
            data = self._load_data(symbol, tf, in_sample_start, in_sample_end)
            data.index.name = symbol
            data.attrs['timeframe'] = tf
        except FileNotFoundError:
            logger.warning(f"No data for {symbol} {tf}")
            return {'success': False, 'error': 'No data'}

        # Map hypothesis to vectorized strategy
        strategy = self._create_vectorized_strategy(hypothesis)
        if not strategy:
            return {'success': False, 'error': 'Strategy not supported in vectorized engine'}

        # Run backtest
        config = BacktestConfig(initial_balance=100_000)
        bt = VectorizedBacktester(config)
        result = bt.run(strategy, data)

        stats = result.metrics
        return {
            'success': True,
            'total_trades': stats.get('total_trades', 0),
            'win_rate': stats.get('win_rate', 0),
            'profit_factor': stats.get('profit_factor', 0),
            'total_pnl': stats.get('total_pnl', 0),
            'max_drawdown_pct': stats.get('max_drawdown_pct', 0),
            'sharpe_ratio': stats.get('sharpe_ratio', 0),
            'equity_final': float(result.equity_curve.iloc[-1]),
        }

    def _create_vectorized_strategy(self, hypothesis: AutomatedStrategyHypothesis):
        """Map hypothesis to vectorized strategy class."""
        from dash.quant_dash.backtester.vectorized_engine import (
            DonchianBreakoutStrategy, MACrossoverStrategy,
            OpeningRangeBreakoutStrategy, MeanReversionStrategy,
            Rsi2MeanReversionStrategy, KeltnerChannelStrategy,
            SupertrendStrategy, HeikinAshiStrategy,
            ScalpingStrategy, ScalpingBollingerStrategy,
            AtrSqueezeStrategy, BollingerSqueezeStrategy,
            NR7InsideDayStrategy
        )

        name = hypothesis.name.lower()
        params = hypothesis.parameters

        if 'donchian' in name:
            return DonchianBreakoutStrategy(
                entry_period=params.get('EntryPeriod', 20),
                exit_period=params.get('ExitPeriod', 10),
                atr_mult_sl=params.get('AtrMultiplier', 1.5),
                atr_mult_tp=params.get('AtrMultiplier', 1.5) * 2,
                risk_pct=params.get('RiskPerTradePct', 0.5),
            )
        elif 'ema' in name or 'crossover' in name:
            return MACrossoverStrategy(
                fast_period=params.get('FastPeriod', 10),
                slow_period=params.get('SlowPeriod', 30),
                sl_pips=200,
                tp_pips=400,
                risk_pct=params.get('RiskPerTradePct', 0.5),
            )
        elif 'orb' in name or 'opening_range' in name:
            return OpeningRangeBreakoutStrategy(
                or_minutes=params.get('OrMinutes', 30),
                sl_atr_mult=params.get('AtrMultiplier', 1.5),
                tp_atr_mult=params.get('AtrMultiplier', 1.5) * 2,
                risk_pct=params.get('RiskPerTradePct', 0.5),
            )
        elif 'mean_rev' in name or 'bollinger' in name:
            return MeanReversionStrategy(
                risk_pct=params.get('RiskPerTradePct', 0.3),
            )
        elif 'rsi2' in name:
            return Rsi2MeanReversionStrategy(
                risk_pct=params.get('RiskPerTradePct', 0.25),
            )
        elif 'keltner' in name:
            return KeltnerChannelStrategy(
                risk_pct=params.get('RiskPerTradePct', 0.5),
            )
        elif 'supertrend' in name:
            return SupertrendStrategy(
                risk_pct=params.get('RiskPerTradePct', 0.5),
            )
        elif 'heikin' in name:
            return HeikinAshiStrategy(
                risk_pct=params.get('RiskPerTradePct', 0.5),
            )
        elif 'scalp' in name:
            if 'bb' in name:
                return ScalpingBollingerStrategy(
                    risk_pct=params.get('RiskPerTradePct', 0.25),
                )
            else:
                return ScalpingStrategy(
                    risk_pct=params.get('RiskPerTradePct', 0.3),
                )
        elif 'atr_squeeze' in name:
            return AtrSqueezeStrategy(
                risk_pct=params.get('RiskPerTradePct', 0.5),
            )
        elif 'bb_squeeze' in name:
            return BollingerSqueezeStrategy(
                risk_pct=params.get('RiskPerTradePct', 0.5),
            )
        elif 'nr7' in name:
            return NR7InsideDayStrategy(
                risk_pct=params.get('RiskPerTradePct', 0.5),
            )

        return None


# ──────────────────────────────────────────────────────────────────────
# STRATEGY FACTORY STORAGE
# ──────────────────────────────────────────────────────────────────────

class StrategyFactory:
    """
    Manages storage of all strategies (raw and validated) in:
    C:\\Users\\motwa\\Downloads\\Trishul\\Strategy factory
    """

    def __init__(self, factory_path: str = r"C:\\Users\\motwa\\Downloads\\Trishul\\Strategy factory"):
        self.factory_path = Path(factory_path)
        self.factory_path.mkdir(parents=True, exist_ok=True)

        # Subdirectories
        self.raw_dir = self.factory_path / "raw"
        self.validated_dir = self.factory_path / "validated"
        self.deployed_dir = self.factory_path / "deployed"
        self.rejected_dir = self.factory_path / "rejected"

        for d in [self.raw_dir, self.validated_dir, self.deployed_dir, self.rejected_dir]:
            d.mkdir(parents=True, exist_ok=True)

    def store_raw(self, hypothesis: AutomatedStrategyHypothesis, evaluation: EvaluationResult) -> Path:
        """Store raw strategy hypothesis and initial evaluation."""
        strategy_dir = self.raw_dir / f"{hypothesis.name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        strategy_dir.mkdir(parents=True, exist_ok=True)

        # Save hypothesis
        hyp_file = strategy_dir / "hypothesis.json"
        hyp_file.write_text(json.dumps({
            'name': hypothesis.name,
            'asset_class': hypothesis.asset_class,
            'entry_logic': hypothesis.entry_logic,
            'exit_logic': hypothesis.exit_logic,
            'stop_logic': hypothesis.stop_logic,
            'sizing_logic': hypothesis.sizing_logic,
            'timeframe': hypothesis.timeframe,
            'symbols': hypothesis.symbols,
            'parameters': hypothesis.parameters,
            'regime_filter': hypothesis.regime_filter,
            'notes': hypothesis.notes,
        }, indent=2))

        # Save evaluation
        eval_file = strategy_dir / "evaluation.json"
        eval_file.write_text(json.dumps({
            'strategy_name': evaluation.strategy_name,
            'symbol': evaluation.symbol,
            'timeframe': evaluation.timeframe,
            'gates_passed': evaluation.gates_passed,
            'gate_results': [
                {'gate': g.gate_number, 'name': g.name, 'passed': g.passed, 'details': g.details}
                for g in evaluation.gate_results
            ],
            'metrics': evaluation.metrics,
            'deploy_approved': evaluation.deploy_approved,
            'kill_conditions': evaluation.kill_conditions,
            'backtest_data_path': evaluation.backtest_data_path,
            'evaluated_at': datetime.now().isoformat(),
        }, indent=2, default=str))

        return strategy_dir

    def store_validated(self, hypothesis: AutomatedStrategyHypothesis, evaluation: EvaluationResult, source_code: Dict[str, str]) -> Path:
        """Store fully validated strategy with source code."""
        strategy_dir = self.validated_dir / hypothesis.name
        strategy_dir.mkdir(parents=True, exist_ok=True)

        # Save hypothesis
        hyp_file = strategy_dir / "hypothesis.json"
        hyp_file.write_text(json.dumps({
            'name': hypothesis.name,
            'asset_class': hypothesis.asset_class,
            'entry_logic': hypothesis.entry_logic,
            'exit_logic': hypothesis.exit_logic,
            'stop_logic': hypothesis.stop_logic,
            'sizing_logic': hypothesis.sizing_logic,
            'timeframe': hypothesis.timeframe,
            'symbols': hypothesis.symbols,
            'parameters': hypothesis.parameters,
            'regime_filter': hypothesis.regime_filter,
            'notes': hypothesis.notes,
        }, indent=2))

        # Save source code for each platform
        for platform, code in source_code.items():
            ext = '.cs' if platform == 'nt8' else '.mq5'
            code_file = strategy_dir / f"{hypothesis.name}{ext}"
            code_file.write_text(code)

        # Save evaluation
        eval_file = strategy_dir / "evaluation.json"
        eval_file.write_text(json.dumps({
            'strategy_name': evaluation.strategy_name,
            'symbol': evaluation.symbol,
            'timeframe': evaluation.timeframe,
            'gates_passed': evaluation.gates_passed,
            'gate_results': [
                {'gate': g.gate_number, 'name': g.name, 'passed': g.passed, 'details': g.details}
                for g in evaluation.gate_results
            ],
            'metrics': evaluation.metrics,
            'deploy_approved': evaluation.deploy_approved,
            'kill_conditions': evaluation.kill_conditions,
            'backtest_data_path': evaluation.backtest_data_path,
            'validated_at': datetime.now().isoformat(),
        }, indent=2, default=str))

        # Save vault note
        self._save_vault_note(hypothesis, evaluation, strategy_dir)

        return strategy_dir

    def store_rejected(self, hypothesis: AutomatedStrategyHypothesis, evaluation: EvaluationResult, reason: str) -> Path:
        """Store rejected strategy with reason."""
        strategy_dir = self.rejected_dir / f"{hypothesis.name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        strategy_dir.mkdir(parents=True, exist_ok=True)

        hyp_file = strategy_dir / "hypothesis.json"
        hyp_file.write_text(json.dumps({
            'name': hypothesis.name,
            'asset_class': hypothesis.asset_class,
            'entry_logic': hypothesis.entry_logic,
            'exit_logic': hypothesis.exit_logic,
            'stop_logic': hypothesis.stop_logic,
            'sizing_logic': hypothesis.sizing_logic,
            'timeframe': hypothesis.timeframe,
            'symbols': hypothesis.symbols,
            'parameters': hypothesis.parameters,
            'regime_filter': hypothesis.regime_filter,
            'notes': hypothesis.notes,
        }, indent=2))

        eval_file = strategy_dir / "rejection.json"
        eval_file.write_text(json.dumps({
            'strategy_name': evaluation.strategy_name,
            'gates_passed': evaluation.gates_passed,
            'gate_results': [
                {'gate': g.gate_number, 'name': g.name, 'passed': g.passed, 'details': g.details}
                for g in evaluation.gate_results
            ],
            'metrics': evaluation.metrics,
            'rejection_reason': reason,
            'rejected_at': datetime.now().isoformat(),
        }, indent=2, default=str))

        return strategy_dir

    def _save_vault_note(self, hypothesis: AutomatedStrategyHypothesis, evaluation: EvaluationResult, strategy_dir: Path):
        """Save a markdown note to vault/obsidian/02_Backtests/."""
        vault_backtests = Path("vault/obsidian/02_Backtests")
        vault_backtests.mkdir(parents=True, exist_ok=True)

        gate_table = "\n".join([
            f"| {g.gate_number} | {g.name} | {'✅ PASS' if g.passed else '❌ FAIL'} | {g.details} |"
            for g in evaluation.gate_results
        ])

        note = f"""---
tags: [backtest, {hypothesis.symbols[0].lower()}, {hypothesis.timeframe.lower()}, {'validated' if evaluation.deploy_approved else 'rejected'}]
strategy: {hypothesis.name}
date: {datetime.now().strftime('%Y-%m-%d')}
status: {'passed' if evaluation.deploy_approved else 'failed'}
---

# {hypothesis.name} — Backtest {datetime.now().strftime('%Y-%m-%d')}

## Configuration
- Symbol: {hypothesis.symbols[0]}
- Timeframe: {hypothesis.timeframe}
- Asset Class: {hypothesis.asset_class}
- Date Range: {hypothesis.in_sample_start} to {hypothesis.out_of_sample_end}
- Data: {'CME tick via NT8' if hypothesis.asset_class == 'futures' else 'Dukascopy tick via MT5'}

## Gate Results

| Gate | Test | Result | Details |
|------|------|--------|---------|
{gate_table}

## Key Metrics
- Total Trades: {evaluation.metrics.get('total_trades', 'N/A')}
- Win Rate: {evaluation.metrics.get('win_rate', 'N/A')}%
- Profit Factor: {evaluation.metrics.get('profit_factor', 'N/A')}
- Total P&L: ${evaluation.metrics.get('total_pnl', 'N/A'):,.2f}
- Max Drawdown: {evaluation.metrics.get('max_drawdown_pct', 'N/A')}%
- Sharpe: {evaluation.metrics.get('sharpe_ratio', 'N/A')}

## Kill Conditions
{chr(10).join(f"- {kc}" for kc in evaluation.kill_conditions)}

## Deploy Status
{'✅ APPROVED FOR DEPLOYMENT' if evaluation.deploy_approved else '❌ REJECTED'}

## Files
- Strategy Dir: `{strategy_dir}`
- TradeList: `{evaluation.backtest_data_path}`
"""

        note_file = vault_backtests / f"{hypothesis.name}_{datetime.now().strftime('%Y%m%d')}.md"
        note_file.write_text(note)


# ──────────────────────────────────────────────────────────────────────
# MAIN ORCHESTRATOR
# ──────────────────────────────────────────────────────────────────────

class ResearchOrchestrator:
    """
    Main orchestrator for continuous autonomous research.
    """

    def __init__(
        self,
        mode: str = "continuous",
        target_strategies_per_symbol: int = 10,
        symbols: Optional[List[str]] = None,
        asset_class: str = "cfd",
        timeframe: str = "Minute15",
        factory_path: str = r"C:\\Users\\motwa\\Downloads\\Trishul\\Strategy factory",
        state_file: str = "orchestrator_state.json",
        bridge_config: Optional[str] = None,
        max_concurrent: int = 2,
        quick_screen: bool = True,
    ):
        self.mode = mode
        self.target_per_symbol = target_strategies_per_symbol
        self.symbols = symbols or FOREX_PAIRS
        self.asset_class = asset_class
        self.timeframe = timeframe
        self.factory = StrategyFactory(factory_path)
        self.state_file = Path(state_file)
        self.bridge_config = bridge_config
        self.max_concurrent = max_concurrent
        self.quick_screen = quick_screen

        # Components
        self.pipeline = AutomatedResearchPipeline(
            output_dir="data/backtests",
            bridge_config=bridge_config
        )
        self.hypothesis_generator = HypothesisGenerator()
        self.vectorized_evaluator = VectorizedEvaluator()

        # State
        self.state = self._load_state()
        self._initialize_targets()

        # Tracking
        self.current_cycle = 0
        self.strategies_this_cycle = 0

    def _load_state(self) -> OrchestratorState:
        """Load persistent state from disk."""
        if self.state_file.exists():
            try:
                data = json.loads(self.state_file.read_text())
                state = OrchestratorState()
                state.targets = {
                    k: StrategyTarget(**v) if isinstance(v, dict) else v
                    for k, v in data.get('targets', {}).items()
                }
                state.evaluated_strategies = data.get('evaluated_strategies', {})
                state.rejected_strategies = data.get('rejected_strategies', {})
                state.last_run = data.get('last_run')
                state.total_cycles = data.get('total_cycles', 0)
                state.total_strategies_tested = data.get('total_strategies_tested', 0)
                state.total_strategies_passed = data.get('total_strategies_passed', 0)
                return state
            except Exception as e:
                logger.warning(f"Failed to load state: {e}")
        return OrchestratorState()

    def _save_state(self):
        """Save persistent state to disk."""
        data = {
            'targets': {k: v.__dict__ if hasattr(v, '__dict__') else v for k, v in self.state.targets.items()},
            'evaluated_strategies': self.state.evaluated_strategies,
            'rejected_strategies': self.state.rejected_strategies,
            'last_run': datetime.now().isoformat(),
            'total_cycles': self.state.total_cycles,
            'total_strategies_tested': self.state.total_strategies_tested,
            'total_strategies_passed': self.state.total_strategies_passed,
        }
        self.state_file.write_text(json.dumps(data, indent=2, default=str))

    def _initialize_targets(self):
        """Initialize strategy targets for each symbol."""
        for symbol in self.symbols:
            key = f"{symbol}_{self.timeframe}"
            if key not in self.state.targets:
                self.state.targets[key] = StrategyTarget(
                    symbol=symbol,
                    asset_class=self.asset_class,
                    timeframe=self.timeframe,
                    target_count=self.target_per_symbol,
                )

    def _is_target_achieved(self, symbol: str) -> bool:
        """Check if target count achieved for symbol."""
        key = f"{symbol}_{self.timeframe}"
        target = self.state.targets.get(key)
        return target and target.achieved_count >= target.target_count

    def _all_targets_achieved(self) -> bool:
        """Check if all targets achieved."""
        return all(self._is_target_achieved(s) for s in self.symbols)

    def _get_next_symbol(self) -> Optional[str]:
        """Get next symbol that needs strategies."""
        for symbol in self.symbols:
            if not self._is_target_achieved(symbol):
                return symbol
        return None

    async def run_continuous(self):
        """Run continuous research until all targets achieved."""
        logger.info(f"Starting continuous research: {len(self.symbols)} symbols, target {self.target_per_symbol} each")
        logger.info(f"Mode: {self.mode}, Asset class: {self.asset_class}, Timeframe: {self.timeframe}")

        while not self._all_targets_achieved():
            self.current_cycle += 1
            self.state.total_cycles = self.current_cycle
            self.strategies_this_cycle = 0

            logger.info(f"\n{'='*60}")
            logger.info(f"CYCLE {self.current_cycle}")
            logger.info(f"{'='*60}")

            # Print progress
            self._print_progress()

            # Generate hypotheses for next symbol
            symbol = self._get_next_symbol()
            if not symbol:
                break

            logger.info(f"Generating hypotheses for {symbol}...")

            # Generate batch of hypotheses
            hypotheses = self.hypothesis_generator.generate_from_library(
                [symbol], self.asset_class, self.timeframe
            )

            # Add exploratory hypotheses
            explore = self.hypothesis_generator.generate_exploratory(
                [symbol], self.asset_class, self.timeframe, count=20
            )
            hypotheses.extend(explore)

            logger.info(f"Generated {len(hypotheses)} hypotheses for {symbol}")

            # Run batch validation with concurrency control
            semaphore = asyncio.Semaphore(self.max_concurrent)

            async def validate_one(hyp):
                async with semaphore:
                    return await self._validate_hypothesis(hyp)

            tasks = [validate_one(h) for h in hypotheses]
            results = await asyncio.gather(*tasks, return_exceptions=True)

            # Process results
            for i, result in enumerate(results):
                if isinstance(result, Exception):
                    logger.error(f"Hypothesis {hypotheses[i].name} failed: {result}")
                    continue

                evaluation, source_code = result
                self.state.total_strategies_tested += 1

                if evaluation.deploy_approved:
                    self.state.total_strategies_passed += 1
                    self._handle_passed(evaluation, source_code, hypotheses[i])
                else:
                    self._handle_rejected(evaluation, hypotheses[i])

            # Save state after each cycle
            self._save_state()

            # Brief pause between cycles
            await asyncio.sleep(5)

        logger.info("🎉 ALL TARGETS ACHIEVED!")
        self._print_final_summary()

    async def run_single(self, hypothesis: AutomatedStrategyHypothesis):
        """Run validation for a single hypothesis."""
        logger.info(f"Running single validation: {hypothesis.name}")

        evaluation, source_code = await self._validate_hypothesis(hypothesis)

        if evaluation.deploy_approved:
            self._handle_passed(evaluation, source_code, hypothesis)
        else:
            self._handle_rejected(evaluation, hypothesis)

        self._save_state()
        return evaluation

    async def run_audit(self) -> Dict:
        """Audit existing strategies in data/backtests/ and evaluate against gates."""
        logger.info("Running audit of existing backtests...")

        backtest_dir = Path("data/backtests")
        if not backtest_dir.exists():
            return {'error': 'No backtest directory'}

        audit_results = []

        for strategy_dir in backtest_dir.iterdir():
            if not strategy_dir.is_dir():
                continue

            for result_file in strategy_dir.glob("*.json"):
                try:
                    data = json.loads(result_file.read_text())
                    # Quick evaluation of existing results
                    audit_results.append({
                        'strategy': strategy_dir.name,
                        'file': result_file.name,
                        'metrics': data.get('metrics', {}),
                        'equity_final': data.get('equity_final', 0),
                    })
                except Exception as e:
                    logger.warning(f"Failed to read {result_file}: {e}")

        logger.info(f"Audited {len(audit_results)} existing backtest results")
        return {'audited': len(audit_results), 'results': audit_results}

    async def _validate_hypothesis(self, hypothesis: AutomatedStrategyHypothesis):
        """Validate a single hypothesis through the full pipeline."""

        # Step 1: Quick vectorized screen (if enabled)
        if self.quick_screen:
            logger.info(f"  Quick screen: {hypothesis.name}")
            screen_result = await self.vectorized_evaluator.quick_screen(hypothesis)

            if not screen_result.get('success', False):
                logger.warning(f"  Screen failed: {screen_result.get('error')}")
                # Create failed evaluation
                from loops.research.pipeline import StrategyCard, GateResult
                card = StrategyCard(
                    name=hypothesis.name,
                    asset_class=hypothesis.asset_class,
                    timeframe=hypothesis.timeframe,
                    symbols=hypothesis.symbols,
                    in_sample_trades=TradeList(),
                    out_of_sample_trades=TradeList(),
                )
                card.all_gates_passed = False
                card.deploy_approved = False
                card.gates = [GateResult(i, f"Gate {i}", False, "Screen failed") for i in range(1, 11)]

                evaluation = EvaluationResult(
                    strategy_name=hypothesis.name,
                    symbol=hypothesis.symbols[0],
                    timeframe=hypothesis.timeframe,
                    gates_passed=0,
                    gate_results=card.gates,
                    metrics=screen_result,
                    deploy_approved=False,
                    kill_conditions=[],
                    backtest_data_path="",
                )
                return evaluation, {}

            # Filter obvious failures
            if screen_result.get('profit_factor', 0) < 1.0:
                logger.info(f"  Screen rejected: PF={screen_result.get('profit_factor', 0):.2f} < 1.0")
                # Still run full validation but mark as likely fail
            elif screen_result.get('total_trades', 0) < 30:
                logger.info(f"  Screen rejected: Only {screen_result.get('total_trades', 0)} trades")
            elif screen_result.get('max_drawdown_pct', 100) > 15:
                logger.info(f"  Screen rejected: DD={screen_result.get('max_drawdown_pct', 0):.1f}% > 15%")

        # Step 2: Full automated validation via pipeline
        logger.info(f"  Full validation: {hypothesis.name}")
        card = await self.pipeline.run_automated_validation(hypothesis)

        # Step 3: Extract source code
        source_code = {}
        for platform in ['nt8', 'mt5']:
            code = self.pipeline._read_source_code(hypothesis.name, platform)
            if code:
                source_code[platform] = code

        # Step 4: Create evaluation result
        evaluation = EvaluationResult(
            strategy_name=card.name,
            symbol=card.symbols[0] if card.symbols else hypothesis.symbols[0],
            timeframe=card.timeframe,
            gates_passed=sum(1 for g in card.gates if g.passed),
            gate_results=card.gates,
            metrics=card.in_sample_trades.summary_stats() if card.in_sample_trades.trades else {},
            deploy_approved=card.deploy_approved,
            kill_conditions=card.kill_conditions,
            backtest_data_path=str(self.pipeline.generated_strategies_dir / hypothesis.name),
        )

        return evaluation, source_code

    def _handle_passed(self, evaluation: EvaluationResult, source_code: Dict[str, str], hypothesis: AutomatedStrategyHypothesis):
        """Handle a strategy that passed all gates."""
        logger.info(f"  ✅ PASSED: {evaluation.strategy_name} ({evaluation.gates_passed}/10 gates)")

        # Store in validated directory
        strategy_dir = self.factory.store_validated(hypothesis, evaluation, source_code)

        # Update target
        key = f"{evaluation.symbol}_{evaluation.timeframe}"
        target = self.state.targets.get(key)
        if target:
            target.achieved_count += 1
            target.validated_strategies.append(evaluation.strategy_name)

        # Record in state
        self.state.evaluated_strategies[evaluation.strategy_name] = {
            'symbol': evaluation.symbol,
            'timeframe': evaluation.timeframe,
            'gates_passed': evaluation.gates_passed,
            'metrics': evaluation.metrics,
            'validated_at': datetime.now().isoformat(),
            'path': str(strategy_dir),
        }

    def _handle_rejected(self, evaluation: EvaluationResult, hypothesis: AutomatedStrategyHypothesis):
        """Handle a strategy that failed gates."""
        logger.info(f"  ❌ REJECTED: {evaluation.strategy_name} ({evaluation.gates_passed}/10 gates)")

        # Determine rejection reason
        failed_gates = [g.name for g in evaluation.gate_results if not g.passed]
        reason = f"Failed gates: {', '.join(failed_gates)}"

        # Store in rejected directory
        self.factory.store_rejected(hypothesis, evaluation, reason)

        # Record in state
        self.state.rejected_strategies[evaluation.strategy_name] = {
            'symbol': evaluation.symbol,
            'timeframe': evaluation.timeframe,
            'gates_passed': evaluation.gates_passed,
            'failed_gates': failed_gates,
            'rejection_reason': reason,
            'rejected_at': datetime.now().isoformat(),
        }

    def _print_progress(self):
        """Print current progress."""
        print(f"\n{'='*60}")
        print(f"PROGRESS — Cycle {self.current_cycle}")
        print(f"{'='*60}")
        total_target = len(self.symbols) * self.target_per_symbol
        total_achieved = sum(t.achieved_count for t in self.state.targets.values())
        print(f"Overall: {total_achieved}/{total_target} strategies validated")
        print(f"Tested: {self.state.total_strategies_tested} | Passed: {self.state.total_strategies_passed}")
        print()

        for symbol in self.symbols:
            key = f"{symbol}_{self.timeframe}"
            target = self.state.targets.get(key)
            if target:
                status = "✅" if target.achieved_count >= target.target_count else "🔄"
                print(f"  {status} {symbol}: {target.achieved_count}/{target.target_count}")

    def _print_final_summary(self):
        """Print final summary."""
        print(f"\n{'='*60}")
        print("FINAL SUMMARY")
        print(f"{'='*60}")
        print(f"Total cycles: {self.state.total_cycles}")
        print(f"Total strategies tested: {self.state.total_strategies_tested}")
        print(f"Total strategies passed: {self.state.total_strategies_passed}")
        print(f"Pass rate: {self.state.total_strategies_passed/max(1,self.state.total_strategies_tested)*100:.1f}%")
        print()

        for symbol in self.symbols:
            key = f"{symbol}_{self.timeframe}"
            target = self.state.targets.get(key)
            if target:
                print(f"  {symbol}: {target.achieved_count}/{target.target_count}")
                for strat in target.validated_strategies:
                    print(f"    - {strat}")


# ──────────────────────────────────────────────────────────────────────
# CLI ENTRY POINT
# ──────────────────────────────────────────────────────────────────────

async def main():
    import argparse

    parser = argparse.ArgumentParser(description="Trishul Automated Research Orchestrator")
    parser.add_argument('--mode', choices=['continuous', 'single', 'audit'], default='continuous',
                        help='Run mode')
    parser.add_argument('--target', type=int, default=10,
                        help='Target strategies per symbol')
    parser.add_argument('--symbols', default=','.join(FOREX_PAIRS),
                        help='Comma-separated symbols')
    parser.add_argument('--asset-class', choices=['futures', 'cfd'], default='cfd',
                        help='Asset class')
    parser.add_argument('--timeframe', default='Minute15',
                        help='Primary timeframe')
    parser.add_argument('--factory', default=r"C:\Users\motwa\Downloads\Trishul\Strategy factory",
                        help='Strategy factory path')
    parser.add_argument('--state', default='orchestrator_state.json',
                        help='State file path')
    parser.add_argument('--bridge-config', help='Bridge config YAML')
    parser.add_argument('--concurrent', type=int, default=2,
                        help='Max concurrent backtests')
    parser.add_argument('--no-screen', action='store_true',
                        help='Disable quick vectorized screen')
    parser.add_argument('--hypothesis', help='Single hypothesis name (for single mode)')

    args = parser.parse_args()

    symbols = [s.strip() for s in args.symbols.split(',')]

    orchestrator = ResearchOrchestrator(
        mode=args.mode,
        target_strategies_per_symbol=args.target,
        symbols=symbols,
        asset_class=args.asset_class,
        timeframe=args.timeframe,
        factory_path=args.factory,
        state_file=args.state,
        bridge_config=args.bridge_config,
        max_concurrent=args.concurrent,
        quick_screen=not args.no_screen,
    )

    if args.mode == 'continuous':
        await orchestrator.run_continuous()
    elif args.mode == 'single':
        if args.hypothesis:
            # Load hypothesis from vault or create default
            hypothesis = AutomatedStrategyHypothesis(
                name=args.hypothesis,
                asset_class=args.asset_class,
                entry_logic="Custom",
                exit_logic="Custom",
                stop_logic="Custom",
                sizing_logic="0.5% risk per trade",
                timeframe=args.timeframe,
                symbols=symbols[:1],
                parameters={},
            )
        else:
            # Create a default donchian hypothesis
            hypothesis = create_donchian_breakout_hypothesis(
                name=f"single_test_{symbols[0]}_{args.timeframe}",
                symbols=symbols[:1],
                asset_class=args.asset_class,
                timeframe=args.timeframe,
            )
        await orchestrator.run_single(hypothesis)
    elif args.mode == 'audit':
        result = await orchestrator.run_audit()
        print(json.dumps(result, indent=2, default=str))


if __name__ == "__main__":
    asyncio.run(main())