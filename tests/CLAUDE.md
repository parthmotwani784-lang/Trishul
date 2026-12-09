# CLAUDE.md — Tests Module

> **Location**: `tests/`
> **Purpose**: Unit tests, integration tests, and validation scripts for all modules

---

## 🎯 MODULE OVERVIEW

Test suite organized by module. Run with `pytest` or module-specific runners.

---

## 🔧 TEST STRUCTURE

```
tests/
├── unit/                    # Unit tests per module
│   ├── test_trade_schema.py
│   ├── test_correlation.py
│   ├── test_monte_carlo.py
│   ├── test_statistics.py
│   ├── test_prop_simulator.py
│   ├── test_portfolio_builder.py
│   └── test_router_sim.py
├── integration/             # Integration tests
│   ├── test_nt8_bridge.py
│   ├── test_mt5_bridge.py
│   ├── test_full_pipeline.py
│   └── test_gate_validation.py
├── fixtures/                # Test data
│   ├── sample_trades_nt8.csv
│   ├── sample_trades_mt5.json
│   ├── sample_backtest_result.json
│   └── synthetic_strategies.py
└── conftest.py              # Pytest configuration
```

---

## 🚀 RUNNING TESTS

### All Tests
```bash
cd tests
pytest -v
```

### Unit Tests Only
```bash
pytest tests/unit -v
```

### Specific Module
```bash
pytest tests/unit/test_correlation.py -v
pytest tests/unit/test_monte_carlo.py -v
pytest tests/unit/test_prop_simulator.py -v
```

### Integration Tests (require NT8/MT5 running)
```bash
pytest tests/integration -v -k "not slow"
```

---

## 📋 KEY TEST CASES

### Trade Schema (`test_trade_schema.py`)
- [ ] Load NT8 CSV → TradeList
- [ ] Load MT5 JSON → TradeList
- [ ] Filter by symbol, date, strategy
- [ ] Equity curve calculation
- [ ] Daily P&L aggregation
- [ ] Summary stats match expected
- [ ] Prop simulator format export

### Correlation (`test_correlation.py`)
- [ ] Returns correlation (Pearson)
- [ ] Drawdown correlation
- [ ] Tail correlation (worst 10%)
- [ ] Regime correlation
- [ ] Rolling correlation
- [ ] Correlation matrix symmetry
- [ ] Diverse pair finder (DD corr < 0.5)
- [ ] Portfolio report generation

### Monte Carlo (`test_monte_carlo.py`)
- [ ] Shuffle method
- [ ] Block bootstrap method
- [ ] Parametric method
- [ ] Equity curve includes starting balance (BUG FIX VERIFICATION)
- [ ] Max DD distribution percentiles
- [ ] Profit probability calculation
- [ ] Ruin/blowup probability
- [ ] Prop firm pass probability
- [ ] Sample equity curves output

### Prop Simulator (`test_prop_simulator.py`)
- [ ] Phase 1 simulation
- [ ] Phase 2 simulation
- [ ] Funded account simulation
- [ ] Coin-flip baseline calculation
- [ ] Edge ratio computation
- [ ] Firm rule enforcement (daily DD, max DD, min days)
- [ ] Consistency rule
- [ ] Scaling plan
- [ ] Comparison vs coin-flip

### Gate Validation (`test_gate_validation.py`)
- [ ] Gate 1: In-sample profitability
- [ ] Gate 2: Out-of-sample profitability
- [ ] Gate 3: Param robustness (±25%)
- [ ] Gate 4: Multi-timeframe consistency
- [ ] Gate 5: Multi-instrument (20+)
- [ ] Gate 6: Statistical significance (p < 0.05)
- [ ] Gate 7: Monte Carlo 95%ile DD < daily limit
- [ ] Gate 8: Portfolio DD corr < 0.5
- [ ] Gate 9: Prop sim positive EV
- [ ] Gate 10: Paper → Live deployment

---

## 🧪 TEST DATA (Fixtures)

### Synthetic Strategies Generator
```python
# tests/fixtures/synthetic_strategies.py
def make_trend_strategy(n_days=252, win_rate=0.55, avg_win=200, avg_loss=-150):
    """Generate synthetic trend-following trades."""
    ...

def make_mean_rev_strategy(n_days=252, win_rate=0.65, avg_win=100, avg_loss=-120):
    """Generate synthetic mean reversion trades."""
    ...

def make_correlated_pair(base_strategy, correlation=0.7):
    """Generate second strategy with specified correlation to base."""
    ...
```

### Sample NT8 CSV
```
Entry Time,Exit Time,Instrument,Direction,Entry Price,Exit Price,Qty,Net Profit,Commission,Swap
2024.01.02 09:30:00,2024.01.02 11:00:00,NQ,Long,15000.25,15020.75,2,41.00,5.00,0.00
```

### Sample MT5 JSON
```json
{
  "trades": [
    {
      "entry_time": "2024-01-02T09:30:00",
      "exit_time": "2024-01-02T11:00:00",
      "symbol": "EURUSD",
      "direction": "long",
      "entry_price": 1.0950,
      "exit_price": 1.0970,
      "size": 1.0,
      "pnl": 200.0,
      "commission": 7.0,
      "swap": 0.0
    }
  ]
}
```

---

## 🔗 INTEGRATION

- **CI/CD**: Run unit tests on every commit
- **Pre-commit**: `pytest tests/unit -x` (fast)
- **Nightly**: Full integration test suite
- **Coverage**: Target > 80% for core modules

---

## 📝 STATUS

**DIRECTORY EXISTS** — Needs test files created.

Priority: Create unit tests for core modules (trade_schema, correlation, monte_carlo, prop_simulator) first.