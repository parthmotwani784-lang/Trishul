"""Tests for LEAN result parser → TradeList."""

import pytest
import json
from pathlib import Path
from dash.quant_dash.core.trade_schema import TradeList, Trade


class TestResultParser:
    """Test LEAN backtest JSON → TradeList conversion."""

    @pytest.fixture
    def sample_lean_trades_json(self, tmp_path):
        """Create sample LEAN trades.json output."""
        trades = [
            {
                "EntryTime": "2024-01-02T09:30:00Z",
                "ExitTime": "2024-01-02T10:15:00Z",
                "Symbol": "GC 02-24",
                "Direction": 1,
                "EntryPrice": 2040.20,
                "ExitPrice": 2045.50,
                "Quantity": 2,
                "Commission": 5.00,
                "Slippage": 0.20,
                "ProfitLoss": 1054.60,
                "MAE": -200.00,
                "MFE": 1200.00,
                "StrategyId": "breakout_gc",
                "BacktestId": "bt_123"
            },
            {
                "EntryTime": "2024-01-03T09:30:00Z",
                "ExitTime": "2024-01-03T11:00:00Z",
                "Symbol": "GC 02-24",
                "Direction": -1,
                "EntryPrice": 2050.00,
                "ExitPrice": 2042.00,
                "Quantity": 1,
                "Commission": 2.50,
                "Slippage": 0.10,
                "ProfitLoss": 797.40,
                "MAE": -300.00,
                "MFE": 900.00,
                "StrategyId": "breakout_gc",
                "BacktestId": "bt_123"
            }
        ]
        json_path = tmp_path / "trades.json"
        json_path.write_text(json.dumps(trades))
        return json_path

    def test_parse_returns_tradelist_with_correct_fields(self, sample_lean_trades_json):
        """Parser returns TradeList with all fields mapped correctly."""
        pytest.skip("Result parser not implemented yet")

    def test_symbol_normalized_gc_02_24_to_gc(self, sample_lean_trades_json):
        """Symbol 'GC 02-24' normalized to 'GC'."""
        pytest.skip("Result parser not implemented yet")

    def test_direction_mapped_long_short(self, sample_lean_trades_json):
        """Direction 1 → 'long', -1 → 'short'."""
        pytest.skip("Result parser not implemented yet")

    def test_tradelist_compatible_with_quant_dash(self, sample_lean_trades_json):
        """Resulting TradeList works with Quant Dash correlation, Monte Carlo, etc."""
        pytest.skip("Result parser not implemented yet")


class TestMetricsExtraction:
    """Test extraction of summary metrics from LEAN results.json."""

    @pytest.fixture
    def sample_lean_results_json(self, tmp_path):
        """Create sample LEAN results.json."""
        results = {
            "Statistics": {
                "Total Trades": 2,
                "Average Win": 1000.0,
                "Average Loss": -500.0,
                "Win Rate": 0.5,
                "Profit-Loss Ratio": 2.0,
                "Sharpe Ratio": 1.5,
                "Sortino Ratio": 2.1,
                "Maximum Drawdown": 0.08,
                "Total Profit": 1852.0,
                "Total Fees": 15.0
            },
            "Charts": {
                "Strategy Equity": {
                    "Series": {
                        "Equity": {
                            "Values": [
                                {"x": 1704182400, "y": 100000},
                                {"x": 1704268800, "y": 101852}
                            ]
                        }
                    }
                }
            }
        }
        json_path = tmp_path / "results.json"
        json_path.write_text(json.dumps(results))
        return json_path

    def test_extracts_sharpe_drawdown_profit_factor(self, sample_lean_results_json):
        """Key metrics extracted and returned in LeanBacktestResult.metrics."""
        pytest.skip("Metrics extraction not implemented yet")

    def test_equity_curve_extracted_as_float_list(self, sample_lean_results_json):
        """Equity curve parsed to list[float] for Quant Dash."""
        pytest.skip("Metrics extraction not implemented yet")