#!/usr/bin/env python3
"""
Daily Incremental Update — Runs every weekday at 02:00 UTC.

Pulls yesterday's tick data from Dukascopy using dukascopy-node,
converts to Parquet for vectorized backtester.

Designed for cron / Task Scheduler / GitHub Actions.

Usage:
    python daily_update.py                    # Update yesterday
    python daily_update.py --date 2024-01-15  # Specific date
    python daily_update.py --catchup 7        # Last 7 days (for holidays)
"""

import subprocess
import sys
import os
from datetime import date, timedelta
from pathlib import Path
import argparse
import logging

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# ─── Configuration ───

SYMBOLS = ["EURUSD", "GBPUSD", "USDJPY", "XAUUSD", "US30", "US100", "US500", "BTCUSD", "ETHUSD"]
TIMEFRAMES = ["M1", "M5", "M15", "M30", "H1", "H4", "D1"]

# Paths
ROOT = Path(r"c:\Users\motwa\Downloads\Trishul")
DATA_DIR = ROOT / "data"
DUKASCOPY_NODE_DIR = Path(r"C:\Users\motwa\Downloads\DUKASCOPY_ALL_MARKETS_M1")
MT5_BASES_DIR = DATA_DIR / "tick" / "mt5_bases" / "Custom"
PARQUET_DIR = DATA_DIR / "tick" / "parquet"

# ─── Helpers ───

def run(cmd: str, cwd: Path = None) -> bool:
    logger.info(f"$ {cmd}")
    result = subprocess.run(cmd, shell=True, cwd=cwd or ROOT, capture_output=True, text=True)
    if result.returncode != 0:
        logger.error(f"FAILED: {cmd}\n{result.stderr}")
        return False
    if result.stdout:
        logger.debug(result.stdout.strip())
    return True


def is_trading_day(d: date) -> bool:
    """Check if date is a weekday (forex trades Mon-Fri)."""
    return d.weekday() < 5


def update_symbol(symbol: str) -> bool:
    """Update data for a single symbol (downloads all missing history)."""
    logger.info(f"  Updating {symbol}...")

    # 1. Download using dukascopy-node (it will only download new data)
    cmd = (
        f"cd /d {DUKASCOPY_NODE_DIR} && "
        f"python download_all_dukascopy.py --symbols {symbol}"
    )
    if not run(cmd, cwd=DUKASCOPY_NODE_DIR):
        return False

    # 2. Convert all timeframes
    for tf in TIMEFRAMES:
        cmd = (
            f"python dash/quant_dash/backtester/dukascopy_csv_to_parquet.py "
            f"--symbols {symbol} --timeframes {tf}"
        )
        if not run(cmd):
            logger.warning(f"    {symbol} {tf} conversion failed (may not have data yet)")
            # Don't fail completely - just warn

    return True


def update_date(target_date: date) -> bool:
    """Update data for a single date by updating all symbols."""
    if not is_trading_day(target_date):
        logger.info(f"{target_date} is weekend — skipping")
        return True

    logger.info(f"=== Daily update for {target_date} ===")

    success = True
    for sym in SYMBOLS:
        if not update_symbol(sym):
            success = False

    return success


def main():
    parser = argparse.ArgumentParser(description="Daily incremental data update from Dukascopy (via dukascopy-node)")
    parser.add_argument("--date", help="Specific date YYYY-MM-DD (default: yesterday)")
    parser.add_argument("--catchup", type=int, help="Catch up last N days (for holidays/weekends)")
    parser.add_argument("--dry-run", action="store_true", help="Show plan without executing")
    args = parser.parse_args()

    # Determine dates to process
    dates = []
    if args.catchup:
        end = date.today() - timedelta(days=1)
        for i in range(args.catchup):
            d = end - timedelta(days=i)
            if is_trading_day(d):
                dates.append(d)
        dates.reverse()  # Oldest first
    elif args.date:
        dates = [date.fromisoformat(args.date)]
    else:
        # Default: yesterday
        yesterday = date.today() - timedelta(days=1)
        if is_trading_day(yesterday):
            dates = [yesterday]
        else:
            logger.info("Yesterday was weekend — nothing to do")
            return 0

    logger.info(f"Daily update plan: {len(dates)} trading day(s)")
    for d in dates:
        logger.info(f"  {d}")

    if args.dry_run:
        logger.info("DRY RUN — exiting")
        return 0

    failed = []
    for d in dates:
        if not update_date(d):
            failed.append(str(d))

    if failed:
        logger.error(f"FAILED dates: {failed}")
        return 1

    logger.info("Daily update complete!")
    return 0


if __name__ == "__main__":
    sys.exit(main())