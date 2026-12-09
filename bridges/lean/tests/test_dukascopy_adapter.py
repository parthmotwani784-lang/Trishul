"""Tests for Dukascopy custom data adapter."""

import pytest
import pandas as pd
from pathlib import Path


class TestDukascopyAdapter:
    """Test DukascopyCustomData reads tick CSV and emits TradeBars."""

    @pytest.fixture
    def sample_dukascopy_csv(self, tmp_path):
        """Create sample Dukascopy tick CSV."""
        csv_path = tmp_path / "GC_ticks.csv"
        # Dukascopy format: Date,Time,Open,High,Low,Close,Volume
        data = """Date,Time,Open,High,Low,Close,Volume
2024.01.02,17:00:00.000,2040.10,2040.50,2039.80,2040.20,100
2024.01.02,17:00:01.000,2040.20,2040.60,2039.90,2040.30,150
2024.01.02,17:00:02.000,2040.30,2040.70,2040.00,2040.40,200
"""
        csv_path.write_text(data)
        return csv_path

    def test_adapter_reads_csv_and_emits_tradebars(self, sample_dukascopy_csv):
        """DukascopyCustomData.Reader() yields TradeBar objects."""
        pytest.skip("DukascopyCustomData not implemented yet")

    def test_adapter_resamples_to_minute(self, sample_dukascopy_csv):
        """Tick data correctly aggregated to minute bars."""
        pytest.skip("DukascopyCustomData not implemented yet")

    def test_adapter_handles_missing_data_gracefully(self):
        """Missing timestamps don't crash; gaps handled per LEAN convention."""
        pytest.skip("DukascopyCustomData not implemented yet")


class TestNT8ExportAdapter:
    """Test NT8 export adapter for native futures."""

    @pytest.fixture
    def sample_nt8_export(self, tmp_path):
        """Create sample NT8 export (continuous contract)."""
        csv_path = tmp_path / "ES_continuous.csv"
        data = """Date,Time,Open,High,Low,Close,Volume,OpenInterest
2024.01.02,09:30:00,4500.00,4510.00,4495.00,4505.00,10000,50000
2024.01.02,09:31:00,4505.00,4515.00,4500.00,4510.00,8000,51000
"""
        csv_path.write_text(data)
        return csv_path

    def test_adapter_stitches_continuous_contract(self, sample_nt8_export):
        """Multiple contract files stitched with back-adjustment."""
        pytest.skip("NT8ExportCustomData not implemented yet")