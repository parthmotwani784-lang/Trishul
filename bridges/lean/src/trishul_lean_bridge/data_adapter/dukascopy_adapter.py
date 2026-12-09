"""Dukascopy tick data adapter for LEAN."""

import glob
from pathlib import Path
from typing import Iterator
import pandas as pd

from .base import LeanCustomData, TimeframeResampler


class DukascopyCustomData(LeanCustomData):
    """
    Custom data adapter for Dukascopy tick/CSV data.

    Expected CSV format (Dukascopy standard):
    Date,Time,Open,High,Low,Close,Volume
    2024.01.02,17:00:00.000,2040.10,2040.50,2039.80,2040.20,100

    Or with separate Date/Time columns combined to datetime.
    """

    def __init__(
        self,
        symbol: str,
        data_path: Path,
        timeframe: str = "tick",  # "tick", "1S", "1T", "5T", "1H", "1D"
    ):
        super().__init__(symbol, data_path)
        self.timeframe = timeframe
        self._combined_data: pd.DataFrame | None = None

    def get_source(self) -> str:
        return f"dukascopy://{self.symbol}/{self.timeframe}"

    def load_data(self) -> pd.DataFrame:
        """Load and combine all CSV files in the data directory."""
        if self._combined_data is not None:
            return self._combined_data

        # Find all CSV files
        csv_files = sorted(glob.glob(str(self.data_path / "*.csv")))
        if not csv_files:
            raise FileNotFoundError(f"No CSV files found in {self.data_path}")

        dfs = []
        for csv_file in csv_files:
            try:
                df = pd.read_csv(csv_file)
                dfs.append(df)
            except Exception as e:
                # Skip corrupted files
                print(f"Warning: Failed to read {csv_file}: {e}")

        if not dfs:
            raise ValueError(f"No valid data files in {self.data_path}")

        combined = pd.concat(dfs, ignore_index=True)
        combined = self._parse_datetime(combined)
        combined = self.validate_data(combined)
        combined = combined.sort_values("datetime").reset_index(drop=True)

        self._combined_data = combined
        return combined

    def _parse_datetime(self, df: pd.DataFrame) -> pd.DataFrame:
        """Parse Dukascopy Date/Time columns into single datetime."""
        df = df.copy()

        # Handle different column name variations
        date_col = None
        time_col = None
        for col in df.columns:
            cl = col.lower()
            if cl == "date":
                date_col = col
            elif cl in {"time", "time_utc"}:
                time_col = col

        if date_col and time_col:
            # Dukascopy format: Date=2024.01.02, Time=17:00:00.000
            df["datetime"] = pd.to_datetime(
                df[date_col].astype(str) + " " + df[time_col].astype(str),
                format="%Y.%m.%d %H:%M:%S.%f",
                utc=True,
                errors="coerce",
            )
        elif "datetime" in df.columns:
            df["datetime"] = pd.to_datetime(df["datetime"], utc=True, errors="coerce")
        else:
            raise ValueError("No recognizable datetime columns found")

        return df.dropna(subset=["datetime"])

    def reader(self) -> Iterator[dict]:
        """Yield data bars at requested timeframe."""
        df = self.load_data()

        if self.timeframe == "tick":
            # Yield each row as a tick bar
            for _, row in df.iterrows():
                yield {
                    "time": row["datetime"],
                    "open": float(row["open"]),
                    "high": float(row["high"]),
                    "low": float(row["low"]),
                    "close": float(row["close"]),
                    "volume": float(row["volume"]),
                    "open_interest": float(row.get("open_interest", 0)),
                }
        else:
            # Resample to target timeframe
            resampled = TimeframeResampler.resample_to_timeframe(
                df, self.timeframe, timestamp_col="datetime"
            )
            for _, row in resampled.iterrows():
                yield {
                    "time": row["datetime"],
                    "open": float(row["open"]),
                    "high": float(row["high"]),
                    "low": float(row["low"]),
                    "close": float(row["close"]),
                    "volume": float(row["volume"]),
                    "open_interest": float(row.get("open_interest", 0)),
                }


def create_dukascopy_adapter(
    symbol: str,
    data_root: Path,
    data_path_template: str,
    timeframe: str = "tick",
) -> DukascopyCustomData:
    """Factory to create Dukascopy adapter from config."""
    data_path = data_root / data_path_template.format(symbol=symbol)
    data_path = data_path.parent  # Get directory from glob pattern
    return DukascopyCustomData(symbol, data_path, timeframe)