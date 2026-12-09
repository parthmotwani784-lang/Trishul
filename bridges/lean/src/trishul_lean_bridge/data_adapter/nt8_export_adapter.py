"""NT8 export data adapter for LEAN (continuous contract futures)."""

import glob
from pathlib import Path
from typing import Iterator
import pandas as pd
import numpy as np

from .base import LeanCustomData, TimeframeResampler


class NT8ExportCustomData(LeanCustomData):
    """
    Custom data adapter for NT8 exported continuous contract data.

    NT8 Strategy Analyzer exports continuous contracts (back-adjusted).
    Expected CSV format:
    Date,Time,Open,High,Low,Close,Volume,OpenInterest
    2024.01.02,09:30:00,4500.00,4510.00,4495.00,4505.00,10000,50000

    If individual contract files exist, they need stitching with back-adjustment.
    """

    def __init__(
        self,
        symbol: str,
        data_path: Path,
        timeframe: str = "tick",
        continuous: bool = True,
    ):
        super().__init__(symbol, data_path)
        self.timeframe = timeframe
        self.continuous = continuous
        self._combined_data: pd.DataFrame | None = None

    def get_source(self) -> str:
        return f"nt8_export://{self.symbol}/{self.timeframe}"

    def load_data(self) -> pd.DataFrame:
        """Load and combine NT8 export files."""
        if self._combined_data is not None:
            return self._combined_data

        csv_files = sorted(glob.glob(str(self.data_path / "*.csv")))
        if not csv_files:
            raise FileNotFoundError(f"No CSV files found in {self.data_path}")

        if self.continuous and len(csv_files) == 1:
            # Single continuous contract file
            df = pd.read_csv(csv_files[0])
            df = self._parse_datetime(df)
            df = self.validate_data(df)
            df = df.sort_values("datetime").reset_index(drop=True)
            self._combined_data = df
            return df

        elif self.continuous and len(csv_files) > 1:
            # Multiple files - assume they're already continuous segments
            # Or need stitching (see _stitch_contracts)
            dfs = []
            for csv_file in csv_files:
                try:
                    df = pd.read_csv(csv_file)
                    df = self._parse_datetime(df)
                    dfs.append(df)
                except Exception as e:
                    print(f"Warning: Failed to read {csv_file}: {e}")

            if not dfs:
                raise ValueError(f"No valid data files in {self.data_path}")

            combined = pd.concat(dfs, ignore_index=True)
            combined = self.validate_data(combined)
            combined = combined.sort_values("datetime").reset_index(drop=True)

            # If contracts overlap, stitch them
            combined = self._stitch_contracts(combined)
            self._combined_data = combined
            return combined

        else:
            # Individual contracts - load first one for now
            # Full stitching would require contract metadata
            df = pd.read_csv(csv_files[0])
            df = self._parse_datetime(df)
            df = self.validate_data(df)
            df = df.sort_values("datetime").reset_index(drop=True)
            self._combined_data = df
            return df

    def _parse_datetime(self, df: pd.DataFrame) -> pd.DataFrame:
        """Parse NT8 Date/Time columns."""
        df = df.copy()

        date_col = None
        time_col = None
        for col in df.columns:
            cl = col.lower()
            if cl == "date":
                date_col = col
            elif cl in {"time", "time_utc"}:
                time_col = col

        if date_col and time_col:
            # NT8 format: Date=2024.01.02, Time=09:30:00
            df["datetime"] = pd.to_datetime(
                df[date_col].astype(str) + " " + df[time_col].astype(str),
                format="%Y.%m.%d %H:%M:%S",
                utc=True,
                errors="coerce",
            )
        elif "datetime" in df.columns:
            df["datetime"] = pd.to_datetime(df["datetime"], utc=True, errors="coerce")
        else:
            raise ValueError("No recognizable datetime columns found")

        return df.dropna(subset=["datetime"])

    def _stitch_contracts(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Stitch multiple contract segments with back-adjustment.

        Assumes data is sorted by datetime. Detects contract rolls by
        gaps in time or price discontinuities.
        """
        if len(df) < 2:
            return df

        df = df.copy()
        df = df.sort_values("datetime").reset_index(drop=True)

        # Detect potential roll points: large time gaps (>1 day) or price jumps
        time_diffs = df["datetime"].diff().dt.total_seconds()
        price_changes = df["close"].pct_change().abs()

        # Thresholds: >24h gap OR >5% price jump (adjustable)
        roll_mask = (time_diffs > 86400) | (price_changes > 0.05)
        roll_points = df.index[roll_mask].tolist()

        if not roll_points:
            return df

        # Back-adjust: shift earlier segments to align with later
        adjustment = 0.0
        result_segments = []
        prev_idx = 0

        for roll_idx in roll_points:
            segment = df.iloc[prev_idx:roll_idx].copy()
            if len(segment) > 0:
                # Apply accumulated adjustment
                for col in ["open", "high", "low", "close"]:
                    segment[col] = segment[col] + adjustment
                result_segments.append(segment)
            prev_idx = roll_idx

        # Last segment
        last_segment = df.iloc[prev_idx:].copy()
        for col in ["open", "high", "low", "close"]:
            last_segment[col] = last_segment[col] + adjustment
        result_segments.append(last_segment)

        return pd.concat(result_segments, ignore_index=True)

    def reader(self) -> Iterator[dict]:
        """Yield data bars at requested timeframe."""
        df = self.load_data()

        if self.timeframe == "tick":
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


def create_nt8_export_adapter(
    symbol: str,
    data_root: Path,
    data_path_template: str,
    timeframe: str = "tick",
    continuous: bool = True,
) -> NT8ExportCustomData:
    """Factory to create NT8 export adapter from config."""
    data_path = data_root / data_path_template.format(symbol=symbol)
    data_path = data_path.parent
    return NT8ExportCustomData(symbol, data_path, timeframe, continuous)