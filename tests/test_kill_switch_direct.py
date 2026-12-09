import sys
sys.path.insert(0, r'C:\Users\motwa\Downloads\Trishul')
import tempfile
import os

test_yaml = """
firms:
  Apex_100K_2Step:
    display_name: 'Apex 100K 2-Step'
    max_daily_loss_pct: 5
    max_total_drawdown_pct: 10
    profit_target_pct: 8
    min_trading_days: 4
    drawdown_type: 'trailing'
    news_trading_allowed: true
    weekend_holding_allowed: true
"""

with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as f:
    f.write(test_yaml)
    config_path = f.name

try:
    from dash.quant_dash.backtester import RulesEngine, RiskManager, RiskConfig

    # Test kill switch directly
    rules = RulesEngine("Apex_100K_2Step", 100000, config_path)
    risk = RiskManager(rules, RiskConfig(per_trade_risk_pct=1.0, safety_margin=0.5))

    print("=== Direct Kill Switch Test ===")
    print("Initial:", rules.challenge_status())

    # Simulate losing day: -$6k (breaches 5% daily = $5k)
    rules.update(94000, 94000)
    print("\nAfter -$6k loss (breaches 5% daily):")
    print("  Daily budget:", rules.remaining_daily_budget())
    print("  DD budget:", rules.remaining_drawdown_budget())
    print("  Violations:", rules.check_hard_violations())
    print("  Kill switch:", risk.kill_switch_triggered())

    # Simulate another loss: -$4k more (total -$10k = 10% DD breach)
    rules.update(90000, 90000)
    print("\nAfter -$10k total loss (breaches 10% DD):")
    print("  Daily budget:", rules.remaining_daily_budget())
    print("  DD budget:", rules.remaining_drawdown_budget())
    print("  Violations:", rules.check_hard_violations())
    print("  Kill switch:", risk.kill_switch_triggered())

    # Test can_open_trade blocks when kill switch triggered
    ok, reason, lots = risk.can_open_trade(20, 10.0)
    print(f"\nCan open trade after kill: {ok} ({reason}), lots={lots}")

finally:
    os.unlink(config_path)