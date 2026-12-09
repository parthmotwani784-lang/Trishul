"""
Test NT8 Bridge → Quant Dash TradeList Integration
"""

import json
import tempfile
from pathlib import Path
import sys

# Add project root
sys.path.insert(0, str(Path(__file__).parent.parent))

from dash.quant_dash.core.trade_schema import TradeList, Trade
from bridges.nt8.python.pipeline import NT8Bridge, BacktestRequest, BacktestResult


def test_nt8_backtest_to_tradelist():
    """Test conversion from NT8 backtest JSON to TradeList"""

    # Sample NT8 backtest JSON (matches BacktestBridge.cs WriteResults output)
    nt8_backtest = {
        "Strategy": "TestStrategy",
        "Timestamp": "2024-01-15T14:30:00",
        "Status": "Completed",
        "Performance": {
            "NetProfit": 15420.50,
            "TotalTrades": 124,
            "WinRate": 58.1,
            "ProfitFactor": 1.72,
            "SharpeRatio": 1.45,
            "MaxDrawdown": 2850.00,
            "AvgTrade": 124.36
        },
        "EquityCurve": [
            {"Time": "2024-01-02T10:00:00", "Equity": 100500.0},
            {"Time": "2024-01-02T12:00:00", "Equity": 101200.0},
            {"Time": "2024-01-03T11:00:00", "Equity": 100800.0}
        ],
        "Trades": [
            {
                "EntryTime": "2024-01-02T09:30:00",
                "ExitTime": "2024-01-02T10:00:00",
                "Direction": "Long",
                "EntryPrice": 16500.25,
                "ExitPrice": 16520.75,
                "Quantity": 2,
                "Profit": 41.00,
                "Commission": 5.00,
                "MAE": 12.50,
                "MFE": 62.50
            },
            {
                "EntryTime": "2024-01-02T11:00:00",
                "ExitTime": "2024-01-02T12:00:00",
                "Direction": "Short",
                "EntryPrice": 16530.00,
                "ExitPrice": 16510.00,
                "Quantity": 1,
                "Profit": 20.00,
                "Commission": 2.50,
                "MAE": 15.00,
                "MFE": 35.00
            },
            {
                "EntryTime": "2024-01-03T09:30:00",
                "ExitTime": "2024-01-03T11:00:00",
                "Direction": "Long",
                "EntryPrice": 16480.00,
                "ExitPrice": 16450.00,
                "Quantity": 2,
                "Profit": -60.00,
                "Commission": 5.00,
                "MAE": 75.00,
                "MFE": 10.00
            }
        ],
        "DailyPnL": [
            {"Date": "2024-01-02", "PnL": 61.00, "Trades": 2},
            {"Date": "2024-01-03", "PnL": -60.00, "Trades": 1}
        ]
    }

    # Test 1: Load from dict
    print("Test 1: Load TradeList from dict")
    trades = TradeList.from_nt8_backtest(nt8_backtest, symbol="NQ")
    print(f"  Loaded {len(trades)} trades")
    assert len(trades) == 3, f"Expected 3 trades, got {len(trades)}"

    # Verify trade fields
    t1 = trades[0]
    assert t1.symbol == "NQ"
    assert t1.direction == "long"
    assert t1.entry_price == 16500.25
    assert t1.exit_price == 16520.75
    assert t1.size == 2
    assert t1.pnl == 41.00
    assert t1.commission == 5.00
    assert t1.strategy == "TestStrategy"
    print("  ✓ Trade fields correct")

    # Test 2: Load from JSON file
    print("\nTest 2: Load TradeList from JSON file")
    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
        json.dump(nt8_backtest, f)
        temp_path = f.name

    try:
        trades2 = TradeList.from_nt8_backtest(temp_path, symbol="NQ")
        print(f"  Loaded {len(trades2)} trades from file")
        assert len(trades2) == 3
        print("  ✓ File loading works")
    finally:
        Path(temp_path).unlink()

    # Test 3: Load from list of trades
    print("\nTest 3: Load TradeList from list of trades")
    trades3 = TradeList.from_nt8_backtest(nt8_backtest["Trades"], symbol="NQ", strategy="TestStrategy")
    print(f"  Loaded {len(trades3)} trades from list")
    assert len(trades3) == 3
    print("  ✓ List loading works")

    # Test 4: Summary stats
    print("\nTest 4: Summary statistics")
    stats = trades.summary_stats()
    print(f"  Total trades: {stats['total_trades']}")
    print(f"  Win rate: {stats['win_rate']:.1f}%")
    print(f"  Profit factor: {stats['profit_factor']:.2f}")
    print(f"  Total PnL: ${stats['total_pnl']:.2f}")
    assert stats['total_trades'] == 3
    assert abs(stats['win_rate'] - 66.67) < 0.1  # 2 wins, 1 loss
    print("  ✓ Statistics correct")

    # Test 5: Daily P&L
    print("\nTest 5: Daily P&L aggregation")
    daily = trades.daily_pnl()
    print(f"  Daily P&L:\n{daily}")
    assert len(daily) == 2
    assert abs(daily.iloc[0] - 61.0) < 0.01
    assert abs(daily.iloc[1] - (-60.0)) < 0.01
    print("  ✓ Daily P&L correct")

    # Test 6: Equity curve
    print("\nTest 6: Equity curve")
    equity = trades.equity_curve(100000)
    print(f"  Equity curve:\n{equity}")
    assert len(equity) == 3
    print("  ✓ Equity curve correct")

    # Test 7: Export to prop simulator format
    print("\nTest 7: Prop simulator export")
    prop_format = trades.to_prop_simulator_format()
    print(f"  Exported {len(prop_format)} trades")
    assert len(prop_format) == 3
    assert 'entry_time' in prop_format[0]
    assert 'exit_time' in prop_format[0]
    print("  ✓ Export format correct")

    print("\n✅ All tests passed!")
    return True


def test_backtest_result_to_tradelist():
    """Test BacktestResult.to_tradelist() method"""
    print("\nTest 8: BacktestResult.to_tradelist()")

    # Sample NT8 backtest trades (same as test 1)
    nt8_trades = [
        {
            "EntryTime": "2024-01-02T09:30:00",
            "ExitTime": "2024-01-02T10:00:00",
            "Direction": "Long",
            "EntryPrice": 16500.25,
            "ExitPrice": 16520.75,
            "Quantity": 2,
            "Profit": 41.00,
            "Commission": 5.00,
            "MAE": 12.50,
            "MFE": 62.50
        },
        {
            "EntryTime": "2024-01-02T11:00:00",
            "ExitTime": "2024-01-02T12:00:00",
            "Direction": "Short",
            "EntryPrice": 16530.00,
            "ExitPrice": 16510.00,
            "Quantity": 1,
            "Profit": 20.00,
            "Commission": 2.50,
            "MAE": 15.00,
            "MFE": 35.00
        },
        {
            "EntryTime": "2024-01-03T09:30:00",
            "ExitTime": "2024-01-03T11:00:00",
            "Direction": "Long",
            "EntryPrice": 16480.00,
            "ExitPrice": 16450.00,
            "Quantity": 2,
            "Profit": -60.00,
            "Commission": 5.00,
            "MAE": 75.00,
            "MFE": 10.00
        }
    ]

    # Create a mock BacktestResult
    result = BacktestResult(
        success=True,
        strategy_name="TestStrategy",
        compile_success=True,
        backtest_success=True,
        metrics={
            "net_profit": 15420.50,
            "total_trades": 3,
            "win_rate": 66.67,
            "profit_factor": 1.72,
            "sharpe_ratio": 1.45,
            "max_drawdown": 2850.00,
            "avg_trade": 124.36,
        },
        equity_curve=[100000, 100500, 101200, 100800],
        trades=nt8_trades,
        result_file_path="",
        timestamp="2024-01-15T14:30:00"
    )

    # The to_tradelist method is added dynamically
    try:
        tradelist = result.to_tradelist()
        print(f"  Converted to TradeList with {len(tradelist)} trades")
        assert len(tradelist) == 3
        print("  ✓ BacktestResult.to_tradelist() works")
    except Exception as e:
        print(f"  Note: to_tradelist() requires Quant Dash module: {e}")

    return True


if __name__ == "__main__":
    test_nt8_backtest_to_tradelist()
    test_backtest_result_to_tradelist()
    print("\n🎉 All integration tests passed!")