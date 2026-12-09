"""
Router Simulator — Trishul Quant Dash

Simulates Meta EA router logic:
- Strategy-to-account assignment
- Firm rule enforcement
- Kill switch monitoring
- Monthly/annual payout projection
- Cost per payout optimization
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
from enum import Enum
import numpy as np
import pandas as pd
from collections import defaultdict
import logging

logger = logging.getLogger(__name__)


class AccountStatus(Enum):
    ACTIVE = "active"
    PHASE_1 = "phase_1"
    PHASE_2 = "phase_2"
    FUNDED = "funded"
    BREACHED = "breached"
    PAUSED = "paused"


# Aliases for backward compatibility
RouterAccount = FirmAccount = None  # Will be set after class definitions
RouterSimulationResult = RouterResult = None  # Will be set after class definitions


@dataclass
class FirmAccount:
    """Single prop firm challenge/funded account"""
    firm: str
    program: str
    account_id: str
    account_size: float
    status: AccountStatus = AccountStatus.PHASE_1

    # Current state
    balance: float = 0.0
    high_water_mark: float = 0.0
    daily_pnl: float = 0.0
    daily_trades: int = 0
    total_pnl: float = 0.0
    max_drawdown: float = 0.0
    days_traded: int = 0
    consecutive_losses: int = 0

    # Strategy assignment
    strategy: str = ""
    strategy_trades: List = field(default_factory=list)

    # Phase tracking
    phase_1_passed: bool = False
    phase_2_passed: bool = False

    def __post_init__(self):
        self.balance = self.account_size
        self.high_water_mark = self.account_size


@dataclass
class FirmRules:
    """Prop firm rules for simulation"""
    firm: str
    program: str
    fee: float
    account_size: float
    profit_target_pct: float
    max_dd_pct: float
    daily_dd_pct: float
    daily_dd_type: str = "trailing"  # "static", "trailing"
    min_trading_days: int = 0
    max_trading_days: Optional[int] = None
    consistency_rule_pct: Optional[float] = None
    profit_split_pct: float = 0.80
    scaling_plan: bool = True
    max_allocation: float = 500000
    payout_frequency: str = "biweekly"
    allowed_strategies: List[str] = field(default_factory=list)
    allowed_instruments: List[str] = field(default_factory=list)
    ea_allowed: bool = True
    weekend_hold: bool = True
    trailing_lock_pct: float = 0.0  # Trailing DD lock threshold (e.g., 0.05 = lock at 5% profit)


@dataclass
class RouterConfig:
    """Router simulation configuration"""
    strategies: Dict[str, List]  # strategy_name -> list of daily PnL samples
    firm_accounts: Dict[str, int]  # "Firm_Program" -> number of accounts
    max_positions_per_account: int = 1
    correlation_threshold: float = 0.5
    starting_capital: float = 100000
    trade_frequency: str = "daily"  # "daily", "intraday"


@dataclass
class DailyRouterState:
    """State of router at end of day"""
    date: str
    active_accounts: int
    total_pnl: float
    total_balance: float
    accounts_by_status: Dict[str, int]
    strategy_allocations: Dict[str, int]
    payouts_today: float
    fees_paid: float


@dataclass
class RouterResult:
    """Result of router simulation"""
    config: RouterConfig
    days_simulated: int
    daily_states: List[DailyRouterState]

    # Aggregate metrics
    total_payouts: float
    total_fees: float
    net_profit: float
    cost_per_payout: float
    roi_pct: float

    # Account metrics
    final_accounts: Dict[str, FirmAccount]
    accounts_breached: int
    accounts_funded: int
    accounts_active: int

    # Strategy metrics
    strategy_pnl: Dict[str, float]
    strategy_allocations: Dict[str, int]
    strategy_payouts: Dict[str, float]

    # Firm metrics
    firm_payouts: Dict[str, float]
    firm_accounts_used: Dict[str, int]
    firm_roi: Dict[str, float]

    # Risk metrics
    max_portfolio_dd: float
    avg_active_accounts: float
    account_utilization_pct: float


class RouterSimulator:
    """
    Simulates Meta EA router with firm rules.

    Router Logic:
    1. Each account runs ONE strategy at a time
    2. Strategy assignment based on:
       - Instrument compatibility (futures ↔ futures firms, CFD ↔ CFD firms)
       - DD correlation (strategies on same firm must have DD corr < 0.5)
       - EV per ticket (prefer firms with highest edge ratio)
    3. Position sizing per instruments.yaml and firm rules
    4. Kill switches: Daily DD, max DD, consecutive losses
    5. Phase progression: Challenge → Funded → Scaling
    """

    def __init__(self, config: RouterConfig, firm_rules: Dict[str, FirmRules]):
        self.config = config
        self.firm_rules = firm_rules
        self.accounts: List[FirmAccount] = []
        self.daily_states: List[DailyRouterState] = []
        self.day = 0

        self._initialize_accounts()

    def _initialize_accounts(self):
        """Create accounts for each firm program"""
        account_id = 0
        for firm_program, count in self.config.firm_accounts.items():
            # Parse firm and program from key (e.g., "FTMO_100K_2Step")
            parts = firm_program.split("_")
            firm = parts[0]
            program = "_".join(parts[1:])

            rules_key = f"{firm}_{program}"
            rules = self.firm_rules.get(rules_key)

            if not rules:
                logger.warning(f"No rules found for {rules_key}, using defaults")
                rules = FirmRules(
                    firm=firm, program=program, fee=500, account_size=100000,
                    profit_target_pct=0.08, max_dd_pct=0.10, daily_dd_pct=0.05,
                    min_trading_days=4, profit_split_pct=0.80
                )

            for i in range(count):
                account = FirmAccount(
                    firm=firm,
                    program=program,
                    account_id=f"{firm}_{program}_{account_id}",
                    account_size=rules.account_size,
                    status=AccountStatus.PHASE_1
                )
                self.accounts.append(account)
                account_id += 1

        logger.info(f"Initialized {len(self.accounts)} accounts across {len(self.config.firm_accounts)} firm programs")

    def assign_strategies(self, strategy_correlations: Optional[Dict] = None):
        """
        Assign strategies to accounts optimally.

        Rules:
        - Each account gets ONE strategy
        - Strategies on same firm must have DD correlation < threshold
        - Prefer higher EV firms for better strategies
        - Futures strategies → futures firms, CFD → CFD firms
        """
        # Rank strategies by expected EV (Sharpe * profit_factor * win_rate)
        strategy_scores = {}
        for name, trades in self.config.strategies.items():
            if len(trades) == 0:
                strategy_scores[name] = -999
                continue

            pnls = np.array([t.get('pnl', 0) for t in trades])
            wins = pnls[pnls > 0]
            losses = pnls[pnls < 0]

            win_rate = len(wins) / len(pnls) if len(pnls) > 0 else 0
            avg_win = wins.mean() if len(wins) > 0 else 0
            avg_loss = losses.mean() if len(losses) > 0 else -1
            profit_factor = abs(avg_win / avg_loss) if avg_loss != 0 else 0

            # Approximate Sharpe
            sharpe = pnls.mean() / pnls.std() * np.sqrt(252) if pnls.std() > 0 else 0

            strategy_scores[name] = sharpe * profit_factor * win_rate

        sorted_strategies = sorted(strategy_scores.keys(), key=lambda x: strategy_scores[x], reverse=True)

        # Group accounts by firm
        accounts_by_firm = defaultdict(list)
        for acc in self.accounts:
            if acc.status != AccountStatus.BREACHED:
                accounts_by_firm[acc.firm].append(acc)

        # Assign strategies greedily
        assigned = set()
        for strategy in sorted_strategies:
            if strategy in assigned:
                continue

            best_account = None
            best_score = -1

            for firm, accounts in accounts_by_firm.items():
                for acc in accounts:
                    if acc.strategy:  # Already assigned
                        continue

                    # Check instrument compatibility
                    rules = self.firm_rules.get(f"{firm}_{acc.program}")
                    if rules and rules.allowed_instruments:
                        # Would need strategy instrument info
                        pass

                    # Check correlation with other strategies on same firm
                    if strategy_correlations:
                        compatible = True
                        for other_acc in accounts:
                            if other_acc.strategy and other_acc.strategy != strategy:
                                corr = strategy_correlations.get((strategy, other_acc.strategy), 0)
                                if corr >= self.config.correlation_threshold:
                                    compatible = False
                                    break
                        if not compatible:
                            continue

                    # Score: firm EV * strategy score
                    firm_ev = rules.profit_split_pct * rules.account_size * rules.max_dd_pct / rules.fee if rules else 0
                    score = firm_ev * strategy_scores[strategy]

                    if score > best_score:
                        best_score = score
                        best_account = acc

            if best_account:
                best_account.strategy = strategy
                assigned.add(strategy)
                logger.info(f"Assigned {strategy} to {best_account.account_id}")

        # Assign remaining unassigned strategies to any free account
        for strategy in sorted_strategies:
            if strategy in assigned:
                continue
            for acc in self.accounts:
                if not acc.strategy and acc.status != AccountStatus.BREACHED:
                    acc.strategy = strategy
                    assigned.add(strategy)
                    logger.info(f"Assigned {strategy} to {acc.account_id} (fallback)")
                    break

    def simulate_day(self, daily_pnls: Dict[str, float]) -> DailyRouterState:
        """
        Simulate one trading day.

        daily_pnls: {strategy_name: pnl_for_day}
        """
        self.day += 1
        date_str = f"Day_{self.day}"

        total_pnl = 0.0
        total_balance = 0.0
        payouts_today = 0.0
        fees_paid = 0.0
        accounts_by_status = defaultdict(int)
        strategy_allocations = defaultdict(int)
        active_count = 0

        for acc in self.accounts:
            accounts_by_status[acc.status.value] += 1

            if acc.status == AccountStatus.BREACHED:
                continue

            if not acc.strategy:
                continue

            active_count += 1
            strategy_allocations[acc.strategy] += 1

            # Get PnL for this account's strategy
            strategy_pnl = daily_pnls.get(acc.strategy, 0)

            # Scale PnL to account size (simplified)
            pnl_scaled = strategy_pnl * (acc.account_size / self.config.starting_capital)

            # Apply commission/costs
            rules = self.firm_rules.get(f"{acc.firm}_{acc.program}")
            if rules:
                # Estimate trades per day
                trades_today = max(1, int(len(self.config.strategies.get(acc.strategy, [])) / max(1, self.day)))
                cost = trades_today * 2.5  # $2.50 per trade
                pnl_scaled -= cost
                fees_paid += cost

            # Update account
            acc.daily_pnl = pnl_scaled
            acc.balance += pnl_scaled
            acc.total_pnl += pnl_scaled
            acc.daily_trades = trades_today if 'trades_today' in locals() else 1
            acc.days_traded += 1

            # Update high water mark
            if acc.balance > acc.high_water_mark:
                acc.high_water_mark = acc.balance

            # Track drawdown
            current_dd = (acc.high_water_mark - acc.balance) / acc.high_water_mark if acc.high_water_mark > 0 else 0
            acc.max_drawdown = max(acc.max_drawdown, current_dd)

            # Check daily drawdown breach
            daily_dd_limit = rules.daily_dd_pct if rules else 0.05
            if rules and rules.daily_dd_type == "trailing":
                if rules.trailing_lock_pct > 0 and acc.high_water_mark >= acc.account_size * (1 + rules.trailing_lock_pct):
                    daily_dd_limit = rules.daily_dd_pct
                    dd_base = acc.account_size
                else:
                    dd_base = acc.high_water_mark
            else:
                dd_base = acc.account_size

            daily_dd = (dd_base - acc.balance) / dd_base if dd_base > 0 else 0
            if daily_dd > daily_dd_limit:
                acc.status = AccountStatus.BREACHED
                logger.info(f"Account {acc.account_id} breached daily DD: {daily_dd:.2%} > {daily_dd_limit:.2%}")
                continue

            # Check max drawdown breach
            max_dd_limit = rules.max_dd_pct if rules else 0.10
            if current_dd > max_dd_limit:
                acc.status = AccountStatus.BREACHED
                logger.info(f"Account {acc.account_id} breached max DD: {current_dd:.2%} > {max_dd_limit:.2%}")
                continue

            # Track consecutive losses
            if pnl_scaled < 0:
                acc.consecutive_losses += 1
                if acc.consecutive_losses >= 10:  # Kill switch: 10 consecutive loss days
                    acc.status = AccountStatus.BREACHED
                    logger.info(f"Account {acc.account_id} breached: 10 consecutive loss days")
                    continue
            else:
                acc.consecutive_losses = 0

            # Check phase progression
            if acc.status == AccountStatus.PHASE_1:
                target = rules.profit_target_pct if rules else 0.08
                if (acc.balance - acc.account_size) / acc.account_size >= target:
                    if acc.days_traded >= (rules.min_trading_days if rules else 4):
                        acc.status = AccountStatus.PHASE_2
                        acc.phase_1_passed = True
                        acc.high_water_mark = acc.balance
                        logger.info(f"Account {acc.account_id} passed Phase 1")

            elif acc.status == AccountStatus.PHASE_2:
                target = rules.profit_target_pct * 0.5 if rules else 0.05  # Usually 50% of phase 1
                if (acc.balance - acc.account_size) / acc.account_size >= target:
                    if acc.days_traded >= (rules.min_trading_days if rules else 4):
                        acc.status = AccountStatus.FUNDED
                        acc.phase_2_passed = True
                        logger.info(f"Account {acc.account_id} PASSED CHALLENGE - FUNDED!")

            elif acc.status == AccountStatus.FUNDED:
                # Check for payout
                if rules and self.day % 14 == 0:  # Biweekly payout
                    profit = acc.balance - acc.account_size
                    if profit > 0:
                        payout = profit * rules.profit_split_pct
                        acc.balance -= payout
                        acc.high_water_mark = acc.balance
                        payouts_today += payout
                        logger.info(f"Account {acc.account_id} payout: ${payout:,.2f}")

            total_pnl += pnl_scaled
            total_balance += acc.balance

        # Create daily state
        state = DailyRouterState(
            date=date_str,
            active_accounts=active_count,
            total_pnl=total_pnl,
            total_balance=total_balance,
            accounts_by_status=dict(accounts_by_status),
            strategy_allocations=dict(strategy_allocations),
            payouts_today=payouts_today,
            fees_paid=fees_paid
        )
        self.daily_states.append(state)

        return state

    def simulate(self, n_days: int = 252, strategy_daily_pnls: Optional[Dict[str, List[float]]] = None) -> RouterResult:
        """
        Run simulation for n_days.

        If strategy_daily_pnls provided, use those daily PnL sequences.
        Otherwise, sample from strategy trade distributions.
        """
        logger.info(f"Starting router simulation for {n_days} days")

        # Prepare daily PnL generators
        if strategy_daily_pnls is None:
            strategy_daily_pnls = self._generate_daily_pnls()

        # Assign strategies to accounts
        self.assign_strategies()

        # Run simulation
        for day in range(n_days):
            # Sample daily PnL for each strategy
            daily_pnls = {}
            for strategy, pnl_samples in strategy_daily_pnls.items():
                if pnl_samples:
                    daily_pnls[strategy] = np.random.choice(pnl_samples)
                else:
                    daily_pnls[strategy] = 0

            self.simulate_day(daily_pnls)

            # Progress log
            if (day + 1) % 63 == 0:  # Quarterly
                active = sum(1 for a in self.accounts if a.status != AccountStatus.BREACHED)
                funded = sum(1 for a in self.accounts if a.status == AccountStatus.FUNDED)
                logger.info(f"Day {day+1}: Active={active}, Funded={funded}")

        return self._compile_results(n_days)

    def _generate_daily_pnls(self) -> Dict[str, List[float]]:
        """Generate daily PnL samples from trade data"""
        result = {}
        for strategy, trades in self.config.strategies.items():
            if not trades:
                result[strategy] = [0]
                continue

            # Group trades by day and sum PnL
            daily = defaultdict(float)
            for t in trades:
                exit_time = t.get('exit_time')
                if isinstance(exit_time, str):
                    exit_time = pd.to_datetime(exit_time)
                day_key = exit_time.date()
                daily[day_key] += t.get('pnl', 0)

            result[strategy] = list(daily.values()) if daily else [0]

        return result

    def _compile_results(self, n_days: int) -> RouterResult:
        """Compile final simulation results"""
        # Aggregate metrics
        total_payouts = sum(s.payouts_today for s in self.daily_states)
        total_fees = sum(s.fees_paid for s in self.daily_states)

        # Initial fees paid
        initial_fees = sum(
            self.firm_rules.get(f"{a.firm}_{a.program}",
                FirmRules(firm="Unknown", program="Unknown", fee=500, account_size=100000,
                         profit_target_pct=0.08, max_dd_pct=0.10, daily_dd_pct=0.05)).fee
            for a in self.accounts
        )
        total_fees += initial_fees

        net_profit = total_payouts - total_fees
        roi = net_profit / total_fees * 100 if total_fees > 0 else 0
        cost_per_payout = total_fees / max(1, sum(1 for s in self.daily_states if s.payouts_today > 0))

        # Account counts
        accounts_breached = sum(1 for a in self.accounts if a.status == AccountStatus.BREACHED)
        accounts_funded = sum(1 for a in self.accounts if a.status == AccountStatus.FUNDED)
        accounts_active = sum(1 for a in self.accounts if a.status not in [AccountStatus.BREACHED, AccountStatus.PAUSED])

        # Strategy metrics
        strategy_pnl = defaultdict(float)
        strategy_allocations = defaultdict(int)
        strategy_payouts = defaultdict(float)

        for acc in self.accounts:
            if acc.strategy:
                strategy_pnl[acc.strategy] += acc.total_pnl
                strategy_allocations[acc.strategy] += 1

        # Firm metrics
        firm_payouts = defaultdict(float)
        firm_accounts_used = defaultdict(int)
        firm_roi = defaultdict(float)

        for acc in self.accounts:
            firm_key = f"{acc.firm}_{acc.program}"
            firm_accounts_used[firm_key] += 1
            if acc.status == AccountStatus.FUNDED:
                firm_payouts[firm_key] += sum(
                    s.payouts_today for s in self.daily_states
                    if any(a.account_id == acc.account_id for a in self.accounts)  # Simplified
                )

        # Portfolio max DD
        max_portfolio_dd = 0
        total_balance_series = [s.total_balance for s in self.daily_states]
        if total_balance_series:
            peak = total_balance_series[0]
            for bal in total_balance_series:
                if bal > peak:
                    peak = bal
                dd = (peak - bal) / peak if peak > 0 else 0
                max_portfolio_dd = max(max_portfolio_dd, dd)

        avg_active = np.mean([s.active_accounts for s in self.daily_states]) if self.daily_states else 0
        utilization = avg_active / len(self.accounts) * 100 if self.accounts else 0

        return RouterResult(
            config=self.config,
            days_simulated=n_days,
            daily_states=self.daily_states,
            total_payouts=total_payouts,
            total_fees=total_fees,
            net_profit=net_profit,
            cost_per_payout=cost_per_payout,
            roi_pct=roi,
            final_accounts={a.account_id: a for a in self.accounts},
            accounts_breached=accounts_breached,
            accounts_funded=accounts_funded,
            accounts_active=accounts_active,
            strategy_pnl=dict(strategy_pnl),
            strategy_allocations=dict(strategy_allocations),
            strategy_payouts=dict(strategy_payouts),
            firm_payouts=dict(firm_payouts),
            firm_accounts_used=dict(firm_accounts_used),
            firm_roi=dict(firm_roi),
            max_portfolio_dd=max_portfolio_dd,
            avg_active_accounts=avg_active,
            account_utilization_pct=utilization
        )

    def summary(self) -> str:
        """Print simulation summary"""
        if not self.daily_states:
            return "No simulation run yet"

        result = self._compile_results(len(self.daily_states))

        lines = [
            "=" * 70,
            "ROUTER SIMULATION SUMMARY",
            "=" * 70,
            f"Days Simulated:     {result.days_simulated}",
            f"Initial Accounts:   {len(self.accounts)}",
            f"Active Accounts:    {result.accounts_active}",
            f"Funded Accounts:    {result.accounts_funded}",
            f"Breached Accounts:  {result.accounts_breached}",
            f"",
            f"Total Payouts:      ${result.total_payouts:,.2f}",
            f"Total Fees:         ${result.total_fees:,.2f}",
            f"Net Profit:         ${result.net_profit:,.2f}",
            f"Cost per Payout:    ${result.cost_per_payout:,.2f}",
            f"ROI:                {result.roi_pct:.1f}%",
            f"",
            f"Max Portfolio DD:   {result.max_portfolio_dd:.2%}",
            f"Avg Active Accounts: {result.avg_active_accounts:.1f}",
            f"Account Utilization: {result.account_utilization_pct:.1f}%",
            f"",
            "Strategy Allocations:",
        ]

        for strat, count in sorted(result.strategy_allocations.items(), key=lambda x: -x[1]):
            pnl = result.strategy_pnl.get(strat, 0)
            lines.append(f"  {strat:<25} {count:>2} accounts  PnL: ${pnl:>10,.0f}")

        lines.extend([
            "",
            "Firm Accounts:",
        ])

        for firm, count in sorted(result.firm_accounts_used.items(), key=lambda x: -x[1]):
            lines.append(f"  {firm:<30} {count:>2} accounts")

        lines.append("=" * 70)
        return "\n".join(lines)


def simulate_router(
    strategies: Dict[str, List],
    firm_accounts: Dict[str, int],
    firm_rules: Dict[str, FirmRules],
    n_days: int = 252,
    **kwargs
) -> RouterResult:
    """Convenience function to run router simulation"""
    config = RouterConfig(
        strategies=strategies,
        firm_accounts=firm_accounts,
        **kwargs
    )
    sim = RouterSimulator(config, firm_rules)
    return sim.simulate(n_days)


# Aliases for backward compatibility
RouterAccount = FirmAccount
RouterSimulationResult = RouterResult


if __name__ == "__main__":
    # Quick test
    import random
    random.seed(42)
    np.random.seed(42)

    # Create mock strategies with trade objects (not floats)
    def make_strategy_trades(name: str, avg_daily: float, vol: float, n_days: int = 252, trades_per_day: int = 3):
        """Generate synthetic trade objects with exit_time and pnl"""
        trades = []
        base_date = pd.Timestamp("2024-01-01")
        for day in range(n_days):
            day_pnl = np.random.normal(avg_daily, vol)
            date = base_date + pd.Timedelta(days=day)
            # Split daily PnL across multiple trades
            for i in range(trades_per_day):
                trade_pnl = day_pnl / trades_per_day + np.random.normal(0, vol * 0.1)
                trades.append({
                    'entry_time': (date + pd.Timedelta(hours=9, minutes=30*i)).isoformat(),
                    'exit_time': (date + pd.Timedelta(hours=9, minutes=30*i + 30)).isoformat(),
                    'symbol': 'NQ' if 'NQ' in name else ('ES' if 'ES' in name else ('GC' if 'GC' in name else ('US30' if 'US30' in name else 'XAUUSD'))),
                    'direction': 'long' if trade_pnl > 0 else 'short',
                    'entry_price': 100.0,
                    'exit_price': 100.0 + trade_pnl / 10,
                    'size': 1.0,
                    'pnl': trade_pnl,
                    'commission': -2.5,
                    'swap': 0.0,
                    'strategy': name,
                    'account': '',
                    'ticket': f'{name}_{day}_{i}',
                    'tags': []
                })
        return trades

    strategies = {
        "Trend_NQ_1h": make_strategy_trades("Trend_NQ_1h", 200, 500),
        "Breakout_ES_15m": make_strategy_trades("Breakout_ES_15m", 150, 400),
        "MeanRev_GC_4h": make_strategy_trades("MeanRev_GC_4h", 100, 300),
        "Scalper_US30_5m": make_strategy_trades("Scalper_US30_5m", 50, 200),
        "Swing_XAUUSD_D1": make_strategy_trades("Swing_XAUUSD_D1", 300, 600),
    }

    # Firm accounts
    firm_accounts = {
        "FTMO_100K_2Step": 3,
        "FundedNext_100K_2Step": 2,
        "Apex_100K": 2,
        "Topstep_100K": 2,
        "PipFarm_100K": 5,  # Cheap perpetual
    }

    # Firm rules
    firm_rules = {
        "FTMO_100K_2Step": FirmRules(
            firm="FTMO", program="100K_2Step", fee=500, account_size=100000,
            profit_target_pct=0.10, max_dd_pct=0.10, daily_dd_pct=0.05,
            daily_dd_type="static", min_trading_days=4,
            profit_split_pct=0.80, scaling_plan=True
        ),
        "FundedNext_100K_2Step": FirmRules(
            firm="FundedNext", program="100K_2Step", fee=495, account_size=100000,
            profit_target_pct=0.08, max_dd_pct=0.10, daily_dd_pct=0.05,
            daily_dd_type="trailing", min_trading_days=5,
            profit_split_pct=0.80, scaling_plan=True
        ),
        "Apex_100K": FirmRules(
            firm="Apex", program="100K", fee=325, account_size=100000,
            profit_target_pct=0.06, max_dd_pct=0.03, daily_dd_pct=0.015,
            daily_dd_type="trailing", min_trading_days=0,
            profit_split_pct=0.90, scaling_plan=True, trailing_lock_pct=0.0
        ),
        "Topstep_100K": FirmRules(
            firm="Topstep", program="100K", fee=375, account_size=100000,
            profit_target_pct=0.06, max_dd_pct=0.03, daily_dd_pct=0.015,
            daily_dd_type="trailing", min_trading_days=0,
            profit_split_pct=0.80, scaling_plan=True, trailing_lock_pct=0.0
        ),
        "PipFarm_100K": FirmRules(
            firm="PipFarm", program="100K", fee=15, account_size=100000,
            profit_target_pct=0.08, max_dd_pct=0.08, daily_dd_pct=0.05,
            daily_dd_type="static", min_trading_days=0,
            profit_split_pct=0.80, scaling_plan=False
        ),
    }

    sim = RouterSimulator(RouterConfig(strategies=strategies, firm_accounts=firm_accounts), firm_rules)
    result = sim.simulate(n_days=126)
    print(sim.summary())