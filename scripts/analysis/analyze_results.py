import json

with open(r'c:\Users\motwa\Downloads\Trishul\data\backtests\batch_results_2022.json') as f:
    data = json.load(f)

successful = [r for r in data if 'error' not in r and r.get('metrics', {}).get('total_trades', 0) > 0]
profitable = [r for r in successful if r['metrics'].get('profit_factor', 0) > 1.0]

print('Total:', len(data))
print('Successful:', len(successful))
print('Profitable (PF > 1.0):', len(profitable))
print()

if profitable:
    sorted_prof = sorted(profitable, key=lambda x: x['metrics'].get('profit_factor', 0), reverse=True)
    for i, r in enumerate(sorted_prof[:20]):
        m = r['metrics']
        name = r['name']
        pf = m.get('profit_factor', 0)
        trades = m.get('total_trades', 0)
        wr = m.get('win_rate', 0)
        pnl = m.get('total_pnl', 0)
        dd = m.get('max_drawdown_pct', 0)
        print(f'{i+1:2d}. {name}: PF={pf:.2f}, Trades={trades}, WR={wr:.1f}%, PnL=${pnl:,.0f}, DD={dd:.1f}%')

# Also show near-profitable
near = [r for r in successful if 0.9 <= r['metrics'].get('profit_factor', 0) <= 1.0]
print(f'\nNear profitable (0.9 <= PF <= 1.0): {len(near)}')
for r in sorted(near, key=lambda x: x['metrics'].get('profit_factor', 0), reverse=True)[:10]:
    m = r['metrics']
    print(f'  {r["name"]}: PF={m.get("profit_factor",0):.2f}, Trades={m.get("total_trades",0)}, WR={m.get("win_rate",0):.1f}%, DD={m.get("max_drawdown_pct",0):.1f}%')

# Show by strategy type
print('\n--- By Strategy Type ---')
from collections import defaultdict
type_stats = defaultdict(list)
for r in successful:
    st = r['strategy_type']
    type_stats[st].append(r['metrics'].get('profit_factor', 0))

for st, pfs in type_stats.items():
    if pfs:
        avg_pf = sum(pfs) / len(pfs)
        max_pf = max(pfs)
        print(f'  {st}: avg PF={avg_pf:.2f}, max PF={max_pf:.2f}, count={len(pfs)}')