import json

with open(r'c:\Users\motwa\Downloads\Trishul\data\backtests\10_gate_validation_results.json') as f:
    data = json.load(f)

for r in data:
    if r['name'] == 'MACrossover_EURUSD_H1_Best':
        gate3 = r['results']['gate_3_param_robustness']
        print('Gate 3 Param Robustness:')
        print(f'  Passed: {gate3["passed"]}')
        print(f'  Pass rate: {gate3["pass_rate"]:.1%}')
        print(f'  Passed count: {gate3["passed_count"]}/{gate3["variations_tested"]}')
        print()

        gate7 = r['results']['gate_7_monte_carlo']
        print('Gate 7 Monte Carlo:')
        print(f'  Passed: {gate7["passed"]}')
        print(f'  95%ile DD: {gate7["p95_max_dd"]:.2%}')
        print(f'  Median DD: {gate7["median_max_dd"]:.2%}')
        print(f'  99%ile DD: {gate7["p99_max_dd"]:.2%}')
        print(f'  Profit prob: {gate7["profit_prob"]:.1%}')
        print(f'  Ruin prob: {gate7["ruin_prob"]:.1%}')
        break