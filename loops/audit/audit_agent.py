"""
Loop 1: Audit Agent
Nightly live trade pull → compare vs backtest → flag regime divergence → report only
"""

from dataclasses import dataclass, field
from datetime import datetime, date, timedelta
from typing import Optional
from pathlib import Path
import json
import logging
import pandas as pd
import numpy as np

from dash.quant_dash.core.trade_schema import TradeList
from dash.quant_dash.core.statistics import StatisticsEngine, analyze_strategy
from dash.quant_dash.core.monte_carlo import MonteCarlo
from dash.quant_dash.core.correlation import CorrelationEngine

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@dataclass
class Alert:
    """Single audit alert."""
    severity: str          # 'CRITICAL', 'WARNING', 'INFO'
    strategy: str
    account: str
    metric: str
    backtest_value: float
    live_value: float
    delta: float
    threshold: float
    message: str
    regime_shift: Optional[str] = None


@dataclass
class StrategyAudit:
    """Complete audit result for one strategy on one account."""
    strategy: str
    account: str
    date: date
    backtest_trades: TradeList
    live_trades: TradeList
    alerts: list[Alert] = field(default_factory=list)
    regime_backtest: str = ""
    regime_live: str = ""
    summary: str = ""


@dataclass
class AuditReport:
    """Full audit report for a date."""
    date: date
    accounts_audited: int
    strategies_audited: int
    strategy_audits: list[StrategyAudit]
    alerts_critical: int = 0
    alerts_warning: int = 0
    alerts_info: int = 0

    def to_markdown(self) -> str:
        """Generate Markdown report."""
        lines = [
            f"# Audit Report — {self.date.isoformat()}",
            "",
            "## Summary",
            f"- Accounts audited: {self.accounts_audited}",
            f"- Strategies audited: {self.strategies_audited}",
            f"- 🔴 Critical Alerts: {self.alerts_critical}",
            f"- 🟡 Warnings: {self.alerts_warning}",
            f"- 🔵 Info: {self.alerts_info}",
            "",
        ]

        # Critical alerts first
        critical_alerts = []
        warning_alerts = []
        info_alerts = []

        for audit in self.strategy_audits:
            for alert in audit.alerts:
                if alert.severity == 'CRITICAL':
                    critical_alerts.append((audit, alert))
                elif alert.severity == 'WARNING':
                    warning_alerts.append((audit, alert))
                else:
                    info_alerts.append((audit, alert))

        if critical_alerts:
            lines.append("## 🔴 Critical Alerts")
            for audit, alert in critical_alerts:
                lines.append(f"### {audit.strategy} ({audit.account})")
                lines.append(f"- **{alert.metric}**: {alert.backtest_value:.2f} → {alert.live_value:.2f} (Δ {alert.delta:+.2f})")
                lines.append(f"- Threshold: {alert.threshold}")
                lines.append(f"- {alert.message}")
                if alert.regime_shift:
                    lines.append(f"- **Regime Shift**: {alert.regime_shift}")
                lines.append("")

        if warning_alerts:
            lines.append("## 🟡 Warnings")
            for audit, alert in warning_alerts:
                lines.append(f"### {audit.strategy} ({audit.account})")
                lines.append(f"- **{alert.metric}**: {alert.backtest_value:.2f} → {alert.live_value:.2f} (Δ {alert.delta:+.2f})")
                lines.append(f"- Threshold: {alert.threshold}")
                lines.append(f"- {alert.message}")
                if alert.regime_shift:
                    lines.append(f"- **Regime Shift**: {alert.regime_shift}")
                lines.append("")

        if info_alerts:
            lines.append("## 🔵 Info")
            for audit, alert in info_alerts:
                lines.append(f"### {audit.strategy} ({audit.account})")
                lines.append(f"- **{alert.metric}**: {alert.backtest_value:.2f} → {alert.live_value:.2f} (Δ {alert.delta:+.2f})")
                lines.append(f"- {alert.message}")
                lines.append("")

        # Clean strategies
        clean = [a for a in self.strategy_audits if len(a.alerts) == 0]
        if clean:
            lines.append("## ✅ Clean Strategies")
            for audit in clean:
                lines.append(f"- {audit.strategy} ({audit.account}): All metrics within tolerance")
            lines.append("")

        lines.append("---")
        lines.append(f"*Generated: {datetime.now().isoformat()}*")
        return "\n".join(lines)

    def to_json(self) -> str:
        """Generate JSON report."""
        return json.dumps({
            'date': self.date.isoformat(),
            'accounts_audited': self.accounts_audited,
            'strategies_audited': self.strategies_audited,
            'alerts_critical': self.alerts_critical,
            'alerts_warning': self.alerts_warning,
            'alerts_info': self.alerts_info,
            'strategy_audits': [
                {
                    'strategy': a.strategy,
                    'account': a.account,
                    'alerts': [
                        {
                            'severity': al.severity,
                            'metric': al.metric,
                            'backtest': al.backtest_value,
                            'live': al.live_value,
                            'delta': al.delta,
                            'threshold': al.threshold,
                            'message': al.message,
                            'regime_shift': al.regime_shift,
                        }
                        for al in a.alerts
                    ],
                    'regime_backtest': a.regime_backtest,
                    'regime_live': a.regime_live,
                }
                for a in self.strategy_audits
            ],
            'generated_at': datetime.now().isoformat(),
        }, indent=2, default=str)


class RegimeDetector:
    """Detects market regime from price data or trade characteristics."""

    def __init__(self):
        pass

    def detect_from_trades(self, trades: TradeList, lookback_days: int = 30) -> str:
        """
        Detect regime from trade P&L patterns.
        Returns: 'TREND', 'CHOP', 'VOLATILE', 'UNKNOWN'
        """
        if len(trades) < 10:
            return 'UNKNOWN'

        from_date = (datetime.now() - timedelta(days=lookback_days)).strftime('%Y-%m-%d')
        to_date = datetime.now().strftime('%Y-%m-%d')
        recent = trades.filter_date(from_date, to_date)
        if len(recent) < 10:
            recent = trades

        daily = recent.daily_pnl()
        if len(daily) < 5:
            return 'UNKNOWN'

        returns = daily.values

        # ADX-like proxy: trend strength from directional consistency
        directional = np.sum(np.diff(np.sign(returns)) == 0) / max(1, len(returns) - 1)

        # Volatility
        vol = np.std(returns) / max(1e-6, np.mean(np.abs(returns)))

        # Win rate stability
        win_rate = (returns > 0).mean()

        # Regime logic
        if directional > 0.6 and win_rate > 0.55:
            return 'TREND'
        elif vol > 2.0:
            return 'VOLATILE'
        elif directional < 0.4:
            return 'CHOP'
        else:
            return 'MIXED'

    def detect_from_price(self, price_series: pd.Series, period: int = 14) -> str:
        """
        Detect regime from price data using ADX + ATR.
        Requires price data with OHLC.
        """
        # Placeholder - would need OHLC data
        return 'UNKNOWN'


class AuditAgent:
    """
    Main audit orchestrator.

    Usage:
        agent = AuditAgent(
            live_trades_path="data/live",
            backtest_cache_path="data/backtests",
            output_path="logs/audit"
        )
        report = agent.run_audit(audit_date=date.today() - timedelta(days=1))
        print(report.to_markdown())
    """

    def __init__(
        self,
        live_trades_path: str = "data/live",
        backtest_cache_path: str = "data/backtests",
        output_path: str = "logs/audit",
        alert_thresholds: dict = None,
    ):
        self.live_trades_path = Path(live_trades_path)
        self.backtest_cache_path = Path(backtest_cache_path)
        self.output_path = Path(output_path)
        self.output_path.mkdir(parents=True, exist_ok=True)

        # Default alert thresholds
        self.thresholds = {
            'win_rate_drop_pct': 15.0,        # Alert if live WR drops >15% below backtest
            'profit_factor_drop': 0.7,        # Alert if PF drops >0.7
            'profit_factor_absolute': 1.0,    # CRITICAL if PF < 1.0 for 60 trades
            'avg_win_drop_pct': 20.0,         # Alert if avg win drops >20%
            'avg_loss_increase_pct': 20.0,    # Alert if avg loss increases >20%
            'max_dd_multiple': 2.0,           # CRITICAL if live DD > 2x backtest max DD
            'sharpe_drop': 1.0,               # Alert if Sharpe drops >1.0
            'consecutive_trades_pf_below': 60,  # CRITICAL if PF < 1.0 for N trades
        }
        if alert_thresholds:
            self.thresholds.update(alert_thresholds)

        self.stats_engine = StatisticsEngine()
        self.monte_carlo = MonteCarlo()
        self.correlation_engine = CorrelationEngine()
        self.regime_detector = RegimeDetector()

    def run_audit(self, audit_date: date = None, account_filter: list[str] = None) -> AuditReport:
        """
        Run full audit for a specific date.

        Args:
            audit_date: Date to audit (default: yesterday)
            account_filter: List of account IDs to audit (default: all)
        """
        if audit_date is None:
            audit_date = date.today() - timedelta(days=1)

        logger.info(f"Starting audit for {audit_date}")

        # 1. Load live trades for the date
        live_by_strategy_account = self._load_live_trades(audit_date, account_filter)

        # 2. Load corresponding backtests
        backtests = self._load_backtests(live_by_strategy_account)

        # 3. Run comparison for each strategy/account
        strategy_audits = []
        for (strategy, account), live_trades in live_by_strategy_account.items():
            backtest_trades = backtests.get((strategy, account))

            if backtest_trades is None or len(backtest_trades) == 0:
                logger.warning(f"No backtest found for {strategy} on {account}")
                continue

            if len(live_trades) == 0:
                logger.warning(f"No live trades for {strategy} on {account}")
                continue

            audit = self._audit_strategy(strategy, account, audit_date, backtest_trades, live_trades)
            strategy_audits.append(audit)

        # 4. Compile report
        report = AuditReport(
            date=audit_date,
            accounts_audited=len(set(a.account for a in strategy_audits)),
            strategies_audited=len(strategy_audits),
            strategy_audits=strategy_audits,
        )

        # Count alerts
        for audit in strategy_audits:
            for alert in audit.alerts:
                if alert.severity == 'CRITICAL':
                    report.alerts_critical += 1
                elif alert.severity == 'WARNING':
                    report.alerts_warning += 1
                else:
                    report.alerts_info += 1

        # 5. Save report
        self._save_report(report)

        logger.info(f"Audit complete: {report.accounts_audited} accounts, {report.strategies_audited} strategies, "
                    f"{report.alerts_critical} critical, {report.alerts_warning} warnings")

        return report

    def _load_live_trades(self, audit_date: date, account_filter: list[str] = None) -> dict:
        """Load live trades from EA log files grouped by strategy and account."""
        # Expected structure: data/live/{account}/{strategy}/{date}.json
        # Or: data/live/{date}/{account}_{strategy}.json

        result = {}

        # Try date-based structure first
        date_file = self.live_trades_path / f"{audit_date.isoformat()}.json"
        if date_file.exists():
            with open(date_file) as f:
                data = json.load(f)
            for item in data:
                key = (item.get('strategy', 'unknown'), item.get('account', 'default'))
                if account_filter and item.get('account') not in account_filter:
                    continue
                if key not in result:
                    result[key] = []
                result[key].append(item)

        # Also check account/strategy structure
        for account_dir in self.live_trades_path.iterdir():
            if not account_dir.is_dir():
                continue
            if account_filter and account_dir.name not in account_filter:
                continue

            for strat_dir in account_dir.iterdir():
                if not strat_dir.is_dir():
                    continue

                date_file = strat_dir / f"{audit_date.isoformat()}.json"
                if date_file.exists():
                    with open(date_file) as f:
                        trades_data = json.load(f)
                    key = (strat_dir.name, account_dir.name)
                    if key not in result:
                        result[key] = []
                    result[key].extend(trades_data)

        # Convert to TradeList
        tl_result = {}
        for key, trades_data in result.items():
            tl_result[key] = TradeList.from_prop_simulator_format(trades_data)

        return tl_result

    def _load_backtests(self, live_keys: dict) -> dict:
        """Load most recent backtest for each strategy/account."""
        result = {}

        for (strategy, account) in live_keys.keys():
            # Look for backtest files: data/backtests/{strategy}_{timestamp}.json
            pattern = f"{strategy}_*.json"
            backtest_files = list(self.backtest_cache_path.glob(pattern))

            if not backtest_files:
                # Try without account in name
                pattern = f"{strategy}*.json"
                backtest_files = list(self.backtest_cache_path.glob(pattern))

            if backtest_files:
                # Get most recent
                latest = max(backtest_files, key=lambda f: f.stat().st_mtime)
                try:
                    with open(latest) as f:
                        data = json.load(f)

                    # Handle both StrategyCard format and raw trade list
                    if 'in_sample_trades' in data:
                        # StrategyCard format - extract in-sample trades
                        trades_data = data['in_sample_trades']
                    elif 'trades' in data:
                        trades_data = data['trades']
                    else:
                        trades_data = data

                    result[(strategy, account)] = TradeList.from_prop_simulator_format(trades_data)
                except Exception as e:
                    logger.error(f"Failed to load backtest {latest}: {e}")

        return result

    def _audit_strategy(
        self,
        strategy: str,
        account: str,
        audit_date: date,
        backtest_trades: TradeList,
        live_trades: TradeList
    ) -> StrategyAudit:
        """Compare live vs backtest for one strategy/account."""
        alerts = []

        # Compute statistics
        bt_stats = self.stats_engine.analyze(backtest_trades)
        live_stats = self.stats_engine.analyze(live_trades)

        # Detect regimes
        regime_bt = self.regime_detector.detect_from_trades(backtest_trades)
        regime_live = self.regime_detector.detect_from_trades(live_trades)

        # --- Metric Comparisons ---

        # Win Rate
        wr_delta = live_stats.win_rate - bt_stats.win_rate
        if wr_delta < -self.thresholds['win_rate_drop_pct']:
            severity = 'CRITICAL' if wr_delta < -20 else 'WARNING'
            alerts.append(Alert(
                severity=severity,
                strategy=strategy,
                account=account,
                metric='Win Rate',
                backtest_value=bt_stats.win_rate,
                live_value=live_stats.win_rate,
                delta=wr_delta,
                threshold=self.thresholds['win_rate_drop_pct'],
                message=f"Win rate dropped {abs(wr_delta):.1f}% below backtest",
                regime_shift=f"Backtest={regime_bt}, Live={regime_live}" if regime_bt != regime_live else None
            ))

        # Profit Factor
        pf_delta = live_stats.profit_factor - bt_stats.profit_factor
        if pf_delta < -self.thresholds['profit_factor_drop']:
            alerts.append(Alert(
                severity='WARNING',
                strategy=strategy,
                account=account,
                metric='Profit Factor',
                backtest_value=bt_stats.profit_factor,
                live_value=live_stats.profit_factor,
                delta=pf_delta,
                threshold=self.thresholds['profit_factor_drop'],
                message=f"Profit factor dropped {abs(pf_delta):.2f} below backtest",
            ))

        # Critical: PF < 1.0 for 60+ trades
        if live_stats.n_trades >= self.thresholds['consecutive_trades_pf_below'] and live_stats.profit_factor < self.thresholds['profit_factor_absolute']:
            alerts.append(Alert(
                severity='CRITICAL',
                strategy=strategy,
                account=account,
                metric='Profit Factor',
                backtest_value=bt_stats.profit_factor,
                live_value=live_stats.profit_factor,
                delta=pf_delta,
                threshold=self.thresholds['profit_factor_absolute'],
                message=f"PF < 1.0 for {live_stats.n_trades} consecutive trades — KILL CONDITION",
                regime_shift=f"Backtest={regime_bt}, Live={regime_live}" if regime_bt != regime_live else None
            ))

        # Avg Win
        aw_delta_pct = (live_stats.avg_win - bt_stats.avg_win) / abs(bt_stats.avg_win) * 100 if bt_stats.avg_win != 0 else 0
        if aw_delta_pct < -self.thresholds['avg_win_drop_pct']:
            alerts.append(Alert(
                severity='WARNING',
                strategy=strategy,
                account=account,
                metric='Avg Win',
                backtest_value=bt_stats.avg_win,
                live_value=live_stats.avg_win,
                delta=aw_delta_pct,
                threshold=self.thresholds['avg_win_drop_pct'],
                message=f"Average win dropped {abs(aw_delta_pct):.1f}% below backtest",
            ))

        # Avg Loss
        al_delta_pct = (abs(live_stats.avg_loss) - abs(bt_stats.avg_loss)) / abs(bt_stats.avg_loss) * 100 if bt_stats.avg_loss != 0 else 0
        if al_delta_pct > self.thresholds['avg_loss_increase_pct']:
            alerts.append(Alert(
                severity='WARNING',
                strategy=strategy,
                account=account,
                metric='Avg Loss',
                backtest_value=bt_stats.avg_loss,
                live_value=live_stats.avg_loss,
                delta=al_delta_pct,
                threshold=self.thresholds['avg_loss_increase_pct'],
                message=f"Average loss increased {al_delta_pct:.1f}% above backtest",
            ))

        # Max Drawdown
        dd_multiple = live_stats.max_drawdown_pct / bt_stats.max_drawdown_pct if bt_stats.max_drawdown_pct > 0 else 0
        if dd_multiple > self.thresholds['max_dd_multiple']:
            alerts.append(Alert(
                severity='CRITICAL',
                strategy=strategy,
                account=account,
                metric='Max Drawdown',
                backtest_value=bt_stats.max_drawdown_pct,
                live_value=live_stats.max_drawdown_pct,
                delta=dd_multiple,
                threshold=self.thresholds['max_dd_multiple'],
                message=f"Live max DD is {dd_multiple:.2f}x backtest max DD — KILL CONDITION",
                regime_shift=f"Backtest={regime_bt}, Live={regime_live}" if regime_bt != regime_live else None
            ))

        # Sharpe
        sharpe_delta = live_stats.sharpe_annualized - bt_stats.sharpe_annualized
        if sharpe_delta < -self.thresholds['sharpe_drop']:
            alerts.append(Alert(
                severity='WARNING',
                strategy=strategy,
                account=account,
                metric='Sharpe (Annualized)',
                backtest_value=bt_stats.sharpe_annualized,
                live_value=live_stats.sharpe_annualized,
                delta=sharpe_delta,
                threshold=self.thresholds['sharpe_drop'],
                message=f"Sharpe dropped {abs(sharpe_delta):.2f} below backtest",
            ))

        # Regime shift detection
        if regime_bt != regime_live and regime_bt != 'UNKNOWN' and regime_live != 'UNKNOWN':
            if regime_bt == 'TREND' and regime_live == 'CHOP':
                alerts.append(Alert(
                    severity='CRITICAL',
                    strategy=strategy,
                    account=account,
                    metric='Regime',
                    backtest_value=0,
                    live_value=0,
                    delta=0,
                    threshold=0,
                    message=f"Regime shift: Backtest was TREND, Live is CHOP — Strategy may not be suited for current regime",
                    regime_shift=f"Backtest={regime_bt} → Live={regime_live}"
                ))
            elif regime_bt == 'CHOP' and regime_live == 'TREND':
                alerts.append(Alert(
                    severity='WARNING',
                    strategy=strategy,
                    account=account,
                    metric='Regime',
                    backtest_value=0,
                    live_value=0,
                    delta=0,
                    threshold=0,
                    message=f"Regime shift: Backtest was CHOP, Live is TREND — Monitor for adaptation",
                    regime_shift=f"Backtest={regime_bt} → Live={regime_live}"
                ))

        # Build summary
        passed = len([a for a in alerts if a.severity != 'INFO'])
        summary = f"{len(live_trades)} live trades vs {len(backtest_trades)} backtest trades | Alerts: {len(alerts)}"

        return StrategyAudit(
            strategy=strategy,
            account=account,
            date=audit_date,
            backtest_trades=backtest_trades,
            live_trades=live_trades,
            alerts=alerts,
            regime_backtest=regime_bt,
            regime_live=regime_live,
            summary=summary,
        )

    def _save_report(self, report: AuditReport):
        """Save report to files."""
        date_str = report.date.isoformat()

        # Markdown
        md_path = self.output_path / f"{date_str}.md"
        with open(md_path, 'w') as f:
            f.write(report.to_markdown())

        # JSON
        json_path = self.output_path / f"{date_str}.json"
        with open(json_path, 'w') as f:
            f.write(report.to_json())

        logger.info(f"Report saved: {md_path}, {json_path}")


def run_audit(
    audit_date: date = None,
    live_trades_path: str = "data/live",
    backtest_cache_path: str = "data/backtests",
    output_path: str = "logs/audit",
    account_filter: list[str] = None,
) -> AuditReport:
    """Convenience function to run audit."""
    agent = AuditAgent(
        live_trades_path=live_trades_path,
        backtest_cache_path=backtest_cache_path,
        output_path=output_path,
    )
    return agent.run_audit(audit_date=audit_date, account_filter=account_filter)


if __name__ == "__main__":
    import sys
    from datetime import date, timedelta

    # Allow date argument: python -m loops.audit.audit_agent 2025-01-15
    audit_date = None
    if len(sys.argv) > 1:
        try:
            audit_date = date.fromisoformat(sys.argv[1])
        except ValueError:
            print(f"Invalid date format: {sys.argv[1]}. Use YYYY-MM-DD")
            sys.exit(1)

    report = run_audit(audit_date=audit_date)
    print(report.to_markdown())