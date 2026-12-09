# CLAUDE.md — NT8 Bridge Python Pipeline

> **Location**: `bridges/nt8/python/`
> **Purpose**: Python-side pipeline for NT8 backtesting (deploy → compile → run → parse)

---

## 🎯 MODULE OVERVIEW

Python orchestrator that writes signal files, waits for NT8 addon to process, and parses results into `TradeList` format.

---

## 🔧 KEY FILES

| File | Purpose |
|------|---------|
| `pipeline.py` | Main entry point: `NT8Bridge` class, `BacktestRequest`, `BacktestResult` |
| `config.json` | Instrument specs, timeframes, session templates, defaults |
| `nt8_paths.py` | Path resolution for NT8 directories (docs, db, addons) |
| `strategy_templates/` | Jinja2 templates for generating NinjaScript strategies |

---

## 🏗️ ARCHITECTURE

```
NT8Bridge.run_backtest(request)
        │
        ▼
┌───────────────────────┐
│ 1. Validate request   │  (symbol, timeframe, dates, params)
│ 2. Render strategy    │  (Jinja2 template → .cs code)
│ 3. Write signal file  │  (compile_signal.txt JSON)
│ 4. Wait for result    │  (poll compile_signal.txt.result)
│ 5. Parse result       │  (JSON → BacktestResult)
│ 6. Convert to TradeList│  (for Quant Dash)
└───────────────────────┘
        │
        ▼
   TradeList + Metrics
```

---

## 🚀 USAGE

```python
from pipeline import NT8Bridge, BacktestRequest

bridge = NT8Bridge()

request = BacktestRequest(
    strategy_name="DonchianBreakout",
    symbol="NQ",
    timeframe="Minute15",
    start_date="2018-01-01",
    end_date="2024-12-31",
    parameters={
        "EntryPeriod": 20,
        "ExitPeriod": 10,
        "AtrPeriod": 14,
        "AtrMultiplier": 1.5,
        "RiskPerTradePct": 0.5
    }
)

result = bridge.run_backtest(request)

if result.success:
    trades = result.to_tradelist()  # TradeList for Quant Dash
    print(trades.summary_stats())
    
    # Save to backtest cache
    from dash.quant_dash.data.backtest_cache import save_backtest
    save_backtest("DonchianBreakout_NQ_15m", trades, result.metrics, request.to_metadata())
```

---

## 📋 BACKTEST REQUEST

```python
@dataclass
class BacktestRequest:
    strategy_name: str
    symbol: str
    timeframe: str          # "Tick", "Second", "Minute", "Minute5", "Minute15", "Minute30", "Hour", "Hour4", "Day"
    start_date: str         # "YYYY-MM-DD"
    end_date: str           # "YYYY-MM-DD"
    parameters: dict        # Strategy-specific params
    commission: float = 2.50
    slippage_ticks: int = 1
    session_template: str = "CME US Index Futures RTH"
    data_source: str = "CME"  # "CME", "Kinetick", "Rithmic"
```

---

## 📋 BACKTEST RESULT

```python
@dataclass
class BacktestResult:
    success: bool
    strategy_name: str
    compile_success: bool
    backtest_success: bool
    metrics: dict           # net_profit, max_drawdown, profit_factor, sharpe, total_trades, win_rate, etc.
    equity_curve: list[float]
    trades: list[dict]      # Raw trade dicts from NT8
    result_file_path: str
    timestamp: str
    error: str = ""
    
    def to_tradelist(self) -> TradeList:
        """Convert to Quant Dash TradeList."""
        return TradeList.from_nt8_backtest(self.trades, strategy=self.strategy_name)
```

---

## ⚙️ CONFIG (`config.json`)

```json
{
  "nt8_paths": {
    "documents": "~/Documents/NinjaTrader 8",
    "strategies": "bin/Custom/Strategies",
    "addons": "bin/Custom/AddOns/TrishulBridge",
    "backtest_db": "db/backtest",
    "signal_file": "compile_signal.txt"
  },
  "instruments": {
    "NQ": {"tick_size": 0.25, "tick_value": 5.0, "point_value": 20.0, "margin_intraday": 500, "session_template": "CME US Index Futures RTH"},
    "ES": {"tick_size": 0.25, "tick_value": 12.5, "point_value": 50.0, "margin_intraday": 500, "session_template": "CME US Index Futures RTH"},
    ...
  },
  "timeframes": {
    "Minute15": {"type": "Minute", "value": 15},
    "Minute30": {"type": "Minute", "value": 30},
    "Hour": {"type": "Minute", "value": 60},
    "Hour4": {"type": "Minute", "value": 240},
    "Day": {"type": "Day", "value": 1}
  },
  "session_templates": {
    "CME US Index Futures RTH": "CME US Index Futures RTH",
    "CME US Index Futures ETH": "CME US Index Futures ETH",
    "CME Metals Futures RTH": "CME Metals Futures RTH",
    "Default 24/7": "Default 24/7"
  },
  "defaults": {
    "commission": 2.50,
    "slippage_ticks": 1,
    "backtest_timeout": 300
  }
}
```

---

## 🧪 STRATEGY TEMPLATES

Located in `strategy_templates/`:
- `donchian_breakout.cs.j2` — Donchian channel breakout with ATR trailing
- `ema_crossover.cs.j2` — EMA crossover with ATR stop
- `opening_range_breakout.cs.j2` — ORB with VWAP filter
- `mean_reversion.cs.j2` — RSI/Bollinger mean reversion

Template variables: `strategy_name`, `parameters` (dict), `symbol`, `timeframe`.

---

## 🔧 PATH RESOLUTION (`nt8_paths.py`)

```python
def get_nt8_documents() -> Path:
    """Resolve NT8 Documents folder (handles Windows/macOS)."""
    ...

def get_signal_file() -> Path:
    """Path to compile_signal.txt."""
    ...

def get_result_file() -> Path:
    """Path to compile_signal.txt.result."""
    ...

def get_backtest_db() -> Path:
    """Path to NT8 backtest database."""
    ...
```

---

## 🐛 TROUBLESHOOTING

| Issue | Solution |
|-------|----------|
| Signal file not processed | NT8 not running, addon not loaded, antivirus blocking FileSystemWatcher |
| Compile errors | Check `result.error`, verify strategy compiles in NinjaScript Editor (F5) |
| Backtest timeout | Increase `backtest_timeout` in config, check data availability |
| No trades in result | Strategy logic error, check date range, session template |
| Path errors | Run `python -c "from nt8_paths import *; print(get_nt8_documents())"` |

---

## 🔗 INTEGRATION

- **Output**: `TradeList` → `dash.quant_dash.core.trade_schema`
- **Cache**: `dash.quant_dash.data.backtest_cache.save_backtest()`
- **Correlation**: `dash.quant_dash.core.correlation.CorrelationEngine`
- **Monte Carlo**: `dash.quant_dash.core.monte_carlo.MonteCarloEngine`
- **Prop Sim**: `dash.quant_dash.simulator.prop_simulator.run()`

---

## 📝 STATUS

**EXISTS** — `pipeline.py`, `config.json`, `nt8_paths.py` implemented.

Key functions verified:
- Signal file protocol (JSON)
- Result parsing (metrics, equity curve, trades)
- TradeList conversion
- Path resolution