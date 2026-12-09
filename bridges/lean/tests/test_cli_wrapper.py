"""Tests for LEAN CLI wrapper."""

import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from pathlib import Path


class TestCLIWrapper:
    """Test lean backtest subprocess execution."""

    @pytest.mark.asyncio
    async def test_backtest_runs_and_returns_json(self, tmp_path):
        """lean backtest executes, produces results.json, returns parsed dict."""
        # TODO: Implement when cli_wrapper.py exists
        pytest.skip("cli_wrapper.py not implemented yet")

    @pytest.mark.asyncio
    async def test_backtest_timeout_raises(self):
        """Backtest exceeding timeout raises TimeoutError."""
        pytest.skip("cli_wrapper.py not implemented yet")

    @pytest.mark.asyncio
    async def test_backtest_compilation_error_returns_failure(self):
        """Compilation errors captured and returned as failure result."""
        pytest.skip("cli_wrapper.py not implemented yet")


class TestLeanEngineIntegration:
    """Integration tests for LeanEngine.backtest()."""

    @pytest.mark.asyncio
    async def test_breakout_strategy_on_gc_dukascopy(self):
        """Full pipeline: strategy → translate → backtest → parse → TradeList."""
        pytest.skip("LeanEngine not implemented yet")

    @pytest.mark.asyncio
    async def test_parameter_sweep_returns_results_for_all_variants(self):
        """parameter_sweep runs grid and returns list of results."""
        pytest.skip("LeanEngine not implemented yet")