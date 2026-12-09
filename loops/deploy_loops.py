#!/usr/bin/env python3
"""
Trishul Loops Deployment Script
Sets up and runs all three loops:
- Loop 1: Audit Agent (nightly)
- Loop 2: Rules Watcher (every 6 hours)
- Loop 3: Research Pipeline (continuous/daemon)
"""

import argparse
import asyncio
import sys
from pathlib import Path
from datetime import datetime, time
import json

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from loops.audit.audit_agent import AuditAgent, run_audit
from loops.rules_watcher.watcher import RulesWatcher, WatcherConfig, run_watch_cycle
from loops.research.pipeline import ResearchPipeline, run_full_pipeline


def deploy_audit_agent(args):
    """Deploy Loop 1: Audit Agent"""
    print("\n" + "="*60)
    print("DEPLOYING LOOP 1: AUDIT AGENT")
    print("="*60)

    agent = AuditAgent(
        live_trades_path=args.live_trades_path,
        backtest_cache_path=args.backtest_cache_path,
        output_path=args.output_path,
    )

    if args.run_once:
        # Run single audit
        audit_date = None
        if args.date:
            from datetime import date
            audit_date = date.fromisoformat(args.date)

        report = agent.run_audit(audit_date=audit_date, account_filter=args.accounts)
        print(report.to_markdown())

        if args.save_json:
            json_path = Path(args.output_path) / f"{report.date.isoformat()}.json"
            with open(json_path, 'w') as f:
                f.write(report.to_json())
            print(f"\nJSON saved: {json_path}")

    elif args.schedule:
        # Show scheduling instructions
        print("\nTo schedule nightly audit (cron):")
        print("  0 22 * * 1-5 cd /path/to/Trishul && python -m loops.audit.audit_agent")
        print("\nTo schedule with Windows Task Scheduler:")
        print("  Trigger: Daily at 22:00 UTC (Mon-Fri)")
        print("  Action: python.exe -m loops.audit.audit_agent")
        print(f"  Working Directory: {Path(__file__).parent.parent}")

    return agent


def deploy_rules_watcher(args):
    """Deploy Loop 2: Rules Watcher"""
    print("\n" + "="*60)
    print("DEPLOYING LOOP 2: RULES WATCHER")
    print("="*60)

    config = WatcherConfig(
        firms_yaml_path=args.firms_yaml,
        output_dir=args.output_path,
        scrape_timeout=args.timeout,
        notify_on_changes=not args.no_notify,
        auto_update_yaml=args.auto_update,
    )

    watcher = RulesWatcher(config)

    if args.run_once:
        # Load strategies for resimulation
        strategies = {}
        if args.strategies_path:
            from dash.quant_dash.core.trade_schema import TradeList
            strat_path = Path(args.strategies_path)
            if strat_path.exists():
                for f in strat_path.glob("*.json"):
                    try:
                        with open(f) as fp:
                            data = json.load(fp)
                        # Handle both StrategyCard and raw trades format
                        if 'in_sample_trades' in data:
                            trades_data = data['in_sample_trades']
                        elif 'trades' in data:
                            trades_data = data['trades']
                        elif isinstance(data, list):
                            # Already in trades list format
                            trades_data = data
                        else:
                            # StrategyCard format - skip, not usable for resimulation
                            continue
                        strategies[f.stem] = TradeList.from_prop_simulator_format(trades_data)
                    except Exception as e:
                        if args.verbose:
                            print(f"  Warning: Failed to load {f}: {e}")

        print(f"Loaded {len(strategies)} strategies for resimulation")

        result = watcher.run_cycle(strategies if strategies else None)

        print(f"\nWatch Cycle Complete:")
        print(f"  Firms scraped: {result.firms_scraped}")
        print(f"  Firms with changes: {result.firms_with_changes}")
        print(f"  Total changes: {result.total_changes}")
        print(f"  Critical: {result.critical_changes}, High: {result.high_changes}")
        print(f"  Resimulations: {len(result.resimulation_results)}")
        print(f"  Rankings: {len(result.rankings)}")
        print(f"  Alerts sent: {result.alerts_sent}")
        print(f"  Errors: {result.errors}")

        if result.rankings:
            print("\nTop 5 Firms by Edge Ratio:")
            for r in result.rankings[:5]:
                print(f"  {r.firm} {r.program}: Edge={r.best_edge_ratio:.2f}x, Fee=${r.fee}, Coinflip EV=${r.coinflip_ev:.0f}")

    elif args.schedule:
        print("\nTo schedule every 6 hours (cron):")
        print("  0 */6 * * * cd /path/to/Trishul && python -m loops.rules_watcher.watcher")
        print("\nTo schedule with Windows Task Scheduler:")
        print("  Trigger: Daily, Repeat every 6 hours")
        print("  Action: python.exe -m loops.rules_watcher.watcher")
        print(f"  Working Directory: {Path(__file__).parent.parent}")

    return watcher


def deploy_research_pipeline(args):
    """Deploy Loop 3: Research Pipeline"""
    print("\n" + "="*60)
    print("DEPLOYING LOOP 3: RESEARCH PIPELINE")
    print("="*60)

    # Load portfolio strategies for correlation check
    portfolio_strategies = {}
    if args.portfolio_path:
        from dash.quant_dash.core.trade_schema import TradeList
        port_path = Path(args.portfolio_path)
        if port_path.exists():
            for f in port_path.glob("*.json"):
                try:
                    with open(f) as fp:
                        data = json.load(fp)
                    if 'in_sample_trades' in data:
                        trades_data = data['in_sample_trades']
                    elif 'trades' in data:
                        trades_data = data['trades']
                    elif isinstance(data, list):
                        trades_data = data
                    else:
                        continue
                    portfolio_strategies[f.stem] = TradeList.from_prop_simulator_format(trades_data)
                except Exception as e:
                    if args.verbose:
                        print(f"  Warning: Failed to load {f}: {e}")

    # Load firm configs
    firm_configs = {}
    if args.firms_yaml:
        import ruamel.yaml as yaml
        yaml_loader = yaml.YAML(typ='safe')
        with open(args.firms_yaml) as f:
            firm_configs = yaml_loader.load(f) or {}

    pipeline = ResearchPipeline(
        portfolio_strategies=portfolio_strategies,
        firm_configs=firm_configs,
        output_dir=args.output_path,
    )

    if args.run_once:
        # Load strategies to test
        strategies = {}
        if args.strategies_path:
            from dash.quant_dash.core.trade_schema import TradeList
            strat_path = Path(args.strategies_path)
            if strat_path.exists():
                for f in strat_path.glob("*.json"):
                    try:
                        with open(f) as fp:
                            data = json.load(fp)
                        if 'in_sample_trades' in data:
                            trades_data = data['in_sample_trades']
                        elif 'trades' in data:
                            trades_data = data['trades']
                        elif isinstance(data, list):
                            trades_data = data
                        else:
                            continue
                        strategies[f.stem] = TradeList.from_prop_simulator_format(trades_data)
                    except Exception as e:
                        if args.verbose:
                            print(f"  Warning: Failed to load {f}: {e}")

        print(f"Testing {len(strategies)} strategies through full 10-gate pipeline")

        cards = pipeline.run_full_validation(
            name=args.name or "TestStrategy",
            asset_class=args.asset_class or "cfd",
            timeframe=args.timeframe or "15m",
            symbols=args.symbols or ["EURUSD"],
            in_sample_trades=next(iter(strategies.values())) if strategies else None,
            out_of_sample_trades=next(iter(strategies.values())) if strategies else None,
        ) if strategies else []

        if strategies:
            for name, trades in strategies.items():
                card = pipeline.run_full_validation(
                    name=name,
                    asset_class=args.asset_class or "cfd",
                    timeframe=args.timeframe or "15m",
                    symbols=args.symbols or ["EURUSD"],
                    in_sample_trades=trades,
                    out_of_sample_trades=trades,
                )
                if card.deploy_approved:
                    pipeline.add_to_portfolio(card, trades)

        print("\nPipeline Complete")

    elif args.daemon:
        print("\nDaemon mode: Continuous research (50 strategies/week target)")
        print("This would run continuously, generating hypotheses from vault,")
        print("coding strategies, backtesting, and validating through all 10 gates.")
        print("\nTo implement full daemon:")
        print("  1. Set up hypothesis generation from vault/obsidian/01_Hypotheses/")
        print("  2. Connect to Codex/LLM for code generation")
        print("  3. Integrate with NT8/MT5 bridges for backtesting")
        print("  4. Auto-deploy passing strategies to paper trading")
        print("  5. Loop 1 (Audit) monitors deployed strategies")

    elif args.schedule:
        print("\nTo schedule continuous research (systemd/Windows Service):")
        print("  Create service running:")
        print("  python -m loops.research.pipeline --daemon --target 50")
        print(f"  Working Directory: {Path(__file__).parent.parent}")

    return pipeline


def deploy_all(args):
    """Deploy all three loops"""
    print("\n" + "#"*60)
    print("TRISHUL LOOPS DEPLOYMENT - ALL LOOPS")
    print("#"*60)

    results = {}

    if not args.skip_audit:
        results['audit'] = deploy_audit_agent(args)

    if not args.skip_rules:
        results['rules_watcher'] = deploy_rules_watcher(args)

    if not args.skip_research:
        results['research'] = deploy_research_pipeline(args)

    print("\n" + "#"*60)
    print("DEPLOYMENT SUMMARY")
    print("#"*60)

    for loop_name, obj in results.items():
        status = "✅ Deployed" if obj else "⏭️ Skipped"
        print(f"  {loop_name}: {status}")

    print("\nNext Steps:")
    print("  1. Verify data paths exist (data/live, data/backtests)")
    print("  2. Configure notifications (Discord webhook, email)")
    print("  3. Set up scheduling (cron/Task Scheduler/systemd)")
    print("  4. Run each loop manually first to verify")
    print("  5. Monitor logs/ for output")


def main():
    parser = argparse.ArgumentParser(description="Trishul Loops Deployment")
    parser.add_argument('loop', choices=['audit', 'rules', 'research', 'all'],
                        help='Which loop to deploy')

    # Common paths
    parser.add_argument('--live-trades-path', default='data/live',
                        help='Path to live trade logs')
    parser.add_argument('--backtest-cache-path', default='data/backtests',
                        help='Path to backtest cache')
    parser.add_argument('--output-path', default='logs',
                        help='Base output path for logs')
    parser.add_argument('--firms-yaml', default='config/firms.yaml',
                        help='Path to firms.yaml')
    parser.add_argument('--strategies-path', default='data/backtests',
                        help='Path to strategy trade files')
    parser.add_argument('--portfolio-path', default='data/backtests',
                        help='Path to portfolio strategy files')

    # Run modes
    parser.add_argument('--run-once', action='store_true',
                        help='Run loop once and exit')
    parser.add_argument('--schedule', action='store_true',
                        help='Show scheduling instructions')
    parser.add_argument('--daemon', action='store_true',
                        help='Run in daemon mode (research only)')

    # Audit specific
    parser.add_argument('--date', help='Audit date (YYYY-MM-DD)')
    parser.add_argument('--accounts', nargs='+', help='Account IDs to audit')
    parser.add_argument('--save-json', action='store_true', help='Save JSON report')

    # Rules watcher specific
    parser.add_argument('--timeout', type=int, default=30, help='Scrape timeout')
    parser.add_argument('--no-notify', action='store_true', help='Disable notifications')
    parser.add_argument('--auto-update', action='store_true', help='Auto-update firms.yaml')

    # Research specific
    parser.add_argument('--name', help='Strategy name')
    parser.add_argument('--asset-class', choices=['futures', 'cfd'], help='Asset class')
    parser.add_argument('--timeframe', help='Timeframe (15m, 1h, 4h, D1)')
    parser.add_argument('--symbols', nargs='+', help='Symbols to test')

    # Skip flags
    parser.add_argument('--skip-audit', action='store_true', help='Skip audit loop')
    parser.add_argument('--skip-rules', action='store_true', help='Skip rules watcher')
    parser.add_argument('--skip-research', action='store_true', help='Skip research pipeline')

    args = parser.parse_args()

    if args.loop == 'audit':
        deploy_audit_agent(args)
    elif args.loop == 'rules':
        deploy_rules_watcher(args)
    elif args.loop == 'research':
        deploy_research_pipeline(args)
    elif args.loop == 'all':
        deploy_all(args)


if __name__ == "__main__":
    main()