import sys
sys.path.insert(0, r'C:\Users\motwa\Downloads\Trishul')

import numpy as np
import pandas as pd
import tempfile
import os

from dash.quant_dash.backtester import (
    Fib0000V3PropStrategy,
    OTESMCPropStrategy,
    create_strategy,
    run_prop_compliant_backtest,
)

print('=' * 60)
print('=== Test 1: Fib 00:00 V3 Strategy ===')
print('=' * 60)

# Create M1 data with UTC timestamps (for UTC-4 conversion)
np.random.seed(42)
n = 50000  # ~35 days of M1 data
times = pd.date_range('2024-01-01', periods=n, freq='1min', tz='UTC')

# Create price with daily 00:00 UTC-4 rallies
# UTC-4 00:00 = UTC 04:00
close = np.full(n, 2000.0)  # XAUUSD around 2000
for i in range(n):
    utc_hour = times[i].hour
    utc_minute = times[i].minute
    # UTC 04:00 = 00:00 UTC-4
    if utc_hour == 4 and utc_minute == 0:
        # Start a rally at 00:00 UTC-4
        rally_dir = 1 if np.random.rand() > 0.5 else -1
        rally_len = np.random.randint(3, 10)
        for j in range(min(rally_len, n - i)):
            close[i + j] += rally_dir * np.random.uniform(0.1, 0.5)

# Add noise
close += np.random.randn(n) * 0.3

df = pd.DataFrame({
    'open': close + np.random.randn(n) * 0.1,
    'high': close + abs(np.random.randn(n)) * 0.3,
    'low': close - abs(np.random.randn(n)) * 0.3,
    'close': close,
    'volume': np.random.randint(100, 1000, n),
    'spread': np.full(n, 0.05),  # XAUUSD spread ~50 pips = 0.05
}, index=times)
df.index.name = 'XAUUSD'
df.attrs['timeframe'] = 'M1'

fib_strat = create_strategy('fib_v3',
    buffer_pips=10.0,
    rr=4.0,
    risk_pct=0.25,
    entry_window_end_minute=119,
    max_zone_overlap_bars=2,
    dead_band_low_pct=0.04,
    dead_band_high_pct=0.06,
)
print(f'Name: {fib_strat.name}')
print(f'Params: {fib_strat.params}')
print(f'Required bars: {fib_strat.required_bars()}')

# Test signal generation at various times
test_indices = [
    fib_strat.required_bars(),
    fib_strat.required_bars() + 60,   # 05:00 UTC
    fib_strat.required_bars() + 120,  # 06:00 UTC
    fib_strat.required_bars() + 240,  # 08:00 UTC
    fib_strat.required_bars() + 1440, # Next day
]
for i in test_indices:
    if i < len(df):
        sig = fib_strat.analyze(df.iloc[:i+1], 'XAUUSD')
        utc_time = df.index[i]
        local_time = utc_time + pd.Timedelta(hours=-4)
        print(f'  {utc_time} (local: {local_time}) -> {sig.type.value}: {sig.reason}')

print()
print('=' * 60)
print('=== Test 2: OTE SMC Strategy ===')
print('=' * 60)

# Create data with clear swings for OTE SMC
np.random.seed(123)
n2 = 5000
times2 = pd.date_range('2024-01-01', periods=n2, freq='15min', tz='UTC')

# Create swing highs/lows
close2 = np.full(n2, 1.09)
trend = 0
for i in range(n2):
    if i % 500 == 0:
        trend = np.random.choice([-1, 1]) * 0.01
    close2[i] += trend + np.random.randn() * 0.0005
    if i > 0:
        close2[i] += 0.95 * (close2[i-1] - 1.09)

df2 = pd.DataFrame({
    'open': close2 + np.random.randn(n2) * 0.0001,
    'high': close2 + abs(np.random.randn(n2)) * 0.0003,
    'low': close2 - abs(np.random.randn(n2)) * 0.0003,
    'close': close2,
    'volume': np.random.randint(100, 1000, n2),
    'spread': np.full(n2, 0.00010),
}, index=times2)
df2.index.name = 'EURUSD'
df2.attrs['timeframe'] = 'M15'

ote_strat = create_strategy('ote_smc',
    swing_len=3,
    atr_period=14,
    fib_ote_low=0.2,
    fib_ote_high=0.5,
    rr=2.0,
    sl_buffer_atr=1.0,
    risk_pct=1.0,
    max_pois=5,
)
print(f'Name: {ote_strat.name}')
print(f'Params: {ote_strat.params}')
print(f'Required bars: {ote_strat.required_bars()}')

for i in [ote_strat.required_bars(), ote_strat.required_bars() + 100, ote_strat.required_bars() + 500, ote_strat.required_bars() + 1000]:
    if i < len(df2):
        sig = ote_strat.analyze(df2.iloc[:i+1], 'EURUSD')
        print(f'  Bar {i} ({df2.index[i]}): {sig.type.value} - {sig.reason}')

print()
print('=' * 60)
print('=== Test 3: Full Prop-Compliant Backtest Fib V3 ===')
print('=' * 60)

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
    fib_strat2 = create_strategy('fib_v3',
        buffer_pips=10.0,
        rr=4.0,
        risk_pct=0.25,
        entry_window_end_minute=119,
        max_zone_overlap_bars=2,
        dead_band_low_pct=0.04,
        dead_band_high_pct=0.06,
    )
    result = run_prop_compliant_backtest(
        strategy=fib_strat2,
        data=df,
        firm_key='Apex_100K_2Step',
        initial_balance=100000.0,
        per_trade_risk_pct=0.25,
        safety_margin=0.5,
        pip_value_per_lot=1.0,  # XAUUSD: $1 per pip per lot
        spread_pips=5.0,  # XAUUSD spread ~50 pips = 5 pips in our units
        config_path=config_path,
        symbol='XAUUSD'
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
print('=' * 60)
print('=== Test 4: Full Prop-Compliant Backtest OTE SMC ===')
print('=' * 60)

with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as f:
    f.write(test_yaml)
    config_path2 = f.name

try:
    ote_strat2 = create_strategy('ote_smc',
        swing_len=3,
        atr_period=14,
        fib_ote_low=0.2,
        fib_ote_high=0.5,
        rr=2.0,
        sl_buffer_atr=1.0,
        risk_pct=1.0,
        max_pois=5,
    )
    result = run_prop_compliant_backtest(
        strategy=ote_strat2,
        data=df2,
        firm_key='Apex_100K_2Step',
        initial_balance=100000.0,
        per_trade_risk_pct=1.0,
        safety_margin=0.5,
        pip_value_per_lot=10.0,
        spread_pips=1.0,
        config_path=config_path2,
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
    os.unlink(config_path2)

print()
print('All P1 strategy tests completed!')