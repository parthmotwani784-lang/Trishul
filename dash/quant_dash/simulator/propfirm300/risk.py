from dataclasses import dataclass

@dataclass
class RiskProfile:
    risk_per_trade_pct: float = 0.25
    daily_loss_limit_pct: float = 4.0
    max_loss_pct: float = 8.0
    max_trades_per_day: int = 3
    max_open_positions: int = 1
    max_consecutive_losses: int = 3
    stop_after_daily_profit_pct: float | None = None

PROFILES = {
    "conservative": RiskProfile(.25, 3.0, 6.0, 2, 1, 2),
    "standard": RiskProfile(.50, 4.0, 8.0, 3, 1, 3),
    "evaluation": RiskProfile(.25, 4.0, 8.0, 3, 1, 3),
}
