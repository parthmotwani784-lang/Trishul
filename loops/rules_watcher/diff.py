"""
Diff Detection — Compare scraped firm rules vs stored config/firms.yaml.

Detects changes in:
- Fee
- Phase 1/2 rules (target, max DD, daily DD, min days)
- Funded rules (profit split, scaling, max allocation, consistency, payouts)
- Restrictions (bots/EA, news filter, weekend hold, max positions)
"""

from dataclasses import dataclass
from typing import Optional
from enum import Enum
import logging

logger = logging.getLogger(__name__)


class Severity(Enum):
    CRITICAL = "CRITICAL"  # Restrictions that affect ability to trade (bot/EA, news, weekend)
    HIGH = "HIGH"          # Fee, phase targets, DD limits
    MEDIUM = "MEDIUM"      # Funded rules (profit split, scaling, consistency)
    LOW = "LOW"            # Minor changes (payout frequency, activation fee)


@dataclass
class RuleChange:
    """Single rule change detected."""
    firm: str
    program: str
    field: str              # e.g., "phase_1.target_pct", "restrictions.allow_ea"
    old_value: any
    new_value: any
    severity: Severity
    description: str = ""

    def __str__(self):
        return f"[{self.severity.value}] {self.firm} {self.program}: {self.field} {self.old_value} → {self.new_value}"


def detect_changes(
    firm_name: str,
    old_config: dict,
    new_config: dict
) -> list[RuleChange]:
    """
    Compare old and new firm configurations.

    Args:
        firm_name: Firm name
        old_config: Current config from firms.yaml
        new_config: Scraped config (from ScrapedFirm.to_dict())

    Returns:
        List of RuleChange objects
    """
    changes = []

    # Compare programs
    old_programs = {p['name']: p for p in old_config.get('programs', [])}
    new_programs = {p['name']: p for p in new_config.get('programs', [])}

    all_program_names = set(old_programs.keys()) | set(new_programs.keys())

    for prog_name in all_program_names:
        old_prog = old_programs.get(prog_name)
        new_prog = new_programs.get(prog_name)

        if old_prog is None:
            # New program added
            changes.append(RuleChange(
                firm=firm_name,
                program=prog_name,
                field="program",
                old_value=None,
                new_value=new_prog,
                severity=Severity.HIGH,
                description=f"New program added: {prog_name}"
            ))
            continue

        if new_prog is None:
            # Program removed
            changes.append(RuleChange(
                firm=firm_name,
                program=prog_name,
                field="program",
                old_value=old_prog,
                new_value=None,
                severity=Severity.HIGH,
                description=f"Program removed: {prog_name}"
            ))
            continue

        # Compare program fields
        prog_changes = _compare_program(firm_name, prog_name, old_prog, new_prog)
        changes.extend(prog_changes)

    return changes


def _compare_program(firm: str, program: str, old: dict, new: dict) -> list[RuleChange]:
    """Compare two program configurations."""
    changes = []

    # Fee
    if old.get('fee') != new.get('fee'):
        changes.append(RuleChange(
            firm=firm,
            program=program,
            field="fee",
            old_value=old.get('fee'),
            new_value=new.get('fee'),
            severity=Severity.HIGH,
            description=f"Fee changed: ${old.get('fee')} → ${new.get('fee')}"
        ))

    # Account size
    if old.get('account_size') != new.get('account_size'):
        changes.append(RuleChange(
            firm=firm,
            program=program,
            field="account_size",
            old_value=old.get('account_size'),
            new_value=new.get('account_size'),
            severity=Severity.MEDIUM,
            description=f"Account size changed: ${old.get('account_size'):,.0f} → ${new.get('account_size'):,.0f}"
        ))

    # Phase 1
    phase1_changes = _compare_phase(firm, program, "phase_1", old.get('phase_1', {}), new.get('phase_1', {}))
    changes.extend(phase1_changes)

    # Phase 2
    phase2_changes = _compare_phase(firm, program, "phase_2", old.get('phase_2', {}), new.get('phase_2', {}))
    changes.extend(phase2_changes)

    # Funded
    funded_changes = _compare_funded(firm, program, old.get('funded', {}), new.get('funded', {}))
    changes.extend(funded_changes)

    # Restrictions
    restriction_changes = _compare_restrictions(firm, program, old.get('restrictions', {}), new.get('restrictions', {}))
    changes.extend(restriction_changes)

    return changes


def _compare_phase(firm: str, program: str, phase_name: str, old: dict, new: dict) -> list[RuleChange]:
    """Compare phase rules."""
    changes = []

    fields = [
        ('target_pct', 'Target %', Severity.HIGH),
        ('max_dd_pct', 'Max DD %', Severity.HIGH),
        ('daily_dd_pct', 'Daily DD %', Severity.HIGH),
        ('min_days', 'Min Days', Severity.HIGH),
        ('max_days', 'Max Days', Severity.MEDIUM),
    ]

    for field_key, field_label, severity in fields:
        old_val = old.get(field_key)
        new_val = new.get(field_key)

        if old_val != new_val:
            changes.append(RuleChange(
                firm=firm,
                program=program,
                field=f"{phase_name}.{field_key}",
                old_value=old_val,
                new_value=new_val,
                severity=severity,
                description=f"{phase_name} {field_label}: {old_val} → {new_val}"
            ))

    return changes


def _compare_funded(firm: str, program: str, old: dict, new: dict) -> list[RuleChange]:
    """Compare funded account rules."""
    changes = []

    fields = [
        ('profit_split', 'Profit Split %', Severity.MEDIUM),
        ('max_dd_pct', 'Max DD %', Severity.HIGH),
        ('daily_dd_pct', 'Daily DD %', Severity.HIGH),
        ('consistency_rule', 'Consistency Rule', Severity.MEDIUM),
        ('scaling_plan', 'Scaling Plan', Severity.MEDIUM),
        ('max_allocation', 'Max Allocation', Severity.MEDIUM),
        ('payout_frequency', 'Payout Frequency', Severity.LOW),
        ('activation_fee', 'Activation Fee', Severity.LOW),
    ]

    for field_key, field_label, severity in fields:
        old_val = old.get(field_key)
        new_val = new.get(field_key)

        if old_val != new_val:
            changes.append(RuleChange(
                firm=firm,
                program=program,
                field=f"funded.{field_key}",
                old_value=old_val,
                new_value=new_val,
                severity=severity,
                description=f"Funded {field_label}: {old_val} → {new_val}"
            ))

    return changes


def _compare_restrictions(firm: str, program: str, old: dict, new: dict) -> list[RuleChange]:
    """Compare trading restrictions."""
    changes = []

    # Critical: bot/EA allowance changes
    for field_key, field_label in [
        ('allow_bots', 'Allow Bots'),
        ('allow_ea', 'Allow EAs'),
    ]:
        old_val = old.get(field_key)
        new_val = new.get(field_key)

        if old_val != new_val:
            changes.append(RuleChange(
                firm=firm,
                program=program,
                field=f"restrictions.{field_key}",
                old_value=old_val,
                new_value=new_val,
                severity=Severity.CRITICAL,
                description=f"CRITICAL: {field_label} changed: {old_val} → {new_val}"
            ))

    # High: news filter, weekend hold
    for field_key, field_label in [
        ('news_filter', 'News Filter'),
        ('weekend_hold', 'Weekend Hold'),
    ]:
        old_val = old.get(field_key)
        new_val = new.get(field_key)

        if old_val != new_val:
            changes.append(RuleChange(
                firm=firm,
                program=program,
                field=f"restrictions.{field_key}",
                old_value=old_val,
                new_value=new_val,
                severity=Severity.HIGH,
                description=f"{field_label} changed: {old_val} → {new_val}"
            ))

    # Medium: max positions
    old_val = old.get('max_positions')
    new_val = new.get('max_positions')

    if old_val != new_val:
        changes.append(RuleChange(
            firm=firm,
            program=program,
            field="restrictions.max_positions",
            old_value=old_val,
            new_value=new_val,
            severity=Severity.MEDIUM,
            description=f"Max Positions: {old_val} → {new_val}"
        ))

    return changes


def format_changes_report(changes: list[RuleChange]) -> str:
    """Format changes as human-readable report."""
    if not changes:
        return "No changes detected."

    lines = [
        "=" * 70,
        "FIRM RULE CHANGES DETECTED",
        "=" * 70,
        f"Total changes: {len(changes)}",
        f"  🔴 Critical: {sum(1 for c in changes if c.severity == Severity.CRITICAL)}",
        f"  🟠 High:     {sum(1 for c in changes if c.severity == Severity.HIGH)}",
        f"  🟡 Medium:   {sum(1 for c in changes if c.severity == Severity.MEDIUM)}",
        f"  🟢 Low:      {sum(1 for c in changes if c.severity == Severity.LOW)}",
        "",
    ]

    # Group by firm/program
    by_firm = {}
    for c in changes:
        key = f"{c.firm} - {c.program}"
        if key not in by_firm:
            by_firm[key] = []
        by_firm[key].append(c)

    for firm_prog, firm_changes in sorted(by_firm.items()):
        lines.append(f"\n📋 {firm_prog}")
        for c in firm_changes:
            icon = {'CRITICAL': '🔴', 'HIGH': '🟠', 'MEDIUM': '🟡', 'LOW': '🟢'}[c.severity.value]
            lines.append(f"  {icon} {c.field}: {c.old_value} → {c.new_value}")
            if c.description:
                lines.append(f"      {c.description}")

    lines.append("\n" + "=" * 70)
    return "\n".join(lines)


def changes_to_dict(changes: list[RuleChange]) -> list[dict]:
    """Convert changes to list of dicts for JSON serialization."""
    return [
        {
            'firm': c.firm,
            'program': c.program,
            'field': c.field,
            'old_value': c.old_value,
            'new_value': c.new_value,
            'severity': c.severity.value,
            'description': c.description,
        }
        for c in changes
    ]


if __name__ == "__main__":
    # Test with sample configs
    old_config = {
        'name': 'FTMO',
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

    # Simulate changes
    new_config = {
        'name': 'FTMO',
        'programs': [{
            'name': '100K 2-Step',
            'fee': 590,  # Fee increased
            'account_size': 100000,
            'phase_1': {'target_pct': 10, 'max_dd_pct': 10, 'daily_dd_pct': 5, 'min_days': 4},
            'phase_2': {'target_pct': 5, 'max_dd_pct': 10, 'daily_dd_pct': 5, 'min_days': 4},
            'funded': {'profit_split': 80, 'max_dd_pct': 10, 'daily_dd_pct': 5,
                       'consistency_rule': 'max_daily_pct_of_total_profit: 30',
                       'scaling_plan': True, 'max_allocation': 500000,
                       'payout_frequency': 'biweekly', 'activation_fee': 0},
            'restrictions': {'allow_bots': True, 'allow_ea': False,  # EA no longer allowed!
                           'max_positions': 200, 'news_filter': False, 'weekend_hold': True},
        }]
    }

    changes = detect_changes("FTMO", old_config, new_config)
    print(format_changes_report(changes))