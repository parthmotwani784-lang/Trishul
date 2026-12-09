import sys
sys.path.insert(0, r'C:\Users\motwa\Downloads\Trishul')

import asyncio
import numpy as np
import pandas as pd
import tempfile
import os
from datetime import datetime

from loops.research.pipeline import ResearchPipeline, Hypothesis, GateStatus

async def test_stage2_gate():
    """Test the Stage 2 Prop-Compliant gate in isolation."""

    # Create synthetic OHLCV data
    np.random.seed(42)
    n = 2000
    times = pd.date_range('2024-01-01', periods=n, freq='15min', tz='UTC')
    trend = np.linspace(0, 0.02, n)
    chop = np.sin(np.linspace(0, 40*np.pi, n)) * 0.001
    close = 1.09 + trend + chop + np.random.randn(n) * 0.0003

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

    # Save as MT5-compatible format for UnifiedBacktester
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

    # Create data directory structure
    data_root = Path("tests/temp_data")
    data_root.mkdir(parents=True, exist_ok=True)
    (data_root / "broker_data").mkdir(exist_ok=True)

    # Save CSV in MT5 format
    csv_path = data_root / "EURUSD_M15.csv"
    df.to_csv(csv_path)
    print(f"Saved test data to {csv_path}")

    try:
        # Create pipeline
        pipeline = ResearchPipeline(
            data_root=str(data_root),
            results_root="data/backtests",
            portfolio_root="data/portfolio",
            config_path=config_path
        )

        # Create hypothesis
        hypothesis = Hypothesis(
            name="MA_Crossover_Stage2_Test",
            description="MA Crossover for Stage 2 gate test",
            asset_class="forex",
            symbols=["EURUSD"],
            timeframes=["M15"],
            entry_rule="EMA(10) crosses EMA(30)",
            exit_rule="Opposite crossover",
            stop_rule="20 pips SL, 40 pips TP",
            sizing_rule="1% risk per trade",
            params={
                "fast_ma": 10,
                "slow_ma": 30,
                "sl_pips": 20,
                "tp_pips": 40,
                "risk_pct": 1.0,
            },
            target_firm="Apex_100K_2Step",
            strategy_type="ma_crossover",
            kill_conditions={
                "max_drawdown_multiple": 2.0,
                "win_rate_drop_pct": 15,
                "profit_factor_threshold": 1.0,
                "regime_change_detection": True,
            },
        )

        # Run just the Stage 2 gate
        print("\n=== Running Gate 9.5: Prop-Compliant Backtest (Stage 2) ===")
        result = PipelineResult(hypothesis=hypothesis)
        gate_result = await pipeline._gate_prop_compliant(hypothesis, result)

        print(f"Status: {gate_result.status.value}")
        print(f"Message: {gate_result.message}")
        print(f"Details:")
        for k, v in gate_result.details.items():
            print(f"  {k}: {v}")

        # Expected: PASS (positive profit, no kill switch triggered)
        if gate_result.status == GateStatus.PASS:
            print("\n✅ STAGE 2 GATE TEST PASSED")
            return True
        else:
            print("\n❌ STAGE 2 GATE TEST FAILED")
            return False

    finally:
        os.unlink(config_path)
        # Clean up temp data
        import shutil
        if data_root.exists():
            shutil.rmtree(data_root)

if __name__ == "__main__":
    from pathlib import Path
    from loops.research.pipeline import PipelineResult
    asyncio.run(test_stage2_gate())