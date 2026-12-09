#!/usr/bin/env python3
"""
Rename final_strategies files to clean format: {Strategy}_{Symbol}_{Timeframe}.json
"""

import json
from pathlib import Path

FINAL_DIR = Path(r"c:\Users\motwa\Downloads\Trishul\data\backtests\final_strategies")


def main():
    print("=" * 70)
    print("RENAME FINAL_STRATEGIES TO CLEAN FORMAT")
    print("=" * 70)

    json_files = list(FINAL_DIR.glob("*.json"))
    # Skip validation folder and backup
    json_files = [f for f in json_files if 'validation' not in str(f) and 'backup' not in str(f)]

    renamed = 0
    for f in json_files:
        try:
            with open(f, 'r') as fp:
                data = json.load(fp)

            if 'strategy_name' not in data or 'symbol' not in data or 'timeframe' not in data:
                continue

            # Clean strategy name for filename
            strat = data['strategy_name'].replace(' ', '_')
            symbol = data['symbol']
            tf = data['timeframe'].replace('+', '')

            new_name = f"{strat}_{symbol}_{tf}.json"
            new_path = FINAL_DIR / new_name

            if f.name != new_name:
                # If target exists, compare and keep better
                if new_path.exists():
                    with open(new_path, 'r') as fp:
                        existing = json.load(fp)
                    existing_extra = existing.get('extra_gates_passed', 0)
                    new_extra = data.get('extra_gates_passed', 0)
                    if isinstance(existing_extra, str):
                        existing_extra = int(existing_extra)
                    if isinstance(new_extra, str):
                        new_extra = int(new_extra)
                    if new_extra > existing_extra:
                        f.replace(new_path)
                        print(f"  Replaced: {f.name} -> {new_name} (better extra gates)")
                    else:
                        f.unlink()
                        print(f"  Deleted: {f.name} (worse than existing {new_name})")
                else:
                    f.rename(new_path)
                    print(f"  Renamed: {f.name} -> {new_name}")
                renamed += 1

        except Exception as e:
            print(f"Error processing {f}: {e}")

    print(f"\nRenamed/processed {renamed} files")

    # Final list
    json_files = list(FINAL_DIR.glob("*.json"))
    json_files = [f for f in json_files if 'validation' not in str(f) and 'backup' not in str(f)]
    print(f"\nFinal files in folder: {len(json_files)}")
    for f in sorted(json_files):
        print(f"  {f.name}")


if __name__ == "__main__":
    main()