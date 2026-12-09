"""
Synthetic Tick Data Generator for MT5 Backtesting

Generates realistic tick data for testing the MT5 bridge pipeline
when Dukascopy or other external data sources are unavailable.

Usage:
    python synthetic_data.py --symbol EURUSD --days 30 --output data/tick
"""

import struct
import os
import argparse
from datetime import datetime, timedelta
from pathlib import Path
from typing import List
from dataclasses import dataclass
import random
import gzip


@dataclass
class TickData:
    timestamp: datetime
    bid: float
    ask: float
    volume: float


class SyntheticDataGenerator:
    """Generates synthetic tick data with realistic market microstructure."""

    SYMBOL_CONFIG = {
        "EURUSD": {"base_price": 1.0800, "spread": 0.0001, "digits": 5, "volatility": 0.0002},
        "GBPUSD": {"base_price": 1.2500, "spread": 0.00015, "digits": 5, "volatility": 0.0003},
        "USDJPY": {"base_price": 150.00, "spread": 0.01, "digits": 3, "volatility": 0.03},
        "XAUUSD": {"base_price": 2000.00, "spread": 0.05, "digits": 2, "volatility": 0.5},
        "US30": {"base_price": 38000.0, "spread": 1.0, "digits": 1, "volatility": 10.0},
        "US100": {"base_price": 18000.0, "spread": 0.5, "digits": 1, "volatility": 5.0},
        "BTCUSD": {"base_price": 65000.0, "spread": 10.0, "digits": 2, "volatility": 100.0},
    }

    def __init__(self, symbol: str, output_dir: str = "data/tick"):
        if symbol not in self.SYMBOL_CONFIG:
            raise ValueError(f"Symbol {symbol} not supported. Available: {list(self.SYMBOL_CONFIG.keys())}")

        self.symbol = symbol
        self.config = self.SYMBOL_CONFIG[symbol]
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def generate_ticks(
        self,
        start_date: datetime,
        end_date: datetime,
        ticks_per_second: float = 10.0,
        session_hours: tuple = (0, 24),  # 24h for forex/crypto
        trend_bias: float = 0.0,  # -1 to 1
    ) -> List[TickData]:
        """Generate synthetic tick data for date range."""
        ticks = []
        current_time = start_date
        price = self.config["base_price"]

        # Daily volatility cycles (Asian, London, NY sessions)
        session_volatility = {
            "asian": 0.7,    # 00:00-08:00 UTC
            "london": 1.3,   # 08:00-16:00 UTC
            "ny": 1.2,       # 13:00-21:00 UTC
            "overlap": 1.5,  # 13:00-16:00 UTC (London/NY overlap)
        }

        total_seconds = int((end_date - start_date).total_seconds())
        tick_interval = 1.0 / ticks_per_second
        n_ticks = int(total_seconds / tick_interval)

        print(f"Generating ~{n_ticks:,} ticks for {self.symbol} from {start_date} to {end_date}")

        for i in range(n_ticks):
            # Session-based volatility
            hour = current_time.hour
            if 0 <= hour < 8:
                vol_mult = session_volatility["asian"]
            elif 8 <= hour < 13:
                vol_mult = session_volatility["london"]
            elif 13 <= hour < 16:
                vol_mult = session_volatility["overlap"]
            elif 16 <= hour < 21:
                vol_mult = session_volatility["ny"]
            else:
                vol_mult = session_volatility["asian"]

            # Price movement (random walk with trend bias)
            vol = self.config["volatility"] * vol_mult
            change = random.gauss(trend_bias * vol * 0.01, vol)
            price = max(price * (1 + change), self.config["base_price"] * 0.5)

            # Bid/Ask with spread
            spread = self.config["spread"]
            bid = round(price - spread / 2, self.config["digits"])
            ask = round(price + spread / 2, self.config["digits"])

            # Volume (higher during active sessions)
            base_vol = 1.0 if vol_mult > 1.0 else 0.3
            volume = round(random.uniform(base_vol * 0.5, base_vol * 2.0), 2)

            ticks.append(TickData(current_time, bid, ask, volume))

            current_time += timedelta(seconds=tick_interval)

            # Progress
            if i % 100000 == 0 and i > 0:
                print(f"  Generated {i:,} ticks...")

        return ticks

    def write_fxt(self, ticks: List[TickData], broker_dir: Path = None) -> Path:
        """Write ticks to MT5 .fxt format."""
        if broker_dir is None:
            broker_dir = self.output_dir / "mt5_bases" / "Custom"
        broker_dir.mkdir(parents=True, exist_ok=True)

        symbol_dir = broker_dir / self.symbol
        symbol_dir.mkdir(parents=True, exist_ok=True)

        fxt_path = symbol_dir / f"{self.symbol}.fxt"

        digits = self.config["digits"]
        mult = 10 ** digits

        # FXT Header (132 bytes)
        header = bytearray(132)
        copyright_str = b"Copyright 2024, Trishul Synthetic\0"
        header[:len(copyright_str)] = copyright_str

        symbol_bytes = self.symbol.encode('ascii')[:11] + b'\0'
        header[64:76] = symbol_bytes.ljust(12, b'\0')

        struct.pack_into('<i', header, 76, 0)  # Period = 0 (tick data)
        struct.pack_into('<i', header, 80, digits)
        struct.pack_into('<i', header, 84, int(self.config["spread"] * mult))

        with open(fxt_path, 'wb') as f:
            f.write(header)

            for tick in ticks:
                mt5_time = int(tick.timestamp.timestamp())
                bid_int = min(int(tick.bid * mult), 2147483647)
                ask_int = min(int(tick.ask * mult), 2147483647)
                volume_int = min(int(tick.volume * 1000000), 2147483647)

                record = struct.pack('<qiiii', mt5_time, ask_int, bid_int, volume_int, volume_int)
                f.write(record)

        print(f"Written {len(ticks):,} ticks to {fxt_path}")
        return fxt_path

    def ticks_to_bars(self, ticks: List[TickData], timeframe_minutes: int = 1) -> List[dict]:
        """Aggregate ticks into OHLC bars."""
        if not ticks:
            return []

        bars = []
        current_bar = None
        tf_seconds = timeframe_minutes * 60

        for tick in ticks:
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

    def write_hst(self, bars: List[dict], timeframe_minutes: int, broker_dir: Path = None) -> Path:
        """Write bars to MT5 .hst format."""
        if broker_dir is None:
            broker_dir = self.output_dir / "mt5_bases" / "Custom"
        broker_dir.mkdir(parents=True, exist_ok=True)

        symbol_dir = broker_dir / self.symbol
        symbol_dir.mkdir(parents=True, exist_ok=True)

        tf_map = {1: "1", 5: "5", 15: "15", 30: "30", 60: "60", 240: "240", 1440: "1440"}
        suffix = tf_map.get(timeframe_minutes, str(timeframe_minutes))
        hst_path = symbol_dir / f"{self.symbol}{suffix}.hst"

        digits = self.config["digits"]
        mult = 10 ** digits
        tf_mt5 = {1: 1, 5: 5, 15: 15, 30: 30, 60: 16385, 240: 16388, 1440: 16408}.get(timeframe_minutes, 1)

        header = bytearray(148)
        copyright_str = b"Copyright 2024, Trishul Synthetic\0"
        header[:len(copyright_str)] = copyright_str

        symbol_bytes = self.symbol.encode('ascii')[:11] + b'\0'
        header[64:76] = symbol_bytes.ljust(12, b'\0')

        struct.pack_into('<i', header, 76, tf_mt5)
        struct.pack_into('<i', header, 80, digits)
        struct.pack_into('<i', header, 84, int(self.config["spread"] * mult))

        with open(hst_path, 'wb') as f:
            f.write(header)

            for bar in bars:
                ct = int(bar['time'].timestamp())
                open_i = min(int(bar['open'] * mult), 2147483647)
                high_i = min(int(bar['high'] * mult), 2147483647)
                low_i = min(int(bar['low'] * mult), 2147483647)
                close_i = min(int(bar['close'] * mult), 2147483647)
                volume = min(int(bar.get('volume', 0) * 1000000), 2147483647)
                spread = min(int(bar.get('spread', 0) * mult), 2147483647)

                record = struct.pack('<qiiiiiii', ct, open_i, high_i, low_i, close_i, volume, spread, volume)
                f.write(record)

        print(f"Written {len(bars):,} bars to {hst_path}")
        return hst_path


async def main():
    parser = argparse.ArgumentParser(description="Generate synthetic tick data for MT5 backtesting")
    parser.add_argument('--symbol', required=True, choices=list(SyntheticDataGenerator.SYMBOL_CONFIG.keys()),
                        help='Symbol to generate')
    parser.add_argument('--days', type=int, default=30, help='Number of days to generate')
    parser.add_argument('--start', help='Start date YYYY-MM-DD (default: days ago)')
    parser.add_argument('--end', help='End date YYYY-MM-DD (default: today)')
    parser.add_argument('--ticks-per-second', type=float, default=10.0, help='Tick frequency')
    parser.add_argument('--timeframes', nargs='+', type=int, default=[1, 5, 15, 60, 1440],
                        help='Timeframes in minutes')
    parser.add_argument('--output', default='data/tick', help='Output directory')
    parser.add_argument('--trend', type=float, default=0.0, help='Trend bias (-1 to 1)')

    args = parser.parse_args()

    # Determine date range
    if args.start and args.end:
        start = datetime.strptime(args.start, '%Y-%m-%d')
        end = datetime.strptime(args.end, '%Y-%m-%d')
    elif args.start:
        start = datetime.strptime(args.start, '%Y-%m-%d')
        end = start + timedelta(days=args.days)
    else:
        end = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        start = end - timedelta(days=args.days)

    print(f"Generating {args.symbol} data from {start.date()} to {end.date()}")

    generator = SyntheticDataGenerator(args.symbol, args.output)
    ticks = generator.generate_ticks(start, end, args.ticks_per_second, trend_bias=args.trend)

    if not ticks:
        print("No ticks generated!")
        return

    # Write tick data (.fxt)
    generator.write_fxt(ticks)

    # Write bar data (.hst) for each timeframe
    for tf in args.timeframes:
        bars = generator.ticks_to_bars(ticks, tf)
        generator.write_hst(bars, tf)

    print("Done!")


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())