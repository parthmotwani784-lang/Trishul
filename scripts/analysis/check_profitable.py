#!/usr/bin/env python3
import json

with open('data/backtests/batch_results_2022.json') as f:
    data = json.load(f)

profitable = [r for r in data if 'error' not in r and r.get('metrics', {}).get('profit_factor', 0) > 1.0]
profitable.sort(key=lambda x: x['metrics'].get('profit_factor', 0), reverse=True)

print(f'Total: {len(data)}, Profitable (PF>1): {len(profitable)}')
print()
for i, r in enumerate(profitable[:15]):
    m = r['metrics']
    print(f'{i+1}. {r["name"]}: PF={m.get("profit_factor",0):.3f}, Trades={m.get("total_trades",0)}, WR={m.get("win_rate",0):.1f}%, PnL=${m.get("total_pnl",0):,.0f}, DD={m.get("max_drawdown_pct",0):.1f}%')