#!/usr/bin/env python3
"""
Generate FirmTemplates_Generated.mqh from config/firms.yaml

This script reads the YAML configuration and generates MQL5 code
with all firm templates pre-populated. This avoids YAML parsing in MQL5.

Usage:
    python scripts/generate_firm_templates.py
"""

import ruamel.yaml as yaml
from pathlib import Path

# Paths
CONFIG_DIR = Path(__file__).parent.parent.parent.parent / "config"
FIRMS_YAML = CONFIG_DIR / "firms.yaml"
OUTPUT_FILE = Path(__file__).parent.parent / "src" / "FirmTemplates_Generated.mqh"


def load_firms_yaml():
    """Load firms from YAML file."""
    with open(FIRMS_YAML, "r") as f:
        yaml_loader = yaml.YAML(typ="safe", pure=True)
        return yaml_loader.load(f)


def format_double(val):
    """Format double value for MQL5."""
    if val == int(val):
        return f"{int(val)}"
    return f"{val}"


def format_bool(val):
    """Format boolean for MQL5."""
    return "true" if val else "false"


def generate_phase_rules(phase_data, indent=2, var_name="p"):
    """Generate FirmPhaseRules initialization."""
    if not phase_data:
        return f"{' ' * indent}FirmPhaseRules {var_name} = MakePhaseRules(0, 0, 0, 0, 0, 0);\n"

    target = format_double(phase_data.get("target_pct", 0))
    max_dd = format_double(phase_data.get("max_dd_pct", 0))
    daily_dd = format_double(phase_data.get("daily_dd_pct", 0))
    min_days = phase_data.get("min_days", 0)
    max_days = phase_data.get("max_days", 0)
    split = format_double(phase_data.get("profit_split", 0))

    return f"{' ' * indent}FirmPhaseRules {var_name} = MakePhaseRules({target}, {max_dd}, {daily_dd}, {min_days}, {max_days}, {split});\n"


def generate_funded_rules(funded_data, indent=2):
    """Generate FirmFundedRules initialization."""
    if not funded_data:
        return (
            " " * indent
            + 'FirmFundedRules f = MakeFundedRules(0, false, 0, "", "", 0);\n'
        )

    split = format_double(funded_data.get("profit_split", 0))
    scaling = format_bool(funded_data.get("scaling_plan", False))
    max_alloc = format_double(funded_data.get("max_allocation", 0))
    consistency = funded_data.get("consistency_rule") or ""
    freq = funded_data.get("payout_frequency", "")
    fee = format_double(funded_data.get("activation_fee", 0))
    daily_dd = format_double(funded_data.get("daily_dd_pct", 0))
    max_dd = format_double(funded_data.get("max_dd_pct", 0))

    return f"{' ' * indent}FirmFundedRules f = MakeFundedRules({split}, {scaling}, {max_alloc}, \"{consistency}\", \"{freq}\", {fee}, {daily_dd}, {max_dd});\n"


def generate_restrictions(restrictions_data, indent=2):
    """Generate FirmRestrictions initialization."""
    if not restrictions_data:
        return (
            " " * indent
            + "FirmRestrictions r = MakeRestrictions(true, true, 200, false, true);\n"
        )

    bots = format_bool(restrictions_data.get("allow_bots", True))
    ea = format_bool(restrictions_data.get("allow_ea", True))
    max_pos = restrictions_data.get("max_positions", 200)
    news = format_bool(restrictions_data.get("news_filter", False))
    weekend = format_bool(restrictions_data.get("weekend_hold", True))

    return f"{' ' * indent}FirmRestrictions r = MakeRestrictions({bots}, {ea}, {max_pos}, {news}, {weekend});\n"


def generate_firm_template(firm_key, firm_data):
    """Generate MQL5 code for a single firm template."""
    lines = []
    display_name = firm_data.get("name", firm_key)

    lines.append(f"    //--- {display_name} ({firm_key})")
    lines.append(f"    FirmTemplate {firm_key};")
    lines.append(f'    {firm_key}.firm_name = "{firm_key}";')
    lines.append(f'    {firm_key}.display_name = "{display_name}";')
    lines.append("")

    programs = firm_data.get("programs", [])
    for prog in programs:
        prog_name = prog.get("name", "Unknown")
        fee = format_double(prog.get("fee", 0))
        acc_size = format_double(prog.get("account_size", 0))

        lines.append(f"    // Program: {prog_name}")
        lines.append("    {")

        # Phase 1
        lines.append(generate_phase_rules(prog.get("phase_1", {}), 6, "p1").rstrip())
        # Phase 2
        lines.append(generate_phase_rules(prog.get("phase_2", {}), 6, "p2").rstrip())
        # Funded
        lines.append(generate_funded_rules(prog.get("funded", {}), 6).rstrip())
        # Restrictions
        lines.append(generate_restrictions(prog.get("restrictions", {}), 6).rstrip())

        is_one_step = format_bool(prog.get("phase_2", {}).get("target_pct", 0) == 0)

        lines.append(
            f'    {firm_key}.AddProgram(MakeProgram("{prog_name}", {fee}, {acc_size}, p1, p2, f, r, {is_one_step}));'
        )
        lines.append("    }")
        lines.append("")

    lines.append(f"    AddFirm({firm_key});")
    lines.append("")

    return "\n".join(lines)


def generate_mqh_file():
    """Generate the complete FirmTemplates_Generated.mqh file."""
    firms_data = load_firms_yaml()
    total_firms = len(firms_data)
    total_programs = sum(len(f.get("programs", [])) for f in firms_data.values())

    header = """//+------------------------------------------------------------------+
//|                                              FirmTemplates_Generated.mqh |
//|                         Trishul Meta EA                          |
//|                                                                  |
//|  AUTO-GENERATED FROM config/firms.yaml — DO NOT EDIT MANUALLY    |
//|  Run scripts/generate_firm_templates.py to regenerate            |
//+------------------------------------------------------------------+
#property copyright "Trishul 2025"
#property link      "https://github.com/trishul"
#property version   "1.00"
#property strict

#ifndef FIRM_TEMPLATES_GENERATED_MQH
#define FIRM_TEMPLATES_GENERATED_MQH

#include "FirmTemplates.mqh"

"""

    footer = """
#endif // FIRM_TEMPLATES_GENERATED_MQH
"""

    body_lines = []
    body_lines.append(
        "//--- LoadAllGenerated: Populate registry with all firms from config/firms.yaml"
    )
    body_lines.append("void LoadAllGenerated()")
    body_lines.append("{")
    body_lines.append(
        "    // This function is called from CFirmTemplateRegistry::LoadAll()"
    )
    body_lines.append("")

    for firm_key, firm_data in firms_data.items():
        body_lines.append(generate_firm_template(firm_key, firm_data))

    body_lines.append(
        '    Print("Firm templates loaded from YAML: ", GetFirmCount(), " firms");'
    )
    body_lines.append("}")
    body_lines.append("")
    body_lines.append("//--- GetFirmCount: Return number of firms loaded")
    body_lines.append("int GetFirmCount()")
    body_lines.append("{")
    body_lines.append(f"    return {total_firms};")
    body_lines.append("}")

    content = header + "\n".join(body_lines) + footer
    return content


def main():
    """Main entry point."""
    print(f"Reading firms from: {FIRMS_YAML}")
    print(f"Writing to: {OUTPUT_FILE}")

    if not FIRMS_YAML.exists():
        print(f"ERROR: {FIRMS_YAML} not found!")
        return 1

    content = generate_mqh_file()

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_FILE, "w") as f:
        f.write(content)

    # Count firms
    firms_data = load_firms_yaml()
    total_firms = len(firms_data)
    total_programs = sum(len(f.get("programs", [])) for f in firms_data.values())

    print(
        f"Generated FirmTemplates_Generated.mqh with {total_firms} firms and {total_programs} programs"
    )
    return 0


if __name__ == "__main__":
    exit(main())
