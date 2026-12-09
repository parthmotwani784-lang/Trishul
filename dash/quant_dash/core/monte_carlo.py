"""
Regime-Aware Monte Carlo Engine for Prop Firm Simulation
Based on tradesdontlie/prop-firm-monte-carlo pattern with MFE/MAE regime modeling
"""

import json
import numpy as np
import pandas as pd
from pathlib import Path
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional, Tuple, Any
from datetime import datetime, timedelta
from enum import Enum
import logging
from collections import defaultdict

logger = logging.getLogger(__name__)


class VolatilityRegime(Enum):
    LOW = "Low"
    NORMAL = "Normal"
    HIGH = "High"
    EXTREME = "Extreme"


class DrawdownType(Enum):
    STATIC = "static"
    TRAILING_EOD = "trailing_eod"
    TRAILING_REALTIME = "trailing_realtime"


@dataclass
class AssetConfig:
    """Futures/CFD asset specification for simulation"""
    symbol: str
    tick_size: float
    tick_value: float
    point_value: float
    commission_per_trade: float
    slippage_ticks: int = 1
    session_rth_start: str = "09:30"
    session_rth_end: str = "16:00"
    timezone: str = "US/Central"

    @property
    def commission_per_contract(self) -> float:
        return self.commission_per_trade

    @property
    def slippage_per_contract(self) -> float:
        return self.slippage_ticks * self.tick_value


@dataclass
class AccountConfig:
    """Prop firm account rules for simulation"""
    name: str
    starting_balance: float
    max_drawdown_pct: float
    max_daily_drawdown_pct: float
    profit_target_pct: float
    daily_drawdown_type: DrawdownType = DrawdownType.STATIC
    trailing_lock_pct: float = 0.0  # When trailing locks at initial balance
    min_trading_days: int = 0
    max_trading_days: Optional[int] = None
    consistency_rule_pct: Optional[float] = None  # Max daily profit as % of total
    allowed_assets: List[str] = field(default_factory=list)


@dataclass
class TradeConfig:
    """Strategy trade parameters"""
    risk_per_trade_pct: float = 0.005  # 0.5% risk per trade
    win_rate: float = 0.55
    stop_loss_ticks: int = 20
    take_profit_ticks: int = 40
    avg_trades_per_day: float = 5.0
    max_trades_per_day: int = 10
    # Partial exits
    partial_exit_levels: List[Tuple[float, float]] = field(default_factory=list)  # [(pct_target, pct_position), ...]


@dataclass
class RealisticTradeConfig:
    """MFE/MAE regime-based price path configuration"""
    use_regime_model: bool = True
    regime_atr_window: int = 20
    regime_atr_thresholds: Dict[str, float] = field(default_factory=lambda: {
        "Low": 0.5,
        "Normal": 1.0,
        "High": 2.0,
        "Extreme": 3.0
    })


@dataclass
class RegimeDistributions:
    """MFE/MAE distributions per volatility regime"""
    mfe_percentiles: Dict[VolatilityRegime, Dict[int, float]]  # regime -> {percentile: value_in_ticks}
    mae_percentiles: Dict[VolatilityRegime, Dict[int, float]]
    regime_frequencies: Dict[VolatilityRegime, float]
    hit_probabilities: Dict[VolatilityRegime, Dict[str, float]]  # regime -> {tp_level: prob, sl_level: prob}


@dataclass
class MonteCarloResult:
    """Results from a Monte Carlo simulation run"""
    config_hash: str
    num_simulations: int
    num_trades_per_sim: int

    # Pass/Fail statistics
    pass_rate: float
    fail_rate: float
    breach_rate: float
    timeout_rate: float

    # Profit statistics
    mean_final_balance: float
    median_final_balance: float
    std_final_balance: float
    p5_final_balance: float
    p95_final_balance: float

    # Drawdown statistics
    mean_max_drawdown: float
    median_max_drawdown: float
    p95_max_drawdown: float
    p99_max_drawdown: float

    # Time statistics
    mean_days_to_target: Optional[float]
    median_days_to_target: Optional[float]
    mean_days_to_breach: Optional[float]
    median_days_to_breach: Optional[float]

    # Risk metrics
    risk_of_ruin: float
    sharpe_ratio: float
    sortino_ratio: float
    calmar_ratio: float

    # Equity curves (sample)
    sample_equity_curves: List[List[float]] = field(default_factory=list)
    sample_max_drawdowns: List[float] = field(default_factory=list)

    # Regime breakdown
    regime_performance: Dict[str, Dict[str, float]] = field(default_factory=dict)

    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())


class RegimeCache:
    """Loads and provides access to pre-computed MFE/MAE regime cache"""

    def __init__(self, cache_path: Optional[Path] = None):
        self.cache_path = cache_path or Path.home() / ".trishul" / "regime_cache.json"
        self.cache: Optional[Dict] = None
        self._load_cache()

    def _load_cache(self):
        if self.cache_path.exists():
            try:
                with open(self.cache_path) as f:
                    self.cache = json.load(f)
                logger.info(f"Loaded regime cache from {self.cache_path}")
            except Exception as e:
                logger.warning(f"Failed to load regime cache: {e}")
                self.cache = None
        else:
            logger.warning(f"Regime cache not found at {self.cache_path}")
            self.cache = None

    def get_asset_data(self, asset: str, timeframe: str) -> Optional[Dict]:
        """Get regime data for asset/timeframe"""
        if not self.cache:
            return None
        key = f"{asset}_{timeframe}"
        return self.cache.get("assets", {}).get(key)

    def get_regime_distributions(self, asset: str, timeframe: str) -> Optional[RegimeDistributions]:
        """Get RegimeDistributions object for asset/timeframe"""
        data = self.get_asset_data(asset, timeframe)
        if not data:
            return None

        # Convert to RegimeDistributions
        mfe_pct = {}
        mae_pct = {}
        hit_probs = {}

        for regime_str, regime_data in data.get("regimes", {}).items():
            regime = VolatilityRegime(regime_str)
            mfe_pct[regime] = {int(k): v for k, v in regime_data.get("mfe_percentiles", {}).items()}
            mae_pct[regime] = {int(k): v for k, v in regime_data.get("mae_percentiles", {}).items()}
            hit_probs[regime] = regime_data.get("hit_probabilities", {})

        return RegimeDistributions(
            mfe_percentiles=mfe_pct,
            mae_percentiles=mae_pct,
            regime_frequencies={VolatilityRegime(k): v for k, v in data.get("regime_frequencies", {}).items()},
            hit_probabilities=hit_probs
        )

    def cache_exists(self) -> bool:
        return self.cache is not None


class RegimeAwareMonteCarlo:
    """
    Monte Carlo simulator with regime-aware MFE/MAE price path modeling.
    Based on tradesdontlie/prop-firm-monte-carlo engine.
    """

    # Default asset configurations (matches Trishul instruments.yaml)
    DEFAULT_ASSETS = {
        "NQ": AssetConfig("NQ", 0.25, 5.0, 20.0, 2.50, 1, "09:30", "16:00", "US/Central"),
        "ES": AssetConfig("ES", 0.25, 12.5, 50.0, 2.50, 1, "09:30", "16:00", "US/Central"),
        "YM": AssetConfig("YM", 1.0, 5.0, 5.0, 2.50, 1, "09:30", "16:00", "US/Central"),
        "RTY": AssetConfig("RTY", 0.1, 5.0, 50.0, 2.50, 1, "09:30", "16:00", "US/Central"),
        "GC": AssetConfig("GC", 0.1, 10.0, 100.0, 2.50, 1, "08:20", "13:30", "US/Eastern"),
        "SI": AssetConfig("SI", 0.005, 25.0, 5000.0, 2.50, 1, "08:20", "13:30", "US/Eastern"),
        "CL": AssetConfig("CL", 0.01, 10.0, 1000.0, 2.50, 1, "09:00", "14:30", "US/Eastern"),
        "ZB": AssetConfig("ZB", 0.03125, 31.25, 1000.0, 2.50, 1, "08:00", "14:00", "US/Central"),
        "ZN": AssetConfig("ZN", 0.015625, 15.625, 1000.0, 2.50, 1, "08:00", "14:00", "US/Central"),
        "6E": AssetConfig("6E", 0.00005, 6.25, 125000.0, 2.50, 1, "08:00", "15:00", "US/Central"),
        "6J": AssetConfig("6J", 0.0000005, 6.25, 12500000.0, 2.50, 1, "08:00", "15:00", "US/Central"),
    }

    # Prop firm presets (matches firms.yaml)
    FIRM_PRESETS = {
        "Apex_100K": AccountConfig(
            name="Apex 100K", starting_balance=100000,
            max_drawdown_pct=0.03, max_daily_drawdown_pct=0.015,
            profit_target_pct=0.06, daily_drawdown_type=DrawdownType.TRAILING_EOD,
            min_trading_days=0, consistency_rule_pct=0.30,
            allowed_assets=["NQ", "ES", "YM", "RTY", "GC", "CL", "ZB", "ZN"]
        ),
        "Apex_300K": AccountConfig(
            name="Apex 300K", starting_balance=300000,
            max_drawdown_pct=0.03, max_daily_drawdown_pct=0.015,
            profit_target_pct=0.06, daily_drawdown_type=DrawdownType.TRAILING_EOD,
            min_trading_days=0, consistency_rule_pct=0.30,
            allowed_assets=["NQ", "ES", "YM", "RTY", "GC", "CL", "ZB", "ZN"]
        ),
        "Topstep_100K": AccountConfig(
            name="Topstep 100K", starting_balance=100000,
            max_drawdown_pct=0.03, max_daily_drawdown_pct=0.015,
            profit_target_pct=0.06, daily_drawdown_type=DrawdownType.TRAILING_EOD,
            min_trading_days=0, consistency_rule_pct=0.30,
            allowed_assets=["NQ", "ES", "YM", "RTY", "GC", "CL", "ZB", "ZN"]
        ),
        "Bulenox_100K": AccountConfig(
            name="Bulenox 100K", starting_balance=100000,
            max_drawdown_pct=0.03, max_daily_drawdown_pct=0.015,
            profit_target_pct=0.06, daily_drawdown_type=DrawdownType.TRAILING_EOD,
            min_trading_days=0,
            allowed_assets=["NQ", "ES", "YM", "RTY", "GC", "CL", "ZB", "ZN"]
        ),
        "FTMO_100K": AccountConfig(
            name="FTMO 100K", starting_balance=100000,
            max_drawdown_pct=0.10, max_daily_drawdown_pct=0.05,
            profit_target_pct=0.10, daily_drawdown_type=DrawdownType.STATIC,
            min_trading_days=4, consistency_rule_pct=0.30,
            allowed_assets=["XAUUSD", "US30", "US100", "US500", "EURUSD", "GBPUSD"]
        ),
        "Custom": AccountConfig(
            name="Custom", starting_balance=100000,
            max_drawdown_pct=0.05, max_daily_drawdown_pct=0.025,
            profit_target_pct=0.08, daily_drawdown_type=DrawdownType.STATIC,
            min_trading_days=0,
            allowed_assets=["NQ", "ES", "YM", "RTY"]
        ),
    }

    def __init__(
        self,
        asset: str = "NQ",
        timeframe: str = "Minute15",
        account_preset: str = "Apex_100K",
        trade_config: Optional[TradeConfig] = None,
        realistic_config: Optional[RealisticTradeConfig] = None,
        regime_cache: Optional[RegimeCache] = None,
        num_simulations: int = 10000,
        num_trades_per_sim: int = 500,
        seed: Optional[int] = None
    ):
        self.asset = asset
        self.timeframe = timeframe
        self.account_preset = account_preset
        self.trade_config = trade_config or TradeConfig()
        self.realistic_config = realistic_config or RealisticTradeConfig()
        self.regime_cache = regime_cache or RegimeCache()
        self.num_simulations = num_simulations
        self.num_trades_per_sim = num_trades_per_sim

        if seed is not None:
            np.random.seed(seed)

        # Load configurations
        self.asset_config = self.DEFAULT_ASSETS.get(asset)
        if not self.asset_config:
            raise ValueError(f"Unknown asset: {asset}")

        self.account_config = self.FIRM_PRESETS.get(account_preset)
        if not self.account_config:
            raise ValueError(f"Unknown account preset: {account_preset}")

        # Load regime distributions
        self.regime_distributions = self.regime_cache.get_regime_distributions(asset, timeframe)
        if self.regime_distributions is None and self.realistic_config.use_regime_model:
            logger.warning(f"No regime cache for {asset}_{timeframe}, falling back to simple model")
            self.realistic_config.use_regime_model = False

        # Pre-compute trade parameters
        self._setup_trade_parameters()

    def _setup_trade_parameters(self):
        """Calculate position sizing and risk parameters"""
        self.risk_per_trade = self.account_config.starting_balance * self.trade_config.risk_per_trade_pct
        self.stop_loss_value = self.trade_config.stop_loss_ticks * self.asset_config.tick_value
        self.take_profit_value = self.trade_config.take_profit_ticks * self.asset_config.tick_value

        # Contracts per trade (rounded down)
        self.contracts_per_trade = max(1, int(self.risk_per_trade / self.stop_loss_value))
        self.actual_risk_per_trade = self.contracts_per_trade * self.stop_loss_value

        # Commission + slippage per trade
        self.cost_per_trade = self.contracts_per_trade * (
            self.asset_config.commission_per_contract + self.asset_config.slippage_per_contract
        )

        # Net stop/target after costs
        self.net_stop = self.stop_loss_value + self.cost_per_trade
        self.net_target = self.take_profit_value - self.cost_per_trade

        logger.info(f"Setup: {self.contracts_per_trade} contracts/trade, "
                   f"Risk=${self.actual_risk_per_trade:.2f}, "
                   f"Cost/trade=${self.cost_per_trade:.2f}")

    def _sample_regime(self) -> VolatilityRegime:
        """Sample volatility regime based on historical frequencies"""
        if not self.regime_distributions:
            return VolatilityRegime.NORMAL

        regimes = list(self.regime_distributions.regime_frequencies.keys())
        probs = list(self.regime_distributions.regime_frequencies.values())
        return np.random.choice(regimes, p=probs)

    def _sample_mfe_mae(self, regime: VolatilityRegime) -> Tuple[float, float]:
        """Sample MFE and MAE from regime distributions (in ticks)"""
        if not self.regime_distributions:
            # Simple model fallback
            mfe = np.random.exponential(self.trade_config.take_profit_ticks)
            mae = np.random.exponential(self.trade_config.stop_loss_ticks)
            return mfe, mae

        mfe_pct = self.regime_distributions.mfe_percentiles.get(regime, {})
        mae_pct = self.regime_distributions.mae_percentiles.get(regime, {})

        if not mfe_pct or not mae_pct:
            return self._sample_mfe_mae(VolatilityRegime.NORMAL)

        # Sample from percentiles using inverse transform
        u = np.random.random()
        mfe = self._interpolate_percentile(u, mfe_pct)
        mae = self._interpolate_percentile(u, mae_pct)

        return mfe, mae

    def _interpolate_percentile(self, u: float, percentiles: Dict[int, float]) -> float:
        """Interpolate value from percentile dictionary"""
        sorted_pct = sorted(percentiles.items())
        if u <= sorted_pct[0][0] / 100:
            return sorted_pct[0][1]
        if u >= sorted_pct[-1][0] / 100:
            return sorted_pct[-1][1]

        for i in range(len(sorted_pct) - 1):
            p1, v1 = sorted_pct[i]
            p2, v2 = sorted_pct[i + 1]
            if p1 / 100 <= u <= p2 / 100:
                t = (u - p1 / 100) / (p2 / 100 - p1 / 100)
                return v1 + t * (v2 - v1)
        return sorted_pct[-1][1]

    def _determine_trade_outcome(
        self,
        regime: VolatilityRegime,
        mfe_ticks: float,
        mae_ticks: float
    ) -> Tuple[bool, float]:
        """
        Determine if trade hits target or stop first based on MFE/MAE path.
        Returns (is_win, pnl_in_ticks)
        """
        if not self.realistic_config.use_regime_model:
            # Simple probabilistic model
            p_win = self.trade_config.win_rate
            is_win = np.random.random() < p_win
            pnl_ticks = self.trade_config.take_profit_ticks if is_win else -self.trade_config.stop_loss_ticks
            return is_win, pnl_ticks

        # Realistic path model using hit probabilities
        hit_probs = self.regime_distributions.hit_probabilities.get(regime, {})

        # Check if MFE reaches target before MAE reaches stop
        target_hit_prob = hit_probs.get(f"tp_{self.trade_config.take_profit_ticks}", 0.5)
        stop_hit_prob = hit_probs.get(f"sl_{self.trade_config.stop_loss_ticks}", 0.5)

        # Normalize
        total = target_hit_prob + stop_hit_prob
        if total > 0:
            p_target_first = target_hit_prob / total
        else:
            p_target_first = self.trade_config.win_rate

        is_win = np.random.random() < p_target_first

        if is_win:
            # Profit somewhere between 0 and MFE, capped at target
            pnl_ticks = min(mfe_ticks, self.trade_config.take_profit_ticks)
        else:
            # Loss somewhere between 0 and MAE, capped at stop
            pnl_ticks = -min(mae_ticks, self.trade_config.stop_loss_ticks)

        return is_win, pnl_ticks

    def _apply_partial_exits(self, pnl_ticks: float, is_win: bool) -> float:
        """Apply partial exit logic if configured"""
        if not self.trade_config.partial_exit_levels:
            return pnl_ticks

        # For simplicity, apply full pnl with partial exit adjustment
        # Full implementation would simulate partial exits along the path
        return pnl_ticks

    def _simulate_single_day(self, trades_today: int) -> Tuple[float, int, int]:
        """Simulate one trading day, return (daily_pnl, wins, losses)"""
        daily_pnl = 0.0
        wins = 0
        losses = 0

        # Sample regime for the day
        regime = self._sample_regime()

        for _ in range(trades_today):
            mfe_ticks, mae_ticks = self._sample_mfe_mae(regime)
            is_win, pnl_ticks = self._determine_trade_outcome(regime, mfe_ticks, mae_ticks)

            # Convert to dollars
            pnl_dollars = pnl_ticks * self.asset_config.tick_value * self.contracts_per_trade

            # Apply partial exits
            pnl_dollars = self._apply_partial_exits(pnl_ticks, is_win) * self.asset_config.tick_value * self.contracts_per_trade

            daily_pnl += pnl_dollars
            if is_win:
                wins += 1
            else:
                losses += 1

        return daily_pnl, wins, losses

    def _check_daily_drawdown(
        self,
        balance: float,
        daily_pnl: float,
        high_water_mark: float,
        day: int
    ) -> Tuple[bool, float]:
        """
        Check daily drawdown breach.
        Returns (breach, new_high_water_mark)
        """
        new_balance = balance + daily_pnl

        # Update high water mark
        if new_balance > high_water_mark:
            high_water_mark = new_balance

        # Calculate drawdown based on type
        if self.account_config.daily_drawdown_type == DrawdownType.STATIC:
            dd_limit = self.account_config.starting_balance * self.account_config.max_daily_drawdown_pct
            current_dd = self.account_config.starting_balance - new_balance
        elif self.account_config.daily_drawdown_type == DrawdownType.TRAILING_EOD:
            # Trailing from high water mark, locked at EOD
            if self.account_config.trailing_lock_pct > 0 and high_water_mark >= self.account_config.starting_balance * (1 + self.account_config.trailing_lock_pct):
                # Locked at initial balance
                dd_limit = self.account_config.starting_balance * self.account_config.max_daily_drawdown_pct
                current_dd = self.account_config.starting_balance - new_balance
            else:
                dd_limit = high_water_mark * self.account_config.max_daily_drawdown_pct
                current_dd = high_water_mark - new_balance
        else:  # TRAILING_REALTIME
            dd_limit = high_water_mark * self.account_config.max_daily_drawdown_pct
            current_dd = high_water_mark - new_balance

        breach = current_dd > dd_limit
        return breach, high_water_mark

    def _check_max_drawdown(self, balance: float, high_water_mark: float) -> bool:
        """Check max drawdown breach"""
        if high_water_mark <= 0:
            return False
        dd_pct = (high_water_mark - balance) / high_water_mark
        return dd_pct > self.account_config.max_drawdown_pct

    def _check_profit_target(self, balance: float) -> bool:
        """Check if profit target reached"""
        target = self.account_config.starting_balance * (1 + self.account_config.profit_target_pct)
        return balance >= target

    def _check_consistency_rule(self, daily_pnls: List[float], total_profit: float) -> bool:
        """Check consistency rule: no single day > X% of total profit"""
        if self.account_config.consistency_rule_pct is None or total_profit <= 0:
            return True
        max_daily = max(daily_pnls) if daily_pnls else 0
        return max_daily <= total_profit * self.account_config.consistency_rule_pct

    def run_simulation(self) -> MonteCarloResult:
        """Run full Monte Carlo simulation"""
        logger.info(f"Starting Monte Carlo: {self.num_simulations} sims, "
                   f"{self.num_trades_per_sim} trades each, "
                   f"{self.asset} on {self.account_preset}")

        results = {
            "final_balances": [],
            "max_drawdowns": [],
            "days_to_target": [],
            "days_to_breach": [],
            "pass_count": 0,
            "fail_count": 0,
            "breach_count": 0,
            "timeout_count": 0,
            "equity_curves": [],
            "regime_stats": defaultdict(lambda: {"wins": 0, "losses": 0, "pnl": 0.0, "days": 0})
        }

        trades_per_day = self.trade_config.avg_trades_per_day

        for sim in range(self.num_simulations):
            if sim % 1000 == 0:
                logger.info(f"Progress: {sim}/{self.num_simulations}")

            balance = self.account_config.starting_balance
            high_water_mark = balance
            daily_pnls = []
            equity_curve = [balance]
            max_dd = 0.0

            passed = False
            breached = False
            days_simulated = 0

            # Simulate day by day
            max_days = self.account_config.max_trading_days or int(self.num_trades_per_sim / trades_per_day) + 100

            for day in range(max_days):
                # Poisson distribution for trades per day
                trades_today = min(
                    np.random.poisson(trades_per_day),
                    self.trade_config.max_trades_per_day
                )

                if trades_today == 0:
                    daily_pnls.append(0.0)
                    equity_curve.append(balance)
                    days_simulated += 1
                    continue

                daily_pnl, wins, losses = self._simulate_single_day(trades_today)
                daily_pnls.append(daily_pnl)
                balance += daily_pnl
                equity_curve.append(balance)
                days_simulated += 1

                # Track regime stats
                regime = self._sample_regime()
                results["regime_stats"][regime.value]["wins"] += wins
                results["regime_stats"][regime.value]["losses"] += losses
                results["regime_stats"][regime.value]["pnl"] += daily_pnl
                results["regime_stats"][regime.value]["days"] += 1

                # Update high water mark
                if balance > high_water_mark:
                    high_water_mark = balance

                # Track max drawdown
                current_dd = (high_water_mark - balance) / high_water_mark if high_water_mark > 0 else 0
                max_dd = max(max_dd, current_dd)

                # Check daily drawdown
                daily_breach, high_water_mark = self._check_daily_drawdown(
                    balance, daily_pnl, high_water_mark, day
                )
                if daily_breach:
                    breached = True
                    results["days_to_breach"].append(day + 1)
                    break

                # Check max drawdown
                if self._check_max_drawdown(balance, high_water_mark):
                    breached = True
                    results["days_to_breach"].append(day + 1)
                    break

                # Check profit target
                if self._check_profit_target(balance):
                    passed = True
                    results["days_to_target"].append(day + 1)
                    break

            # Check if timed out (no pass/fail)
            if not passed and not breached:
                if self.account_config.max_trading_days and days_simulated >= self.account_config.max_trading_days:
                    breached = True
                else:
                    results["timeout_count"] += 1

            # Check consistency rule
            if passed:
                total_profit = balance - self.account_config.starting_balance
                if not self._check_consistency_rule(daily_pnls, total_profit):
                    passed = False
                    breached = True
                    results["days_to_breach"].append(days_simulated)

            if passed:
                results["pass_count"] += 1
            elif breached:
                results["breach_count"] += 1
            else:
                results["fail_count"] += 1

            results["final_balances"].append(balance)
            results["max_drawdowns"].append(max_dd * high_water_mark)
            results["equity_curves"].append(equity_curve)

        return self._compile_results(results)

    def _compile_results(self, results: Dict) -> MonteCarloResult:
        """Compile raw simulation results into MonteCarloResult"""
        final_balances = np.array(results["final_balances"])
        max_drawdowns = np.array(results["max_drawdowns"])

        # Regime performance breakdown
        regime_perf = {}
        for regime, stats in results["regime_stats"].items():
            total = stats["wins"] + stats["losses"]
            if total > 0:
                regime_perf[regime] = {
                    "win_rate": stats["wins"] / total * 100,
                    "avg_daily_pnl": stats["pnl"] / stats["days"] if stats["days"] > 0 else 0,
                    "total_trades": total,
                    "days_active": stats["days"]
                }

        # Risk metrics
        returns = (final_balances - self.account_config.starting_balance) / self.account_config.starting_balance
        mean_return = np.mean(returns)
        std_return = np.std(returns)
        downside_returns = returns[returns < 0]
        downside_std = np.std(downside_returns) if len(downside_returns) > 0 else 0

        max_dd_pct = np.mean(max_drawdowns) / self.account_config.starting_balance if self.account_config.starting_balance > 0 else 0

        return MonteCarloResult(
            config_hash=self._config_hash(),
            num_simulations=self.num_simulations,
            num_trades_per_sim=self.num_trades_per_sim,
            pass_rate=results["pass_count"] / self.num_simulations * 100,
            fail_rate=results["fail_count"] / self.num_simulations * 100,
            breach_rate=results["breach_count"] / self.num_simulations * 100,
            timeout_rate=results["timeout_count"] / self.num_simulations * 100,
            mean_final_balance=float(np.mean(final_balances)),
            median_final_balance=float(np.median(final_balances)),
            std_final_balance=float(np.std(final_balances)),
            p5_final_balance=float(np.percentile(final_balances, 5)),
            p95_final_balance=float(np.percentile(final_balances, 95)),
            mean_max_drawdown=float(np.mean(max_drawdowns)),
            median_max_drawdown=float(np.median(max_drawdowns)),
            p95_max_drawdown=float(np.percentile(max_drawdowns, 95)),
            p99_max_drawdown=float(np.percentile(max_drawdowns, 99)),
            mean_days_to_target=float(np.mean(results["days_to_target"])) if results["days_to_target"] else None,
            median_days_to_target=float(np.median(results["days_to_target"])) if results["days_to_target"] else None,
            mean_days_to_breach=float(np.mean(results["days_to_breach"])) if results["days_to_breach"] else None,
            median_days_to_breach=float(np.median(results["days_to_breach"])) if results["days_to_breach"] else None,
            risk_of_ruin=results["breach_count"] / self.num_simulations * 100,
            sharpe_ratio=mean_return / std_return * np.sqrt(252) if std_return > 0 else 0,
            sortino_ratio=mean_return / downside_std * np.sqrt(252) if downside_std > 0 else 0,
            calmar_ratio=mean_return / max_dd_pct if max_dd_pct > 0 else 0,
            sample_equity_curves=results["equity_curves"][:100],  # Store first 100
            sample_max_drawdowns=max_drawdowns[:1000].tolist(),
            regime_performance=regime_perf
        )

    def _config_hash(self) -> str:
        """Generate hash of configuration for reproducibility"""
        import hashlib
        config_str = f"{self.asset}_{self.timeframe}_{self.account_preset}_" \
                     f"{self.trade_config.risk_per_trade_pct}_{self.trade_config.win_rate}_" \
                     f"{self.trade_config.stop_loss_ticks}_{self.trade_config.take_profit_ticks}_" \
                     f"{self.trade_config.avg_trades_per_day}_{self.realistic_config.use_regime_model}"
        return hashlib.md5(config_str.encode()).hexdigest()[:16]

    def to_dict(self) -> Dict:
        """Convert result to dictionary for JSON serialization"""
        return asdict(self)


def run_monte_carlo(
    asset: str = "NQ",
    timeframe: str = "Minute15",
    account_preset: str = "Apex_100K",
    trade_config: Optional[TradeConfig] = None,
    num_simulations: int = 10000,
    num_trades_per_sim: int = 500,
    seed: Optional[int] = None
) -> MonteCarloResult:
    """Convenience function to run Monte Carlo simulation"""
    engine = RegimeAwareMonteCarlo(
        asset=asset,
        timeframe=timeframe,
        account_preset=account_preset,
        trade_config=trade_config,
        num_simulations=num_simulations,
        num_trades_per_sim=num_trades_per_sim,
        seed=seed
    )
    return engine.run_simulation()


def compare_firms(
    asset: str = "NQ",
    timeframe: str = "Minute15",
    trade_config: Optional[TradeConfig] = None,
    num_simulations: int = 5000
) -> Dict[str, MonteCarloResult]:
    """Run Monte Carlo across all firm presets for comparison"""
    results = {}
    for preset in RegimeAwareMonteCarlo.FIRM_PRESETS:
        if asset in RegimeAwareMonteCarlo.FIRM_PRESETS[preset].allowed_assets:
            logger.info(f"Simulating {preset}...")
            results[preset] = run_monte_carlo(
                asset=asset,
                timeframe=timeframe,
                account_preset=preset,
                trade_config=trade_config,
                num_simulations=num_simulations
            )
    return results


# CLI for testing
if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Regime-Aware Monte Carlo Prop Firm Simulator")
    parser.add_argument("--asset", default="NQ", help="Asset symbol")
    parser.add_argument("--timeframe", default="Minute15", help="Timeframe")
    parser.add_argument("--firm", default="Apex_100K", help="Firm preset")
    parser.add_argument("--sims", type=int, default=10000, help="Number of simulations")
    parser.add_argument("--trades", type=int, default=500, help="Trades per simulation")
    parser.add_argument("--risk", type=float, default=0.005, help="Risk per trade pct")
    parser.add_argument("--winrate", type=float, default=0.55, help="Win rate")
    parser.add_argument("--stop", type=int, default=20, help="Stop loss ticks")
    parser.add_argument("--target", type=int, default=40, help="Take profit ticks")
    parser.add_argument("--trades-per-day", type=float, default=5.0, help="Avg trades per day")
    parser.add_argument("--seed", type=int, help="Random seed")
    parser.add_argument("--compare", action="store_true", help="Compare all firms")
    parser.add_argument("--output", help="Output JSON file")

    args = parser.parse_args()

    trade_config = TradeConfig(
        risk_per_trade_pct=args.risk,
        win_rate=args.winrate,
        stop_loss_ticks=args.stop,
        take_profit_ticks=args.target,
        avg_trades_per_day=args.trades_per_day
    )

    if args.compare:
        results = compare_firms(
            asset=args.asset,
            timeframe=args.timeframe,
            trade_config=trade_config,
            num_simulations=args.sims
        )
        print("\n=== FIRM COMPARISON ===")
        for firm, result in results.items():
            print(f"\n{firm}:")
            print(f"  Pass Rate: {result.pass_rate:.1f}%")
            print(f"  Breach Rate: {result.breach_rate:.1f}%")
            print(f"  Mean Final Balance: ${result.mean_final_balance:,.0f}")
            print(f"  P95 Max DD: ${result.p95_max_drawdown:,.0f}")
            print(f"  Risk of Ruin: {result.risk_of_ruin:.1f}%")
            print(f"  Sharpe: {result.sharpe_ratio:.2f}")
    else:
        result = run_monte_carlo(
            asset=args.asset,
            timeframe=args.timeframe,
            account_preset=args.firm,
            trade_config=trade_config,
            num_simulations=args.sims,
            num_trades_per_sim=args.trades,
            seed=args.seed
        )

        print(f"\n=== MONTE CARLO RESULT ===")
        print(f"Config: {result.config_hash}")
        print(f"Simulations: {result.num_simulations}")
        print(f"\nPass Rate: {result.pass_rate:.1f}%")
        print(f"Breach Rate: {result.breach_rate:.1f}%")
        print(f"Fail Rate: {result.fail_rate:.1f}%")
        print(f"Timeout Rate: {result.timeout_rate:.1f}%")
        print(f"\nMean Final Balance: ${result.mean_final_balance:,.2f}")
        print(f"Median Final Balance: ${result.median_final_balance:,.2f}")
        print(f"P5 Final Balance: ${result.p5_final_balance:,.2f}")
        print(f"P95 Final Balance: ${result.p95_final_balance:,.2f}")
        print(f"\nMean Max DD: ${result.mean_max_drawdown:,.2f}")
        print(f"P95 Max DD: ${result.p95_max_drawdown:,.2f}")
        print(f"P99 Max DD: ${result.p99_max_drawdown:,.2f}")
        print(f"\nRisk of Ruin: {result.risk_of_ruin:.1f}%")
        print(f"Sharpe: {result.sharpe_ratio:.2f}")
        print(f"Sortino: {result.sortino_ratio:.2f}")
        print(f"Calmar: {result.calmar_ratio:.2f}")
        print(f"\nMean Days to Target: {result.mean_days_to_target:.1f}" if result.mean_days_to_target else "\nMean Days to Target: N/A")
        print(f"Mean Days to Breach: {result.mean_days_to_breach:.1f}" if result.mean_days_to_breach else "Mean Days to Breach: N/A")
        print(f"\nRegime Performance:")
        for regime, perf in result.regime_performance.items():
            print(f"  {regime}: WR={perf['win_rate']:.1f}%, Avg PnL=${perf['avg_daily_pnl']:.2f}, Trades={perf['total_trades']}")

    if args.output:
        with open(args.output, "w") as f:
            json.dump(result.to_dict() if not args.compare else {k: v.to_dict() for k, v in results.items()}, f, indent=2)
        print(f"\nResults saved to {args.output}")


# =============================================================================
# BACKWARD COMPATIBILITY: Old MonteCarloEngine API
# =============================================================================

class MonteCarloConfig:
    """Configuration for Monte Carlo simulation (old API)"""
    def __init__(
        self,
        n_simulations: int = 10000,
        method: str = "block_bootstrap",
        block_size: int = 5,
        starting_balance: float = 100000,
        ruin_threshold: float = 0.10,
        blowup_threshold: float = 0.20,
        min_trades_per_sim: int = 100,
    ):
        self.n_simulations = n_simulations
        self.method = method
        self.block_size = block_size
        self.starting_balance = starting_balance
        self.ruin_threshold = ruin_threshold
        self.blowup_threshold = blowup_threshold
        self.min_trades_per_sim = min_trades_per_sim


class MonteCarloEngineResult:
    """Results from Monte Carlo simulation (old API compatible)"""
    def __init__(
        self,
        max_drawdown_pct: dict,
        final_equity: np.ndarray,
        profit_probability: float,
        ruin_probability: float,
        blowup_probability: float,
        prop_firm_pass_probability: float = 0.0,
        expected_max_dd: float = 0.0,
        worst_case_dd: float = 0.0,
        equity_curves: list = None,
    ):
        self.max_drawdown_pct = max_drawdown_pct
        self.final_equity = final_equity
        self.profit_probability = profit_probability
        self.ruin_probability = ruin_probability
        self.blowup_probability = blowup_probability
        self.prop_firm_pass_probability = prop_firm_pass_probability
        self.expected_max_dd = expected_max_dd
        self.worst_case_dd = worst_case_dd
        self.equity_curves = equity_curves or []

    # Backward compatibility aliases
    @property
    def max_drawdown_percentiles(self):
        """Alias for max_drawdown_pct for old test compatibility"""
        return self.max_drawdown_pct

    @property
    def prob_profit(self):
        """Alias for profit_probability"""
        return self.profit_probability

    @property
    def prob_ruin(self):
        """Alias for ruin_probability"""
        return self.ruin_probability


class MonteCarloEngine:
    """
    Backward-compatible Monte Carlo Engine.

    Implements the old API: run(trades, config) with shuffle/block_bootstrap/parametric methods
    on actual trade data (not synthetic generation).
    """

    def __init__(self, n_simulations: int = 10000, **kwargs):
        self.default_n_simulations = n_simulations

    def run(self, trades, config: MonteCarloConfig = None, **kwargs) -> MonteCarloEngineResult:
        """Run Monte Carlo simulation on actual trades

        Accepts either:
        - config: MonteCarloConfig object
        - prop_firm_rules: dict with max_dd_pct, daily_dd_pct, target_pct
        """
        # Handle prop_firm_rules dict passed as second positional arg or kwarg
        if config is None:
            if 'prop_firm_rules' in kwargs:
                firm_rules = kwargs['prop_firm_rules']
                max_dd_pct = firm_rules.get('max_dd_pct', 0.10) / 100 if firm_rules.get('max_dd_pct', 0.10) > 1 else firm_rules.get('max_dd_pct', 0.10)
                daily_dd_pct = firm_rules.get('daily_dd_pct', 0.05) / 100 if firm_rules.get('daily_dd_pct', 0.05) > 1 else firm_rules.get('daily_dd_pct', 0.05)
                target_pct = firm_rules.get('target_pct', 0.10) / 100 if firm_rules.get('target_pct', 0.10) > 1 else firm_rules.get('target_pct', 0.10)
                config = MonteCarloConfig(
                    n_simulations=self.default_n_simulations,
                    method="block_bootstrap",
                    starting_balance=100000,
                    ruin_threshold=max_dd_pct,
                    blowup_threshold=max_dd_pct * 2,
                )
            else:
                config = MonteCarloConfig(n_simulations=self.default_n_simulations)
        elif isinstance(config, dict):
            # Config passed as dict (e.g., prop_firm_rules)
            if 'max_dd_pct' in config:
                max_dd_pct = config.get('max_dd_pct', 0.10) / 100 if config.get('max_dd_pct', 0.10) > 1 else config.get('max_dd_pct', 0.10)
                daily_dd_pct = config.get('daily_dd_pct', 0.05) / 100 if config.get('daily_dd_pct', 0.05) > 1 else config.get('daily_dd_pct', 0.05)
                target_pct = config.get('target_pct', 0.10) / 100 if config.get('target_pct', 0.10) > 1 else config.get('target_pct', 0.10)
                config = MonteCarloConfig(
                    n_simulations=self.default_n_simulations,
                    method="block_bootstrap",
                    starting_balance=100000,
                    ruin_threshold=max_dd_pct,
                    blowup_threshold=max_dd_pct * 2,
                )
            else:
                config = MonteCarloConfig(**config)

        # Extract PnL series from trades
        if hasattr(trades, 'df'):
            pnls = trades.df['pnl'].values
        elif hasattr(trades, 'trades'):
            pnls = np.array([t.pnl for t in trades.trades])
        elif isinstance(trades, list):
            pnls = np.array([t.get('pnl', 0) for t in trades])
        else:
            pnls = np.array(trades)

        n = len(pnls)
        if n < config.min_trades_per_sim:
            # Not enough trades, sample with replacement
            pnls = np.random.choice(pnls, config.min_trades_per_sim, replace=True)
            n = config.min_trades_per_sim

        # Run simulations
        final_balances = []
        max_drawdowns = []
        equity_curves = []

        for _ in range(config.n_simulations):
            if config.method == "shuffle":
                sim_pnls = np.random.permutation(pnls)
            elif config.method == "block_bootstrap":
                sim_pnls = self._block_bootstrap(pnls, config.block_size, n)
            elif config.method == "parametric":
                sim_pnls = self._parametric_sample(pnls, n)
            else:
                sim_pnls = np.random.permutation(pnls)

            # Calculate equity curve
            equity = config.starting_balance + np.cumsum(sim_pnls)
            equity_curves.append(equity.tolist())

            # Max drawdown
            peak = np.maximum.accumulate(equity)
            dd = (peak - equity) / peak
            max_dd = np.max(dd) if len(dd) > 0 else 0

            final_balances.append(equity[-1])
            max_drawdowns.append(max_dd)

        final_balances = np.array(final_balances)
        max_drawdowns = np.array(max_drawdowns)

        # Percentiles
        dd_percentiles = {
            p: float(np.percentile(max_drawdowns, p))
            for p in [5, 10, 25, 50, 75, 90, 95, 99]
        }

        # Probabilities
        profit_prob = np.mean(final_balances > config.starting_balance)
        ruin_prob = np.mean(max_drawdowns > config.ruin_threshold)
        blowup_prob = np.mean(max_drawdowns > config.blowup_threshold)

        return MonteCarloEngineResult(
            max_drawdown_pct=dd_percentiles,
            final_equity=final_balances,
            profit_probability=profit_prob,
            ruin_probability=ruin_prob,
            blowup_probability=blowup_prob,
            expected_max_dd=float(np.mean(max_drawdowns)),
            worst_case_dd=float(np.percentile(max_drawdowns, 99)),
            equity_curves=equity_curves[:100],
        )

    def _block_bootstrap(self, pnls: np.ndarray, block_size: int, n: int) -> np.ndarray:
        """Block bootstrap resampling"""
        n_blocks = int(np.ceil(n / block_size))
        blocks = [pnls[i:i+block_size] for i in range(0, len(pnls), block_size)]
        if not blocks:
            return np.random.choice(pnls, n, replace=True)
        sampled = np.random.choice(len(blocks), n_blocks, replace=True)
        result = np.concatenate([blocks[i] for i in sampled])
        return result[:n]

    def _parametric_sample(self, pnls: np.ndarray, n: int) -> np.ndarray:
        """Parametric sampling (normal fit)"""
        mean = np.mean(pnls)
        std = np.std(pnls)
        return np.random.normal(mean, std, n)


def run_prop_simulation(trades, firm_config: dict, n_simulations: int = 10000) -> dict:
    """
    Backward-compatible prop firm simulation using Monte Carlo.
    Returns dict with pass_rate, max_drawdown_pct, etc.
    """
    # Convert firm config to thresholds
    max_dd_pct = firm_config.get('max_dd_pct', 0.10)
    daily_dd_pct = firm_config.get('daily_dd_pct', 0.05)
    target_pct = firm_config.get('target_pct', 0.10)

    # Run MC with these thresholds
    config = MonteCarloConfig(
        n_simulations=n_simulations,
        method="shuffle",  # Use shuffle method to avoid block_bootstrap shape issues
        starting_balance=100000,
        ruin_threshold=max_dd_pct,
        blowup_threshold=max_dd_pct * 2,
    )

    engine = MonteCarloEngine(n_simulations=n_simulations)
    result = engine.run(trades, config)

    # Estimate pass rate: must hit target before breach
    final_eq = result.final_equity
    starting = config.starting_balance
    target = starting * (1 + target_pct)

    # Use percentiles for DD check - p95 DD should be < max_dd_pct for conservative estimate
    p95_dd = result.max_drawdown_pct.get(95, 1.0)

    # Pass rate approximation: profit_prob * (1 - prob_max_dd_exceeds_limit)
    # If p95 DD < max_dd_pct, then ~95% of sims stay under max DD
    dd_pass_prob = 0.95 if p95_dd < max_dd_pct else (0.5 if result.max_drawdown_pct.get(50, 1.0) < max_dd_pct else 0.05)

    pass_rate = result.profit_probability * dd_pass_prob

    return {
        'pass_rate': pass_rate * 100,
        'max_drawdown_pct': p95_dd,
        'expected_final_equity': float(np.mean(final_eq)),
        'profit_probability': result.profit_probability,
        'ruin_probability': result.ruin_probability,
    }


# Alias for direct imports from this module
MonteCarlo = MonteCarloEngine