"""
Rules Engine: Enforces prop-firm challenge/funded-account rules during backtest.

Ported from Rolex Bot's propfirm-Full/core/rules_engine.py and adapted for Trishul.
Loads firm-specific limits from config/firms.yaml and tracks account state
so trades can be blocked BEFORE they would breach a limit, rather than
reacting after the fact. Exact same logic as live trading loop.
"""

from __future__ import annotations

import yaml
import datetime
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


@dataclass
class AccountState:
    """Complete account state for rules tracking."""
    initial_balance: float
    balance: float
    equity: float
    day_start_balance: float
    peak_balance: float  # Highest balance/equity ever reached (used for trailing DD)
    trading_days: set = field(default_factory=set)
    daily_pnl_history: dict = field(default_factory=dict)
    last_reset_date: Optional[datetime.date] = None


class RulesEngine:
    """
    Prop firm rules enforcement engine.

    Tracks account state in real-time during bar-by-bar backtest replay,
    enforcing the exact same limits that the live EA would face.
    """

    def __init__(
        self,
        firm_key: str,
        initial_balance: float,
        config_path: str | Path = None
    ):
        """
        Initialize rules engine for a specific firm.

        Args:
            firm_key: Key in firms.yaml (e.g., 'Apex_100K_2Step', 'FTMO_100K')
            initial_balance: Starting account balance
            config_path: Path to firms.yaml (defaults to repo config/firms.yaml)
        """
        if config_path is None:
            config_path = Path(__file__).parent.parent.parent.parent / "config" / "firms.yaml"

        with open(config_path, "r") as f:
            all_firms = yaml.safe_load(f)["firms"]

        if firm_key not in all_firms:
            available = list(all_firms.keys())
            raise ValueError(f"Unknown firm '{firm_key}'. Available: {available}")

        self.firm_key = firm_key
        self.rules = all_firms[firm_key]

        # Initialize state
        now = datetime.datetime.utcnow()
        self.state = AccountState(
            initial_balance=initial_balance,
            balance=initial_balance,
            equity=initial_balance,
            day_start_balance=initial_balance,
            peak_balance=initial_balance,
            last_reset_date=now.date(),
        )

    # ──────────────────────────────────────────────────────────────────
    # DAILY RESET HANDLING
    # ──────────────────────────────────────────────────────────────────

    def maybe_reset_day(self, now_utc: datetime.datetime = None) -> bool:
        """
        Check and perform daily reset if date has changed.
        Call this at the start of each bar with that bar's timestamp.

        Args:
            now_utc: Current bar timestamp (UTC)

        Returns:
            True if reset occurred, False otherwise
        """
        now_utc = now_utc or datetime.datetime.utcnow()
        today = now_utc.date()

        if self.state.last_reset_date != today:
            # Record previous day's P&L
            pnl = self.state.balance - self.state.day_start_balance
            self.state.daily_pnl_history[self.state.last_reset_date] = pnl
            if pnl != 0:
                self.state.trading_days.add(self.state.last_reset_date)

            # Reset for new day
            self.state.day_start_balance = self.state.balance
            self.state.last_reset_date = today
            return True

        return False

    # ──────────────────────────────────────────────────────────────────
    # LIVE STATE UPDATE (call every bar with fresh account info)
    # ──────────────────────────────────────────────────────────────────

    def update(self, balance: float, equity: float):
        """
        Update account state with current balance/equity.
        Call after every trade close and at each bar for mark-to-market.

        Args:
            balance: Closed-trade balance (realized P&L only)
            equity: Balance + unrealized P&L (mark-to-market)
        """
        self.state.balance = balance
        self.state.equity = equity

        # Update peak for trailing drawdown
        if self.rules.get("drawdown_type", "trailing") == "trailing":
            self.state.peak_balance = max(self.state.peak_balance, equity)
        else:
            # Static drawdown: peak is always initial balance
            self.state.peak_balance = max(self.state.peak_balance, self.state.initial_balance)

    # ──────────────────────────────────────────────────────────────────
    # LIMIT CALCULATIONS
    # ──────────────────────────────────────────────────────────────────

    def daily_loss_limit_amount(self) -> float:
        """Maximum allowed daily loss in account currency."""
        return self.state.day_start_balance * (self.rules["max_daily_loss_pct"] / 100)

    def max_drawdown_limit_amount(self) -> float:
        """Maximum allowed total drawdown in account currency."""
        base = self.state.peak_balance if self.rules.get("drawdown_type", "trailing") == "trailing" else self.state.initial_balance
        return base * (self.rules["max_total_drawdown_pct"] / 100)

    def remaining_daily_budget(self) -> float:
        """Remaining daily loss budget before limit."""
        loss_so_far = self.state.day_start_balance - self.state.equity
        return self.daily_loss_limit_amount() - loss_so_far

    def remaining_drawdown_budget(self) -> float:
        """Remaining total drawdown budget before limit."""
        base = self.state.peak_balance if self.rules.get("drawdown_type", "trailing") == "trailing" else self.state.initial_balance
        loss_from_base = base - self.state.equity
        return self.max_drawdown_limit_amount() - loss_from_base

    def profit_target_amount(self) -> float:
        """Profit target in account currency."""
        return self.state.initial_balance * (self.rules["profit_target_pct"] / 100)

    def progress_to_target(self) -> float:
        """Progress to profit target as fraction (0.0 to 1.0+)."""
        gained = self.state.equity - self.state.initial_balance
        target = self.profit_target_amount()
        if target <= 0:
            return 0.0
        return min(1.0, max(0.0, gained / target))

    # ──────────────────────────────────────────────────────────────────
    # PRE-TRADE CHECK (with safety margin)
    # ──────────────────────────────────────────────────────────────────

    def can_open_trade(
        self,
        estimated_risk_amount: float,
        symbol: str = None,
        is_news_time: bool = False,
        is_weekend_hold: bool = False,
        safety_margin: float = 0.8
    ) -> tuple[bool, str]:
        """
        Check if a new trade can be opened without breaching limits.

        Args:
            estimated_risk_amount: Estimated $ risk of the trade (SL distance × size × pip value)
            symbol: Trading symbol (for symbol-specific rules)
            is_news_time: Whether current time is high-impact news
            is_weekend_hold: Whether trade would be held over weekend
            safety_margin: Buffer multiplier (0.8 = trade can't use more than 80% of remaining budget)

        Returns:
            (allowed: bool, reason: str)
        """
        # News filter
        if not self.rules.get("news_trading_allowed", True) and is_news_time:
            return False, "News trading not allowed by firm rules"

        # Weekend holding filter
        if not self.rules.get("weekend_holding_allowed", True) and is_weekend_hold:
            return False, "Weekend holding not allowed by firm rules"

        # Daily loss limit with safety margin
        daily_budget = self.remaining_daily_budget()
        if estimated_risk_amount > daily_budget * safety_margin:
            return False, f"Trade risk (${estimated_risk_amount:.2f}) would breach daily loss limit safety margin (${daily_budget * safety_margin:.2f})"

        # Max drawdown limit with safety margin
        dd_budget = self.remaining_drawdown_budget()
        if estimated_risk_amount > dd_budget * safety_margin:
            return False, f"Trade risk (${estimated_risk_amount:.2f}) would breach max drawdown safety margin (${dd_budget * safety_margin:.2f})"

        return True, "OK"

    # ──────────────────────────────────────────────────────────────────
    # HARD VIOLATION / KILL-SWITCH CHECK
    # ──────────────────────────────────────────────────────────────────

    def check_hard_violations(self) -> list[str]:
        """
        Check for hard limit breaches that would shut down the account.
        Call after every position update.

        Returns:
            List of violation codes (empty if no violations)
        """
        violations = []

        if self.remaining_daily_budget() <= 0:
            violations.append("DAILY_LOSS_LIMIT_BREACHED")

        if self.remaining_drawdown_budget() <= 0:
            violations.append("MAX_DRAWDOWN_BREACHED")

        return violations

    def is_killed(self) -> bool:
        """Return True if account would be terminated by firm."""
        return len(self.check_hard_violations()) > 0

    # ──────────────────────────────────────────────────────────────────
    # STATUS & REPORTING
    # ──────────────────────────────────────────────────────────────────

    def challenge_status(self) -> dict:
        """Current challenge status for monitoring/reporting."""
        return {
            "firm": self.rules.get("display_name", self.firm_key),
            "firm_key": self.firm_key,
            "equity": round(self.state.equity, 2),
            "balance": round(self.state.balance, 2),
            "progress_to_target_pct": round(self.progress_to_target() * 100, 1),
            "remaining_daily_budget": round(self.remaining_daily_budget(), 2),
            "remaining_drawdown_budget": round(self.remaining_drawdown_budget(), 2),
            "daily_loss_limit": round(self.daily_loss_limit_amount(), 2),
            "max_drawdown_limit": round(self.max_drawdown_limit_amount(), 2),
            "trading_days_completed": len(self.state.trading_days),
            "trading_days_required": self.rules.get("min_trading_days", 0),
            "peak_balance": round(self.state.peak_balance, 2),
            "drawdown_type": self.rules.get("drawdown_type", "trailing"),
            "daily_pnl_history": {str(k): round(v, 2) for k, v in self.state.daily_pnl_history.items()},
        }

    def get_state_snapshot(self) -> dict:
        """Full state snapshot for debugging/serialization."""
        return {
            "firm_key": self.firm_key,
            "initial_balance": self.state.initial_balance,
            "balance": self.state.balance,
            "equity": self.state.equity,
            "day_start_balance": self.state.day_start_balance,
            "peak_balance": self.state.peak_balance,
            "last_reset_date": str(self.state.last_reset_date) if self.state.last_reset_date else None,
            "trading_days": [str(d) for d in self.state.trading_days],
            "daily_pnl_history": {str(k): v for k, v in self.state.daily_pnl_history.items()},
        }


def create_rules_engine(firm_key: str, initial_balance: float, config_path: str | Path = None) -> RulesEngine:
    """Factory function for creating RulesEngine."""
    return RulesEngine(firm_key, initial_balance, config_path)


if __name__ == "__main__":
    # Quick test
    import tempfile

    # Create test firms.yaml
    test_yaml = """
firms:
  Apex_100K_2Step:
    display_name: "Apex 100K 2-Step"
    max_daily_loss_pct: 5
    max_total_drawdown_pct: 10
    profit_target_pct: 8
    min_trading_days: 4
    drawdown_type: "trailing"
    news_trading_allowed: true
    weekend_holding_allowed: true
"""
    with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as f:
        f.write(test_yaml)
        config_path = f.name

    try:
        engine = RulesEngine("Apex_100K_2Step", 100000, config_path)
        print("Initial status:", engine.challenge_status())

        # Simulate a losing day
        engine.update(96000, 96000)  # -$4k loss
        print("After -$4k:", engine.challenge_status())

        # Check pre-trade
        ok, reason = engine.can_open_trade(2000)  # $2k risk trade
        print(f"Can open $2k risk trade: {ok} ({reason})")

        # Simulate daily reset
        engine.maybe_reset_day(datetime.datetime(2024, 1, 2, 0, 0, 0))
        print("After daily reset:", engine.challenge_status())

        # Check violations
        engine.update(90000, 90000)  # -$10k total = 10% DD breach
        print("Violations:", engine.check_hard_violations())
        print("Is killed:", engine.is_killed())

    finally:
        import os
        os.unlink(config_path)