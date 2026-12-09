import json

with open('data/backtests/batch_results_2022.json') as f:
    data = json.load(f)

# Filter for realistic strategies: finite PF, has losing trades
realistic = []
for r in data:
    if 'error' in r:
        continue
    m = r['metrics']
    pf = m.get('profit_factor', 0)
    trades = m.get('total_trades', 0)
    wr = m.get('win_rate', 0)
    pnl = m.get('total_pnl', 0)
    dd = m.get('max_drawdown_pct', 0)
    losing = m.get('losing_trades', 0)

    # Relaxed realistic criteria
    if (pf != float('inf') and
        pf > 1.0 and pf < 10.0 and
        losing > 0 and
        trades >= 30 and trades <= 500 and
        wr >= 20 and wr <= 80 and
        pnl > 0):
        realistic.append(r)

print('Realistic strategies: ' + str(len(realistic)))

# Sort by profit factor
realistic.sort(key=lambda x: x['metrics'].get('profit_factor', 0), reverse=True)

for r in realistic[:50]:
    m = r['metrics']
    name = r['name']
    pf = m.get('profit_factor', 0)
    trades = m.get('total_trades', 0)
    wr = m.get('win_rate', 0)
    pnl = m.get('total_pnl', 0)
    dd = m.get('max_drawdown_pct', 0)
    losing = m.get('losing_trades', 0)
    winning = m.get('winning_trades', 0)
    print(name + ': PF=' + str(round(pf, 2)) + ', Trades=' + str(trades) + ' (W:' + str(winning) + ' L:' + str(losing) + '), WR=' + str(round(wr, 1)) + '%, PnL=$' + str(round(pnl)) + ', DD=' + str(round(dd, 1)) + '%')

# Also show by symbol/timeframe
print("\n\nBy Symbol/Timeframe:")
from collections import defaultdict
by_st = defaultdict(list)
for r in realistic:
    key = (r['symbol'], r['timeframe'])
    by_st[key].append(r)

for key, strats in sorted(by_st.items()):
    best = max(strats, key=lambda x: x['metrics'].get('profit_factor', 0))
    m = best['metrics']
    print(f"  {key[0]} {key[1]}: {len(strats)} strategies, best={best['name']} PF={m.get('profit_factor', 0):.2f}")