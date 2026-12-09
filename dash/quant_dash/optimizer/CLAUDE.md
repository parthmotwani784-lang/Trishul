# CLAUDE.md — Quant Dash Optimizer Module

> **Location**: `dash/quant_dash/optimizer/`
> **Purpose**: Portfolio construction, router simulation, capital allocation

---

## 🎯 MODULE OVERVIEW

The optimizer module builds diversified portfolios and simulates the Meta EA router with firm rules.

| File | Purpose | Status |
|------|---------|--------|
| `portfolio_builder.py` | Group strategies by DD corr < 0.5, optimize allocation | ⬜ Pending |
| `router_sim.py` | Simulate Meta EA router + firm rules for payout optimization | ⬜ Pending |

---

## 📊 PORTFOLIO BUILDER (`portfolio_builder.py`) — PLANNED

### Key Functions

#### `build_portfolio(strategies, max_dd_corr=0.5, max_strategies=20)` → `Portfolio`
Constructs a diversified portfolio from candidate strategies.

**Algorithm:**
1. Compute correlation matrix (drawdown correlation)
2. Greedy selection: start with highest Sharpe strategy
3. Iteratively add strategy with lowest max DD correlation to existing portfolio
4. Stop when max_strategies reached or no strategy passes DD corr threshold

**Returns `Portfolio` with:**
- `strategies` — List of selected strategy names
- `correlation_matrix` — DD correlation matrix
- `expected_sharpe` — Portfolio Sharpe (weighted)
- `expected_max_dd` — Portfolio max DD (simulated)
- `diversification_ratio` — Sum of individual Sharpe / Portfolio Sharpe

#### `optimize_allocation(portfolio, firm_configs, total_capital)` → `AllocationPlan`
Optimizes capital allocation across strategies and firm accounts.

**Inputs:**
- `portfolio` — Selected strategies
- `firm_configs` — List of (firm, program, n_accounts) tuples
- `total_capital` — Total challenge fee budget

**Outputs:**
- Per-strategy account assignment
- Per-firm account count
- Expected monthly payouts
- Cost per payout

#### `efficient_frontier(strategies, firm_configs)` → List[Portfolio]
Generates Pareto-optimal portfolios (return vs risk).

---

## 🎯 ROUTER SIMULATOR (`router_sim.py`) — PLANNED

### Purpose
Simulates the Meta EA router logic to answer:
- Which strategy gets traded on which account?
- How many accounts per firm?
- What's the expected monthly payout?
- Cost per payout?

### Key Classes

#### `RouterConfig`
```python
@dataclass
class RouterConfig:
    strategies: dict[str, TradeList]  # Strategy name → trades
    firm_accounts: dict[str, int]     # Firm program → number of accounts
    max_positions_per_account: int
    correlation_threshold: float = 0.5
```

#### `RouterSimulator`
```python
class RouterSimulator:
    def __init__(self, config: RouterConfig):
        ...
    
    def simulate_month(self, n_days=20) -> RouterResult:
        """Simulate one month of routing."""
        ...
    
    def simulate_year(self) -> YearlyResult:
        """Simulate 12 months with strategy performance variation."""
        ...
```

### Router Logic (from Meta EA)
1. **Strategy Selection**: Each account runs ONE strategy at a time
2. **Firm Assignment**: Strategies mapped to firms based on:
   - Instrument compatibility (futures → futures firms, CFD → CFD firms)
   - DD correlation (strategies on same firm must have DD corr < 0.5)
   - EV per ticket (prefer firms with highest edge ratio)
3. **Position Sizing**: Per `config/instruments.yaml` and firm rules
4. **Kill Switches**: Daily DD, max DD, consecutive losses

### Outputs
- `monthly_payouts` — Expected payout per month
- `cost_per_payout` — Total challenge fees / payouts
- `account_utilization` — % of accounts active
- `strategy_allocation` — Which strategy on which account
- `firm_diversification` — Number of firms used

---

## 🔧 USAGE EXAMPLES (Planned)

### Build Portfolio
```python
from dash.quant_dash.optimizer.portfolio_builder import build_portfolio, optimize_allocation
from dash.quant_dash.core.correlation import CorrelationEngine

# Candidate strategies (all passed Gates 1-8)
candidates = {
    "breakout_15m_NQ": trades1,
    "trend_1h_ES": trades2,
    "meanrev_4h_GC": trades3,
    "breakout_30m_EURUSD": trades4,
    # ... 20+ strategies
}

# Build diversified portfolio
portfolio = build_portfolio(candidates, max_dd_corr=0.5, max_strategies=20)
print(f"Selected: {portfolio.strategies}")
print(f"Portfolio Sharpe: {portfolio.expected_sharpe:.2f}")
print(f"Max DD Corr: {portfolio.correlation_matrix.max().max():.3f}")
```

### Simulate Router
```python
from dash.quant_dash.optimizer.router_sim import RouterSimulator, RouterConfig

config = RouterConfig(
    strategies={name: trades for name in portfolio.strategies},
    firm_accounts={
        "FTMO_100K_2Step": 5,
        "MyForexFunds_100K": 3,
        "FundedNext_100K": 4,
        # ...
    }
)

sim = RouterSimulator(config)
yearly = sim.simulate_year()
print(f"Annual Payouts: ${yearly.total_payouts:,.0f}")
print(f"Cost/Payout: ${yearly.cost_per_payout:,.0f}")
print(f"Active Accounts: {yearly.avg_active_accounts}/{sum(config.firm_accounts.values())}")
```

---

## 📋 INTEGRATION WITH GATE

The optimizer feeds **Gate 8** (Portfolio Fit):
> "Drawdown correlation < 0.5 vs ALL existing"

And enables **Gate 9** (Prop Firm Sim) at portfolio level.

---

## 🧪 TESTING (Planned)

```bash
cd dash/quant_dash/optimizer && python -m portfolio_builder
cd dash/quant_dash/optimizer && python -m router_sim
```