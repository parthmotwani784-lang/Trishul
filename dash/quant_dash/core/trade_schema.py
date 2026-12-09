"""
Trade Schema — Unified TradeList class for Trishul Quant Dash

Standardizes trade data from NT8, MT5, TradingView into a single format.
All downstream modules (correlation, monte_carlo, statistics, prop_simulator)
consume TradeList objects.
"""

from dataclasses import dataclass, field
from datetime import datetime, date
from decimal import Decimal
from typing import Optional
from pathlib import Path
import json
import pandas as pd
import numpy as np


@dataclass
class Trade:
    """Single trade record — normalized across all platforms."""

    # Required fields
    entry_time: datetime
    exit_time: datetime
    symbol: str
    direction: str          # 'long' or 'short'
    entry_price: float
    exit_price: float
    size: float             # contracts (futures) or lots (CFD)
    pnl: float              # net P&L including commission + swap

    # Optional fields
    commission: float = 0.0
    swap: float = 0.0
    strategy: str = ""      # strategy name
    account: str = ""       # account identifier
    ticket: str = ""        # broker ticket ID
    tags: list[str] = field(default_factory=list)  # e.g., ['breakout', '15m']

    # Computed properties
    @property
    def duration_minutes(self) -> float:
        return (self.exit_time - self.entry_time).total_seconds() / 60

    @property
    def duration_hours(self) -> float:
        return self.duration_minutes / 60

    @property
    def is_win(self) -> bool:
        return self.pnl > 0

    @property
    def is_loss(self) -> bool:
        return self.pnl < 0

    @property
    def exit_day(self) -> date:
        return self.exit_time.date()

    @property
    def entry_day(self) -> date:
        return self.entry_time.date()

    @property
    def hold_days(self) -> int:
        return (self.exit_day - self.entry_day).days

    @property
    def gross_pnl(self) -> float:
        return self.pnl + self.commission + self.swap

    @property
    def return_pct(self) -> float:
        """P&L as % of notional (approximate)."""
        notional = self.entry_price * self.size
        if notional == 0:
            return 0.0
        return (self.pnl / notional) * 100

    def to_dict(self) -> dict:
        return {
            'entry_time': self.entry_time.isoformat(),
            'exit_time': self.exit_time.isoformat(),
            'symbol': self.symbol,
            'direction': self.direction,
            'entry_price': self.entry_price,
            'exit_price': self.exit_price,
            'size': self.size,
            'pnl': self.pnl,
            'commission': self.commission,
            'swap': self.swap,
            'strategy': self.strategy,
            'account': self.account,
            'ticket': self.ticket,
            'tags': self.tags,
        }

    @classmethod
    def from_dict(cls, data: dict) -> 'Trade':
        data = data.copy()
        data['entry_time'] = pd.to_datetime(data['entry_time'])
        data['exit_time'] = pd.to_datetime(data['exit_time'])
        return cls(**data)


class TradeList:
    """
    Unified trade collection — primary data structure for Quant Dash.

    Usage:
        trades = TradeList.from_nt8_csv('backtest.csv')
        trades = TradeList.from_mt5_json('results.json')

        # Filter
        eur_trades = trades.filter(symbol='EURUSD')
        wins = trades.filter_win()
        last_month = trades.filter_date('2024-01-01', '2024-01-31')

        # Compute
        equity_curve = trades.equity_curve()
        daily_pnl = trades.daily_pnl()
        stats = trades.summary_stats()

        # Export for prop simulator
        sim_trades = trades.to_prop_simulator_format()
    """

    def __init__(self, trades: list[Trade] = None):
        self._trades = trades or []
        self._df: Optional[pd.DataFrame] = None
        self._dirty = True

    def __len__(self) -> int:
        return len(self._trades)

    def __iter__(self):
        return iter(self._trades)

    def __getitem__(self, idx) -> Trade:
        return self._trades[idx]

    def add(self, trade: Trade) -> 'TradeList':
        self._trades.append(trade)
        self._dirty = True
        return self

    def extend(self, trades: list[Trade]) -> 'TradeList':
        self._trades.extend(trades)
        self._dirty = True
        return self

    # --- Properties ---

    @property
    def trades(self) -> list[Trade]:
        return self._trades

    @property
    def df(self) -> pd.DataFrame:
        """Lazy DataFrame for vectorized operations."""
        if self._dirty or self._df is None:
            self._rebuild_df()
        return self._df

    def _rebuild_df(self):
        if not self._trades:
            self._df = pd.DataFrame(columns=[
                'entry_time', 'exit_time', 'symbol', 'direction',
                'entry_price', 'exit_price', 'size', 'pnl',
                'commission', 'swap', 'strategy', 'account', 'ticket'
            ])
        else:
            data = [t.to_dict() for t in self._trades]
            self._df = pd.DataFrame(data)
            self._df['entry_time'] = pd.to_datetime(self._df['entry_time'])
            self._df['exit_time'] = pd.to_datetime(self._df['exit_time'])
        self._dirty = False

    # --- Factory Methods ---

    @classmethod
    def from_nt8_csv(cls, path: str | Path, **kwargs) -> 'TradeList':
        """Load from NinjaTrader 8 Strategy Analyzer export CSV."""
        df = pd.read_csv(path)
        return cls._from_dataframe(df, source='nt8', **kwargs)

    @classmethod
    def from_mt5_json(cls, path: str | Path, **kwargs) -> 'TradeList':
        """Load from MT5 Bridge JSON results."""
        with open(path) as f:
            data = json.load(f)
        trades_data = data.get('trades', data) if isinstance(data, dict) else data
        return cls._from_list_of_dicts(trades_data, source='mt5', **kwargs)

    @classmethod
    def from_mt5_backtest(cls, backtest_result: dict, **kwargs) -> 'TradeList':
        """Load from MT5 MCP backtest result dict."""
        trades_data = backtest_result.get('trades', [])
        return cls._from_list_of_dicts(trades_data, source='mt5', **kwargs)

    @classmethod
    def from_tradingview_csv(cls, path: str | Path, **kwargs) -> 'TradeList':
        """Load from TradingView Strategy Tester export."""
        df = pd.read_csv(path)
        return cls._from_dataframe(df, source='tradingview', **kwargs)

    @classmethod
    def from_prop_simulator_format(cls, trades: list[dict]) -> 'TradeList':
        """Load from prop_simulator expected format."""
        return cls._from_list_of_dicts(trades, source='prop_sim')

    @classmethod
    def from_nt8_backtest(cls, source: str | Path | dict | list, **kwargs) -> 'TradeList':
        """Load from NT8 Bridge JSON backtest result (BacktestBridge.cs WriteResults format).

        Args:
            source: Path to JSON file, or dict with 'Trades' key, or list of trade dicts
        """
        # Handle dict/list input directly
        if isinstance(source, dict):
            data = source
        elif isinstance(source, list):
            # Direct list of trades
            data = {"Trades": source, "Strategy": kwargs.get('strategy', '')}
        else:
            # File path
            with open(source) as f:
                data = json.load(f)

        trades_data = data.get('Trades', data if isinstance(data, list) else [])
        strategy = data.get('Strategy', kwargs.get('strategy', ''))

        trades = []
        for t in trades_data:
            # NT8 backtest format: EntryTime, ExitTime, Direction, EntryPrice, ExitPrice, Quantity, Profit, MAE, MFE
            trade = Trade(
                entry_time=pd.to_datetime(t.get('EntryTime', t.get('entry_time'))),
                exit_time=pd.to_datetime(t.get('ExitTime', t.get('exit_time'))),
                symbol=kwargs.get('symbol', 'UNKNOWN'),
                direction=str(t.get('Direction', t.get('direction', 'long'))).lower(),
                entry_price=float(t.get('EntryPrice', t.get('entry_price', 0))),
                exit_price=float(t.get('ExitPrice', t.get('exit_price', 0))),
                size=float(t.get('Quantity', t.get('size', 1))),
                pnl=float(t.get('Profit', t.get('pnl', 0))),
                commission=float(t.get('Commission', t.get('commission', 0))),
                swap=0.0,
                strategy=strategy,
                account=kwargs.get('account', ''),
                ticket=str(t.get('Ticket', t.get('ticket', ''))),
            )
            trades.append(trade)

        return cls(trades)

    @classmethod
    def from_nautilus_json(cls, source: str | Path | list, **kwargs) -> 'TradeList':
        """Load from NautilusTrader backtest JSON results file.

        Args:
            source: Path to trades JSON file (e.g., trades_*.json), or list of trade dicts
        """
        if isinstance(source, list):
            trades_data = source
        else:
            with open(source) as f:
                trades_data = json.load(f)

        trades = []
        for t in trades_data:
            # Nautilus format: entry_time, exit_time, symbol, direction, entry_price, exit_price, size, pnl, commission, swap, strategy
            trade = Trade(
                entry_time=pd.to_datetime(t.get('entry_time')),
                exit_time=pd.to_datetime(t.get('exit_time')),
                symbol=str(t.get('symbol', '')).split('.')[0],  # Remove venue suffix
                direction=str(t.get('direction', 'long')).lower(),
                entry_price=float(t.get('entry_price', 0)),
                exit_price=float(t.get('exit_price', 0)),
                size=float(t.get('size', 1)),
                pnl=float(t.get('pnl', 0)),
                commission=float(t.get('commission', 0)),
                swap=float(t.get('swap', 0)),
                strategy=kwargs.get('strategy', t.get('strategy', '')),
                account=kwargs.get('account', ''),
                ticket=str(t.get('ticket', '')),
            )
            trades.append(trade)

        return cls(trades)

    @classmethod
    def from_nautilus_results_dir(cls, results_dir: str | Path, strategy: str = None) -> 'TradeList':
        """Load all trades from a Nautilus results directory.

        Finds the latest trades_*.json file and loads it.
        """
        results_path = Path(results_dir)
        trades_files = sorted(results_path.glob('trades_*.json'))
        if not trades_files:
            raise FileNotFoundError(f"No trades_*.json files found in {results_dir}")

        latest_file = trades_files[-1]
        return cls.from_nautilus_json(latest_file, strategy=strategy)

    @classmethod
    def _from_list_of_dicts(cls, data: list[dict], source: str, **kwargs) -> 'TradeList':
        trades = []
        for d in data:
            trades.append(cls._normalize_trade(d, source, **kwargs))
        return cls(trades)

    @classmethod
    def _from_dataframe(cls, df: pd.DataFrame, source: str, **kwargs) -> 'TradeList':
        trades = []
        for _, row in df.iterrows():
            trades.append(cls._normalize_trade(row.to_dict(), source, **kwargs))
        return cls(trades)

    @staticmethod
    def _normalize_trade(data: dict, source: str, **kwargs) -> Trade:
        """Normalize trade dict from various sources to Trade object."""

        # Column mapping per source
        mappings = {
            'nt8': {
                'entry_time': ['Entry Time', 'EntryTime', 'entry_time'],
                'exit_time': ['Exit Time', 'ExitTime', 'exit_time'],
                'symbol': ['Instrument', 'instrument', 'symbol'],
                'direction': ['Direction', 'direction', 'MarketPosition'],
                'entry_price': ['Entry Price', 'EntryPrice', 'entry_price'],
                'exit_price': ['Exit Price', 'ExitPrice', 'exit_price'],
                'size': ['Qty', 'Quantity', 'Contracts', 'size'],
                'pnl': ['Net Profit', 'NetProfit', 'PnL', 'pnl'],
                'commission': ['Commission', 'commission', 'Fees'],
                'swap': ['Swap', 'swap', 'Rollover'],
            },
            'mt5': {
                'entry_time': ['entry_time', 'open_time', 'time_open'],
                'exit_time': ['exit_time', 'close_time', 'time_close'],
                'symbol': ['symbol', 'pair'],
                'direction': ['direction', 'type', 'cmd'],
                'entry_price': ['entry_price', 'open_price', 'price_open'],
                'exit_price': ['exit_price', 'close_price', 'price_close'],
                'size': ['size', 'volume', 'lots'],
                'pnl': ['pnl', 'profit', 'net_profit'],
                'commission': ['commission', 'comm'],
                'swap': ['swap', 'rollover'],
            },
            'tradingview': {
                'entry_time': ['Date/Time', 'Entry Time', 'entry_time'],
                'exit_time': ['Exit Time', 'exit_time'],
                'symbol': ['Symbol', 'symbol'],
                'direction': ['Side', 'Direction', 'direction'],
                'entry_price': ['Entry Price', 'entry_price'],
                'exit_price': ['Exit Price', 'exit_price'],
                'size': ['Contracts', 'Size', 'size'],
                'pnl': ['Net Profit', 'Profit', 'pnl'],
                'commission': ['Commission', 'commission'],
                'swap': ['Swap', 'swap'],
            },
            'prop_sim': {
                'entry_time': ['entry_time'],
                'exit_time': ['exit_time'],
                'symbol': ['symbol'],
                'direction': ['direction'],
                'entry_price': ['entry_price'],
                'exit_price': ['exit_price'],
                'size': ['size'],
                'pnl': ['pnl'],
                'commission': ['commission'],
                'swap': ['swap'],
                'strategy': ['strategy'],
                'account': ['account'],
                'ticket': ['ticket'],
            },
        }

        mapping = mappings.get(source, mappings['prop_sim'])

        def get_val(keys: list[str], default=None):
            for k in keys:
                if k in data and data[k] not in (None, '', 'NaN'):
                    return data[k]
            return default

        # Parse direction
        direction_raw = str(get_val(mapping['direction'], 'long')).lower()
        if direction_raw in ('buy', 'long', '0', '1'):
            direction = 'long'
        elif direction_raw in ('sell', 'short', '-1'):
            direction = 'short'
        else:
            direction = 'long'

        # Parse times
        entry_time = pd.to_datetime(get_val(mapping['entry_time']))
        exit_time = pd.to_datetime(get_val(mapping['exit_time']))

        return Trade(
            entry_time=entry_time,
            exit_time=exit_time,
            symbol=str(get_val(mapping['symbol'], 'UNKNOWN')),
            direction=direction,
            entry_price=float(get_val(mapping['entry_price'], 0)),
            exit_price=float(get_val(mapping['exit_price'], 0)),
            size=float(get_val(mapping['size'], 1)),
            pnl=float(get_val(mapping['pnl'], 0)),
            commission=float(get_val(mapping['commission'], 0)),
            swap=float(get_val(mapping['swap'], 0)),
            strategy=str(get_val(mapping.get('strategy', []), '')),
            account=str(get_val(mapping.get('account', []), '')),
            ticket=str(get_val(mapping.get('ticket', []), '')),
        )

    # --- Filtering ---

    def filter(self, **criteria) -> 'TradeList':
        """Filter trades by criteria. Returns new TradeList."""
        filtered = self._trades

        if 'symbol' in criteria:
            sym = criteria['symbol']
            filtered = [t for t in filtered if t.symbol == sym]

        if 'symbols' in criteria:
            syms = set(criteria['symbols'])
            filtered = [t for t in filtered if t.symbol in syms]

        if 'direction' in criteria:
            dir_ = criteria['direction']
            filtered = [t for t in filtered if t.direction == dir_]

        if 'strategy' in criteria:
            strat = criteria['strategy']
            filtered = [t for t in filtered if t.strategy == strat]

        if 'account' in criteria:
            acc = criteria['account']
            filtered = [t for t in filtered if t.account == acc]

        if 'tag' in criteria:
            tag = criteria['tag']
            filtered = [t for t in filtered if tag in t.tags]

        if 'date_from' in criteria:
            from_date = pd.to_datetime(criteria['date_from']).date()
            filtered = [t for t in filtered if t.exit_day >= from_date]

        if 'date_to' in criteria:
            to_date = pd.to_datetime(criteria['date_to']).date()
            filtered = [t for t in filtered if t.exit_day <= to_date]

        if 'min_pnl' in criteria:
            filtered = [t for t in filtered if t.pnl >= criteria['min_pnl']]

        if 'max_pnl' in criteria:
            filtered = [t for t in filtered if t.pnl <= criteria['max_pnl']]

        if 'win_only' in criteria and criteria['win_only']:
            filtered = [t for t in filtered if t.is_win]

        if 'loss_only' in criteria and criteria['loss_only']:
            filtered = [t for t in filtered if t.is_loss]

        return TradeList(filtered)

    def filter_win(self) -> 'TradeList':
        return self.filter(win_only=True)

    def filter_loss(self) -> 'TradeList':
        return self.filter(loss_only=True)

    def filter_date(self, from_date: str, to_date: str = None) -> 'TradeList':
        return self.filter(date_from=from_date, date_to=to_date)

    def filter_symbol(self, symbol: str) -> 'TradeList':
        return self.filter(symbol=symbol)

    def filter_symbols(self, symbols: list[str]) -> 'TradeList':
        return self.filter(symbols=symbols)

    # --- Slicing ---

    def head(self, n: int) -> 'TradeList':
        return TradeList(self._trades[:n])

    def tail(self, n: int) -> 'TradeList':
        return TradeList(self._trades[-n:])

    def slice(self, start: int, end: int = None) -> 'TradeList':
        return TradeList(self._trades[start:end])

    # --- Aggregation ---

    def equity_curve(self, starting_balance: float = 100000) -> pd.Series:
        """Equity curve as pandas Series indexed by exit_time."""
        if not self._trades:
            return pd.Series(dtype=float)

        df = self.df.sort_values('exit_time')
        equity = starting_balance + df['pnl'].cumsum()
        equity.index = df['exit_time']
        return equity

    def daily_pnl(self) -> pd.Series:
        """Daily P&L series indexed by date."""
        if not self._trades:
            return pd.Series(dtype=float)

        df = self.df.copy()
        df['date'] = df['exit_time'].dt.date
        return df.groupby('date')['pnl'].sum()

    def daily_stats(self) -> pd.DataFrame:
        """Detailed daily statistics."""
        if not self._trades:
            return pd.DataFrame()

        df = self.df.copy()
        df['date'] = df['exit_time'].dt.date

        stats = df.groupby('date').agg(
            trades=('pnl', 'count'),
            daily_pnl=('pnl', 'sum'),
            wins=('pnl', lambda x: (x > 0).sum()),
            losses=('pnl', lambda x: (x < 0).sum()),
            gross_pnl=('pnl', 'sum'),
            commission=('commission', 'sum'),
            swap=('swap', 'sum'),
        ).reset_index()

        stats['win_rate'] = stats['wins'] / stats['trades'] * 100
        stats['avg_win'] = df[df['pnl'] > 0].groupby(df['date'])['pnl'].mean()
        stats['avg_loss'] = df[df['pnl'] < 0].groupby(df['date'])['pnl'].mean()

        return stats

    def summary_stats(self) -> dict:
        """Complete summary statistics for the trade list."""
        if not self._trades:
            return {}

        df = self.df
        pnl = df['pnl'].values
        wins = pnl[pnl > 0]
        losses = pnl[pnl < 0]

        total_pnl = pnl.sum()
        gross_profit = wins.sum() if len(wins) > 0 else 0
        gross_loss = losses.sum() if len(losses) > 0 else 0

        # Calculate max drawdown from equity curve
        equity = self.equity_curve(100000)
        if len(equity) > 0:
            running_max = equity.cummax()
            drawdown = (equity - running_max) / running_max * 100
            max_drawdown_pct = abs(drawdown.min())
        else:
            max_drawdown_pct = 0.0

        return {
            'total_trades': len(pnl),
            'winning_trades': len(wins),
            'losing_trades': len(losses),
            'win_rate': len(wins) / len(pnl) * 100 if len(pnl) > 0 else 0,
            'total_pnl': total_pnl,
            'gross_profit': gross_profit,
            'gross_loss': gross_loss,
            'profit_factor': abs(gross_profit / gross_loss) if gross_loss != 0 else float('inf'),
            'avg_win': wins.mean() if len(wins) > 0 else 0,
            'avg_loss': losses.mean() if len(losses) > 0 else 0,
            'largest_win': pnl.max() if len(pnl) > 0 else 0,
            'largest_loss': pnl.min() if len(pnl) > 0 else 0,
            'avg_trade': pnl.mean() if len(pnl) > 0 else 0,
            'std_pnl': pnl.std() if len(pnl) > 1 else 0,
            'total_commission': df['commission'].sum(),
            'total_swap': df['swap'].sum(),
            'symbols': df['symbol'].nunique(),
            'date_range': (df['exit_time'].min(), df['exit_time'].max()),
            'trading_days': df['exit_time'].dt.date.nunique(),
            'max_drawdown_pct': max_drawdown_pct,
        }

    # --- Export ---

    def to_prop_simulator_format(self) -> list[dict]:
        """Export format compatible with prop_simulator.run()"""
        return [t.to_dict() for t in self._trades]

    def to_dataframe(self) -> pd.DataFrame:
        return self.df.copy()

    def to_json(self, path: str | Path):
        with open(path, 'w') as f:
            json.dump([t.to_dict() for t in self._trades], f, indent=2, default=str)

    def to_csv(self, path: str | Path):
        self.df.to_csv(path, index=False)

    # --- Grouping ---

    def group_by_symbol(self) -> dict[str, 'TradeList']:
        groups = {}
        for t in self._trades:
            if t.symbol not in groups:
                groups[t.symbol] = []
            groups[t.symbol].append(t)
        return {k: TradeList(v) for k, v in groups.items()}

    def group_by_strategy(self) -> dict[str, 'TradeList']:
        groups = {}
        for t in self._trades:
            strat = t.strategy or 'unknown'
            if strat not in groups:
                groups[strat] = []
            groups[strat].append(t)
        return {k: TradeList(v) for k, v in groups.items()}

    def group_by_account(self) -> dict[str, 'TradeList']:
        groups = {}
        for t in self._trades:
            acc = t.account or 'default'
            if acc not in groups:
                groups[acc] = []
            groups[acc].append(t)
        return {k: TradeList(v) for k, v in groups.items()}

    def group_by_month(self) -> dict[str, 'TradeList']:
        groups = {}
        for t in self._trades:
            key = t.exit_time.strftime('%Y-%m')
            if key not in groups:
                groups[key] = []
            groups[key].append(t)
        return {k: TradeList(v) for k, v in groups.items()}


if __name__ == "__main__":
    # Quick test
    from datetime import datetime, timedelta

    trades = TradeList([
        Trade(
            entry_time=datetime(2024, 1, 1, 9, 30),
            exit_time=datetime(2024, 1, 1, 10, 30),
            symbol='EURUSD', direction='long',
            entry_price=1.0800, exit_price=1.0850,
            size=1.0, pnl=500, commission=7, swap=0,
            strategy='breakout_15m'
        ),
        Trade(
            entry_time=datetime(2024, 1, 1, 14, 0),
            exit_time=datetime(2024, 1, 1, 15, 0),
            symbol='EURUSD', direction='short',
            entry_price=1.0860, exit_price=1.0820,
            size=1.0, pnl=400, commission=7, swap=0,
            strategy='breakout_15m'
        ),
        Trade(
            entry_time=datetime(2024, 1, 2, 9, 30),
            exit_time=datetime(2024, 1, 2, 11, 0),
            symbol='GBPUSD', direction='long',
            entry_price=1.2600, exit_price=1.2550,
            size=1.0, pnl=-500, commission=7, swap=0,
            strategy='trend_1h'
        ),
    ])

    print("Summary:", trades.summary_stats())
    print("Daily P&L:", trades.daily_pnl())
    print("Equity Curve:", trades.equity_curve())
    print("By Symbol:", {k: len(v) for k, v in trades.group_by_symbol().items()})
    print("By Strategy:", {k: len(v) for k, v in trades.group_by_strategy().items()})
    print("Prop Sim Format:", trades.to_prop_simulator_format())