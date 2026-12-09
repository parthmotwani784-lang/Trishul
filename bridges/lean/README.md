# Trishul LEAN Bridge

**Independent backtesting validator** for the Trishul research pipeline — uses QuantConnect's LEAN engine with Trishul's existing tick data (zero data cost).

## Purpose

Provides a **third independent backtesting engine** (alongside NT8 and MT5) for:
- **Gate 2 (Out-of-Sample)**: Cross-engine validation — all 3 engines must agree
- **Gate 3 (Parameter Robustness)**: ±25% param sweeps in minutes (vs hours on NT8)
- **CI/CD automation**: `lean backtest` runs headless in Docker/CI

## Key Design Decision

**No QuantConnect data purchases.** Uses Trishul's existing data:
- **Dukascopy ticks** → CFD proxy validation (XAUUSD→GC, US30→YM, etc.)
- **NT8 exports** → Native futures validation (ES, NQ, GC, CL, etc.)

## Installation

```bash
# From Trishul repo root
cd bridges/lean
pip install -e ".[dev]"
```

Requires `lean-cli` installed and in PATH:
```bash
pip install lean-cli
lean --version  # Should show 2.x.x
```

## Quick Test

```bash
# Run tests
pytest tests/ -v

# Manual CLI test
lean backtest --project ./test_project --output ./results
```

## Architecture

```
loops/research/pipeline.py
        │
        ├── NT8Engine
        ├── MT5Engine
        └── LeanEngine ◄─── THIS MODULE
                │
                ├── cli_wrapper.py       # subprocess lean backtest
                ├── data_adapter/        # Dukascopy/NT8 → LEAN PythonData
                ├── strategy_translator/ # Trishul DSL → LEAN algorithm
                └── result_parser.py     # LEAN JSON → TradeList
```

## Data Mappings

### CFD Proxies (Dukascopy → LEAN Future)

| Trishul CFD | Dukascopy Symbol | LEAN Symbol | Exchange |
|-------------|------------------|-------------|----------|
| XAUUSD | XAUUSD | GC | COMEX |
| US30 | US30 | YM | CBOT |
| US100 | USTEC | NQ | CME |
| US500 | US500 | ES | CME |
| BTCUSD | BTCUSD | BTCUSD | Crypto |
| ETHUSD | ETHUSD | ETHUSD | Crypto |
| EURUSD | EURUSD | 6E | CME |
| GBPUSD | GBPUSD | 6B | CME |
| USDJPY | USDJPY | 6J | CME |
| AUDUSD | AUDUSD | 6A | CME |
| NZDUSD | NZDUSD | 6N | CME |
| USDCAD | USDCAD | 6C | CME |
| USDCHF | USDCHF | 6S | CME |

### Native Futures (NT8 Export → LEAN)

| Symbol | NT8 Export Path | LEAN Symbol |
|--------|-----------------|-------------|
| ES | `data/backtests/nt8_exports/ES/` | ES |
| NQ | `data/backtests/nt8_exports/NQ/` | NQ |
| YM | `data/backtests/nt8_exports/YM/` | YM |
| RTY | `data/backtests/nt8_exports/RTY/` | RTY |
| GC | `data/backtests/nt8_exports/GC/` | GC |
| SI | `data/backtests/nt8_exports/SI/` | SI |
| CL | `data/backtests/nt8_exports/CL/` | CL |
| ZB | `data/backtests/nt8_exports/ZB/` | ZB |
| ZN | `data/backtests/nt8_exports/ZN/` | ZN |
| 6E | `data/backtests/nt8_exports/6E/` | 6E |
| 6J | `data/backtests/nt8_exports/6J/` | 6J |
| 6A | `data/backtests/nt8_exports/6A/` | 6A |
| 6B | `data/backtests/nt8_exports/6B/` | 6B |
| 6C | `data/backtests/nt8_exports/6C/` | 6C |

## Configuration

Engine config: `src/config.py` → `LeanEngineConfig` (Pydantic)
Symbol configs: `config/instruments.yaml` → loaded into `SymbolLeanConfig`

## Development

```bash
# Format
ruff format src/ tests/
black src/ tests/

# Lint
ruff check src/ tests/

# Type check
mypy src/

# Test with coverage
pytest tests/ --cov=src/trishul_lean_bridge --cov-report=term-missing
```

## Documentation

- `SPEC.md` — Full implementation specification
- `CLAUDE.md` — Agent context for this module
- `bridges/nt8/CLAUDE.md` — NT8 bridge reference
- `bridges/mt5/CLAUDE.md` — MT5 bridge reference

## License

MIT — Part of Trishul Autonomous Trading Factory