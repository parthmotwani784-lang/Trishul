#!/usr/bin/env python3
"""
Convert Dukascopy CSV.gz (from dukascopy-node) → MT5 .hst → Parquet.

Works with output from download_all_dukascopy.py:
- MARKET_DATA/normalized/{SYMBOL}_M1_DUKASCOPY.csv.gz  (assembled full history)
- MARKET_DATA/_yearly_parts/{SYMBOL}/*.csv.gz          (resumable yearly chunks)

Output: data/tick/parquet/{SYMBOL}_{TF}.parquet for vectorized backtester.
"""

import gzip
import pandas as pd
import numpy as np
from pathlib import Path
from datetime import datetime, timezone
import struct
import argparse
import sys

sys.path.insert(0, r"c:\Users\motwa\Downloads\Trishul")
from dash.quant_dash.backtester.mt5_data_converter import convert_mt5_data


# ─── Dukascopy CSV.gz → MT5 .hst ───

TF_SECONDS = {
    'M1': 60, 'M5': 300, 'M15': 900, 'M30': 1800,
    'H1': 3600, 'H4': 14400, 'D1': 86400
}

TF_SUFFIX = {
    'M1': '1', 'M5': '5', 'M15': '15', 'M30': '30',
    'H1': '60', 'H4': '240', 'D1': '1440'
}

DIGITS = {
    'JPY': 3, 'XAU': 2, 'XAG': 3, 'COPPER': 4,
    'PLATINUM': 2, 'WTI': 3, 'BRENT': 3, 'NATGAS': 3,
    'DEFAULT': 5
}


def get_digits(symbol: str) -> int:
    for key, val in DIGITS.items():
        if key in symbol.upper():
            return val
    return DIGITS['DEFAULT']


def read_dukascopy_csv(csv_path: Path) -> pd.DataFrame:
    """Read Dukascopy CSV.gz (time,open,high,low,close,volume)."""
    if csv_path.suffix == '.gz':
        df = pd.read_csv(csv_path, compression='gzip')
    else:
        df = pd.read_csv(csv_path)

    # Ensure UTC datetime index
    df['time'] = pd.to_datetime(df['time'], utc=True)
    df.set_index('time', inplace=True)
    df.sort_index(inplace=True)

    # Validate
    required = ['open', 'high', 'low', 'close', 'volume']
    for col in required:
        if col not in df.columns:
            raise ValueError(f"Missing column: {col}")

    return df[required].copy()


def resample_to_timeframe(df: pd.DataFrame, timeframe: str) -> pd.DataFrame:
    """Resample M1 data to target timeframe."""
    freq = TF_SECONDS[timeframe]
    rule = f'{freq}s'

    ohlc = df['open'].resample(rule).ohlc()
    volume = df['volume'].resample(rule).sum()

    result = pd.concat([ohlc, volume], axis=1)
    result.columns = ['open', 'high', 'low', 'close', 'volume']
    result = result.dropna(subset=['open'])
    return result


def write_hst_bars(
    df: pd.DataFrame,
    symbol: str,
    timeframe: str,
    output_dir: Path
) -> Path:
    """Write bars to MT5 .hst format (build 600+) - vectorized for speed."""
    digits = get_digits(symbol)
    mult = 10 ** digits

    tf_suffix = TF_SUFFIX[timeframe]
    tf_enum = {'M1': 1, 'M5': 5, 'M15': 15, 'M30': 30, 'H1': 60, 'H4': 240, 'D1': 1440}[timeframe]

    hst_path = output_dir / symbol / f"{symbol}{tf_suffix}.hst"
    hst_path.parent.mkdir(parents=True, exist_ok=True)

    # MT5 HST header (148 bytes)
    header = bytearray(148)
    copyright_str = b"Copyright 2024, Trishul\0"
    header[:len(copyright_str)] = copyright_str

    symbol_bytes = symbol.encode('ascii')[:11] + b'\0'
    header[64:76] = symbol_bytes.ljust(12, b'\0')

    struct.pack_into('<i', header, 76, tf_enum)   # timeframe
    struct.pack_into('<i', header, 80, digits)     # digits
    struct.pack_into('<i', header, 84, 0)          # spread (placeholder)

    # Vectorized conversion - avoid iterrows()
    # Handle both ns and us resolution (pandas 3.x may use us)
    ts_ns = df.index.astype('int64')
    # Heuristic: if values are ~1e18, it's ns; if ~1e15, it's us
    if ts_ns.max() > 1e17:
        timestamps = ts_ns // 10**9  # nanoseconds to seconds
    else:
        timestamps = ts_ns // 10**6  # microseconds to seconds
    open_i = (df['open'].values * mult).astype('int32')
    high_i = (df['high'].values * mult).astype('int32')
    low_i = (df['low'].values * mult).astype('int32')
    close_i = (df['close'].values * mult).astype('int32')
    volume = (df['volume'].values * 1000).astype('int32')  # Convert thousands to micro-lots
    spread = np.zeros(len(df), dtype='int32')

    with open(hst_path, 'wb') as f:
        f.write(header)
        # Pack all records at once using numpy structured array
        dt = np.dtype([('time', '<i8'), ('open', '<i4'), ('high', '<i4'), ('low', '<i4'),
                       ('close', '<i4'), ('volume', '<i4'), ('spread', '<i4'), ('real_volume', '<i4')])
        records = np.empty(len(df), dtype=dt)
        records['time'] = timestamps
        records['open'] = open_i
        records['high'] = high_i
        records['low'] = low_i
        records['close'] = close_i
        records['volume'] = volume
        records['spread'] = spread
        records['real_volume'] = volume
        f.write(records.tobytes())

    return hst_path


def process_symbol(
    symbol: str,
    source_dir: Path,
    mt5_bases_dir: Path,
    parquet_dir: Path,
    timeframes: list[str] = None
):
    """Process one symbol: CSV.gz → .hst → Parquet for all timeframes."""
    if timeframes is None:
        timeframes = ['M1', 'M5', 'M15', 'M30', 'H1', 'H4', 'D1']

    # Find source file (prefer assembled normalized, fallback to yearly parts)
    normalized_file = source_dir / 'normalized' / f"{symbol}_M1_DUKASCOPY.csv.gz"
    yearly_dir = source_dir / '_yearly_parts' / symbol

    if normalized_file.exists():
        print(f"  Reading assembled file: {normalized_file}")
        df_m1 = read_dukascopy_csv(normalized_file)
    elif yearly_dir.exists():
        print(f"  Assembling from yearly parts: {yearly_dir}")
        parts = sorted(yearly_dir.glob('*.csv.gz'))
        dfs = []
        for part in parts:
            if part.suffix == '.empty' or part.name.endswith('.empty'):
                continue
            try:
                dfs.append(read_dukascopy_csv(part))
            except Exception as e:
                print(f"    Warning: Failed to read {part}: {e}")
        if not dfs:
            raise ValueError(f"No valid data parts for {symbol}")
        df_m1 = pd.concat(dfs).sort_index()
        df_m1 = df_m1[~df_m1.index.duplicated(keep='last')]
    else:
        raise FileNotFoundError(f"No data found for {symbol} in {source_dir}")

    print(f"  Loaded {len(df_m1)} M1 bars ({df_m1.index[0]} to {df_m1.index[-1]})")

    # Process each timeframe
    for tf in timeframes:
        print(f"  Converting to {tf}...")
        df_tf = resample_to_timeframe(df_m1, tf)
        print(f"    {len(df_tf)} bars")

        # Write MT5 .hst
        write_hst_bars(df_tf, symbol, tf, mt5_bases_dir)

        # Convert to Parquet using existing converter (requires Path objects)
        from pathlib import Path
        convert_mt5_data(symbol, tf, Path(mt5_bases_dir), Path(parquet_dir))

    print(f"  ✓ {symbol} complete")


def main():
    parser = argparse.ArgumentParser(description="Convert Dukascopy CSV.gz to Parquet")
    parser.add_argument('--source', default=r"C:\Users\motwa\Downloads\DUKASCOPY_ALL_MARKETS_M1\MARKET_DATA",
                        help='Source MARKET_DATA directory')
    parser.add_argument('--mt5-base', default=r"c:\Users\motwa\Downloads\Trishul\data\tick\mt5_bases\Custom",
                        help='MT5 bases output directory')
    parser.add_argument('--parquet-dir', default=r"c:\Users\motwa\Downloads\Trishul\data\tick\parquet",
                        help='Parquet output directory')
    parser.add_argument('--symbols', nargs='+', help='Symbols to process (default: all found)')
    parser.add_argument('--timeframes', nargs='+', default=['M1', 'M5', 'M15', 'M30', 'H1', 'H4', 'D1'],
                        help='Timeframes to generate')
    args = parser.parse_args()

    source_dir = Path(args.source)
    mt5_bases_dir = Path(args.mt5_base)
    parquet_dir = Path(args.parquet_dir)

    # Find symbols
    if args.symbols:
        symbols = args.symbols
    else:
        # Auto-detect from normalized or yearly parts
        symbols = set()
        normalized_dir = source_dir / 'normalized'
        if normalized_dir.exists():
            for f in normalized_dir.glob('*_M1_DUKASCOPY.csv.gz'):
                symbols.add(f.name.split('_')[0])
        yearly_dir = source_dir / '_yearly_parts'
        if yearly_dir.exists():
            for d in yearly_dir.iterdir():
                if d.is_dir():
                    symbols.add(d.name)
        symbols = sorted(symbols)

    print(f"Processing {len(symbols)} symbols: {symbols}")

    for sym in symbols:
        try:
            process_symbol(sym, source_dir, mt5_bases_dir, parquet_dir, args.timeframes)
        except Exception as e:
            print(f"  ✗ {sym} failed: {e}")

    print("Done!")


if __name__ == "__main__":
    main()