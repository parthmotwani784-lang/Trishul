"""
Risk Manager: Converts RulesEngine's remaining budget into concrete position size,
and exposes kill-switch check for hard rule violations.

Ported from Rolex Bot's propfirm-Full/core/risk_manager.py and adapted for Trishul.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .rules_engine import RulesEngine


@dataclass
class RiskConfig:
    """Risk management configuration."""
    per_trade_risk_pct: float = 0.5        # % of initial balance risked per trade
    max_concurrent_trades: int = 3         # Max open positions
    safety_margin: float = 0.5             # Fraction of daily budget to risk (0.5 = 50%)
    max_lot_per_trade: Optional[float] = None  # Override firm max lot
    min_lot: float = 0.01                  # Minimum lot size
    lot_step: float = 0.01                 # Lot rounding step


class RiskManager:
    """
    Position sizing and kill-switch manager.

    Uses RulesEngine's real-time budget tracking to size positions
    and detect hard violations that would terminate the account.
    """

    def __init__(self, rules_engine: RulesEngine, config: RiskConfig = None):
        self.rules_engine = rules_engine
        self.config = config or RiskConfig()

    def desired_risk_amount(self) -> float:
        """Target risk amount per trade (based on initial balance)."""
        return self.rules_engine.state.initial_balance * (self.config.per_trade_risk_pct / 100)

    def position_size_lots(
        self,
        stop_loss_pips: float,
        pip_value_per_lot: float,
        symbol: str = None
    ) -> float:
        """
        Calculate position size in lots based on risk parameters and rules engine budget.

        Args:
            stop_loss_pips: Stop loss distance in pips
            pip_value_per_lot: Dollar value per pip per lot (e.g., $10 for EURUSD 1 lot)
            symbol: Trading symbol (for symbol-specific limits)

        Returns:
            Position size in lots (rounded to lot_step)
        """
        if stop_loss_pips is None or stop_loss_pips <= 0 or pip_value_per_lot <= 0:
            return 0.0

        # Daily budget cap with safety margin (never risk more than X% of remaining daily budget)
        daily_budget = self.rules_engine.remaining_daily_budget()
        safe_cap = max(0.0, daily_budget) * self.config.safety_margin

        # Also cap by drawdown budget
        dd_budget = self.rules_engine.remaining_drawdown_budget()
        dd_safe_cap = max(0.0, dd_budget) * self.config.safety_margin

        # Use the more restrictive cap
        risk_cap = min(safe_cap, dd_safe_cap)

        # Desired risk (percentage of initial balance)
        desired_risk = self.desired_risk_amount()

        # Actual risk is the minimum of desired and allowed cap
        risk_amount = min(desired_risk, risk_cap)

        if risk_amount <= 0:
            return 0.0

        # Convert risk to lots: risk = lots * sl_pips * pip_value
        lots = risk_amount / (stop_loss_pips * pip_value_per_lot)

        # Apply firm max lot limit
        firm_max_lot = self.rules_engine.rules.get("max_lot_per_trade")
        max_lot = self.config.max_lot_per_trade or firm_max_lot or 100.0
        lots = min(lots, max_lot)

        # Apply minimum lot
        lots = max(lots, self.config.min_lot)

        # Round to lot step
        lots = round(lots / self.config.lot_step) * self.config.lot_step

        return round(max(lots, 0.0), 2)

    def kill_switch_triggered(self) -> tuple[bool, list[str]]:
        """
        Check if hard violations have occurred that would shut down the account.

        Returns:
            (triggered: bool, violations: list of violation codes)
        """
        violations = self.rules_engine.check_hard_violations()
        return (len(violations) > 0, violations)

    def can_open_trade(
        self,
        stop_loss_pips: float,
        pip_value_per_lot: float,
        symbol: str = None,
        is_news_time: bool = False,
        is_weekend_hold: bool = False
    ) -> tuple[bool, str, float]:
        """
        Check if a trade can be opened and return the allowed lot size.

        Returns:
            (allowed: bool, reason: str, lots: float)
        """
        # Check kill switch first
        triggered, violations = self.kill_switch_triggered()
        if triggered:
            return False, f"Kill switch: {', '.join(violations)}", 0.0

        # Calculate position size
        lots = self.position_size_lots(stop_loss_pips, pip_value_per_lot, symbol)
        if lots <= 0:
            return False, "Position size rounds to zero (insufficient budget or invalid SL)", 0.0

        # Check with rules engine (includes safety margin)
        est_risk = lots * stop_loss_pips * pip_value_per_lot
        ok, reason = self.rules_engine.can_open_trade(
            estimated_risk_amount=est_risk,
            symbol=symbol,
            is_news_time=is_news_time,
            is_weekend_hold=is_weekend_hold,
            safety_margin=0.8  # Rules engine uses 0.8 internally
        )

        if not ok:
            return False, reason, 0.0

        return True, "OK", lots

    def get_risk_status(self) -> dict:
        """Current risk status for monitoring."""
        daily_budget = self.rules_engine.remaining_daily_budget()
        dd_budget = self.rules_engine.remaining_drawdown_budget()
        desired = self.desired_risk_amount()
        safe_cap = max(0.0, daily_budget) * self.config.safety_margin
        dd_safe_cap = max(0.0, dd_budget) * self.config.safety_margin
        effective_cap = min(safe_cap, dd_safe_cap)

        return {
            "desired_risk_per_trade": round(desired, 2),
            "daily_budget_remaining": round(daily_budget, 2),
            "dd_budget_remaining": round(dd_budget, 2),
            "safety_margin": self.config.safety_margin,
            "effective_risk_cap": round(effective_cap, 2),
            "per_trade_risk_pct": self.config.per_trade_risk_pct,
            "max_concurrent_trades": self.config.max_concurrent_trades,
            "kill_switch_triggered": self.kill_switch_triggered()[0],
        }


def create_risk_manager(
    rules_engine: RulesEngine,
    per_trade_risk_pct: float = 0.5,
    max_concurrent_trades: int = 3,
    safety_margin: float = 0.5,
    **kwargs
) -> RiskManager:
    """Factory function for creating RiskManager."""
    config = RiskConfig(
        per_trade_risk_pct=per_trade_risk_pct,
        max_concurrent_trades=max_concurrent_trades,
        safety_margin=safety_margin,
        **kwargs
    )
    return RiskManager(rules_engine, config)


if __name__ == "__main__":
    # Quick test with mock rules engine
    import tempfile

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
    max_lot_per_trade: 10.0
"""
    with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as f:
        f.write(test_yaml)
        config_path = f.name

    try:
        from .rules_engine import RulesEngine

        rules = RulesEngine("Apex_100K_2Step", 100000, config_path)
        risk = RiskManager(rules, RiskConfig(per_trade_risk_pct=1.0, safety_margin=0.5))

        print("Initial status:", risk.get_risk_status())

        # Simulate position sizing
        lots = risk.position_size_lots(stop_loss_pips=20, pip_value_per_lot=10.0)
        print(f"Position size (20 pip SL, $10/pip): {lots} lots")

        # Simulate losing day
        rules.update(96000, 96000)
        print("After -$4k:", risk.get_risk_status())

        lots = risk.position_size_lots(stop_loss_pips=20, pip_value_per_lot=10.0)
        print(f"Position size after loss: {lots} lots")

        # Check kill switch
        rules.update(90000, 90000)  # -10% DD breach
        triggered, violations = risk.kill_switch_triggered()
        print(f"Kill switch: {triggered}, violations: {violations}")

    finally:
        import os
        os.unlink(config_path)