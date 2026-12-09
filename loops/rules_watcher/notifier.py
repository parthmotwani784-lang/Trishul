"""
Notifier — Send alerts for rule changes and resimulation results.

Supports:
- Console output
- File logging
- Discord webhook
- Email (SMTP)
- Custom webhook
"""

from dataclasses import dataclass
from typing import Optional
from datetime import datetime
from pathlib import Path
import json
import logging
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import requests

from loops.rules_watcher.diff import RuleChange, Severity
from loops.rules_watcher.resimulate import ResimulationResult

logger = logging.getLogger(__name__)


@dataclass
class NotifierConfig:
    """Configuration for notifier."""
    # Console
    console_enabled: bool = True

    # File
    file_enabled: bool = True
    file_path: str = "logs/rules_watcher/alerts.log"

    # Discord
    discord_enabled: bool = False
    discord_webhook_url: str = ""

    # Telegram
    telegram_enabled: bool = False
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""

    # Email
    email_enabled: bool = False
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    email_from: str = ""
    email_to: list[str] = None

    # Custom webhook
    webhook_enabled: bool = False
    webhook_url: str = ""
    webhook_headers: dict = None


@dataclass
class Alert:
    """Alert to be sent."""
    timestamp: datetime
    title: str
    message: str
    severity: Severity
    firm: str = ""
    program: str = ""
    changes: list[RuleChange] = None
    resimulation: list[ResimulationResult] = None


class Notifier:
    """
    Multi-channel alert notifier.

    Usage:
        config = NotifierConfig(
            console_enabled=True,
            discord_enabled=True,
            discord_webhook_url="https://discord.com/api/webhooks/..."
        )
        notifier = Notifier(config)

        alerts_sent = notifier.send_alerts(changes, resimulation_results)
    """

    def __init__(self, config: NotifierConfig = None):
        self.config = config or NotifierConfig()
        self._setup_file_logging()

    def _setup_file_logging(self):
        """Setup file logging for alerts."""
        if not self.config.file_enabled:
            return

        Path(self.config.file_path).parent.mkdir(parents=True, exist_ok=True)

        # Create dedicated logger for alerts
        self.alert_logger = logging.getLogger('rules_watcher.alerts')
        self.alert_logger.setLevel(logging.INFO)

        # Avoid duplicate handlers
        if not self.alert_logger.handlers:
            handler = logging.FileHandler(self.config.file_path)
            handler.setFormatter(logging.Formatter(
                '%(asctime)s | %(levelname)s | %(message)s',
                datefmt='%Y-%m-%d %H:%M:%S'
            ))
            self.alert_logger.addHandler(handler)
            self.alert_logger.propagate = False

    def send_alerts(
        self,
        changes: list[RuleChange],
        resimulation_results: list[ResimulationResult] = None
    ) -> int:
        """
        Send alerts for all changes and significant resimulations.

        Returns:
            Number of alerts sent
        """
        if not changes and not resimulation_results:
            return 0

        alerts_sent = 0

        # Group changes by firm/program for consolidated alerts
        change_groups = {}
        for change in changes:
            key = (change.firm, change.program)
            if key not in change_groups:
                change_groups[key] = []
            change_groups[key].append(change)

        # Send alert for each firm/program with changes
        for (firm, program), firm_changes in change_groups.items():
            max_severity = max(firm_changes, key=lambda c: self._severity_rank(c.severity)).severity

            alert = Alert(
                timestamp=datetime.now(),
                title=f"Rule Change: {firm} {program}",
                message=self._format_changes_message(firm_changes),
                severity=max_severity,
                firm=firm,
                program=program,
                changes=firm_changes,
            )

            self._send_alert(alert)
            alerts_sent += 1

        # Send resimulation alerts for significant drops
        if resimulation_results:
            significant = [r for r in resimulation_results if r.significant_drop]
            if significant:
                alert = Alert(
                    timestamp=datetime.now(),
                    title="Significant EV Drop Detected",
                    message=self._format_resimulation_message(significant),
                    severity=Severity.HIGH,
                    resimulation=significant,
                )
                self._send_alert(alert)
                alerts_sent += 1

        return alerts_sent

    def _send_alert(self, alert: Alert):
        """Send single alert to all enabled channels."""
        # Console
        if self.config.console_enabled:
            self._send_console(alert)

        # File
        if self.config.file_enabled:
            self._send_file(alert)

        # Discord
        if self.config.discord_enabled and self.config.discord_webhook_url:
            self._send_discord(alert)

        # Telegram
        if self.config.telegram_enabled and self.config.telegram_bot_token and self.config.telegram_chat_id:
            self._send_telegram(alert)

        # Email
        if self.config.email_enabled:
            self._send_email(alert)

        # Custom webhook
        if self.config.webhook_enabled and self.config.webhook_url:
            self._send_webhook(alert)

    def _send_console(self, alert: Alert):
        """Print alert to console."""
        severity_icon = {
            Severity.CRITICAL: "🔴",
            Severity.HIGH: "🟠",
            Severity.MEDIUM: "🟡",
            Severity.LOW: "🟢",
        }.get(alert.severity, "⚪")

        print(f"\n{severity_icon} [{alert.severity.value}] {alert.title}")
        print(f"   {alert.message}")
        print(f"   Time: {alert.timestamp.strftime('%Y-%m-%d %H:%M:%S')}")

    def _send_file(self, alert: Alert):
        """Log alert to file."""
        log_data = {
            'timestamp': alert.timestamp.isoformat(),
            'title': alert.title,
            'message': alert.message,
            'severity': alert.severity.value,
            'firm': alert.firm,
            'program': alert.program,
            'changes': [
                {
                    'field': c.field,
                    'old': c.old_value,
                    'new': c.new_value,
                    'severity': c.severity.value,
                }
                for c in (alert.changes or [])
            ],
            'resimulation': [
                {
                    'strategy': r.strategy,
                    'ev_delta': r.ev_delta,
                    'pass_rate_delta': r.pass_rate_delta,
                }
                for r in (alert.resimulation or [])
            ],
        }

        self.alert_logger.info(json.dumps(log_data))

    def _send_discord(self, alert: Alert):
        """Send alert to Discord webhook."""
        severity_color = {
            Severity.CRITICAL: 0xDC3545,  # Red
            Severity.HIGH: 0xFD7E14,      # Orange
            Severity.MEDIUM: 0xFFC107,    # Yellow
            Severity.LOW: 0x17A2B8,       # Blue
        }.get(alert.severity, 0x6C757D)

        embed = {
            "title": alert.title,
            "description": alert.message,
            "color": severity_color,
            "timestamp": alert.timestamp.isoformat(),
            "fields": [
                {"name": "Firm", "value": alert.firm, "inline": True},
                {"name": "Program", "value": alert.program, "inline": True},
                {"name": "Severity", "value": alert.severity.value, "inline": True},
            ],
        }

        if alert.changes:
            changes_text = "\n".join(
                f"• {c.field}: {c.old_value} → {c.new_value} ({c.severity.value})"
                for c in alert.changes[:10]  # Limit to 10
            )
            embed["fields"].append({
                "name": "Changes",
                "value": changes_text[:1024],  # Discord limit
                "inline": False,
            })

        payload = {"embeds": [embed]}

        try:
            resp = requests.post(
                self.config.discord_webhook_url,
                json=payload,
                timeout=10
            )
            resp.raise_for_status()
        except Exception as e:
            logger.error(f"Discord notification failed: {e}")

    def _send_telegram(self, alert: Alert):
        """Send alert to Telegram bot."""
        severity_icon = {
            Severity.CRITICAL: "🔴",
            Severity.HIGH: "🟠",
            Severity.MEDIUM: "🟡",
            Severity.LOW: "🟢",
        }.get(alert.severity, "⚪")

        # Format message for Telegram (Markdown)
        lines = [
            f"{severity_icon} *{alert.title}*",
            f"_{alert.message}_",
            f"🏢 *Firm:* {alert.firm}",
            f"📋 *Program:* {alert.program}",
            f"⚠️ *Severity:* {alert.severity.value}",
            f"🕐 *Time:* {alert.timestamp.strftime('%Y-%m-%d %H:%M:%S')}",
        ]

        if alert.changes:
            lines.append("\n*Changes:*")
            for c in alert.changes[:10]:
                lines.append(f"  • {c.field}: `{c.old_value}` → `{c.new_value}` [{c.severity.value}]")

        if alert.resimulation:
            lines.append("\n*Significant EV Drops:*")
            for r in alert.resimulation[:5]:
                lines.append(
                    f"  • {r.strategy} on {r.firm} {r.program}: "
                    f"EV ${r.old_ev_per_ticket:.0f}→${r.new_ev_per_ticket:.0f} ({r.ev_delta:+.0f}), "
                    f"Pass {r.old_pass_rate:.1%}→{r.new_pass_rate:.1%}"
                )

        message = "\n".join(lines)

        url = f"https://api.telegram.org/bot{self.config.telegram_bot_token}/sendMessage"
        payload = {
            'chat_id': self.config.telegram_chat_id,
            'text': message,
            'parse_mode': 'Markdown',
        }

        try:
            resp = requests.post(url, json=payload, timeout=10)
            resp.raise_for_status()
        except Exception as e:
            logger.error(f"Telegram notification failed: {e}")

    def _send_email(self, alert: Alert):
        """Send alert via email."""
        if not self.config.email_to:
            return

        msg = MIMEMultipart()
        msg['From'] = self.config.email_from
        msg['To'] = ", ".join(self.config.email_to)
        msg['Subject'] = f"[{alert.severity.value}] Trishul Rules Watcher: {alert.title}"

        body = f"""
Trishul Rules Watcher Alert
===========================

{alert.title}
Time: {alert.timestamp.strftime('%Y-%m-%d %H:%M:%S')}
Severity: {alert.severity.value}
Firm: {alert.firm}
Program: {alert.program}

{alert.message}
"""
        msg.attach(MIMEText(body, 'plain'))

        try:
            with smtplib.SMTP(self.config.smtp_host, self.config.smtp_port) as server:
                server.starttls()
                server.login(self.config.smtp_user, self.config.smtp_password)
                server.send_message(msg)
        except Exception as e:
            logger.error(f"Email notification failed: {e}")

    def _send_webhook(self, alert: Alert):
        """Send alert to custom webhook."""
        payload = {
            'timestamp': alert.timestamp.isoformat(),
            'title': alert.title,
            'message': alert.message,
            'severity': alert.severity.value,
            'firm': alert.firm,
            'program': alert.program,
        }

        headers = self.config.webhook_headers or {'Content-Type': 'application/json'}

        try:
            resp = requests.post(
                self.config.webhook_url,
                json=payload,
                headers=headers,
                timeout=10
            )
            resp.raise_for_status()
        except Exception as e:
            logger.error(f"Webhook notification failed: {e}")

    def _format_changes_message(self, changes: list[RuleChange]) -> str:
        """Format changes for alert message."""
        lines = [f"Detected {len(changes)} rule change(s):"]
        for c in changes:
            lines.append(f"  • {c.field}: {c.old_value} → {c.new_value} [{c.severity.value}]")
        return "\n".join(lines)

    def _format_resimulation_message(self, results: list[ResimulationResult]) -> str:
        """Format resimulation results for alert message."""
        lines = [f"Significant EV drop detected for {len(results)} strategy/firm combinations:"]
        for r in results:
            lines.append(
                f"  • {r.strategy} on {r.firm} {r.program}: "
                f"EV ${r.old_ev_per_ticket:.0f} → ${r.new_ev_per_ticket:.0f} ({r.ev_delta:+.0f}, {r.ev_delta_pct:+.1f}%), "
                f"Pass {r.old_pass_rate:.1%} → {r.new_pass_rate:.1%} ({r.pass_rate_delta:+.1%})"
            )
        return "\n".join(lines)

    def _severity_rank(self, severity: Severity) -> int:
        """Rank severity for sorting."""
        return {
            Severity.CRITICAL: 4,
            Severity.HIGH: 3,
            Severity.MEDIUM: 2,
            Severity.LOW: 1,
        }.get(severity, 0)


def create_notifier_from_env() -> Notifier:
    """Create notifier from environment variables."""
    import os

    config = NotifierConfig(
        console_enabled=os.getenv('RW_CONSOLE', 'true').lower() == 'true',
        file_enabled=os.getenv('RW_FILE', 'true').lower() == 'true',
        file_path=os.getenv('RW_FILE_PATH', 'logs/rules_watcher/alerts.log'),

        discord_enabled=bool(os.getenv('RW_DISCORD_WEBHOOK')),
        discord_webhook_url=os.getenv('RW_DISCORD_WEBHOOK', ''),

        telegram_enabled=bool(os.getenv('RW_TELEGRAM_TOKEN')),
        telegram_bot_token=os.getenv('RW_TELEGRAM_TOKEN', ''),
        telegram_chat_id=os.getenv('RW_TELEGRAM_CHAT_ID', ''),

        email_enabled=bool(os.getenv('RW_EMAIL_TO')),
        smtp_host=os.getenv('RW_SMTP_HOST', 'smtp.gmail.com'),
        smtp_port=int(os.getenv('RW_SMTP_PORT', '587')),
        smtp_user=os.getenv('RW_SMTP_USER', ''),
        smtp_password=os.getenv('RW_SMTP_PASSWORD', ''),
        email_from=os.getenv('RW_EMAIL_FROM', ''),
        email_to=os.getenv('RW_EMAIL_TO', '').split(',') if os.getenv('RW_EMAIL_TO') else [],

        webhook_enabled=bool(os.getenv('RW_WEBHOOK_URL')),
        webhook_url=os.getenv('RW_WEBHOOK_URL', ''),
    )

    return Notifier(config)


if __name__ == "__main__":
    # Test notifier
    from loops.rules_watcher.diff import RuleChange, Severity

    config = NotifierConfig(
        console_enabled=True,
        file_enabled=True,
        file_path="test_alerts.log",
    )

    notifier = Notifier(config)

    changes = [
        RuleChange("FTMO", "100K 2-Step", "fee", 540, 590, Severity.HIGH, "Fee increased"),
        RuleChange("FTMO", "100K 2-Step", "restrictions.allow_ea", True, False, Severity.CRITICAL, "EA no longer allowed"),
    ]

    alerts_sent = notifier.send_alerts(changes)
    print(f"\nAlerts sent: {alerts_sent}")