"""
Research Pipeline Orchestration — Loop 3: Idea → Code → Backtest → Gate → Deploy

This is the core research automation loop. It takes a hypothesis and runs it through
the full 10-criteria Strategy Development Gate, producing a deployable strategy
or a documented rejection.

Architecture:
    Hypothesis → CodeGen → Backtest (Vectorized + Event-Driven) → Gate Checks → Deploy

Gate Criteria (ALL must pass):
    1. In-Sample: Profitable 2018+ (intraday) / 2008+ (daily)
    2. Out-of-Sample: Profitable on 25% locked data (never seen)
    3. Param Robustness: ±25% all params → all variations profitable
    4. Multi-Timeframe: Directional consistency 15m→30m→1h→4h
    5. Multi-Instrument: Works on 20+ symbols same asset class
    6. Statistical Significance: P-value < 0.05 (Sharpe × √(N/252) → t-stat)
    7. Monte Carlo: 95%ile drawdown < prop firm daily limit
    8. Portfolio Fit: Drawdown correlation < 0.5 vs ALL existing
    9. Prop Firm Sim: Positive EV after fees, realistic pass rate
    9.5. Prop-Compliant Backtest: Stage 2 inline rules enforcement
    10. Paper → Live: Paper 30 days → small real → scale

Usage:
    python -m loops.research.pipeline --hypothesis "Breakout on EURUSD M15"
    python -m loops.research.pipeline --config research_config.yaml
    python -m loops.research.pipeline --generate --symbols EURUSD GBPUSD --families trend breakout
"""

import asyncio
import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, List
import yaml
import numpy as np
import pandas as pd

# Import our engines
import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "bridges" / "mt5"))
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "dash" / "quant_dash" / "core"))
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "dash" / "quant_dash" / "simulator"))
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "dash" / "quant_dash" / "backtester"))

from unified_backtest import UnifiedBacktester, StrategyParams, BacktestMode, BacktestResult
from trade_schema import TradeList
from correlation import CorrelationEngine
from monte_carlo import MonteCarloEngine, MonteCarloConfig

# Import the new modular gate validator and hypothesis generator
from loops.research.gate_validator import (
    GateValidator, GateResult, GateStatus, GateReport, Hypothesis as GateHypothesis
)
from loops.research.hypothesis_generator import HypothesisGenerator, create_donchian_breakout_hypothesis, create_ema_crossover_hypothesis, create_opening_range_breakout_hypothesis


# Re-export for backward compatibility
Hypothesis = GateHypothesis


@dataclass
class StrategyCard:
    """Strategy card with all backtest results and gate status."""
    name: str
    asset_class: str
    timeframe: str
    symbols: list[str]
    in_sample_trades: Any  # TradeList
    out_of_sample_trades: Any  # TradeList
    robustness_trades: dict = field(default_factory=dict)
    multi_tf_trades: dict = field(default_factory=dict)
    multi_inst_trades: dict = field(default_factory=dict)
    backtest_path: str = ""
    notes: str = ""

    # Gate results
    gates: list = field(default_factory=list)
    all_gates_passed: bool = False
    deploy_approved: bool = False
    kill_conditions: list = field(default_factory=list)

    def gate_summary(self) -> str:
        lines = [f"Strategy: {self.name} ({self.asset_class} {self.timeframe})"]
        for g in self.gates:
            status = "✅" if g.status == GateStatus.PASS else "❌"
            lines.append(f"  {status} Gate {g.gate_number}: {g.gate_name} - {g.message}")
        return "\n".join(lines)


@dataclass
class PipelineResult:
    """Complete result of running a hypothesis through the pipeline."""
    hypothesis: Hypothesis
    gate_results: list[GateResult] = field(default_factory=list)
    backtest_results: dict = field(default_factory=dict)
    final_verdict: str = "PENDING"
    deployed: bool = False
    completed_at: Optional[datetime] = None

    def all_gates_passed(self) -> bool:
        return all(g.status == GateStatus.PASS for g in self.gate_results)

    def to_dict(self) -> dict:
        return {
            "hypothesis": self.hypothesis.to_dict(),
            "gate_results": [g.to_dict() for g in self.gate_results],
            "backtest_results": self.backtest_results,
            "final_verdict": self.final_verdict,
            "deployed": self.deployed,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
        }


class ResearchPipeline:
    """
    Main research pipeline orchestrator.

    Runs a hypothesis through all 10 gate checks using:
    - GateValidator (modular 10-gate validation)
    - HypothesisGenerator (vault-driven hypothesis generation)
    - UnifiedBacktester (vectorized + event-driven backtesting)
    - CorrelationEngine (portfolio fit)
    - MonteCarloEngine (robustness)
    - PropSimulator (firm compatibility)
    """

    def __init__(
        self,
        data_root: str = "bridges/mt5/data/history",
        results_root: str = "data/backtests",
        portfolio_root: str = "data/portfolio",
        config_path: str = "config/firms.yaml",
    ):
        self.data_root = Path(data_root)
        self.results_root = Path(results_root)
        self.portfolio_root = Path(portfolio_root)
        self.config_path = Path(config_path)

        self.results_root.mkdir(parents=True, exist_ok=True)
        self.portfolio_root.mkdir(parents=True, exist_ok=True)

        # Initialize backtester
        self.backtester = UnifiedBacktester(
            history_dir=str(self.data_root),
            reports_dir=str(self.results_root / "backtests"),
            broker_data_dir=str(self.data_root / "broker_data"),
        )

        # Initialize engines for portfolio correlation
        self.correlation_engine = CorrelationEngine()
        self.monte_carlo = MonteCarloEngine()

        # Initialize new modular components
        self.hypothesis_generator = HypothesisGenerator()
        self.gate_validator = None  # Created per-hypothesis

    async def run_hypothesis(self, hypothesis: Hypothesis) -> PipelineResult:
        """Run a single hypothesis through the full pipeline."""
        result = PipelineResult(hypothesis=hypothesis)
        start_time = datetime.now()

        print(f"\n{'='*60}")
        print(f"RESEARCH PIPELINE: {hypothesis.name} ({hypothesis.id})")
        print(f"{'='*60}")
        print(f"Asset Class: {hypothesis.asset_class}")
        print(f"Symbols: {hypothesis.symbols}")
        print(f"Timeframe: {hypothesis.timeframe}")
        print(f"Entry: {hypothesis.entry_rule}")
        print(f"Exit: {hypothesis.exit_rule}")
        print(f"Stop: {hypothesis.stop_rule}")
        print(f"Sizing: {hypothesis.sizing_logic}")
        print(f"Params: {hypothesis.params}")

        # Create GateValidator with hypothesis config
        strategy_config = hypothesis.to_dict()
        self.gate_validator = GateValidator(
            trades=TradeList(),  # Will be populated during gates
            strategy_config=strategy_config,
            portfolio_root=str(self.portfolio_root),
            config_path=str(self.config_path),
        )

        # Run all gates via GateValidator
        print(f"\n--- Running All Gates via GateValidator ---")
        gate_report = await self.gate_validator.run_all_gates()

        # Convert GateValidator results to PipelineResult format
        for gate_num, gate_result in gate_report.results.items():
            result.gate_results.append(gate_result)
            status_icon = "✅" if gate_result.status == GateStatus.PASS else "❌"
            print(f"  {status_icon} Gate {gate_num}: {gate_result.gate_name} - {gate_result.message}")

            if gate_result.status == GateStatus.FAIL:
                print(f"  ❌ PIPELINE STOPPED at Gate {gate_num}")
                break

        # Final verdict
        if result.all_gates_passed():
            result.final_verdict = "APPROVED FOR DEPLOYMENT"
            print(f"\n✅ ALL GATES PASSED - {result.final_verdict}")
            # Save to portfolio
            await self._save_to_portfolio(hypothesis, result)
        else:
            result.final_verdict = "REJECTED"
            print(f"\n❌ PIPELINE FAILED - {result.final_verdict}")

        result.completed_at = datetime.now()
        total_time = (result.completed_at - start_time).total_seconds()

        print(f"\nTotal execution time: {total_time:.1f}s")

        # Save result
        await self._save_result(result)

        return result

    async def _save_to_portfolio(self, hypothesis: Hypothesis, result: PipelineResult):
        """Save approved strategy to portfolio directory."""
        try:
            portfolio_file = self.portfolio_root / f"{hypothesis.name}.json"
            # Save the hypothesis and gate results
            portfolio_data = {
                "hypothesis": hypothesis.to_dict(),
                "gate_results": [g.to_dict() for g in result.gate_results],
                "approved_at": datetime.now().isoformat(),
                "verdict": result.final_verdict,
            }
            portfolio_file.write_text(json.dumps(portfolio_data, indent=2))
            print(f"  💾 Saved to portfolio: {portfolio_file}")
        except Exception as e:
            print(f"  ⚠️ Failed to save to portfolio: {e}")

    async def _save_result(self, result: PipelineResult):
        """Save pipeline result to disk."""
        try:
            results_file = self.results_root / f"pipeline_{result.hypothesis.name}_{result.hypothesis.id}.json"
            results_file.write_text(json.dumps(result.to_dict(), indent=2))
        except Exception as e:
            print(f"  ⚠️ Failed to save result: {e}")

    # ============================================================
    # HYPOTHESIS GENERATION METHODS
    # ============================================================

    def generate_hypotheses(
        self,
        symbols: List[str],
        asset_class: str = "cfd",
        timeframe: str = "M15",
        families: List[str] = None,
        count_per_family: int = 5,
        regime_optimized: bool = True,
        exploratory_count: int = 20,
    ) -> List[Hypothesis]:
        """Generate comprehensive hypotheses using HypothesisGenerator."""
        if families is None:
            families = ['trend', 'breakout', 'mean_reversion']

        hypotheses = self.hypothesis_generator.generate_comprehensive(
            symbols=symbols,
            asset_class=asset_class,
            timeframe=timeframe,
            families=families,
            count_per_family=count_per_family,
            regime_optimized=regime_optimized,
        )

        # Add exploratory
        explore = self.hypothesis_generator.generate_exploratory(
            symbols=symbols,
            asset_class=asset_class,
            timeframe=timeframe,
            count=exploratory_count,
        )
        hypotheses.extend(explore)

        print(f"Generated {len(hypotheses)} hypotheses from {len(families)} families + {exploratory_count} exploratory")
        return hypotheses

    def generate_from_pattern(
        self,
        pattern_name: str,
        symbol: str,
        asset_class: str = "cfd",
        timeframe: str = "M15",
    ) -> Optional[Hypothesis]:
        """Generate a hypothesis from a verified pattern."""
        return self.hypothesis_generator.generate_from_pattern(
            pattern_name, symbol, asset_class, timeframe
        )

    def generate_from_regime(
        self,
        regime_name: str,
        symbol: str,
        asset_class: str = "cfd",
        timeframe: str = "M15",
    ) -> Optional[Hypothesis]:
        """Generate a regime-optimized hypothesis."""
        return self.hypothesis_generator.generate_from_regime(
            regime_name, symbol, asset_class, timeframe
        )

    async def run_batch(
        self,
        hypotheses: List[Hypothesis],
        max_concurrent: int = 3,
    ) -> List[PipelineResult]:
        """Run multiple hypotheses in parallel batches."""
        results = []

        for i in range(0, len(hypotheses), max_concurrent):
            batch = hypotheses[i:i + max_concurrent]
            print(f"\n{'='*60}")
            print(f"BATCH {i//max_concurrent + 1}: {len(batch)} hypotheses")
            print(f"{'='*60}")

            tasks = [self.run_hypothesis(hyp) for hyp in batch]
            batch_results = await asyncio.gather(*tasks, return_exceptions=True)

            for j, res in enumerate(batch_results):
                if isinstance(res, Exception):
                    print(f"  ❌ {batch[j].name} failed: {res}")
                    # Create failed result
                    failed_result = PipelineResult(
                        hypothesis=batch[j],
                        gate_results=[],
                        final_verdict="ERROR",
                        completed_at=datetime.now(),
                    )
                    results.append(failed_result)
                else:
                    results.append(res)

        # Summary
        passed = sum(1 for r in results if r.all_gates_passed())
        print(f"\n{'='*60}")
        print(f"BATCH SUMMARY: {passed}/{len(results)} passed")
        print(f"{'='*60}")
        for r in results:
            status = "✅" if r.all_gates_passed() else "❌"
            print(f"  {status} {r.hypothesis.name}: {r.final_verdict}")

        return results


# ============================================================
# CLI ENTRY POINT
# ============================================================

def main():
    """CLI entry point for research pipeline."""
    import argparse

    parser = argparse.ArgumentParser(description="Trishul Research Pipeline - Loop 3")
    subparsers = parser.add_subparsers(dest='command', help='Commands')

    # Run single hypothesis
    run_parser = subparsers.add_parser('run', help='Run a single hypothesis')
    run_parser.add_argument('--hypothesis', '-H', type=str, help='Hypothesis JSON file or name')
    run_parser.add_argument('--name', type=str, help='Strategy name')
    run_parser.add_argument('--symbol', default='EURUSD', help='Primary symbol')
    run_parser.add_argument('--asset-class', choices=['cfd', 'forex', 'futures', 'crypto'], default='cfd')
    run_parser.add_argument('--timeframe', default='M15', help='Timeframe')
    run_parser.add_argument('--entry', type=str, help='Entry rule')
    run_parser.add_argument('--exit', type=str, help='Exit rule')
    run_parser.add_argument('--stop', type=str, help='Stop rule')
    run_parser.add_argument('--sizing', type=str, help='Sizing logic')
    run_parser.add_argument('--params', type=str, help='Parameters as JSON')
    run_parser.add_argument('--target-firm', default='Apex_100K_2Step', help='Target firm')

    # Generate hypotheses
    gen_parser = subparsers.add_parser('generate', help='Generate hypotheses')
    gen_parser.add_argument('--symbols', nargs='+', default=['EURUSD', 'GBPUSD'], help='Symbols')
    gen_parser.add_argument('--asset-class', choices=['cfd', 'forex', 'futures', 'crypto'], default='cfd')
    gen_parser.add_argument('--timeframe', default='M15', help='Timeframe')
    gen_parser.add_argument('--families', nargs='+', default=['trend', 'breakout'], help='Strategy families')
    gen_parser.add_argument('--count-per-family', type=int, default=5, help='Count per family')
    gen_parser.add_argument('--exploratory', type=int, default=20, help='Exploratory count')
    gen_parser.add_argument('--no-regime', action='store_true', help='Skip regime-optimized')
    gen_parser.add_argument('--output', default='generated_hypotheses.json', help='Output file')

    # Batch run
    batch_parser = subparsers.add_parser('batch', help='Run batch from generated file')
    batch_parser.add_argument('--input', required=True, help='Input hypotheses JSON file')
    batch_parser.add_argument('--max-concurrent', type=int, default=3, help='Max concurrent runs')

    # From pattern
    pattern_parser = subparsers.add_parser('from-pattern', help='Generate from verified pattern')
    pattern_parser.add_argument('--pattern', required=True, help='Pattern name')
    pattern_parser.add_argument('--symbol', default='EURUSD', help='Symbol')
    pattern_parser.add_argument('--asset-class', choices=['cfd', 'forex', 'futures', 'crypto'], default='cfd')
    pattern_parser.add_argument('--timeframe', default='M15', help='Timeframe')
    pattern_parser.add_argument('--run', action='store_true', help='Run pipeline after generation')

    # From regime
    regime_parser = subparsers.add_parser('from-regime', help='Generate from regime')
    regime_parser.add_argument('--regime', required=True, help='Regime name')
    regime_parser.add_argument('--symbol', default='EURUSD', help='Symbol')
    regime_parser.add_argument('--asset-class', choices=['cfd', 'forex', 'futures', 'crypto'], default='cfd')
    regime_parser.add_argument('--timeframe', default='M15', help='Timeframe')
    regime_parser.add_argument('--run', action='store_true', help='Run pipeline after generation')

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return

    pipeline = ResearchPipeline()

    if args.command == 'run':
        # Build hypothesis from args
        hyp = Hypothesis(
            name=args.name or f"custom_{args.symbol}_{args.timeframe}",
            asset_class=args.asset_class,
            symbols=[args.symbol],
            timeframe=args.timeframe,
            entry_rule=args.entry or "Price breaks 20-period Donchian high/low",
            exit_rule=args.exit or "2R target or trailing stop",
            stop_rule=args.stop or "1.5× ATR(14) from entry",
            sizing_logic=args.sizing or "0.5% risk per trade, max 2 positions",
            params=json.loads(args.params) if args.params else {
                'EntryPeriod': 20,
                'ExitPeriod': 10,
                'AtrMultiplier': 1.5,
                'RiskPerTradePct': 0.5,
            },
            target_firm=args.target_firm,
            strategy_type='donchian',
        )

        asyncio.run(pipeline.run_hypothesis(hyp))

    elif args.command == 'generate':
        hyps = pipeline.generate_hypotheses(
            symbols=args.symbols,
            asset_class=args.asset_class,
            timeframe=args.timeframe,
            families=args.families,
            count_per_family=args.count_per_family,
            exploratory_count=args.exploratory,
            regime_optimized=not args.no_regime,
        )

        # Save to file
        output_data = [h.to_dict() for h in hyps]
        Path(args.output).write_text(json.dumps(output_data, indent=2))
        print(f"\nSaved {len(hyps)} hypotheses to {args.output}")

    elif args.command == 'batch':
        # Load hypotheses from file
        data = json.loads(Path(args.input).read_text())
        hyps = [Hypothesis(**h) for h in data]
        print(f"Loaded {len(hyps)} hypotheses from {args.input}")

        asyncio.run(pipeline.run_batch(hyps, max_concurrent=args.max_concurrent))

    elif args.command == 'from-pattern':
        hyp = pipeline.generate_from_pattern(
            args.pattern, args.symbol, args.asset_class, args.timeframe
        )
        if hyp:
            print(f"Generated: {hyp.name}")
            print(json.dumps(hyp.to_dict(), indent=2))

            if args.run:
                asyncio.run(pipeline.run_hypothesis(hyp))

    elif args.command == 'from-regime':
        hyp = pipeline.generate_from_regime(
            args.regime, args.symbol, args.asset_class, args.timeframe
        )
        if hyp:
            print(f"Generated: {hyp.name}")
            print(json.dumps(hyp.to_dict(), indent=2))

            if args.run:
                asyncio.run(pipeline.run_hypothesis(hyp))


if __name__ == "__main__":
    main()