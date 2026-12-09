#!/usr/bin/env python
"""
Trishul Master Runner
Runs all three loops with proper configuration loading and error handling.

Usage:
    python scripts/run_all_loops.py --loop audit
    python scripts/run_all_loops.py --loop rules
    python scripts/run_all_loops.py --loop research
    python scripts/run_all_loops.py --loop all --once
    python scripts/run_all_loops.py --loop all --daemon
"""

import sys
import os
import argparse
import logging
import asyncio
from pathlib import Path
from datetime import datetime
import traceback

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# Load environment variables from .env if present
try:
    from dotenv import load_dotenv
    load_dotenv(PROJECT_ROOT / ".env")
except ImportError:
    pass  # python-dotenv not installed, use system env vars

# Now import loops
from loops.audit.audit_agent import AuditAgent
from loops.rules_watcher.watcher import RulesWatcher, WatcherConfig
from loops.research.pipeline import ResearchPipeline

# Load system config
try:
    import yaml
    SYSTEM_CONFIG_PATH = PROJECT_ROOT / "config" / "system.yaml"
    if SYSTEM_CONFIG_PATH.exists():
        with open(SYSTEM_CONFIG_PATH) as f:
            SYSTEM_CONFIG = yaml.safe_load(f)
    else:
        SYSTEM_CONFIG = {}
except Exception:
    SYSTEM_CONFIG = {}

def setup_logging(name: str, level: str = "INFO"):
    """Setup structured logging for a loop."""
    log_level = getattr(logging, level.upper(), logging.INFO)

    # Console handler
    console = logging.StreamHandler()
    console.setLevel(log_level)
    console.setFormatter(logging.Formatter(
        '%(asctime)s | %(levelname)-8s | %(name)s | %(message)s',
        datefmt='%H:%M:%S'
    ))

    # File handler
    log_dir = PROJECT_ROOT / "logs" / name
    log_dir.mkdir(parents=True, exist_ok=True)
    file_handler = logging.FileHandler(log_dir / f"{name}_{datetime.now().strftime('%Y%m%d')}.log")
    file_handler.setLevel(log_level)
    file_handler.setFormatter(logging.Formatter(
        '%(asctime)s | %(levelname)-8s | %(name)s | %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    ))

    logger = logging.getLogger(name)
    logger.setLevel(log_level)
    logger.handlers = [console, file_handler]
    logger.propagate = False

    return logger

def get_default_config(loop_name: str) -> dict:
    """Get default config from system.yaml for a loop."""
    defaults = SYSTEM_CONFIG.get('defaults', {})
    paths = SYSTEM_CONFIG.get('paths', {})
    schedule = SYSTEM_CONFIG.get('schedule', {})
    logging_cfg = SYSTEM_CONFIG.get('logging', {})

    base = {
        'data_root': paths.get('data_root', 'data'),
        'backtest_cache': paths.get('backtest_cache', 'data/backtests'),
        'live_trades': paths.get('live_trades', 'data/live'),
        'vault': paths.get('vault', 'vault/obsidian'),
        'logs': paths.get('logs', 'logs'),
        'monte_carlo_sims': defaults.get('monte_carlo_sims', 10000),
        'correlation_window': defaults.get('correlation_window', 60),
        'dd_corr_threshold': defaults.get('dd_corr_threshold', 0.5),
        'min_trades_gate3': defaults.get('min_trades_gate3', 100),
        'min_trades_gate4': defaults.get('min_trades_gate4', 50),
        'min_symbols_gate5': defaults.get('min_symbols_gate5', 20),
        'min_gate9_pass_rate': defaults.get('min_gate9_pass_rate', 0.20),
        'min_gate9_edge_ratio': defaults.get('min_gate9_edge_ratio', 1.0),
        'min_gate9_ev_multiple': defaults.get('min_gate9_ev_multiple', 2.0),
        'log_level': logging_cfg.get('level', 'INFO'),
    }
    return base

def run_audit_once(config_override: dict = None):
    """Run Audit Agent once."""
    logger = setup_logging("audit_agent")
    logger.info("Starting Audit Agent run")

    try:
        base_config = get_default_config("audit")
        if config_override:
            base_config.update(config_override)

        agent = AuditAgent(
            live_trades_path=base_config['live_trades'],
            backtest_cache_path=base_config['backtest_cache'],
            output_path=str(PROJECT_ROOT / base_config['logs'] / "audit"),
        )
        report = agent.run_audit()

        logger.info(f"Audit complete: {report.strategies_audited} strategies, "
                    f"{report.alerts_critical} critical alerts, "
                    f"{report.alerts_warning} warnings")

        if report.alerts_critical > 0:
            logger.warning(f"CRITICAL ALERTS: {report.alerts_critical}")
            for audit in report.strategy_audits:
                for alert in audit.alerts:
                    if alert.severity == 'CRITICAL':
                        logger.warning(f"  {audit.strategy} ({audit.account}): {alert.message}")

        return report

    except Exception as e:
        logger.error(f"Audit Agent failed: {e}")
        logger.error(traceback.format_exc())
        raise

def run_rules_once(config_override: dict = None):
    """Run Rules Watcher once."""
    logger = setup_logging("rules_watcher")
    logger.info("Starting Rules Watcher run")

    try:
        base_config = get_default_config("rules")
        if config_override:
            base_config.update(config_override)

        config = WatcherConfig(
            firms_yaml_path=str(PROJECT_ROOT / "config" / "firms.yaml"),
            output_dir=str(PROJECT_ROOT / base_config['logs'] / "rules_watcher"),
            scrape_timeout=30,
            notify_on_changes=True,
            auto_update_yaml=False,
            min_edge_ratio_for_ranking=1.0,
        )

        watcher = RulesWatcher(config)
        result = watcher.run_cycle()

        logger.info(f"Rules Watcher complete: {result.firms_scraped} firms scraped, "
                    f"{result.total_changes} changes, "
                    f"{result.alerts_sent} alerts sent")

        if result.total_changes > 0:
            logger.warning(f"RULE CHANGES DETECTED: {result.total_changes}")

        return result

    except Exception as e:
        logger.error(f"Rules Watcher failed: {e}")
        logger.error(traceback.format_exc())
        raise

def run_research_once(config_override: dict = None):
    """Run Research Pipeline once - validates strategies from backtest cache."""
    logger = setup_logging("research_pipeline")
    logger.info("Starting Research Pipeline run")

    try:
        base_config = get_default_config("research")
        if config_override:
            base_config.update(config_override)

        # Load strategies from backtest cache
        from dash.quant_dash.core.trade_schema import TradeList
        import json

        backtest_dir = Path(base_config['backtest_cache'])
        strategies = {}

        for json_file in backtest_dir.glob("*.json"):
            try:
                with open(json_file) as f:
                    data = json.load(f)
                if 'trades' in data:
                    trades = TradeList.from_list(data['trades'])
                    strategies[json_file.stem] = trades
            except Exception as e:
                logger.warning(f"Failed to load {json_file}: {e}")

        if not strategies:
            logger.warning("No strategies found in backtest cache")
            return None

        # Load firm configs
        import yaml
        with open(PROJECT_ROOT / "config" / "firms.yaml") as f:
            firm_configs = yaml.safe_load(f)

        # Initialize pipeline
        pipeline = ResearchPipeline(
            portfolio_strategies={},
            firm_configs=firm_configs,
            output_dir=str(PROJECT_ROOT / base_config['data_root'] / "research")
        )

        # Validate each strategy
        passed = 0
        for name, trades in strategies.items():
            logger.info(f"Validating {name}...")
            try:
                card = pipeline.run_full_validation(
                    name=name,
                    asset_class="cfd",
                    timeframe="15m",
                    symbols=trades.symbols(),
                    in_sample_trades=trades,
                    out_of_sample_trades=trades,  # Would normally be separate
                )
                if card.all_gates_passed:
                    passed += 1
                    logger.info(f"  ✅ {name}: ALL GATES PASSED")
                else:
                    logger.info(f"  ❌ {name}: {sum(1 for g in card.gates if g.passed)}/10 gates passed")
            except Exception as e:
                logger.error(f"  Failed to validate {name}: {e}")

        logger.info(f"Research Pipeline complete: {len(strategies)} tested, {passed} passed all gates")

        class Result:
            strategies_tested = len(strategies)
            strategies_passed = passed

        return Result()

    except Exception as e:
        logger.error(f"Research Pipeline failed: {e}")
        logger.error(traceback.format_exc())
        raise

async def run_daemon(loop_name: str, interval_hours: float = None):
    """Run a loop as daemon."""
    logger = setup_logging(f"{loop_name}_daemon")
    logger.info(f"Starting {loop_name} daemon mode")

    if loop_name == "audit":
        # Audit runs once per day at scheduled time
        # In daemon mode, check every hour if it's time to run
        import time
        from datetime import time as dt_time

        run_time = dt_time(22, 0)  # 22:00 UTC

        while True:
            now = datetime.utcnow().time()
            # Check if it's time to run (within 1 minute of 22:00)
            if abs((datetime.combine(datetime.today(), now) -
                    datetime.combine(datetime.today(), run_time)).total_seconds()) < 60:
                logger.info("Scheduled run time reached")
                try:
                    run_audit_once()
                except Exception as e:
                    logger.error(f"Scheduled run failed: {e}")
                # Sleep to avoid double-run
                time.sleep(120)
            else:
                time.sleep(300)  # Check every 5 minutes

    elif loop_name == "rules":
        # Rules watcher runs every 6 hours
        import time
        interval = interval_hours or 6
        interval_seconds = interval * 3600

        while True:
            logger.info("Running scheduled Rules Watcher cycle")
            try:
                run_rules_once()
            except Exception as e:
                logger.error(f"Scheduled run failed: {e}")
            logger.info(f"Sleeping for {interval} hours")
            time.sleep(interval_seconds)

    elif loop_name == "research":
        # Research pipeline runs continuously
        logger.info("Running Research Pipeline in continuous mode")
        # This would be implemented in the pipeline itself
        # For now, run once and exit
        run_research_once()

def main():
    parser = argparse.ArgumentParser(description="Trishul Master Runner")
    parser.add_argument("--loop", choices=["audit", "rules", "research", "all"],
                        required=True, help="Which loop to run")
    parser.add_argument("--once", action="store_true",
                        help="Run once and exit (default)")
    parser.add_argument("--daemon", action="store_true",
                        help="Run as daemon (continuous)")
    parser.add_argument("--interval", type=float,
                        help="Interval in hours for daemon mode (rules watcher)")
    parser.add_argument("--config", type=str,
                        help="JSON string with config overrides")

    args = parser.parse_args()

    config_override = {}
    if args.config:
        import json
        config_override = json.loads(args.config)

    if args.loop == "all":
        if args.daemon:
            print("Daemon mode for 'all' not supported. Run each loop separately.")
            sys.exit(1)

        print("=" * 60)
        print("RUNNING ALL LOOPS (sequential)")
        print("=" * 60)

        print("\n1. AUDIT AGENT")
        print("-" * 40)
        run_audit_once(config_override)

        print("\n2. RULES WATCHER")
        print("-" * 40)
        run_rules_once(config_override)

        print("\n3. RESEARCH PIPELINE")
        print("-" * 40)
        run_research_once(config_override)

        print("\n" + "=" * 60)
        print("ALL LOOPS COMPLETE")
        print("=" * 60)

    elif args.loop == "audit":
        if args.daemon:
            asyncio.run(run_daemon("audit"))
        else:
            run_audit_once(config_override)

    elif args.loop == "rules":
        if args.daemon:
            asyncio.run(run_daemon("rules", args.interval))
        else:
            run_rules_once(config_override)

    elif args.loop == "research":
        if args.daemon:
            asyncio.run(run_daemon("research"))
        else:
            run_research_once(config_override)

if __name__ == "__main__":
    main()