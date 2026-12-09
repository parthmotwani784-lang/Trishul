"""
Audit Report Generation — Multiple output formats for audit results.

Supports:
- Markdown (human readable)
- JSON (machine readable)
- HTML (dashboard integration)
- CSV (spreadsheet analysis)
"""

from dataclasses import dataclass, asdict
from datetime import date, datetime
from typing import Optional
from pathlib import Path
import json
import logging

from loops.audit.audit_agent import AuditReport, StrategyAudit, Alert

logger = logging.getLogger(__name__)


class ReportGenerator:
    """
    Generates audit reports in multiple formats.

    Usage:
        generator = ReportGenerator(output_dir="logs/audit")
        generator.save(report, formats=['md', 'json', 'html'])
    """

    def __init__(self, output_dir: str = "logs/audit"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def save(
        self,
        report: AuditReport,
        formats: list[str] = None,
        filename_prefix: str = ""
    ) -> dict[str, Path]:
        """
        Save report in multiple formats.

        Args:
            report: AuditReport to save
            formats: List of formats ['md', 'json', 'html', 'csv']
            filename_prefix: Optional prefix for filenames

        Returns:
            Dict of format -> file path
        """
        if formats is None:
            formats = ['md', 'json']

        date_str = report.date.isoformat()
        prefix = f"{filename_prefix}_" if filename_prefix else ""
        saved = {}

        if 'md' in formats:
            path = self.output_dir / f"{prefix}{date_str}.md"
            self._save_markdown(report, path)
            saved['md'] = path

        if 'json' in formats:
            path = self.output_dir / f"{prefix}{date_str}.json"
            self._save_json(report, path)
            saved['json'] = path

        if 'html' in formats:
            path = self.output_dir / f"{prefix}{date_str}.html"
            self._save_html(report, path)
            saved['html'] = path

        if 'csv' in formats:
            path = self.output_dir / f"{prefix}{date_str}_alerts.csv"
            self._save_csv(report, path)
            saved['csv'] = path

        logger.info(f"Report saved in {len(saved)} formats: {list(saved.keys())}")
        return saved

    def _save_markdown(self, report: AuditReport, path: Path):
        """Save as Markdown."""
        with open(path, 'w') as f:
            f.write(report.to_markdown())

    def _save_json(self, report: AuditReport, path: Path):
        """Save as JSON."""
        with open(path, 'w') as f:
            f.write(report.to_json())

    def _save_html(self, report: AuditReport, path: Path):
        """Save as HTML with styling."""
        html = self._generate_html(report)
        with open(path, 'w') as f:
            f.write(html)

    def _save_csv(self, report: AuditReport, path: Path):
        """Save alerts as CSV for spreadsheet analysis."""
        import csv

        with open(path, 'w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow([
                'Date', 'Strategy', 'Account', 'Severity', 'Metric',
                'Backtest Value', 'Live Value', 'Delta', 'Threshold',
                'Message', 'Regime Shift', 'Regime Backtest', 'Regime Live'
            ])

            for audit in report.strategy_audits:
                for alert in audit.alerts:
                    writer.writerow([
                        report.date.isoformat(),
                        audit.strategy,
                        audit.account,
                        alert.severity,
                        alert.metric,
                        f"{alert.backtest_value:.4f}",
                        f"{alert.live_value:.4f}",
                        f"{alert.delta:.4f}",
                        f"{alert.threshold:.4f}",
                        alert.message,
                        alert.regime_shift or "",
                        audit.regime_backtest,
                        audit.regime_live,
                    ])

    def _generate_html(self, report: AuditReport) -> str:
        """Generate styled HTML report."""
        severity_colors = {
            'CRITICAL': '#dc3545',
            'WARNING': '#ffc107',
            'INFO': '#17a2b8',
        }

        severity_icons = {
            'CRITICAL': '🔴',
            'WARNING': '🟡',
            'INFO': '🔵',
        }

        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Audit Report - {report.date}</title>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; margin: 0; padding: 20px; background: #f8f9fa; }}
        .container {{ max-width: 1000px; margin: 0 auto; background: white; border-radius: 8px; box-shadow: 0 2px 10px rgba(0,0,0,0.1); overflow: hidden; }}
        .header {{ background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; padding: 30px; }}
        .header h1 {{ margin: 0; font-size: 28px; }}
        .header .meta {{ margin-top: 10px; opacity: 0.9; font-size: 14px; }}
        .summary {{ padding: 20px; display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 15px; border-bottom: 1px solid #eee; }}
        .stat-card {{ background: #f8f9fa; padding: 15px; border-radius: 6px; text-align: center; }}
        .stat-value {{ font-size: 24px; font-weight: bold; }}
        .stat-label {{ font-size: 12px; color: #666; text-transform: uppercase; margin-top: 4px; }}
        .stat-critical {{ color: #dc3545; }}
        .stat-warning {{ color: #ffc107; }}
        .stat-info {{ color: #17a2b8; }}
        .stat-clean {{ color: #28a745; }}
        .section {{ padding: 20px; border-bottom: 1px solid #eee; }}
        .section:last-child {{ border-bottom: none; }}
        .section h2 {{ margin-top: 0; color: #333; font-size: 18px; }}
        .alert {{ background: #fff; border: 1px solid #ddd; border-radius: 6px; padding: 15px; margin-bottom: 15px; }}
        .alert-critical {{ border-left: 4px solid #dc3545; }}
        .alert-warning {{ border-left: 4px solid #ffc107; }}
        .alert-info {{ border-left: 4px solid #17a2b8; }}
        .alert-header {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px; }}
        .alert-strategy {{ font-weight: bold; font-size: 16px; }}
        .alert-severity {{ padding: 4px 12px; border-radius: 20px; font-size: 12px; font-weight: bold; color: white; }}
        .alert-metric {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(120px, 1fr)); gap: 10px; margin: 10px 0; }}
        .metric-item {{ background: #f8f9fa; padding: 10px; border-radius: 4px; }}
        .metric-label {{ font-size: 11px; color: #666; text-transform: uppercase; }}
        .metric-value {{ font-size: 16px; font-weight: bold; }}
        .alert-message {{ color: #333; margin: 10px 0; }}
        .regime-shift {{ background: #fff3cd; border: 1px solid #ffc107; padding: 8px; border-radius: 4px; font-size: 13px; }}
        .clean-list {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(250px, 1fr)); gap: 10px; }}
        .clean-item {{ background: #d4edda; border: 1px solid #c3e6cb; padding: 10px; border-radius: 4px; }}
        .footer {{ padding: 20px; text-align: center; color: #666; font-size: 12px; background: #f8f9fa; }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>📊 Audit Report</h1>
            <div class="meta">{report.date.isoformat()} — Generated {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</div>
        </div>

        <div class="summary">
            <div class="stat-card">
                <div class="stat-value">{report.accounts_audited}</div>
                <div class="stat-label">Accounts Audited</div>
            </div>
            <div class="stat-card">
                <div class="stat-value">{report.strategies_audited}</div>
                <div class="stat-label">Strategies Audited</div>
            </div>
            <div class="stat-card">
                <div class="stat-value stat-critical">{report.alerts_critical}</div>
                <div class="stat-label">Critical Alerts</div>
            </div>
            <div class="stat-card">
                <div class="stat-value stat-warning">{report.alerts_warning}</div>
                <div class="stat-label">Warnings</div>
            </div>
            <div class="stat-card">
                <div class="stat-value stat-info">{report.alerts_info}</div>
                <div class="stat-label">Info</div>
            </div>
        </div>
"""

        # Critical alerts
        critical_alerts = []
        warning_alerts = []
        info_alerts = []

        for audit in report.strategy_audits:
            for alert in audit.alerts:
                if alert.severity == 'CRITICAL':
                    critical_alerts.append((audit, alert))
                elif alert.severity == 'WARNING':
                    warning_alerts.append((audit, alert))
                else:
                    info_alerts.append((audit, alert))

        for severity, alerts, label in [
            ('CRITICAL', critical_alerts, 'Critical Alerts'),
            ('WARNING', warning_alerts, 'Warnings'),
            ('INFO', info_alerts, 'Info'),
        ]:
            if alerts:
                html += f"""
        <div class="section">
            <h2>{severity_icons[severity]} {label}</h2>
"""
                for audit, alert in alerts:
                    html += f"""
            <div class="alert alert-{severity.lower()}">
                <div class="alert-header">
                    <span class="alert-strategy">{audit.strategy} <small>({audit.account})</small></span>
                    <span class="alert-severity" style="background: {severity_colors[severity]}">{severity}</span>
                </div>
                <div class="alert-metric">
                    <div class="metric-item">
                        <div class="metric-label">Metric</div>
                        <div class="metric-value">{alert.metric}</div>
                    </div>
                    <div class="metric-item">
                        <div class="metric-label">Backtest</div>
                        <div class="metric-value">{alert.backtest_value:.2f}</div>
                    </div>
                    <div class="metric-item">
                        <div class="metric-label">Live</div>
                        <div class="metric-value">{alert.live_value:.2f}</div>
                    </div>
                    <div class="metric-item">
                        <div class="metric-label">Delta</div>
                        <div class="metric-value" style="color: {'#dc3545' if alert.delta < 0 else '#28a745'}">{alert.delta:+.2f}</div>
                    </div>
                    <div class="metric-item">
                        <div class="metric-label">Threshold</div>
                        <div class="metric-value">{alert.threshold}</div>
                    </div>
                </div>
                <div class="alert-message">{alert.message}</div>
"""
                    if alert.regime_shift:
                        html += f"""
                <div class="regime-shift"><strong>⚠️ Regime Shift:</strong> {alert.regime_shift}</div>
"""
                    html += """
            </div>
"""
                html += """
        </div>
"""

        # Clean strategies
        clean = [a for a in report.strategy_audits if len(a.alerts) == 0]
        if clean:
            html += f"""
        <div class="section">
            <h2>✅ Clean Strategies</h2>
            <div class="clean-list">
"""
            for audit in clean:
                html += f"""
                <div class="clean-item">{audit.strategy} <small>({audit.account})</small></div>
"""
            html += """
            </div>
        </div>
"""

        html += f"""
        <div class="footer">
            Trishul Audit Agent — {datetime.now().isoformat()}
        </div>
    </div>
</body>
</html>"""

        return html


class ReportAggregator:
    """
    Aggregates multiple audit reports for trend analysis.
    """

    def __init__(self, report_dir: str = "logs/audit"):
        self.report_dir = Path(report_dir)

    def load_reports(self, days: int = 30) -> list[AuditReport]:
        """Load audit reports from the last N days."""
        reports = []
        cutoff = date.today() - timedelta(days=days)

        for file in sorted(self.report_dir.glob("*.json")):
            try:
                # Parse date from filename
                date_str = file.stem.split('_')[-1]  # Handle prefix
                report_date = date.fromisoformat(date_str)

                if report_date >= cutoff:
                    with open(file) as f:
                        data = json.load(f)
                    # Reconstruct AuditReport (simplified)
                    reports.append(data)
            except Exception as e:
                logger.warning(f"Failed to load {file}: {e}")

        return reports

    def generate_trend_report(self, days: int = 30) -> str:
        """Generate trend analysis across multiple audit reports."""
        reports = self.load_reports(days)

        if not reports:
            return "No reports found for trend analysis."

        lines = [
            f"# Audit Trend Report — Last {days} Days",
            f"Generated: {datetime.now().isoformat()}",
            f"Reports analyzed: {len(reports)}",
            "",
        ]

        # Track strategy performance over time
        strategy_history = {}

        for report in reports:
            report_date = date.fromisoformat(report['date'])
            for audit in report.get('strategy_audits', []):
                key = f"{audit['strategy']} ({audit['account']})"
                if key not in strategy_history:
                    strategy_history[key] = []

                # Count alerts by severity
                crit = sum(1 for a in audit['alerts'] if a['severity'] == 'CRITICAL')
                warn = sum(1 for a in audit['alerts'] if a['severity'] == 'WARNING')

                strategy_history[key].append({
                    'date': report_date,
                    'critical': crit,
                    'warning': warn,
                    'total_alerts': len(audit['alerts']),
                })

        # Strategies with most alerts
        lines.append("## Strategies with Most Alerts")
        lines.append("")

        strategy_totals = {
            k: sum(v['total_alerts'] for v in vals)
            for k, vals in strategy_history.items()
        }

        for strategy, total in sorted(strategy_totals.items(), key=lambda x: -x[1])[:10]:
            vals = strategy_history[strategy]
            recent_crit = sum(v['critical'] for v in vals[-7:])  # Last 7 reports
            recent_warn = sum(v['warning'] for v in vals[-7:])

            lines.append(f"- **{strategy}**: {total} total alerts (7-day: {recent_crit} critical, {recent_warn} warnings)")

        lines.append("")
        lines.append("## Alert Trends (Last 7 Reports)")
        lines.append("")

        # Overall trend
        recent_reports = reports[-7:]
        total_crit_trend = []
        total_warn_trend = []

        for report in recent_reports:
            total_crit_trend.append(report.get('alerts_critical', 0))
            total_warn_trend.append(report.get('alerts_warning', 0))

        lines.append(f"- Critical alerts: {total_crit_trend} → Trend: {'↑' if total_crit_trend[-1] > total_crit_trend[0] else '↓' if total_crit_trend[-1] < total_crit_trend[0] else '→'}")
        lines.append(f"- Warnings: {total_warn_trend} → Trend: {'↑' if total_warn_trend[-1] > total_warn_trend[0] else '↓' if total_warn_trend[-1] < total_warn_trend[0] else '→'}")

        return "\n".join(lines)


def generate_audit_report(
    report: AuditReport,
    output_dir: str = "logs/audit",
    formats: list[str] = None
) -> dict[str, Path]:
    """Convenience function to generate report."""
    generator = ReportGenerator(output_dir)
    return generator.save(report, formats)


if __name__ == "__main__":
    # Test report generation
    from loops.audit.audit_agent import AuditReport, StrategyAudit, Alert
    from dash.quant_dash.core.trade_schema import TradeList
    from datetime import date, timedelta

    # Create mock data
    alert1 = Alert(
        severity='CRITICAL',
        strategy='Breakout_15m',
        account='12345',
        metric='Win Rate',
        backtest_value=55.0,
        live_value=38.0,
        delta=-17.0,
        threshold=15.0,
        message='Win rate dropped 17% below backtest',
        regime_shift='Backtest=TREND, Live=CHOP'
    )

    alert2 = Alert(
        severity='WARNING',
        strategy='TrendFollow_1h',
        account='12346',
        metric='Profit Factor',
        backtest_value=1.6,
        live_value=1.05,
        delta=-0.55,
        threshold=0.7,
        message='Profit factor approaching 1.0',
    )

    audit1 = StrategyAudit(
        strategy='Breakout_15m',
        account='12345',
        date=date.today() - timedelta(days=1),
        backtest_trades=TradeList(),
        live_trades=TradeList(),
        alerts=[alert1],
        regime_backtest='TREND',
        regime_live='CHOP',
    )

    audit2 = StrategyAudit(
        strategy='TrendFollow_1h',
        account='12346',
        date=date.today() - timedelta(days=1),
        backtest_trades=TradeList(),
        live_trades=TradeList(),
        alerts=[alert2],
        regime_backtest='TREND',
        regime_live='TREND',
    )

    audit3 = StrategyAudit(
        strategy='MeanRev_4h',
        account='12347',
        date=date.today() - timedelta(days=1),
        backtest_trades=TradeList(),
        live_trades=TradeList(),
        alerts=[],
        regime_backtest='CHOP',
        regime_live='CHOP',
    )

    report = AuditReport(
        date=date.today() - timedelta(days=1),
        accounts_audited=3,
        strategies_audited=3,
        strategy_audits=[audit1, audit2, audit3],
    )

    # Generate reports
    generator = ReportGenerator("test_output/audit")
    saved = generator.save(report, formats=['md', 'json', 'html', 'csv'])

    print("Generated files:")
    for fmt, path in saved.items():
        print(f"  {fmt}: {path}")

    # Print markdown
    print("\n" + report.to_markdown())