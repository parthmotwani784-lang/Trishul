# CLAUDE.md — LEAN Bridge Module

**Module**: `bridges/lean/` — Third independent backtesting engine for Trishul research pipeline  
**Status**: Design phase (SPEC.md complete, implementation not started)  
**Priority**: P2 — after NT8/MT5 bridges stable

---

## 🎯 MODULE PURPOSE

Provide **LEAN (QuantConnect) as a validation engine** for Gate 2 (OOS) and Gate 3 (param robustness) — using Trishul's **existing tick data** (Dukascopy for CFD proxies, NT8 exports for futures) — **zero data cost**.

**Not a replacement** for NT8/MT5 — those remain source of truth for execution realism. LEAN = independent validator + CI-native automation.

---

## 📁 KEY FILES

| File | Purpose |
|------|---------|
| `SPEC.md` | Full implementation spec — read this first |
| `src/lean_engine.py` | Main `LeanEngine` class (implements `backtest()`, `parameter_sweep()`) |
| `src/cli_wrapper.py` | Subprocess `lean backtest` wrapper, timeout, error handling |
| `src/data_adapter/` | Custom data adapters (Dukascopy, NT8 export) → LEAN `PythonData` |
| `src/strategy_translator/` | Trishul strategy DSL → LEAN Python algorithm templates |
| `src/result_parser.py` | LEAN JSON output → unified `TradeList` (Quant Dash compatible) |
| `src/config.py` | Pydantic settings, symbol configs from `config/instruments.yaml` |
| `tests/` | Unit + integration tests |

---

## 🔌 INTERFACE CONTRACT

```python
# All engines implement this protocol (duck-typed)
class BacktestEngine(Protocol):
    async def backtest(
        self,
        strategy_code: str,
        strategy_type: str,        # "breakout" | "trend" | "mean_reversion"
        params: dict,
        config: BacktestConfig
    ) -> BacktestResult: ...
    
    async def parameter_sweep(
        self,
        strategy_code: str,
        strategy_type: str,
        base_params: dict,
        param_grid: dict[str, list],
        config: BacktestConfig
    ) -> list[BacktestResult]: ...
```

**LeanEngine** is instantiated in `loops/research/pipeline.py` alongside `NT8Engine`, `MT5Engine`.

---

## 📊 DATA ADAPTERS — CRITICAL MAPPINGS

### Dukascopy → LEAN Future Proxies (CFD Validation)

| Trishul CFD | Dukascopy Source | LEAN Symbol | LEAN Exchange |
|-------------|------------------|-------------|---------------|
| XAUUSD | `data/tick/dukascopy/XAUUSD/` | `GC` | COMEX |
| US30 | `data/tick/dukascopy/US30/` | `YM` | CBOT |
| US100 | `data/tick/dukascopy/USTEC/` | `NQ` | CME |
| US500 | `data/tick/dukascopy/US500/` | `ES` | CME |
| BTCUSD | `data/tick/dukascopy/BTCUSD/` | `BTCUSD` | Crypto |
| ETHUSD | `data/tick/dukascopy/ETHUSD/` | `ETHUSD` | Crypto |
| EURUSD | `data/tick/dukascopy/EURUSD/` | `6E` | CME |
| GBPUSD | `data/tick/dukascopy/GBPUSD/` | `6B` | CME |
| USDJPY | `data/tick/dukascopy/USDJPY/` | `6J` | CME |
| AUDUSD | `data/tick/dukascopy/AUDUSD/` | `6A` | CME |
| NZDUSD | `data/tick/dukascopy/NZDUSD/` | `6N` | CME |
| USDCAD | `data/tick/dukascopy/USDCAD/` | `6C` | CME |
| USDCHF | `data/tick/dukascopy/USDCHF/` | `6S` | CME |

### NT8 Export → LEAN Native Futures (Futures Validation)

| Trishul Symbol | NT8 Export Path | LEAN Symbol |
|----------------|-----------------|-------------|
| ES | `data/backtests/nt8_exports/ES/` | `ES` |
| NQ | `data/backtests/nt8_exports/NQ/` | `NQ` |
| YM | `data/backtests/nt8_exports/YM/` | `YM` |
| RTY | `data/backtests/nt8_exports/RTY/` | `RTY` |
| GC | `data/backtests/nt8_exports/GC/` | `GC` |
| SI | `data/backtests/nt8_exports/SI/` | `SI` |
| CL | `data/backtests/nt8_exports/CL/` | `CL` |
| ZB | `data/backtests/nt8_exports/ZB/` | `ZB` |
| ZN | `data/backtests/nt8_exports/ZN/` | `ZN` |
| 6E | `data/backtests/nt8_exports/6E/` | `6E` |
| 6J | `data/backtests/nt8_exports/6J/` | `6J` |
| 6A | `data/backtests/nt8_exports/6A/` | `6A` |
| 6B | `data/backtests/nt8_exports/6B/` | `6B` |
| 6C | `data/backtests/nt8_exports/6C/` | `6C` |

---

## ⚙️ CONFIGURATION

- **Engine config**: `src/config.py` → `LeanEngineConfig` (Pydantic)
- **Symbol configs**: `config/instruments.yaml` → loaded into `SymbolLeanConfig`
- **Temp projects**: `data/backtests/lean_temp/{uuid}/` — auto-cleanup on success

---

## 🧪 TESTING

```bash
# From bridges/lean/
pytest tests/ -v                    # All tests
pytest tests/test_cli_wrapper.py    # CLI integration
pytest tests/test_dukascopy_adapter.py  # Data adapter
pytest tests/test_result_parser.py  # TradeList round-trip
```

**Fixtures**: Use real Dukascopy sample in `data/tick/dukascopy/GC/` and NT8 export sample in `data/backtests/nt8_exports/ES/`.

---

## 🚀 INTEGRATION POINT

`loops/research/pipeline.py` — `ResearchPipeline` instantiates `LeanEngine` and uses it for:

- **Gate 2 (OOS)**: All 3 engines must agree on profitability
- **Gate 3 (Robustness)**: LEAN runs ±25% param sweep (50-100 variants) in minutes; NT8/MT5 spot-check failures

---

## ⚠️ GOTCHAS

1. **LEAN custom data** — `PythonData` base class, override `GetSource()`, `Reader()`, `Clone()`. Must emit `TradeBar`/`QuoteBar` at requested resolution.
2. **Continuous contracts** — NT8 exports individual contracts; adapter must stitch (back-adjusted) for LEAN.
3. **Timezone handling** — Dukascopy = UTC, NT8 = exchange local, LEAN = UTC. Normalize in adapter.
4. **Temp directory cleanup** — Use `tempfile.TemporaryDirectory()`, ensure cleanup on exception/timeout.
5. **Parallel sweeps** — Semaphore on `parallel_jobs` (default 4), each backtest subprocess isolated.
6. **lean-cli version** — Pin in `pyproject.toml`; breaking changes between major versions.

---

## 📚 REFERENCE

- [LEAN CLI docs](https://www.lean.io/docs/v2/lean-cli/getting-started)
- [Custom data in LEAN](https://www.lean.io/docs/v2/writing-algorithms/importing-data/custom-data)
- [PythonData base class](https://github.com/QuantConnect/Lean/blob/master/Algorithm/Python/PythonData.cs)
- `dash/quant_dash/core/trade_schema.py` — `TradeList`/`Trade` schema
- `bridges/nt8/python/pipeline.py` — NT8Engine reference
- `bridges/mt5/mcp_server.py` — MT5Engine reference

---

## 🛑 NEVER DO

- ❌ Buy QuantConnect futures data — use existing Dukascopy/NT8 data
- ❌ Use LEAN for live trading — Meta EA + NT8/MT5 are deployment stack
- ❌ Hardcode symbol mappings — use `config/instruments.yaml` + `SymbolLeanConfig`
- ❌ Skip temp cleanup — disk fills fast with backtest artifacts
- ❌ Assume LEAN metrics match NT8/MT5 — different engines, different fills; compare `TradeList` only