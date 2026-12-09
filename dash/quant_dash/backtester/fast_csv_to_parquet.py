#!/usr/bin/env python3
"""
Fast conversion: Dukascopy CSV.gz → Parquet (skip .hst intermediate).
Optimized with vectorized operations for large datasets.
"""

import gzip
import pandas as pd
import numpy as np
from pathlib import Path
from datetime import datetime, timezone
import argparse
import sys

TF_SECONDS = {
    'M1': 60, 'M5': 300, 'M15': 900, 'M30': 1800,
    'H1': 3600, 'H4': 14400, 'D1': 86400
}

TF_PANDAS = {
    'M1': '1min', 'M5': '5min', 'M15': '15min', 'M30': '30min',
    'H1': '1h', 'H4': '4h', 'D1': '1D'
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
    df = df.set_index('time')
    df.sort_index(inplace=True)

    # Validate
    required = ['open', 'high', 'low', 'close', 'volume']
    for col in required:
        if col not in df.columns:
            raise ValueError(f"Missing column: {col}")

    return df[required].copy()


def resample_to_timeframe(df: pd.DataFrame, timeframe: str) -> pd.DataFrame:
    """Resample M1 data to target timeframe using vectorized pandas."""
    rule = TF_PANDAS[timeframe]

    # Vectorized resample
    ohlc = df['open'].resample(rule).ohlc()
    volume = df['volume'].resample(rule).sum()

    result = pd.concat([ohlc, volume], axis=1)
    result.columns = ['open', 'high', 'low', 'close', 'volume']
    result = result.dropna(subset=['open'])
    result.attrs['timeframe'] = timeframe
    result.attrs['symbol'] = getattr(df, 'attrs', {}).get('symbol', 'UNKNOWN')

    return result


def process_symbol_fast(
    symbol: str,
    source_dir: Path,
    parquet_dir: Path,
    timeframes: list[str] = None
):
    """Process one symbol: CSV.gz → Parquet for all timeframes (fast path)."""
    if timeframes is None:
        timeframes = ['M1', 'M5', 'M15', 'M30', 'H1', 'H4', 'D1']

    # Find source file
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

    df_m1.attrs['symbol'] = symbol
    print(f"  Loaded {len(df_m1):,} M1 bars ({df_m1.index[0]} to {df_m1.index[-1]})")

    # Process each timeframe - vectorized
    parquet_dir.mkdir(parents=True, exist_ok=True)

    for tf in timeframes:
        print(f"  Converting to {tf}...")
        df_tf = resample_to_timeframe(df_m1, tf)
        print(f"    {len(df_tf):,} bars")

        # Save directly to Parquet (fast, compressed, columnar)
        output_path = parquet_dir / f"{symbol}_{tf}.parquet"
        df_tf.to_parquet(output_path, compression='snappy')
        print(f"    Saved: {output_path}")

    print(f"  ✓ {symbol} complete")


def main():
    parser = argparse.ArgumentParser(description="Fast Dukascopy CSV.gz to Parquet")
    parser.add_argument('--source', default=r"C:\Users\motwa\Downloads\DUKASCOPY_ALL_MARKETS_M1\MARKET_DATA",
                        help='Source MARKET_DATA directory')
    parser.add_argument('--parquet-dir', default=r"c:\Users\motwa\Downloads\Trishul\data\tick\parquet",
                        help='Parquet output directory')
    parser.add_argument('--symbols', nargs='+', help='Symbols to process')
    parser.add_argument('--timeframes', nargs='+', default=['M1', 'M5', 'M15', 'M30', 'H1', 'H4', 'D1'],
                        help='Timeframes to generate')
    args = parser.parse_args()

    source_dir = Path(args.source)
    parquet_dir = Path(args.parquet_dir)

    # Find symbols
    if args.symbols:
        symbols = args.symbols
    else:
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
            process_symbol_fast(sym, source_dir, parquet_dir, args.timeframes)
        except Exception as e:
            print(f"  ✗ {sym} failed: {e}")
            import traceback
            traceback.print_exc()

    print("Done!")


if __name__ == "__main__":
    main()