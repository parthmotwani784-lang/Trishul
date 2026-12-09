import sys
sys.path.insert(0, r'C:\Users\motwa\Downloads\Trishul')

from loops.research.auto_pipeline import (
    AutomatedResearchPipeline,
    create_ema_crossover_hypothesis,
    create_donchian_breakout_hypothesis,
    create_opening_range_breakout_hypothesis
)

def test_auto_pipeline():
    """Test auto pipeline hypothesis creation with new fields."""

    # Test EMA crossover
    h1 = create_ema_crossover_hypothesis(
        name="Test_EMA_EURUSD",
        symbols=["EURUSD"],
        asset_class="cfd",
        timeframe="Minute15",
        fast_period=10,
        slow_period=30,
    )
    hp1 = h1.to_hypothesis()
    print("EMA Crossover:")
    print(f"  target_firm: {hp1.target_firm}")
    print(f"  strategy_type: {hp1.strategy_type}")
    print(f"  params: {hp1.params}")

    # Test Donchian breakout
    h2 = create_donchian_breakout_hypothesis(
        name="Test_Donchian_NQ",
        symbols=["NQ"],
        asset_class="futures",
        timeframe="Minute15",
        entry_period=20,
        exit_period=10,
    )
    hp2 = h2.to_hypothesis()
    print("\nDonchian Breakout:")
    print(f"  target_firm: {hp2.target_firm}")
    print(f"  strategy_type: {hp2.strategy_type}")
    print(f"  params: {hp2.params}")

    # Test ORB
    h3 = create_opening_range_breakout_hypothesis(
        name="Test_ORB_ES",
        symbols=["ES"],
        asset_class="futures",
        timeframe="Minute15",
        or_minutes=30,
    )
    hp3 = h3.to_hypothesis()
    print("\nOpening Range Breakout:")
    print(f"  target_firm: {hp3.target_firm}")
    print(f"  strategy_type: {hp3.strategy_type}")
    print(f"  params: {hp3.params}")

    # Verify all have the new fields
    for h in [hp1, hp2, hp3]:
        assert hasattr(h, 'target_firm'), "Missing target_firm"
        assert hasattr(h, 'strategy_type'), "Missing strategy_type"
        assert h.target_firm in ["Apex_100K_2Step", "Topstep_50K"], f"Unexpected firm: {h.target_firm}"
        assert h.strategy_type in ["ma_crossover", "donchian", "session_orb"], f"Unexpected strategy: {h.strategy_type}"

    print("\n✅ Auto pipeline integration verified")
    return True

if __name__ == "__main__":
    test_auto_pipeline()