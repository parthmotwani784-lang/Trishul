"""
Test script for Prop Firm Simulator

Run: python tests/test_prop_simulator.py

This demonstrates:
1. Loading firm rules from YAML (optional - needs PyYAML)
2. Running simulation on synthetic trades
3. Comparing multiple firms side-by-side
4. Full challenge simulation (Phase 1 → 2 → Funded)
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from datetime import datetime, timedelta
import random

from dash.quant_dash.simulator.prop_simulator import (
    PropFirmSimulator,
    simulate_trades,
    Phase,
    FirmConfig,
    FirmProgram,
    RuleType,
    RuleSeverity,
    HAS_YAML,
)


def generate_test_trades(strategy_type: str = "moderate", n_trades: int = 200, seed: int = 42) -> list[dict]:
    """Generate synthetic trades for testing different strategy profiles."""
    random.seed(seed)

    trades = []
    base_time = datetime(2024, 1, 1)

    # Strategy profiles
    profiles = {
        "conservative": {"win_rate": 0.55, "avg_win": 400, "avg_loss": -300, "trades_per_day": 2},
        "moderate": {"win_rate": 0.50, "avg_win": 600, "avg_loss": -500, "trades_per_day": 3},
        "aggressive": {"win_rate": 0.45, "avg_win": 1000, "avg_loss": -800, "trades_per_day": 5},
        "scalper": {"win_rate": 0.52, "avg_win": 150, "avg_loss": -120, "trades_per_day": 15},
        "swing": {"win_rate": 0.48, "avg_win": 2000, "avg_loss": -1500, "trades_per_day": 1},
        "breakeven": {"win_rate": 0.50, "avg_win": 500, "avg_loss": -500, "trades_per_day": 3},
        "losing": {"win_rate": 0.40, "avg_win": 400, "avg_loss": -600, "trades_per_day": 3},
        "dd_heavy": {"win_rate": 0.50, "avg_win": 500, "avg_loss": -500, "trades_per_day": 3, "dd_spike_day": 15},
    }

    p = profiles.get(strategy_type, profiles["moderate"])
    trade_id = 0

    for day in range(60):  # 60 trading days
        n_day_trades = p["trades_per_day"]
        day_pnl = 0

        for t in range(n_day_trades):
            hour = random.randint(9, 16)
            minute = random.randint(0, 59)
            second = random.randint(0, 59)

            entry = base_time + timedelta(days=day, hours=hour, minutes=minute, seconds=second)
            duration = random.randint(5, 240)  # minutes
            exit = entry + timedelta(minutes=duration)

            # Determine win/loss
            is_win = random.random() < p["win_rate"]

            # Special case: DD spike day
            if "dd_spike_day" in p and day == p["dd_spike_day"]:
                is_win = False
                pnl = random.uniform(p["avg_loss"] * 2, p["avg_loss"] * 0.5)
            elif is_win:
                pnl = random.uniform(p["avg_win"] * 0.5, p["avg_win"] * 1.5)
            else:
                pnl = random.uniform(p["avg_loss"] * 1.5, p["avg_loss"] * 0.5)

            # Add commission
            commission = 7.0
            pnl -= commission

            trades.append({
                'entry_time': entry,
                'exit_time': exit,
                'symbol': 'EURUSD',
                'direction': 'long' if random.random() > 0.5 else 'short',
                'entry_price': 1.0800 + random.uniform(-0.005, 0.005),
                'exit_price': 1.0800 + random.uniform(-0.005, 0.005),
                'size': 1.0,
                'pnl': round(pnl, 2),
                'commission': commission,
                'swap': 0.0
            })

            day_pnl += pnl
            trade_id += 1

            if trade_id >= n_trades:
                break

        if trade_id >= n_trades:
            break

    return trades


def print_breach_details(result):
    """Print detailed breach information."""
    if not result.breaches:
        print("  ✅ No rule breaches")
        return

    for breach in result.breaches:
        icon = "🔴" if breach.severity == RuleSeverity.HARD_BREACH else "🟡" if breach.severity == RuleSeverity.SOFT_BREACH else "ℹ️"
        print(f"  {icon} [{breach.rule_type.value}] {breach.message}")


def run_comparison():
    """Compare strategy across multiple firms."""
    print("\n" + "="*70)
    print("TRISHUL PROP FIRM SIMULATOR — MULTI-FIRM COMPARISON")
    print("="*70)

    # Test different strategy types
    strategies = ["conservative", "moderate", "aggressive", "scalper", "dd_heavy", "losing"]
    firms = ["ftmo", "fundednext", "apex", "topstep", "tradeify", "thetradingpit", "fundingpips"]

    for strat in strategies:
        print(f"\n{'─'*70}")
        print(f"STRATEGY: {strat.upper()}")
        print(f"{'─'*70}")

        trades = generate_test_trades(strat, n_trades=200)

        # Quick summary of trades
        total_pnl = sum(t['pnl'] for t in trades)
        wins = [t for t in trades if t['pnl'] > 0]
        losses = [t for t in trades if t['pnl'] < 0]
        win_rate = len(wins) / len(trades) * 100 if trades else 0
        avg_win = sum(t['pnl'] for t in wins) / len(wins) if wins else 0
        avg_loss = sum(t['pnl'] for t in losses) / len(losses) if losses else 0
        pf = abs(sum(t['pnl'] for t in wins) / sum(t['pnl'] for t in losses)) if losses else float('inf')

        print(f"  Trades: {len(trades)} | Win Rate: {win_rate:.1f}% | PF: {pf:.2f} | Net P&L: ${total_pnl:,.0f}")
        print(f"  Avg Win: ${avg_win:,.0f} | Avg Loss: ${avg_loss:,.0f}")

        # Test each firm
        for firm in firms:
            try:
                result = simulate_trades(trades, firm=firm, account_size=100000)
                status = "✅ PASS" if result.passed else "❌ FAIL"
                target_str = str(result.days_to_target) if result.days_to_target is not None else "—"
                print(f"  {firm:15s} | {status} | DD: {result.max_drawdown_pct:5.1f}% | Days: {result.trading_days:2d} | Target: {target_str:>3s}")
                if not result.passed:
                    for b in result.breaches:
                        if b.severity == RuleSeverity.HARD_BREACH:
                            print(f"    └─ 🔴 {b.rule_type.value}: {b.message}")
            except Exception as e:
                print(f"  {firm:15s} | ERROR: {e}")


def run_full_challenge_demo():
    """Demonstrate full challenge simulation (Phase 1 → 2 → Funded)."""
    print("\n" + "="*70)
    print("FULL CHALLENGE SIMULATION (Phase 1 → Phase 2 → Funded)")
    print("="*70)

    trades = generate_test_trades("moderate", n_trades=300, seed=123)

    # Use built-in config (works without YAML)
    result_p1 = simulate_trades(trades, firm="ftmo", account_size=100000)

    print(f"\nPHASE_1:")
    print(f"  Status: {'✅ PASSED' if result_p1.passed else '❌ FAILED'}")
    print(f"  Final Equity: ${result_p1.final_equity:,.2f}")
    print(f"  Total Return: {result_p1.total_pnl_pct:+.2f}%")
    print(f"  Max DD: {result_p1.max_drawdown_pct:.2f}%")
    print(f"  Trading Days: {result_p1.trading_days}")
    print(f"  Days to Target: {result_p1.days_to_target or 'Not reached'}")

    if result_p1.breaches:
        print("  Breaches:")
        for b in result_p1.breaches:
            icon = "🔴" if b.severity == RuleSeverity.HARD_BREACH else "🟡"
            print(f"    {icon} {b.rule_type.value}: {b.message}")

    if result_p1.passed:
        # Phase 2
        result_p2 = simulate_trades(trades, firm="ftmo", account_size=result_p1.final_equity)
        print(f"\nPHASE_2:")
        print(f"  Status: {'✅ PASSED' if result_p2.passed else '❌ FAILED'}")
        print(f"  Final Equity: ${result_p2.final_equity:,.2f}")
        print(f"  Total Return: {result_p2.total_pnl_pct:+.2f}%")
        print(f"  Max DD: {result_p2.max_drawdown_pct:.2f}%")

        if result_p2.passed:
            # Funded
            result_funded = simulate_trades(trades, firm="ftmo", account_size=result_p2.final_equity)
            print(f"\nFUNDED:")
            print(f"  Status: {'✅ PASSED' if result_funded.passed else '❌ FAILED'}")
            print(f"  Final Equity: ${result_funded.final_equity:,.2f}")
            print(f"  Max DD: {result_funded.max_drawdown_pct:.2f}%")
            if result_funded.payout_estimate > 0:
                print(f"  💰 Est. Monthly Payout: ${result_funded.payout_estimate:,.2f}")


def run_yaml_config_demo():
    """Demonstrate loading from YAML and comparing programs."""
    if not HAS_YAML:
        print("\n" + "="*70)
        print("YAML CONFIG DEMO — SKIPPED (PyYAML not installed)")
        print("="*70)
        print("Install with: pip install pyyaml")
        return

    print("\n" + "="*70)
    print("YAML CONFIG DEMO — All FTMO Programs")
    print("="*70)

    trades = generate_test_trades("moderate", n_trades=200)

    for program_name in ["10K 2-Step", "25K 2-Step", "50K 2-Step", "100K 2-Step", "200K 2-Step"]:
        try:
            sim = PropFirmSimulator.from_yaml("config/firms.yaml", "ftmo", program_name)
            result = sim.run(trades)
            status = "✅" if result.passed else "❌"
            print(f"  {program_name:15s} | {status} | Fee: ${sim.program.fee:>4} | DD: {result.max_drawdown_pct:5.1f}% | Days: {result.trading_days:2d} | Target: {'✓' if result.days_to_target else '✗'}")
        except Exception as e:
            print(f"  {program_name:15s} | ERROR: {e}")


def run_edge_cases():
    """Test edge cases: weekend hold, news filter, consistency rule."""
    print("\n" + "="*70)
    print("EDGE CASE TESTING")
    print("="*70)

    # Test weekend hold violation
    print("\n1. WEEKEND HOLD VIOLATION (Apex - no weekend hold):")
    trades = []
    base = datetime(2024, 1, 5)  # Friday
    for i in range(5):
        entry = base + timedelta(hours=i*2)
        exit = entry + timedelta(hours=48)  # Hold over weekend
        trades.append({
            'entry_time': entry, 'exit_time': exit, 'symbol': 'EURUSD',
            'direction': 'long', 'entry_price': 1.0800, 'exit_price': 1.0850,
            'size': 1.0, 'pnl': 500, 'commission': 7, 'swap': 0
        })

    result = simulate_trades(trades, firm="apex", program="100K 1-Step", account_size=100000)
    print(f"  Result: {'✅ PASS' if result.passed else '❌ FAIL'}")
    for b in result.breaches:
        if b.rule_type == RuleType.WEEKEND_HOLD:
            print(f"  🔴 {b.message}")

    # Test consistency rule
    print("\n2. CONSISTENCY RULE (FTMO Funded - max 30% daily of total profit):")
    trades = generate_test_trades("moderate", n_trades=100)
    # Make one day huge profit
    trades[0]['pnl'] = 15000  # Huge win on day 1
    trades[0]['exit_time'] = datetime(2024, 1, 1, 10, 0)

    # Use built-in config (works without YAML) - recreate FTMO config
    from dash.quant_dash.simulator.prop_simulator import FirmConfig, FirmProgram
    ftmo_config = FirmConfig("FTMO", [
        FirmProgram(
            name="100K 2-Step",
            fee=540, account_size=100000, profit_split=80,
            p1_target_pct=10, p1_max_dd_pct=10, p1_daily_dd_pct=5, p1_min_days=4,
            p2_target_pct=5, p2_max_dd_pct=10, p2_daily_dd_pct=5, p2_min_days=4,
            funded_max_dd_pct=10, funded_daily_dd_pct=5,
            funded_consistency_rule="max_daily_pct_of_total_profit: 30",
            funded_scaling_plan=True, funded_max_allocation=500000,
            funded_payout_frequency="biweekly", funded_activation_fee=0,
            allow_bots=True, allow_ea=True, max_positions=200,
            news_filter=False, weekend_hold=True
        )
    ])
    sim = PropFirmSimulator(ftmo_config, "100K 2-Step")
    result = sim.run(trades, phase=Phase.FUNDED)
    print(f"  Result: {'✅ PASS' if result.passed else '❌ FAIL'}")
    print(f"  Consistency: {result.consistency_pct:.1f}% of total profit in best day")
    for b in result.breaches:
        if b.rule_type == RuleType.CONSISTENCY:
            print(f"  🟡 {b.message}")

    # Test news filter (info only)
    print("\n3. NEWS FILTER (Topstep - news filter enabled):")
    result = simulate_trades(trades[:10], firm="topstep", account_size=100000)
    for b in result.breaches:
        if b.rule_type == RuleType.NEWS_FILTER:
            print(f"  ℹ️ {b.message}")


def run_coin_flip_baseline():
    """Show coin-flip baseline for each firm."""
    print("\n" + "="*70)
    print("COIN-FLIP BASELINE (Zero Edge)")
    print("="*70)
    print(f"{'Firm':20s} | {'Program':20s} | {'Fee':>6} | {'Target':>6} | {'DD':>4} | {'Pass%':>6} | {'EV Mult':>7}")
    print("-"*70)

    # Built-in firm configs for coin-flip calculation
    builtin_firms = {
        "ftmo": {"fee": 540, "target": 10, "dd": 10, "daily_dd": 5, "p2_target": 5, "p2_dd": 10, "p2_daily_dd": 5, "split": 80},
        "fundednext": {"fee": 300, "target": 10, "dd": 10, "daily_dd": 5, "p2_target": 5, "p2_dd": 10, "p2_daily_dd": 5, "split": 80},
        "apex": {"fee": 150, "target": 6, "dd": 4, "daily_dd": 3, "p2_target": 0, "p2_dd": 0, "p2_daily_dd": 0, "split": 90},
        "topstep": {"fee": 165, "target": 6, "dd": 3, "daily_dd": 2, "p2_target": 0, "p2_dd": 0, "p2_daily_dd": 0, "split": 90},
        "tradeify": {"fee": 297, "target": 8, "dd": 10, "daily_dd": 5, "p2_target": 5, "p2_dd": 10, "p2_daily_dd": 5, "split": 80},
        "thetradingpit": {"fee": 349, "target": 8, "dd": 10, "daily_dd": 5, "p2_target": 5, "p2_dd": 10, "p2_daily_dd": 5, "split": 80},
        "perpetual": {"fee": 15, "target": 10, "dd": 10, "daily_dd": 5, "p2_target": 0, "p2_dd": 0, "p2_daily_dd": 0, "split": 80},
    }

    for firm_key, p in builtin_firms.items():
        # Coin-flip math: pass_prob = DD / (Target + DD)
        p1_pass = p["daily_dd"] / (p["target"] + p["daily_dd"])
        if p["p2_target"] > 0:
            p2_pass = p["p2_daily_dd"] / (p["p2_target"] + p["p2_daily_dd"])
            total_pass = p1_pass * p2_pass
        else:
            total_pass = p1_pass

        # EV per ticket = pass_prob * profit_split * DD / fee
        ev = total_pass * (p["split"] / 100) * p["dd"] / p["fee"] * 100

        print(f"{firm_key:20s} | {'Main Program':20s} | ${p['fee']:>5} | {p['target']:>5}% | {p['dd']:>3}% | {total_pass*100:>5.1f}% | {ev:>6.1f}×")


if __name__ == "__main__":
    print("🚀 TRISHUL PROP FIRM SIMULATOR — TEST SUITE")
    print("="*70)

    run_coin_flip_baseline()
    run_yaml_config_demo()
    run_full_challenge_demo()
    run_comparison()
    run_edge_cases()

    print("\n" + "="*70)
    print("✅ ALL TESTS COMPLETE")
    print("="*70)
    print("\nNext steps:")
    print("  1. Replace synthetic trades with real NT8/MT5 backtest results")
    print("  2. Add your strategies to the test suite")
    print("  3. Integrate with Quant Dash for automated gate checking")
    print("  4. Use Loop 3 (Research Pipeline) to auto-test every strategy")