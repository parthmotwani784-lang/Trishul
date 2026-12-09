#!/usr/bin/env python3
"""
Trishul Repo Hygiene Maintenance Script
Run daily/weekly to enforce CLAUDE.md structure conventions.
"""

import subprocess
import sys
from pathlib import Path
from datetime import datetime, timedelta

ROOT = Path(__file__).parent.parent.parent


def run_cmd(cmd, check=True):
    """Run shell command."""
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if check and result.returncode != 0:
        print(f"❌ {cmd}")
        print(result.stderr)
    return result


def clean_python_cache():
    """Remove all __pycache__ directories."""
    count = 0
    for pycache in ROOT.rglob("__pycache__"):
        run_cmd(f'rmdir /s /q "{pycache}"', check=False)
        count += 1
    print(f"  Cleaned {count} __pycache__ dirs")


def clean_pytest_cache():
    """Remove .pytest_cache."""
    cache = ROOT / ".pytest_cache"
    if cache.exists():
        run_cmd(f'rmdir /s /q "{cache}"', check=False)
        print("  Cleaned .pytest_cache")


def clean_mypy_cache():
    """Remove .mypy_cache."""
    cache = ROOT / ".mypy_cache"
    if cache.exists():
        run_cmd(f'rmdir /s /q "{cache}"', check=False)
        print("  Cleaned .mypy_cache")


def clean_logs():
    """Remove *.log files."""
    count = 0
    for log in ROOT.rglob("*.log"):
        if ".git" not in log.parts:
            log.unlink(missing_ok=True)
            count += 1
    print(f"  Cleaned {count} .log files")


def clean_compiled_binaries():
    """Remove .ex5, .dll, .exe from non-.git areas."""
    count = 0
    for pattern in ["*.ex5", "*.dll", "*.exe"]:
        for f in ROOT.rglob(pattern):
            if ".git" not in f.parts and "node_modules" not in f.parts:
                f.unlink(missing_ok=True)
                count += 1
    print(f"  Cleaned {count} compiled binaries")


def clean_test_artifacts():
    """Remove test_output/, test_data/ if they exist."""
    for d in ["test_output", "test_data"]:
        path = ROOT / d
        if path.exists():
            run_cmd(f'rmdir /s /q "{path}"', check=False)
            print(f"  Cleaned {d}/")


def validate_structure():
    """Validate repo structure matches CLAUDE.md conventions."""
    errors = []

    # Required directories
    required_dirs = [
        "bridges/nt8/python",
        "bridges/mt5/data_pipeline",
        "bridges/mt5/mcp_server",
        "ea/meta_ea/src",
        "ea/meta_ea/strategies",
        "dash/quant_dash/core",
        "dash/quant_dash/optimizer",
        "dash/quant_dash/simulator",
        "loops/audit",
        "loops/rules_watcher",
        "loops/research",
        "config",
        "scripts/analysis",
        "scripts/validation",
        "scripts/backtest",
        "scripts/sweep",
        "vault/obsidian/01_Hypotheses",
    ]

    for d in required_dirs:
        if not (ROOT / d).exists():
            errors.append(f"Missing required dir: {d}")

    # Forbidden root files
    forbidden_patterns = ["*.py", "*.cs", "*.mq5", "*.json", "*.log", "*.ex5", "*.html"]
    for pattern in forbidden_patterns:
        for f in ROOT.glob(pattern):
            if f.name not in ["CLAUDE.md", "README.md", "requirements.txt", ".gitignore", ".env", ".env.example", "DEPLOYMENT_SUMMARY.md", "PROGRESS_SUMMARY.md", "PROJECT_STATUS.md", "pyproject.toml"]:
                errors.append(f"Forbidden root file: {f.name}")

    # data/tick should be external
    if (ROOT / "data" / "tick").exists():
        errors.append("data/tick/ should be external (gitignored)")

    # data/backtests should be organized by strategy
    backtests = ROOT / "data" / "backtests"
    if backtests.exists():
        flat_files = list(backtests.glob("*.json"))
        if flat_files:
            errors.append(f"data/backtests/ has {len(flat_files)} flat files - should be per-strategy subdirs")

    if errors:
        print("❌ Structure violations:")
        for e in errors:
            print(f"  - {e}")
        return False
    print("✅ Structure valid")
    return True


def check_strategy_count():
    """Report strategy counts by phase."""
    phases = {
        "validated": ROOT / "ea" / "meta_ea" / "strategies",
        "testing": ROOT / "ea" / "meta_ea" / "strategies" / "testing",
        "archived": ROOT / "ea" / "meta_ea" / "strategies" / "archived",
    }
    for phase, path in phases.items():
        if path.exists():
            count = len(list(path.glob("*.mqh"))) + len(list(path.glob("*.mq5"))) + len(list(path.glob("*.cs")))
            print(f"  {phase}: {count} strategies")


def check_repo_size():
    """Check repo size excluding gitignored."""
    result = run_cmd('du -sh . 2>/dev/null || echo "N/A"', check=False)
    print(f"  Repo size: {result.stdout.strip()}")


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Trishul repo hygiene")
    parser.add_argument("--daily", action="store_true", help="Daily cleanup")
    parser.add_argument("--weekly", action="store_true", help="Weekly validation")
    parser.add_argument("--monthly", action="store_true", help="Monthly audit")
    args = parser.parse_args()

    print(f"\n{'='*60}")
    print(f"TRISHUL REPO HYGIENE - {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print(f"{'='*60}")

    if args.daily or not any([args.weekly, args.monthly]):
        print("\n📅 DAILY CLEANUP")
        clean_python_cache()
        clean_pytest_cache()
        clean_mypy_cache()
        clean_logs()
        clean_compiled_binaries()
        clean_test_artifacts()

    if args.weekly or args.monthly:
        print("\n📊 WEEKLY VALIDATION")
        validate_structure()
        check_strategy_count()

    if args.monthly:
        print("\n📈 MONTHLY AUDIT")
        check_repo_size()
        # Check for large files
        result = run_cmd(f'find "{ROOT}" -type f -size +10M ! -path "*/.git/*" ! -path "*/data/tick/*" 2>/dev/null', check=False)
        if result.stdout.strip():
            print("  Large files (>10MB):")
            for line in result.stdout.strip().split('\n'):
                print(f"    {line}")

    print(f"\n{'='*60}")
    print("DONE")
    print(f"{'='*60}\n")


if __name__ == "__main__":
    main()