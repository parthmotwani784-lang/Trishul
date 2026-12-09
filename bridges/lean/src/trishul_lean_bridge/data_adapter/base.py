"""Base classes for LEAN custom data adapters."""

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Iterator
import pandas as pd


class LeanCustomData(ABC):
    """
    Base class for LEAN custom data adapters.

    Subclasses must implement:
    - get_source(): Return the data source path
    - reader(): Yield TradeBar/QuoteBar objects from the data

    This mirrors QuantConnect's PythonData interface.
    """

    def __init__(self, symbol: str, data_path: Path):
        self.symbol = symbol
        self.data_path = Path(data_path)
        self._data: pd.DataFrame | None = None

    @abstractmethod
    def get_source(self) -> str:
        """Return the data source identifier for LEAN."""
        pass

    @abstractmethod
    def reader(self) -> Iterator[dict]:
        """
        Yield data bars as dictionaries.

        Each dict should have:
        - time: pd.Timestamp (UTC)
        - open: float
        - high: float
        - low: float
        - close: float
        - volume: float
        - open_interest: float (optional, for futures)
        """
        pass

    def load_data(self) -> pd.DataFrame:
        """Load and cache data. Override for custom loading logic."""
        if self._data is not None:
            return self._data

        if not self.data_path.exists():
            raise FileNotFoundError(f"Data path not found: {self.data_path}")

        # Default: assume CSV with Date,Time,Open,High,Low,Close,Volume columns
        # Subclasses should override for specific formats
        self._data = pd.read_csv(self.data_path)
        return self._data

    def validate_data(self, df: pd.DataFrame) -> pd.DataFrame:
        """Validate and normalize data columns."""
        required = {"open", "high", "low", "close", "volume"}
        cols_lower = {c.lower() for c in df.columns}
        missing = required - cols_lower
        if missing:
            raise ValueError(f"Missing required columns: {missing}")

        # Normalize column names
        rename_map = {}
        for col in df.columns:
            cl = col.lower()
            if cl in {"open", "high", "low", "close", "volume", "openinterest", "open_interest"}:
                rename_map[col] = cl
        df = df.rename(columns=rename_map)

        # Ensure numeric
        for col in ["open", "high", "low", "close", "volume"]:
            df[col] = pd.to_numeric(df[col], errors="coerce")

        # Drop NaN
        df = df.dropna(subset=["open", "high", "low", "close", "volume"])

        return df


class TimeframeResampler:
    """Utility to resample tick/second data to higher timeframes."""

    @staticmethod
    def resample_to_timeframe(
        df: pd.DataFrame,
        timeframe: str,
        timestamp_col: str = "datetime",
    ) -> pd.DataFrame:
        """
        Resample OHLCV data to target timeframe.

        Args:
            df: DataFrame with datetime index and OHLCV columns
            timeframe: Pandas offset string ('1T', '5T', '1H', '1D', etc.)
            timestamp_col: Name of datetime column

        Returns:
            Resampled DataFrame with OHLCV
        """
        if timestamp_col not in df.columns:
            raise ValueError(f"Timestamp column '{timestamp_col}' not found")

        df = df.copy()
        df[timestamp_col] = pd.to_datetime(df[timestamp_col], utc=True)
        df = df.set_index(timestamp_col).sort_index()

        ohlcv = {
            "open": "first",
            "high": "max",
            "low": "min",
            "close": "last",
            "volume": "sum",
        }
        if "open_interest" in df.columns:
            ohlcv["open_interest"] = "last"

        resampled = df.resample(timeframe).agg(ohlcv).dropna(subset=["open"])
        return resampled.reset_index()