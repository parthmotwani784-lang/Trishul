import json
with open('data/backtests/batch_results_2022.json') as f:
    data = json.load(f)

profitable = [r for r in data if 'error' not in r and r['metrics'].get('profit_factor', 0) > 1.0]
print('Profitable strategies: ' + str(len(profitable)))

# Sort by profit factor
profitable.sort(key=lambda x: x['metrics'].get('profit_factor', 0), reverse=True)

for r in profitable[:30]:
    m = r['metrics']
    name = r['name']
    pf = m.get('profit_factor', 0)
    trades = m.get('total_trades', 0)
    wr = m.get('win_rate', 0)
    pnl = m.get('total_pnl', 0)
    dd = m.get('max_drawdown_pct', 0)
    print(name + ': PF=' + str(round(pf, 2)) + ', Trades=' + str(trades) + ', WR=' + str(round(wr, 1)) + '%, PnL=$' + str(round(pnl)) + ', DD=' + str(round(dd, 1)) + '%')