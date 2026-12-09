# LEAN Bridge Adapter Spec — Trishul Research Pipeline

**Status**: Design (not yet implemented)  
**Priority**: P2 (after NT8/MT5 bridges stable)  
**Owner**: Research Loop agent

---

## 🎯 Purpose

Provide a **third independent backtesting engine** for Gate 2 (OOS) and Gate 3 (param robustness) validation — using Trishul's existing tick data (Dukascopy for CFD proxies, NT8-exported for futures) — **zero data cost**.

---

## 🏗️ Architecture

```
loops/research/pipeline.py
        │
        ├── NT8Engine
        ├── MT5Engine
        └── LeanEngine ◄─── NEW
                │
                ├── LeanCLIWrapper       # subprocess lean backtest
                ├── CustomDataAdapter    # feeds Trishul ticks → LEAN
                ├── StrategyTranslator   # Trishul strategy → LEAN algorithm
                └── ResultParser         # LEAN JSON → unified TradeList
```

---

## 📁 File Structure

```
bridges/lean/
├── SPEC.md                          # This file
├── CLAUDE.md                        # Module context for agents
├── pyproject.toml                   # lean-cli, pandas, numpy, pydantic
├── src/
│   ├── __init__.py
│   ├── lean_engine.py               # Main LeanEngine class
│   ├── cli_wrapper.py               # subprocess lean backtest --output
│   ├── data_adapter/
│   │   ├── __init__.py
│   │   ├── base.py                  # AbstractCustomData (LEAN interface)
│   │   ├── dukascopy_adapter.py     # CFD proxy: XAUUSD → GC, US30 → YM, etc.
│   │   ├── nt8_export_adapter.py    # Futures: ES, NQ, CL, GC, etc. from NT8 export
│   │   └── registry.py              # Symbol → adapter mapping
│   ├── strategy_translator/
│   │   ├── __init__.py
│   │   ├── base.py                  # AbstractStrategyTranslator
│   │   ├── breakout.py              # Breakout strategy → LEAN
│   │   ├── trend.py                 # Trend strategy → LEAN
│   │   └── mean_reversion.py        # Mean reversion → LEAN
│   ├── result_parser.py             # LEAN backtest JSON → TradeList
│   └── config.py                    # LeanEngineConfig (Pydantic)
├── tests/
│   ├── test_cli_wrapper.py
│   ├── test_dukascopy_adapter.py
│   ├── test_nt8_export_adapter.py
│   ├── test_strategy_translator.py
│   └── test_result_parser.py
└── scripts/
    ├── generate_lean_project.py     # Creates temp LEAN project for backtest
    └── clean_lean_projects.py       # Cleanup temp dirs
```

---

## 🔌 Interface Contract (LeanEngine)

```python
# bridges/lean/src/lean_engine.py

from dataclasses import dataclass
from typing import Literal
from dash.quant_dash.core.trade_schema import TradeList

@dataclass
class LeanBacktestConfig:
    symbol: str                    # Trishul symbol: "GC", "XAUUSD", "ES"
    data_source: Literal["dukascopy", "nt8_export"]
    start_date: str                # "2018-01-01"
    end_date: str                  # "2024-12-31"
    resolution: Literal["tick", "second", "minute", "hour", "daily"] = "tick"
    cash: float = 100_000
    leverage: float = 1.0
    commission_per_contract: float = 0.0
    slippage_ticks: int = 1

@dataclass
class LeanBacktestResult:
    success: bool
    trade_list: TradeList | None
    metrics: dict                  # Sharpe, DD, PF, etc. from LEAN
    equity_curve: list[float]
    error: str | None = None

class LeanEngine:
    """Third independent backtesting engine for Trishul gates."""
    
    async def backtest(
        self,
        strategy_code: str,        # Trishul strategy DSL or Python class
        strategy_type: Literal["breakout", "trend", "mean_reversion"],
        params: dict,
        config: LeanBacktestConfig
    ) -> LeanBacktestResult:
        """
        1. Translate strategy to LEAN algorithm (Python)
        2. Generate temp LEAN project with custom data config
        3. Run `lean backtest` subprocess
        4. Parse results → TradeList
        """
        ...
    
    async def parameter_sweep(
        self,
        strategy_code: str,
        strategy_type: str,
        base_params: dict,
        param_grid: dict[str, list],  # {"lookback": [10, 20, 30], ...}
        config: LeanBacktestConfig
    ) -> list[LeanBacktestResult]:
        """Run grid search for Gate 3 (±25% robustness). Parallelizable."""
        ...
```

---

## 📊 Custom Data Adapters

### Dukascopy Adapter (CFD Proxies)

| Trishul CFD | Dukascopy Symbol | LEAN Future Proxy | Rationale |
|-------------|------------------|-------------------|-----------|
| XAUUSD | XAUUSD | GC (COMEX Gold) | Same underlying |
| US30 | US30 | YM (CBOT Mini Dow) | Same index |
| US100 | USTEC | NQ (CME Nasdaq) | Same index |
| US500 | US500 | ES (CME S&P 500) | Same index |
| BTCUSD | BTCUSD | BTCUSD (Crypto) | Native in LEAN |
| ETHUSD | ETHUSD | ETHUSD (Crypto) | Native in LEAN |
| EURUSD | EURUSD | 6E (CME Euro FX) | Same pair |
| GBPUSD | GBPUSD | 6B (CME GBP FX) | Same pair |
| USDJPY | USDJPY | 6J (CME JPY FX) | Same pair |
| AUDUSD | AUDUSD | 6A (CME AUD FX) | Same pair |
| NZDUSD | NZDUSD | 6N (CME NZD FX) | Same pair |
| USDCAD | USDCAD | 6C (CME CAD FX) | Same pair |
| USDCHF | USDCHF | 6S (CME CHF FX) | Same pair |

**Implementation**: `DukascopyCustomData` extends `PythonData` — reads `.csv`/.`h5` tick files from `data/tick/dukascopy/{symbol}/`, emits `TradeBar`/`QuoteBar` at requested resolution.

### NT8 Export Adapter (Native Futures)

| Trishul Symbol | NT8 Instrument | LEAN Future | Data Source |
|----------------|----------------|-------------|-------------|
| ES | ES 09-24 | ES | NT8 Strategy Analyzer export |
| NQ | NQ 09-24 | NQ | NT8 export |
| YM | YM 09-24 | YM | NT8 export |
| RTY | RTY 09-24 | RTY | NT8 export |
| GC | GC 12-24 | GC | NT8 export |
| SI | SI 12-24 | SI | NT8 export |
| CL | CL 12-24 | CL | NT8 export |
| ZB | ZB 12-24 | ZB | NT8 export |
| ZN | ZN 12-24 | ZN | NT8 export |
| 6E | 6E 12-24 | 6E | NT8 export |
| 6J | 6J 12-24 | 6J | NT8 export |
| 6A | 6A 12-24 | 6A | NT8 export |
| 6B | 6B 12-24 | 6B | NT8 export |
| 6C | 6C 12-24 | 6C | NT8 export |

**Implementation**: `NT8ExportCustomData` reads exported CSV/JSON from `data/backtests/nt8_exports/{symbol}/`, handles continuous contract stitching (back-adjusted).

---

## 🧩 Strategy Translators

Each Trishul strategy type maps to a LEAN algorithm template:

```python
# bridges/lean/src/strategy_translator/breakout.py

BREAKOUT_TEMPLATE = '''
from AlgorithmImports import *

class {class_name}(QCAlgorithm):
    def Initialize(self):
        self.SetStartDate({start_year}, {start_month}, {start_day})
        self.SetEndDate({end_year}, {end_month}, {end_day})
        self.SetCash({cash})
        
        # Add custom data
        self.AddData({data_class}, "{symbol}", Resolution.{resolution})
        self.{symbol} = self.Securities["{symbol}"]
        
        # Parameters
        self.lookback = {lookback}
        self.atr_period = {atr_period}
        self.atr_mult = {atr_mult}
        self.risk_pct = {risk_pct}
        
        # Indicators
        self.atr = self.ATR("{symbol}", self.atr_period, MovingAverageType.Wilders)
        self.highest = self.MAX("{symbol}", self.lookback, Resolution.Daily)
        self.lowest = self.MIN("{symbol}", self.lookback, Resolution.Daily)
        
    def OnData(self, data):
        if not data.ContainsKey("{symbol}"): return
        bar = data["{symbol}"]
        
        # Entry logic
        if not self.Portfolio.Invested:
            if bar.Close > self.highest.Current.Value:
                self.Buy("{symbol}", self.CalculatePositionSize())
            elif bar.Close < self.lowest.Current.Value:
                self.Sell("{symbol}", self.CalculatePositionSize())
        
        # Exit logic (ATR trailing)
        ...
    
    def CalculatePositionSize(self):
        return int(self.Portfolio.TotalPortfolioValue * self.risk_pct / (self.atr.Current.Value * self.atr_mult))
'''
```

**Supported strategy types** (extensible):
- `breakout` — Donchian, Keltner, Opening Range
- `trend` — MA crossover, SuperTrend, Chandelier
- `mean_reversion` — RSI, Bollinger, VWAP reversion

---

## 📈 Result Parser → Unified TradeList

```python
# bridges/lean/src/result_parser.py

from dash.quant_dash.core.trade_schema import TradeList, Trade

def parse_lean_results(lean_result_dir: Path) -> TradeList:
    """
    LEAN backtest produces:
    - {strategy}/backtests/{timestamp}/results.json
    - {strategy}/backtests/{timestamp}/trades.json
    
    Map to TradeList:
    - entry_time, exit_time (UTC)
    - symbol, direction (long/short)
    - entry_price, exit_price
    - quantity, commission, slippage
    - pnl, mae, mfe
    - strategy_id, backtest_id
    """
    trades_json = lean_result_dir / "trades.json"
    trades = json.loads(trades_json.read_text())
    
    trade_list = []
    for t in trades:
        trade_list.append(Trade(
            entry_time=pd.Timestamp(t["EntryTime"]),
            exit_time=pd.Timestamp(t["ExitTime"]),
            symbol=t["Symbol"].replace(" ", ""),  # "GC 12-24" → "GC"
            direction="long" if t["Direction"] == 1 else "short",
            entry_price=t["EntryPrice"],
            exit_price=t["ExitPrice"],
            quantity=abs(t["Quantity"]),
            commission=t["Commission"],
            slippage=t.get("Slippage", 0),
            pnl=t["ProfitLoss"],
            mae=t.get("MAE", 0),
            mfe=t.get("MFE", 0),
            strategy_id=t.get("StrategyId", "lean_backtest"),
            backtest_id=t.get("BacktestId", "")
        ))
    
    return TradeList(trades=trade_list)
```

---

## ⚙️ Configuration

```python
# bridges/lean/src/config.py

from pydantic import BaseModel, Field
from typing import Literal

class LeanEngineConfig(BaseModel):
    lean_cli_path: str = "lean"                    # Assumes in PATH
    temp_project_root: str = "data/backtests/lean_temp"
    data_root: str = "data/tick"                   # Dukascopy + NT8 exports
    default_cash: float = 100_000
    default_leverage: float = 1.0
    parallel_jobs: int = 4                         # For param sweeps
    timeout_seconds: int = 300                     # Per backtest
    cleanup_temp: bool = True
    
    # Cost models (overridden per-symbol in config/instruments.yaml)
    default_commission_per_contract: float = 2.50  # Futures
    default_slippage_ticks: int = 1

class SymbolLeanConfig(BaseModel):
    symbol: str
    lean_symbol: str                               # "GC", "ES", "6E"
    data_source: Literal["dukascopy", "nt8_export"]
    data_path_template: str                        # "dukascopy/{symbol}/*.csv"
    commission_per_contract: float
    slippage_ticks: int
    tick_size: float
    tick_value: float
    trading_hours: str                             # "CME" or "24/5"
```

---

## 🧪 Testing Requirements

| Test | Description |
|------|-------------|
| `test_cli_wrapper.py` | `lean backtest` runs, produces JSON, handles errors |
| `test_dukascopy_adapter.py` | Reads sample Dukascopy CSV → emits TradeBars at tick/second/minute |
| `test_nt8_export_adapter.py` | Reads NT8 export → continuous contract stitching correct |
| `test_strategy_translator.py` | Each template generates valid LEAN Python, compiles |
| `test_result_parser.py` | LEAN trades.json → TradeList round-trip, metrics match |
| **Integration** | Full pipeline: strategy → translate → backtest → parse → Gate 3 sweep |

---

## 📦 Dependencies

```toml
# bridges/lean/pyproject.toml

[project]
name = "trishul-lean-bridge"
version = "0.1.0"
requires-python = ">=3.10"
dependencies = [
    "lean-cli>=2.0.0",          # CLI wrapper
    "pandas>=2.0",
    "numpy>=1.24",
    "pydantic>=2.0",
    "pydantic-settings>=2.0",
    "structlog>=24.0",
    "pyyaml>=6.0",
]

[project.optional-dependencies]
dev = [
    "pytest>=7.0",
    "pytest-asyncio>=0.21",
    "pytest-mock>=3.12",
    "ruff>=0.3",
    "black>=23.0",
    "mypy>=1.0",
]
```

---

## 🔄 Integration with Research Pipeline

```python
# loops/research/pipeline.py (excerpt)

class ResearchPipeline:
    def __init__(self):
        self.engines = {
            "nt8": NT8Engine(),
            "mt5": MT5Engine(),
            "lean": LeanEngine(),      # NEW
        }
    
    async def run_gate_2_oos(self, strategy, params) -> GateResult:
        """OOS test requires ALL engines to agree."""
        results = {}
        for name, engine in self.engines.items():
            result = await engine.backtest(strategy, params, oos_config)
            results[name] = result
        
        # All must be profitable
        if all(r.trade_list and r.trade_list.total_pnl > 0 for r in results.values()):
            return GateResult.PASS
        return GateResult.FAIL
    
    async def run_gate_3_robustness(self, strategy, base_params) -> GateResult:
        """±25% param sweep — LEAN runs 100x faster than NT8."""
        # Use LEAN for the heavy lifting
        lean_results = await self.engines["lean"].parameter_sweep(
            strategy, base_params, param_grid=pct_grid(base_params, 0.25)
        )
        
        # Spot-check with NT8/MT5 on failing variants
        for r in lean_results:
            if not r.trade_list or r.trade_list.total_pnl <= 0:
                # Verify with primary engine
                nt8_result = await self.engines["nt8"].backtest(...)
                if nt8_result.trade_list.total_pnl > 0:
                    # Disagreement → flag for review
                    return GateResult.REVIEW
                return GateResult.FAIL
        return GateResult.PASS
```

---

## 🚀 Implementation Order

| Phase | Tasks | Est. Effort |
|-------|-------|-------------|
| **1. Foundation** | `LeanEngine` skeleton, `cli_wrapper`, `config`, `pyproject.toml` | 2 days |
| **2. Data Adapters** | `DukascopyCustomData`, `NT8ExportCustomData`, registry | 3 days |
| **3. Strategy Translators** | Base + 3 templates (breakout, trend, mean_reversion) | 2 days |
| **4. Result Parser** | LEAN JSON → TradeList, metrics extraction | 1 day |
| **5. Integration** | Wire into `ResearchPipeline`, Gate 2/3 runners | 1 day |
| **6. Tests** | Unit + integration tests, sample data fixtures | 2 days |
| **Total** | | **~11 days** |

---

## 🎯 Success Criteria

- [ ] `LeanEngine.backtest()` returns `TradeList` compatible with Quant Dash
- [ ] Gate 2 (OOS): LEAN + NT8 + MT5 all agree on 10/10 test strategies
- [ ] Gate 3 (±25%): LEAN completes 50-variant sweep in <5 min (vs 2+ hrs NT8)
- [ ] Zero data cost — uses existing `data/tick/` and `data/backtests/nt8_exports/`
- [ ] All tests pass, typed, linted (ruff, mypy, black)

---

## 📝 Notes for Implementing Agent

1. **Read `bridges/nt8/CLAUDE.md` and `bridges/mt5/CLAUDE.md` first** — follow same patterns
2. **Start with `lean backtest --help`** — understand CLI flags, output structure
3. **Use `data/tick/dukascopy/GC/` as test fixture** — real Dukascopy sample
4. **LEAN custom data** — study `PythonData` base class, `Reader` method, `GetSource`
5. **Temp project cleanup** — use `tempfile.TemporaryDirectory()`, ensure cleanup on exception
6. **Parallel param sweeps** — `asyncio.gather` with semaphore for `parallel_jobs` limit
7. **Structured logging** — every backtest logs: symbol, params, engine, duration, result

---

## 🔗 Related Files

- `dash/quant_dash/core/trade_schema.py` — TradeList definition
- `config/instruments.yaml` — Symbol specs, costs, sessions
- `loops/research/pipeline.py` — ResearchPipeline integration point
- `bridges/nt8/python/pipeline.py` — NT8Engine reference implementation
- `bridges/mt5/mcp_server.py` — MT5Engine reference implementation