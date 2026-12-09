"""Test Monte Carlo engine"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from dash.quant_dash.core.monte_carlo import run_monte_carlo, TradeConfig, compare_firms

# Test with more conservative risk for futures firms
tc = TradeConfig(risk_per_trade_pct=0.002, win_rate=0.55, stop_loss_ticks=15, take_profit_ticks=30, avg_trades_per_day=3.0)

print("Testing Apex 100K...")
result = run_monte_carlo(asset='NQ', timeframe='Minute15', account_preset='Apex_100K', trade_config=tc, num_simulations=500, num_trades_per_sim=300, seed=42)
print('Apex 100K:')
print('  Pass Rate: {:.1f}%'.format(result.pass_rate))
print('  Breach Rate: {:.1f}%'.format(result.breach_rate))
print('  Mean Final Balance: ${:,.0f}'.format(result.mean_final_balance))
print('  P95 Max DD: ${:,.0f}'.format(result.p95_max_drawdown))
print('  Risk of Ruin: {:.1f}%'.format(result.risk_of_ruin))
print('  Sharpe: {:.2f}'.format(result.sharpe_ratio))

print()
print('Testing firm comparison...')
results = compare_firms(asset='NQ', timeframe='Minute15', trade_config=tc, num_simulations=200)
for firm, r in results.items():
    print('  {}: Pass={:.1f}%, Ruin={:.1f}%, MeanBal=${:,.0f}, P95DD=${:,.0f}'.format(
        firm, r.pass_rate, r.risk_of_ruin, r.mean_final_balance, r.p95_max_drawdown))

print()
print("Monte Carlo engine tests complete!")