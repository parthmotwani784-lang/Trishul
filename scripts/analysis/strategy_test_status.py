#!/usr/bin/env python3
"""
Strategy Test Status Report
Lists all implemented strategies and their test status
"""

# All strategies implemented in vectorized_engine.py
ALL_STRATEGIES = {
    # Trend Following
    "MACrossoverStrategy": {
        "type": "Trend Following",
        "category": "Moving Average Crossover",
        "tested": True,
        "timeframes_tested": ["D1", "H1"],
        "symbols_tested": ["EURUSD", "GBPUSD", "USDCHF", "USDJPY", "AUDUSD", "USDCAD"],
        "best_result": "MA_Crossover_USDCHF_D1 (4/5 gates, PF=1.51, MC p95 DD=4%)",
        "status": "DONE - Top performer on USDCHF D1"
    },

    "DonchianBreakoutStrategy": {
        "type": "Trend Following",
        "category": "Breakout",
        "tested": True,
        "timeframes_tested": ["D1"],
        "symbols_tested": ["USDJPY"],
        "best_result": "Donchian_USDJPY_D1 (0/5 gates, PF=1.13)",
        "status": "DONE - Fails OOS, robustness, significance, MC"
    },

    "OpeningRangeBreakoutStrategy": {
        "type": "Trend Following",
        "category": "Opening Range Breakout",
        "tested": True,
        "timeframes_tested": ["H1"],
        "symbols_tested": ["EURUSD", "GBPUSD", "USDJPY", "USDCHF", "AUDUSD", "USDCAD", "NZDUSD", "EURJPY"],
        "best_result": "All blowups (99-100% DD on FX H1)",
        "status": "DONE - FAILS on FX H1"
    },

    "SupertrendStrategy": {
        "type": "Trend Following",
        "category": "Supertrend",
        "tested": True,
        "timeframes_tested": ["D1"],
        "symbols_tested": ["AUDUSD", "GBPUSD", "USDCHF", "USDJPY"],
        "best_result": "Supertrend_USDJPY_D1 (100% robustness, fails MC p95 DD=15%)",
        "status": "DONE - Only USDJPY robust, fails MC"
    },

    "HeikinAshiStrategy": {
        "type": "Trend Following",
        "category": "Heikin Ashi",
        "tested": True,
        "timeframes_tested": ["D1"],
        "symbols_tested": ["GBPUSD", "USDCHF", "USDJPY"],
        "best_result": "Heikin_Ashi_USDCHF_D1 (3/5 gates, MC p95 DD=3.6%)",
        "status": "DONE - 3/5 gates on USDCHF/USDJPY/GBPUSD D1"
    },

    "MacdDivergenceStrategy": {
        "type": "Trend Following",
        "category": "MACD Divergence",
        "tested": True,
        "timeframes_tested": ["D1"],
        "symbols_tested": ["EURUSD"],
        "best_result": "MACD_Divergence_EURUSD_D1 (0/5 gates, PF=1.12)",
        "status": "DONE - Fails robustness, MC, significance"
    },

    "MultiTimeframeTrendStrategy": {
        "type": "Trend Following",
        "category": "Multi-Timeframe (D1 Trend + H4 Entry)",
        "tested": True,
        "timeframes_tested": ["D1+H4"],
        "symbols_tested": ["GBPUSD", "USDJPY"],
        "best_result": "MultiTF_Trend_GBPUSD_D1H4 (4/5 gates, Prop 95%)",
        "status": "DONE - Top performer, Gate 4 satisfied"
    },

    # Mean Reversion
    "MeanReversionStrategy": {
        "type": "Mean Reversion",
        "category": "Bollinger Bands + RSI",
        "tested": True,
        "timeframes_tested": ["D1"],
        "symbols_tested": ["GBPUSD", "USDJPY"],
        "best_result": "MeanReversion_USDJPY_D1 (2/5 gates, MC p95 DD=2.2%)",
        "status": "DONE - Good MC, fails OOS"
    },

    "Rsi2MeanReversionStrategy": {
        "type": "Mean Reversion",
        "category": "RSI(2) Connors",
        "tested": True,
        "timeframes_tested": ["D1"],
        "symbols_tested": ["EURUSD", "GBPUSD", "USDJPY", "USDCHF", "AUDUSD", "NZDUSD", "USDCAD", "EURJPY"],
        "best_result": "0% robustness at ±25%",
        "status": "DONE - FAILS robustness entirely"
    },

    "KeltnerChannelStrategy": {
        "type": "Mean Reversion / Trend",
        "category": "Keltner Channel",
        "tested": True,
        "timeframes_tested": ["D1"],
        "symbols_tested": ["EURUSD", "GBPUSD", "USDJPY", "USDCHF", "AUDUSD", "NZDUSD", "USDCAD", "EURJPY"],
        "best_result": "0 Gate 1 passers",
        "status": "DONE - FAILS Gate 1 entirely"
    },

    # Volatility Breakout
    "AtrSqueezeStrategy": {
        "type": "Volatility Breakout",
        "category": "ATR Squeeze",
        "tested": True,
        "timeframes_tested": ["D1"],
        "symbols_tested": ["USDJPY", "XAUUSD", "GBPUSD", "EURUSD", "USDCHF"],
        "best_result": "ATR_Squeeze_USDJPY_D1 (4/5 gates, MC p95 DD=2.7-4.2%, 100% robust)",
        "status": "DONE - BEST OVERALL STRATEGY"
    },

    "BollingerSqueezeStrategy": {
        "type": "Volatility Breakout",
        "category": "Bollinger Band Squeeze",
        "tested": True,
        "timeframes_tested": ["D1"],
        "symbols_tested": ["USDJPY", "GBPUSD"],
        "best_result": "BB_Squeeze_USDJPY_D1 (4/5 gates, MC p95 DD=4.9%)",
        "status": "DONE - Strong performer, 4/5 gates"
    },

    "NR7InsideDayStrategy": {
        "type": "Volatility Breakout",
        "category": "NR7 / Inside Day",
        "tested": True,
        "timeframes_tested": ["D1"],
        "symbols_tested": ["USDJPY", "XAUUSD", "GBPUSD", "EURUSD", "USDCHF"],
        "best_result": "NR7_USDJPY_D1 (0/5 gates, MC p95 DD=13-33%)",
        "status": "DONE - FAILS Gate 7 (MC)"
    },

    # Scalping
    "ScalpingStrategy": {
        "type": "Scalping",
        "category": "EMA Ribbon + RSI",
        "tested": True,
        "timeframes_tested": ["M5", "M15"],
        "symbols_tested": ["EURUSD", "GBPUSD", "USDJPY", "USDCHF", "AUDUSD", "NZDUSD", "USDCAD", "EURJPY"],
        "best_result": "0/32 configs passed Gate 1",
        "status": "DONE - FAILS Gate 1 (spreads+slippage kill tight stops)"
    },

    "ScalpingBollingerStrategy": {
        "type": "Scalping",
        "category": "Bollinger Band Scalping",
        "tested": True,
        "timeframes_tested": ["M5", "M15"],
        "symbols_tested": ["EURUSD", "GBPUSD", "USDJPY", "USDCHF", "AUDUSD", "NZDUSD", "USDCAD", "EURJPY"],
        "best_result": "0/32 configs passed Gate 1",
        "status": "DONE - FAILS Gate 1 (spreads+slippage kill tight stops)"
    },

    # Multi-Timeframe (Gate 4)
    "MultiTimeframeDonchianStrategy": {
        "type": "Multi-Timeframe",
        "category": "D1 ADX Trend + H4 Donchian",
        "tested": True,
        "timeframes_tested": ["D1+H4"],
        "symbols_tested": ["USDJPY", "USDCHF"],
        "best_result": "MultiTF_Donchian_USDCHF_D1H4 (3/5 gates, Prop 95%)",
        "status": "DONE - Good prop firm pass"
    },
}

# Strategies NOT YET TESTED (data available but no sweep run)
UNTESTED_OPPORTUNITIES = {
    "H4 Timeframe for Existing Strategies": {
        "strategies": ["MACrossoverStrategy", "HeikinAshiStrategy", "DonchianBreakoutStrategy",
                       "MeanReversionStrategy", "SupertrendStrategy", "AtrSqueezeStrategy",
                       "BollingerSqueezeStrategy", "MultiTimeframeTrendStrategy", "MultiTimeframeDonchianStrategy"],
        "symbols": ["EURUSD", "GBPUSD", "USDJPY", "USDCHF", "AUDUSD", "NZDUSD", "USDCAD", "EURJPY"],
        "reason": "H4 has more trades than D1, manageable costs - could improve OOS and significance"
    },

    "XAUUSD (Gold) on D1": {
        "strategies": ["AtrSqueezeStrategy", "BollingerSqueezeStrategy", "MeanReversionStrategy",
                       "SupertrendStrategy", "DonchianBreakoutStrategy", "HeikinAshiStrategy"],
        "symbols": ["XAUUSD"],
        "note": "XAUUSD D1 has only 318 bars - need longer history or use H4/H1"
    },

    "Futures (NT8)": {
        "strategies": ["All strategies above"],
        "symbols": ["NQ", "ES", "YM", "RTY", "GC", "SI", "CL", "ZB", "ZN", "6E", "6J", "6A", "6B", "6C"],
        "note": "No parquet data available yet. Need NT8 data pipeline or CME data source"
    },

    "Metals": {
        "strategies": ["AtrSqueezeStrategy", "BollingerSqueezeStrategy", "MeanReversionStrategy"],
        "symbols": ["XAGUSD", "XAUUSD"],
        "note": "XAGUSD D1 available, need to test"
    },

    "Cross-Asset Correlation Strategies": {
        "strategies": ["Custom - not yet implemented"],
        "note": "Pairs trading, index/forex correlation, gold/USD inverse correlation"
    },

    "Regime-Aware Strategies": {
        "strategies": ["Custom - not yet implemented"],
        "note": "Volatility regime filter (high/low vol), trend/chop detection"
    },

    "Session-Based Strategies": {
        "strategies": ["Custom - not yet implemented"],
        "note": "London open, NY open, Asian range, Kill zones"
    },

    "Order Flow / Volume Strategies": {
        "strategies": ["Custom - not yet implemented"],
        "note": "Requires tick data with volume delta - Dukascopy has volume"
    },

    "Machine Learning Strategies": {
        "strategies": ["Custom - not yet implemented"],
        "note": "Feature engineering + ML classifier/regressor for entry"
    },
}


def print_report():
    print("=" * 80)
    print("STRATEGY TEST STATUS REPORT - TRISHUL VALIDATION PIPELINE")
    print("=" * 80)

    # Group by type
    from collections import defaultdict
    by_type = defaultdict(list)
    for name, info in ALL_STRATEGIES.items():
        by_type[info["type"]].append((name, info))

    for stype in ["Trend Following", "Mean Reversion", "Volatility Breakout", "Scalping", "Multi-Timeframe"]:
        if stype in by_type:
            print(f"\n{'='*80}")
            print(f"  {stype.upper()}")
            print(f"{'='*80}")
            for name, info in by_type[stype]:
                status_icon = "✓" if info["tested"] else "○"
                print(f"\n  {status_icon} {info['category']} ({name})")
                print(f"     Timeframes tested: {info['timeframes_tested']}")
                print(f"     Symbols tested: {', '.join(info['symbols_tested'][:8])}{'...' if len(info['symbols_tested'])>8 else ''}")
                print(f"     Best: {info['best_result']}")
                print(f"     Status: {info['status']}")

    print(f"\n{'='*80}")
    print("  UNTESTED OPPORTUNITIES (Priority Order)")
    print(f"{'='*80}")

    for i, (title, info) in enumerate(UNTESTED_OPPORTUNITIES.items(), 1):
        print(f"\n  {i}. {title}")
        if "strategies" in info:
            print(f"     Strategies: {', '.join(info['strategies'][:5])}{'...' if len(info['strategies'])>5 else ''}")
        if "symbols" in info:
            print(f"     Symbols: {', '.join(info['symbols'])}")
        if "note" in info:
            print(f"     Note: {info['note']}")
        if "reason" in info:
            print(f"     Reason: {info['reason']}")

    # Summary
    tested = sum(1 for s in ALL_STRATEGIES.values() if s["tested"])
    total = len(ALL_STRATEGIES)
    passed = sum(1 for s in ALL_STRATEGIES.values() if "FAILS" not in s["status"] and "DONE" in s["status"])
    print(f"\n{'='*80}")
    print(f"  SUMMARY: {tested}/{total} strategies tested, {passed} with viable configs")
    print(f"  Top performers: ATR_Squeeze (4/5), MultiTF_Trend (4/5), BB_Squeeze (4/5)")
    print(f"  Ready for paper trading: 4 strategies (ATR_Squeeze, 2x MultiTF_Trend, BB_Squeeze)")
    print(f"{'='*80}")


if __name__ == "__main__":
    print_report()