import sys
sys.path.insert(0, r'C:\Users\motwa\Downloads\Trishul')

import asyncio
import numpy as np
import pandas as pd
import tempfile
import os
from datetime import datetime
from pathlib import Path

# Test the gate logic directly without the full pipeline
from loops.research.pipeline import GateStatus, GateResult
from dash.quant_dash.backtester import (
    run_prop_compliant_backtest, MACrossoverPropStrategy, create_strategy
)

async def test_stage2_gate():
    """Test the Stage 2 Prop-Compliant gate logic directly."""

    # Create synthetic OHLCV data (same as working tests)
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
        # Create prop strategy
        prop_strategy = create_strategy('ma_crossover',
            fast_period=10,
            slow_period=30,
            ma_type='EMA',
            sl_pips=20,
            tp_pips=40,
            risk_pct=1.0,
        )

        # Run prop-compliant backtest
        prop_result = run_prop_compliant_backtest(
            strategy=prop_strategy,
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

        # Evaluate results (same logic as gate)
        metrics = prop_result.metrics
        total_trades = metrics.get('total_trades', 0)
        net_profit = metrics.get('net_profit', 0)
        profit_factor = metrics.get('profit_factor', 0)
        max_dd = metrics.get('max_drawdown', 0)
        win_rate = metrics.get('win_rate', 0)
        halted = prop_result.halted_reason
        challenge_status = prop_result.challenge_status

        print("=== Stage 2 Gate Test Results ===")
        print(f"Total trades: {total_trades}")
        print(f"Net profit: ${net_profit:,.2f}")
        print(f"Profit factor: {profit_factor:.2f}")
        print(f"Max DD: {max_dd:.2f}%")
        print(f"Win rate: {win_rate:.1f}%")
        print(f"Halted: {halted or 'NO'}")
        if challenge_status:
            print(f"Challenge progress: {challenge_status.get('progress_to_target_pct', 0):.1f}%")
            print(f"Trading days: {challenge_status.get('trading_days_completed', 0)}")

        # Pass criteria
        passed = (
            halted is None and
            total_trades > 10 and
            net_profit > 0 and
            profit_factor > 1.0 and
            max_dd < 5.0
        )

        challenge_passed = challenge_status and challenge_status.get('progress_to_target_pct', 0) >= 100
        trading_days_met = challenge_status and challenge_status.get('trading_days_completed', 0) >= challenge_status.get('trading_days_required', 0)

        print(f"\nGate PASS criteria:")
        print(f"  Not halted: {halted is None}")
        print(f"  Trades > 10: {total_trades > 10} ({total_trades})")
        print(f"  Net profit > 0: {net_profit > 0} (${net_profit:,.2f})")
        print(f"  Profit factor > 1.0: {profit_factor > 1.0} ({profit_factor:.2f})")
        print(f"  Max DD < 5%: {max_dd < 5.0} ({max_dd:.2f}%)")
        print(f"  Challenge passed: {challenge_passed}")
        print(f"  Trading days met: {trading_days_met}")

        if passed:
            print("\n✅ STAGE 2 GATE TEST PASSED")
            return True
        else:
            print("\n❌ STAGE 2 GATE TEST FAILED")
            return False

    finally:
        os.unlink(config_path)

if __name__ == "__main__":
    asyncio.run(test_stage2_gate())