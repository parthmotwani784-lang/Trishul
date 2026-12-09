import sys
sys.path.insert(0, r'C:\Users\motwa\Downloads\Trishul')

import numpy as np
import pandas as pd
import tempfile
import os

from dash.quant_dash.backtester import (
    SessionOpeningRangeBreakoutPropStrategy,
    EMACrossoverADXPropStrategy,
    create_strategy,
    run_prop_compliant_backtest,
    SignalType
)

np.random.seed(42)
n = 3000
times = pd.date_range('2024-01-01', periods=n, freq='15min', tz='UTC')
chop = np.sin(np.linspace(0, 40*np.pi, n)) * 0.006
close = 1.09 + chop + np.random.randn(n) * 0.0004

df = pd.DataFrame({
    'open': close + np.random.randn(n) * 0.0001,
    'high': close + abs(np.random.randn(n)) * 0.0004,
    'low': close - abs(np.random.randn(n)) * 0.0004,
    'close': close,
    'volume': np.random.randint(100, 1000, n),
    'spread': np.full(n, 0.00010),
}, index=times)
df.index.name = 'EURUSD'
df.attrs['timeframe'] = 'M15'

print('=== Test 1: Session ORB Strategy ===')
orb = create_strategy('session_orb', session_start_hour_utc=7, range_bars=4, session_length_hours=6, bar_minutes=15, sl_pips=20, tp_pips=40)
print(f'Name: {orb.name}')
print(f'Params: {orb.params}')
print(f'Required bars: {orb.required_bars()}')

for i in [orb.required_bars(), orb.required_bars() + 100, orb.required_bars() + 500]:
    sig = orb.analyze(df.iloc[:i+1], 'EURUSD')
    print(f'  Bar {i} ({df.index[i]}): {sig.type.value} - {sig.reason}')

print()
print('=== Test 2: EMA ADX Trend Strategy ===')
ema_adx = create_strategy('ema_adx', fast_period=20, slow_period=50, adx_period=14, adx_threshold=25, sl_pips=30, tp_pips=60)
print(f'Name: {ema_adx.name}')
print(f'Params: {ema_adx.params}')
print(f'Required bars: {ema_adx.required_bars()}')

for i in [ema_adx.required_bars(), ema_adx.required_bars() + 100, ema_adx.required_bars() + 500]:
    sig = ema_adx.analyze(df.iloc[:i+1], 'EURUSD')
    print(f'  Bar {i} ({df.index[i]}): {sig.type.value} - {sig.reason} (conf={sig.confidence:.2f})')

print()
print('=== Test 3: Full Prop-Compliant Backtest with Session ORB ===')

test_yaml = """
firms:
  Apex_100K_2Step:
    display_name: 'Apex 100K 2-Step'
    max_daily_loss_pct: 5
    max_total_drawdown_pct: 10
    profit_target_pct: 8
    min_trading_days: 4
    drawdown_type: 'trailing'
    news_trading_allowed: true
    weekend_holding_allowed: true
"""
with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as f:
    f.write(test_yaml)
    config_path = f.name

try:
    orb_strat = create_strategy('session_orb', session_start_hour_utc=7, range_bars=4, session_length_hours=6, bar_minutes=15, sl_pips=20, tp_pips=40)
    result = run_prop_compliant_backtest(
        strategy=orb_strat,
        data=df,
        firm_key='Apex_100K_2Step',
        initial_balance=100000.0,
        per_trade_risk_pct=1.0,
        safety_margin=0.5,
        pip_value_per_lot=10.0,
        spread_pips=1.0,
        config_path=config_path,
        symbol='EURUSD'
    )
    m = result.metrics
    print(f'Trades: {m.get("total_trades", 0)}')
    print(f'Net P&L: ${m.get("net_profit", 0):,.2f}')
    print(f'Profit Factor: {m.get("profit_factor", 0):.2f}')
    print(f'Max DD: {m.get("max_drawdown", 0):.2f}%')
    print(f'Win Rate: {m.get("win_rate", 0):.1f}%')
    print(f'Halted: {result.halted_reason or "NO"}')
    if result.challenge_status:
        cs = result.challenge_status
        print(f'Challenge Progress: {cs.get("progress_to_target_pct", 0):.1f}%')
        print(f'Trading Days: {cs.get("trading_days_completed", 0)}/{cs.get("trading_days_required", 0)}')
finally:
    os.unlink(config_path)

print()
print('=== Test 4: Full Prop-Compliant Backtest with EMA ADX ===')
# Recreate config file
with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as f:
    f.write(test_yaml)
    config_path = f.name

try:
    ema_adx_strat = create_strategy('ema_adx', fast_period=20, slow_period=50, adx_period=14, adx_threshold=25, sl_pips=30, tp_pips=60)
    result = run_prop_compliant_backtest(
        strategy=ema_adx_strat,
        data=df,
        firm_key='Apex_100K_2Step',
        initial_balance=100000.0,
        per_trade_risk_pct=1.0,
        safety_margin=0.5,
        pip_value_per_lot=10.0,
        spread_pips=1.0,
        config_path=config_path,
        symbol='EURUSD'
    )
    m = result.metrics
    print(f'Trades: {m.get("total_trades", 0)}')
    print(f'Net P&L: ${m.get("net_profit", 0):,.2f}')
    print(f'Profit Factor: {m.get("profit_factor", 0):.2f}')
    print(f'Max DD: {m.get("max_drawdown", 0):.2f}%')
    print(f'Win Rate: {m.get("win_rate", 0):.1f}%')
    print(f'Halted: {result.halted_reason or "NO"}')
    if result.challenge_status:
        cs = result.challenge_status
        print(f'Challenge Progress: {cs.get("progress_to_target_pct", 0):.1f}%')
        print(f'Trading Days: {cs.get("trading_days_completed", 0)}/{cs.get("trading_days_required", 0)}')
finally:
    if os.path.exists(config_path):
        os.unlink(config_path)

print()
print('All P0 strategy tests passed!')