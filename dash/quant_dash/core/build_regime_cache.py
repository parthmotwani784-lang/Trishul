"""
Offline Regime Cache Builder
Processes historical parquet data into MFE/MAE regime distributions for Monte Carlo simulation.
Based on tradesdontlie/prop-firm-monte-carlo build_regime_cache.py pattern.
"""

import json
import numpy as np
import pandas as pd
from pathlib import Path
from dataclasses import dataclass, asdict
from typing import Dict, List, Optional, Tuple
from collections import defaultdict
import logging
import argparse
from datetime import datetime, time
import warnings

warnings.filterwarnings("ignore")
logger = logging.getLogger(__name__)


class VolatilityRegime:
    LOW = "Low"
    NORMAL = "Normal"
    HIGH = "High"
    EXTREME = "Extreme"
    ALL = [LOW, NORMAL, HIGH, EXTREME]


@dataclass
class RegimeConfig:
    """Configuration for regime classification"""
    atr_window: int = 20
    atr_thresholds: Dict[str, float] = None  # multiples of median ATR

    def __post_init__(self):
        if self.atr_thresholds is None:
            # Default thresholds as multiples of median ATR
            self.atr_thresholds = {
                "Low": 0.5,
                "Normal": 1.0,
                "High": 2.0,
                "Extreme": 3.0
            }


@dataclass
class AssetTimeframeData:
    """Processed data for one asset/timeframe"""
    asset: str
    timeframe: str
    regime_frequencies: Dict[str, float]
    mfe_percentiles: Dict[str, Dict[int, float]]
    mae_percentiles: Dict[str, Dict[int, float]]
    hit_probabilities: Dict[str, Dict[str, float]]
    num_bars: int
    num_trades: int
    date_range: Tuple[str, str]


class RegimeCacheBuilder:
    """
    Builds regime cache from historical OHLCV data.

    For each asset/timeframe:
    1. Compute ATR and classify each bar into volatility regime
    2. Simulate trades at each bar (long/short at open, exit at MFE/MAE)
    3. Compute MFE/MAE distributions per regime
    4. Compute hit probabilities for various stop/target levels
    """

    # Standard stop/target levels to compute hit probabilities for
    STOP_LEVELS = [5, 10, 15, 20, 25, 30, 40, 50, 60, 80, 100, 150, 200]
    TARGET_LEVELS = [5, 10, 15, 20, 25, 30, 40, 50, 60, 80, 100, 150, 200]
    PERCENTILES = [1, 5, 10, 25, 50, 75, 90, 95, 99]

    # RTH session hours (UTC)
    SESSIONS = {
        "NQ": (13, 20), "ES": (13, 20), "YM": (13, 20), "RTY": (13, 20),  # 09:30-16:00 CT
        "GC": (13, 18), "SI": (13, 18),  # 08:20-13:30 ET
        "CL": (13, 19),  # 09:00-14:30 ET
        "ZB": (13, 19), "ZN": (13, 19),  # 08:00-14:00 CT
        "6E": (13, 20), "6J": (13, 20), "6A": (13, 20), "6B": (13, 20), "6C": (13, 20),
    }

    def __init__(
        self,
        data_dir: Path,
        output_path: Path,
        assets: Optional[List[str]] = None,
        timeframes: Optional[List[str]] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        regime_config: Optional[RegimeConfig] = None,
        rth_only: bool = True
    ):
        self.data_dir = Path(data_dir)
        self.output_path = Path(output_path)
        self.assets = assets or ["NQ", "ES", "YM", "RTY", "GC", "SI", "CL", "ZB", "ZN", "6E", "6J"]
        self.timeframes = timeframes or ["1min", "5min", "15min", "30min", "1h", "4h", "1d"]
        self.start_date = pd.Timestamp(start_date) if start_date else None
        self.end_date = pd.Timestamp(end_date) if end_date else None
        self.regime_config = regime_config or RegimeConfig()
        self.rth_only = rth_only

        self.output_path.parent.mkdir(parents=True, exist_ok=True)

    def _find_parquet_files(self, asset: str, timeframe: str) -> List[Path]:
        """Find parquet files for asset/timeframe"""
        # Expected structure: data_dir/asset/timeframe/*.parquet
        pattern = f"{asset}/{timeframe}/*.parquet"
        files = list(self.data_dir.glob(pattern))

        if not files:
            # Try alternative: data_dir/{asset}_{timeframe}.parquet
            alt_pattern = f"{asset}_{timeframe}.parquet"
            files = list(self.data_dir.glob(alt_pattern))

        if not files:
            # Try: data_dir/{asset}/{timeframe}.parquet
            alt_pattern2 = f"{asset}/{timeframe}.parquet"
            files = list(self.data_dir.glob(alt_pattern2))

        return sorted(files)

    def _load_data(self, asset: str, timeframe: str) -> pd.DataFrame:
        """Load and concatenate parquet files"""
        files = self._find_parquet_files(asset, timeframe)

        if not files:
            logger.warning(f"No data files found for {asset} {timeframe}")
            return pd.DataFrame()

        dfs = []
        for f in files:
            try:
                df = pd.read_parquet(f)
                dfs.append(df)
            except Exception as e:
                logger.error(f"Failed to load {f}: {e}")

        if not dfs:
            return pd.DataFrame()

        df = pd.concat(dfs, ignore_index=True)

        # Standardize column names
        df.columns = [c.lower() for c in df.columns]

        # Ensure datetime index
        if "timestamp" in df.columns:
            df["timestamp"] = pd.to_datetime(df["timestamp"])
            df = df.set_index("timestamp")
        elif "datetime" in df.columns:
            df["datetime"] = pd.to_datetime(df["datetime"])
            df = df.set_index("datetime")
        elif not isinstance(df.index, pd.DatetimeIndex):
            logger.warning(f"No datetime index for {asset} {timeframe}")
            return pd.DataFrame()

        df = df.sort_index()

        # Filter date range
        if self.start_date:
            df = df[df.index >= self.start_date]
        if self.end_date:
            df = df[df.index <= self.end_date]

        # RTH filter
        if self.rth_only and asset in self.SESSIONS:
            session_start, session_end = self.SESSIONS[asset]
            df = df[df.index.hour.between(session_start, session_end - 1)]

        # Ensure required columns
        required = ["open", "high", "low", "close"]
        for col in required:
            if col not in df.columns:
                logger.error(f"Missing required column: {col}")
                return pd.DataFrame()

        return df

    def _compute_atr(self, df: pd.DataFrame, window: int) -> pd.Series:
        """Compute ATR (Average True Range)"""
        high = df["high"]
        low = df["low"]
        close = df["close"]

        tr1 = high - low
        tr2 = (high - close.shift(1)).abs()
        tr3 = (low - close.shift(1)).abs()

        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        atr = tr.rolling(window=window, min_periods=window).mean()

        return atr

    def _classify_regimes(self, df: pd.DataFrame) -> pd.Series:
        """Classify each bar into volatility regime based on ATR"""
        atr = self._compute_atr(df, self.regime_config.atr_window)
        median_atr = atr.median()

        if median_atr == 0 or pd.isna(median_atr):
            return pd.Series(VolatilityRegime.NORMAL, index=df.index)

        atr_ratio = atr / median_atr

        regimes = pd.Series(VolatilityRegime.NORMAL, index=df.index)
        regimes[atr_ratio < self.regime_config.atr_thresholds["Low"]] = VolatilityRegime.LOW
        regimes[(atr_ratio >= self.regime_config.atr_thresholds["Low"]) &
                (atr_ratio < self.regime_config.atr_thresholds["Normal"])] = VolatilityRegime.NORMAL
        regimes[(atr_ratio >= self.regime_config.atr_thresholds["Normal"]) &
                (atr_ratio < self.regime_config.atr_thresholds["High"])] = VolatilityRegime.HIGH
        regimes[atr_ratio >= self.regime_config.atr_thresholds["High"]] = VolatilityRegime.EXTREME

        return regimes

    def _simulate_trades_at_bar(
        self,
        df: pd.DataFrame,
        idx: int,
        max_lookforward: int = 100
    ) -> List[Dict]:
        """
        Simulate all possible trades entry at bar idx.
        Returns list of trade outcomes with MFE/MAE in ticks.
        """
        if idx >= len(df) - 1:
            return []

        entry_price = df.iloc[idx]["open"]
        entry_time = df.index[idx]

        trades = []

        # Long trade
        lookforward = df.iloc[idx + 1: min(idx + 1 + max_lookforward, len(df))]
        if len(lookforward) > 0:
            high = lookforward["high"].max()
            low = lookforward["low"].min()
            close = lookforward["close"].iloc[-1]

            mfe_ticks = (high - entry_price) / (entry_price * 0.0001)  # Approximate ticks
            mae_ticks = (entry_price - low) / (entry_price * 0.0001)

            trades.append({
                "direction": "long",
                "entry_time": entry_time,
                "mfe_ticks": mfe_ticks,
                "mae_ticks": mae_ticks,
                "exit_price": close
            })

        # Short trade
        if len(lookforward) > 0:
            high = lookforward["high"].max()
            low = lookforward["low"].min()
            close = lookforward["close"].iloc[-1]

            mfe_ticks = (entry_price - low) / (entry_price * 0.0001)
            mae_ticks = (high - entry_price) / (entry_price * 0.0001)

            trades.append({
                "direction": "short",
                "entry_time": entry_time,
                "mfe_ticks": mfe_ticks,
                "mae_ticks": mae_ticks,
                "exit_price": close
            })

        return trades

    def _compute_percentiles(self, values: List[float]) -> Dict[int, float]:
        """Compute percentiles from values"""
        if not values:
            return {p: 0.0 for p in self.PERCENTILES}

        arr = np.array(values)
        arr = arr[~np.isnan(arr)]

        if len(arr) == 0:
            return {p: 0.0 for p in self.PERCENTILES}

        return {p: float(np.percentile(arr, p)) for p in self.PERCENTILES}

    def _compute_hit_probabilities(
        self,
        trades: List[Dict],
        stop_levels: List[int],
        target_levels: List[int]
    ) -> Dict[str, float]:
        """Compute hit probabilities for stop/target levels"""
        if not trades:
            return {}

        results = {}

        for sl in stop_levels:
            hit = sum(1 for t in trades if t["mae_ticks"] >= sl)
            results[f"sl_{sl}"] = hit / len(trades)

        for tp in target_levels:
            hit = sum(1 for t in trades if t["mfe_ticks"] >= tp)
            results[f"tp_{tp}"] = hit / len(trades)

        return results

    def process_asset_timeframe(self, asset: str, timeframe: str) -> Optional[AssetTimeframeData]:
        """Process single asset/timeframe combination"""
        logger.info(f"Processing {asset} {timeframe}...")

        df = self._load_data(asset, timeframe)

        if df.empty:
            logger.warning(f"No data for {asset} {timeframe}")
            return None

        logger.info(f"  Loaded {len(df)} bars from {df.index[0]} to {df.index[-1]}")

        # Classify regimes
        regimes = self._classify_regimes(df)

        # Collect trades per regime
        regime_trades = defaultdict(list)
        max_lookforward = self._get_max_lookforward(timeframe)

        # Sample bars for efficiency (process every Nth bar)
        sample_step = max(1, len(df) // 10000)  # Max ~10k samples

        for i in range(0, len(df) - 1, sample_step):
            regime = regimes.iloc[i]
            if pd.isna(regime):
                continue

            trades = self._simulate_trades_at_bar(df, i, max_lookforward)
            for t in trades:
                t["regime"] = regime
                regime_trades[regime].append(t)

        # Compute statistics per regime
        mfe_percentiles = {}
        mae_percentiles = {}
        hit_probabilities = {}
        regime_frequencies = {}

        total_trades = sum(len(t) for t in regime_trades.values())

        for regime in VolatilityRegime.ALL:
            trades = regime_trades.get(regime, [])
            regime_frequencies[regime] = len(trades) / total_trades if total_trades > 0 else 0

            if trades:
                mfe_vals = [t["mfe_ticks"] for t in trades]
                mae_vals = [t["mae_ticks"] for t in trades]

                mfe_percentiles[regime] = self._compute_percentiles(mfe_vals)
                mae_percentiles[regime] = self._compute_percentiles(mae_vals)
                hit_probabilities[regime] = self._compute_hit_probabilities(
                    trades, self.STOP_LEVELS, self.TARGET_LEVELS
                )
            else:
                mfe_percentiles[regime] = {p: 0.0 for p in self.PERCENTILES}
                mae_percentiles[regime] = {p: 0.0 for p in self.PERCENTILES}
                hit_probabilities[regime] = {}

        return AssetTimeframeData(
            asset=asset,
            timeframe=timeframe,
            regime_frequencies=regime_frequencies,
            mfe_percentiles=mfe_percentiles,
            mae_percentiles=mae_percentiles,
            hit_probabilities=hit_probabilities,
            num_bars=len(df),
            num_trades=total_trades,
            date_range=(str(df.index[0]), str(df.index[-1]))
        )

    def _get_max_lookforward(self, timeframe: str) -> int:
        """Max bars to look forward for trade simulation"""
        mapping = {
            "1min": 390,   # Full day
            "5min": 78,    # Full day
            "15min": 26,   # Full day
            "30min": 13,   # Full day
            "1h": 7,       # Full day
            "4h": 2,       # Full day
            "1d": 1,       # Next day
        }
        return mapping.get(timeframe, 100)

    def build(self) -> Dict:
        """Build complete regime cache"""
        logger.info(f"Building regime cache for {len(self.assets)} assets x {len(self.timeframes)} timeframes")

        cache = {
            "metadata": {
                "created": datetime.now().isoformat(),
                "assets": self.assets,
                "timeframes": self.timeframes,
                "start_date": str(self.start_date) if self.start_date else None,
                "end_date": str(self.end_date) if self.end_date else None,
                "regime_config": asdict(self.regime_config),
                "rth_only": self.rth_only,
                "stop_levels": self.STOP_LEVELS,
                "target_levels": self.TARGET_LEVELS,
                "percentiles": self.PERCENTILES,
            },
            "assets": {}
        }

        total_processed = 0

        for asset in self.assets:
            for timeframe in self.timeframes:
                data = self.process_asset_timeframe(asset, timeframe)

                if data:
                    key = f"{asset}_{timeframe}"
                    cache["assets"][key] = {
                        "asset": data.asset,
                        "timeframe": data.timeframe,
                        "num_bars": data.num_bars,
                        "num_trades": data.num_trades,
                        "date_range": data.date_range,
                        "regime_frequencies": data.regime_frequencies,
                        "regimes": {}
                    }

                    for regime in VolatilityRegime.ALL:
                        cache["assets"][key]["regimes"][regime] = {
                            "mfe_percentiles": data.mfe_percentiles.get(regime, {}),
                            "mae_percentiles": data.mae_percentiles.get(regime, {}),
                            "hit_probabilities": data.hit_probabilities.get(regime, {})
                        }

                    total_processed += 1
                    logger.info(f"  ✓ {asset} {timeframe}: {data.num_bars} bars, {data.num_trades} trades")

        logger.info(f"Cache built: {total_processed} asset/timeframe combinations")

        # Save
        with open(self.output_path, "w") as f:
            json.dump(cache, f, indent=2)

        logger.info(f"Saved to {self.output_path}")

        return cache


def main():
    parser = argparse.ArgumentParser(description="Build Regime Cache from Parquet Data")
    parser.add_argument("--data-dir", required=True, help="Directory with parquet files")
    parser.add_argument("--output", default="~/.trishul/regime_cache.json", help="Output cache path")
    parser.add_argument("--assets", default="NQ,ES,YM,RTY,GC,SI,CL,ZB,ZN,6E,6J", help="Comma-separated assets")
    parser.add_argument("--timeframes", default="1min,5min,15min,30min,1h,4h,1d", help="Comma-separated timeframes")
    parser.add_argument("--start-date", help="Start date (YYYY-MM-DD)")
    parser.add_argument("--end-date", help="End date (YYYY-MM-DD)")
    parser.add_argument("--atr-window", type=int, default=20, help="ATR window for regime classification")
    parser.add_argument("--no-rth", action="store_true", help="Include all hours (not just RTH)")

    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s"
    )

    builder = RegimeCacheBuilder(
        data_dir=Path(args.data_dir),
        output_path=Path(args.output).expanduser(),
        assets=[a.strip() for a in args.assets.split(",")],
        timeframes=[t.strip() for t in args.timeframes.split(",")],
        start_date=args.start_date,
        end_date=args.end_date,
        regime_config=RegimeConfig(atr_window=args.atr_window),
        rth_only=not args.no_rth
    )

    builder.build()


if __name__ == "__main__":
    main()