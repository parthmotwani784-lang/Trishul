"""
Auto-Resimulation — Re-run prop firm simulator for strategies affected by rule changes.

For each rule change:
1. Identify affected firms/programs
2. Load strategies deployed on those firms
3. Re-run prop simulator with new rules
4. Compare EV/ticket, pass rates before vs after
5. Flag significant drops
"""

from dataclasses import dataclass
from typing import Optional
from datetime import datetime
import logging

from loops.rules_watcher.diff import RuleChange, Severity
from dash.quant_dash.simulator.prop_simulator import (
    PropFirmSimulator, FirmConfig, FirmProgram, Phase, simulate_trades
)
from dash.quant_dash.core.trade_schema import TradeList

logger = logging.getLogger(__name__)


@dataclass
class ResimulationResult:
    """Result of resimulation for one strategy on one firm/program."""
    firm: str
    program: str
    strategy: str
    old_ev_per_ticket: float
    new_ev_per_ticket: float
    ev_delta: float
    ev_delta_pct: float
    old_pass_rate: float
    new_pass_rate: float
    pass_rate_delta: float
    significant_drop: bool
    changes_applied: list[str]


def resimulate_affected(
    changes: list[RuleChange],
    strategies: dict[str, TradeList],
    current_firm_configs: dict,
    ev_drop_threshold: float = -50.0,  # $/ticket
    pass_rate_drop_threshold: float = -0.10,  # 10%
) -> list[ResimulationResult]:
    """
    Resimulate all strategies affected by rule changes.

    Args:
        changes: List of detected rule changes
        strategies: {strategy_name: TradeList} - strategies to test
        current_firm_configs: Current firm configs from firms.yaml
        ev_drop_threshold: Flag if EV drops more than this ($/ticket)
        pass_rate_drop_threshold: Flag if pass rate drops more than this

    Returns:
        List of ResimulationResult for each affected strategy/firm/program
    """
    results = []

    # Group changes by firm
    affected_firms = {}
    for change in changes:
        if change.firm not in affected_firms:
            affected_firms[change.firm] = []
        affected_firms[change.firm].append(change)

    for firm_name, firm_changes in affected_firms.items():
        # Get affected programs
        affected_programs = set(c.program for c in firm_changes)

        # Get firm config (case-insensitive lookup)
        firm_config = current_firm_configs.get(firm_name)
        if not firm_config:
            # Try case-insensitive lookup
            firm_name_lower = firm_name.lower()
            for key, val in current_firm_configs.items():
                if key.lower() == firm_name_lower:
                    firm_config = val
                    break
        if not firm_config:
            logger.warning(f"No config found for {firm_name}")
            continue

        # Find programs in config
        for prog_config in firm_config.get('programs', []):
            prog_name = prog_config['name']
            if prog_name not in affected_programs:
                continue

            # Build program rules for old and new
            old_program_rules = _build_program_rules(prog_config, firm_changes, apply=False)
            new_program_rules = _build_program_rules(prog_config, firm_changes, apply=True)

            # Test each strategy
            for strategy_name, trades in strategies.items():
                if len(trades) < 10:
                    continue

                # Run old simulation
                old_result = _run_simulation(trades, old_program_rules)
                # Run new simulation
                new_result = _run_simulation(trades, new_program_rules)

                if old_result is None or new_result is None:
                    continue

                old_ev = old_result.ev_per_ticket
                new_ev = new_result.ev_per_ticket
                ev_delta = new_ev - old_ev
                ev_delta_pct = (ev_delta / old_ev * 100) if old_ev != 0 else 0

                old_pass = old_result.phase_1_pass_rate
                new_pass = new_result.phase_1_pass_rate
                pass_delta = new_pass - old_pass

                significant = (ev_delta < ev_drop_threshold) or (pass_delta < pass_rate_drop_threshold)

                result = ResimulationResult(
                    firm=firm_name,
                    program=prog_name,
                    strategy=strategy_name,
                    old_ev_per_ticket=old_ev,
                    new_ev_per_ticket=new_ev,
                    ev_delta=ev_delta,
                    ev_delta_pct=ev_delta_pct,
                    old_pass_rate=old_pass,
                    new_pass_rate=new_pass,
                    pass_rate_delta=pass_delta,
                    significant_drop=significant,
                    changes_applied=[c.field for c in firm_changes if c.program == prog_name],
                )

                results.append(result)

                if significant:
                    logger.warning(
                        f"Significant drop for {strategy_name} on {firm_name} {prog_name}: "
                        f"EV ${old_ev:.0f} → ${new_ev:.0f} ({ev_delta:+.0f}), "
                        f"Pass {old_pass:.1%} → {new_pass:.1%} ({pass_delta:+.1%})"
                    )

    return results


def _build_program_rules(prog_config: dict, changes: list[RuleChange], apply: bool) -> FirmProgram:
    """Build FirmProgram with or without changes applied."""
    # Start with current config
    program = FirmProgram(
        name=prog_config['name'],
        fee=prog_config['fee'],
        account_size=prog_config.get('account_size', 100000),
        profit_split=prog_config['funded']['profit_split'],
        p1_target_pct=prog_config['phase_1']['target_pct'],
        p1_max_dd_pct=prog_config['phase_1']['max_dd_pct'],
        p1_daily_dd_pct=prog_config['phase_1']['daily_dd_pct'],
        p1_min_days=prog_config['phase_1']['min_days'],
        p2_target_pct=prog_config['phase_2'].get('target_pct', 0),
        p2_max_dd_pct=prog_config['phase_2'].get('max_dd_pct', 0),
        p2_daily_dd_pct=prog_config['phase_2'].get('daily_dd_pct', 0),
        p2_min_days=prog_config['phase_2'].get('min_days', 0),
        funded_max_dd_pct=prog_config['funded']['max_dd_pct'],
        funded_daily_dd_pct=prog_config['funded']['daily_dd_pct'],
        funded_consistency_rule=prog_config['funded'].get('consistency_rule'),
        funded_scaling_plan=prog_config['funded'].get('scaling_plan', False),
        funded_max_allocation=prog_config['funded'].get('max_allocation', 0),
        funded_payout_frequency=prog_config['funded'].get('payout_frequency', 'monthly'),
        funded_activation_fee=prog_config['funded'].get('activation_fee', 0),
        allow_bots=prog_config['restrictions'].get('allow_bots', True),
        allow_ea=prog_config['restrictions'].get('allow_ea', True),
        max_positions=prog_config['restrictions'].get('max_positions', 200),
        news_filter=prog_config['restrictions'].get('news_filter', False),
        weekend_hold=prog_config['restrictions'].get('weekend_hold', True),
    )

    if not apply:
        return program

    # Apply changes
    for change in changes:
        if change.program != prog_config['name']:
            continue
        if change.new_value is None:
            continue  # Program removed - skip

        _apply_change(program, change.field, change.new_value)

    return program


def _apply_change(program: FirmProgram, field: str, value: any):
    """Apply a single change to the program."""
    try:
        if field == "fee":
            program.fee = value
        elif field == "account_size":
            program.account_size = value
        elif field == "phase_1.target_pct":
            program.p1_target_pct = value
        elif field == "phase_1.max_dd_pct":
            program.p1_max_dd_pct = value
        elif field == "phase_1.daily_dd_pct":
            program.p1_daily_dd_pct = value
        elif field == "phase_1.min_days":
            program.p1_min_days = value
        elif field == "phase_2.target_pct":
            program.p2_target_pct = value
        elif field == "phase_2.max_dd_pct":
            program.p2_max_dd_pct = value
        elif field == "phase_2.daily_dd_pct":
            program.p2_daily_dd_pct = value
        elif field == "phase_2.min_days":
            program.p2_min_days = value
        elif field == "funded.profit_split":
            program.profit_split = value
        elif field == "funded.max_dd_pct":
            program.funded_max_dd_pct = value
        elif field == "funded.daily_dd_pct":
            program.funded_daily_dd_pct = value
        elif field == "funded.consistency_rule":
            program.funded_consistency_rule = value
        elif field == "funded.scaling_plan":
            program.funded_scaling_plan = value
        elif field == "funded.max_allocation":
            program.funded_max_allocation = value
        elif field == "funded.payout_frequency":
            program.funded_payout_frequency = value
        elif field == "funded.activation_fee":
            program.funded_activation_fee = value
        elif field == "restrictions.allow_bots":
            program.allow_bots = value
        elif field == "restrictions.allow_ea":
            program.allow_ea = value
        elif field == "restrictions.max_positions":
            program.max_positions = value
        elif field == "restrictions.news_filter":
            program.news_filter = value
        elif field == "restrictions.weekend_hold":
            program.weekend_hold = value
    except Exception as e:
        logger.error(f"Failed to apply change {field}={value}: {e}")


def _run_simulation(trades: TradeList, program: FirmProgram) -> Optional[object]:
    """Run prop simulation for a strategy on a program."""
    try:
        # Convert TradeList to prop simulator format
        trades_data = trades.to_prop_simulator_format()

        # Use the simulate_trades convenience function
        # We need to create a minimal firm config for it
        from loops.rules_watcher.diff import Severity
        from dash.quant_dash.simulator.prop_simulator import FirmConfig

        firm_config = FirmConfig(
            name=program.name,  # Using program name as firm name for sim
            programs=[program]
        )

        sim = PropFirmSimulator(firm_config, program.name)
        result = sim.run(trades_data)

        # Calculate EV per ticket
        # EV = pass_rate * profit_split * target * account_size / fee
        # This is approximate - the sim returns pass/fail
        pass_rate = 1.0 if result.passed else 0.0

        # For more accurate EV, we'd run Monte Carlo
        # For now, use a simplified calculation
        if hasattr(result, 'phase_1_pass_rate'):
            pass_rate = result.phase_1_pass_rate

        # Estimate EV
        target_pct = program.p1_target_pct / 100
        profit_split = program.profit_split / 100
        ev = pass_rate * profit_split * target_pct * program.account_size / program.fee * 100

        # Add mock attributes for compatibility
        result.ev_per_ticket = ev
        result.phase_1_pass_rate = pass_rate

        return result

    except Exception as e:
        logger.error(f"Simulation failed: {e}")
        return None


def run_full_resimulation(
    strategies: dict[str, TradeList],
    firm_configs: dict,
    output_path: str = "logs/rules_watcher/resimulation_report.json"
) -> list[ResimulationResult]:
    """
    Run full resimulation across all firms/strategies (not just changes).
    Useful for periodic full validation.
    """
    all_results = []

    for firm_name, firm_config in firm_configs.items():
        for prog_config in firm_config.get('programs', []):
            program = _build_program_rules(prog_config, [], apply=False)

            for strategy_name, trades in strategies.items():
                if len(trades) < 10:
                    continue

                result = _run_simulation(trades, program)
                if result:
                    all_results.append(ResimulationResult(
                        firm=firm_name,
                        program=prog_config['name'],
                        strategy=strategy_name,
                        old_ev_per_ticket=result.ev_per_ticket,
                        new_ev_per_ticket=result.ev_per_ticket,
                        ev_delta=0,
                        ev_delta_pct=0,
                        old_pass_rate=result.phase_1_pass_rate,
                        new_pass_rate=result.phase_1_pass_rate,
                        pass_rate_delta=0,
                        significant_drop=False,
                        changes_applied=[],
                    ))

    # Save report
    import json
    from pathlib import Path
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, 'w') as f:
        json.dump([
            {
                'firm': r.firm,
                'program': r.program,
                'strategy': r.strategy,
                'ev_per_ticket': r.new_ev_per_ticket,
                'pass_rate': r.new_pass_rate,
                'timestamp': datetime.now().isoformat(),
            }
            for r in all_results
        ], f, indent=2)

    return all_results


if __name__ == "__main__":
    # Test with sample data
    from dash.quant_dash.core.trade_schema import TradeList, Trade
    from datetime import datetime, timedelta
    import random

    random.seed(42)

    def make_trades(mean_pnl: float, n: int = 200) -> TradeList:
        trades = TradeList()
        base = datetime(2024, 1, 1)
        for i in range(n):
            pnl = random.uniform(mean_pnl - 400, mean_pnl + 400)
            entry = base + timedelta(days=i//3, hours=random.randint(9, 15))
            exit = entry + timedelta(minutes=random.randint(30, 180))
            trades.add(Trade(
                entry_time=entry, exit_time=exit,
                symbol='EURUSD', direction='long' if random.random() > 0.5 else 'short',
                entry_price=1.08, exit_price=1.08 + pnl/10000,
                size=1.0, pnl=pnl, commission=7, swap=0
            ))
        return trades

    strategies = {
        "Breakout_15m": make_trades(200),
        "Trend_1h": make_trades(150),
        "MeanRev_4h": make_trades(100),
    }

    # Mock firm config
    firm_configs = {
        "FTMO": {
            'programs': [{
                'name': '100K 2-Step',
                'fee': 540,
                'account_size': 100000,
                'phase_1': {'target_pct': 10, 'max_dd_pct': 10, 'daily_dd_pct': 5, 'min_days': 4},
                'phase_2': {'target_pct': 5, 'max_dd_pct': 10, 'daily_dd_pct': 5, 'min_days': 4},
                'funded': {'profit_split': 80, 'max_dd_pct': 10, 'daily_dd_pct': 5,
                           'consistency_rule': 'max_daily_pct_of_total_profit: 30',
                           'scaling_plan': True, 'max_allocation': 500000,
                           'payout_frequency': 'biweekly', 'activation_fee': 0},
                'restrictions': {'allow_bots': True, 'allow_ea': True, 'max_positions': 200,
                               'news_filter': False, 'weekend_hold': True},
            }]
        }
    }

    # Mock changes
    from loops.rules_watcher.diff import RuleChange, Severity
    changes = [
        RuleChange("FTMO", "100K 2-Step", "fee", 540, 590, Severity.HIGH, "Fee increased"),
        RuleChange("FTMO", "100K 2-Step", "restrictions.allow_ea", True, False, Severity.CRITICAL, "EA no longer allowed"),
    ]

    results = resimulate_affected(changes, strategies, firm_configs)

    print(f"Resimulation Results: {len(results)}")
    for r in results:
        print(f"\n  {r.strategy} on {r.firm} {r.program}:")
        print(f"    EV: ${r.old_ev_per_ticket:.0f} → ${r.new_ev_per_ticket:.0f} ({r.ev_delta:+.0f}, {r.ev_delta_pct:+.1f}%)")
        print(f"    Pass Rate: {r.old_pass_rate:.1%} → {r.new_pass_rate:.1%} ({r.pass_rate_delta:+.1%})")
        print(f"    Significant: {r.significant_drop}")
        print(f"    Changes: {r.changes_applied}")