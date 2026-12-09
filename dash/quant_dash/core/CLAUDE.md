# CLAUDE.md — Quant Dash Core Module

> **Location**: `dash/quant_dash/core/`
> **Purpose**: Core data structures and computation engines for Trishul Quant Dash

---

## 🎯 MODULE OVERVIEW

The core module provides the foundational data structures and engines used by all higher-level modules (simulator, optimizer, UI).

| File | Purpose | Status |
|------|---------|--------|
| `trade_schema.py` | Unified Trade/TradeList — NT8, MT5, TV parsers | ✅ Complete |
| `correlation.py` | 5 correlation types, portfolio matrix, diverse pair finder | ✅ Complete |
| `monte_carlo.py` | Shuffle/block bootstrap/parametric, equity curves, DD dist | ✅ Complete (bug fixed) |
| `statistics.py` | P-value, Sharpe, t-stat, significance testing | ⬜ Pending |
| `prop_simulator.py` | Rule engine + coin-flip baseline | ✅ Complete (in simulator/) |

---

## 📊 TRADE SCHEMA (`trade_schema.py`)

### Trade Class
Normalized single trade across all platforms.

**Key Properties:**
- `duration_minutes`, `duration_hours`
- `is_win`, `is_loss`
- `entry_day`, `exit_day`, `hold_days`
- `gross_pnl`, `return_pct`

### TradeList Class
Primary data structure — collection of trades with vectorized operations.

**Factory Methods:**
- `from_nt8_csv(path)` — NT8 Strategy Analyzer export
- `from_mt5_json(path)` — MT5 Bridge JSON results
- `from_mt5_backtest(result)` — Direct from MCP backtest result
- `from_tradingview_csv(path)` — TV Strategy Tester export
- `from_prop_simulator_format(trades)` — Prop sim compatible format

**Filtering:**
- `filter(**criteria)` — symbol, direction, strategy, account, tag, date range, P&L
- `filter_win()`, `filter_loss()`
- `filter_date(from, to)`
- `filter_symbol(symbol)`, `filter_symbols(list)`

**Aggregation:**
- `equity_curve(starting_balance=100000)` → pd.Series
- `daily_pnl()` → pd.Series (indexed by date)
- `daily_stats()` → pd.DataFrame (trades, pnl, wins, losses, win_rate, avg_win, avg_loss)
- `summary_stats()` → dict (all key metrics)
- `to_prop_simulator_format()` → list[dict] for prop_simulator
- `to_json(path)`, `to_csv(path)`

**Grouping:**
- `group_by_symbol()`, `group_by_strategy()`, `group_by_account()`, `group_by_month()`

---

## 🔗 CORRELATION ENGINE (`correlation.py`)

### 5 Correlation Types
1. **Returns Correlation** — Pearson of daily P&L
2. **Drawdown Correlation** — Co-occurrence of drawdowns (CRITICAL for prop firms)
3. **Tail Correlation** — Correlation during worst 10% days
4. **Regime Correlation** — Conditional on market regime (trend/chop/volatile)
5. **Rolling Correlation** — Time-varying (60-day default window)

### Key Classes
- `CorrelationResult` — Single pair result with `passes_dd_corr_rule(threshold=0.5)`
- `CorrelationEngine` — Main computation class

### Key Methods
- `compute(trades_a, trades_b, name_a, name_b, regime_labels)` → CorrelationResult
- `correlation_matrix(strategies_dict, regime_labels)` → Nested dict
- `find_diverse_pairs(strategies, dd_corr_threshold=0.5, min_return_corr=-0.3)` → List of pairs
- `portfolio_correlation_report(strategies, dd_corr_threshold=0.5)` → Formatted string

### Convenience Functions
- `compute_correlation_matrix(strategies)` → pd.DataFrame (DD correlation)
- `compute_returns_correlation_matrix(strategies)` → pd.DataFrame (returns correlation)

### Hard Rule
> **Strategies with drawdown correlation > 0.5 should NOT be deployed together.**

---

## 🎲 MONTE CARLO (`monte_carlo.py`)

### Methods
1. **Shuffle** — Random permutation of trade order (preserves trade distribution)
2. **Block Bootstrap** — Resample blocks of consecutive trades (preserves autocorrelation)
3. **Parametric** — Fit distribution (normal/t-student) and sample

### Key Classes
- `MonteCarloConfig` — Configuration (n_simulations, method, block_size, starting_balance, ruin_threshold, blowup_threshold)
- `MonteCarloResult` — Full results with percentiles, probabilities, equity curves

### Key Metrics Computed
- `max_drawdown_pct` — Distribution (median, p5, p95, p99)
- `final_equity` — Distribution
- `profit_probability` — P(final_equity > starting_balance)
- `ruin_probability` — P(drawdown > ruin_threshold)
- `blowup_probability` — P(drawdown > blowup_threshold)
- `prop_firm_pass_probability` — P(meets prop firm targets)
- `expected_max_dd` — Mean of max DD distribution
- `worst_case_dd` — 99th percentile max DD

### Key Methods
- `run(trades, config)` → MonteCarloResult
- `run_prop_sim(trades, firm_config, n_simulations)` — Prop firm specific
- `equity_curves` — Sample equity curves for visualization

### Bug Fixed (2025-01)
**Issue**: `_equity_curve()` returned `np.cumsum(pnls)` instead of `starting_balance + np.cumsum(pnls)`
**Impact**: Max DD in billions %, 0% profit probability, 100% incorrect prop firm pass probability
**Fix**: Added `starting_balance +` to equity curve calculation

---

## 📈 STATISTICS (`statistics.py`) — PENDING

### Planned Functions
- `sharpe_ratio(returns, risk_free=0)` — Annualized Sharpe
- `sortino_ratio(returns, risk_free=0)` — Downside deviation
- `calmar_ratio(returns, max_dd)` — Return / max DD
- `t_statistic(returns)` — Sharpe × √(N/252) → t-stat for significance
- `p_value(t_stat, dof)` — Two-tailed p-value
- `statistical_significance(trades, min_trades=100)` — Returns (p_value, passes_gate)
- `confidence_interval(returns, confidence=0.95)` — Bootstrap CI
- `profit_factor_significance(trades)` — Test if PF > 1 significantly

---

## 🏦 PROP SIMULATOR (`../simulator/prop_simulator.py`)

See `dash/quant_dash/simulator/CLAUDE.md` for details.

---

## 🔧 USAGE EXAMPLES

### Load Trades from NT8 Backtest
```python
from dash.quant_dash.core.trade_schema import TradeList

trades = TradeList.from_nt8_csv("data/backtests/breakout_15m_NQ_20240101.csv", strategy="breakout_15m")
print(trades.summary_stats())
```

### Compute Correlation Matrix
```python
from dash.quant_dash.core.correlation import CorrelationEngine, compute_correlation_matrix

strategies = {
    "breakout_15m": trades1,
    "trend_1h": trades2,
    "meanrev_4h": trades3,
}

engine = CorrelationEngine()
report = engine.portfolio_correlation_report(strategies)
print(report)

# Find diverse pairs
pairs = engine.find_diverse_pairs(strategies)
for a, b, r in pairs:
    print(f"{a} + {b}: DD corr = {r.drawdown_corr:.3f}")
```

### Run Monte Carlo
```python
from dash.quant_dash.core.monte_carlo import MonteCarloEngine, MonteCarloConfig

config = MonteCarloConfig(
    n_simulations=10000,
    method="block_bootstrap",
    block_size=5,
    starting_balance=100000,
    ruin_threshold=0.10,
    blowup_threshold=0.20
)

engine = MonteCarloEngine()
result = engine.run(trades, config)
print(f"Profit Prob: {result.profit_probability:.1%}")
print(f"Median Max DD: {result.max_drawdown_pct['median']:.2%}")
print(f"95%ile Max DD: {result.max_drawdown_pct['p95']:.2%}")
print(f"Ruin Prob: {result.ruin_probability:.1%}")
```

---

## 🧪 TESTING

```bash
# Test trade schema
cd dash/quant_dash/core && python -m trade_schema

# Test correlation
cd dash/quant_dash/core && python -m correlation

# Test monte carlo
cd dash/quant_dash/core && python -m monte_carlo
```

All should run synthetic tests and print results.