import sys
sys.path.insert(0, 'dash/quant_dash/simulator')
from prop_simulator import PropFirmSimulator, FirmConfig, FirmProgram, Phase
import yaml
import json
import pandas as pd

# Load FTMO config
with open('config/firms.yaml') as f:
    data = yaml.safe_load(f)

ftmo = data['ftmo']
prog = ftmo['programs'][0]  # 10K 2-Step

program = FirmProgram(
    name=prog['name'],
    fee=prog['fee'],
    account_size=prog['account_size'],
    profit_split=prog['funded']['profit_split'] / 100,
    p1_target_pct=prog['phase_1']['target_pct'],
    p1_max_dd_pct=prog['phase_1']['max_dd_pct'],
    p1_daily_dd_pct=prog['phase_1']['daily_dd_pct'],
    p1_min_days=prog['phase_1']['min_days'],
    p2_target_pct=prog['phase_2']['target_pct'],
    p2_max_dd_pct=prog['phase_2']['max_dd_pct'],
    p2_daily_dd_pct=prog['phase_2']['daily_dd_pct'],
    p2_min_days=prog['phase_2']['min_days'],
    funded_max_dd_pct=prog['funded']['max_dd_pct'],
    funded_daily_dd_pct=prog['funded']['daily_dd_pct'],
    funded_consistency_rule=prog['funded'].get('consistency_rule'),
    funded_scaling_plan=prog['funded'].get('scaling_plan', False),
    funded_max_allocation=prog['funded'].get('max_allocation', 0),
    funded_payout_frequency=prog['funded'].get('payout_frequency', 'monthly'),
    funded_activation_fee=prog['funded'].get('activation_fee', 0),
    allow_bots=prog['restrictions']['allow_bots'],
    allow_ea=prog['restrictions']['allow_ea'],
    max_positions=prog['restrictions']['max_positions'],
    news_filter=prog['restrictions']['news_filter'],
    weekend_hold=prog['restrictions']['weekend_hold'],
)

firm_config = FirmConfig(name=ftmo['name'], programs=[program])

# Test strategies (using exact filenames from consolidated_summary.csv)
strategies = [
    'data/backtests/final_strategies/ATR_Squeeze_USDCHF_H4.json',
    'data/backtests/final_strategies/ATR_Squeeze_USDJPY_D1.json',
    'data/backtests/final_strategies/BB_Squeeze_USDJPY_D1.json',
    'data/backtests/final_strategies/BB_Squeeze_USDJPY_H4.json',
    'data/backtests/final_strategies/MultiTF_Trend_GBPUSD_D1H4.json',
    'data/backtests/final_strategies/ATR_Squeeze_EURUSD_H4.json',
    'data/backtests/final_strategies/ATR_Squeeze_NZDUSD_H4.json',
    'data/backtests/final_strategies/BB_Squeeze_EURUSD_H4.json',
    'data/backtests/final_strategies/BB_Squeeze_GBPUSD_D1.json',
    'data/backtests/final_strategies/BB_Squeeze_USDCAD_H4.json',
    'data/backtests/final_strategies/BB_Squeeze_USDCHF_H4.json',
    'data/backtests/final_strategies/MA_Crossover_EURUSD_H4.json',
    'data/backtests/final_strategies/MultiTF_Donchian_USDCHF_D1H4.json',
    'data/backtests/final_strategies/MultiTF_Donchian_USDJPY_D1H4.json',
    'data/backtests/final_strategies/MultiTF_Trend_USDJPY_D1H4.json',
]

for strat_file in strategies:
    with open(strat_file) as f:
        d = json.load(f)

    # We need trade list - the JSON doesn't have individual trades
    # Use the summary metrics to approximate
    print(f"\n{'='*60}")
    print(f"Testing: {d['strategy_name']} {d['symbol']} {d['timeframe']}")
    print(f"  Extra gates: {d['extra_gates_passed']}/5")
    print(f"  PF: {d['metrics']['profit_factor']:.2f}, Trades: {d['metrics']['total_trades']}")
    print(f"  MaxDD: {d['metrics']['max_drawdown_pct']:.1f}%, MC p95 DD: {d['monte_carlo']['p95_max_drawdown_pct']:.1f}%")
    print(f"  Total PnL: ${d['metrics']['total_pnl']:,.0f}")

    # The simulator needs actual trades - we don't have them in the JSON
    # We'd need to re-run backtest with trade capture
    print("  ⚠️ Need trade list for full simulation (re-run backtest with trades)")

print("\n\nTo get full prop sim results, need to re-run backtests with trade capture enabled.")