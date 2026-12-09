#!/usr/bin/env python3
"""
MT5 Data Converter — Convert MT5 .fxt (tick) and .hst (bar) files to Parquet.

MT5 Binary Formats:
- .fxt: Tick data (bid, ask, volume, time, flags)
- .hst: Bar data (OHLCV, time) per timeframe

This converter reads MT5 binary files and outputs Parquet for vectorized backtesting.
"""

import struct
import numpy as np
import pandas as pd
from pathlib import Path
from datetime import datetime, timezone
import sys

# MT5 .fxt tick format (60 bytes per tick)
# struct {
#     datetime time;        // 8 bytes - time in seconds since 1970
#     double bid;           // 8 bytes
#     double ask;           // 8 bytes
#     double last;          // 8 bytes
#     ulong volume;         // 8 bytes
#     int flags;            // 4 bytes
#     // padding to 60 bytes
# }

# MT5 .hst bar format (60 bytes per bar for build 600+)
# struct {
#     datetime time;        // 8 bytes - bar open time
#     double open;          // 8 bytes
#     double high;          // 8 bytes
#     double low;           // 8 bytes
#     double close;         // 8 bytes
#     long tick_volume;     // 8 bytes
#     int spread;           // 4 bytes
#     long real_volume;     // 8 bytes
#     // padding
# }


def read_fxt_ticks(filepath: Path) -> pd.DataFrame:
    """Read MT5 .fxt tick file."""
    ticks = []
    with open(filepath, 'rb') as f:
        # Skip header (first 148 bytes typically)
        header = f.read(148)

        while True:
            chunk = f.read(60)
            if len(chunk) < 60:
                break

            # Unpack: q d d d q i (time, bid, ask, last, volume, flags)
            # MT5 uses little-endian
            try:
                time_sec, bid, ask, last, volume, flags = struct.unpack('<qdddqi', chunk[:44])

                if volume == 0 and bid == 0 and ask == 0:
                    continue

                dt = datetime.fromtimestamp(time_sec, tz=timezone.utc)
                spread = (ask - bid) if ask > bid else 0

                ticks.append({
                    'datetime': dt,
                    'bid': bid,
                    'ask': ask,
                    'last': last,
                    'volume': volume,
                    'spread': spread,
                    'flags': flags
                })
            except struct.error:
                break

    df = pd.DataFrame(ticks)
    if len(df) > 0:
        df.set_index('datetime', inplace=True)
    return df


def read_hst_bars(filepath: Path, timeframe: str) -> pd.DataFrame:
    """Read MT5 .hst bar file (build 600+ format with 4-byte integer prices)."""
    bars = []
    with open(filepath, 'rb') as f:
        # Read header (first 148 bytes)
        header = f.read(148)

        # Extract digits from header (offset 80, 4 bytes, little-endian)
        digits = struct.unpack('<i', header[80:84])[0]
        mult = 10 ** digits

        # Format: time(q=8) + open(i=4) + high(i=4) + low(i=4) + close(i=4) +
        #         tick_vol(i=4) + spread(i=4) + real_vol(i=4) = 36 bytes
        # Prices stored as int * mult
        record_size = 36

        while True:
            chunk = f.read(record_size)
            if len(chunk) < record_size:
                break

            try:
                time_sec, open_i, high_i, low_i, close_i, tick_volume, spread, real_volume = struct.unpack('<qiiiiiii', chunk)

                # Skip empty records
                if tick_volume == 0 and open_i == 0 and high_i == 0 and low_i == 0 and close_i == 0:
                    continue

                dt = datetime.fromtimestamp(time_sec, tz=timezone.utc)

                # Convert prices from int * mult (read from header)
                open_ = open_i / float(mult)
                high = high_i / float(mult)
                low = low_i / float(mult)
                close = close_i / float(mult)

                # Spread is in points
                spread_pips = spread / float(mult)

                # Handle INT_MAX sentinel for volume
                if tick_volume == 2147483647:
                    tick_volume = 0
                if real_volume == 2147483647:
                    real_volume = 0

                bars.append({
                    'datetime': dt,
                    'open': open_,
                    'high': high,
                    'low': low,
                    'close': close,
                    'volume': tick_volume,
                    'spread': spread_pips,
                    'real_volume': real_volume
                })
            except struct.error:
                break

    df = pd.DataFrame(bars)
    if len(df) > 0:
        df.set_index('datetime', inplace=True)
        df.attrs['timeframe'] = timeframe
    return df


def resample_ticks_to_bars(ticks_df: pd.DataFrame, timeframe: str) -> pd.DataFrame:
    """Resample tick data to OHLCV bars."""
    # Map timeframe string to pandas offset
    tf_map = {
        'M1': '1min', 'M5': '5min', 'M15': '15min', 'M30': '30min',
        'H1': '1H', 'H4': '4H', 'D1': '1D'
    }
    freq = tf_map.get(timeframe, '15min')

    # Use bid price for OHLC
    ohlc = ticks_df['bid'].resample(freq).ohlc()
    volume = ticks_df['volume'].resample(freq).sum()
    spread = ticks_df['spread'].resample(freq).mean()

    df = pd.concat([ohlc, volume, spread], axis=1)
    df.columns = ['open', 'high', 'low', 'close', 'volume', 'spread']
    df.attrs['timeframe'] = timeframe

    # Drop empty bars
    df = df.dropna(subset=['open'])
    return df


def convert_mt5_data(
    symbol: str,
    timeframe: str,
    mt5_base_path: Path,
    output_dir: Path
) -> Path:
    """
    Convert MT5 .fxt/.hst files to Parquet.

    Priority:
    1. Try .hst file for exact timeframe
    2. Fall back to .fxt tick data and resample
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"{symbol}_{timeframe}.parquet"

    # Try .hst file first
    tf_suffix_map = {
        'M1': '1', 'M5': '5', 'M15': '15', 'M30': '30',
        'H1': '60', 'H4': '240', 'D1': '1440'
    }
    tf_suffix = tf_suffix_map.get(timeframe)

    hst_file = mt5_base_path / symbol / f"{symbol}{tf_suffix}.hst"
    fxt_file = mt5_base_path / symbol / f"{symbol}.fxt"

    df = None

    if hst_file.exists():
        print(f"Reading {hst_file}...")
        df = read_hst_bars(hst_file, timeframe)
        print(f"  Loaded {len(df)} bars from .hst")
    elif fxt_file.exists():
        print(f"Reading {fxt_file} and resampling to {timeframe}...")
        ticks = read_fxt_ticks(fxt_file)
        print(f"  Loaded {len(ticks)} ticks")
        df = resample_ticks_to_bars(ticks, timeframe)
        print(f"  Resampled to {len(df)} bars")
    else:
        raise FileNotFoundError(f"No data files found for {symbol} at {mt5_base_path}")

    if df is not None and len(df) > 0:
        df.to_parquet(output_path)
        print(f"Saved to {output_path}")
        print(f"  Date range: {df.index[0]} to {df.index[-1]}")
        print(f"  Bars: {len(df)}")
    else:
        raise ValueError("No data loaded")

    return output_path


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Convert MT5 .fxt/.hst to Parquet")
    parser.add_argument('--symbol', required=True, help='Symbol (e.g., EURUSD)')
    parser.add_argument('--timeframe', required=True, help='Timeframe (M1, M5, M15, M30, H1, H4, D1)')
    parser.add_argument('--mt5-base', default=r"c:\Users\motwa\Downloads\Trishul\data\tick\mt5_bases\Custom",
                        help='MT5 Custom data folder')
    parser.add_argument('--output-dir', default=r"c:\Users\motwa\Downloads\Trishul\data\tick\parquet",
                        help='Output directory for Parquet files')

    args = parser.parse_args()

    mt5_base = Path(args.mt5_base)
    output_dir = Path(args.output_dir)

    convert_mt5_data(args.symbol, args.timeframe, mt5_base, output_dir)