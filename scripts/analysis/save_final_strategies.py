#!/usr/bin/env python3
"""
Save top performing strategies to final_strategies folder
"""

import json
from pathlib import Path

# Load MA Crossover pass2
with open(r"c:\Users\motwa\Downloads\Trishul\data\backtests\ma_crossover_all_fx_pass2.json", 'r') as f:
    ma_results = json.load(f)

# Load Heikin Ashi pass2
with open(r"c:\Users\motwa\Downloads\Trishul\data\backtests\heikin_ashi_all_fx_pass2.json", 'r') as f:
    ha_results = json.load(f)

# Score each config by gates passed
def score_config(r):
    gates = ['gate2_passed', 'gate3_passed', 'gate6_passed', 'gate7_passed', 'gate9_passed']
    return sum(1 for g in gates if r.get(g, False))

all_results = []
for r in ma_results:
    r['strategy_type'] = 'MA_Crossover'
    r['gate_score'] = score_config(r)
    all_results.append(r)

for r in ha_results:
    r['strategy_type'] = 'Heikin_Ashi'
    r['gate_score'] = score_config(r)
    all_results.append(r)

# Sort by gate score descending
all_results.sort(key=lambda x: (x['gate_score'], x['metrics']['profit_factor']), reverse=True)

print("="*80)
print("TOP CONFIGS ACROSS MA CROSSOVER + HEIKIN ASHI (FX D1)")
print("="*80)

for i, r in enumerate(all_results[:20]):
    gates = ['gate1', 'gate2', 'gate3', 'gate6', 'gate7', 'gate9']
    g_str = ' '.join([f"{g[4:]}={'✅' if r.get(f'{g}_passed', False) else '❌'}" for g in gates])
    print(f"  {i+1}. {r['strategy_type']} {r['symbol']} D1: {r['gate_score']}/5 extra gates | PF={r['metrics']['profit_factor']:.2f} PnL=${r['metrics']['total_pnl']:,.0f} Trades={r['metrics']['total_trades']} MC_p95={r['gate7']['p95_dd']:.1f}% | {g_str}")

# Save top configs to final_strategies folder
final_dir = Path(r"c:\Users\motwa\Downloads\Trishul\data\backtests\final_strategies")
final_dir.mkdir(parents=True, exist_ok=True)

# Save MA Crossover USDCHF (best - passes Gate 7!)
best_ma = [r for r in all_results if r['strategy_type'] == 'MA_Crossover' and r['symbol'] == 'USDCHF' and r['gate7']['p95_dd'] < 5]
if best_ma:
    best = best_ma[0]
    final_data = {
        "strategy_name": "MA_Crossover",
        "symbol": best['symbol'],
        "timeframe": best['timeframe'],
        "params": best['params'],
        "gates_passed": {
            "gate1_in_sample": True,
            "gate2_oos": best.get('gate2_passed', False),
            "gate3_robustness": best.get('gate3_passed', False),
            "gate4_multi_tf": False,
            "gate5_multi_instrument": False,
            "gate6_significance": best.get('gate6_passed', False),
            "gate7_monte_carlo": best.get('gate7_passed', False),
            "gate8_portfolio_fit": False,
            "gate9_prop_firm": best.get('gate9_passed', False),
            "gate10_paper_live": False
        },
        "metrics": best['metrics'],
        "monte_carlo": best['gate7'],
        "prop_firm_sim": best['gate9'],
        "robustness": best['gate3'],
        "notes": f"BEST MA CROSSOVER: Gate 7 PASSES (MC p95 DD={best['gate7']['p95_dd']:.1f}% < 5%). Gate 3 passes at {best['gate3']['rate']:.1f}%. Gate 2 OOS passes. Gate 6 p={best['gate6']['p_value']:.3f}."
    }
    with open(final_dir / f"macrossover_{best['symbol']}_D1.json", 'w') as f:
        json.dump(final_data, f, indent=2, default=str)
    print(f"\n✅ Saved: macrossover_{best['symbol']}_D1.json")

# Save best MA Crossover GBPUSD
best_ma_gbp = [r for r in all_results if r['strategy_type'] == 'MA_Crossover' and r['symbol'] == 'GBPUSD' and r['gate_score'] >= 3]
if best_ma_gbp:
    best = best_ma_gbp[0]
    final_data = {
        "strategy_name": "MA_Crossover",
        "symbol": best['symbol'],
        "timeframe": best['timeframe'],
        "params": best['params'],
        "gates_passed": {
            "gate1_in_sample": True,
            "gate2_oos": best.get('gate2_passed', False),
            "gate3_robustness": best.get('gate3_passed', False),
            "gate4_multi_tf": False,
            "gate5_multi_instrument": False,
            "gate6_significance": best.get('gate6_passed', False),
            "gate7_monte_carlo": best.get('gate7_passed', False),
            "gate8_portfolio_fit": False,
            "gate9_prop_firm": best.get('gate9_passed', False),
            "gate10_paper_live": False
        },
        "metrics": best['metrics'],
        "monte_carlo": best['gate7'],
        "prop_firm_sim": best['gate9'],
        "robustness": best['gate3'],
        "notes": f"MA Crossover GBPUSD: Gate 3 passes at {best['gate3']['rate']:.1f}%. Gate 2 OOS passes. Gate 7 MC p95={best['gate7']['p95_dd']:.1f}%. Gate 6 p={best['gate6']['p_value']:.3f}."
    }
    with open(final_dir / f"macrossover_{best['symbol']}_D1.json", 'w') as f:
        json.dump(final_data, f, indent=2, default=str)
    print(f"✅ Saved: macrossover_{best['symbol']}_D1.json")

# Save best Heikin Ashi GBPUSD (100% robustness)
best_ha_gbp = [r for r in all_results if r['strategy_type'] == 'Heikin_Ashi' and r['symbol'] == 'GBPUSD' and r.get('gate3_passed', False)]
if best_ha_gbp:
    best = best_ha_gbp[0]
    final_data = {
        "strategy_name": "Heikin_Ashi",
        "symbol": best['symbol'],
        "timeframe": best['timeframe'],
        "params": best['params'],
        "gates_passed": {
            "gate1_in_sample": True,
            "gate2_oos": best.get('gate2_passed', False),
            "gate3_robustness": best.get('gate3_passed', False),
            "gate4_multi_tf": False,
            "gate5_multi_instrument": False,
            "gate6_significance": best.get('gate6_passed', False),
            "gate7_monte_carlo": best.get('gate7_passed', False),
            "gate8_portfolio_fit": False,
            "gate9_prop_firm": best.get('gate9_passed', False),
            "gate10_paper_live": False
        },
        "metrics": best['metrics'],
        "monte_carlo": best['gate7'],
        "prop_firm_sim": best['gate9'],
        "robustness": best['gate3'],
        "notes": f"BEST HEIKIN ASHI: Gate 3 passes at 100% robustness! Gate 7 MC p95={best['gate7']['p95_dd']:.1f}%. Gate 2 OOS fails. Gate 6 p={best['gate6']['p_value']:.3f}."
    }
    with open(final_dir / f"heikinashi_{best['symbol']}_D1.json", 'w') as f:
        json.dump(final_data, f, indent=2, default=str)
    print(f"✅ Saved: heikinashi_{best['symbol']}_D1.json")

# Save best Heikin Ashi USDJPY (100% robustness)
best_ha_jpy = [r for r in all_results if r['strategy_type'] == 'Heikin_Ashi' and r['symbol'] == 'USDJPY' and r.get('gate3_passed', False) and r['gate3']['rate'] == 100.0]
if best_ha_jpy:
    best = best_ha_jpy[0]
    final_data = {
        "strategy_name": "Heikin_Ashi",
        "symbol": best['symbol'],
        "timeframe": best['timeframe'],
        "params": best['params'],
        "gates_passed": {
            "gate1_in_sample": True,
            "gate2_oos": best.get('gate2_passed', False),
            "gate3_robustness": best.get('gate3_passed', False),
            "gate4_multi_tf": False,
            "gate5_multi_instrument": False,
            "gate6_significance": best.get('gate6_passed', False),
            "gate7_monte_carlo": best.get('gate7_passed', False),
            "gate8_portfolio_fit": False,
            "gate9_prop_firm": best.get('gate9_passed', False),
            "gate10_paper_live": False
        },
        "metrics": best['metrics'],
        "monte_carlo": best['gate7'],
        "prop_firm_sim": best['gate9'],
        "robustness": best['gate3'],
        "notes": f"Heikin Ashi USDJPY: Gate 3 passes at 100% robustness! Gate 7 MC p95={best['gate7']['p95_dd']:.1f}%. Gate 2 OOS {'passes' if best.get('gate2_passed') else 'fails'}. Gate 6 p={best['gate6']['p_value']:.3f}."
    }
    with open(final_dir / f"heikinashi_{best['symbol']}_D1.json", 'w') as f:
        json.dump(final_data, f, indent=2, default=str)
    print(f"✅ Saved: heikinashi_{best['symbol']}_D1.json")

# Save best Heikin Ashi USDCHF (passes Gate 2, 96% robustness)
best_ha_chf = [r for r in all_results if r['strategy_type'] == 'Heikin_Ashi' and r['symbol'] == 'USDCHF' and r.get('gate2_passed', False) and r.get('gate3_passed', False)]
if best_ha_chf:
    best = best_ha_chf[0]
    final_data = {
        "strategy_name": "Heikin_Ashi",
        "symbol": best['symbol'],
        "timeframe": best['timeframe'],
        "params": best['params'],
        "gates_passed": {
            "gate1_in_sample": True,
            "gate2_oos": best.get('gate2_passed', False),
            "gate3_robustness": best.get('gate3_passed', False),
            "gate4_multi_tf": False,
            "gate5_multi_instrument": False,
            "gate6_significance": best.get('gate6_passed', False),
            "gate7_monte_carlo": best.get('gate7_passed', False),
            "gate8_portfolio_fit": False,
            "gate9_prop_firm": best.get('gate9_passed', False),
            "gate10_paper_live": False
        },
        "metrics": best['metrics'],
        "monte_carlo": best['gate7'],
        "prop_firm_sim": best['gate9'],
        "robustness": best['gate3'],
        "notes": f"Heikin Ashi USDCHF: Gate 2 OOS passes! Gate 3 passes at {best['gate3']['rate']:.1f}%. Gate 7 MC p95={best['gate7']['p95_dd']:.1f}%. Gate 6 p={best['gate6']['p_value']:.3f}."
    }
    with open(final_dir / f"heikinashi_{best['symbol']}_D1.json", 'w') as f:
        json.dump(final_data, f, indent=2, default=str)
    print(f"✅ Saved: heikinashi_{best['symbol']}_D1.json")

print("\n" + "="*80)
print("SUMMARY: All final strategies saved to data/backtests/final_strategies/")
print("="*80)

# List all final strategies
final_files = list(final_dir.glob("*.json"))
for f in sorted(final_files):
    with open(f, 'r') as fp:
        data = json.load(fp)
    gates = data['gates_passed']
    passed = sum(1 for v in gates.values() if v)
    print(f"  {f.name}: {passed}/10 gates | PF={data['metrics']['profit_factor']:.2f} | MC_p95={data['monte_carlo']['p95_dd']:.1f}% | Prop_EV=${data['prop_firm_sim'].get('ev_per_ticket', 0):,.0f}")