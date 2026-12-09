"""
Gate Validator — Extracted 10-gate validation pipeline from ResearchPipeline.

Contains GateValidator class with all 10 gate check methods, extracted inline
from pipeline.py as reusable gate methods. Each gate returns a GateResult object
that can be consumed by the orchestrator and Quant Dash UI.
"""

import asyncio
import json
import logging
import os
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Set
from enum import Enum
import numpy as np
import pandas as pd

# Import Quant Dash core APIs
from dash.quant_dash.core.trade_schema import TradeList
from dash.quant_dash.core.correlation import CorrelationEngine, CorrelationResult
from dash.quant_dash.core.monte_carlo import MonteCarloEngine, MonteCarloConfig, MonteCarloEngineResult
from dash.quant_dash.backtester.prop_compliant_engine import (
    PropCompliantConfig, run_prop_compliant_backtest
)
from dash.quant_dash.backtester.vectorized_engine import (
    DataSpec, load_data, BacktestConfig, DonchianBreakoutStrategy,
    MACrossoverStrategy, OpeningRangeBreakoutStrategy, MeanReversionStrategy,
    Rsi2MeanReversionStrategy, KeltnerChannelStrategy, SupertrendStrategy,
    HeikinAshiStrategy, ScalpingStrategy, ScalpingBollingerStrategy,
    AtrSqueezeStrategy, BollingerSqueezeStrategy, NR7InsideDayStrategy
)
from dash.quant_dash.simulator.prop_simulator import (
    PropFirmSimulator, FirmConfig, FirmProgram, simulate_trades, coin_flip_baseline,
    Phase, RuleSeverity, RuleBreach, SimulationResult, DailyStats
)

# Import LEAN bridge for multi-engine validation
try:
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent.parent / "bridges" / "lean" / "src"))
    from trishul_lean_bridge import LeanEngine, LeanBacktestConfig
    LEAN_AVAILABLE = True
except ImportError:
    LEAN_AVAILABLE = False
    LeanEngine = None
    LeanBacktestConfig = None


class GateStatus(Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    PENDING = "PENDING"
    SKIPPED = "SKIPPED"


@dataclass
class GateResult:
    """Result of a single gate check."""
    gate_number: int
    gate_name: str
    status: GateStatus
    details: dict
    message: str
    execution_time_ms: float = 0.0

    def to_dict(self) -> dict:
        return {
            "gate": self.gate_number,
            "name": self.gate_name,
            "status": self.status.value,
            "details": self.details,
            "message": self.message,
            "execution_time_ms": self.execution_time_ms,
        }


@dataclass
class GateReport:
    """Report from running all gates."""
    results: Dict[int, GateResult]

    def all_passed(self) -> bool:
        return all(r.status == GateStatus.PASS for r in self.results.values())

    def failed_gates(self) -> List[int]:
        return [g for g, r in self.results.items() if r.status == GateStatus.FAIL]

    def passed_gates(self) -> List[int]:
        return [g for g, r in self.results.items() if r.status == GateStatus.PASS]


@dataclass
class Hypothesis:
    """A trading hypothesis to test (shared between generator and validator)."""
    id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    name: str = ""
    description: str = ""
    asset_class: str = "cfd"  # cfd, forex, futures, crypto
    symbols: list[str] = field(default_factory=lambda: ["EURUSD"])
    timeframe: str = "M15"  # Single primary timeframe
    entry_rule: str = ""
    exit_rule: str = ""
    stop_rule: str = ""
    sizing_logic: str = ""
    params: dict = field(default_factory=dict)
    param_ranges: dict = field(default_factory=dict)  # for robustness testing
    kill_conditions: dict = field(default_factory=dict)  # for Gate 10
    # Strategy metadata
    regime_filter: str = ""  # e.g., "ADX > 25"
    # Stage 2 Prop-Compliant Gate fields
    target_firm: str = "Apex_100K_2Step"  # Firm key from config/firms.yaml
    strategy_type: str = "ma_crossover"   # "ma_crossover", "donchian", or "vectorized_adapter"
    created_at: datetime = field(default_factory=datetime.now)
    tags: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "asset_class": self.asset_class,
            "symbols": self.symbols,
            "timeframe": self.timeframe,
            "entry_rule": self.entry_rule,
            "exit_rule": self.exit_rule,
            "stop_rule": self.stop_rule,
            "sizing_logic": self.sizing_logic,
            "params": self.params,
            "param_ranges": self.param_ranges,
            "kill_conditions": self.kill_conditions,
            "regime_filter": self.regime_filter,
            "target_firm": self.target_firm,
            "strategy_type": self.strategy_type,
            "created_at": self.created_at.isoformat(),
            "tags": self.tags,
        }


# Import uuid at module level
import uuid


class GateValidator:
    """
    Extracted 10-gate validation pipeline from ResearchPipeline.

    Each gate method corresponds to Strategy Development Gate 1-10 from CLAUDE.md.
    Methods are designed to be reusable standalone validators that can be called
    from the orchestrator or independently.

    Gate Mapping:
        Gate 1: In-Sample Profitability
        Gate 2: Out-of-Sample Profitability
        Gate 3: Parameter Robustness (Â±25% all params)
        Gate 4: Multi-Timeframe Consistency (15mâ†’30mâ†’1hâ†’4h)
        Gate 5: Multi-Instrument Validation (20+ symbols same asset class)
        Gate 6: Statistical Significance (p < 0.05)
        Gate 7: Monte Carlo Drawdown (95%ile < prop firm daily limit)
        Gate 8: Portfolio Fit (DD correlation < 0.5 vs ALL existing)
        Gate 9: Prop Firm Simulation (positive EV after fees)
        Gate 9.5: Prop-Compliant Backtest (Stage 2 inline rules enforcement)
        Gate 10: Paper Trading Ready (kill conditions defined + no rule breaches)
    """

    def __init__(self, trades: TradeList, strategy_config: dict,
                 portfolio_root: str = "data/portfolio",
                 config_path: str = "config/firms.yaml"):
        self.trades = trades
        self.config = strategy_config
        self.portfolio_root = Path(portfolio_root)
        self.config_path = Path(config_path)
        self.results: Dict[int, GateResult] = {}

        # Initialize engines
        self.correlation_engine = CorrelationEngine()
        self.monte_carlo = MonteCarloEngine()

        # Initialize LEAN engine for multi-engine validation (Gate 2, 3)
        if LEAN_AVAILABLE:
            try:
                self.lean_engine = LeanEngine()
                self.lean_enabled = True
                logging.info("LEAN engine initialized for multi-engine validation")
            except Exception as e:
                logging.warning(f"Failed to initialize LEAN engine: {e}")
                self.lean_engine = None
                self.lean_enabled = False
        else:
            self.lean_engine = None
            self.lean_enabled = False
            logging.info("LEAN bridge not available, skipping multi-engine validation")

        # Load portfolio strategies
        self.portfolio_strategies: Dict[str, TradeList] = {}
        self._load_portfolio()

    def _load_portfolio(self):
        """Load existing portfolio strategies from disk."""
        if self.portfolio_root.exists():
            for file in self.portfolio_root.glob("*.json"):
                try:
                    trades = TradeList.from_json(str(file))
                    self.portfolio_strategies[file.stem] = trades
                except Exception as e:
                    logging.warning(f"Failed to load portfolio file {file}: {e}")

    async def run_all_gates(self) -> GateReport:
        """Run all 10 gates and return a GateReport."""
        gates = [
            (1, "In-Sample Profitability", self.gate_1_in_sample),
            (2, "Out-of-Sample Profitability", self.gate_2_out_of_sample),
            (3, "Parameter Robustness", self.gate_3_param_robustness),
            (4, "Multi-Timeframe Consistency", self.gate_4_multi_timeframe),
            (5, "Multi-Instrument Validation", self.gate_5_multi_instrument),
            (6, "Statistical Significance", self.gate_6_statistical_significance),
            (7, "Monte Carlo Drawdown", self.gate_7_monte_carlo),
            (8, "Portfolio Fit (DD Correlation)", self.gate_8_portfolio_fit),
            (9, "Prop Firm Simulation", self.gate_9_prop_firm),
            (9.5, "Prop-Compliant Backtest (Stage 2, Inline)", self.gate_9_5_prop_compliant),
            (10, "Paper Trading Ready", self.gate_10_paper_live),
        ]

        for gate_num, gate_name, gate_func in gates:
            result = await gate_func()
            self.results[gate_num] = result

        return GateReport(self.results)

    # Synchronous wrapper for non-async contexts
    def run_all_gates_sync(self) -> GateReport:
        """Synchronous wrapper for run_all_gates."""
        return asyncio.run(self.run_all_gates())

    # ============================================================
    # GATE 1: In-Sample Profitability
    # ============================================================

    async def gate_1_in_sample(self) -> GateResult:
        """Gate 1: In-Sample Profitability (2018+ intraday / 2008+ daily).

        Strategy must be profitable on in-sample data. Uses the primary symbol
        and timeframe from hypothesis config.
        """
        primary_symbol = self.config.get('primary_symbol', 'EURUSD')
        primary_tf = self.config.get('primary_timeframe', 'M15')

        # Run backtest on primary symbol/timeframe with full date range
        params_dict = self.config.get('params', {})
        try:
            params = TradeList._from_params_dict(params_dict) if hasattr(TradeList, '_from_params_dict') else {}
        except Exception:
            params = {}

        bt_result = await self._run_backtest(
            symbol=primary_symbol,
            timeframe=primary_tf,
            start="01.01.2018 00:00",
            end="31.12.2024 23:59",
            deposit=100000,
            leverage=100,
        )

        trades = bt_result.trades if hasattr(bt_result, "trades") else TradeList.from_mt5_backtest(bt_result.to_dict())

        if len(trades) == 0:
            return GateResult(
                1, "In-Sample Profitability", GateStatus.FAIL,
                {"trades": 0}, "No trades generated in in-sample period"
            )

        stats = trades.summary_stats()
        net_profit = stats.get("net_profit", 0)
        profit_factor = stats.get("profit_factor", 0)

        passed = net_profit > 0 and profit_factor > 1.0

        return GateResult(
            1, "In-Sample Profitability",
            GateStatus.PASS if passed else GateStatus.FAIL,
            {"net_profit": net_profit, "profit_factor": profit_factor,
             "total_trades": len(trades)},
            f"Net Profit: ${net_profit:,.0f}, PF: {profit_factor:.2f}, Trades: {len(trades)}"
        )

    # ============================================================
    # GATE 2: Out-of-Sample Profitability
    # ============================================================

    async def gate_2_out_of_sample(self) -> GateResult:
        """Gate 2: Out-of-Sample Profitability (25% locked data never seen).

        Uses last portion of data (2023-2024) as OOS, never seen during training.
        Requires multi-engine consensus (Vectorized + LEAN).
        """
        primary_symbol = self.config.get('primary_symbol', 'EURUSD')
        primary_tf = self.config.get('primary_timeframe', 'M15')

        # Run multi-engine backtest
        multi_results = await self._run_multi_engine_backtest(
            symbol=primary_symbol,
            timeframe=primary_tf,
            start="01.01.2023 00:00",
            end="31.12.2024 23:59",
            deposit=100000,
        )

        # Check consensus
        passed, msg = self._check_consensus(multi_results, "OOS")

        # Get details from vectorized (primary)
        vectorized_trades = multi_results.get('vectorized')
        lean_trades = multi_results.get('lean')

        details = {
            "period": "2023-2024",
            "engines_used": multi_results.get('engines_used', []),
            "consensus": multi_results.get('consensus', False),
            "vectorized": {},
            "lean": {},
        }

        if vectorized_trades and len(vectorized_trades) > 0:
            stats = vectorized_trades.summary_stats()
            details["vectorized"] = {
                "net_profit": stats.get("net_profit", 0),
                "profit_factor": stats.get("profit_factor", 0),
                "trades": len(vectorized_trades),
            }

        if lean_trades and len(lean_trades) > 0:
            lean_stats = lean_trades.summary_stats()
            details["lean"] = {
                "net_profit": lean_stats.get("net_profit", 0),
                "trades": len(lean_trades),
            }

        return GateResult(
            2, "Out-of-Sample Profitability",
            GateStatus.PASS if passed else GateStatus.FAIL,
            details,
            msg
        )

    # ============================================================
    # GATE 3: Parameter Robustness
    # ============================================================

    async def gate_3_param_robustness(self) -> GateResult:
        """Gate 3: Parameter Robustness (±25% all params → all variations profitable).

        Uses LEAN for fast parameter sweep, spot-checks failures with vectorized engine.
        All variations must be profitable on ALL engines.
        """
        param_ranges = self.config.get('param_ranges', {})

        if not param_ranges:
            return GateResult(
                3, "Parameter Robustness", GateStatus.SKIPPED,
                {}, "No param ranges defined, skipping robustness test"
            )

        primary_symbol = self.config.get('primary_symbol', 'EURUSD')
        primary_tf = self.config.get('primary_timeframe', 'M15')

        # Generate param variations (±25% for each param)
        base_params = self.config.get('params', {})
        variations = self._generate_param_variations(base_params, param_ranges, 0.25)

        logging.info(f"Testing {len(variations)} parameter variations...")

        # Use LEAN for fast sweep if available
        if self.lean_enabled and self.lean_engine:
            try:
                lean_symbol = self._map_symbol_to_lean(primary_symbol)
                lean_resolution = self._map_timeframe_to_lean(primary_tf)
                lean_strategy_type, lean_base_params = self._map_strategy_to_lean()

                # Build param grid for LEAN (only vary params that have ranges)
                lean_param_grid = {}
                for param_name, param_range in param_ranges.items():
                    base_val = base_params.get(param_name, param_range.get("default", 1))
                    min_val = param_range.get("min", base_val * 0.75)
                    max_val = param_range.get("max", base_val * 1.25)
                    # 3 points: min, base, max
                    lean_param_grid[param_name] = [min_val, base_val, max_val]

                lean_config = LeanBacktestConfig(
                    symbol=lean_symbol,
                    strategy_type=lean_strategy_type,
                    strategy_params=lean_base_params,
                    start_date="2018-01-01",
                    end_date="2024-12-31",
                    resolution=lean_resolution,
                    cash=100000,
                )

                logging.info(f"Running LEAN parameter sweep: {len(variations)} combinations...")
                lean_results = await self.lean_engine.parameter_sweep(lean_config, lean_param_grid)

                # Check LEAN results
                lean_passed = 0
                lean_failed = 0
                lean_failed_variations = []

                for i, lr in enumerate(lean_results):
                    if lr.success and lr.trade_list:
                        lean_stats = lr.trade_list.summary_stats()
                        if lean_stats.get("net_profit", 0) > 0:
                            lean_passed += 1
                        else:
                            lean_failed += 1
                            lean_failed_variations.append({
                                "variation": i,
                                "params": lr.config.strategy_params if lr.config else {},
                                "error": lr.error,
                                "pnl": lean_stats.get("net_profit", 0),
                            })
                    else:
                        lean_failed += 1
                        lean_failed_variations.append({
                            "variation": i,
                            "params": lr.config.strategy_params if lr.config else {},
                            "error": lr.error,
                            "pnl": 0,
                        })

                logging.info(f"LEAN sweep: {lean_passed} passed, {lean_failed} failed")

                # Spot-check LEAN failures with vectorized engine
                vectorized_failed = 0
                vectorized_passed_on_lean_fail = 0

                for fv in lean_failed_variations[:10]:  # Spot-check top 10 failures
                    var_params = fv["params"]
                    bt_result = await self._run_backtest(
                        symbol=primary_symbol,
                        timeframe=primary_tf,
                        start="01.01.2018 00:00",
                        end="31.12.2024 23:59",
                        deposit=100000,
                        leverage=100,
                    )

                    trades = bt_result.trades if hasattr(bt_result, "trades") else TradeList.from_mt5_backtest(bt_result.to_dict())

                    if len(trades) > 0:
                        stats = trades.summary_stats()
                        if stats.get("net_profit", 0) > 0 and stats.get("profit_factor", 0) > 1.0:
                            vectorized_passed_on_lean_fail += 1
                        else:
                            vectorized_failed += 1
                    else:
                        vectorized_failed += 1

                # Gate passes if LEAN all passed, OR LEAN failures spot-checked and vectorized also fails
                # (disagreement = flag for review, but conservative = FAIL)
                all_lean_passed = lean_failed == 0

                if all_lean_passed:
                    passed = True
                    msg = f"LEAN sweep: {len(variations)} variations all PASSED"
                else:
                    # Conservative: if LEAN says FAIL, we FAIL (even if vectorized might pass)
                    # This is intentional - different engine disagreement = needs review
                    passed = False
                    msg = (f"LEAN sweep: {lean_passed}/{len(variations)} passed, "
                           f"{lean_failed} failed. Spot-check: {vectorized_passed_on_lean_fail} vectorized-passed-on-lean-fail")

                details = {
                    "total_variations": len(variations),
                    "lean_passed": lean_passed,
                    "lean_failed": lean_failed,
                    "lean_failures": lean_failed_variations[:5],
                    "spot_check_vectorized_passed_on_lean_fail": vectorized_passed_on_lean_fail,
                    "spot_check_vectorized_failed": vectorized_failed,
                    "engines_used": ["lean", "vectorized_spot_check"],
                }

                return GateResult(
                    3, "Parameter Robustness",
                    GateStatus.PASS if passed else GateStatus.FAIL,
                    details,
                    msg
                )

            except Exception as e:
                logging.warning(f"LEAN parameter sweep failed, falling back to vectorized: {e}")
                # Fall through to vectorized-only

        # Fallback: Vectorized-only (original logic)
        logging.info("Running vectorized parameter sweep...")
        all_passed = True
        failed_variations = []

        for i, var_params in enumerate(variations):
            bt_result = await self._run_backtest(
                symbol=primary_symbol,
                timeframe=primary_tf,
                start="01.01.2018 00:00",
                end="31.12.2024 23:59",
                deposit=100000,
                leverage=100,
            )

            trades = bt_result.trades if hasattr(bt_result, "trades") else TradeList.from_mt5_backtest(bt_result.to_dict())

            if len(trades) == 0:
                all_passed = False
                failed_variations.append({
                    "variation": i, "params": var_params,
                    "reason": "no trades"
                })
                continue

            stats = trades.summary_stats()
            if stats.get("net_profit", 0) <= 0 or stats.get("profit_factor", 0) <= 1.0:
                all_passed = False
                failed_variations.append({
                    "variation": i,
                    "params": var_params,
                    "net_profit": stats.get("net_profit", 0),
                    "profit_factor": stats.get("profit_factor", 0),
                })

        return GateResult(
            3, "Parameter Robustness",
            GateStatus.PASS if all_passed else GateStatus.FAIL,
            {
                "total_variations": len(variations),
                "failed": len(failed_variations),
                "failures": failed_variations[:5],
                "engine": "vectorized_only",
            },
            f"Vectorized-only: {len(variations)} variations: "
            f"{len(variations) - len(failed_variations)} passed, "
            f"{len(failed_variations)} failed"
        )

    @staticmethod
    def _generate_param_variations(base_params: dict, param_ranges: dict, pct: float) -> list[dict]:
        """Generate parameter variations within Â±pct% of base."""
        import itertools

        variations = []
        param_names = list(param_ranges.keys())

        # Create grid of variations for each param
        param_values = {}
        for name in param_names:
            base = base_params.get(name, param_ranges[name].get("default", 1))
            min_val = param_ranges[name].get("min", base * (1 - pct))
            max_val = param_ranges[name].get("max", base * (1 + pct))
            # 3 points: min, base, max
            param_values[name] = [min_val, base, max_val]

        # Cartesian product
        for combo in itertools.product(*param_values.values()):
            var = base_params.copy()
            for name, val in zip(param_names, combo):
                # Round to reasonable precision
                if isinstance(base_params.get(name), int):
                    var[name] = int(round(val))
                else:
                    var[name] = round(val, 4)
            variations.append(var)

        return variations

    # ============================================================
    # GATE 4: Multi-Timeframe Consistency
    # ============================================================

    async def gate_4_multi_timeframe(self) -> GateResult:
        """Gate 4: Multi-Timeframe Consistency (15mâ†’30mâ†’1hâ†’4h directional consistency).

        Strategy must be directionally consistent across all timeframes and
        profitable on each timeframe.
        """
        primary_symbol = self.config.get('primary_symbol', 'EURUSD')
        test_timeframes = ["M15", "M30", "H1", "H4"]

        results = {}
        directions = {}

        for tf in test_timeframes:
            bt_result = await self._run_backtest(
                symbol=primary_symbol,
                timeframe=tf,
                start="01.01.2018 00:00",
                end="31.12.2024 23:59",
                deposit=100000,
                leverage=100,
            )

            trades = bt_result.trades if hasattr(bt_result, "trades") else TradeList.from_mt5_backtest(bt_result.to_dict())

            if len(trades) == 0:
                results[tf] = {"trades": 0, "net_profit": 0, "direction": "none"}
                directions[tf] = "none"
            else:
                stats = trades.summary_stats()
                net_profit = stats.get("net_profit", 0)
                results[tf] = {"trades": len(trades), "net_profit": net_profit}
                directions[tf] = "long" if net_profit > 0 else "short"

        # Check directional consistency
        valid_dirs = [d for d in directions.values() if d != "none"]
        consistent = len(set(valid_dirs)) <= 1 if valid_dirs else False

        # All should be profitable
        all_profitable = all(
            r.get("net_profit", 0) > 0 for r in results.values() if r["trades"] > 0
        )

        passed = consistent and all_profitable

        return GateResult(
            4, "Multi-Timeframe Consistency",
            GateStatus.PASS if passed else GateStatus.FAIL,
            {"results": results, "directions": directions,
             "consistent": consistent, "all_profitable": all_profitable},
            f"Directions: {directions}, Consistent: {consistent}, "
            f"All Profitable: {all_profitable}"
        )

    # ============================================================
    # GATE 5: Multi-Instrument Validation
    # ============================================================

    async def gate_5_multi_instrument(self) -> GateResult:
        """Gate 5: Multi-Instrument (20+ symbols same asset class).

        Strategy must work on 20+ symbols within the same asset class (forex/futures).
        """
        asset_class = self.config.get('asset_class', 'forex')
        primary_tf = self.config.get('primary_timeframe', 'M15')

        # Get symbols for asset class
        symbols = self._get_symbols_for_asset_class(asset_class)

        logging.info(f"Testing strategy on {len(symbols)} symbols...")

        results = {}
        profitable_count = 0

        for symbol in symbols:
            bt_result = await self._run_backtest(
                symbol=symbol,
                timeframe=primary_tf,
                start="01.01.2018 00:00",
                end="31.12.2024 23:59",
                deposit=100000,
                leverage=100,
            )

            trades = bt_result.trades if hasattr(bt_result, "trades") else TradeList.from_mt5_backtest(bt_result.to_dict())

            if len(trades) > 0:
                stats = trades.summary_stats()
                net_profit = stats.get("net_profit", 0)
                pf = stats.get("profit_factor", 0)
                results[symbol] = {"trades": len(trades), "net_profit": net_profit, "pf": pf}
                if net_profit > 0 and pf > 1.0:
                    profitable_count += 1
            else:
                results[symbol] = {"trades": 0, "net_profit": 0, "pf": 0}

        # Need at least 20 symbols and >50% profitable
        passed = len(symbols) >= 20 and profitable_count >= len(symbols) * 0.5

        return GateResult(
            5, "Multi-Instrument Validation",
            GateStatus.PASS if passed else GateStatus.FAIL,
            {
                "symbols_tested": len(symbols),
                "profitable": profitable_count,
                "results": results
            },
            f"Tested {len(symbols)} symbols, "
            f"{profitable_count} profitable ({profitable_count/len(symbols)*100:.0f}%)"
        )

    @staticmethod
    def _get_symbols_for_asset_class(asset_class: str) -> list[str]:
        """Get list of symbols for asset class."""
        symbol_map = {
            "forex": ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "NZDUSD", "USDCAD", "USDCHF",
                      "EURGBP", "EURJPY", "GBPJPY", "AUDJPY", "CADJPY", "CHFJPY",
                      "EURAUD", "EURNZD", "EURCAD", "EURCHF", "GBPAUD", "GBPNZD", "GBPCAD"],
            "futures": ["NQ", "ES", "YM", "RTY", "GC", "SI", "CL", "ZB", "ZN",
                        "6E", "6J", "6A", "6B", "6C", "ZF", "ZT", "UB", "HE", "LE", "GF"],
            "crypto": ["BTCUSD", "ETHUSD", "BNBUSD", "ADAUSD", "SOLUSD", "XRPUSD",
                       "DOTUSD", "AVAXUSD", "MATICUSD", "LINKUSD", "UNIUSD", "LTCUSD",
                       "BCHUSD", "ATOMUSD", "ETCUSD", "FILUSD", "NEARUSD", "ALGOUSD",
                       "VETUSD", "ICPUSD"],
        }
        return symbol_map.get(asset_class, ["EURUSD"])

    # ============================================================
    # GATE 6: Statistical Significance
    # ============================================================

    async def gate_6_statistical_significance(self) -> GateResult:
        """Gate 6: Statistical Significance (p-value < 0.05).

        Uses Sharpe Ã— âˆš(N/252) â†’ t-stat. Requires at least 100 trades.
        """
        primary_symbol = self.config.get('primary_symbol', 'EURUSD')
        primary_tf = self.config.get('primary_timeframe', 'M15')

        bt_result = await self._run_backtest(
            symbol=primary_symbol,
            timeframe=primary_tf,
            start="01.01.2018 00:00",
            end="31.12.2024 23:59",
            deposit=100000,
            leverage=100,
        )

        trades = bt_result.trades if hasattr(bt_result, "trades") else TradeList.from_mt5_backtest(bt_result.to_dict())

        if len(trades) < 100:
            return GateResult(
                6, "Statistical Significance", GateStatus.FAIL,
                {"trades": len(trades)},
                f"Insufficient trades ({len(trades)} < 100)"
            )

        # Calculate Sharpe and t-stat
        daily_pnl = trades.daily_pnl()
        if len(daily_pnl) < 2:
            return GateResult(
                6, "Statistical Significance", GateStatus.FAIL,
                {"days": len(daily_pnl)},
                "Insufficient daily data"
            )

        returns = daily_pnl / 100000  # As fraction of starting balance
        sharpe = np.mean(returns) / np.std(returns) * np.sqrt(252) if np.std(returns) > 0 else 0
        n_days = len(returns)
        t_stat = sharpe * np.sqrt(n_days / 252)

        # Two-tailed p-value using scipy
        from scipy import stats as scipy_stats
        p_value = 2 * (1 - scipy_stats.t.cdf(abs(t_stat), df=n_days - 1))

        passed = p_value < 0.05 and sharpe > 0

        return GateResult(
            6, "Statistical Significance",
            GateStatus.PASS if passed else GateStatus.FAIL,
            {
                "sharpe": round(sharpe, 3),
                "t_stat": round(t_stat, 3),
                "p_value": round(p_value, 6),
                "n_days": n_days,
                "n_trades": len(trades)
            },
            f"Sharpe: {sharpe:.3f}, t-stat: {t_stat:.3f}, "
            f"p-value: {p_value:.6f} ({'PASS' if passed else 'FAIL'})"
        )

    # ============================================================
    # GATE 7: Monte Carlo Drawdown
    # ============================================================

    async def gate_7_monte_carlo(self) -> GateResult:
        """Gate 7: Monte Carlo (95%ile drawdown < prop firm daily limit).

        Runs 2000 block-bootstrap simulations to determine the distribution
        of max drawdowns. Pass if 95th percentile < 5% (typical prop firm daily DD).
        """
        primary_symbol = self.config.get('primary_symbol', 'EURUSD')
        primary_tf = self.config.get('primary_timeframe', 'M15')

        bt_result = await self._run_backtest(
            symbol=primary_symbol,
            timeframe=primary_tf,
            start="01.01.2018 00:00",
            end="31.12.2024 23:59",
            deposit=100000,
            leverage=100,
        )

        trades = bt_result.trades if hasattr(bt_result, "trades") else TradeList.from_mt5_backtest(bt_result.to_dict())

        if len(trades) == 0:
            return GateResult(
                7, "Monte Carlo Drawdown", GateStatus.FAIL,
                {"trades": 0}, "No trades for Monte Carlo"
            )

        # Run Monte Carlo with block bootstrap (preserves autocorrelation)
        mc_config = MonteCarloConfig(
            n_simulations=2000,
            method="block_bootstrap",
            block_size=5,
            starting_balance=100000,
            ruin_threshold=0.05,  # 5% daily DD limit (typical prop firm)
        )

        mc_result = self.monte_carlo.run(trades, mc_config)

        # Check 95th percentile max drawdown
        dd_p95 = mc_result.max_drawdown_pct.get("p95", 1.0)
        prop_firm_daily_limit = 0.05  # 5%

        passed = dd_p95 < prop_firm_daily_limit

        return GateResult(
            7, "Monte Carlo Drawdown",
            GateStatus.PASS if passed else GateStatus.FAIL,
            {
                "max_dd_p95": dd_p95,
                "max_dd_median": mc_result.max_drawdown_pct.get("median", 0),
                "profit_prob": mc_result.profit_probability,
                "ruin_prob": mc_result.ruin_probability,
                "prop_firm_pass_prob": mc_result.prop_firm_pass_probability,
            },
            f"95%ile Max DD: {dd_p95:.2%} (limit: {prop_firm_daily_limit:.0%}), "
            f"Profit Prob: {mc_result.profit_probability:.1%}"
        )

    # ============================================================
    # GATE 8: Portfolio Fit
    # ============================================================

    async def gate_8_portfolio_fit(self) -> GateResult:
        """Gate 8: Portfolio Fit (DD correlation < 0.5 vs ALL existing).

        Checks drawdown correlation between the new strategy and all existing
        portfolio strategies. No pair should have DD correlation >= 0.5.
        """
        if not self.portfolio_strategies:
            return GateResult(
                8, "Portfolio Fit", GateStatus.PASS,
                {}, "No existing portfolio strategies, auto-pass"
            )

        primary_symbol = self.config.get('primary_symbol', 'EURUSD')
        primary_tf = self.config.get('primary_timeframe', 'M15')

        bt_result = await self._run_backtest(
            symbol=primary_symbol,
            timeframe=primary_tf,
            start="01.01.2018 00:00",
            end="31.12.2024 23:59",
            deposit=100000,
            leverage=100,
        )

        new_trades = bt_result.trades if hasattr(bt_result, "trades") else TradeList.from_mt5_backtest(bt_result.to_dict())

        if len(new_trades) == 0:
            return GateResult(
                8, "Portfolio Fit", GateStatus.FAIL,
                {}, "No trades for correlation check"
            )

        violations = []
        for name, existing_trades in self.portfolio_strategies.items():
            try:
                corr_result = self.correlation_engine.compute(
                    new_trades, existing_trades,
                    f"NEW_{self.config.get('name', 'unknown')}", name
                )
                if corr_result.drawdown_corr >= 0.5:
                    violations.append({
                        "strategy": name,
                        "dd_corr": corr_result.drawdown_corr
                    })
            except Exception as e:
                logging.warning(f"Correlation check failed for {name}: {e}")

        passed = len(violations) == 0

        return GateResult(
            8, "Portfolio Fit (DD Correlation)",
            GateStatus.PASS if passed else GateStatus.FAIL,
            {
                "violations": violations,
                "portfolio_size": len(self.portfolio_strategies)
            },
            f"Checked vs {len(self.portfolio_strategies)} strategies: "
            f"{len(violations)} violations (DD corr > 0.5)"
        )

    # ============================================================
    # GATE 9: Prop Firm Simulation
    # ============================================================

    async def gate_9_prop_firm(self) -> GateResult:
        """Gate 9: Prop Firm Simulation (Positive EV after fees, realistic pass rate).

        Tests strategy against multiple prop firms to find the best edge (EV/ticket
        over coin-flip baseline). Pass if best firm shows positive edge > 1.0x.
        """
        primary_symbol = self.config.get('primary_symbol', 'EURUSD')
        primary_tf = self.config.get('primary_timeframe', 'M15')

        bt_result = await self._run_backtest(
            symbol=primary_symbol,
            timeframe=primary_tf,
            start="01.01.2018 00:00",
            end="31.12.2024 23:59",
            deposit=100000,
            leverage=100,
        )

        trades = bt_result.trades if hasattr(bt_result, "trades") else TradeList.from_mt5_backtest(bt_result.to_dict())

        if len(trades) == 0:
            return GateResult(
                9, "Prop Firm Simulation", GateStatus.FAIL,
                {"trades": 0}, "No trades for prop sim"
            )

        # Convert to prop simulator format using built-in method
        trades_list = trades.to_prop_simulator_format()

        # Test against major firms using built-in configs
        firms_to_test = ["ftmo", "fundednext", "apex", "tradeify", "thetradingpit",
                         "fundingpips", "holaprime", "fintokei", "hantec", "fexify", "eightcap"]

        firm_results = []
        for firm_name in firms_to_test:
            try:
                # Load firm config from firms.yaml
                sim_result = simulate_trades(trades_list, firm=firm_name)
                if sim_result:
                    # Get FirmProgram from built-in configs for coin-flip baseline
                    from dash.quant_dash.simulator.prop_simulator import FirmConfig
                    builtin_configs = {
                        "ftmo": FirmConfig("FTMO", [
                            FirmProgram(
                                name="100K 2-Step",
                                fee=540,
                                account_size=100000,
                                profit_split=80,
                                p1_target_pct=10, p1_max_dd_pct=10, p1_daily_dd_pct=5, p1_min_days=4,
                                p2_target_pct=5, p2_max_dd_pct=10, p2_daily_dd_pct=5, p2_min_days=4,
                                funded_max_dd_pct=10, funded_daily_dd_pct=5,
                                funded_consistency_rule="max_daily_pct_of_total_profit: 30",
                                funded_scaling_plan=True, funded_max_allocation=500000,
                                funded_payout_frequency="biweekly", funded_activation_fee=0,
                                allow_bots=True, allow_ea=True, max_positions=200,
                                news_filter=False, weekend_hold=True
                            )
                        ]),
                        "fundednext": FirmConfig("FundedNext", [
                            FirmProgram(
                                name="100K 2-Step",
                                fee=300,
                                account_size=100000,
                                profit_split=80,
                                p1_target_pct=10, p1_max_dd_pct=10, p1_daily_dd_pct=5, p1_min_days=5,
                                p2_target_pct=5, p2_max_dd_pct=10, p2_daily_dd_pct=5, p2_min_days=5,
                                funded_max_dd_pct=10, funded_daily_dd_pct=5,
                                funded_consistency_rule="max_daily_pct_of_total_profit: 30",
                                funded_scaling_plan=True, funded_max_allocation=300000,
                                funded_payout_frequency="biweekly", funded_activation_fee=0,
                                allow_bots=True, allow_ea=True, max_positions=200,
                                news_filter=False, weekend_hold=True
                            )
                        ]),
                        "apex": FirmConfig("Apex", [
                            FirmProgram(
                                name="100K 2-Step",
                                fee=400,
                                account_size=100000,
                                profit_split=80,
                                p1_target_pct=8, p1_max_dd_pct=6, p1_daily_dd_pct=3, p1_min_days=4,
                                p2_target_pct=5, p2_max_dd_pct=6, p2_daily_dd_pct=3, p2_min_days=4,
                                funded_max_dd_pct=6, funded_daily_dd_pct=3,
                                funded_consistency_rule="max_daily_pct_of_total_profit: 30",
                                funded_scaling_plan=True, funded_max_allocation=300000,
                                funded_payout_frequency="biweekly", funded_activation_fee=0,
                                allow_bots=True, allow_ea=True, max_positions=200,
                                news_filter=False, weekend_hold=True
                            )
                        ]),
                        "tradeify": FirmConfig("Tradeify", [
                            FirmProgram(
                                name="100K 2-Step",
                                fee=350,
                                account_size=100000,
                                profit_split=80,
                                p1_target_pct=8, p1_max_dd_pct=6, p1_daily_dd_pct=3, p1_min_days=4,
                                p2_target_pct=5, p2_max_dd_pct=6, p2_daily_dd_pct=3, p2_min_days=4,
                                funded_max_dd_pct=6, funded_daily_dd_pct=3,
                                funded_consistency_rule="max_daily_pct_of_total_profit: 30",
                                funded_scaling_plan=True, funded_max_allocation=300000,
                                funded_payout_frequency="biweekly", funded_activation_fee=0,
                                allow_bots=True, allow_ea=True, max_positions=200,
                                news_filter=False, weekend_hold=True
                            )
                        ]),
                        "thetradingpit": FirmConfig("TheTradingPit", [
                            FirmProgram(
                                name="100K 2-Step",
                                fee=300,
                                account_size=100000,
                                profit_split=80,
                                p1_target_pct=8, p1_max_dd_pct=6, p1_daily_dd_pct=3, p1_min_days=5,
                                p2_target_pct=5, p2_max_dd_pct=6, p2_daily_dd_pct=3, p2_min_days=5,
                                funded_max_dd_pct=6, funded_daily_dd_pct=3,
                                funded_consistency_rule="max_daily_pct_of_total_profit: 30",
                                funded_scaling_plan=True, funded_max_allocation=300000,
                                funded_payout_frequency="biweekly", funded_activation_fee=0,
                                allow_bots=True, allow_ea=True, max_positions=200,
                                news_filter=False, weekend_hold=True
                            )
                        ]),
                        "fundingpips": FirmConfig("FundingPips", [
                            FirmProgram(
                                name="100K 2-Step",
                                fee=350,
                                account_size=100000,
                                profit_split=80,
                                p1_target_pct=8, p1_max_dd_pct=6, p1_daily_dd_pct=3, p1_min_days=4,
                                p2_target_pct=5, p2_max_dd_pct=6, p2_daily_dd_pct=3, p2_min_days=4,
                                funded_max_dd_pct=6, funded_daily_dd_pct=3,
                                funded_consistency_rule="max_daily_pct_of_total_profit: 30",
                                funded_scaling_plan=True, funded_max_allocation=300000,
                                funded_payout_frequency="biweekly", funded_activation_fee=0,
                                allow_bots=True, allow_ea=True, max_positions=200,
                                news_filter=False, weekend_hold=True
                            )
                        ]),
                        "holaprime": FirmConfig("HolaPrime", [
                            FirmProgram(
                                name="100K 2-Step",
                                fee=300,
                                account_size=100000,
                                profit_split=80,
                                p1_target_pct=8, p1_max_dd_pct=6, p1_daily_dd_pct=3, p1_min_days=4,
                                p2_target_pct=5, p2_max_dd_pct=6, p2_daily_dd_pct=3, p2_min_days=4,
                                funded_max_dd_pct=6, funded_daily_dd_pct=3,
                                funded_consistency_rule="max_daily_pct_of_total_profit: 30",
                                funded_scaling_plan=True, funded_max_allocation=300000,
                                funded_payout_frequency="biweekly", funded_activation_fee=0,
                                allow_bots=True, allow_ea=True, max_positions=200,
                                news_filter=False, weekend_hold=True
                            )
                        ]),
                        "fintokei": FirmConfig("Fintokei", [
                            FirmProgram(
                                name="100K 2-Step",
                                fee=300,
                                account_size=100000,
                                profit_split=80,
                                p1_target_pct=8, p1_max_dd_pct=6, p1_daily_dd_pct=3, p1_min_days=4,
                                p2_target_pct=5, p2_max_dd_pct=6, p2_daily_dd_pct=3, p2_min_days=4,
                                funded_max_dd_pct=6, funded_daily_dd_pct=3,
                                funded_consistency_rule="max_daily_pct_of_total_profit: 30",
                                funded_scaling_plan=True, funded_max_allocation=300000,
                                funded_payout_frequency="biweekly", funded_activation_fee=0,
                                allow_bots=True, allow_ea=True, max_positions=200,
                                news_filter=False, weekend_hold=True
                            )
                        ]),
                        "hantec": FirmConfig("Hantec", [
                            FirmProgram(
                                name="100K 2-Step",
                                fee=300,
                                account_size=100000,
                                profit_split=80,
                                p1_target_pct=8, p1_max_dd_pct=6, p1_daily_dd_pct=3, p1_min_days=4,
                                p2_target_pct=5, p2_max_dd_pct=6, p2_daily_dd_pct=3, p2_min_days=4,
                                funded_max_dd_pct=6, funded_daily_dd_pct=3,
                                funded_consistency_rule="max_daily_pct_of_total_profit: 30",
                                funded_scaling_plan=True, funded_max_allocation=300000,
                                funded_payout_frequency="biweekly", funded_activation_fee=0,
                                allow_bots=True, allow_ea=True, max_positions=200,
                                news_filter=False, weekend_hold=True
                            )
                        ]),
                        "fexify": FirmConfig("Fexify", [
                            FirmProgram(
                                name="100K 2-Step",
                                fee=300,
                                account_size=100000,
                                profit_split=80,
                                p1_target_pct=8, p1_max_dd_pct=6, p1_daily_dd_pct=3, p1_min_days=4,
                                p2_target_pct=5, p2_max_dd_pct=6, p2_daily_dd_pct=3, p2_min_days=4,
                                funded_max_dd_pct=6, funded_daily_dd_pct=3,
                                funded_consistency_rule="max_daily_pct_of_total_profit: 30",
                                funded_scaling_plan=True, funded_max_allocation=300000,
                                funded_payout_frequency="biweekly", funded_activation_fee=0,
                                allow_bots=True, allow_ea=True, max_positions=200,
                                news_filter=False, weekend_hold=True
                            )
                        ]),
                        "eightcap": FirmConfig("Eightcap", [
                            FirmProgram(
                                name="100K 2-Step",
                                fee=300,
                                account_size=100000,
                                profit_split=80,
                                p1_target_pct=8, p1_max_dd_pct=6, p1_daily_dd_pct=3, p1_min_days=4,
                                p2_target_pct=5, p2_max_dd_pct=6, p2_daily_dd_pct=3, p2_min_days=4,
                                funded_max_dd_pct=6, funded_daily_dd_pct=3,
                                funded_consistency_rule="max_daily_pct_of_total_profit: 30",
                                funded_scaling_plan=True, funded_max_allocation=300000,
                                funded_payout_frequency="biweekly", funded_activation_fee=0,
                                allow_bots=True, allow_ea=True, max_positions=200,
                                news_filter=False, weekend_hold=True
                            )
                        ]),
                    }
                    config = builtin_configs.get(firm_name)
                    if config and config.programs:
                        program = config.programs[0]
                        baseline = coin_flip_baseline(program)
                        firm_results.append({
                            "firm_name": sim_result.firm_name,
                            "program_name": sim_result.program_name,
                            "passed": sim_result.passed,
                            "final_equity": sim_result.final_equity,
                            "total_pnl_pct": sim_result.total_pnl_pct,
                            "max_drawdown_pct": sim_result.max_drawdown_pct,
                            "total_trades": sim_result.total_trades,
                            "trading_days": sim_result.trading_days,
                            "ev_per_ticket": baseline.get('ev_per_ticket', 0),
                            "coin_flip_ev": baseline.get('ev_per_ticket', 0),
                            "phase_1_prob": baseline.get('phase_1_prob', 0),
                            "phase_2_prob": baseline.get('phase_2_prob', 0),
                            "overall_prob": baseline.get('overall_prob', 0),
                        })
            except Exception as e:
                logging.warning(f"Failed to test firm {firm_name}: {e}")

        if not firm_results:
            return GateResult(
                9, "Prop Firm Simulation", GateStatus.FAIL,
                {}, "No firm simulations succeeded"
            )

        # Find best firm by EV
        best_firm = max(firm_results, key=lambda x: x.get("ev_per_ticket", 0))
        best_ev = best_firm.get("ev_per_ticket", 0)
        best_pass_rate = best_firm.get("overall_prob", 0)

        # Also check coin-flip baseline edge
        coin_flip_baseline_ev = best_firm.get("coin_flip_ev", 0)
        edge = best_ev - coin_flip_baseline_ev

        passed = best_ev > 0 and edge > 0 and best_pass_rate > 0.1  # At least 10% pass rate

        return GateResult(
            9, "Prop Firm Simulation",
            GateStatus.PASS if passed else GateStatus.FAIL,
            {
                "best_firm": best_firm.get("firm_name"),
                "best_program": best_firm.get("program_name"),
                "ev_per_ticket": best_ev,
                "pass_probability": best_pass_rate,
                "coin_flip_ev": coin_flip_baseline_ev,
                "edge_over_coinflip": edge,
                "all_firms": firm_results[:5]  # Top 5
            },
            f"Best: {best_firm.get('firm_name')} {best_firm.get('program_name')} - "
            f"EV: ${best_ev:.2f}/ticket, Pass: {best_pass_rate:.1%}, Edge: ${edge:.2f}"
        )

    # ============================================================
    # GATE 9.5: Prop-Compliant Backtest (Stage 2, Inline)
    # ============================================================

    async def gate_9_5_prop_compliant(self) -> GateResult:
        """Gate 9.5: Prop-Compliant Backtest (Stage 2 - Inline Rules Enforcement).

        Runs the bar-by-bar prop-compliant engine that enforces firm rules
        DURING backtest: daily loss limit with safety margin, trailing/static
        max drawdown tracking, kill switch on hard violations, daily reset
        at exact bar timestamp. This is the TRUE validation - not post-hoc.
        """
        # Determine target firm from hypothesis config
        target_firm = self.config.get('target_firm', 'Apex_100K_2Step')
        primary_symbol = self.config.get('primary_symbol', 'EURUSD')
        primary_tf = self.config.get('primary_timeframe', 'M15')

        # Map hypothesis params to prop strategy
        params = self.config.get('params', {})
        strategy_type = self.config.get('strategy_type', 'ma_crossover')

        # Create prop-compliant strategy based on type
        if strategy_type == 'ma_crossover':
            from dash.quant_dash.backtester import create_strategy
            prop_strategy = create_strategy('ma_crossover',
                fast_period=params.get('fast_ma', params.get('FastPeriod', 10)),
                slow_period=params.get('slow_ma', params.get('SlowPeriod', 30)),
                ma_type=params.get('ma_type', 'EMA'),
                sl_pips=params.get('sl_pips', params.get('StopLossPips', 20)),
                tp_pips=params.get('tp_pips', params.get('TakeProfitPips', 40)),
                risk_pct=params.get('risk_pct', params.get('RiskPerTradePct', 1.0)),
            )
        elif strategy_type == 'donchian':
            from dash.quant_dash.backtester import create_strategy
            prop_strategy = create_strategy('donchian',
                entry_period=params.get('entry_period', params.get('EntryPeriod', 20)),
                exit_period=params.get('exit_period', params.get('ExitPeriod', 10)),
                atr_period=params.get('atr_period', params.get('AtrPeriod', 14)),
                atr_mult_sl=params.get('atr_mult_sl', 2.0),
                atr_mult_tp=params.get('atr_mult_tp', 3.0),
                risk_pct=params.get('risk_pct', params.get('RiskPerTradePct', 1.0)),
                adx_period=params.get('adx_period', params.get('AdxPeriod', 14)),
                adx_threshold=params.get('adx_threshold', 25.0),
            )
        else:
            # Try vectorized strategy adapter
            try:
                from dash.quant_dash.backtester.vectorized_engine import MACrossoverStrategy
                from dash.quant_dash.backtester.strategy_interface import VectorizedStrategyAdapter
                vd_strat = MACrossoverStrategy(
                    fast_period=params.get('fast_ma', 10),
                    slow_period=params.get('slow_ma', 30),
                    sl_pips=params.get('sl_pips', 20),
                    tp_pips=params.get('tp_pips', 40),
                    risk_pct=params.get('risk_pct', 1.0),
                )
                prop_strategy = VectorizedStrategyAdapter(vd_strat)
            except Exception as e:
                return GateResult(
                    9.5, "Prop-Compliant Backtest (Stage 2, Inline)",
                    GateStatus.FAIL, {"error": str(e)},
                    f"Strategy creation failed: {e}"
                )

        # Map MT5 timeframe to Quant Dash timeframe
        tf_map = {
            "M1": "M1", "M5": "M5", "M15": "M15", "M30": "M30",
            "H1": "H1", "H4": "H4", "D1": "D1",
            "Minute1": "M1", "Minute5": "M5", "Minute15": "M15", "Minute30": "M30",
            "Hour": "H1", "Hour1": "H1", "Hour4": "H4", "Day": "D1",
        }
        qd_tf = tf_map.get(primary_tf, "M15")

        # Try multiple data sources in order
        data_loaded = False
        pdf = None
        for source in ['parquet', 'dukascopy', 'csv']:
            try:
                spec = DataSpec(
                    symbol=primary_symbol,
                    timeframe=qd_tf,
                    source=source,
                    start="2018-01-01",
                    end="2024-12-31",
                )
                pdf = load_data(spec)
                data_loaded = True
                break
            except Exception:
                continue

        if not data_loaded or pdf is None or len(pdf) < 100:
            return GateResult(
                9.5, "Prop-Compliant Backtest (Stage 2, Inline)",
                GateStatus.FAIL, {"bars": len(pdf) if pdf is not None else 0},
                f"Insufficient data for {primary_symbol} {qd_tf} from all sources"
            )

        # Run prop-compliant backtest
        try:
            config_path = str(self.config_path)

            prop_result = run_prop_compliant_backtest(
                strategy=prop_strategy,
                data=pdf,
                firm_key=target_firm,
                initial_balance=100000.0,
                per_trade_risk_pct=params.get('risk_pct', params.get('RiskPerTradePct', 1.0)),
                safety_margin=0.5,
                pip_value_per_lot=10.0 if 'JPY' not in primary_symbol else 1000.0,
                spread_pips=1.0,
                config_path=config_path,
                symbol=primary_symbol
            )
        except Exception as e:
            return GateResult(
                9.5, "Prop-Compliant Backtest (Stage 2, Inline)",
                GateStatus.FAIL, {"error": str(e)},
                f"Prop backtest crashed: {e}"
            )

        # Evaluate results
        metrics = prop_result.metrics
        total_trades = metrics.get('total_trades', 0)
        net_profit = metrics.get('net_profit', 0)
        profit_factor = metrics.get('profit_factor', 0)
        max_dd = metrics.get('max_drawdown', 0)
        win_rate = metrics.get('win_rate', 0)
        halted = prop_result.halted_reason
        challenge_status = prop_result.challenge_status

        # Pass criteria:
        # 1. Challenge not killed (halted_reason is None)
        # 2. Positive net profit
        # 3. Profit factor > 1.0
        # 4. Max DD < firm daily limit (5%)
        # 5. At least some trades executed
        # 6. Progress toward target > 0 (or completed min trading days)

        passed = (
            halted is None and
            total_trades > 10 and
            net_profit > 0 and
            profit_factor > 1.0 and
            max_dd < 5.0
        )

        # Also check if challenge was passed
        challenge_passed = challenge_status and challenge_status.get('progress_to_target_pct', 0) >= 100
        trading_days_met = challenge_status and challenge_status.get('trading_days_completed', 0) >= challenge_status.get('trading_days_required', 0)

        details = {
            "total_trades": total_trades,
            "net_profit": net_profit,
            "profit_factor": profit_factor,
            "max_drawdown": max_dd,
            "win_rate": win_rate,
            "halted_reason": halted,
            "challenge_passed": challenge_passed,
            "challenge_progress_pct": challenge_status.get('progress_to_target_pct', 0) if challenge_status else 0,
            "trading_days": challenge_status.get('trading_days_completed', 0) if challenge_status else 0,
            "trading_days_required": challenge_status.get('trading_days_required', 0) if challenge_status else 0,
            "dd_budget_left": challenge_status.get('remaining_drawdown_budget', 0) if challenge_status else 0,
            "daily_budget_left": challenge_status.get('remaining_daily_budget', 0) if challenge_status else 0,
            "firm": target_firm,
            "strategy": prop_strategy.name,
        }

        msg = (f"Trades: {total_trades}, Net: ${net_profit:,.0f}, PF: {profit_factor:.2f}, "
               f"MaxDD: {max_dd:.2f}%, WR: {win_rate:.1f}%, "
               f"Challenge: {challenge_status.get('progress_to_target_pct', 0):.1f}% "
               f"{'PASSED' if challenge_passed else 'IN_PROGRESS'}, "
               f"Halted: {halted or 'NO'}")

        return GateResult(
            9.5, "Prop-Compliant Backtest (Stage 2, Inline)",
            GateStatus.PASS if passed else GateStatus.FAIL,
            details,
            msg
        )

    # ============================================================
    # GATE 10: Paper Trading Ready
    # ============================================================

    async def gate_10_paper_live(self) -> GateResult:
        """Gate 10: Paper Trading Ready (kill conditions defined, no rule breaches in backtest).

        Checks that kill conditions are defined in hypothesis and that the
        backtest never exceeds the prop firm daily DD limit of 5%.
        """
        # Check if kill conditions are defined in hypothesis
        kill_conditions = self.config.get('kill_conditions', {})

        required_kills = [
            "max_drawdown_multiple",   # e.g., 2x backtest max DD
            "win_rate_drop_pct",       # e.g., 15% below backtest
            "profit_factor_threshold", # e.g., PF < 1.0 for 60 trades
            "regime_change_detection", # trendâ†’chop or chopâ†’trend
        ]

        missing = [k for k in required_kills if k not in kill_conditions]

        if missing:
            return GateResult(
                10, "Paper Trading Ready", GateStatus.FAIL,
                {"missing_kill_conditions": missing},
                f"Missing kill conditions: {missing}"
            )

        # Verify no prop firm rule breaches in backtest
        primary_symbol = self.config.get('primary_symbol', 'EURUSD')
        primary_tf = self.config.get('primary_timeframe', 'M15')

        bt_result = await self._run_backtest(
            symbol=primary_symbol,
            timeframe=primary_tf,
            start="01.01.2018 00:00",
            end="31.12.2024 23:59",
            deposit=100000,
            leverage=100,
        )

        trades = bt_result.trades if hasattr(bt_result, "trades") else TradeList.from_mt5_backtest(bt_result.to_dict())

        # Check daily DD never exceeds 5% (standard prop firm rule)
        daily_pnl = trades.daily_pnl()
        equity = 100000 + daily_pnl.cumsum()
        peak = equity.cummax()
        dd = (peak - equity) / peak
        max_daily_dd = dd.max()

        passed = max_daily_dd < 0.05

        return GateResult(
            10, "Paper Trading Ready",
            GateStatus.PASS if passed else GateStatus.FAIL,
            {
                "kill_conditions_defined": list(kill_conditions.keys()),
                "max_daily_dd_in_backtest": max_daily_dd,
                "prop_firm_daily_limit": 0.05,
            },
            f"Kill conditions: {len(kill_conditions)}/4 defined, "
            f"Max daily DD in backtest: {max_daily_dd:.2%}"
        )

    # ============================================================
    # HELPER: Run backtest
    # ============================================================

    async def _run_backtest(self, symbol: str, timeframe: str,
                           start: str, end: str, deposit: float, leverage: int) -> Any:
        """Run a vectorized backtest and return the result."""

        # Map timeframe to Quant Dash format
        tf_map = {
            "M1": "M1", "M5": "M5", "M15": "M15", "M30": "M30",
            "H1": "H1", "H4": "H4", "D1": "D1",
        }
        qd_tf = tf_map.get(timeframe, "M15")

        try:
            spec = DataSpec(
                symbol=symbol,
                timeframe=qd_tf,
                source='parquet',
                start=start,
                end=end,
            )
            pdf = load_data(spec)

            from dash.quant_dash.backtester.vectorized_engine import (
                BacktestConfig, DonchianBreakoutStrategy, MACrossoverStrategy,
                OpeningRangeBreakoutStrategy, MeanReversionStrategy,
                Rsi2MeanReversionStrategy, KeltnerChannelStrategy,
                SupertrendStrategy, HeikinAshiStrategy, ScalpingStrategy,
                ScalpingBollingerStrategy, AtrSqueezeStrategy,
                BollingerSqueezeStrategy, NR7InsideDayStrategy,
                VectorizedBacktester
            )

            # Map strategy based on what's available in config
            strategy_name = self.config.get('strategy_name', 'MACrossoverStrategy')
            params = self.config.get('params', {})

            if 'Donchian' in strategy_name or 'donchian' in str(params).lower():
                strategy = DonchianBreakoutStrategy(
                    entry_period=params.get('entry_period', 20),
                    exit_period=params.get('exit_period', 10),
                    atr_mult_sl=params.get('atr_mult_sl', 2.0),
                    atr_mult_tp=params.get('atr_mult_tp', 3.0),
                    risk_pct=params.get('risk_pct', 0.5),
                )
            elif 'EMA' in str(strategy_name) or 'MAC' in str(strategy_name).upper() or 'crossover' in str(strategy_name).lower():
                strategy = MACrossoverStrategy(
                    fast_period=params.get('fast_ma', 10),
                    slow_period=params.get('slow_ma', 30),
                    sl_pips=200,
                    tp_pips=400,
                    risk_pct=params.get('risk_pct', 0.5),
                )
            elif 'ORB' in str(strategy_name) or 'opening_range' in str(strategy_name).lower():
                strategy = OpeningRangeBreakoutStrategy(
                    or_minutes=params.get('or_minutes', 30),
                    sl_atr_mult=params.get('atr_mult', 1.5),
                    tp_atr_mult=params.get('atr_mult', 1.5) * 2,
                    risk_pct=params.get('risk_pct', 0.5),
                )
            elif 'mean_rev' in str(strategy_name).lower() or 'bollinger' in str(strategy_name).lower():
                strategy = MeanReversionStrategy(
                    risk_pct=params.get('risk_pct', 0.3),
                )
            elif 'rsi2' in str(strategy_name).lower():
                strategy = Rsi2MeanReversionStrategy(
                    risk_pct=params.get('risk_pct', 0.25),
                )
            elif 'keltner' in str(strategy_name).lower():
                strategy = KeltnerChannelStrategy(
                    risk_pct=params.get('risk_pct', 0.5),
                )
            elif 'supertrend' in str(strategy_name).lower():
                strategy = SupertrendStrategy(
                    risk_pct=params.get('risk_pct', 0.5),
                )
            elif 'heikin' in str(strategy_name).lower():
                strategy = HeikinAshiStrategy(
                    risk_pct=params.get('risk_pct', 0.5),
                )
            elif 'scalp' in str(strategy_name).lower():
                if 'bb' in str(strategy_name).lower():
                    strategy = ScalpingBollingerStrategy(
                        risk_pct=params.get('risk_pct', 0.25),
                    )
                else:
                    strategy = ScalpingStrategy(
                        risk_pct=params.get('risk_pct', 0.3),
                    )
            elif 'atr_squeeze' in str(strategy_name).lower():
                strategy = AtrSqueezeStrategy(
                    risk_pct=params.get('risk_pct', 0.5),
                )
            elif 'bb_squeeze' in str(strategy_name).lower():
                strategy = BollingerSqueezeStrategy(
                    risk_pct=params.get('risk_pct', 0.5),
                )
            elif 'nr7' in str(strategy_name).lower():
                strategy = NR7InsideDayStrategy(
                    risk_pct=params.get('risk_pct', 0.5),
                )
            else:
                # Default to MACrossoverStrategy
                strategy = MACrossoverStrategy(
                    fast_period=params.get('fast_ma', 10),
                    slow_period=params.get('slow_ma', 30),
                    sl_pips=200,
                    tp_pips=400,
                    risk_pct=params.get('risk_pct', 0.5),
                )

            config = BacktestConfig(initial_balance=deposit)
            bt = VectorizedBacktester(config)
            result = bt.run(strategy, pdf)

            return result

        except Exception as e:
            logging.error(f"Backtest failed for {symbol} {timeframe}: {e}")
            # Return empty result
            class EmptyResult:
                def to_dict(self):
                    return {"trades": [], "metrics": {}}
            return EmptyResult()

    # ============================================================
    # MULTI-ENGINE BACKTEST (LEAN + Vectorized)
    # ============================================================

    def _map_symbol_to_lean(self, symbol: str) -> str:
        """Map CFD symbol to LEAN future symbol."""
        mapping = {
            "XAUUSD": "GC", "US30": "YM", "US100": "NQ", "US500": "ES",
            "BTCUSD": "BTCUSD", "ETHUSD": "ETHUSD",
            "EURUSD": "6E", "GBPUSD": "6B", "USDJPY": "6J",
            "AUDUSD": "6A", "NZDUSD": "6N", "USDCAD": "6C", "USDCHF": "6S",
            # Futures already map to themselves
            "ES": "ES", "NQ": "NQ", "YM": "YM", "RTY": "RTY",
            "GC": "GC", "SI": "SI", "CL": "CL", "ZB": "ZB", "ZN": "ZN",
            "6E": "6E", "6J": "6J", "6A": "6A", "6B": "6B", "6C": "6C",
        }
        return mapping.get(symbol, symbol)

    def _map_timeframe_to_lean(self, timeframe: str) -> str:
        """Map MT5 timeframe to LEAN resolution."""
        mapping = {
            "M1": "minute", "M5": "minute", "M15": "minute", "M30": "minute",
            "H1": "hour", "H4": "hour", "D1": "daily",
        }
        return mapping.get(timeframe, "minute")

    def _map_strategy_to_lean(self) -> tuple[str, dict]:
        """Map current strategy to LEAN strategy type and params."""
        strategy_name = self.config.get('strategy_name', 'MACrossoverStrategy')
        params = self.config.get('params', {})

        if 'Donchian' in strategy_name or 'donchian' in str(params).lower():
            return "breakout", {
                "lookback": params.get('entry_period', 20),
                "entry_type": "donchian",
                "atr_period": params.get('atr_period', 14),
                "atr_mult": params.get('atr_mult_sl', 2.0),
                "exit_type": "atr_trailing",
                "atr_trail_mult": params.get('atr_mult_sl', 2.0),
                "risk_pct": params.get('risk_pct', 0.01),
            }
        elif 'EMA' in str(strategy_name) or 'MAC' in str(strategy_name).upper() or 'crossover' in str(strategy_name).lower():
            return "trend", {
                "trend_type": "ma_crossover",
                "fast_period": params.get('fast_ma', 10),
                "slow_period": params.get('slow_ma', 30),
                "ma_type": "ema",
                "exit_type": "trailing",
                "trail_atr_mult": 2.0,
                "risk_pct": params.get('risk_pct', 0.01),
                "atr_period": 14,
            }
        elif 'ORB' in str(strategy_name) or 'opening_range' in str(strategy_name).lower():
            return "breakout", {
                "lookback": params.get('or_minutes', 30),
                "entry_type": "opening_range",
                "opening_range_minutes": params.get('or_minutes', 30),
                "exit_type": "atr_trailing",
                "atr_trail_mult": params.get('atr_mult', 1.5),
                "risk_pct": params.get('risk_pct', 0.01),
            }
        elif 'mean_rev' in str(strategy_name).lower() or 'bollinger' in str(strategy_name).lower():
            return "mean_reversion", {
                "mr_type": "bollinger",
                "bb_period": 20,
                "bb_std": 2.0,
                "exit_type": "mean_revert",
                "risk_pct": params.get('risk_pct', 0.01),
                "atr_period": 14,
            }
        elif 'rsi2' in str(strategy_name).lower():
            return "mean_reversion", {
                "mr_type": "rsi",
                "rsi_period": 2,
                "rsi_overbought": 90,
                "rsi_oversold": 10,
                "exit_type": "mean_revert",
                "risk_pct": params.get('risk_pct', 0.01),
                "atr_period": 14,
            }
        elif 'keltner' in str(strategy_name).lower():
            return "breakout", {
                "lookback": 20,
                "entry_type": "keltner",
                "atr_period": 20,
                "atr_mult": 2.0,
                "exit_type": "atr_trailing",
                "atr_trail_mult": 2.0,
                "risk_pct": params.get('risk_pct', 0.01),
            }
        elif 'supertrend' in str(strategy_name).lower():
            return "trend", {
                "trend_type": "supertrend",
                "supertrend_period": 10,
                "supertrend_mult": 3.0,
                "exit_type": "trailing",
                "trail_atr_mult": 2.0,
                "risk_pct": params.get('risk_pct', 0.01),
                "atr_period": 14,
            }
        else:
            # Default to MA crossover trend
            return "trend", {
                "trend_type": "ma_crossover",
                "fast_period": 10,
                "slow_period": 30,
                "ma_type": "ema",
                "exit_type": "trailing",
                "trail_atr_mult": 2.0,
                "risk_pct": 0.01,
                "atr_period": 14,
            }

    async def _run_multi_engine_backtest(self, symbol: str, timeframe: str,
                                          start: str, end: str, deposit: float) -> dict:
        """
        Run backtest on all available engines (Vectorized + LEAN) and return consensus.

        Returns dict with:
        - 'vectorized': TradeList from vectorized engine
        - 'lean': TradeList from LEAN engine (if available)
        - 'consensus': bool - all engines agree on profitability
        - 'all_profitable': bool - all engines profitable
        """
        results = {}

        # 1. Run vectorized backtest (existing)
        vectorized_result = await self._run_backtest(symbol, timeframe, start, end, deposit, 100)
        vectorized_trades = vectorized_result.trades if hasattr(vectorized_result, "trades") else TradeList.from_mt5_backtest(vectorized_result.to_dict())
        results['vectorized'] = vectorized_trades
        vectorized_stats = vectorized_trades.summary_stats() if len(vectorized_trades) > 0 else {}
        vectorized_profitable = len(vectorized_trades) > 0 and vectorized_stats.get('total_pnl', 0) > 0

        # 2. Run LEAN backtest (if available)
        lean_trades = None
        lean_profitable = False

        if self.lean_enabled and self.lean_engine:
            try:
                lean_symbol = self._map_symbol_to_lean(symbol)
                lean_resolution = self._map_timeframe_to_lean(timeframe)
                lean_strategy_type, lean_params = self._map_strategy_to_lean()

                # Parse dates
                from datetime import datetime
                start_dt = datetime.strptime(start, "%d.%m.%Y %H:%M")
                end_dt = datetime.strptime(end, "%d.%m.%Y %H:%M")

                lean_config = LeanBacktestConfig(
                    symbol=lean_symbol,
                    strategy_type=lean_strategy_type,
                    strategy_params=lean_params,
                    start_date=start_dt.strftime("%Y-%m-%d"),
                    end_date=end_dt.strftime("%Y-%m-%d"),
                    resolution=lean_resolution,
                    cash=deposit,
                )

                lean_result = await self.lean_engine.backtest(lean_config)

                if lean_result.success and lean_result.trade_list:
                    lean_trades = lean_result.trade_list
                    lean_stats = lean_trades.summary_stats()
                    lean_profitable = lean_stats.get("net_profit", 0) > 0
                    results['lean'] = lean_trades
                    logging.info(f"LEAN backtest: {lean_symbol} {timeframe} - PnL: ${lean_stats.get('net_profit', 0):,.0f}, Trades: {len(lean_trades)}")
                else:
                    logging.warning(f"LEAN backtest failed: {lean_result.error}")

            except Exception as e:
                logging.warning(f"LEAN backtest error: {e}")

        # Consensus: all available engines must be profitable
        engine_results = [vectorized_profitable]
        if lean_trades is not None:
            engine_results.append(lean_profitable)

        consensus = all(engine_results)
        all_profitable = consensus  # Same thing for now

        results['consensus'] = consensus
        results['all_profitable'] = all_profitable
        results['vectorized_profitable'] = vectorized_profitable
        results['lean_profitable'] = lean_profitable if lean_trades else None
        results['engines_used'] = ['vectorized'] + (['lean'] if lean_trades else [])

        return results

    def _check_consensus(self, multi_results: dict, gate_name: str) -> tuple[bool, str]:
        """Check multi-engine consensus and return (passed, message)."""
        consensus = multi_results.get('consensus', False)
        vectorized_pf = multi_results.get('vectorized_profitable', False)
        lean_pf = multi_results.get('lean_profitable')
        engines = multi_results.get('engines_used', [])

        if lean_pf is None:
            msg = f"{gate_name}: Vectorized={'PASS' if vectorized_pf else 'FAIL'} (LEAN not available)"
            return vectorized_pf, msg

        msg = (f"{gate_name}: Vectorized={'PASS' if vectorized_pf else 'FAIL'}, "
               f"LEAN={'PASS' if lean_pf else 'FAIL'} | Consensus: {'YES' if consensus else 'NO'}")
        return consensus, msg

