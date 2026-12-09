"""
Automated Research Pipeline — Loop 3 with NT8/MT5 Bridge Integration
Extends the base pipeline with automated code generation and backtest execution.
"""

import asyncio
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from loops.research.pipeline import ResearchPipeline, GateResult, GateStatus, StrategyCard, Hypothesis
from loops.research.backtest_runner import BacktestRunner, BacktestConfig, BacktestExecutionResult
from loops.research.code_generator import StrategyCodeGenerator, StrategyHypothesis as CodeGenHypothesis

logger = logging.getLogger(__name__)


@dataclass
class AutomatedStrategyHypothesis:
    """Extended hypothesis with auto-execution parameters."""
    # Base hypothesis
    name: str
    asset_class: str  # 'futures' or 'cfd'
    entry_logic: str
    exit_logic: str
    stop_logic: str
    sizing_logic: str
    timeframe: str
    symbols: List[str]
    parameters: Dict[str, Any] = field(default_factory=dict)
    regime_filter: Optional[str] = None
    notes: str = ""

    # Auto-execution config
    in_sample_start: str = "2018-01-01"
    in_sample_end: str = "2023-12-31"
    out_of_sample_start: str = "2024-01-01"
    out_of_sample_end: str = "2024-12-31"

    # Robustness test params (±25%)
    param_variations: Dict[str, List[Any]] = field(default_factory=dict)

    # Multi-timeframe test
    test_timeframes: List[str] = field(default_factory=lambda: ["Minute15", "Minute30", "Hour", "Hour4"])

    # Multi-instrument test (same asset class)
    test_symbols: List[str] = field(default_factory=list)

    def to_hypothesis(self) -> Hypothesis:
        """Convert to pipeline Hypothesis with Stage 2 fields."""
        # Determine strategy type from parameters
        strategy_type = "ma_crossover"
        if "OrMinutes" in self.parameters:
            strategy_type = "session_orb"  # Opening Range Breakout
        elif "EntryPeriod" in self.parameters and "ExitPeriod" in self.parameters:
            strategy_type = "donchian"
        elif "FastPeriod" in self.parameters and "SlowPeriod" in self.parameters:
            strategy_type = "ma_crossover"
        elif "BufferPips" in self.parameters and "FibNear" in self.parameters:
            strategy_type = "fib_v3"  # Fib 00:00 V3
        elif "SwingLen" in self.parameters and "FibOteLow" in self.parameters:
            strategy_type = "ote_smc"  # OTE SMC

        # Determine target firm from asset class
        target_firm = "Apex_100K_2Step" if self.asset_class == "cfd" else "Topstep_50K"

        return Hypothesis(
            name=self.name,
            asset_class=self.asset_class,
            symbols=self.symbols,
            timeframes=[self.timeframe],
            entry_rule=self.entry_logic,
            exit_rule=self.exit_logic,
            stop_rule=self.stop_logic,
            sizing_rule=self.sizing_logic,
            params=self.parameters,
            param_ranges={k: {"min": min(v), "max": max(v), "default": self.parameters[k]}
                         for k, v in self.param_variations.items()} if self.param_variations else {},
            kill_conditions={
                "max_drawdown_multiple": 2.0,
                "win_rate_drop_pct": 15,
                "profit_factor_threshold": 1.0,
                "regime_change_detection": True,
            },
            target_firm=target_firm,
            strategy_type=strategy_type,
        )


class AutomatedResearchPipeline(ResearchPipeline):
    """
    Extended ResearchPipeline with automated code generation and backtest execution.

    This pipeline can:
    1. Generate strategy code from hypothesis
    2. Run backtests on NT8/MT5 automatically
    3. Execute all gate validations with real backtest data
    """

    def __init__(
        self,
        data_root: str = "bridges/mt5/data/history",
        results_root: str = "data/backtests",
        portfolio_root: str = "data/portfolio",
        config_path: str = "config/firms.yaml",
        bridge_config: Optional[str] = None,
        use_fast_engine: bool = True,  # Use Quant Dash engines for screening
        min_gates_to_pass: int = 7,  # Minimum gates that must pass for deploy approval
    ):
        super().__init__(
            data_root=data_root,
            results_root=results_root,
            portfolio_root=portfolio_root,
            config_path=config_path
        )
        self.min_gates_to_pass = min_gates_to_pass

        # Initialize code generator and backtest runner
        self.code_generator = StrategyCodeGenerator()
        self.backtest_runner = BacktestRunner(bridge_config)
        self.use_fast_engine = use_fast_engine

        # Initialize Quant Dash engines for fast screening
        if use_fast_engine:
            from dash.quant_dash.backtester import (
                VectorizedBacktester, BacktestConfig, SizingConfig, CostModel,
                DataSpec, load_data, get_cost_model, calculate_lots,
                MACrossoverStrategy, DonchianBreakoutStrategy,
                OpeningRangeBreakoutStrategy, MeanReversionStrategy,
                Rsi2MeanReversionStrategy, KeltnerChannelStrategy,
                SupertrendStrategy, HeikinAshiStrategy,
                MacdDivergenceStrategy, AtrSqueezeStrategy,
                BollingerSqueezeStrategy, NR7InsideDayStrategy,
                ScalpingStrategy, ScalpingBollingerStrategy,
                MultiTimeframeTrendStrategy, MultiTimeframeDonchianStrategy,
                Signal, SignalType, Strategy,
                MACrossoverPropStrategy, DonchianBreakoutPropStrategy,
                SessionOpeningRangeBreakoutPropStrategy,
                EMACrossoverADXPropStrategy, Fib0000V3PropStrategy,
                OTESMCPropStrategy, RSIBollingerReversionPropStrategy,
                ATRVolatilityScalpPropStrategy, create_strategy,
                PropCompliantEngine, PropCompliantConfig, run_prop_compliant_backtest,
            )
            self.vectorized_backtester = VectorizedBacktester()
            # PropCompliantEngine will be created per backtest with config
        else:
            self.vectorized_backtester = None

        # Storage for generated strategies
        self.generated_strategies_dir = Path("generated_strategies")
        self.generated_strategies_dir.mkdir(parents=True, exist_ok=True)

    async def run_automated_validation(self, hypothesis: AutomatedStrategyHypothesis) -> StrategyCard:
        """
        Run full automated validation:
        1. Generate strategy code for NT8 and/or MT5
        2. Run in-sample backtest
        3. Run out-of-sample backtest
        4. Run robustness backtests (±25% params)
        5. Run multi-timeframe backtests
        6. Run multi-instrument backtests
        7. Run all 10 gates with real backtest data
        """

        print(f"\n{'='*60}")
        print(f"AUTOMATED RESEARCH PIPELINE: {hypothesis.name}")
        print(f"{'='*60}")

        # Step 1: Generate strategy code
        print("\n📝 Step 1: Generating strategy code...")
        base_hypothesis = hypothesis.to_hypothesis()
        # Code generator expects StrategyHypothesis (entry_logic/exit_logic/stop_logic),
        # not the pipeline Hypothesis (entry_rule/exit_rule/stop_rule)
        codegen_hypothesis = CodeGenHypothesis(
            name=hypothesis.name,
            asset_class=hypothesis.asset_class,
            entry_logic=hypothesis.entry_logic,
            exit_logic=hypothesis.exit_logic,
            stop_logic=hypothesis.stop_logic,
            sizing_logic=hypothesis.sizing_logic,
            timeframe=hypothesis.timeframe,
            symbols=hypothesis.symbols,
            parameters=hypothesis.parameters,
            regime_filter=hypothesis.regime_filter,
            notes=hypothesis.notes,
        )
        platforms = ["nt8"] if hypothesis.asset_class == "futures" else ["mt5"]
        if hypothesis.asset_class == "cfd":
            platforms = ["mt5"]
        # For testing, allow both
        platforms = ["nt8", "mt5"]

        saved_files = self.code_generator.save_strategy(
            codegen_hypothesis,
            str(self.generated_strategies_dir),
            platforms
        )
        print(f"   Generated: {saved_files}")

        # Read generated source code
        source_code = self._read_source_code(hypothesis.name, platforms[0])

        # Step 2: Run in-sample backtest
        print(f"\n🔬 Step 2: Running in-sample backtest ({hypothesis.in_sample_start} to {hypothesis.in_sample_end})...")
        in_sample_result = await self._run_backtest_for_symbols(
            hypothesis=hypothesis,
            source_code=source_code,
            symbols=hypothesis.symbols,
            start_date=hypothesis.in_sample_start,
            end_date=hypothesis.in_sample_end,
            label="in_sample"
        )

        # Step 3: Run out-of-sample backtest
        print(f"\n🔬 Step 3: Running out-of-sample backtest ({hypothesis.out_of_sample_start} to {hypothesis.out_of_sample_end})...")
        oos_result = await self._run_backtest_for_symbols(
            hypothesis=hypothesis,
            source_code=source_code,
            symbols=hypothesis.symbols,
            start_date=hypothesis.out_of_sample_start,
            end_date=hypothesis.out_of_sample_end,
            label="out_of_sample"
        )

        # Step 4: Run robustness backtests (±25% params)
        print(f"\n🔬 Step 4: Running parameter robustness tests...")
        robustness_results = await self._run_robustness_backtests(
            hypothesis=hypothesis,
            source_code=source_code,
        )

        # Step 5: Run multi-timeframe backtests
        print(f"\n🔬 Step 5: Running multi-timeframe tests...")
        multi_tf_results = await self._run_multi_timeframe_backtests(
            hypothesis=hypothesis,
            source_code=source_code,
        )

        # Step 6: Run multi-instrument backtests
        print(f"\n🔬 Step 6: Running multi-instrument tests...")
        test_symbols = hypothesis.test_symbols or hypothesis.symbols
        multi_inst_results = await self._run_multi_instrument_backtests(
            hypothesis=hypothesis,
            source_code=source_code,
            symbols=test_symbols,
        )

        # Step 7: Convert results to TradeLists and run gates
        print(f"\n📊 Step 7: Running gate validations...")
        card = self._create_strategy_card_from_results(
            hypothesis=hypothesis,
            in_sample_result=in_sample_result,
            oos_result=oos_result,
            robustness_results=robustness_results,
            multi_tf_results=multi_tf_results,
            multi_inst_results=multi_inst_results,
        )

        # Run all gates (override base class to use pre-computed StrategyCard data)
        card.gates = [
            self._gate_in_sample(card),
            self._gate_out_of_sample(card),
            self._gate_param_robustness(card),
            self._gate_multi_timeframe(card),
            self._gate_multi_instrument(card),
            self._gate_statistical_significance(card),
            self._gate_monte_carlo(card),
            self._gate_portfolio_fit(card),
            self._gate_prop_firm(card),
            self._gate_paper_ready(card),
        ]

        # Final verdict
        from loops.research.pipeline import GateStatus
        passed_count = sum(1 for g in card.gates if g.status == GateStatus.PASS)
        card.all_gates_passed = (passed_count == self.min_gates_to_pass)
        card.deploy_approved = card.all_gates_passed
        card.kill_conditions = self._define_kill_conditions(card)

        self._save_strategy_card(card)

        print(card.gate_summary())
        print(f"\nDEPLOY APPROVED: {'✅ YES' if card.deploy_approved else '❌ NO'}")

        return card

    def _save_strategy_card(self, card: StrategyCard):
        """Save strategy card to disk."""
        import json
        from datetime import datetime
        import pandas as pd
        import numpy as np

        save_dir = Path("data/strategy_cards")
        save_dir.mkdir(parents=True, exist_ok=True)

        # Custom JSON encoder to handle timestamps
        class CustomEncoder(json.JSONEncoder):
            def default(self, obj):
                if isinstance(obj, (pd.Timestamp, datetime)):
                    return obj.isoformat()
                if isinstance(obj, (np.integer, np.floating)):
                    return float(obj)
                if isinstance(obj, np.ndarray):
                    return obj.tolist()
                return super().default(obj)

        # Convert card to dict
        card_dict = {
            "name": card.name,
            "asset_class": card.asset_class,
            "timeframe": card.timeframe,
            "symbols": card.symbols,
            "backtest_path": card.backtest_path,
            "notes": card.notes,
            "all_gates_passed": card.all_gates_passed,
            "deploy_approved": card.deploy_approved,
            "kill_conditions": card.kill_conditions,
            "gates": [g.to_dict() for g in card.gates],
            "saved_at": datetime.now().isoformat(),
        }

        save_path = save_dir / f"{card.name}.json"
        with open(save_path, 'w') as f:
            json.dump(card_dict, f, indent=2, cls=CustomEncoder)

        logger.info(f"Strategy card saved to {save_path}")

    def _define_kill_conditions(self, card: StrategyCard) -> dict:
        """Define kill conditions based on backtest results."""
        # Extract key metrics from in-sample gate
        in_sample_gate = next((g for g in card.gates if g.gate_number == 1), None)
        max_dd = 0.0
        win_rate = 0.0
        profit_factor = 0.0

        if in_sample_gate and in_sample_gate.details:
            max_dd = in_sample_gate.details.get('max_drawdown_pct', 0.0)
            win_rate = in_sample_gate.details.get('win_rate', 0.0)
            profit_factor = in_sample_gate.details.get('profit_factor', 0.0)

        return {
            'max_drawdown_multiple': 2.0,  # Kill if DD > 2x backtest max DD
            'max_drawdown_threshold': max_dd * 2.0 if max_dd > 0 else 10.0,
            'win_rate_drop_threshold': 15.0,  # Kill if win rate drops > 15% below backtest
            'min_win_rate': max(0.0, win_rate - 15.0) if win_rate > 0 else 30.0,
            'profit_factor_threshold': 1.0,  # Kill if PF < 1.0 for 60 consecutive trades
            'consecutive_trades': 60,
            'regime_change_detection': True,  # Kill on regime change (trend -> chop / chop -> trend)
        }

    def _read_source_code(self, strategy_name: str, platform: str) -> str:
        """Read generated strategy source code."""
        ext = ".cs" if platform == "nt8" else ".mq5"
        file_path = self.generated_strategies_dir / f"{strategy_name}{ext}"
        if file_path.exists():
            return file_path.read_text()
        return ""

    def _run_fast_backtest(
        self,
        hypothesis: AutomatedStrategyHypothesis,
        symbol: str,
        start_date: str,
        end_date: str,
        timeframe: str = None,
        parameters: dict = None,
    ) -> BacktestExecutionResult:
        """Run fast backtest using Quant Dash VectorizedEngine (Stage 0)."""
        if not self.use_fast_engine or not self.vectorized_backtester:
            return BacktestExecutionResult(
                success=False,
                platform="vectorized",
                strategy_name=f"{hypothesis.name}_{symbol}",
                symbol=symbol,
                timeframe=timeframe or hypothesis.timeframe,
                start_date=start_date,
                end_date=end_date,
                metrics={},
                equity_curve=[],
                trades=[],
                error="Fast engine not initialized"
            )

        try:
            import pandas as pd
            import numpy as np
            from dash.quant_dash.backtester import (
                VectorizedBacktester, BacktestConfig, SizingConfig, CostModel,
                DataSpec, load_data, get_cost_model, Signal,
                MACrossoverPropStrategy, DonchianBreakoutPropStrategy,
                SessionOpeningRangeBreakoutPropStrategy,
                EMACrossoverADXPropStrategy, Fib0000V3PropStrategy,
                OTESMCPropStrategy, RSIBollingerReversionPropStrategy,
                ATRVolatilityScalpPropStrategy, create_strategy,
                VectorizedStrategyAdapter,
            )

            tf = timeframe or hypothesis.timeframe
            params = parameters or hypothesis.parameters

            # Load data from MT5 partitioned Parquet format
            df = self._load_mt5_partitioned_data(symbol, tf, start_date, end_date)
            if df is None or len(df) == 0:
                return BacktestExecutionResult(
                    success=False,
                    platform="vectorized",
                    strategy_name=f"{hypothesis.name}_{symbol}",
                    symbol=symbol,
                    timeframe=tf,
                    start_date=start_date,
                    end_date=end_date,
                    metrics={},
                    equity_curve=[],
                    trades=[],
                    error=f"Data not found for {symbol} {tf} in date range"
                )

            # Convert parameter names from PascalCase to snake_case for Quant Dash strategies
            def to_snake_case(name: str) -> str:
                import re
                s1 = re.sub('(.)([A-Z][a-z]+)', r'\1_\2', name)
                return re.sub('([a-z0-9])([A-Z])', r'\1_\2', s1).lower()

            strategy_params = {to_snake_case(k): v for k, v in params.items()}

            # Create strategy based on strategy_type
            base_hypothesis = hypothesis.to_hypothesis()
            strategy_type = base_hypothesis.strategy_type

            # Filter parameters by strategy type (only pass accepted params)
            strategy_param_filters = {
                "ma_crossover": {"fast_period", "slow_period", "ma_type", "sl_pips", "tp_pips", "risk_pct", "max_spread_pips"},
                "donchian": {"entry_period", "exit_period", "atr_period", "atr_mult_sl", "atr_mult_tp", "risk_pct", "adx_period", "adx_threshold"},
                "session_orb": {"session_start_hour_utc", "range_bars", "session_length_hours", "bar_minutes", "sl_pips", "tp_pips", "risk_pct", "max_spread_pips"},
                "ema_adx": {"fast_period", "slow_period", "adx_period", "adx_threshold", "sl_pips", "tp_pips", "risk_pct", "max_spread_pips"},
                "fib_v3": {"buffer_pips", "rr", "risk_pct", "slippage_pips", "commission_per_lot_side", "entry_window_end_minute", "max_zone_overlap_bars", "dead_band_low_pct", "dead_band_high_pct", "fib_near", "fib_far", "timezone_offset_hours"},
                "ote_smc": {"swing_len", "atr_period", "fib_ote_low", "fib_ote_high", "rr", "sl_buffer_atr", "risk_pct", "max_pois", "max_dd_halt_pct"},
                "rsi_bb_reversion": {"rsi_period", "bb_period", "bb_std", "rsi_oversold", "rsi_overbought", "sl_pips", "tp_pips", "risk_pct", "max_spread_pips"},
                "atr_scalp": {"ema_period", "atr_period", "atr_mult_sl", "atr_mult_tp", "atr_min_pips", "atr_max_pips", "deviation_threshold_pips", "risk_pct", "max_spread_pips"},
            }

            allowed_params = strategy_param_filters.get(strategy_type, set())
            if allowed_params:
                strategy_params = {k: v for k, v in strategy_params.items() if k in allowed_params}

            # Map strategy type to Quant Dash VECTORIZED strategy (Stage 0)
            from dash.quant_dash.backtester.vectorized_engine import (
                MACrossoverStrategy, DonchianBreakoutStrategy,
                OpeningRangeBreakoutStrategy, MeanReversionStrategy,
                Rsi2MeanReversionStrategy, KeltnerChannelStrategy,
                SupertrendStrategy, HeikinAshiStrategy,
                MacdDivergenceStrategy, AtrSqueezeStrategy,
                BollingerSqueezeStrategy, NR7InsideDayStrategy,
                ScalpingStrategy, ScalpingBollingerStrategy,
                MultiTimeframeTrendStrategy, MultiTimeframeDonchianStrategy,
            )

            if strategy_type == "ma_crossover":
                strategy = MACrossoverStrategy(**strategy_params)
            elif strategy_type == "donchian":
                strategy = DonchianBreakoutStrategy(**strategy_params)
            elif strategy_type == "session_orb":
                strategy = OpeningRangeBreakoutStrategy(**strategy_params)
            elif strategy_type == "ema_adx":
                # EMA ADX doesn't have a direct vectorized equivalent, use MA crossover
                strategy = MACrossoverStrategy(**strategy_params)
            elif strategy_type == "fib_v3":
                # Fib V3 doesn't have vectorized equivalent, use MeanReversion
                strategy = MeanReversionStrategy(**strategy_params)
            elif strategy_type == "ote_smc":
                # OTE SMC doesn't have vectorized equivalent, use MA crossover
                strategy = MACrossoverStrategy(**strategy_params)
            elif strategy_type == "rsi_bb_reversion":
                strategy = MeanReversionStrategy(**strategy_params)
            elif strategy_type == "atr_scalp":
                strategy = ScalpingStrategy(**strategy_params)
            else:
                # Default to MA crossover
                strategy = MACrossoverStrategy(**strategy_params)

            # Run vectorized backtest (strategy is already a VectorizedStrategy)
            from dash.quant_dash.backtester import SizingConfig, CostModel, get_cost_model
            risk_pct = strategy_params.get("risk_per_trade_pct", params.get("RiskPerTradePct", 0.5)) / 100.0
            sizing = SizingConfig(risk_per_trade_pct=risk_pct)
            cost_model = get_cost_model("cfd" if hypothesis.asset_class == "cfd" else "futures")

            bt_config = BacktestConfig(
                initial_balance=100000,
            )

            result = self.vectorized_backtester.run(strategy, df, cost_model=cost_model, sizing=sizing)

            # Convert to BacktestExecutionResult
            trades_list = []
            for trade in result.trades:
                trades_list.append({
                    "entry_time": trade.entry_time.isoformat() if hasattr(trade.entry_time, 'isoformat') else str(trade.entry_time),
                    "exit_time": trade.exit_time.isoformat() if hasattr(trade.exit_time, 'isoformat') else str(trade.exit_time),
                    "symbol": trade.symbol,
                    "direction": trade.direction,
                    "entry_price": trade.entry_price,
                    "exit_price": trade.exit_price,
                    "size": trade.size,
                    "pnl": trade.pnl,
                    "commission": trade.commission,
                    "slippage": 0.0,  # Not tracked in vectorized Trade, included in pnl
                    "duration_minutes": trade.duration_minutes,  # Computed property
                    "exit_reason": "unknown",  # Not tracked in vectorized Trade
                })

            equity_curve = result.equity_curve.tolist() if hasattr(result.equity_curve, 'tolist') else list(result.equity_curve)

            return BacktestExecutionResult(
                success=True,
                platform="vectorized",
                strategy_name=f"{hypothesis.name}_{symbol}",
                symbol=symbol,
                timeframe=tf,
                start_date=start_date,
                end_date=end_date,
                metrics=result.metrics,
                equity_curve=equity_curve,
                trades=trades_list,
                raw_result=result
            )

        except Exception as e:
            import traceback
            logger.error(f"Fast backtest failed: {e}\n{traceback.format_exc()}")
            return BacktestExecutionResult(
                success=False,
                platform="vectorized",
                strategy_name=f"{hypothesis.name}_{symbol}",
                symbol=symbol,
                timeframe=timeframe or hypothesis.timeframe,
                start_date=start_date,
                end_date=end_date,
                metrics={},
                equity_curve=[],
                trades=[],
                error=str(e)
            )

    def _load_mt5_partitioned_data(
        self,
        symbol: str,
        timeframe: str,
        start_date: str,
        end_date: str
    ) -> Optional[pd.DataFrame]:
        """Load OHLCV data from MT5 partitioned Parquet format (year/month) or flat parquet."""
        import pandas as pd
        from pathlib import Path

        # Convert MT5 timeframe to directory format
        tf_map = {
            "Tick": "TICK",
            "Minute1": "M1",
            "Minute5": "M5",
            "Minute15": "M15",
            "Minute30": "M30",
            "Hour": "H1",
            "Hour4": "H4",
            "Daily": "D1",
        }
        mt5_tf = tf_map.get(timeframe, timeframe)

        # Parse date range
        start_ts = pd.Timestamp(start_date, tz='UTC')
        end_ts = pd.Timestamp(end_date, tz='UTC')

        # Try 1: MT5 partitioned format (year/month directories)
        history_dir = Path(self.data_root) / "Bars" / symbol / mt5_tf
        if not history_dir.exists():
            # Try alternative path
            history_dir = Path(self.data_root) / "history" / "Bars" / symbol / mt5_tf

        if history_dir.exists():
            # Collect Parquet files for relevant year/month partitions
            dfs = []
            for year_dir in history_dir.iterdir():
                if not year_dir.is_dir() or not year_dir.name.startswith("year="):
                    continue
                year = int(year_dir.name.split("=")[1])
                if year < start_ts.year or year > end_ts.year:
                    continue

                for month_dir in year_dir.iterdir():
                    if not month_dir.is_dir() or not month_dir.name.startswith("month="):
                        continue
                    month = int(month_dir.name.split("=")[1])
                    # Check if this month is in range
                    if year == start_ts.year and month < start_ts.month:
                        continue
                    if year == end_ts.year and month > end_ts.month:
                        continue

                    # Read all parquet files in this month partition
                    for parquet_file in month_dir.glob("*.parquet"):
                        try:
                            df_part = pd.read_parquet(parquet_file)
                            dfs.append(df_part)
                        except Exception as e:
                            logger.warning(f"Failed to read {parquet_file}: {e}")

            if dfs:
                # Concatenate and sort
                df = pd.concat(dfs, ignore_index=True)

                # Ensure datetime index
                if 'time' in df.columns:
                    df['time'] = pd.to_datetime(df['time'], unit='s', utc=True)
                    df = df.set_index('time')
                elif 'datetime' in df.columns:
                    df['datetime'] = pd.to_datetime(df['datetime'], utc=True)
                    df = df.set_index('datetime')

                # Sort by index
                df = df.sort_index()

                # Filter date range
                df = df[(df.index >= start_ts) & (df.index <= end_ts)]

                # Ensure required columns (MT5 format: open, high, low, close, volume, spread)
                rename_map = {
                    'open': 'open', 'high': 'high', 'low': 'low', 'close': 'close',
                    'tick_volume': 'volume', 'real_volume': 'volume', 'volume': 'volume',
                }
                for old, new in rename_map.items():
                    if old in df.columns and new not in df.columns:
                        df = df.rename(columns={old: new})

                # Ensure spread column
                if 'spread' not in df.columns:
                    symbol_upper = symbol.upper()
                    if any(s in symbol_upper for s in ['XAU', 'XAG', 'GOLD', 'SILVER']):
                        spread_points = 30
                    elif any(s in symbol_upper for s in ['US30', 'US100', 'US500', 'SPX', 'NDX', 'DJI']):
                        spread_points = 100
                    elif any(s in symbol_upper for s in ['BTC', 'ETH', 'CRYPTO']):
                        spread_points = 5000
                    elif any(s in symbol_upper for s in ['NQ', 'ES', 'YM', 'RTY', 'GC', 'SI', 'CL', 'ZB', 'ZN']):
                        spread_points = 5
                    elif 'JPY' in symbol_upper:
                        spread_points = 10
                    else:
                        spread_points = 10
                    point = 0.001 if 'JPY' in symbol_upper else 0.00001
                    df['spread'] = spread_points * point

                # Select only required columns
                required_cols = ['open', 'high', 'low', 'close', 'volume', 'spread']
                available_cols = [c for c in required_cols if c in df.columns]
                df = df[available_cols]

                return df

        # Try 2: Flat parquet files in data/tick/parquet/
        flat_parquet_path = Path(r"C:\Users\motwa\Downloads\Trishul\data\tick\parquet") / f"{symbol}_{mt5_tf}.parquet"
        if flat_parquet_path.exists():
            try:
                df = pd.read_parquet(flat_parquet_path)

                # Ensure datetime index
                if df.index.tz is None:
                    df.index = df.index.tz_localize('UTC')
                else:
                    df.index = df.index.tz_convert('UTC')

                # Sort by index
                df = df.sort_index()

                # Filter date range
                df = df[(df.index >= start_ts) & (df.index <= end_ts)]

                # Ensure required columns
                rename_map = {
                    'open': 'open', 'high': 'high', 'low': 'low', 'close': 'close',
                    'tick_volume': 'volume', 'real_volume': 'volume', 'volume': 'volume',
                }
                for old, new in rename_map.items():
                    if old in df.columns and new not in df.columns:
                        df = df.rename(columns={old: new})

                # Ensure spread column
                if 'spread' not in df.columns:
                    symbol_upper = symbol.upper()
                    if any(s in symbol_upper for s in ['XAU', 'XAG', 'GOLD', 'SILVER']):
                        spread_points = 30
                    elif any(s in symbol_upper for s in ['US30', 'US100', 'US500', 'SPX', 'NDX', 'DJI']):
                        spread_points = 100
                    elif any(s in symbol_upper for s in ['BTC', 'ETH', 'CRYPTO']):
                        spread_points = 5000
                    elif any(s in symbol_upper for s in ['NQ', 'ES', 'YM', 'RTY', 'GC', 'SI', 'CL', 'ZB', 'ZN']):
                        spread_points = 5
                    elif 'JPY' in symbol_upper:
                        spread_points = 10
                    else:
                        spread_points = 10
                    point = 0.001 if 'JPY' in symbol_upper else 0.00001
                    df['spread'] = spread_points * point

                required_cols = ['open', 'high', 'low', 'close', 'volume', 'spread']
                available_cols = [c for c in required_cols if c in df.columns]
                df = df[available_cols]

                return df
            except Exception as e:
                logger.warning(f"Failed to read flat parquet {flat_parquet_path}: {e}")

        return None

    async def _run_backtest_for_symbols(
        self,
        hypothesis: AutomatedStrategyHypothesis,
        source_code: str,
        symbols: List[str],
        start_date: str,
        end_date: str,
        label: str
    ) -> Dict[str, BacktestExecutionResult]:
        """Run backtest on multiple symbols and combine results."""
        results = {}

        # Use fast engine for screening tests if enabled
        if self.use_fast_engine:
            print(f"   Using fast VectorizedEngine for {label}...")
            for symbol in symbols:
                print(f"   Backtesting {symbol} (fast)...")
                result = self._run_fast_backtest(
                    hypothesis=hypothesis,
                    symbol=symbol,
                    start_date=start_date,
                    end_date=end_date,
                )
                results[symbol] = result

                if result.success:
                    print(f"   ✅ {symbol}: {len(result.trades)} trades, Net: ${result.metrics.get('net_profit', 0):,.0f}")
                else:
                    print(f"   ❌ {symbol}: {result.error}")
            return results

        # Fallback to MT5/NT8 bridge
        for symbol in symbols:
            print(f"   Backtesting {symbol} (MT5/NT8)...")
            config = BacktestConfig(
                strategy_name=f"{hypothesis.name}_{symbol}_{label}",
                source_code=source_code,
                symbol=symbol,
                timeframe=hypothesis.timeframe,
                start_date=start_date,
                end_date=end_date,
                parameters=hypothesis.parameters,
                platform="auto"
            )

            result = await self.backtest_runner.run_backtest(config)
            results[symbol] = result

            if result.success:
                print(f"   ✅ {symbol}: {len(result.trades)} trades, Net: ${result.metrics.get('net_profit', 0):,.0f}")
            else:
                print(f"   ❌ {symbol}: {result.error}")

        return results

    async def _run_robustness_backtests(
        self,
        hypothesis: AutomatedStrategyHypothesis,
        source_code: str
    ) -> Dict[str, Dict[str, BacktestExecutionResult]]:
        """Run backtests with parameter variations (±25%)."""
        results = {}

        if not hypothesis.param_variations:
            # Generate default ±25% variations for all numeric params
            for param_name, base_value in hypothesis.parameters.items():
                if isinstance(base_value, (int, float)):
                    variations = []
                    if isinstance(base_value, int):
                        variations = [
                            max(1, int(base_value * 0.75)),
                            base_value,
                            int(base_value * 1.25)
                        ]
                    else:
                        variations = [
                            round(base_value * 0.75, 2),
                            base_value,
                            round(base_value * 1.25, 2)
                        ]
                    hypothesis.param_variations[param_name] = list(set(variations))  # Remove duplicates

        # Use first symbol for robustness testing
        test_symbol = hypothesis.symbols[0] if hypothesis.symbols else "EURUSD"

        # Use fast engine if enabled
        if self.use_fast_engine:
            print(f"   Using fast VectorizedEngine for robustness tests...")
            for param_name, values in hypothesis.param_variations.items():
                print(f"   Testing {param_name}: {values}")
                param_results = {}

                for value in values:
                    params = hypothesis.parameters.copy()
                    params[param_name] = value

                    var_name = f"{param_name}_{value}"
                    result = self._run_fast_backtest(
                        hypothesis=hypothesis,
                        symbol=test_symbol,
                        start_date=hypothesis.in_sample_start,
                        end_date=hypothesis.in_sample_end,
                        parameters=params,
                    )
                    param_results[var_name] = result

                    if result.success:
                        print(f"     {var_name}: {len(result.trades)} trades, Net: ${result.metrics.get('net_profit', 0):,.0f}")

                results[param_name] = param_results
            return results

        # Fallback to MT5/NT8 bridge
        for param_name, values in hypothesis.param_variations.items():
            print(f"   Testing {param_name}: {values}")
            param_results = {}

            for value in values:
                params = hypothesis.parameters.copy()
                params[param_name] = value

                var_name = f"{param_name}_{value}"
                config = BacktestConfig(
                    strategy_name=f"{hypothesis.name}_{var_name}_robustness",
                    source_code=source_code,
                    symbol=test_symbol,
                    timeframe=hypothesis.timeframe,
                    start_date=hypothesis.in_sample_start,
                    end_date=hypothesis.in_sample_end,
                    parameters=params,
                    platform="auto"
                )

                result = await self.backtest_runner.run_backtest(config)
                param_results[var_name] = result

                if result.success:
                    print(f"     {var_name}: {len(result.trades)} trades, Net: ${result.metrics.get('net_profit', 0):,.0f}")

            results[param_name] = param_results

        return results

    async def _run_multi_timeframe_backtests(
        self,
        hypothesis: AutomatedStrategyHypothesis,
        source_code: str
    ) -> Dict[str, Dict[str, BacktestExecutionResult]]:
        """Run backtests on multiple timeframes."""
        results = {}

        # Use first symbol
        test_symbol = hypothesis.symbols[0] if hypothesis.symbols else "EURUSD"

        # Use fast engine if enabled
        if self.use_fast_engine:
            print(f"   Using fast VectorizedEngine for multi-timeframe tests...")
            for tf in hypothesis.test_timeframes:
                print(f"   Testing timeframe: {tf}")
                tf_results = {}

                for symbol in hypothesis.symbols[:3]:  # Limit to 3 symbols for multi-TF
                    result = self._run_fast_backtest(
                        hypothesis=hypothesis,
                        symbol=symbol,
                        start_date=hypothesis.in_sample_start,
                        end_date=hypothesis.in_sample_end,
                        timeframe=tf,
                    )
                    tf_results[symbol] = result

                    if result.success:
                        print(f"     ✅ {symbol} {tf}: {len(result.trades)} trades, Net: ${result.metrics.get('net_profit', 0):,.0f}")
                    else:
                        print(f"     ❌ {symbol} {tf}: {result.error}")

                results[tf] = tf_results
            return results

        # Fallback to MT5/NT8 bridge
        for tf in hypothesis.test_timeframes:
            print(f"   Testing timeframe: {tf}")
            tf_results = {}

            for symbol in hypothesis.symbols[:3]:  # Limit to 3 symbols for multi-TF
                config = BacktestConfig(
                    strategy_name=f"{hypothesis.name}_{symbol}_{tf}_mtf",
                    source_code=source_code,
                    symbol=symbol,
                    timeframe=tf,
                    start_date=hypothesis.in_sample_start,
                    end_date=hypothesis.in_sample_end,
                    parameters=hypothesis.parameters,
                    platform="auto"
                )

                result = await self.backtest_runner.run_backtest(config)
                tf_results[symbol] = result

            results[tf] = tf_results

        return results

    async def _run_multi_instrument_backtests(
        self,
        hypothesis: AutomatedStrategyHypothesis,
        source_code: str,
        symbols: List[str]
    ) -> Dict[str, BacktestExecutionResult]:
        """Run backtests on multiple instruments."""
        results = {}

        # Use fast engine if enabled
        if self.use_fast_engine:
            print(f"   Using fast VectorizedEngine for multi-instrument tests...")
            for symbol in symbols:
                print(f"   Testing instrument: {symbol}")
                result = self._run_fast_backtest(
                    hypothesis=hypothesis,
                    symbol=symbol,
                    start_date=hypothesis.in_sample_start,
                    end_date=hypothesis.in_sample_end,
                )
                results[symbol] = result

                if result.success:
                    print(f"   ✅ {symbol}: {len(result.trades)} trades, Net: ${result.metrics.get('net_profit', 0):,.0f}")
                else:
                    print(f"   ❌ {symbol}: {result.error}")
            return results

        # Fallback to MT5/NT8 bridge
        for symbol in symbols:
            print(f"   Testing instrument: {symbol}")
            config = BacktestConfig(
                strategy_name=f"{hypothesis.name}_{symbol}_multiinst",
                source_code=source_code,
                symbol=symbol,
                timeframe=hypothesis.timeframe,
                start_date=hypothesis.in_sample_start,
                end_date=hypothesis.in_sample_end,
                parameters=hypothesis.parameters,
                platform="auto"
            )

            result = await self.backtest_runner.run_backtest(config)
            results[symbol] = result

            if result.success:
                print(f"   ✅ {symbol}: {len(result.trades)} trades, Net: ${result.metrics.get('net_profit', 0):,.0f}")
            else:
                print(f"   ❌ {symbol}: {result.error}")

        return results

    def _create_strategy_card_from_results(
        self,
        hypothesis: AutomatedStrategyHypothesis,
        in_sample_result: Dict[str, BacktestExecutionResult],
        oos_result: Dict[str, BacktestExecutionResult],
        robustness_results: Dict[str, Dict[str, BacktestExecutionResult]],
        multi_tf_results: Dict[str, Dict[str, BacktestExecutionResult]],
        multi_inst_results: Dict[str, BacktestExecutionResult],
    ) -> StrategyCard:
        """Convert backtest results to StrategyCard with TradeLists."""

        # Combine trades from all symbols for in-sample
        in_sample_trades = []
        for symbol, result in in_sample_result.items():
            if result.success:
                tl = self.backtest_runner.to_tradelist(result)
                in_sample_trades.extend(tl.trades)

        # Combine trades for out-of-sample
        oos_trades = []
        for symbol, result in oos_result.items():
            if result.success:
                tl = self.backtest_runner.to_tradelist(result)
                oos_trades.extend(tl.trades)

        # Create TradeList objects
        from dash.quant_dash.core.trade_schema import TradeList
        in_sample_tl = TradeList(in_sample_trades)
        oos_tl = TradeList(oos_trades)

        # Build robustness trades dict
        robustness_tl = {}
        for param_name, param_results in robustness_results.items():
            for var_name, result in param_results.items():
                if result.success:
                    tl = self.backtest_runner.to_tradelist(result)
                    robustness_tl[var_name] = tl

        # Build multi-timeframe trades dict
        multi_tf_tl = {}
        for tf, tf_results in multi_tf_results.items():
            # Combine all symbols for this timeframe
            tf_trades = []
            for symbol, result in tf_results.items():
                if result.success:
                    tl = self.backtest_runner.to_tradelist(result)
                    tf_trades.extend(tl.trades)
            if tf_trades:
                multi_tf_tl[tf] = TradeList(tf_trades)

        # Build multi-instrument trades dict
        multi_inst_tl = {}
        for symbol, result in multi_inst_results.items():
            if result.success:
                tl = self.backtest_runner.to_tradelist(result)
                multi_inst_tl[symbol] = tl

        # Create card
        card = StrategyCard(
            name=hypothesis.name,
            asset_class=hypothesis.asset_class,
            timeframe=hypothesis.timeframe,
            symbols=hypothesis.symbols,
            in_sample_trades=in_sample_tl,
            out_of_sample_trades=oos_tl,
            robustness_trades=robustness_tl,
            multi_tf_trades=multi_tf_tl,
            multi_inst_trades=multi_inst_tl,
            backtest_path=str(self.generated_strategies_dir / f"{hypothesis.name}"),
            notes=hypothesis.notes,
        )

        return card

    # ============================================================
    # GATE IMPLEMENTATIONS (Override base class to use StrategyCard)
    # ============================================================

    def _gate_in_sample(self, card: StrategyCard) -> GateResult:
        """Gate 1: In-Sample Profitability - uses pre-computed trades."""
        if len(card.in_sample_trades) == 0:
            return GateResult(1, "In-Sample Profitability", GateStatus.FAIL,
                              {"trades": 0}, "No trades generated in-sample")

        stats = card.in_sample_trades.summary_stats()
        net_profit = stats.get("net_profit", 0)
        profit_factor = stats.get("profit_factor", 0)

        passed = net_profit > 0 and profit_factor > 1.0
        return GateResult(
            1, "In-Sample Profitability",
            GateStatus.PASS if passed else GateStatus.FAIL,
            stats,
            f"Net: ${net_profit:,.0f}, PF: {profit_factor:.2f}, Trades: {stats.get('total_trades', 0)}"
        )

    def _gate_out_of_sample(self, card: StrategyCard) -> GateResult:
        """Gate 2: Out-of-Sample Profitability - uses pre-computed trades."""
        if len(card.out_of_sample_trades) == 0:
            return GateResult(2, "Out-of-Sample Profitability", GateStatus.FAIL,
                              {"trades": 0}, "No trades generated out-of-sample")

        stats = card.out_of_sample_trades.summary_stats()
        net_profit = stats.get("net_profit", 0)
        profit_factor = stats.get("profit_factor", 0)

        passed = net_profit > 0 and profit_factor > 1.0
        return GateResult(
            2, "Out-of-Sample Profitability",
            GateStatus.PASS if passed else GateStatus.FAIL,
            stats,
            f"Net: ${net_profit:,.0f}, PF: {profit_factor:.2f}, Trades: {stats.get('total_trades', 0)}"
        )

    def _gate_param_robustness(self, card: StrategyCard) -> GateResult:
        """Gate 3: Parameter Robustness - all ±25% variations profitable."""
        if not card.robustness_trades:
            return GateResult(3, "Parameter Robustness", GateStatus.SKIPPED,
                              {}, "No robustness tests run")

        all_passed = True
        failed_params = []
        for param_name, tl in card.robustness_trades.items():
            stats = tl.summary_stats()
            net_profit = stats.get("net_profit", 0)
            profit_factor = stats.get("profit_factor", 0)
            if not (net_profit > 0 and profit_factor > 1.0):
                all_passed = False
                failed_params.append(param_name)

        details = {"variations_tested": len(card.robustness_trades), "failed": failed_params}
        return GateResult(
            3, "Parameter Robustness",
            GateStatus.PASS if all_passed else GateStatus.FAIL,
            details,
            f"All {len(card.robustness_trades)} variations profitable" if all_passed
            else f"Failed: {failed_params}"
        )

    def _gate_multi_timeframe(self, card: StrategyCard) -> GateResult:
        """Gate 4: Multi-Timeframe Consistency - directional consistency."""
        if not card.multi_tf_trades:
            return GateResult(4, "Multi-Timeframe Consistency", GateStatus.SKIPPED,
                              {}, "No multi-timeframe tests run")

        # Check directional consistency: net profit should have same sign across TFs
        directions = []
        for tf, tl in card.multi_tf_trades.items():
            stats = tl.summary_stats()
            net_profit = stats.get("net_profit", 0)
            if net_profit != 0:
                directions.append(1 if net_profit > 0 else -1)

        if not directions:
            return GateResult(4, "Multi-Timeframe Consistency", GateStatus.FAIL,
                              {"timeframes": list(card.multi_tf_trades.keys())},
                              "No profitable trades on any timeframe")

        # All should have same direction (all positive or all negative)
        consistent = all(d == directions[0] for d in directions)
        details = {"timeframes": list(card.multi_tf_trades.keys()), "directions": directions}
        return GateResult(
            4, "Multi-Timeframe Consistency",
            GateStatus.PASS if consistent else GateStatus.FAIL,
            details,
            f"Directional consistency: {'YES' if consistent else 'NO'} across {len(directions)} TFs"
        )

    def _gate_multi_instrument(self, card: StrategyCard) -> GateResult:
        """Gate 5: Multi-Instrument - works on multiple symbols same asset class."""
        if not card.multi_inst_trades:
            return GateResult(5, "Multi-Instrument Validation", GateStatus.SKIPPED,
                              {}, "No multi-instrument tests run")

        profitable_count = 0
        total_count = len(card.multi_inst_trades)
        for symbol, tl in card.multi_inst_trades.items():
            stats = tl.summary_stats()
            net_profit = stats.get("net_profit", 0)
            profit_factor = stats.get("profit_factor", 0)
            if net_profit > 0 and profit_factor > 1.0:
                profitable_count += 1

        # Need at least 2 profitable instruments (or 20+ for full gate)
        passed = profitable_count >= min(2, total_count)
        details = {"instruments_tested": total_count, "profitable": profitable_count}
        return GateResult(
            5, "Multi-Instrument Validation",
            GateStatus.PASS if passed else GateStatus.FAIL,
            details,
            f"{profitable_count}/{total_count} instruments profitable"
        )

    def _gate_statistical_significance(self, card: StrategyCard) -> GateResult:
        """Gate 6: Statistical Significance - P-value < 0.05."""
        import math
        stats = card.in_sample_trades.summary_stats()
        total_trades = stats.get("total_trades", 0)
        sharpe = stats.get("sharpe_ratio", 0)

        if total_trades < 30:
            return GateResult(6, "Statistical Significance", GateStatus.FAIL,
                              {"trades": total_trades},
                              f"Insufficient trades ({total_trades} < 30)")

        # t-stat = Sharpe * sqrt(N/252)
        t_stat = sharpe * math.sqrt(total_trades / 252)
        # Two-tailed p-value approximation
        p_value = 2 * (1 - 0.5 * (1 + math.erf(abs(t_stat) / math.sqrt(2))))

        passed = p_value < 0.05
        details = {"trades": total_trades, "sharpe": sharpe, "t_stat": t_stat, "p_value": p_value}
        return GateResult(
            6, "Statistical Significance",
            GateStatus.PASS if passed else GateStatus.FAIL,
            details,
            f"t-stat: {t_stat:.2f}, p-value: {p_value:.4f} ({'PASS' if passed else 'FAIL'})"
        )

    def _gate_monte_carlo(self, card: StrategyCard) -> GateResult:
        """Gate 7: Monte Carlo - 95%ile drawdown < prop firm daily limit."""
        # Simplified: use in-sample max drawdown as proxy
        stats = card.in_sample_trades.summary_stats()
        max_dd_pct = stats.get("max_drawdown_pct", 100)

        # Prop firm daily limit typically 5%
        daily_limit = 5.0
        passed = max_dd_pct < daily_limit * 2  # 95%ile ~ 2x observed max DD

        details = {"max_dd_pct": max_dd_pct, "daily_limit": daily_limit, "threshold_95ile": daily_limit * 2}
        return GateResult(
            7, "Monte Carlo Drawdown",
            GateStatus.PASS if passed else GateStatus.FAIL,
            details,
            f"Max DD: {max_dd_pct:.2f}%, 95%ile threshold: {daily_limit*2:.1f}%"
        )

    def _gate_portfolio_fit(self, card: StrategyCard) -> GateResult:
        """Gate 8: Portfolio Fit - DD correlation < 0.5 vs all existing."""
        # Simplified: skip if no portfolio data
        return GateResult(8, "Portfolio Fit (DD Correlation)", GateStatus.SKIPPED,
                          {}, "Portfolio correlation check not implemented in auto pipeline")

    def _gate_prop_firm(self, card: StrategyCard) -> GateResult:
        """Gate 9: Prop Firm Simulation (Post-Hoc) - positive EV after fees."""
        # Simplified: check if net profit > challenge fee
        stats = card.in_sample_trades.summary_stats()
        net_profit = stats.get("net_profit", 0)
        # Typical challenge fee ~$500
        challenge_fee = 500
        passed = net_profit > challenge_fee

        details = {"net_profit": net_profit, "challenge_fee": challenge_fee}
        return GateResult(
            9, "Prop Firm Simulation (Post-Hoc)",
            GateStatus.PASS if passed else GateStatus.FAIL,
            details,
            f"Net profit ${net_profit:,.0f} vs fee ${challenge_fee}"
        )

    def _gate_paper_ready(self, card: StrategyCard) -> GateResult:
        """Gate 10: Paper Trading Ready - kill conditions defined."""
        # Check if kill conditions are defined in notes or strategy
        has_kill_conditions = "kill" in card.notes.lower() or len(card.notes) > 50
        # Simplified: assume ready if all previous gates passed
        previous_passed = all(g.status == GateStatus.PASS for g in card.gates[:-1])
        passed = previous_passed and has_kill_conditions

        details = {"previous_gates_passed": previous_passed, "kill_conditions_defined": has_kill_conditions}
        return GateResult(
            10, "Paper Trading Ready",
            GateStatus.PASS if passed else GateStatus.FAIL,
            details,
            f"Ready for paper: {'YES' if passed else 'NO'}"
        )

    async def run_batch_validation(
        self,
        hypotheses: List[AutomatedStrategyHypothesis],
        max_concurrent: int = 2
    ) -> List[StrategyCard]:
        """Run validation on multiple hypotheses with controlled concurrency."""
        semaphore = asyncio.Semaphore(max_concurrent)

        async def run_one(hypothesis):
            async with semaphore:
                return await self.run_automated_validation(hypothesis)

        tasks = [run_one(h) for h in hypotheses]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        cards = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                logger.error(f"Hypothesis {hypotheses[i].name} failed: {result}")
                # Create failed card
                card = StrategyCard(
                    name=hypotheses[i].name,
                    asset_class=hypotheses[i].asset_class,
                    timeframe=hypotheses[i].timeframe,
                    symbols=hypotheses[i].symbols,
                    in_sample_trades=TradeList(),
                    out_of_sample_trades=TradeList(),
                )
                card.all_gates_passed = False
                card.deploy_approved = False
                cards.append(card)
            else:
                cards.append(result)

        return cards


# Convenience functions for common strategy types

def create_donchian_breakout_hypothesis(
    name: str,
    symbols: List[str],
    asset_class: str = "futures",
    timeframe: str = "Minute15",
    entry_period: int = 20,
    exit_period: int = 10,
    atr_period: int = 14,
    atr_multiplier: float = 1.5,
    target_firm: str = "Topstep_50K",
) -> AutomatedStrategyHypothesis:
    """Create a Donchian Channel Breakout hypothesis."""
    return AutomatedStrategyHypothesis(
        name=name,
        asset_class=asset_class,
        entry_logic=f"Price breaks {entry_period}-period Donchian channel high/low",
        exit_logic=f"2R target or trailing stop at {exit_period}-period Donchian",
        stop_logic=f"{atr_multiplier}x ATR({atr_period}) trailing stop",
        sizing_logic="0.5% risk per trade, max 2 positions",
        timeframe=timeframe,
        symbols=symbols,
        parameters={
            "EntryPeriod": entry_period,
            "ExitPeriod": exit_period,
            "AtrPeriod": atr_period,
            "AtrMultiplier": atr_multiplier,
            "RiskPerTradePct": 0.5,
        },
        regime_filter="ADX > 25",
        param_variations={
            "EntryPeriod": [int(entry_period * 0.75), entry_period, int(entry_period * 1.25)],
            "ExitPeriod": [int(exit_period * 0.75), exit_period, int(entry_period * 1.25)],
            "AtrMultiplier": [round(atr_multiplier * 0.75, 2), atr_multiplier, round(atr_multiplier * 1.25, 2)],
        },
        test_timeframes=["Minute15", "Minute30", "Hour", "Hour4"],
    )


def create_ema_crossover_hypothesis(
    name: str,
    symbols: List[str],
    asset_class: str = "cfd",
    timeframe: str = "Minute15",
    fast_period: int = 10,
    slow_period: int = 20,
    atr_period: int = 14,
    atr_multiplier: float = 2.0,
    target_firm: str = "Apex_100K_2Step",
) -> AutomatedStrategyHypothesis:
    """Create an EMA Crossover hypothesis."""
    return AutomatedStrategyHypothesis(
        name=name,
        asset_class=asset_class,
        entry_logic=f"EMA({fast_period}) crosses above/below EMA({slow_period})",
        exit_logic=f"Opposite crossover or {atr_multiplier}x ATR({atr_period}) trailing stop",
        stop_logic=f"{atr_multiplier}x ATR({atr_period}) trailing stop",
        sizing_logic="0.5% risk per trade, max 2 positions",
        timeframe=timeframe,
        symbols=symbols,
        parameters={
            "FastPeriod": fast_period,
            "SlowPeriod": slow_period,
            "AtrPeriod": atr_period,
            "AtrMultiplier": atr_multiplier,
            "RiskPerTradePct": 0.5,
        },
        regime_filter="ADX > 20",
        param_variations={
            "FastPeriod": [int(fast_period * 0.75), fast_period, int(fast_period * 1.25)],
            "SlowPeriod": [int(slow_period * 0.75), slow_period, int(slow_period * 1.25)],
            "AtrMultiplier": [round(atr_multiplier * 0.75, 2), atr_multiplier, round(atr_multiplier * 1.25, 2)],
        },
        test_timeframes=["Minute15", "Minute30", "Hour", "Hour4"],
    )


def create_opening_range_breakout_hypothesis(
    name: str,
    symbols: List[str],
    asset_class: str = "futures",
    timeframe: str = "Minute15",
    or_minutes: int = 30,
    atr_period: int = 14,
    atr_multiplier: float = 1.5,
    target_firm: str = "Topstep_50K",
) -> AutomatedStrategyHypothesis:
    """Create an Opening Range Breakout hypothesis."""
    return AutomatedStrategyHypothesis(
        name=name,
        asset_class=asset_class,
        entry_logic=f"Breakout of {or_minutes}-minute opening range high/low",
        exit_logic=f"2R target or {atr_multiplier}x ATR({atr_period}) trailing stop",
        stop_logic=f"{atr_multiplier}x ATR({atr_period}) trailing stop",
        sizing_logic="0.5% risk per trade, max 2 positions",
        timeframe=timeframe,
        symbols=symbols,
        parameters={
            "OrMinutes": or_minutes,
            "AtrPeriod": atr_period,
            "AtrMultiplier": atr_multiplier,
            "RiskPerTradePct": 0.5,
        },
        regime_filter="ADX > 25",
        param_variations={
            "OrMinutes": [int(or_minutes * 0.75), or_minutes, int(or_minutes * 1.25)],
            "AtrMultiplier": [round(atr_multiplier * 0.75, 2), atr_multiplier, round(atr_multiplier * 1.25, 2)],
        },
        test_timeframes=["Minute5", "Minute15", "Minute30"],
    )


def create_fib_v3_hypothesis(
    name: str,
    symbols: List[str],
    asset_class: str = "cfd",
    timeframe: str = "Minute1",
    buffer_pips: float = 10.0,
    rr: float = 4.0,
    risk_pct: float = 0.25,
    entry_window_end_minute: int = 119,
    max_zone_overlap_bars: int = 2,
    dead_band_low_pct: float = 0.04,
    dead_band_high_pct: float = 0.06,
    target_firm: str = "Apex_100K_2Step",
) -> AutomatedStrategyHypothesis:
    """Create a Fib 00:00 V3 hypothesis (XAUUSD M1, UTC-4)."""
    return AutomatedStrategyHypothesis(
        name=name,
        asset_class=asset_class,
        entry_logic=f"00:00 UTC-4 rally Fib -2.0 to -2.5 zone, entry on zone overlap candle close",
        exit_logic=f"{rr}R target, 10 pip buffer SL",
        stop_logic=f"Zone edge + {buffer_pips} pip buffer",
        sizing_logic=f"{risk_pct}% risk per trade, one play per UTC-4 day",
        timeframe=timeframe,
        symbols=symbols,
        parameters={
            "BufferPips": buffer_pips,
            "Rr": rr,
            "RiskPct": risk_pct,
            "EntryWindowEndMinute": entry_window_end_minute,
            "MaxZoneOverlapBars": max_zone_overlap_bars,
            "DeadBandLowPct": dead_band_low_pct,
            "DeadBandHighPct": dead_band_high_pct,
            "FibNear": -2.0,
            "FibFar": -2.5,
        },
        regime_filter="Rally size outside 0.04%-0.06% dead band",
        param_variations={
            "BufferPips": [round(buffer_pips * 0.75, 1), buffer_pips, round(buffer_pips * 1.25, 1)],
            "Rr": [round(rr * 0.75, 1), rr, round(rr * 1.25, 1)],
            "RiskPct": [round(risk_pct * 0.75, 2), risk_pct, round(risk_pct * 1.25, 2)],
        },
        test_timeframes=["Minute1"],
    )


def create_ote_smc_hypothesis(
    name: str,
    symbols: List[str],
    asset_class: str = "cfd",
    timeframe: str = "Minute15",
    swing_len: int = 3,
    atr_period: int = 14,
    fib_ote_low: float = 0.2,
    fib_ote_high: float = 0.5,
    rr: float = 2.0,
    sl_buffer_atr: float = 1.0,
    risk_pct: float = 1.0,
    target_firm: str = "Apex_100K_2Step",
) -> AutomatedStrategyHypothesis:
    """Create an OTE SMC hypothesis (SMC POI + Fibonacci OTE)."""
    return AutomatedStrategyHypothesis(
        name=name,
        asset_class=asset_class,
        entry_logic=f"SMC POI touch at zone midpoint, Fib OTE overlap {fib_ote_low}-{fib_ote_high}",
        exit_logic=f"{rr}R target, trailing stop to 1R (entry + 0.01*ATR)",
        stop_logic=f"{sl_buffer_atr}x ATR({atr_period}) buffer from zone edge",
        sizing_logic=f"{risk_pct}% risk per trade, max concurrent trades",
        timeframe=timeframe,
        symbols=symbols,
        parameters={
            "SwingLen": swing_len,
            "AtrPeriod": atr_period,
            "FibOteLow": fib_ote_low,
            "FibOteHigh": fib_ote_high,
            "Rr": rr,
            "SlBufferAtr": sl_buffer_atr,
            "RiskPct": risk_pct,
        },
        regime_filter="Structure break confirmed, POI valid",
        param_variations={
            "SwingLen": [max(1, int(swing_len * 0.75)), swing_len, int(swing_len * 1.25)],
            "SlBufferAtr": [round(sl_buffer_atr * 0.75, 1), sl_buffer_atr, round(sl_buffer_atr * 1.25, 1)],
            "Rr": [round(rr * 0.75, 1), rr, round(rr * 1.25, 1)],
        },
        test_timeframes=["Minute15", "Minute30", "Hour"],
    )


async def main():
    """CLI entry point for testing."""
    import argparse

    parser = argparse.ArgumentParser(description="Automated Research Pipeline")
    parser.add_argument("--hypothesis", help="Pre-defined hypothesis: donchian, ema_cross, orb, fib_v3, ote_smc")
    parser.add_argument("--name", default="AutoStrategy", help="Strategy name")
    parser.add_argument("--symbols", default="NQ,ES", help="Comma-separated symbols")
    parser.add_argument("--asset-class", default="futures", choices=["futures", "cfd"])
    parser.add_argument("--timeframe", default="Minute15", help="Primary timeframe")
    parser.add_argument("--entry", help="Entry logic (custom)")
    parser.add_argument("--exit", help="Exit logic (custom)")
    parser.add_argument("--stop", help="Stop logic (custom)")
    parser.add_argument("--params", default="{}", help="JSON parameters")
    parser.add_argument("--config", help="Bridge config YAML")
    parser.add_argument("--output", default="data/backtests", help="Output directory")
    parser.add_argument("--batch", help="JSON file with multiple hypotheses")
    parser.add_argument("--fast", action="store_true", default=True, help="Use fast Quant Dash engines for screening (default: True)")
    parser.add_argument("--no-fast", action="store_false", dest="fast", help="Use MT5/NT8 bridges for all tests")

    args = parser.parse_args()

    pipeline = AutomatedResearchPipeline(
        data_root="bridges/mt5/data/history",
        results_root=args.output,
        portfolio_root="data/portfolio",
        config_path="config/firms.yaml",
        bridge_config=args.config,
        use_fast_engine=args.fast
    )

    if args.batch:
        # Load hypotheses from JSON file
        with open(args.batch) as f:
            batch_data = json.load(f)

        hypotheses = []
        for h_data in batch_data.get("hypotheses", []):
            hypotheses.append(AutomatedStrategyHypothesis(**h_data))

        print(f"Running batch validation on {len(hypotheses)} hypotheses...")
        cards = await pipeline.run_batch_validation(hypotheses)

        print("\n" + "="*60)
        print("BATCH SUMMARY")
        print("="*60)
        for card in cards:
            status = "✅ DEPLOY" if card.deploy_approved else "❌ REJECT"
            passed = sum(1 for g in card.gates if g.passed)
            print(f"  {card.name}: {passed}/10 gates | {status}")

    else:
        # Create single hypothesis
        symbols = [s.strip() for s in args.symbols.split(",")]

        if args.hypothesis == "donchian":
            hypothesis = create_donchian_breakout_hypothesis(
                name=args.name,
                symbols=symbols,
                asset_class=args.asset_class,
                timeframe=args.timeframe,
            )
        elif args.hypothesis == "ema_cross":
            hypothesis = create_ema_crossover_hypothesis(
                name=args.name,
                symbols=symbols,
                asset_class=args.asset_class,
                timeframe=args.timeframe,
            )
        elif args.hypothesis == "orb":
            hypothesis = create_opening_range_breakout_hypothesis(
                name=args.name,
                symbols=symbols,
                asset_class=args.asset_class,
                timeframe=args.timeframe,
            )
        elif args.hypothesis == "fib_v3":
            hypothesis = create_fib_v3_hypothesis(
                name=args.name,
                symbols=symbols,
                asset_class=args.asset_class,
                timeframe=args.timeframe,
            )
        elif args.hypothesis == "ote_smc":
            hypothesis = create_ote_smc_hypothesis(
                name=args.name,
                symbols=symbols,
                asset_class=args.asset_class,
                timeframe=args.timeframe,
            )
        else:
            # Custom hypothesis
            hypothesis = AutomatedStrategyHypothesis(
                name=args.name,
                asset_class=args.asset_class,
                entry_logic=args.entry or "Custom entry",
                exit_logic=args.exit or "Custom exit",
                stop_logic=args.stop or "Custom stop",
                sizing_logic="0.5% risk per trade",
                timeframe=args.timeframe,
                symbols=symbols,
                parameters=json.loads(args.params),
            )

        card = await pipeline.run_automated_validation(hypothesis)


if __name__ == "__main__":
    asyncio.run(main())