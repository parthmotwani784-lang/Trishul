"""
Loop 2: Rules Watcher Package

6-hour firm rule scrape → diff detection → auto-resimulate → rank firms by ROI
"""

from loops.rules_watcher.watcher import (
    RulesWatcher,
    WatcherConfig,
    WatchCycleResult,
    run_watch_cycle,
)
from loops.rules_watcher.scraper import (
    FirmScraper,
    ScrapedFirm,
    ScrapedProgram,
    ScrapeStatus,
    PhaseRules,
    FundedRules,
    Restrictions,
    scrape_all_firms,
    scrape_firm,
    get_scraper,
)
from loops.rules_watcher.diff import (
    detect_changes,
    RuleChange,
    Severity,
    format_changes_report,
    changes_to_dict,
)
from loops.rules_watcher.resimulate import (
    resimulate_affected,
    ResimulationResult,
    run_full_resimulation,
)
from loops.rules_watcher.ranking import (
    rank_firms,
    FirmRanking,
    generate_ranking_report,
    ranking_to_dataframe,
    save_rankings_csv,
)
from loops.rules_watcher.notifier import (
    Notifier,
    NotifierConfig,
    Alert,
    create_notifier_from_env,
)

__all__ = [
    # Watcher
    'RulesWatcher',
    'WatcherConfig',
    'WatchCycleResult',
    'run_watch_cycle',
    # Scraper
    'FirmScraper',
    'ScrapedFirm',
    'ScrapedProgram',
    'ScrapeStatus',
    'PhaseRules',
    'FundedRules',
    'Restrictions',
    'scrape_all_firms',
    'scrape_firm',
    'get_scraper',
    # Diff
    'detect_changes',
    'RuleChange',
    'Severity',
    'format_changes_report',
    'changes_to_dict',
    # Resimulate
    'resimulate_affected',
    'ResimulationResult',
    'run_full_resimulation',
    # Ranking
    'rank_firms',
    'FirmRanking',
    'generate_ranking_report',
    'ranking_to_dataframe',
    'save_rankings_csv',
    # Notifier
    'Notifier',
    'NotifierConfig',
    'Alert',
    'create_notifier_from_env',
]

__version__ = '1.0.0'