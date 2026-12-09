#!/usr/bin/env python3
"""
Consolidate final_strategies folder - keep only best config per unique strategy+symbol+timeframe
"""

import sys
sys.path.insert(0, r"c:\Users\motwa\Downloads\Trishul")

import json
from pathlib import Path
import shutil
from datetime import datetime

FINAL_DIR = Path(r"c:\Users\motwa\Downloads\Trishul\data\backtests\final_strategies")
BACKUP_DIR = FINAL_DIR / "backup_before_consolidation"


def main():
    print("=" * 70)
    print("CONSOLIDATE FINAL_STRATEGIES - Keep Best Per Strategy")
    print("=" * 70)

    # Create backup
    BACKUP_DIR.mkdir(exist_ok=True)
    for f in FINAL_DIR.glob("*.json"):
        shutil.copy2(f, BACKUP_DIR / f.name)
    print(f"Backed up {len(list(FINAL_DIR.glob('*.json')))} files to {BACKUP_DIR}")

    # Load all strategies
    json_files = list(FINAL_DIR.glob("*.json"))
    strategies = []

    for f in json_files:
        try:
            with open(f, 'r') as fp:
                data = json.load(fp)
            # Skip validation folder files
            if 'validation' in str(f):
                continue
            # Ensure required fields
            if 'strategy_name' not in data or 'symbol' not in data or 'timeframe' not in data:
                continue
            strategies.append((f, data))
        except Exception as e:
            print(f"Error loading {f}: {e}")

    print(f"Loaded {len(strategies)} strategy configs")

    # Deduplicate: keep best (highest extra_gates_passed) per unique strategy+symbol+timeframe
    seen = {}
    for f, s in strategies:
        key = (s['strategy_name'], s['symbol'], s['timeframe'])
        extra = s.get('extra_gates_passed', 0)
        if isinstance(extra, str):
            try:
                extra = int(extra)
            except:
                extra = 0

        # Also consider total_pnl as tiebreaker
        pnl = s.get('metrics', {}).get('total_pnl', 0)

        if key not in seen:
            seen[key] = (f, s, extra, pnl)
        else:
            # Compare: higher extra gates first, then higher PnL
            if extra > seen[key][2] or (extra == seen[key][2] and pnl > seen[key][3]):
                # Delete old file
                old_f = seen[key][0]
                if old_f.exists():
                    old_f.unlink()
                    print(f"  Removed old: {old_f.name}")
                seen[key] = (f, s, extra, pnl)
            else:
                # Delete this file
                if f.exists():
                    f.unlink()
                    print(f"  Removed duplicate: {f.name}")

    print(f"\nAfter consolidation: {len(seen)} unique strategy configs")

    # Print summary
    print("\n" + "=" * 70)
    print("FINAL STRATEGIES SUMMARY")
    print("=" * 70)

    # Sort by extra gates desc
    sorted_items = sorted(seen.items(), key=lambda x: x[1][2], reverse=True)

    for key, (f, s, extra, pnl) in sorted_items:
        strat_name, symbol, tf = key
        mc_dd = s.get('monte_carlo', {}).get('p95_max_drawdown_pct', 'N/A')
        prop = s.get('prop_firm_sim', {}).get('pass_rate', 'N/A')
        pf = s.get('metrics', {}).get('profit_factor', 'N/A')
        trades = s.get('metrics', {}).get('total_trades', 'N/A')

        gates_str = f"{extra}/5" if isinstance(extra, int) else str(extra)
        print(f"  {strat_name}_{symbol}_{tf}: ExtraGates={gates_str}, PF={pf}, Trades={trades}, MC_DD={mc_dd}, Prop={prop}%")

    # Also save a summary CSV
    summary_rows = []
    for key, (f, s, extra, pnl) in sorted_items:
        strat_name, symbol, tf = key
        summary_rows.append({
            'strategy': strat_name,
            'symbol': symbol,
            'timeframe': tf,
            'extra_gates': extra,
            'profit_factor': s.get('metrics', {}).get('profit_factor', 0),
            'total_pnl': s.get('metrics', {}).get('total_pnl', 0),
            'total_trades': s.get('metrics', {}).get('total_trades', 0),
            'max_dd_pct': s.get('metrics', {}).get('max_drawdown_pct', 0),
            'mc_p95_dd': s.get('monte_carlo', {}).get('p95_max_drawdown_pct', 0),
            'prop_pass_rate': s.get('prop_firm_sim', {}).get('pass_rate', 0),
            'robustness_pct': s.get('robustness', {}).get('pass_rate_pct', 0),
            'file': f.name
        })

    import pandas as pd
    df = pd.DataFrame(summary_rows)
    df.to_csv(FINAL_DIR / "consolidated_summary.csv", index=False)
    print(f"\nSummary saved to {FINAL_DIR / 'consolidated_summary.csv'}")


if __name__ == "__main__":
    main()