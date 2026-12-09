"""
Firm Ranking — Rank prop firms by ROI/edge ratio for strategy deployment.

Computes:
- Coin-flip baseline EV per ticket for each firm/program
- Strategy EV per ticket via prop simulation
- Edge ratio = Strategy EV / Coin-flip EV
- Ranks firms by edge ratio
"""

from dataclasses import dataclass
from typing import Optional
import logging
import pandas as pd

from dash.quant_dash.simulator.prop_simulator import (
    FirmConfig, FirmProgram, PropFirmSimulator, coin_flip_baseline
)
from dash.quant_dash.core.trade_schema import TradeList

logger = logging.getLogger(__name__)


@dataclass
class FirmRanking:
    """Ranking entry for one firm/program."""
    firm: str
    program: str
    fee: float
    account_size: float
    coinflip_ev: float          # Expected value per ticket (coin-flip baseline)
    coinflip_pass_prob: float   # Coin-flip pass probability
    best_edge_ratio: float      # Best strategy edge ratio
    best_strategy: str          # Strategy achieving best edge
    recommended: bool           # Edge ratio > 1.0
    strategy_results: dict      # {strategy: {ev, pass_rate, edge_ratio}}


def rank_firms(
    strategies: dict[str, TradeList],
    firm_configs: dict,
    min_edge_ratio: float = 1.0,
    top_n: int = None
) -> list[FirmRanking]:
    """
    Rank all firms/programs by edge ratio for given strategies.

    Args:
        strategies: {strategy_name: TradeList}
        firm_configs: Firm configs from firms.yaml
        min_edge_ratio: Minimum edge ratio to consider "recommended"
        top_n: Return only top N (None = all)

    Returns:
        List of FirmRanking sorted by best_edge_ratio descending
    """
    rankings = []

    for firm_name, firm_config in firm_configs.items():
        for prog_config in firm_config.get('programs', []):
            # Normalize program config to handle both old and new formats
            normalized_prog = _normalize_program_config(prog_config)
            program = _build_firm_program(normalized_prog)

            # Calculate coin-flip baseline
            baseline = coin_flip_baseline(program)

            # Test each strategy
            strategy_results = {}
            best_edge = 0.0
            best_strategy = None

            for strategy_name, trades in strategies.items():
                if len(trades) < 20:  # Need minimum trades for reliable sim
                    continue

                try:
                    result = _simulate_strategy(trades, program)
                    if result is None:
                        continue

                    strategy_ev = result.get('ev_per_ticket', 0)
                    pass_rate = result.get('phase_1_pass_rate', 0)

                    coinflip_ev = baseline.get('ev_per_ticket', 0)
                    # Handle infinite or zero coin-flip EV (e.g., Darwinex with $0 fee)
                    if coinflip_ev > 0 and coinflip_ev != float('inf'):
                        edge_ratio = strategy_ev / coinflip_ev
                    elif coinflip_ev == float('inf'):
                        # If coin-flip EV is infinite (free entry), any profitable strategy has "infinite" edge
                        edge_ratio = float('inf') if strategy_ev > 0 else 0
                    else:
                        edge_ratio = 0

                    strategy_results[strategy_name] = {
                        'ev_per_ticket': strategy_ev,
                        'pass_rate': pass_rate,
                        'edge_ratio': edge_ratio,
                    }

                    if edge_ratio > best_edge:
                        best_edge = edge_ratio
                        best_strategy = strategy_name

                except Exception as e:
                    logger.warning(f"Simulation failed for {strategy_name} on {firm_name} {normalized_prog['name']}: {e}")

            ranking = FirmRanking(
                firm=firm_name,
                program=normalized_prog['name'],
                fee=normalized_prog.get('fee', 0),
                account_size=normalized_prog.get('account_size', 100000),
                coinflip_ev=baseline.get('ev_per_ticket', 0),
                coinflip_pass_prob=baseline.get('phase_1_prob', 0),
                best_edge_ratio=best_edge,
                best_strategy=best_strategy or "",
                recommended=best_edge >= min_edge_ratio,
                strategy_results=strategy_results,
            )

            rankings.append(ranking)

    # Sort by edge ratio descending
    rankings.sort(key=lambda r: r.best_edge_ratio, reverse=True)

    if top_n:
        rankings = rankings[:top_n]

    return rankings


def _normalize_program_config(prog_config: dict) -> dict:
    """Normalize program config to handle both old and new firms.yaml formats."""
    normalized = dict(prog_config)

    # Handle fee_usd dict format (old FundedNext style)
    if 'fee_usd' in normalized and 'fee' not in normalized:
        fee_usd = normalized['fee_usd']
        if isinstance(fee_usd, dict) and fee_usd:
            # Use the first (smallest) account size fee as default
            # Or pick a common size like 100000
            # Filter out non-numeric keys (e.g., 'stake_range' for Eightcap Day Trader)
            numeric_sizes = [k for k in fee_usd.keys() if isinstance(k, (int, float)) or (isinstance(k, str) and k.isdigit())]
            if numeric_sizes:
                # Use the first (smallest) account size fee as default
                # Or pick a common size like 100000
                sizes = sorted(numeric_sizes, key=lambda x: int(x) if isinstance(x, str) else x)
                if 100000 in fee_usd:
                    normalized['fee'] = fee_usd[100000]
                    normalized['account_size'] = 100000
                else:
                    mid_key = sizes[len(sizes)//2]
                    normalized['fee'] = fee_usd[mid_key]
                    normalized['account_size'] = int(mid_key) if isinstance(mid_key, str) else mid_key
            else:
                # No numeric sizes - try to get account_size from phase_1.starting_balance
                if 'phase_1' in normalized and isinstance(normalized['phase_1'], dict):
                    starting_balance = normalized['phase_1'].get('starting_balance')
                    if starting_balance:
                        normalized['account_size'] = starting_balance

                # Handle stake_range format (e.g., Eightcap Day Trader Challenge)
                # fee_usd = {'stake_range': [min_stake, max_stake]}
                if 'fee_usd' in normalized and isinstance(normalized['fee_usd'], dict):
                    stake_range = normalized['fee_usd'].get('stake_range')
                    if isinstance(stake_range, list) and len(stake_range) == 2:
                        min_stake, max_stake = stake_range
                        # Use midpoint as representative fee
                        normalized['fee'] = (min_stake + max_stake) / 2
                        # Use starting_balance as account_size (already set above) or default
                        if 'account_size' not in normalized:
                            normalized['account_size'] = starting_balance if starting_balance else 10000

                # fee remains None if no stake_range - will be handled as 0 in FirmProgram

    # Handle profit_target_pct vs target_pct
    for phase_key in ['phase_1', 'phase_2']:
        if phase_key in normalized and normalized[phase_key]:
            phase = normalized[phase_key]
            if 'profit_target_pct' in phase and 'target_pct' not in phase:
                phase['target_pct'] = phase['profit_target_pct']
            if 'max_drawdown_pct' in phase and 'max_dd_pct' not in phase:
                phase['max_dd_pct'] = phase['max_drawdown_pct']
            if 'daily_loss_limit_pct' in phase and 'daily_dd_pct' not in phase:
                phase['daily_dd_pct'] = phase['daily_loss_limit_pct']
            if 'min_trading_days' in phase and 'min_days' not in phase:
                phase['min_days'] = phase['min_trading_days']

    # Handle funded section field names
    if 'funded' in normalized and normalized['funded']:
        funded = normalized['funded']
        if 'profit_split_pct' in funded and 'profit_split' not in funded:
            funded['profit_split'] = funded['profit_split_pct']
        if 'max_allocation_usd' in funded and 'max_allocation' not in funded:
            funded['max_allocation'] = funded['max_allocation_usd']

    # Handle restrictions field names
    if 'restrictions' in normalized and normalized['restrictions']:
        restrictions = normalized['restrictions']
        if 'allow_news_trading' in restrictions and 'news_filter' not in restrictions:
            restrictions['news_filter'] = restrictions['allow_news_trading']
        if 'allow_ea' in restrictions and 'allow_ea' not in restrictions:
            restrictions['allow_ea'] = restrictions['allow_ea']

    return normalized


def _build_firm_program(prog_config: dict) -> FirmProgram:
    """Build FirmProgram from config dict."""
    # Normalize first to handle both old and new formats
    prog_config = _normalize_program_config(prog_config)

    funded = prog_config.get('funded', {})
    phase_1 = prog_config.get('phase_1', {})
    phase_2 = prog_config.get('phase_2') or {}  # Handle null/None
    restrictions = prog_config.get('restrictions', {})

    # Handle both profit_split_pct (firms.yaml) and profit_split (legacy)
    profit_split = funded.get('profit_split_pct', funded.get('profit_split', 80))

    return FirmProgram(
        name=prog_config['name'],
        fee=prog_config.get('fee', 0),
        account_size=prog_config.get('account_size', 100000),
        profit_split=profit_split,
        p1_target_pct=phase_1.get('profit_target_pct', phase_1.get('target_pct', 0)),
        p1_max_dd_pct=phase_1.get('max_dd_pct', 0),
        p1_daily_dd_pct=phase_1.get('daily_dd_pct', 0),
        p1_min_days=phase_1.get('min_trading_days', phase_1.get('min_days', 0)),
        p2_target_pct=phase_2.get('profit_target_pct', phase_2.get('target_pct', 0)),
        p2_max_dd_pct=phase_2.get('max_dd_pct', 0),
        p2_daily_dd_pct=phase_2.get('daily_dd_pct', 0),
        p2_min_days=phase_2.get('min_trading_days', phase_2.get('min_days', 0)),
        funded_max_dd_pct=funded.get('max_dd_pct', 0),
        funded_daily_dd_pct=funded.get('daily_dd_pct', 0),
        funded_consistency_rule=funded.get('consistency_rule'),
        funded_scaling_plan=funded.get('scaling_plan', False),
        funded_max_allocation=funded.get('max_allocation', 0),
        funded_payout_frequency=funded.get('payout_frequency', 'monthly'),
        funded_activation_fee=funded.get('activation_fee', 0),
        allow_bots=restrictions.get('allow_bots', True),
        allow_ea=restrictions.get('allow_ea', restrictions.get('allow_ea', True)),
        max_positions=restrictions.get('max_positions', 200),
        news_filter=restrictions.get('news_filter', restrictions.get('allow_news_trading', False)),
        weekend_hold=restrictions.get('weekend_hold', restrictions.get('weekend_hold', True)),
    )


def _simulate_strategy(trades: TradeList, program: FirmProgram) -> Optional[dict]:
    """Run prop simulation for a strategy on a program."""
    try:
        trades_data = trades.to_prop_simulator_format()

        # Create minimal firm config
        firm_config = FirmConfig(name=program.name, programs=[program])
        sim = PropFirmSimulator(firm_config, program.name)

        # Run full challenge simulation
        result = sim.run_full_challenge(trades_data)

        if not result:
            return None

        phase1 = result.get('phase_1')
        if not phase1:
            return None

        # Calculate EV per ticket
        # EV = P(pass) * profit_split * target * account_size / fee
        pass_rate = 1.0 if phase1.passed else 0.0

        # For more accurate pass rate, we'd use Monte Carlo
        # For now, use single run result
        target_pct = program.p1_target_pct / 100
        profit_split = program.profit_split / 100

        if program.fee > 0:
            ev = pass_rate * profit_split * target_pct * program.account_size / program.fee * 100
        else:
            # Zero fee (e.g., Darwinex) - EV is effectively infinite if profitable
            ev = float('inf') if pass_rate > 0 else 0

        return {
            'ev_per_ticket': ev,
            'phase_1_pass_rate': pass_rate,
            'passed': phase1.passed,
            'final_equity': phase1.final_equity,
            'max_drawdown_pct': phase1.max_drawdown_pct,
        }

    except Exception as e:
        logger.error(f"Strategy simulation failed for {program.name}: {e}")
        return None


def _fmt_val(val: float) -> str:
    """Format value, handling inf and None."""
    if val == float('inf'):
        return "∞"
    if val == float('-inf'):
        return "-∞"
    if val is None:
        return "N/A"
    return f"{val:,.0f}"


def _fmt_edge(val: float) -> str:
    """Format edge ratio, handling inf."""
    if val == float('inf'):
        return "∞"
    if val == float('-inf'):
        return "-∞"
    return f"{val:.2f}x"


def generate_ranking_report(rankings: list[FirmRanking], strategies: dict[str, TradeList]) -> str:
    """Generate human-readable ranking report."""
    lines = [
        "=" * 80,
        "FIRM RANKING BY EDGE RATIO",
        "=" * 80,
        f"Strategies tested: {len(strategies)}",
        f"Firms evaluated: {len(set(r.firm for r in rankings))}",
        f"Programs evaluated: {len(rankings)}",
        "",
        f"{'Rank':>4} {'Firm':<20} {'Program':<20} {'Fee':>7} {'CoinFlip EV':>12} {'Best Edge':>10} {'Best Strategy':<20} {'Rec':>4}",
        "-" * 110,
    ]

    for i, r in enumerate(rankings, 1):
        rec = "✅" if r.recommended else "❌"
        lines.append(
            f"{i:>4} {r.firm:<20} {r.program:<20} ${r.fee:>6,.0f} "
            f"{_fmt_val(r.coinflip_ev):>12} {_fmt_edge(r.best_edge_ratio):>10} {r.best_strategy:<20} {rec:>4}"
        )

    lines.append("-" * 110)
    lines.append("")

    # Detailed breakdown for top 5
    lines.append("DETAILED BREAKDOWN (Top 5):")
    lines.append("")

    for r in rankings[:5]:
        lines.append(f"\n🏢 {r.firm} — {r.program} (${r.fee} fee, ${r.account_size:,.0f} account)")
        lines.append(f"   Coin-flip: Pass={r.coinflip_pass_prob:.1%}, EV/ticket={_fmt_val(r.coinflip_ev)}")
        lines.append(f"   Best Edge: {_fmt_edge(r.best_edge_ratio)} via {r.best_strategy}")

        # Show all strategy results
        for strat, res in sorted(r.strategy_results.items(), key=lambda x: -x[1]['edge_ratio']):
            status = "✅" if res['edge_ratio'] >= 1.0 else "❌"
            lines.append(f"     {status} {strat}: Edge={_fmt_edge(res['edge_ratio'])}, EV={_fmt_val(res['ev_per_ticket'])}, Pass={res['pass_rate']:.1%}")

    return "\n".join(lines)


def ranking_to_dataframe(rankings: list[FirmRanking]) -> pd.DataFrame:
    """Convert rankings to pandas DataFrame for analysis."""
    data = []
    for r in rankings:
        data.append({
            'firm': r.firm,
            'program': r.program,
            'fee': r.fee,
            'account_size': r.account_size,
            'coinflip_ev': r.coinflip_ev,
            'coinflip_pass_prob': r.coinflip_pass_prob,
            'best_edge_ratio': r.best_edge_ratio,
            'best_strategy': r.best_strategy,
            'recommended': r.recommended,
        })
    return pd.DataFrame(data)


def save_rankings_csv(rankings: list[FirmRanking], path: str):
    """Save rankings to CSV."""
    df = ranking_to_dataframe(rankings)
    df.to_csv(path, index=False)
    logger.info(f"Rankings saved to {path}")


if __name__ == "__main__":
    # Test with sample data
    from dash.quant_dash.core.trade_schema import TradeList, Trade
    from datetime import datetime, timedelta
    import random
    from ruamel.yaml import YAML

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
        "Scalp_5m": make_trades(50),
    }

    # Load firm configs
    yaml = YAML(typ='safe')
    with open("config/firms.yaml") as f:
        firm_configs = yaml.load(f)

    rankings = rank_firms(strategies, firm_configs)
    print(generate_ranking_report(rankings, strategies))

    # Save CSV
    save_rankings_csv(rankings, "logs/rules_watcher/firm_rankings.csv")