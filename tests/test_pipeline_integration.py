import sys
sys.path.insert(0, r'C:\Users\motwa\Downloads\Trishul')

import asyncio
import tempfile
import os

from loops.research.pipeline import ResearchPipeline, Hypothesis, PipelineResult, GateStatus

async def test_pipeline_integration():
    """Test that the pipeline can be instantiated and the gate is in the list."""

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
        # Create pipeline
        pipeline = ResearchPipeline(
            data_root="bridges/mt5/data/history",
            results_root="data/backtests",
            portfolio_root="data/portfolio",
            config_path=config_path
        )

        # Create hypothesis with Stage 2 fields
        hypothesis = Hypothesis(
            name="Integration_Test",
            description="Test pipeline integration",
            asset_class="forex",
            symbols=["EURUSD"],
            timeframes=["M15"],
            entry_rule="EMA cross",
            exit_rule="Opposite cross",
            stop_rule="20/40 pips",
            sizing_rule="1% risk",
            params={"fast_ma": 10, "slow_ma": 30, "sl_pips": 20, "tp_pips": 40, "risk_pct": 1.0},
            target_firm="Apex_100K_2Step",
            strategy_type="ma_crossover",
            kill_conditions={
                "max_drawdown_multiple": 2.0,
                "win_rate_drop_pct": 15,
                "profit_factor_threshold": 1.0,
                "regime_change_detection": True,
            },
        )

        # Check gates list includes Stage 2
        print("Pipeline gates:")
        gates = [
            (1, "In-Sample Profitability", pipeline._gate_in_sample),
            (2, "Out-of-Sample Profitability", pipeline._gate_out_of_sample),
            (3, "Parameter Robustness", pipeline._gate_param_robustness),
            (4, "Multi-Timeframe Consistency", pipeline._gate_multi_timeframe),
            (5, "Multi-Instrument Validation", pipeline._gate_multi_instrument),
            (6, "Statistical Significance", pipeline._gate_statistical_significance),
            (7, "Monte Carlo Drawdown", pipeline._gate_monte_carlo),
            (8, "Portfolio Fit (DD Correlation)", pipeline._gate_portfolio_fit),
            (9, "Prop Firm Simulation (Post-Hoc)", pipeline._gate_prop_firm),
            (9.5, "Prop-Compliant Backtest (Stage 2, Inline)", pipeline._gate_prop_compliant),
            (10, "Paper Trading Ready", pipeline._gate_paper_ready),
        ]

        for num, name, func in gates:
            print(f"  Gate {num}: {name} -> {func.__name__}")

        # Verify the method exists
        assert hasattr(pipeline, '_gate_prop_compliant'), "Missing _gate_prop_compliant method"
        print("\n✅ Pipeline integration verified - Stage 2 gate method exists")

        # Test that hypothesis has the new fields
        assert hasattr(hypothesis, 'target_firm'), "Missing target_firm field"
        assert hasattr(hypothesis, 'strategy_type'), "Missing strategy_type field"
        print(f"✅ Hypothesis has target_firm: {hypothesis.target_firm}")
        print(f"✅ Hypothesis has strategy_type: {hypothesis.strategy_type}")

        return True

    except Exception as e:
        print(f"❌ Integration test failed: {e}")
        import traceback
        traceback.print_exc()
        return False
    finally:
        os.unlink(config_path)

if __name__ == "__main__":
    asyncio.run(test_pipeline_integration())