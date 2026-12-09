"""
Loop 1: Audit Agent Package

Nightly live trade pull → compare vs backtest → flag regime divergence → report only
"""

from loops.audit.audit_agent import (
    AuditAgent,
    AuditReport,
    StrategyAudit,
    Alert,
    RegimeDetector,
    run_audit,
)
from loops.audit.trade_ingest import (
    TradeIngestor,
    LiveTradeConfig,
    create_sample_live_data,
)
from loops.audit.backtest_compare import (
    BacktestComparator,
    ComparisonResult,
    compare_backtest_vs_live,
)
from loops.audit.regime_detector import (
    RegimeDetector,
    RegimeResult,
    MultiTimeframeRegimeDetector,
)
from loops.audit.report import (
    ReportGenerator,
    ReportAggregator,
    generate_audit_report,
)

__all__ = [
    # Audit Agent
    'AuditAgent',
    'AuditReport',
    'StrategyAudit',
    'Alert',
    'run_audit',
    # Trade Ingestion
    'TradeIngestor',
    'LiveTradeConfig',
    'create_sample_live_data',
    # Backtest Comparison
    'BacktestComparator',
    'ComparisonResult',
    'compare_backtest_vs_live',
    # Regime Detection
    'RegimeDetector',
    'RegimeResult',
    'MultiTimeframeRegimeDetector',
    # Reporting
    'ReportGenerator',
    'ReportAggregator',
    'generate_audit_report',
]

__version__ = '1.0.0'