"""
Prop Firm Simulator — Rule Engine for Trishul

Simulates prop firm challenge rules against a trade list.
No real accounts needed — runs entirely offline on backtest trades.

Usage:
    from prop_simulator import PropFirmSimulator, FirmConfig

    sim = PropFirmSimulator(firm_config)
    result = sim.run(trade_list)
    print(result.breached_rules, result.passed, result.payout_estimate)
"""

from dataclasses import dataclass, field
from datetime import datetime, date, time, timedelta
from decimal import Decimal
from enum import Enum
from typing import Optional

import numpy as np
import pandas as pd

# Optional YAML support
try:
    import yaml
    HAS_YAML = True
except ImportError:
    HAS_YAML = False
    yaml = None

from pathlib import Path


class RuleType(Enum):
    DAILY_DD = "daily_drawdown"
    MAX_DD = "max_drawdown"
    PROFIT_TARGET = "profit_target"
    MIN_TRADING_DAYS = "min_trading_days"
    CONSISTENCY = "consistency_rule"
    NEWS_FILTER = "news_filter"
    WEEKEND_HOLD = "weekend_hold"
    MAX_POSITIONS = "max_positions"
    LEVERAGE = "leverage"


class RuleSeverity(Enum):
    HARD_BREACH = "hard_breach"      # Instant fail
    SOFT_BREACH = "soft_breach"      # Warning, affects payout
    INFO = "info"                     # Tracking only


class Phase(Enum):
    PHASE_1 = "phase_1"
    PHASE_2 = "phase_2"
    FUNDED = "funded"


@dataclass
class RuleBreach:
    rule_type: RuleType
    severity: RuleSeverity
    message: str
    day: Optional[date] = None
    value: Optional[float] = None
    limit: Optional[float] = None


@dataclass
class DailyStats:
    date: date
    starting_equity: float
    ending_equity: float
    daily_pnl: float
    daily_pnl_pct: float
    max_drawdown_pct: float
    trades_count: int
    breaches: list[RuleBreach] = field(default_factory=list)


@dataclass
class SimulationResult:
    firm_name: str
    program_name: str
    phase: Phase
    passed: bool
    final_equity: float
    total_pnl_pct: float
    max_drawdown_pct: float
    total_trades: int
    profitable_days: int
    losing_days: int
    trading_days: int
    min_trading_days: int = 0
    breaches: list[RuleBreach] = field(default_factory=list)
    daily_stats: list[DailyStats] = field(default_factory=list)
    payout_estimate: float = 0.0
    days_to_target: Optional[int] = None
    consistency_pct: Optional[float] = None

    def summary(self) -> str:
        status = "✅ PASSED" if self.passed else "❌ FAILED"
        lines = [
            f"{self.firm_name} - {self.program_name} ({self.phase.value}) — {status}",
            f"  Final Equity: ${self.final_equity:,.2f} ({self.total_pnl_pct:+.2f}%)",
            f"  Max DD: {self.max_drawdown_pct:.2f}%",
            f"  Trading Days: {self.trading_days} / Min Required: {self.min_trading_days if hasattr(self, 'min_trading_days') else 'N/A'}",
            f"  Total Trades: {self.total_trades}",
            f"  Breaches: {len(self.breaches)}",
        ]
        for b in self.breaches:
            lines.append(f"    ⚠️ {b.rule_type.value}: {b.message}")
        if self.payout_estimate > 0:
            lines.append(f"  💰 Est. Payout: ${self.payout_estimate:,.2f}")
        return "\n".join(lines)


@dataclass
class FirmProgram:
    name: str
    fee: float
    account_size: float
    profit_split: float

    # Phase 1
    p1_target_pct: float
    p1_max_dd_pct: float
    p1_daily_dd_pct: float
    p1_min_days: int

    # Phase 2
    p2_target_pct: float
    p2_max_dd_pct: float
    p2_daily_dd_pct: float
    p2_min_days: int

    # Funded
    funded_max_dd_pct: float
    funded_daily_dd_pct: float
    funded_consistency_rule: Optional[str] = None  # e.g., "max_daily_pct_of_total_profit: 30"
    funded_scaling_plan: bool = False
    funded_max_allocation: float = 0
    funded_payout_frequency: str = "monthly"
    funded_activation_fee: float = 0

    # Restrictions
    allow_bots: bool = True
    allow_ea: bool = True
    max_positions: int = 200
    news_filter: bool = False
    weekend_hold: bool = True
    leverage_limit: Optional[float] = None


@dataclass
class FirmConfig:
    name: str
    programs: list[FirmProgram]


class PropFirmSimulator:
    """
    Simulates prop firm challenge rules against a trade list.

    Feed it trades from NT8/MT5 backtest → it tells you:
    - Which rules you'd breach
    - Whether you'd pass/fail each phase
    - Estimated payout if funded
    - Days to target
    """

    def __init__(self, firm_config: FirmConfig, program_name: str = None):
        self.firm = firm_config
        self.program = None
        if program_name:
            self.program = next((p for p in firm_config.programs if p.name == program_name), None)
        else:
            self.program = firm_config.programs[0] if firm_config.programs else None

        if not self.program:
            raise ValueError(f"No program found for {firm_config.name}")

    def run(self, trades: list[dict], starting_balance: float = None, phase: Phase = Phase.PHASE_1) -> SimulationResult:
        """
        Run simulation on a list of trades.

        trades: List of dicts with keys:
            - entry_time: datetime
            - exit_time: datetime
            - symbol: str
            - direction: 'long' or 'short'
            - entry_price: float
            - exit_price: float
            - size: float (lots/contracts)
            - pnl: float (net P&L including commission/swap)
            - commission: float
            - swap: float
        """
        if starting_balance is None:
            starting_balance = self.program.account_size

        # Get phase config
        config = self._get_phase_config(phase)

        # Sort trades by exit time
        trades = sorted(trades, key=lambda t: t['exit_time'])

        # Parse datetime strings if needed
        for trade in trades:
            if isinstance(trade['entry_time'], str):
                trade['entry_time'] = pd.to_datetime(trade['entry_time'])
            if isinstance(trade['exit_time'], str):
                trade['exit_time'] = pd.to_datetime(trade['exit_time'])

        # Group by day
        daily_pnl = {}
        daily_trades = {}
        equity_curve = [starting_balance]
        peak_equity = starting_balance
        max_dd_pct = 0.0

        current_equity = starting_balance
        current_day = None
        day_start_equity = starting_balance

        for trade in trades:
            exit_time = trade['exit_time']
            trade_day = exit_time.date()
            trade_pnl = trade['pnl']

            # New day
            if trade_day != current_day:
                if current_day is not None:
                    # Finalize previous day
                    daily_pnl[current_day] = current_equity - day_start_equity

                current_day = trade_day
                day_start_equity = current_equity
                daily_trades[current_day] = []

            daily_trades[current_day].append(trade)
            current_equity += trade_pnl
            equity_curve.append(current_equity)

            # Track peak and max DD
            if current_equity > peak_equity:
                peak_equity = current_equity

            dd_pct = (peak_equity - current_equity) / peak_equity * 100
            if dd_pct > max_dd_pct:
                max_dd_pct = dd_pct

        # Finalize last day
        if current_day is not None:
            daily_pnl[current_day] = current_equity - day_start_equity

        # Build daily stats - track equity per day for proper DD calculation
        daily_stats = []
        breaches = []
        trading_days = 0
        profitable_days = 0
        losing_days = 0

        sorted_days = sorted(daily_pnl.keys())

        # Build day-by-day equity curve for accurate DD tracking
        day_equity = {}
        current_eq = starting_balance
        for day in sorted_days:
            day_equity[day] = current_eq + daily_pnl[day]
            current_eq = day_equity[day]

        # Track running peak for trailing max DD
        running_peak = starting_balance
        day_start_equity = starting_balance

        for day in sorted_days:
            pnl = daily_pnl[day]
            day_end_equity = day_equity[day]
            pnl_pct = pnl / day_start_equity * 100 if day_start_equity > 0 else 0

            day_trades = daily_trades.get(day, [])

            # Check daily DD
            if config.daily_dd_pct is not None and pnl_pct <= -config.daily_dd_pct:
                breaches.append(RuleBreach(
                    rule_type=RuleType.DAILY_DD,
                    severity=RuleSeverity.HARD_BREACH,
                    message=f"Daily DD {pnl_pct:.2f}% exceeds limit {config.daily_dd_pct}%",
                    day=day,
                    value=pnl_pct,
                    limit=-config.daily_dd_pct
                ))

            # Check max DD (trailing) - compare day end equity to running peak
            if day_end_equity > running_peak:
                running_peak = day_end_equity

            day_dd = (running_peak - day_end_equity) / running_peak * 100 if running_peak > 0 else 0
            if config.max_dd_pct is not None and day_dd >= config.max_dd_pct:
                breaches.append(RuleBreach(
                    rule_type=RuleType.MAX_DD,
                    severity=RuleSeverity.HARD_BREACH,
                    message=f"Max DD {day_dd:.2f}% exceeds limit {config.max_dd_pct}%",
                    day=day,
                    value=day_dd,
                    limit=config.max_dd_pct
                ))

            # Count trading days
            if len(day_trades) > 0:
                trading_days += 1
                if pnl > 0:
                    profitable_days += 1
                elif pnl < 0:
                    losing_days += 1

            daily_stats.append(DailyStats(
                date=day,
                starting_equity=day_start_equity,
                ending_equity=day_start_equity + pnl,
                daily_pnl=pnl,
                daily_pnl_pct=pnl_pct,
                max_drawdown_pct=day_dd,
                trades_count=len(day_trades),
                breaches=[b for b in breaches if b.day == day]
            ))

        # Check min trading days
        min_days = config.min_days if hasattr(config, 'min_days') else 0
        if trading_days < min_days:
            breaches.append(RuleBreach(
                rule_type=RuleType.MIN_TRADING_DAYS,
                severity=RuleSeverity.HARD_BREACH,
                message=f"Only {trading_days} trading days, minimum {min_days} required",
                value=trading_days,
                limit=min_days
            ))

        # Check profit target
        total_pnl_pct = (current_equity - starting_balance) / starting_balance * 100
        target_pct = config.target_pct if hasattr(config, 'target_pct') else config.p1_target_pct

        if total_pnl_pct >= target_pct:
            # Target hit!
            days_to_target = trading_days
        else:
            days_to_target = None

        # Check consistency rule (funded phase)
        consistency_pct = None
        if phase == Phase.FUNDED and self.program.funded_consistency_rule:
            # Parse rule like "max_daily_pct_of_total_profit: 30"
            try:
                rule_parts = self.program.funded_consistency_rule.split(":")
                if rule_parts[0].strip() == "max_daily_pct_of_total_profit":
                    max_pct = float(rule_parts[1].strip())
                    total_profit = sum(max(0, d.daily_pnl) for d in daily_stats)
                    if total_profit > 0:
                        max_daily_profit = max(max(0, d.daily_pnl) for d in daily_stats)
                        consistency_pct = max_daily_profit / total_profit * 100
                        if consistency_pct > max_pct:
                            breaches.append(RuleBreach(
                                rule_type=RuleType.CONSISTENCY,
                                severity=RuleSeverity.SOFT_BREACH,
                                message=f"Consistency rule breached: best day {consistency_pct:.1f}% of total profit > {max_pct}%",
                                value=consistency_pct,
                                limit=max_pct
                            ))
            except:
                pass

        # Check news filter (simplified - would need news calendar integration)
        if config.news_filter:
            breaches.append(RuleBreach(
                rule_type=RuleType.NEWS_FILTER,
                severity=RuleSeverity.INFO,
                message="News filter enabled — verify no trades during high-impact news",
                limit=0
            ))

        # Check weekend hold
        if not config.weekend_hold:
            for day, trades_list in daily_trades.items():
                if day.weekday() >= 5:  # Sat/Sun
                    for t in trades_list:
                        if t['entry_time'].date() != t['exit_time'].date():
                            breaches.append(RuleBreach(
                                rule_type=RuleType.WEEKEND_HOLD,
                                severity=RuleSeverity.HARD_BREACH,
                                message=f"Position held over weekend: {t['symbol']} entered {t['entry_time']}",
                                day=day
                            ))

        # Check max positions (simplified)
        if config.max_positions:
            # Would need concurrent position tracking
            pass

        # Determine pass/fail
        hard_breaches = [b for b in breaches if b.severity == RuleSeverity.HARD_BREACH]
        passed = len(hard_breaches) == 0 and (days_to_target is not None or phase == Phase.FUNDED)

        # Estimate payout
        payout_estimate = 0.0
        if passed and phase == Phase.FUNDED:
            payout_estimate = (current_equity - starting_balance) * self.program.profit_split / 100

        return SimulationResult(
            firm_name=self.firm.name,
            program_name=self.program.name,
            phase=phase,
            passed=passed,
            final_equity=current_equity,
            total_pnl_pct=total_pnl_pct,
            max_drawdown_pct=max_dd_pct,
            total_trades=len(trades),
            profitable_days=profitable_days,
            losing_days=losing_days,
            trading_days=trading_days,
            breaches=breaches,
            daily_stats=daily_stats,
            payout_estimate=payout_estimate,
            days_to_target=days_to_target,
            consistency_pct=consistency_pct,
            min_trading_days=min_days
        )

    def _get_phase_config(self, phase: Phase):
        """Get config object for the phase."""
        if phase == Phase.PHASE_1:
            return type('PhaseConfig', (), {
                'target_pct': self.program.p1_target_pct,
                'max_dd_pct': self.program.p1_max_dd_pct,
                'daily_dd_pct': self.program.p1_daily_dd_pct,
                'min_days': self.program.p1_min_days,
                'news_filter': self.program.news_filter,
                'weekend_hold': self.program.weekend_hold,
                'max_positions': self.program.max_positions,
            })()
        elif phase == Phase.PHASE_2:
            return type('PhaseConfig', (), {
                'target_pct': self.program.p2_target_pct,
                'max_dd_pct': self.program.p2_max_dd_pct,
                'daily_dd_pct': self.program.p2_daily_dd_pct,
                'min_days': self.program.p2_min_days,
                'news_filter': self.program.news_filter,
                'weekend_hold': self.program.weekend_hold,
                'max_positions': self.program.max_positions,
            })()
        else:  # FUNDED
            return type('PhaseConfig', (), {
                'target_pct': 0,  # No target in funded
                'max_dd_pct': self.program.funded_max_dd_pct,
                'daily_dd_pct': self.program.funded_daily_dd_pct,
                'min_days': 0,
                'news_filter': self.program.news_filter,
                'weekend_hold': self.program.weekend_hold,
                'max_positions': self.program.max_positions,
            })()

    def run_full_challenge(self, trades: list[dict]) -> dict:
        """Run Phase 1 → Phase 2 → Funded simulation."""
        results = {}

        # Phase 1
        p1_result = self.run(trades, phase=Phase.PHASE_1)
        results['phase_1'] = p1_result

        if p1_result.passed:
            # Phase 2 - continue from Phase 1 final equity
            p2_result = self.run(trades, starting_balance=p1_result.final_equity, phase=Phase.PHASE_2)
            results['phase_2'] = p2_result

            if p2_result.passed:
                # Funded
                funded_result = self.run(trades, starting_balance=p2_result.final_equity, phase=Phase.FUNDED)
                results['funded'] = funded_result

        return results

    @classmethod
    def from_yaml(cls, yaml_path: str, firm_name: str, program_name: str = None) -> 'PropFirmSimulator':
        """Load firm config from YAML file."""
        if not HAS_YAML:
            raise ImportError("PyYAML not installed. Install with: pip install pyyaml")

        with open(yaml_path) as f:
            data = yaml.safe_load(f)

        firm_data = data.get(firm_name) or next((v for k, v in data.items() if k.lower() == firm_name.lower()), None)
        if not firm_data:
            raise ValueError(f"Firm {firm_name} not found in {yaml_path}")

        programs = []
        for p in firm_data.get('programs', []):
            programs.append(FirmProgram(
                name=p['name'],
                fee=p['fee'],
                account_size=p.get('account_size', 100000),
                profit_split=p['funded']['profit_split'],
                p1_target_pct=p['phase_1']['target_pct'],
                p1_max_dd_pct=p['phase_1']['max_dd_pct'],
                p1_daily_dd_pct=p['phase_1']['daily_dd_pct'],
                p1_min_days=p['phase_1']['min_days'],
                p2_target_pct=p['phase_2']['target_pct'],
                p2_max_dd_pct=p['phase_2']['max_dd_pct'],
                p2_daily_dd_pct=p['phase_2']['daily_dd_pct'],
                p2_min_days=p['phase_2']['min_days'],
                funded_max_dd_pct=p['funded']['max_dd_pct'],
                funded_daily_dd_pct=p['funded']['daily_dd_pct'],
                funded_consistency_rule=p['funded'].get('consistency_rule'),
                funded_scaling_plan=p['funded'].get('scaling_plan', False),
                funded_max_allocation=p['funded'].get('max_allocation', 0),
                funded_payout_frequency=p['funded'].get('payout_frequency', 'monthly'),
                funded_activation_fee=p['funded'].get('activation_fee', 0),
                allow_bots=p['restrictions'].get('allow_bots', True),
                allow_ea=p['restrictions'].get('allow_ea', True),
                max_positions=p['restrictions'].get('max_positions', 200),
                news_filter=p['restrictions'].get('news_filter', False),
                weekend_hold=p['restrictions'].get('weekend_hold', True),
                leverage_limit=p['restrictions'].get('leverage_limit'),
            ))

        firm_config = FirmConfig(name=firm_data.get('name', firm_name), programs=programs)
        return cls(firm_config, program_name)


# Convenience function for quick testing
def simulate_trades(trades: list[dict], firm: str = "ftmo", program: str = None,
                    account_size: float = 100000) -> SimulationResult:
    """Quick simulation with built-in firm configs."""

    # Built-in configs for testing without YAML
    builtin = {
        "ftmo": FirmConfig("FTMO", [
            FirmProgram(
                name="100K 2-Step",
                fee=540,
                account_size=account_size,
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
                account_size=account_size,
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
                name="100K 1-Step",
                fee=150,
                account_size=account_size,
                profit_split=90,
                p1_target_pct=6, p1_max_dd_pct=4, p1_daily_dd_pct=3, p1_min_days=7,
                p2_target_pct=0, p2_max_dd_pct=0, p2_daily_dd_pct=0, p2_min_days=0,
                funded_max_dd_pct=4, funded_daily_dd_pct=3,
                funded_consistency_rule=None,
                funded_scaling_plan=True, funded_max_allocation=300000,
                funded_payout_frequency="monthly", funded_activation_fee=0,
                allow_bots=True, allow_ea=True, max_positions=20,
                news_filter=True, weekend_hold=False
            )
        ]),
        "topstep": FirmConfig("Topstep", [
            FirmProgram(
                name="100K 1-Step",
                fee=165,
                account_size=account_size,
                profit_split=90,
                p1_target_pct=6, p1_max_dd_pct=3, p1_daily_dd_pct=2, p1_min_days=5,
                p2_target_pct=0, p2_max_dd_pct=0, p2_daily_dd_pct=0, p2_min_days=0,
                funded_max_dd_pct=3, funded_daily_dd_pct=2,
                funded_consistency_rule=None,
                funded_scaling_plan=True, funded_max_allocation=300000,
                funded_payout_frequency="monthly", funded_activation_fee=0,
                allow_bots=True, allow_ea=True, max_positions=15,
                news_filter=True, weekend_hold=False
            )
        ]),
        "tradeify": FirmConfig("Tradeify", [
            FirmProgram(
                name="100K 2-Step",
                fee=297,
                account_size=account_size,
                profit_split=80,
                p1_target_pct=8, p1_max_dd_pct=10, p1_daily_dd_pct=5, p1_min_days=4,
                p2_target_pct=5, p2_max_dd_pct=10, p2_daily_dd_pct=5, p2_min_days=4,
                funded_max_dd_pct=10, funded_daily_dd_pct=5,
                funded_consistency_rule="max_daily_pct_of_total_profit: 30",
                funded_scaling_plan=True, funded_max_allocation=400000,
                funded_payout_frequency="biweekly", funded_activation_fee=0,
                allow_bots=True, allow_ea=True, max_positions=200,
                news_filter=False, weekend_hold=True
            )
        ]),
        "thetradingpit": FirmConfig("The Trading Pit", [
            FirmProgram(
                name="100K 2-Step",
                fee=349,
                account_size=account_size,
                profit_split=80,
                p1_target_pct=8, p1_max_dd_pct=10, p1_daily_dd_pct=5, p1_min_days=4,
                p2_target_pct=5, p2_max_dd_pct=10, p2_daily_dd_pct=5, p2_min_days=4,
                funded_max_dd_pct=10, funded_daily_dd_pct=5,
                funded_consistency_rule="max_daily_pct_of_total_profit: 30",
                funded_scaling_plan=True, funded_max_allocation=500000,
                funded_payout_frequency="biweekly", funded_activation_fee=0,
                allow_bots=True, allow_ea=True, max_positions=200,
                news_filter=False, weekend_hold=True
            )
        ]),
        "fundingpips": FirmConfig("Funding Pips", [
            FirmProgram(
                name="100K 2-Step",
                fee=297,
                account_size=account_size,
                profit_split=80,
                p1_target_pct=8, p1_max_dd_pct=10, p1_daily_dd_pct=5, p1_min_days=4,
                p2_target_pct=5, p2_max_dd_pct=10, p2_daily_dd_pct=5, p2_min_days=4,
                funded_max_dd_pct=10, funded_daily_dd_pct=5,
                funded_consistency_rule="max_daily_pct_of_total_profit: 30",
                funded_scaling_plan=True, funded_max_allocation=400000,
                funded_payout_frequency="biweekly", funded_activation_fee=0,
                allow_bots=True, allow_ea=True, max_positions=200,
                news_filter=False, weekend_hold=True
            )
        ]),
        "holaprime": FirmConfig("Hola Prime", [
            FirmProgram(
                name="100K 2-Step",
                fee=297,
                account_size=account_size,
                profit_split=80,
                p1_target_pct=8, p1_max_dd_pct=10, p1_daily_dd_pct=5, p1_min_days=4,
                p2_target_pct=5, p2_max_dd_pct=10, p2_daily_dd_pct=5, p2_min_days=4,
                funded_max_dd_pct=10, funded_daily_dd_pct=5,
                funded_consistency_rule="max_daily_pct_of_total_profit: 30",
                funded_scaling_plan=True, funded_max_allocation=500000,
                funded_payout_frequency="biweekly", funded_activation_fee=0,
                allow_bots=True, allow_ea=True, max_positions=200,
                news_filter=False, weekend_hold=True
            )
        ]),
        "fintokei": FirmConfig("Fintokei", [
            FirmProgram(
                name="100K 2-Step",
                fee=349,
                account_size=account_size,
                profit_split=80,
                p1_target_pct=8, p1_max_dd_pct=10, p1_daily_dd_pct=5, p1_min_days=4,
                p2_target_pct=5, p2_max_dd_pct=10, p2_daily_dd_pct=5, p2_min_days=4,
                funded_max_dd_pct=10, funded_daily_dd_pct=5,
                funded_consistency_rule="max_daily_pct_of_total_profit: 30",
                funded_scaling_plan=True, funded_max_allocation=500000,
                funded_payout_frequency="biweekly", funded_activation_fee=0,
                allow_bots=True, allow_ea=True, max_positions=200,
                news_filter=False, weekend_hold=True
            )
        ]),
        "hantec": FirmConfig("Hantec Markets", [
            FirmProgram(
                name="100K 2-Step",
                fee=297,
                account_size=account_size,
                profit_split=80,
                p1_target_pct=8, p1_max_dd_pct=10, p1_daily_dd_pct=5, p1_min_days=4,
                p2_target_pct=5, p2_max_dd_pct=10, p2_daily_dd_pct=5, p2_min_days=4,
                funded_max_dd_pct=10, funded_daily_dd_pct=5,
                funded_consistency_rule="max_daily_pct_of_total_profit: 30",
                funded_scaling_plan=True, funded_max_allocation=400000,
                funded_payout_frequency="biweekly", funded_activation_fee=0,
                allow_bots=True, allow_ea=True, max_positions=200,
                news_filter=False, weekend_hold=True
            )
        ]),
        "fexify": FirmConfig("Fexify", [
            FirmProgram(
                name="100K 2-Step",
                fee=297,
                account_size=account_size,
                profit_split=80,
                p1_target_pct=8, p1_max_dd_pct=10, p1_daily_dd_pct=5, p1_min_days=4,
                p2_target_pct=5, p2_max_dd_pct=10, p2_daily_dd_pct=5, p2_min_days=4,
                funded_max_dd_pct=10, funded_daily_dd_pct=5,
                funded_consistency_rule="max_daily_pct_of_total_profit: 30",
                funded_scaling_plan=True, funded_max_allocation=400000,
                funded_payout_frequency="biweekly", funded_activation_fee=0,
                allow_bots=True, allow_ea=True, max_positions=200,
                news_filter=False, weekend_hold=True
            )
        ]),
        "eightcap": FirmConfig("Eightcap", [
            FirmProgram(
                name="100K 2-Step",
                fee=297,
                account_size=account_size,
                profit_split=80,
                p1_target_pct=8, p1_max_dd_pct=10, p1_daily_dd_pct=5, p1_min_days=4,
                p2_target_pct=5, p2_max_dd_pct=10, p2_daily_dd_pct=5, p2_min_days=4,
                funded_max_dd_pct=10, funded_daily_dd_pct=5,
                funded_consistency_rule="max_daily_pct_of_total_profit: 30",
                funded_scaling_plan=True, funded_max_allocation=400000,
                funded_payout_frequency="biweekly", funded_activation_fee=0,
                allow_bots=True, allow_ea=True, max_positions=200,
                news_filter=False, weekend_hold=True
            )
        ]),
    }

    firm_config = builtin.get(firm.lower())
    if not firm_config:
        raise ValueError(f"Built-in firm {firm} not found. Available: {list(builtin.keys())}")

    # If no program specified, use the first one
    if program is None:
        program = firm_config.programs[0].name

    sim = PropFirmSimulator(firm_config, program)
    return sim.run(trades)


# Coin-flip baseline calculation
def coin_flip_baseline(program: FirmProgram) -> dict:
    """
    Calculate theoretical pass probability assuming random trading (coin flip).

    Formula:
        pass_prob = DD / (Target + DD)
        ev_per_ticket = pass_prob * profit_split * DD * balance / fee

    Args:
        program: FirmProgram with phase targets and DD limits

    Returns:
        Dict with phase_1_prob, phase_2_prob, overall_prob, ev_per_ticket, roi
    """
    # Phase 1
    p1_dd = program.p1_max_dd_pct / 100
    p1_target = program.p1_target_pct / 100
    p1_pass_prob = p1_dd / (p1_target + p1_dd) if (p1_target + p1_dd) > 0 else 0

    # Phase 2
    if program.p2_target_pct > 0 and program.p2_max_dd_pct > 0:
        p2_dd = program.p2_max_dd_pct / 100
        p2_target = program.p2_target_pct / 100
        p2_pass_prob = p2_dd / (p2_target + p2_dd) if (p2_target + p2_dd) > 0 else 0
    else:
        p2_pass_prob = 1.0  # No phase 2

    overall_prob = p1_pass_prob * p2_pass_prob

    # EV per ticket (assuming 100% profit target reached in funded)
    profit_split = program.profit_split / 100
    target_amount = program.p1_target_pct / 100 * program.account_size

    # Handle zero fee programs (e.g., Darwinex DarwinIA)
    if program.fee <= 0:
        ev_per_ticket = float('inf')
        roi = float('inf')
    else:
        ev_per_ticket = overall_prob * profit_split * target_amount / program.fee * 100
        roi = ev_per_ticket / program.fee

    return {
        'phase_1_prob': p1_pass_prob,
        'phase_2_prob': p2_pass_prob,
        'overall_prob': overall_prob,
        'ev_per_ticket': ev_per_ticket,
        'roi': roi,
    }


def compare_strategy_vs_coinflip(trades: list[dict], program: FirmProgram) -> dict:
    """
    Compare strategy simulation result vs coin-flip baseline.

    Returns:
        Dict with edge_ratio, strategy_result, baseline, recommendation
    """
    sim = PropFirmSimulator(FirmConfig("temp", [program]), program.name)
    result = sim.run_full_challenge(trades)

    baseline = coin_flip_baseline(program)

    # Get phase 1 result
    p1_result = result.get('phase_1')
    if not p1_result:
        return {'edge_ratio': 0, 'recommendation': 'NO_DATA'}

    # Calculate strategy EV (simplified - based on single run)
    pass_rate = 1.0 if p1_result.passed else 0.0
    profit_split = program.profit_split / 100
    target_amount = program.p1_target_pct / 100 * program.account_size
    strategy_ev = pass_rate * profit_split * target_amount / program.fee * 100

    edge_ratio = strategy_ev / baseline['ev_per_ticket'] if baseline['ev_per_ticket'] > 0 else 0

    if edge_ratio > 1.5:
        recommendation = "STRONG_EDGE"
    elif edge_ratio > 1.0:
        recommendation = "POSITIVE_EDGE"
    elif edge_ratio > 0.5:
        recommendation = "WEAK_EDGE"
    else:
        recommendation = "NO_EDGE"

    return {
        'edge_ratio': edge_ratio,
        'strategy_ev': strategy_ev,
        'baseline_ev': baseline['ev_per_ticket'],
        'strategy_passed': p1_result.passed,
        'strategy_max_dd': p1_result.max_drawdown_pct,
        'recommendation': recommendation,
    }


# =============================================================================
# START-DATE REPLAY MONTE CARLO (BuildAlpha-style)
# =============================================================================

@dataclass
class ReplaySimResult:
    """Result from a single start-date replay simulation."""
    passed: bool
    final_equity: float
    max_drawdown_pct: float
    days_to_target: Optional[int]
    total_trades: int
    start_date: date
    breaches: list[RuleBreach] = field(default_factory=list)
    daily_stats: list[DailyStats] = field(default_factory=list)


class StartDateReplayEngine:
    """
    BuildAlpha-style Start-Date Replay Monte Carlo Engine.

    Preserves exact temporal trade structure by replaying trades from
    different historical start dates. This is the core methodology used
    by BuildAlpha's Prop Firm Simulator.

    Key advantages over shuffle/block bootstrap:
    - Preserves autocorrelation and regime clustering in trades
    - No assumptions about trade independence
    - Naturally handles market regime transitions
    - Matches real prop firm experience: "what if I started on this date?"

    Usage:
        engine = StartDateReplayEngine(trades, firm_config, "100K 2-Step")
        result = engine.run(n_simulations=10000, phase=Phase.PHASE_1)
        print(f"Pass Rate: {result['pass_rate_pct']:.1f}%")
    """

    def __init__(self, trades: list[dict], firm_config: FirmConfig, program_name: str):
        """
        Initialize with trades and firm configuration.

        Args:
            trades: List of trade dicts with keys:
                - entry_time, exit_time (datetime)
                - symbol, direction, entry_price, exit_price
                - size, pnl, commission, swap
            firm_config: FirmConfig with programs
            program_name: Name of the program to simulate
        """
        # Sort trades chronologically by exit time
        self.trades = sorted(trades, key=lambda t: t['exit_time'])
        self.firm = firm_config
        self.program = next(
            (p for p in firm_config.programs if p.name == program_name),
            firm_config.programs[0]
        )

        if len(self.trades) < 10:
            raise ValueError(f"Need at least 10 trades for meaningful simulation, got {len(self.trades)}")

    def run(self, n_simulations: int = 10000, phase: Phase = Phase.PHASE_1,
            starting_balance: float = None) -> dict:
        """
        Run start-date replay Monte Carlo simulation.

        For each simulation:
        1. Randomly select a start index (start date) from trade list
        2. Take trades from that index forward, wrapping around if needed
        3. Simulate prop firm challenge day-by-day with full rule engine
        4. Record pass/fail, payout, days to target, max DD

        Args:
            n_simulations: Number of Monte Carlo simulations
            phase: Phase to simulate (PHASE_1, PHASE_2, FUNDED)
            starting_balance: Override starting balance (default: program account_size)

        Returns:
            Dict with aggregated statistics
        """
        if starting_balance is None:
            starting_balance = self.program.account_size

        config = self._get_phase_config(phase)
        min_start_idx = 0
        max_start_idx = len(self.trades) - 1

        results = []

        for sim_idx in range(n_simulations):
            # Random start index
            start_idx = np.random.randint(min_start_idx, max_start_idx + 1)

            # Run single simulation from this start date
            outcome = self._simulate_from_start(
                start_idx, config, starting_balance, phase
            )
            results.append(outcome)

            # Progress logging
            if (sim_idx + 1) % 2000 == 0:
                pass_rate = sum(1 for r in results if r.passed) / len(results) * 100
                print(f"  Progress: {sim_idx + 1}/{n_simulations}, Pass Rate: {pass_rate:.1f}%")

        return self._compile_results(results, starting_balance)

    def _simulate_from_start(self, start_idx: int, config, starting_balance: float,
                              phase: Phase) -> ReplaySimResult:
        """Simulate one prop firm challenge from a specific start trade."""
        # Build trade sequence: from start_idx to end, then wrap to beginning
        sim_trades = self.trades[start_idx:] + self.trades[:start_idx]

        # Parse datetime strings if needed
        for trade in sim_trades:
            if isinstance(trade['entry_time'], str):
                trade['entry_time'] = pd.to_datetime(trade['entry_time'])
            if isinstance(trade['exit_time'], str):
                trade['exit_time'] = pd.to_datetime(trade['exit_time'])

        start_date = sim_trades[0]['exit_time'].date() if sim_trades else date.today()

        # Group trades by day
        daily_pnl = {}
        daily_trades = {}
        equity_curve = [starting_balance]
        peak_equity = starting_balance
        max_dd_pct = 0.0

        current_equity = starting_balance
        current_day = None
        day_start_equity = starting_balance

        for trade in sim_trades:
            exit_time = trade['exit_time']
            trade_day = exit_time.date()
            trade_pnl = trade['pnl']

            # New day
            if trade_day != current_day:
                if current_day is not None:
                    daily_pnl[current_day] = current_equity - day_start_equity

                current_day = trade_day
                day_start_equity = current_equity
                daily_trades[current_day] = []

            daily_trades[current_day].append(trade)
            current_equity += trade_pnl
            equity_curve.append(current_equity)

            # Track peak and max DD
            if current_equity > peak_equity:
                peak_equity = current_equity

            dd_pct = (peak_equity - current_equity) / peak_equity * 100 if peak_equity > 0 else 0
            if dd_pct > max_dd_pct:
                max_dd_pct = dd_pct

        # Finalize last day
        if current_day is not None:
            daily_pnl[current_day] = current_equity - day_start_equity

        # Build daily stats with proper equity tracking
        daily_stats = []
        breaches = []
        trading_days = 0
        profitable_days = 0
        losing_days = 0

        sorted_days = sorted(daily_pnl.keys())

        # Build day-by-day equity curve
        day_equity = {}
        current_eq = starting_balance
        for day in sorted_days:
            day_equity[day] = current_eq + daily_pnl[day]
            current_eq = day_equity[day]

        # Track running peak for trailing max DD
        running_peak = starting_balance
        day_start_equity = starting_balance

        for day in sorted_days:
            pnl = daily_pnl[day]
            day_end_equity = day_equity[day]
            pnl_pct = pnl / day_start_equity * 100 if day_start_equity > 0 else 0

            day_trades = daily_trades.get(day, [])

            # Check daily DD
            if config.daily_dd_pct is not None and pnl_pct <= -config.daily_dd_pct:
                breaches.append(RuleBreach(
                    rule_type=RuleType.DAILY_DD,
                    severity=RuleSeverity.HARD_BREACH,
                    message=f"Daily DD {pnl_pct:.2f}% exceeds limit {config.daily_dd_pct}%",
                    day=day,
                    value=pnl_pct,
                    limit=-config.daily_dd_pct
                ))

            # Check max DD (trailing) - compare day end equity to running peak
            if day_end_equity > running_peak:
                running_peak = day_end_equity

            day_dd = (running_peak - day_end_equity) / running_peak * 100 if running_peak > 0 else 0
            if config.max_dd_pct is not None and day_dd >= config.max_dd_pct:
                breaches.append(RuleBreach(
                    rule_type=RuleType.MAX_DD,
                    severity=RuleSeverity.HARD_BREACH,
                    message=f"Max DD {day_dd:.2f}% exceeds limit {config.max_dd_pct}%",
                    day=day,
                    value=day_dd,
                    limit=config.max_dd_pct
                ))

            # Count trading days
            if len(day_trades) > 0:
                trading_days += 1
                if pnl > 0:
                    profitable_days += 1
                elif pnl < 0:
                    losing_days += 1

            daily_stats.append(DailyStats(
                date=day,
                starting_equity=day_start_equity,
                ending_equity=day_start_equity + pnl,
                daily_pnl=pnl,
                daily_pnl_pct=pnl_pct,
                max_drawdown_pct=day_dd,
                trades_count=len(day_trades),
                breaches=[b for b in breaches if b.day == day]
            ))

        # Check min trading days
        min_days = config.min_days if hasattr(config, 'min_days') else 0
        if trading_days < min_days:
            breaches.append(RuleBreach(
                rule_type=RuleType.MIN_TRADING_DAYS,
                severity=RuleSeverity.HARD_BREACH,
                message=f"Only {trading_days} trading days, minimum {min_days} required",
                value=trading_days,
                limit=min_days
            ))

        # Check profit target
        total_pnl_pct = (current_equity - starting_balance) / starting_balance * 100
        target_pct = config.target_pct if hasattr(config, 'target_pct') else config.p1_target_pct

        if total_pnl_pct >= target_pct:
            days_to_target = trading_days
        else:
            days_to_target = None

        # Check consistency rule (funded phase)
        if phase == Phase.FUNDED and self.program.funded_consistency_rule:
            try:
                rule_parts = self.program.funded_consistency_rule.split(":")
                if rule_parts[0].strip() == "max_daily_pct_of_total_profit":
                    max_pct = float(rule_parts[1].strip())
                    total_profit = sum(max(0, d.daily_pnl) for d in daily_stats)
                    if total_profit > 0:
                        max_daily_profit = max(max(0, d.daily_pnl) for d in daily_stats)
                        consistency_pct = max_daily_profit / total_profit * 100
                        if consistency_pct > max_pct:
                            breaches.append(RuleBreach(
                                rule_type=RuleType.CONSISTENCY,
                                severity=RuleSeverity.SOFT_BREACH,
                                message=f"Consistency rule breached: best day {consistency_pct:.1f}% of total profit > {max_pct}%",
                                value=consistency_pct,
                                limit=max_pct
                            ))
            except:
                pass

        # Check news filter
        if config.news_filter:
            breaches.append(RuleBreach(
                rule_type=RuleType.NEWS_FILTER,
                severity=RuleSeverity.INFO,
                message="News filter enabled — verify no trades during high-impact news",
                limit=0
            ))

        # Check weekend hold
        if not config.weekend_hold:
            for day, trades_list in daily_trades.items():
                if day.weekday() >= 5:  # Sat/Sun
                    for t in trades_list:
                        if t['entry_time'].date() != t['exit_time'].date():
                            breaches.append(RuleBreach(
                                rule_type=RuleType.WEEKEND_HOLD,
                                severity=RuleSeverity.HARD_BREACH,
                                message=f"Position held over weekend: {t['symbol']} entered {t['entry_time']}",
                                day=day
                            ))

        # Determine pass/fail
        hard_breaches = [b for b in breaches if b.severity == RuleSeverity.HARD_BREACH]
        passed = len(hard_breaches) == 0 and (days_to_target is not None or phase == Phase.FUNDED)

        return ReplaySimResult(
            passed=passed,
            final_equity=current_equity,
            max_drawdown_pct=max_dd_pct,
            days_to_target=days_to_target,
            total_trades=len(sim_trades),
            start_date=start_date,
            breaches=breaches,
            daily_stats=daily_stats
        )

    def _get_phase_config(self, phase: Phase):
        """Get config object for the phase (reuse from PropFirmSimulator)."""
        if phase == Phase.PHASE_1:
            return type('PhaseConfig', (), {
                'target_pct': self.program.p1_target_pct,
                'max_dd_pct': self.program.p1_max_dd_pct,
                'daily_dd_pct': self.program.p1_daily_dd_pct,
                'min_days': self.program.p1_min_days,
                'news_filter': self.program.news_filter,
                'weekend_hold': self.program.weekend_hold,
                'max_positions': self.program.max_positions,
            })()
        elif phase == Phase.PHASE_2:
            return type('PhaseConfig', (), {
                'target_pct': self.program.p2_target_pct,
                'max_dd_pct': self.program.p2_max_dd_pct,
                'daily_dd_pct': self.program.p2_daily_dd_pct,
                'min_days': self.program.p2_min_days,
                'news_filter': self.program.news_filter,
                'weekend_hold': self.program.weekend_hold,
                'max_positions': self.program.max_positions,
            })()
        else:  # FUNDED
            return type('PhaseConfig', (), {
                'target_pct': 0,
                'max_dd_pct': self.program.funded_max_dd_pct,
                'daily_dd_pct': self.program.funded_daily_dd_pct,
                'min_days': 0,
                'news_filter': self.program.news_filter,
                'weekend_hold': self.program.weekend_hold,
                'max_positions': self.program.max_positions,
            })()

    def _compile_results(self, results: list[ReplaySimResult], starting_balance: float) -> dict:
        """Compile aggregated statistics from all simulations."""
        n = len(results)
        passed_count = sum(1 for r in results if r.passed)
        pass_rate = passed_count / n * 100

        final_equities = np.array([r.final_equity for r in results])
        max_dds = np.array([r.max_drawdown_pct for r in results])
        days_to_target = [r.days_to_target for r in results if r.days_to_target is not None]

        # Payout estimates for passed simulations
        payouts = []
        for r in results:
            if r.passed and r.final_equity > starting_balance:
                profit = r.final_equity - starting_balance
                payout = profit * self.program.profit_split / 100
                payouts.append(payout)

        avg_payout = np.mean(payouts) if payouts else 0

        # Expected value per ticket
        target_amount = self.program.p1_target_pct / 100 * self.program.account_size
        profit_split = self.program.profit_split / 100

        if self.program.fee > 0:
            ev_per_ticket = (pass_rate / 100) * profit_split * target_amount / self.program.fee * 100
        else:
            ev_per_ticket = float('inf')

        return {
            'method': 'start_date_replay',
            'n_simulations': n,
            'pass_rate_pct': pass_rate,
            'breach_rate_pct': (n - passed_count) / n * 100,
            'mean_final_equity': float(np.mean(final_equities)),
            'median_final_equity': float(np.median(final_equities)),
            'p5_final_equity': float(np.percentile(final_equities, 5)),
            'p25_final_equity': float(np.percentile(final_equities, 25)),
            'p75_final_equity': float(np.percentile(final_equities, 75)),
            'p95_final_equity': float(np.percentile(final_equities, 95)),
            'mean_max_dd_pct': float(np.mean(max_dds)),
            'median_max_dd_pct': float(np.median(max_dds)),
            'p95_max_dd_pct': float(np.percentile(max_dds, 95)),
            'p99_max_dd_pct': float(np.percentile(max_dds, 99)),
            'median_days_to_target': float(np.median(days_to_target)) if days_to_target else None,
            'mean_days_to_target': float(np.mean(days_to_target)) if days_to_target else None,
            'avg_payout': float(avg_payout),
            'ev_per_ticket': float(ev_per_ticket),
            'profit_split_pct': self.program.profit_split,
            'fee': self.program.fee,
            'target_amount': target_amount,
            # Raw results for visualization
            'sample_final_equities': final_equities[:100].tolist(),
            'sample_max_dds': max_dds[:100].tolist(),
            'sample_start_dates': [r.start_date.isoformat() for r in results[:100]],
            'sample_passed': [r.passed for r in results[:100]],
        }


def run_start_date_replay(trades: list[dict], firm_config: FirmConfig, program_name: str,
                           n_simulations: int = 10000, phase: Phase = Phase.PHASE_1) -> dict:
    """
    Convenience function for start-date replay simulation.

    Args:
        trades: List of trade dicts from backtest
        firm_config: FirmConfig with programs
        program_name: Program name to simulate
        n_simulations: Number of Monte Carlo runs
        phase: Phase to simulate

    Returns:
        Dict with aggregated results
    """
    engine = StartDateReplayEngine(trades, firm_config, program_name)
    return engine.run(n_simulations, phase)


def compare_monte_carlo_methods(trades: list[dict], firm_config: FirmConfig, program_name: str,
                                 n_simulations: int = 5000) -> dict:
    """
    Compare all Monte Carlo methods side-by-side.

    Methods compared:
    1. Start-Date Replay (BuildAlpha-style) - NEW
    2. Block Bootstrap (existing)
    3. Regime-Aware (existing, if cache available)

    Returns:
        Dict with comparison results
    """
    from dash.quant_dash.core.monte_carlo import (
        MonteCarloEngine, MonteCarloConfig, run_prop_simulation
    )
    from dash.quant_dash.core.trade_schema import TradeList, Trade as QDTrade
    import pandas as pd

    program = next(p for p in firm_config.programs if p.name == program_name)

    # Convert trades to TradeList for existing engines
    trade_list = TradeList([
        QDTrade(
            entry_time=pd.to_datetime(t['entry_time']),
            exit_time=pd.to_datetime(t['exit_time']),
            symbol=t['symbol'],
            direction='long' if t.get('direction', 'long') == 'long' else 'short',
            entry_price=t['entry_price'],
            exit_price=t['exit_price'],
            size=t['size'],
            pnl=t['pnl'],
            commission=t.get('commission', 0),
            swap=t.get('swap', 0),
        )
        for t in trades
    ])

    # Firm config for prop sim
    firm_dict = {
        'max_dd_pct': program.p1_max_dd_pct / 100,
        'daily_dd_pct': program.p1_daily_dd_pct / 100,
        'target_pct': program.p1_target_pct / 100,
    }

    results = {}

    # 1. Start-Date Replay (NEW - BuildAlpha style)
    print("Running Start-Date Replay...")
    engine = StartDateReplayEngine(trades, firm_config, program_name)
    results['start_date_replay'] = engine.run(n_simulations, Phase.PHASE_1)

    # 2. Block Bootstrap (existing)
    print("Running Block Bootstrap...")
    config = MonteCarloConfig(
        n_simulations=n_simulations,
        method="block_bootstrap",
        block_size=5,
        starting_balance=program.account_size,
        ruin_threshold=program.p1_max_dd_pct / 100,
        blowup_threshold=program.p1_max_dd_pct / 50,
    )
    mc_engine = MonteCarloEngine(n_simulations=n_simulations)
    mc_result = mc_engine.run(trade_list, config)

    # Prop firm simulation on block bootstrap
    prop_result = run_prop_simulation(trade_list, firm_dict, n_simulations)

    # Calculate EV per ticket for block_bootstrap
    ev_bb = prop_result.get('pass_rate', 0) / 100 * program.profit_split / 100 * program.account_size * 0.10 / program.fee * 100

    results['block_bootstrap'] = {
        'method': 'block_bootstrap',
        'n_simulations': n_simulations,
        'pass_rate_pct': prop_result.get('pass_rate', 0),
        'profit_probability': mc_result.profit_probability,
        'ruin_probability': mc_result.ruin_probability,
        'expected_max_dd': mc_result.expected_max_dd,
        'worst_case_dd': mc_result.worst_case_dd,
        'max_drawdown_percentiles': mc_result.max_drawdown_pct,
        'ev_per_ticket': ev_bb,
    }

    # 3. Shuffle (baseline)
    print("Running Shuffle...")
    config_shuffle = MonteCarloConfig(
        n_simulations=n_simulations,
        method="shuffle",
        starting_balance=program.account_size,
        ruin_threshold=program.p1_max_dd_pct / 100,
        blowup_threshold=program.p1_max_dd_pct / 50,
    )
    mc_result_shuffle = mc_engine.run(trade_list, config_shuffle)
    prop_result_shuffle = run_prop_simulation(trade_list, firm_dict, n_simulations)

    # Calculate EV per ticket for shuffle
    ev_shuffle = prop_result_shuffle.get('pass_rate', 0) / 100 * program.profit_split / 100 * program.account_size * 0.10 / program.fee * 100

    results['shuffle'] = {
        'method': 'shuffle',
        'n_simulations': n_simulations,
        'pass_rate_pct': prop_result_shuffle.get('pass_rate', 0),
        'profit_probability': mc_result_shuffle.profit_probability,
        'ruin_probability': mc_result_shuffle.ruin_probability,
        'expected_max_dd': mc_result_shuffle.expected_max_dd,
        'worst_case_dd': mc_result_shuffle.worst_case_dd,
        'ev_per_ticket': ev_shuffle,
    }

    # Coin-flip baseline
    baseline = coin_flip_baseline(program)
    results['coin_flip_baseline'] = baseline

    # Summary comparison
    print("\n=== MONTE CARLO METHOD COMPARISON ===")
    for method, res in results.items():
        if method == 'coin_flip_baseline':
            continue
        pass_rate = res.get('pass_rate_pct', 0)
        edge = pass_rate / baseline['overall_prob'] / 100 if baseline['overall_prob'] > 0 else 0
        print(f"  {method}: Pass Rate = {pass_rate:.1f}%, Edge Ratio = {edge:.2f}")

    return results


if __name__ == "__main__":
    # Quick demo with synthetic trades
    from datetime import datetime, timedelta
    import random

    # Generate synthetic profitable trades
    trades = []
    base_time = datetime(2024, 1, 1)
    equity = 100000

    for i in range(100):
        day_offset = i // 3  # ~3 trades per day
        hour = random.randint(9, 16)
        minute = random.randint(0, 59)

        entry = base_time + timedelta(days=day_offset, hours=hour, minutes=minute)
        exit = entry + timedelta(minutes=random.randint(15, 240))

        # Slightly profitable on average
        pnl = random.uniform(-500, 800)
        equity += pnl

        trades.append({
            'entry_time': entry,
            'exit_time': exit,
            'symbol': 'EURUSD',
            'direction': 'long' if random.random() > 0.5 else 'short',
            'entry_price': 1.0800 + random.uniform(-0.01, 0.01),
            'exit_price': 1.0800 + random.uniform(-0.01, 0.01),
            'size': 1.0,
            'pnl': pnl,
            'commission': 7.0,
            'swap': 0.0
        })

    # Test multiple firms
    for firm in ["ftmo", "fundednext", "apex", "topstep"]:
        print(f"\n{'='*60}")
        result = simulate_trades(trades, firm=firm, account_size=100000)
        print(result.summary())