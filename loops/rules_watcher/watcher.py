"""
Loop 2: Rules Watcher
6-hour firm rule scrape → diff detection → auto-resimulate → rank firms by ROI
"""

from dataclasses import dataclass, field
from datetime import datetime, date
from typing import Optional
from pathlib import Path
import json
import logging
import ruamel.yaml as yaml

from loops.rules_watcher.scraper import FirmScraper, ScrapedFirm, scrape_all_firms
from loops.rules_watcher.diff import detect_changes, RuleChange
from loops.rules_watcher.resimulate import resimulate_affected, ResimulationResult
from loops.rules_watcher.ranking import rank_firms, FirmRanking
from loops.rules_watcher.notifier import Notifier, Alert

logger = logging.getLogger(__name__)


@dataclass
class WatcherConfig:
    """Configuration for the Rules Watcher."""
    firms_yaml_path: str = "config/firms.yaml"
    output_dir: str = "logs/rules_watcher"
    scrape_timeout: int = 30
    max_retries: int = 3
    retry_delay: int = 60
    notify_on_changes: bool = True
    auto_update_yaml: bool = False  # Requires confirmation
    min_edge_ratio_for_ranking: float = 1.0


@dataclass
class WatchCycleResult:
    """Result of a single watch cycle."""
    timestamp: datetime
    firms_scraped: int
    firms_scraped_success: int
    firms_scraped_failed: int
    firms_scraped_partial: int
    firms_with_changes: int
    total_changes: int
    critical_changes: int
    high_changes: int
    medium_changes: int
    low_changes: int
    resimulation_results: list[ResimulationResult]
    rankings: list[FirmRanking]
    alerts_sent: int
    errors: list[str]
    scraped_data: dict  # Full scraped data for persistence


class RulesWatcher:
    """
    Main orchestrator for the Rules Watcher loop.

    Usage:
        watcher = RulesWatcher()
        result = watcher.run_cycle()
        print(f"Scraped {result.firms_scraped} firms, found {result.total_changes} changes")
    """

    def __init__(self, config: WatcherConfig = None):
        self.config = config or WatcherConfig()
        self.output_dir = Path(self.config.output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

        self.notifier = Notifier() if self.config.notify_on_changes else None

        # Load current firm rules
        self.current_rules = self._load_current_rules()

    def _load_current_rules(self) -> dict:
        """Load current firm rules from YAML."""
        try:
            from ruamel.yaml import YAML
            yaml_loader = YAML(typ='safe')
            with open(self.config.firms_yaml_path) as f:
                return yaml_loader.load(f) or {}
        except Exception as e:
            logger.error(f"Failed to load firms.yaml: {e}")
            return {}

    def run_cycle(self, strategies: dict = None, scraped_firms: dict = None) -> WatchCycleResult:
        """
        Run one complete watch cycle.

        Args:
            strategies: Dict of {strategy_name: TradeList} for resimulation
            scraped_firms: Optional pre-scraped firms dict (for testing/mock data)

        Returns:
            WatchCycleResult with all findings
        """
        logger.info("Starting rules watch cycle")
        start_time = datetime.now()
        errors = []

        # 1. Scrape all firms (or use provided mock data)
        if scraped_firms is not None:
            logger.info("Using provided scraped firms data (mock/test mode)")
        else:
            logger.info("Scraping firm rules...")
            scraped_firms = scrape_all_firms(timeout=self.config.scrape_timeout)
        logger.info(f"Scraped {len(scraped_firms)} firms")

        # Track scrape statuses
        firms_scraped_success = sum(1 for f in scraped_firms.values() if (f.overall_status.value if hasattr(f.overall_status, 'value') else f.overall_status) == "success")
        firms_scraped_failed = sum(1 for f in scraped_firms.values() if (f.overall_status.value if hasattr(f.overall_status, 'value') else f.overall_status) == "failed")
        firms_scraped_partial = sum(1 for f in scraped_firms.values() if (f.overall_status.value if hasattr(f.overall_status, 'value') else f.overall_status) == "partial")

        # Log scrape failures
        for firm_name, scraped in scraped_firms.items():
            overall = scraped.overall_status.value if hasattr(scraped.overall_status, 'value') else scraped.overall_status
            if overall == "failed":
                logger.error(f"Scrape FAILED for {firm_name}: {scraped.scrape_error}")
            elif overall == "partial":
                logger.warning(f"Scrape PARTIAL for {firm_name}: {scraped.scrape_error}")

        # 2. Detect changes (only for successful scrapes)
        logger.info("Detecting changes...")
        all_changes = []
        firms_with_changes = 0

        for firm_name, scraped in scraped_firms.items():
            overall = scraped.overall_status.value if hasattr(scraped.overall_status, 'value') else scraped.overall_status
            if overall != "success":
                continue
            current = self.current_rules.get(firm_name)
            if current:
                changes = detect_changes(firm_name, current, scraped.to_dict())
                if changes:
                    firms_with_changes += 1
                    all_changes.extend(changes)
                    logger.warning(f"Changes detected for {firm_name}: {len(changes)} changes")

        # Count by severity
        critical_changes = sum(1 for c in all_changes if c.severity.value == 'CRITICAL')
        high_changes = sum(1 for c in all_changes if c.severity.value == 'HIGH')
        medium_changes = sum(1 for c in all_changes if c.severity.value == 'MEDIUM')
        low_changes = sum(1 for c in all_changes if c.severity.value == 'LOW')

        # 3. Auto-resimulate affected strategies
        resimulation_results = []
        if strategies and all_changes:
            logger.info("Running auto-resimulation...")
            try:
                resimulation_results = resimulate_affected(
                    all_changes,
                    strategies,
                    self.current_rules
                )
            except Exception as e:
                logger.error(f"Resimulation failed: {e}")
                errors.append(f"Resimulation: {e}")

        # 4. Rank firms (use successful scrapes)
        logger.info("Ranking firms by ROI...")
        try:
            # current_rules has top-level 'firms' key from YAML
            firm_data = self.current_rules.get('firms', self.current_rules)
            rankings = rank_firms(strategies or {}, firm_data)
        except Exception as e:
            logger.error(f"Ranking failed: {e}")
            errors.append(f"Ranking: {e}")
            rankings = []

        # 5. Send alerts
        alerts_sent = 0
        if self.notifier and all_changes:
            try:
                alerts_sent = self.notifier.send_alerts(all_changes, resimulation_results)
            except Exception as e:
                logger.error(f"Notification failed: {e}")
                errors.append(f"Notification: {e}")

        # 6. Save results
        result = WatchCycleResult(
            timestamp=start_time,
            firms_scraped=len(scraped_firms),
            firms_scraped_success=firms_scraped_success,
            firms_scraped_failed=firms_scraped_failed,
            firms_scraped_partial=firms_scraped_partial,
            firms_with_changes=firms_with_changes,
            total_changes=len(all_changes),
            critical_changes=critical_changes,
            high_changes=high_changes,
            medium_changes=medium_changes,
            low_changes=low_changes,
            resimulation_results=resimulation_results,
            rankings=rankings,
            alerts_sent=alerts_sent,
            errors=errors,
            scraped_data={name: firm.to_dict() for name, firm in scraped_firms.items()},
        )

        self._save_cycle_result(result)

        # 7. Update firms.yaml with successful scrapes (if auto_update enabled)
        if self.config.auto_update_yaml:
            self._update_firms_yaml(scraped_firms)

        logger.info(f"Watch cycle complete in {(datetime.now() - start_time).total_seconds():.1f}s: "
                   f"{len(all_changes)} changes, {alerts_sent} alerts sent")
        return result

    def _save_cycle_result(self, result: WatchCycleResult):
        """Save cycle result to JSON."""
        timestamp = result.timestamp.strftime('%Y%m%d_%H%M%S')
        filename = self.output_dir / f"watch_cycle_{timestamp}.json"

        data = {
            'timestamp': result.timestamp.isoformat(),
            'firms_scraped': result.firms_scraped,
            'firms_scraped_success': result.firms_scraped_success,
            'firms_scraped_failed': result.firms_scraped_failed,
            'firms_scraped_partial': result.firms_scraped_partial,
            'firms_with_changes': result.firms_with_changes,
            'total_changes': result.total_changes,
            'critical_changes': result.critical_changes,
            'high_changes': result.high_changes,
            'medium_changes': result.medium_changes,
            'low_changes': result.low_changes,
            'resimulation_results': [
                {
                    'firm': r.firm,
                    'program': r.program,
                    'strategy': r.strategy,
                    'old_ev_per_ticket': r.old_ev_per_ticket,
                    'new_ev_per_ticket': r.new_ev_per_ticket,
                    'ev_delta': r.ev_delta,
                    'old_pass_rate': r.old_pass_rate,
                    'new_pass_rate': r.new_pass_rate,
                    'significant_drop': r.significant_drop,
                }
                for r in result.resimulation_results
            ],
            'rankings': [
                {
                    'firm': r.firm,
                    'program': r.program,
                    'fee': r.fee,
                    'coinflip_ev': r.coinflip_ev,
                    'best_edge_ratio': r.best_edge_ratio,
                    'recommended': r.recommended,
                }
                for r in result.rankings
            ],
            'alerts_sent': result.alerts_sent,
            'errors': result.errors,
            'scraped_data': result.scraped_data,
        }

        with open(filename, 'w') as f:
            json.dump(data, f, indent=2, default=str)

        # Also save latest summary
        latest = self.output_dir / "latest_summary.json"
        with open(latest, 'w') as f:
            json.dump(data, f, indent=2, default=str)

    def _update_firms_yaml(self, scraped_firms: dict) -> bool:
        """
        Update firms.yaml with scraped firm data.
        Updates programs for BOTH successful AND failed scrapes (using fallback data for failed).
        Also updates scrape metadata (status, error, timestamp, source_url, fees) for ALL firms.
        """
        if not self.config.auto_update_yaml:
            logger.info("Auto-update disabled. Changes not written to firms.yaml")
            return False

        try:
            from ruamel.yaml import YAML
            from loops.rules_watcher.scraper import SCRAPER_REGISTRY
            yaml_loader = YAML(typ='safe')
            yaml_dumper = YAML()
            yaml_dumper.indent(mapping=2, sequence=4, offset=2)
            yaml_dumper.preserve_quotes = True

            # Load current firms.yaml
            with open(self.config.firms_yaml_path) as f:
                current_data = yaml_loader.load(f) or {}

            # Build reverse mapping: display_name -> registry_key
            # We need to instantiate scrapers to get their display names
            name_to_key = {}
            for key, factory in SCRAPER_REGISTRY.items():
                scraper = factory()
                name_to_key[scraper.firm_name] = key

            updated_count = 0
            for firm_name, scraped in scraped_firms.items():
                # Use registry key mapping instead of deriving from name
                firm_key = name_to_key.get(firm_name, firm_name.lower().replace(' ', '').replace('-', '_'))
                if firm_key not in current_data:
                    current_data[firm_key] = {'name': firm_name, 'programs': []}

                # Update scrape metadata for ALL firms (including failed scrapes)
                # This allows dashboard to show scrape status, errors, and last attempted time
                current_data[firm_key]['scrape_metadata'] = {
                    'overall_status': scraped.overall_status.value if hasattr(scraped.overall_status, 'value') else scraped.overall_status,
                    'scrape_error': scraped.scrape_error,
                    'scraped_at': scraped.scraped_at.isoformat() if hasattr(scraped, 'scraped_at') and scraped.scraped_at else None,
                    'source_urls': scraped.source_urls if hasattr(scraped, 'source_urls') else [],
                }

                # REPLACE programs entirely with scraped programs (includes fallback data for failed scrapes)
                # This ensures failed scrapes show correct status/fees and removes stale programs
                if scraped.programs:
                    scraped_programs_list = []
                    for p in scraped.programs:
                        # ScrapedProgram is a dataclass, use attribute access
                        prog_name = p.name
                        scraped_prog = {
                            'name': prog_name,
                            'fee': p.fee,
                            'account_size': p.account_size,
                            'phase_1': p.phase_1 if isinstance(p.phase_1, dict) else p.phase_1.__dict__,
                            'phase_2': p.phase_2 if isinstance(p.phase_2, dict) else p.phase_2.__dict__,
                            'funded': p.funded if isinstance(p.funded, dict) else p.funded.__dict__,
                            'restrictions': p.restrictions if isinstance(p.restrictions, dict) else p.restrictions.__dict__,
                            'instrument_type': p.instrument_type.value if hasattr(p.instrument_type, 'value') else p.instrument_type,
                            # Include scrape metadata per program
                            'scrape_status': p.scrape_status.value if hasattr(p.scrape_status, 'value') else p.scrape_status,
                            'scrape_error': p.scrape_error,
                            'scraped_at': p.scraped_at.isoformat() if p.scraped_at else None,
                            'source_url': p.source_url or '',
                        }
                        scraped_programs_list.append(scraped_prog)

                    current_data[firm_key]['programs'] = scraped_programs_list
                    updated_count += 1
                else:
                    # No programs at all (scraper completely failed - no fallback)
                    # Mark existing programs as not_attempted with error
                    for p in current_data[firm_key]['programs']:
                        p['scrape_status'] = 'not_attempted'
                        p['scrape_error'] = scraped.scrape_error
                        p['scraped_at'] = scraped.scraped_at.isoformat() if hasattr(scraped, 'scraped_at') and scraped.scraped_at else None
                        p['source_url'] = scraped.source_urls[0] if scraped.source_urls else ''

            # Write back
            with open(self.config.firms_yaml_path, 'w') as f:
                yaml_dumper.dump(current_data, f)

            logger.info(f"Updated firms.yaml with {updated_count} firms from scrapes (metadata updated for all)")
            return True

        except Exception as e:
            logger.error(f"Failed to update firms.yaml: {e}")
            return False


def run_watch_cycle(
    strategies: dict = None,
    config: WatcherConfig = None,
    scraped_firms: dict = None
) -> WatchCycleResult:
    """Convenience function to run one watch cycle."""
    watcher = RulesWatcher(config)
    return watcher.run_cycle(strategies, scraped_firms)


if __name__ == "__main__":
    # Test with sample strategies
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

    # Run watch cycle
    config = WatcherConfig(
        firms_yaml_path="config/firms.yaml",
        output_dir="logs/rules_watcher",
        notify_on_changes=False,  # Disable for testing
    )

    result = run_watch_cycle(strategies, config)

    print(f"\nWatch Cycle Result:")
    print(f"  Firms scraped: {result.firms_scraped}")
    print(f"  Firms with changes: {result.firms_with_changes}")
    print(f"  Total changes: {result.total_changes}")
    print(f"  Critical: {result.critical_changes}, High: {result.high_changes}, Medium: {result.medium_changes}, Low: {result.low_changes}")
    print(f"  Resimulations: {len(result.resimulation_results)}")
    print(f"  Rankings: {len(result.rankings)}")
    print(f"  Alerts sent: {result.alerts_sent}")
    print(f"  Errors: {result.errors}")

    if result.rankings:
        print("\nTop 5 Firms by Edge Ratio:")
        for r in result.rankings[:5]:
            print(f"  {r.firm} {r.program}: Edge={r.best_edge_ratio:.2f}, Fee=${r.fee}, Coinflip EV=${r.coinflip_ev:.0f}")