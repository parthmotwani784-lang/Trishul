"""
Trade Ingestion — Load live trades from Meta EA logs and databases.

Supports multiple sources:
1. JSON log files from Meta EA (per account/strategy/date)
2. SQLite database from Meta EA
3. CSV exports
4. MT5 bridge results
"""

from dataclasses import dataclass
from datetime import datetime, date, timedelta
from typing import Optional
from pathlib import Path
import json
import logging
import pandas as pd
import sqlite3

from dash.quant_dash.core.trade_schema import TradeList, Trade

logger = logging.getLogger(__name__)


@dataclass
class LiveTradeConfig:
    """Configuration for live trade ingestion."""
    # JSON file structure: data/live/{account}/{strategy}/{date}.json
    json_root: Path = Path("data/live")

    # SQLite database: data/live/trades.db
    db_path: Optional[Path] = None

    # MT5 bridge results directory
    mt5_results_path: Optional[Path] = None


class TradeIngestor:
    """
    Ingests live trades from various sources into TradeList objects.

    Usage:
        config = LiveTradeConfig(json_root=Path("data/live"))
        ingestor = TradeIngestor(config)

        # Get trades for a specific date
        trades = ingestor.get_trades_for_date(date(2025, 1, 15))

        # Get trades for a strategy/account
        trades = ingestor.get_trades(strategy="breakout_15m", account="12345",
                                     date_from=date(2025, 1, 1), date_to=date(2025, 1, 15))
    """

    def __init__(self, config: LiveTradeConfig = None):
        self.config = config or LiveTradeConfig()
        self._db_conn = None

    def get_trades_for_date(
        self,
        target_date: date,
        account: str = None,
        strategy: str = None
    ) -> dict[tuple[str, str], TradeList]:
        """
        Get all trades for a specific date, grouped by (strategy, account).

        Returns:
            Dict of {(strategy, account): TradeList}
        """
        result = {}

        # Try JSON files first
        json_trades = self._load_from_json(target_date, account, strategy)
        for key, trades in json_trades.items():
            if key not in result:
                result[key] = trades
            else:
                result[key].extend(trades.trades)

        # Try database
        if self.config.db_path and self.config.db_path.exists():
            db_trades = self._load_from_db(target_date, account, strategy)
            for key, trades in db_trades.items():
                if key not in result:
                    result[key] = trades
                else:
                    result[key].extend(trades.trades)

        # Try MT5 bridge results
        if self.config.mt5_results_path and self.config.mt5_results_path.exists():
            mt5_trades = self._load_from_mt5(target_date, account, strategy)
            for key, trades in mt5_trades.items():
                if key not in result:
                    result[key] = trades
                else:
                    result[key].extend(trades.trades)

        return result

    def get_trades(
        self,
        strategy: str = None,
        account: str = None,
        date_from: date = None,
        date_to: date = None,
    ) -> TradeList:
        """Get trades filtered by criteria across date range."""
        if date_from is None:
            date_from = date.today() - timedelta(days=30)
        if date_to is None:
            date_to = date.today()

        all_trades = TradeList()
        current = date_from

        while current <= date_to:
            daily = self.get_trades_for_date(current, account, strategy)
            for trades in daily.values():
                all_trades.extend(trades.trades)
            current += timedelta(days=1)

        # Apply filters
        if strategy:
            all_trades = all_trades.filter(strategy=strategy)
        if account:
            all_trades = all_trades.filter(account=account)
        if date_from:
            all_trades = all_trades.filter(date_from=date_from.isoformat())
        if date_to:
            all_trades = all_trades.filter(date_to=date_to.isoformat())

        return all_trades

    def _load_from_json(
        self,
        target_date: date,
        account: str = None,
        strategy: str = None
    ) -> dict[tuple[str, str], TradeList]:
        """Load trades from JSON log files."""
        result = {}
        date_str = target_date.isoformat()

        # Structure: data/live/{account}/{strategy}/{date}.json
        if self.config.json_root.exists():
            for acc_dir in self.config.json_root.iterdir():
                if not acc_dir.is_dir():
                    continue
                if account and acc_dir.name != account:
                    continue

                for strat_dir in acc_dir.iterdir():
                    if not strat_dir.is_dir():
                        continue
                    if strategy and strat_dir.name != strategy:
                        continue

                    date_file = strat_dir / f"{date_str}.json"
                    if date_file.exists():
                        try:
                            with open(date_file) as f:
                                trades_data = json.load(f)

                            key = (strat_dir.name, acc_dir.name)
                            result[key] = TradeList.from_prop_simulator_format(trades_data)
                            logger.debug(f"Loaded {len(result[key])} trades from {date_file}")
                        except Exception as e:
                            logger.error(f"Failed to load {date_file}: {e}")

        # Also check flat structure: data/live/{date}/{account}_{strategy}.json
        flat_dir = self.config.json_root / date_str
        if flat_dir.exists() and flat_dir.is_dir():
            for file in flat_dir.glob("*.json"):
                try:
                    # Parse filename: {account}_{strategy}.json
                    stem = file.stem
                    if '_' in stem:
                        acc, strat = stem.split('_', 1)
                    else:
                        acc, strat = 'default', stem

                    if account and acc != account:
                        continue
                    if strategy and strat != strategy:
                        continue

                    with open(file) as f:
                        trades_data = json.load(f)

                    key = (strat, acc)
                    if key not in result:
                        result[key] = TradeList.from_prop_simulator_format(trades_data)
                    else:
                        result[key].extend(TradeList.from_prop_simulator_format(trades_data).trades)
                except Exception as e:
                    logger.error(f"Failed to load {file}: {e}")

        return result

    def _load_from_db(
        self,
        target_date: date,
        account: str = None,
        strategy: str = None
    ) -> dict[tuple[str, str], TradeList]:
        """Load trades from SQLite database."""
        result = {}

        if not self.config.db_path or not self.config.db_path.exists():
            return result

        try:
            conn = sqlite3.connect(self.config.db_path)
            conn.row_factory = sqlite3.Row

            query = """
                SELECT * FROM trades
                WHERE date(exit_time) = ?
            """
            params = [target_date.isoformat()]

            if account:
                query += " AND account = ?"
                params.append(account)
            if strategy:
                query += " AND strategy = ?"
                params.append(strategy)

            query += " ORDER BY exit_time"

            cursor = conn.execute(query, params)
            rows = cursor.fetchall()

            # Group by strategy/account
            grouped = {}
            for row in rows:
                key = (row['strategy'], row['account'])
                if key not in grouped:
                    grouped[key] = []
                grouped[key].append(dict(row))

            for key, trades_data in grouped.items():
                result[key] = TradeList.from_prop_simulator_format(trades_data)

            conn.close()

        except Exception as e:
            logger.error(f"Database load failed: {e}")

        return result

    def _load_from_mt5(
        self,
        target_date: date,
        account: str = None,
        strategy: str = None
    ) -> dict[tuple[str, str], TradeList]:
        """Load trades from MT5 bridge JSON results."""
        result = {}
        date_str = target_date.isoformat()

        if not self.config.mt5_results_path or not self.config.mt5_results_path.exists():
            return result

        # Look for files like: {account}_{strategy}_{date}.json
        for file in self.config.mt5_results_path.glob(f"*_{date_str}.json"):
            try:
                # Parse filename
                stem = file.stem.replace(f"_{date_str}", "")
                if '_' in stem:
                    acc, strat = stem.split('_', 1)
                else:
                    acc, strat = 'default', stem

                if account and acc != account:
                    continue
                if strategy and strat != strategy:
                    continue

                with open(file) as f:
                    data = json.load(f)

                # MT5 bridge format has 'trades' key
                trades_data = data.get('trades', data)
                key = (strat, acc)
                result[key] = TradeList.from_mt5_backtest({'trades': trades_data})

            except Exception as e:
                logger.error(f"Failed to load MT5 result {file}: {e}")

        return result

    def save_trades(
        self,
        trades: TradeList,
        account: str,
        strategy: str,
        target_date: date = None,
        format: str = "json"
    ):
        """Save trades to configured storage."""
        if target_date is None:
            target_date = date.today()

        date_str = target_date.isoformat()

        if format == "json":
            # Save to account/strategy/date.json
            out_dir = self.config.json_root / account / strategy
            out_dir.mkdir(parents=True, exist_ok=True)
            out_file = out_dir / f"{date_str}.json"

            with open(out_file, 'w') as f:
                json.dump(trades.to_prop_simulator_format(), f, indent=2, default=str)

            logger.info(f"Saved {len(trades)} trades to {out_file}")

        elif format == "sqlite":
            if not self.config.db_path:
                raise ValueError("db_path not configured")

            self._init_db()
            self._save_to_db(trades, account, strategy)

    def _init_db(self):
        """Initialize SQLite database schema."""
        if not self.config.db_path:
            return

        conn = sqlite3.connect(self.config.db_path)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS trades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                entry_time TEXT NOT NULL,
                exit_time TEXT NOT NULL,
                symbol TEXT NOT NULL,
                direction TEXT NOT NULL,
                entry_price REAL NOT NULL,
                exit_price REAL NOT NULL,
                size REAL NOT NULL,
                pnl REAL NOT NULL,
                commission REAL DEFAULT 0,
                swap REAL DEFAULT 0,
                strategy TEXT,
                account TEXT,
                ticket TEXT,
                tags TEXT
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_trades_date ON trades(date(exit_time))")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_trades_strat_acc ON trades(strategy, account)")
        conn.commit()
        conn.close()

    def _save_to_db(self, trades: TradeList, account: str, strategy: str):
        """Save trades to SQLite."""
        if not self.config.db_path:
            return

        conn = sqlite3.connect(self.config.db_path)

        for trade in trades:
            conn.execute("""
                INSERT INTO trades (
                    entry_time, exit_time, symbol, direction,
                    entry_price, exit_price, size, pnl,
                    commission, swap, strategy, account, ticket, tags
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                trade.entry_time.isoformat(),
                trade.exit_time.isoformat(),
                trade.symbol,
                trade.direction,
                trade.entry_price,
                trade.exit_price,
                trade.size,
                trade.pnl,
                trade.commission,
                trade.swap,
                strategy,
                account,
                trade.ticket,
                json.dumps(trade.tags)
            ))

        conn.commit()
        conn.close()


def create_sample_live_data(output_dir: str = "data/live", days: int = 30):
    """Create sample live trade data for testing."""
    from datetime import datetime, timedelta
    import random

    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    strategies = ["breakout_15m", "trend_1h", "meanrev_4h"]
    accounts = ["12345", "67890"]
    symbols = ["EURUSD", "GBPUSD", "USDJPY", "XAUUSD", "US30"]

    base_date = date.today() - timedelta(days=days)

    for day_offset in range(days):
        current_date = base_date + timedelta(days=day_offset)
        date_str = current_date.isoformat()

        for account in accounts:
            for strategy in strategies:
                # Random number of trades per day (0-5)
                n_trades = random.randint(0, 5)
                if n_trades == 0:
                    continue

                trades_data = []
                for i in range(n_trades):
                    hour = random.randint(0, 23)
                    minute = random.randint(0, 59)
                    entry = datetime.combine(current_date, datetime.min.time()) + timedelta(hours=hour, minutes=minute)
                    exit_time = entry + timedelta(minutes=random.randint(15, 240))

                    symbol = random.choice(symbols)
                    direction = random.choice(['long', 'short'])
                    entry_price = 1.08 + random.uniform(-0.02, 0.02)
                    exit_price = entry_price + random.uniform(-0.01, 0.01)
                    if direction == 'short':
                        entry_price, exit_price = exit_price, entry_price

                    pnl = random.uniform(-500, 800)

                    trades_data.append({
                        'entry_time': entry.isoformat(),
                        'exit_time': exit_time.isoformat(),
                        'symbol': symbol,
                        'direction': direction,
                        'entry_price': entry_price,
                        'exit_price': exit_price,
                        'size': 1.0,
                        'pnl': pnl,
                        'commission': 7.0,
                        'swap': 0.0,
                        'strategy': strategy,
                        'account': account,
                    })

                # Save
                out_dir = output_path / account / strategy
                out_dir.mkdir(parents=True, exist_ok=True)
                out_file = out_dir / f"{date_str}.json"

                with open(out_file, 'w') as f:
                    json.dump(trades_data, f, indent=2, default=str)

    print(f"Created sample live data in {output_path}")


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "create_sample":
        days = int(sys.argv[2]) if len(sys.argv) > 2 else 30
        create_sample_live_data(days=days)
    else:
        # Test ingestion
        config = LiveTradeConfig(json_root=Path("data/live"))
        ingestor = TradeIngestor(config)

        # Create sample if needed
        if not Path("data/live").exists():
            create_sample_live_data()

        # Test loading yesterday
        yesterday = date.today() - timedelta(days=1)
        trades = ingestor.get_trades_for_date(yesterday)

        print(f"Trades for {yesterday}:")
        for (strat, acc), tl in trades.items():
            print(f"  {strat} ({acc}): {len(tl)} trades")
            if len(tl) > 0:
                print(f"    Summary: {tl.summary_stats()}")