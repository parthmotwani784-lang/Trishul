# CLAUDE.md — Quant Dash Data Module

> **Location**: `dash/quant_dash/data/`
> **Purpose**: Data management, caching, backtest results storage

---

## 🎯 MODULE OVERVIEW

Manages all data for Quant Dash: backtest results cache, live trade logs, instrument specs.

| File | Purpose | Status |
|------|---------|--------|
| `backtest_cache.py` | Cache backtest results with versioning | ⬜ Pending |
| `live_trades.py` | Ingest live trades from Meta EA | ⬜ Pending |
| `instrument_specs.py` | Load config/instruments.yaml | ⬜ Pending |

---

## 📁 DATA STRUCTURE

```
data/
├── backtests/              # Versioned backtest results
│   ├── {strategy_name}/
│   │   ├── {timestamp}.json    # Full TradeList + metrics
│   │   └── latest.json         # Symlink to latest
├── live/                   # Live trade logs from EA
│   ├── {account_id}/
│   │   ├── {date}.jsonl        # Daily trade log
│   │   └── equity.jsonl        # Equity curve
└── cache/                  # Computed caches
    ├── correlation_matrix.pkl
    ├── monte_carlo_results.pkl
    └── prop_sim_results.pkl
```

---

## 🔧 BACKTEST CACHE (`backtest_cache.py`) — PLANNED

### Key Functions

#### `save_backtest(strategy_name, trades, metrics, metadata)` → `path`
Saves backtest with timestamp and metadata.

**Metadata includes:**
- `strategy_name`, `symbol`, `timeframe`
- `date_from`, `date_to`
- `data_source` (NT8/MT5/TV)
- `commission_included`, `slippage_included`
- `git_commit` — Code version
- `config_hash` — Hash of relevant config files

#### `load_latest(strategy_name)` → `(TradeList, metrics, metadata)`
Loads most recent backtest for a strategy.

#### `load_backtest(path)` → `(TradeList, metrics, metadata)`
Loads specific backtest file.

#### `list_backtests(strategy_name)` → `list[dict]`
Lists all backtests for a strategy with timestamps and key metrics.

#### `compare_versions(strategy_name, version_a, version_b)` → `Comparison`
Compares two backtest versions (metrics diff, trade diff).

---

## 📈 LIVE TRADES (`live_trades.py`) — PLANNED

### Key Functions

#### `ingest_live_trade(account_id, trade_dict)`
Appends trade to daily JSONL file.

#### `get_live_equity(account_id)` → `pd.Series`
Loads equity curve for account.

#### `get_daily_pnl(account_id, date)` → `float`
Gets daily P&L for audit agent comparison.

#### `sync_from_ea(account_id)` → `int`
Pulls new trades from Meta EA (via file watch or API).

---

## 📋 INSTRUMENT SPECS (`instrument_specs.py`) — PLANNED

### Key Functions

#### `load_instruments()` → `dict`
Loads `config/instruments.yaml` as typed config objects.

#### `get_futures_specs()` → `dict`
Returns futures instruments dict.

#### `get_cfd_specs()` → `dict`
Returns CFD instruments dict.

#### `get_session(symbol, session_name)` → `dict`
Returns session config for symbol.

#### `get_asset_class(symbol)` → `str`
Returns asset class grouping for multi-instrument testing.

---

## 🔧 USAGE EXAMPLES (Planned)

```python
from dash.quant_dash.data.backtest_cache import save_backtest, load_latest
from dash.quant_dash.data.instrument_specs import load_instruments

# Save backtest
save_backtest(
    strategy_name="breakout_15m_NQ",
    trades=trades,
    metrics=trades.summary_stats(),
    metadata={
        "symbol": "NQ",
        "timeframe": "15m",
        "date_from": "2018-01-01",
        "date_to": "2024-12-31",
        "data_source": "NT8",
        "commission_included": True,
        "slippage_included": True,
    }
)

# Load latest
trades, metrics, meta = load_latest("breakout_15m_NQ")

# Get instrument specs
specs = load_instruments()
nq = specs['futures']['NQ']
print(f"Tick value: ${nq['tick_value']}, Commission: ${nq['commission_per_contract']}")
```