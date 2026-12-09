#!/usr/bin/env python3
"""
Historical Data Backfill — 10 years of intraday data from Dukascopy.

Uses dukascopy-node (Node.js CLI) for reliable downloads, then converts
CSV.gz → MT5 .hst → Parquet for vectorized backtester.

Run ONCE for initial backfill, then use daily_update.py for incremental updates.

Usage:
    python backfill_historical.py --symbols EURUSD,GBPUSD,XAUUSD,US30,US100 --years 10
    python backfill_historical.py --all-symbols --years 10
    python backfill_historical.py --groups forex metals indices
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

SYMBOL_UNIVERSE = {
    "forex": ["EURUSD", "GBPUSD", "USDJPY", "USDCHF", "AUDUSD", "NZDUSD", "USDCAD", "EURJPY", "GBPJPY"],
    "metals": ["XAUUSD", "XAGUSD", "COPPER", "PLATINUM"],
    "energy": ["WTI", "BRENT", "NATGAS"],
    "indices": ["US500", "US100", "US30", "DE40", "UK100", "FR40", "EU50", "JP225", "HKINDEX", "AU200", "NETH25"],
}

ALL_SYMBOLS = [s for cat in SYMBOL_UNIVERSE.values() for s in cat]

GROUPS = list(SYMBOL_UNIVERSE.keys())

TIMEFRAMES = ["M1", "M5", "M15", "M30", "H1", "H4", "D1"]

# Paths
ROOT = Path(r"c:\Users\motwa\Downloads\Trishul")
DATA_DIR = ROOT / "data"
DUKASCOPY_NODE_DIR = Path(r"C:\Users\motwa\Downloads\DUKASCOPY_ALL_MARKETS_M1")
MT5_BASES_DIR = DATA_DIR / "tick" / "mt5_bases" / "Custom"
PARQUET_DIR = DATA_DIR / "tick" / "parquet"

# ─── Helpers ───

def run(cmd: str, cwd: Path = None) -> bool:
    """Run command, return success."""
    logger.info(f"$ {cmd}")
    result = subprocess.run(cmd, shell=True, cwd=cwd or ROOT, capture_output=True, text=True)
    if result.returncode != 0:
        logger.error(f"FAILED: {cmd}\n{result.stderr}")
        return False
    if result.stdout:
        logger.debug(result.stdout.strip())
    return True


def ensure_dirs():
    """Create all required directories."""
    for d in [MT5_BASES_DIR, PARQUET_DIR]:
        d.mkdir(parents=True, exist_ok=True)
    for sym in ALL_SYMBOLS:
        (MT5_BASES_DIR / sym).mkdir(parents=True, exist_ok=True)
    logger.info("Directory structure created")


def download_dukascopy_node(symbols: list[str], start: date, end: date) -> bool:
    """Download data using dukascopy-node for given symbols and date range."""
    # dukascopy-node downloads by year, so we need to handle year ranges
    # The download_all_dukascopy.py script handles the date range internally
    # We'll call it with --symbols and let it handle the year chunks

    sym_str = " ".join(symbols)
    cmd = (
        f"cd /d {DUKASCOPY_NODE_DIR} && "
        f"python download_all_dukascopy.py --symbols {sym_str}"
    )
    return run(cmd, cwd=DUKASCOPY_NODE_DIR)


def convert_all_timeframes(symbol: str) -> bool:
    """Convert all timeframes for one symbol using the new converter."""
    success = True
    for tf in TIMEFRAMES:
        cmd = (
            f"python dash/quant_dash/backtester/dukascopy_csv_to_parquet.py "
            f"--symbols {symbol} --timeframes {tf}"
        )
        if not run(cmd):
            success = False
    return success


def backfill_symbol(symbol: str) -> bool:
    """Full backfill for one symbol: download → convert all timeframes."""
    logger.info(f"=== Backfilling {symbol} ===")

    # 1. Download using dukascopy-node (gets all available history)
    if not download_dukascopy_node([symbol], date.today(), date.today()):
        return False

    # 2. Convert each timeframe
    if not convert_all_timeframes(symbol):
        return False

    return True


def main():
    parser = argparse.ArgumentParser(description="Historical data backfill from Dukascopy (via dukascopy-node)")
    parser.add_argument("--symbols", help="Comma-separated symbols (e.g., EURUSD,GBPUSD,XAUUSD)")
    parser.add_argument("--groups", help=f"Comma-separated groups: {', '.join(GROUPS)}")
    parser.add_argument("--all-symbols", action="store_true", help="Backfill all symbols in universe")
    parser.add_argument("--years", type=int, default=10, help="Years of history (default: 10) - note: dukascopy-node downloads all available")
    parser.add_argument("--dry-run", action="store_true", help="Show plan without executing")
    args = parser.parse_args()

    # Determine symbols
    if args.all_symbols:
        symbols = ALL_SYMBOLS
    elif args.groups:
        groups = [g.strip().lower() for g in args.groups.split(",")]
        symbols = []
        for g in groups:
            if g in SYMBOL_UNIVERSE:
                symbols.extend(SYMBOL_UNIVERSE[g])
            else:
                logger.warning(f"Unknown group: {g}")
        symbols = list(set(symbols))  # Deduplicate
    elif args.symbols:
        symbols = [s.strip().upper() for s in args.symbols.split(",")]
    else:
        # Default: major forex + gold + indices
        symbols = ["EURUSD", "GBPUSD", "XAUUSD", "US30", "US100"]

    logger.info(f"Backfill plan: {len(symbols)} symbols")
    for s in symbols:
        logger.info(f"  {s}")

    if args.dry_run:
        logger.info("DRY RUN — exiting")
        return 0

    ensure_dirs()

    failed = []
    for sym in symbols:
        if not backfill_symbol(sym):
            failed.append(sym)

    if failed:
        logger.error(f"FAILED symbols: {failed}")
        return 1

    logger.info("Backfill complete!")
    return 0


if __name__ == "__main__":
    sys.exit(main())