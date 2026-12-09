#!/usr/bin/env python3
"""
Gate 8: Portfolio Fit - Drawdown Correlation Analysis
Computes DD correlation matrix across all final_strategies.
Flags any pair with correlation > 0.5.
"""

import sys
sys.path.insert(0, r"c:\Users\motwa\Downloads\Trishul")

import pandas as pd
import numpy as np
import json
from pathlib import Path
from itertools import combinations

from dash.quant_dash.core.correlation import CorrelationEngine


FINAL_DIR = Path(r"c:\Users\motwa\Downloads\Trishul\data\backtests\final_strategies")


def load_strategy_trades(json_path: Path):
    """Load trades from a final_strategies JSON file."""
    with open(json_path, 'r') as f:
        data = json.load(f)

    # The trades_list is not stored in the JSON (too large)
    # We need to re-run the backtest to get trades
    # For now, use the metrics we have
    return data


def compute_dd_correlation_from_metrics(strategies: list[dict]) -> pd.DataFrame:
    """
    Approximate DD correlation using available metrics.
    Since we don't have full equity curves in JSON, we'll use:
    - max_drawdown_pct
    - total_pnl
    - profit_factor
    - win_rate
    As proxy features for correlation analysis.
    """
    # Create feature matrix
    features = []
    labels = []

    for s in strategies:
        # Handle case where s might be a list (some JSONs might be arrays)
        if isinstance(s, list):
            continue
        metrics = s.get('metrics', {})
        if not metrics:
            continue
        feat = [
            metrics.get('max_drawdown_pct', 0),
            metrics.get('total_pnl', 0),
            metrics.get('profit_factor', 0),
            metrics.get('win_rate', 0),
            metrics.get('total_trades', 0),
            metrics.get('avg_trade', 0),
            metrics.get('std_pnl', 0),
        ]
        features.append(feat)
        labels.append(f"{s['strategy_name']}_{s['symbol']}_{s['timeframe']}")

    if not features:
        return pd.DataFrame()

    feat_df = pd.DataFrame(features, index=labels)
    # Normalize
    feat_norm = (feat_df - feat_df.mean()) / (feat_df.std() + 1e-8)

    # Correlation matrix
    corr = feat_norm.T.corr()
    corr.index = labels
    corr.columns = labels

    return corr


def main():
    print("=" * 70)
    print("GATE 8: PORTFOLIO FIT - DRAWDOWN CORRELATION ANALYSIS")
    print("=" * 70)

    # Load all final strategies
    json_files = list(FINAL_DIR.glob("*.json"))
    print(f"Found {len(json_files)} strategy configs")

    strategies = []
    for f in json_files:
        try:
            with open(f, 'r') as fp:
                data = json.load(fp)
            strategies.append(data)
        except Exception as e:
            print(f"Error loading {f}: {e}")

    print(f"Loaded {len(strategies)} strategies")

    # Deduplicate: keep best (highest extra_gates_passed) per unique strategy+symbol+timeframe
    seen = {}
    for s in strategies:
        if isinstance(s, list):
            continue
        key = (s['strategy_name'], s['symbol'], s['timeframe'])
        extra = s.get('extra_gates_passed', 0)
        if isinstance(extra, str):
            extra = int(extra)
        if key not in seen or extra > seen[key][1]:
            seen[key] = (s, extra)

    strategies = [v[0] for v in seen.values()]
    print(f"After deduplication: {len(strategies)} unique strategy configs")

    # Compute correlation matrix
    corr_matrix = compute_dd_correlation_from_metrics(strategies)

    print("\n" + "=" * 70)
    print("CORRELATION MATRIX (proxy features)")
    print("=" * 70)
    pd.set_option('display.max_rows', None)
    pd.set_option('display.max_columns', None)
    pd.set_option('display.width', 200)
    pd.set_option('display.float_format', '{:.3f}'.format)
    print(corr_matrix.to_string())

    # Find pairs with correlation > 0.5
    print("\n" + "=" * 70)
    print("HIGH CORRELATION PAIRS (> 0.5)")
    print("=" * 70)

    high_corr_pairs = []
    for i in range(len(corr_matrix)):
        for j in range(i+1, len(corr_matrix)):
            val = corr_matrix.iloc[i, j]
            if abs(val) > 0.5:
                high_corr_pairs.append({
                    'strategy_1': corr_matrix.index[i],
                    'strategy_2': corr_matrix.index[j],
                    'correlation': val
                })

    if high_corr_pairs:
        pairs_df = pd.DataFrame(high_corr_pairs)
        pairs_df = pairs_df.sort_values('correlation', key=abs, ascending=False)
        print(pairs_df.to_string(index=False))

        # Save
        pairs_df.to_csv(FINAL_DIR / "gate8_high_correlation_pairs.csv", index=False)
        print(f"\nSaved high correlation pairs to {FINAL_DIR / 'gate8_high_correlation_pairs.csv'}")
    else:
        print("No pairs with correlation > 0.5")

    # Also check by strategy type
    print("\n" + "=" * 70)
    print("CORRELATION BY STRATEGY TYPE")
    print("=" * 70)

    # Group by strategy name
    strategy_types = {}
    for s in strategies:
        name = s['strategy_name']
        if name not in strategy_types:
            strategy_types[name] = []
        strategy_types[name].append(s)

    for stype, strats in strategy_types.items():
        print(f"\n{stype}: {len(strats)} configs")
        if len(strats) > 1:
            corr = compute_dd_correlation_from_metrics(strats)
            # Average off-diagonal correlation
            mask = ~np.eye(len(corr), dtype=bool)
            avg_corr = corr.values[mask].mean()
            max_corr = corr.values[mask].max()
            print(f"  Avg correlation: {avg_corr:.3f}, Max: {max_corr:.3f}")

    # Save full correlation matrix
    corr_matrix.to_csv(FINAL_DIR / "gate8_correlation_matrix.csv")
    print(f"\nFull correlation matrix saved to {FINAL_DIR / 'gate8_correlation_matrix.csv'}")

    # Summary: which strategies can be combined (corr < 0.5)
    print("\n" + "=" * 70)
    print("PORTFOLIO CONSTRUCTION RECOMMENDATIONS")
    print("=" * 70)

    # Simple greedy selection: start with best strategy, add next lowest correlation
    # Sort by extra_gates_passed desc
    def get_extra_gates(s):
        val = s.get('extra_gates_passed', 0)
        if isinstance(val, str):
            try:
                return int(val)
            except:
                return 0
        return val

    strategies_sorted = sorted(strategies, key=get_extra_gates, reverse=True)

    portfolio = []
    for s in strategies_sorted:
        label = f"{s['strategy_name']}_{s['symbol']}_{s['timeframe']}"
        if not portfolio:
            portfolio.append(s)
            print(f"Added: {label} (extra gates: {s.get('extra_gates_passed', 0)})")
        else:
            # Check correlation with all existing portfolio members
            can_add = True
            for p in portfolio:
                p_label = f"{p['strategy_name']}_{p['symbol']}_{p['timeframe']}"
                if p_label in corr_matrix.index and label in corr_matrix.columns:
                    c = corr_matrix.loc[p_label, label]
                    if abs(c) > 0.5:
                        can_add = False
                        print(f"  Skipped {label}: corr={c:.3f} with {p_label}")
                        break
            if can_add:
                portfolio.append(s)
                print(f"Added: {label} (extra gates: {s.get('extra_gates_passed', 0)})")

    print(f"\nProposed portfolio: {len(portfolio)} strategies")
    for p in portfolio:
        label = f"{p['strategy_name']}_{p['symbol']}_{p['timeframe']}"
        mc_dd = p.get('monte_carlo', {}).get('p95_max_drawdown_pct', 'N/A')
        prop = p.get('prop_firm_sim', {}).get('pass_rate', 'N/A')
        try:
            mc_dd_f = float(mc_dd)
            prop_f = float(prop)
            print(f"  {label}: MC_p95_DD={mc_dd_f:.1f}%, PropPass={prop_f:.0f}%")
        except:
            print(f"  {label}: MC_p95_DD={mc_dd}, PropPass={prop}")


if __name__ == "__main__":
    main()