#!/usr/bin/env python3
"""
Generate synthetic historical data in parquet format for StrategyTester5.
This creates test data in the expected directory structure:
history_dir/Bars/<symbol>/<timeframe>/year=<year>/month=<month>/data.parquet
"""

import os
import polars as pl
from datetime import datetime, timedelta
from pathlib import Path
import numpy as np

def generate_synthetic_bars(symbol: str, timeframe: str, start_date: datetime, end_date: datetime, hist_dir: str):
    """
    Generate synthetic OHLC bars for testing.

    Args:
        symbol: Trading symbol (e.g., "EURUSD")
        timeframe: Timeframe string (e.g., "M1", "M5", "M15", "H1")
        start_date: Start date
        end_date: End date
        hist_dir: History directory root
    """

    # Timeframe to minutes mapping
    tf_minutes = {
        "M1": 1, "M2": 2, "M3": 3, "M4": 4, "M5": 5,
        "M6": 6, "M10": 10, "M12": 12, "M15": 15, "M20": 20,
        "M30": 30, "H1": 60, "H2": 120, "H3": 180, "H4": 240,
        "H6": 360, "H8": 480, "H12": 720, "D1": 1440, "W1": 10080, "MN1": 43200
    }

    minutes = tf_minutes.get(timeframe, 15)
    delta = timedelta(minutes=minutes)

    # Base price for EURUSD
    base_price = 1.09500
    np.random.seed(42)  # Reproducible

    current = start_date.replace(second=0, microsecond=0)
    # Align to timeframe boundary
    if minutes > 1:
        minute_aligned = (current.minute // minutes) * minutes
        current = current.replace(minute=minute_aligned)

    all_data = []

    while current <= end_date:
        month_start, month_end = month_bounds(current)
        if month_end > end_date:
            month_end = end_date

        # Generate OHLC with some random walk
        n_bars_per_month = min(10000, int((month_end - current).total_seconds() / 60 / minutes) + 1)

        # Generate bars for this month
        month_data = []
        price = base_price
        bar_time = current

        while bar_time <= month_end:
            # Random walk
            change = np.random.normal(0, 0.0002)  # ~2 pip volatility per bar
            price = max(1.0500, min(1.1500, price + change))

            # Generate OHLC from price
            spread = 0.00010  # 1 pip spread
            high = price + abs(np.random.normal(0, 0.0005))
            low = price - abs(np.random.normal(0, 0.0005))
            open_price = price + np.random.normal(0, 0.0001)
            close_price = price + np.random.normal(0, 0.0001)

            # Ensure OHLC relationships
            high = max(high, open_price, close_price)
            low = min(low, open_price, close_price)

            month_data.append({
                "time": int(bar_time.timestamp()),
                "open": round(open_price, 5),
                "high": round(high, 5),
                "low": round(low, 5),
                "close": round(close_price, 5),
                "tick_volume": int(np.random.uniform(10, 1000)),
                "spread": 10,  # 1 pip in points
                "real_volume": 0
            })

            bar_time += delta

        if month_data:
            df = pl.DataFrame(month_data)

            # Add year/month columns for partitioning
            df = df.with_columns([
                pl.from_epoch("time", time_unit="s").dt.year().alias("year"),
                pl.from_epoch("time", time_unit="s").dt.month().alias("month"),
            ])

            # Write parquet partitioned by year/month
            output_dir = Path(hist_dir) / "Bars" / symbol / timeframe
            output_dir.mkdir(parents=True, exist_ok=True)

            df.write_parquet(
                output_dir,
                partition_by=["year", "month"],
                mkdir=True
            )

            print(f"Generated {len(month_data)} bars for {symbol} {timeframe} {current.strftime('%Y-%m')}")

        current = (month_start + timedelta(days=32)).replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def month_bounds(dt: datetime):
    """Get start and end of month for a datetime."""
    if dt.month == 12:
        next_month = dt.replace(year=dt.year + 1, month=1, day=1)
    else:
        next_month = dt.replace(month=dt.month + 1, day=1)
    month_start = dt.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    month_end = next_month - timedelta(seconds=1)
    return month_start, month_end


def main():
    import argparse

    parser = argparse.ArgumentParser(description="Generate synthetic historical data for StrategyTester5")
    parser.add_argument("--symbol", default="EURUSD", help="Trading symbol")
    parser.add_argument("--timeframes", default="M1,M15", help="Comma-separated timeframes")
    parser.add_argument("--start", default="2024-01-01", help="Start date (YYYY-MM-DD)")
    parser.add_argument("--end", default="2024-01-31", help="End date (YYYY-MM-DD)")
    parser.add_argument("--hist-dir", default="data/history", help="History directory")

    args = parser.parse_args()

    start_date = datetime.strptime(args.start, "%Y-%m-%d")
    end_date = datetime.strptime(args.end, "%Y-%m-%d")
    timeframes = [tf.strip() for tf in args.timeframes.split(",")]

    hist_dir = Path(args.hist_dir).resolve()
    hist_dir.mkdir(parents=True, exist_ok=True)

    for tf in timeframes:
        generate_synthetic_bars(args.symbol, tf, start_date, end_date, str(hist_dir))

    print(f"\nHistorical data generated in {hist_dir}")
    print("Directory structure:")
    for root, dirs, files in os.walk(hist_dir):
        level = root.replace(str(hist_dir), '').count(os.sep)
        indent = ' ' * 2 * level
        print(f"{indent}{os.path.basename(root)}/")
        subindent = ' ' * 2 * (level + 1)
        for file in files:
            print(f"{subindent}{file}")


if __name__ == "__main__":
    main()