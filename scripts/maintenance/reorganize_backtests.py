#!/usr/bin/env python3
"""
Reorganize flat backtest files into per-strategy subdirectories.
Usage: python reorganize_backtests.py [--dry-run]
"""

import json
import re
import shutil
import sys
from pathlib import Path
from datetime import datetime

ROOT = Path(__file__).parent.parent.parent
BACKTEST_DIR = ROOT / "data" / "backtests"


def extract_strategy_name(filename: str) -> str:
    """Extract strategy name from filename."""
    # Pattern: StrategyName_Timeframe_YYYYMMDD_HHMMSS.json
    # e.g., Breakout_15m_20261114_144456.json
    # e.g., ATRSqueeze_USDCHF_H4_20261115_120000.json

    # Remove extension
    stem = filename.replace(".json", "")

    # Try to match known patterns
    patterns = [
        r"^(.+?)_(?:D1|H4|H1|M30|M15|M5|M1)_\d{8}_\d{6}$",  # Strategy_TF_DATE_TIME
        r"^(.+?)_\d{8}_\d{6}$",  # Strategy_DATE_TIME
        r"^(.+?)_\d{8}$",  # Strategy_DATE
    ]

    for pattern in patterns:
        match = re.match(pattern, stem)
        if match:
            return match.group(1)

    # Fallback: everything before last _DATE_TIME
    parts = stem.split("_")
    if len(parts) >= 3 and re.match(r"\d{8}", parts[-2]) and re.match(r"\d{6}", parts[-1]):
        return "_".join(parts[:-2])
    elif len(parts) >= 2 and re.match(r"\d{8}", parts[-1]):
        return "_".join(parts[:-1])

    return "Unknown"


def load_backtest_metadata(filepath: Path) -> dict:
    """Load backtest JSON to extract strategy info."""
    try:
        with open(filepath) as f:
            data = json.load(f)
        # Try common keys
        for key in ["strategy", "strategy_name", "name", "config", "params"]:
            if key in data:
                val = data[key]
                if isinstance(val, str):
                    return val
                elif isinstance(val, dict) and "strategy" in val:
                    return val["strategy"]
    except:
        pass
    return None


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="Show what would be done")
    args = parser.parse_args()

    if not BACKTEST_DIR.exists():
        print(f"Backtest dir not found: {BACKTEST_DIR}")
        return 1

    files = list(BACKTEST_DIR.glob("*.json"))
    print(f"Found {len(files)} backtest files to organize")

    moves = []
    for f in files:
        # Try metadata first
        strategy = load_backtest_metadata(f)
        if not strategy:
            strategy = extract_strategy_name(f.name)

        # Sanitize directory name
        strategy = re.sub(r'[<>:"|?*]', '_', strategy)
        strategy = strategy.strip()

        target_dir = BACKTEST_DIR / strategy
        target_file = target_dir / f.name

        if target_file.exists():
            # Add timestamp to avoid collision
            ts = datetime.now().strftime("%H%M%S")
            target_file = target_dir / f"{f.stem}_{ts}.json"

        moves.append((f, target_file))

    # Show plan
    by_strategy = {}
    for src, dst in moves:
        strat = dst.parent.name
        by_strategy.setdefault(strat, []).append(dst.name)

    print(f"\nWill organize into {len(by_strategy)} strategy directories:")
    for strat, files in sorted(by_strategy.items()):
        print(f"  {strat}/ ({len(files)} files)")
        if args.dry_run:
            for fname in files[:3]:
                print(f"    {fname}")
            if len(files) > 3:
                print(f"    ... and {len(files) - 3} more")

    if args.dry_run:
        print("\nDry run complete. Run without --dry-run to execute.")
        return 0

    # Execute moves
    for src, dst in moves:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))
        print(f"  Moved: {src.name} -> {dst.parent.name}/{dst.name}")

    print(f"\n✅ Reorganized {len(moves)} files into {len(by_strategy)} directories")
    return 0


if __name__ == "__main__":
    sys.exit(main())