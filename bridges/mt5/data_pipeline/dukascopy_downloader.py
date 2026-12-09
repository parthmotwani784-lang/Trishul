"""
Dukascopy Tick Data Downloader → MT5 Format Converter

Downloads free tick data from Dukascopy (2003+) and converts to MT5 .fxt/.hst format
for Strategy Tester backtesting.

Usage:
    python dukascopy_downloader.py --symbol EURUSD --year 2024 --month 1
    python dukascopy_downloader.py --symbol XAUUSD --start 2023-01-01 --end 2023-12-31
"""

import asyncio
import aiohttp
import gzip
import struct
import csv
import os
from datetime import datetime, date, timedelta
from pathlib import Path
from typing import Optional, List, Tuple
import argparse
import logging
from dataclasses import dataclass

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


@dataclass
class TickData:
    timestamp: datetime
    bid: float
    ask: float
    volume: float


class DukascopyDownloader:
    """Downloads tick data from Dukascopy's public repository."""

    BASE_URL = "https://data.dukascopy.com/data-feed"

    # Symbol mapping: our name -> Dukascopy name
    SYMBOL_MAP = {
        "EURUSD": "EURUSD",
        "GBPUSD": "GBPUSD",
        "USDJPY": "USDJPY",
        "USDCHF": "USDCHF",
        "USDCAD": "USDCAD",
        "AUDUSD": "AUDUSD",
        "NZDUSD": "NZDUSD",
        "EURGBP": "EURGBP",
        "EURJPY": "EURJPY",
        "GBPJPY": "GBPJPY",
        "XAUUSD": "XAUUSD",  # Gold
        "XAGUSD": "XAGUSD",  # Silver
        "US30": "US30",      # Dow Jones
        "US100": "NAS100",   # Nasdaq
        "US500": "SPX500",   # S&P 500
        "BTCUSD": "BTCUSD",
        "ETHUSD": "ETHUSD",
    }

    def __init__(self, output_dir: str = "data/tick"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def _get_url(self, symbol: str, year: int, month: int, day: int, hour: int) -> str:
        """Construct Dukascopy URL for a specific hour."""
        dup_symbol = self.SYMBOL_MAP.get(symbol, symbol)
        return f"{self.BASE_URL}/{dup_symbol}/{year:04d}/{month-1:02d}/{day:02d}/{hour:02d}h_ticks.bi5"

    async def _download_hour(self, session: aiohttp.ClientSession, url: str) -> Optional[bytes]:
        """Download and decompress a single hour file."""
        try:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=30)) as resp:
                if resp.status == 200:
                    compressed = await resp.read()
                    return gzip.decompress(compressed)
                elif resp.status == 404:
                    return None  # No data for this hour
                else:
                    logger.warning(f"HTTP {resp.status} for {url}")
                    return None
        except asyncio.TimeoutError:
            logger.warning(f"Timeout downloading {url}")
            return None
        except Exception as e:
            logger.warning(f"Error downloading {url}: {e}")
            return None

    def _parse_bi5(self, data: bytes) -> List[TickData]:
        """Parse Dukascopy .bi5 binary format."""
        ticks = []
        # Format: 20 bytes per tick
        # int64 timestamp (ms since epoch), int32 ask, int32 bid, float volume (but actually 3 int32s)
        # Actually: timestamp (8 bytes), ask (4), bid (4), ask_volume (4), bid_volume (4)
        for i in range(0, len(data), 20):
            if i + 20 > len(data):
                break
            chunk = data[i:i+20]
            try:
                timestamp_ms, ask_raw, bid_raw, ask_vol, bid_vol = struct.unpack('>qiiii', chunk)

                # Convert timestamp
                timestamp = datetime.utcfromtimestamp(timestamp_ms / 1000.0)

                # Dukascopy stores prices as integer * 100000 (or 1000 for JPY pairs)
                # We need to detect decimal places from symbol
                # For simplicity, assume 5 decimal places (most pairs)
                # JPY pairs have 3 decimals
                divisor = 100000.0
                if 'JPY' in str(ask_raw):
                    divisor = 1000.0

                ask = ask_raw / divisor
                bid = bid_raw / divisor
                volume = (ask_vol + bid_vol) / 1000000.0  # Convert to lots

                ticks.append(TickData(timestamp, bid, ask, volume))
            except struct.error:
                break

        return ticks

    async def download_symbol(
        self,
        symbol: str,
        start_date: date,
        end_date: date,
        max_concurrent: int = 10
    ) -> List[TickData]:
        """Download all ticks for a symbol in date range."""
        if symbol not in self.SYMBOL_MAP:
            raise ValueError(f"Symbol {symbol} not supported. Available: {list(self.SYMBOL_MAP.keys())}")

        all_ticks = []
        current = start_date
        semaphore = asyncio.Semaphore(max_concurrent)

        async def download_day(day: date):
            async with semaphore:
                day_ticks = []
                for hour in range(24):
                    url = self._get_url(symbol, day.year, day.month, day.day, hour)
                    data = await self._download_hour(session, url)
                    if data:
                        day_ticks.extend(self._parse_bi5(data))
                return day_ticks

        async with aiohttp.ClientSession() as session:
            tasks = []
            while current <= end_date:
                tasks.append(download_day(current))
                current += timedelta(days=1)

                # Process in batches
                if len(tasks) >= 7:  # 1 week batches
                    results = await asyncio.gather(*tasks)
                    for r in results:
                        all_ticks.extend(r)
                    tasks = []
                    logger.info(f"  Downloaded up to {current - timedelta(days=1)}: {len(all_ticks)} ticks")

            # Remaining
            if tasks:
                results = await asyncio.gather(*tasks)
                for r in results:
                    all_ticks.extend(r)

        logger.info(f"Total ticks downloaded for {symbol}: {len(all_ticks)}")
        return sorted(all_ticks, key=lambda t: t.timestamp)


class MT5DataConverter:
    """Converts tick data to MT5 .fxt (ticks) and .hst (bars) format."""

    # MT5 file format constants
    FXT_HEADER_SIZE = 132
    HST_HEADER_SIZE = 148
    TICK_RECORD_SIZE = 20   # 8 bytes time + 4 bid + 4 ask + 4 volume
    BAR_RECORD_SIZE = 44    # 8 time + 4 open + 4 high + 4 low + 4 close + 4 volume + 4 spread + 4 real_volume

    def __init__(self, mt5_bases_dir: str = None):
        # Default MT5 bases directory
        if mt5_bases_dir is None:
            import os
            appdata = os.environ.get('APPDATA', '')
            if appdata:
                # Typical: C:\Users\<user>\AppData\Roaming\MetaQuotes\Terminal\<hash>\bases
                self.mt5_bases_dir = Path(appdata) / "MetaQuotes" / "Terminal"
            else:
                self.mt5_bases_dir = Path("data/mt5_bases")
        else:
            self.mt5_bases_dir = Path(mt5_bases_dir)

    def _find_terminal_dir(self) -> Optional[Path]:
        """Find the MT5 terminal data directory."""
        if not self.mt5_bases_dir.exists():
            return None

        # Look for terminal directories (long hex names)
        for subdir in self.mt5_bases_dir.iterdir():
            if subdir.is_dir() and (subdir / "bases").exists():
                return subdir / "bases"
        return None

    def get_broker_dirs(self) -> List[Path]:
        """Get all broker directories in MT5 bases."""
        bases = self._find_terminal_dir()
        if not bases:
            logger.warning(f"MT5 bases directory not found at {self.mt5_bases_dir}")
            return []

        broker_dirs = []
        for item in bases.iterdir():
            if item.is_dir():
                broker_dirs.append(item)
        return broker_dirs

    def write_fxt(self, symbol: str, ticks: List[TickData], broker_dir: Path = None) -> Path:
        """Write ticks to MT5 .fxt format."""
        if broker_dir is None:
            dirs = self.get_broker_dirs()
            if not dirs:
                # Create local fallback
                broker_dir = Path("data/mt5_bases") / "Custom"
                broker_dir.mkdir(parents=True, exist_ok=True)
            else:
                broker_dir = dirs[0]  # Use first broker

        symbol_dir = broker_dir / symbol
        symbol_dir.mkdir(parents=True, exist_ok=True)

        fxt_path = symbol_dir / f"{symbol}.fxt"

        # Build header
        # MT5 FXT header: 132 bytes
        # Copyright (64) + Symbol (12) + Period (4) + Digits (4) + reserved + bars count + ...
        header = bytearray(self.FXT_HEADER_SIZE)

        # Copyright string
        copyright_str = b"Copyright 2024, Trishul\0"
        header[:len(copyright_str)] = copyright_str

        # Symbol name (12 bytes at offset 64)
        symbol_bytes = symbol.encode('ascii')[:11] + b'\0'
        header[64:76] = symbol_bytes.ljust(12, b'\0')

        # Period (4 bytes at offset 76) - 0 = tick data
        struct.pack_into('<i', header, 76, 0)

        # Digits (4 bytes at offset 80)
        digits = 3 if 'JPY' in symbol else 5
        struct.pack_into('<i', header, 80, digits)

        # Spread, etc. - simplified
        struct.pack_into('<i', header, 84, 0)  # Spread

        # Write header
        with open(fxt_path, 'wb') as f:
            f.write(header)

            # Write tick records
            for tick in ticks:
                # Convert datetime to MT5 time (seconds since 1970)
                mt5_time = int(tick.timestamp.timestamp())

                # Prices as integer (multiply by 10^digits)
                mult = 10 ** digits
                bid_int = int(tick.bid * mult)
                ask_int = int(tick.ask * mult)
                volume_int = int(tick.volume * 1000000)  # Micro lots

                record = struct.pack('<qiiii', mt5_time, ask_int, bid_int, volume_int, volume_int)
                f.write(record)

        logger.info(f"Written {len(ticks)} ticks to {fxt_path}")
        return fxt_path

    def write_hst(self, symbol: str, bars: List[dict], broker_dir: Path = None, timeframe: int = 1) -> Path:
        """Write bars to MT5 .hst format.

        bars: list of dict with keys: time, open, high, low, close, volume, spread
        timeframe: MT5 enum (1=M1, 5=M5, 15=M15, 30=M30, 60=H1, 240=H4, 1440=D1)
        """
        if broker_dir is None:
            dirs = self.get_broker_dirs()
            if not dirs:
                broker_dir = Path("data/mt5_bases") / "Custom"
                broker_dir.mkdir(parents=True, exist_ok=True)
            else:
                broker_dir = dirs[0]

        symbol_dir = broker_dir / symbol
        symbol_dir.mkdir(parents=True, exist_ok=True)

        # MT5 timeframe suffix
        tf_suffix = {1: "1", 5: "5", 15: "15", 30: "30", 60: "60", 240: "240", 1440: "1440"}
        suffix = tf_suffix.get(timeframe, "1")
        hst_path = symbol_dir / f"{symbol}{suffix}.hst"

        digits = 3 if 'JPY' in symbol else 5
        mult = 10 ** digits

        header = bytearray(self.HST_HEADER_SIZE)
        copyright_str = b"Copyright 2024, Trishul\0"
        header[:len(copyright_str)] = copyright_str

        symbol_bytes = symbol.encode('ascii')[:11] + b'\0'
        header[64:76] = symbol_bytes.ljust(12, b'\0')

        struct.pack_into('<i', header, 76, timeframe)
        struct.pack_into('<i', header, 80, digits)
        struct.pack_into('<i', header, 84, 0)  # Spread

        with open(hst_path, 'wb') as f:
            f.write(header)

            for bar in bars:
                ct = int(bar['time'].timestamp())
                open_i = int(bar['open'] * mult)
                high_i = int(bar['high'] * mult)
                low_i = int(bar['low'] * mult)
                close_i = int(bar['close'] * mult)
                volume = int(bar.get('volume', 0) * 1000000)
                spread = int(bar.get('spread', 0) * mult)

                record = struct.pack('<qiiiiiii', ct, open_i, high_i, low_i, close_i, volume, spread, volume)
                f.write(record)

        logger.info(f"Written {len(bars)} bars to {hst_path}")
        return hst_path

    def ticks_to_bars(self, ticks: List[TickData], timeframe_minutes: int = 1) -> List[dict]:
        """Aggregate ticks into OHLC bars."""
        if not ticks:
            return []

        bars = []
        current_bar = None
        tf_seconds = timeframe_minutes * 60

        for tick in ticks:
            # Round timestamp to timeframe boundary
            ts = tick.timestamp.timestamp()
            bar_start = int(ts // tf_seconds) * tf_seconds
            bar_time = datetime.utcfromtimestamp(bar_start)

            if current_bar is None or current_bar['time'] != bar_time:
                if current_bar is not None:
                    bars.append(current_bar)

                mid = (tick.bid + tick.ask) / 2
                current_bar = {
                    'time': bar_time,
                    'open': mid,
                    'high': mid,
                    'low': mid,
                    'close': mid,
                    'volume': tick.volume,
                    'spread': tick.ask - tick.bid
                }
            else:
                mid = (tick.bid + tick.ask) / 2
                current_bar['high'] = max(current_bar['high'], mid)
                current_bar['low'] = min(current_bar['low'], mid)
                current_bar['close'] = mid
                current_bar['volume'] += tick.volume
                current_bar['spread'] = max(current_bar['spread'], tick.ask - tick.bid)

        if current_bar is not None:
            bars.append(current_bar)

        return bars


async def main():
    parser = argparse.ArgumentParser(description="Download Dukascopy data and convert to MT5 format")
    parser.add_argument('--symbol', required=True, help='Symbol (EURUSD, XAUUSD, etc.)')
    parser.add_argument('--year', type=int, help='Year (e.g., 2024)')
    parser.add_argument('--month', type=int, help='Month (1-12)')
    parser.add_argument('--start', help='Start date YYYY-MM-DD')
    parser.add_argument('--end', help='End date YYYY-MM-DD')
    parser.add_argument('--timeframes', nargs='+', type=int, default=[1, 5, 15, 60, 1440],
                        help='Timeframes in minutes (default: 1 5 15 60 1440)')
    parser.add_argument('--output', default='data/tick', help='Output directory')

    args = parser.parse_args()

    # Determine date range
    if args.start and args.end:
        start = datetime.strptime(args.start, '%Y-%m-%d').date()
        end = datetime.strptime(args.end, '%Y-%m-%d').date()
    elif args.year and args.month:
        start = date(args.year, args.month, 1)
        if args.month == 12:
            end = date(args.year + 1, 1, 1) - timedelta(days=1)
        else:
            end = date(args.year, args.month + 1, 1) - timedelta(days=1)
    else:
        raise ValueError("Provide either --year --month or --start --end")

    logger.info(f"Downloading {args.symbol} from {start} to {end}")

    # Download
    downloader = DukascopyDownloader(args.output)
    ticks = await downloader.download_symbol(args.symbol, start, end)

    if not ticks:
        logger.error("No ticks downloaded!")
        return

    # Convert to MT5 format
    converter = MT5DataConverter()

    # Write ticks (.fxt)
    converter.write_fxt(args.symbol, ticks)

    # Write bars (.hst) for each timeframe
    for tf in args.timeframes:
        bars = converter.ticks_to_bars(ticks, tf)
        converter.write_hst(args.symbol, bars, timeframe=tf)

    logger.info("Done!")


if __name__ == "__main__":
    asyncio.run(main())