# CLAUDE.md — Quant Dash Simulator Module

> **Location**: `dash/quant_dash/simulator/`
> **Purpose**: Prop firm rule engine, coin-flip baseline, strategy validation against firm rules

---

## 🎯 MODULE OVERVIEW

The simulator module implements the complete prop firm rule engine. It validates strategies against real firm rules and computes the coin-flip baseline for comparison.

| File | Purpose | Status |
|------|---------|--------|
| `prop_simulator.py` | Full rule engine, coin-flip baseline, multi-phase simulation | ✅ Complete |
| `firm_rules.py` | Firm rule data classes (load from config/firms.yaml) | ⬜ Pending |
| `phase_simulator.py` | Phase 1/2/funded simulation logic | ⬜ In prop_simulator.py |

---

## 🏦 PROP SIMULATOR (`prop_simulator.py`)

### Key Classes

#### `FirmRules` (dataclass)
Complete firm configuration loaded from `config/firms.yaml`:
```python
@dataclass
class FirmRules:
    firm_name: str
    program_name: str
    fee: float
    phase_1: PhaseRules
    phase_2: PhaseRules
    funded: FundedRules
    restrictions: Restrictions
```

#### `PhaseRules`
```python
@dataclass
class PhaseRules:
    target_pct: float      # e.g., 8% = 0.08
    max_dd_pct: float      # e.g., 10% = 0.10
    daily_dd_pct: float    # e.g., 5% = 0.05
    min_days: int          # Minimum trading days
    max_days: int = 0      # 0 = no limit
```

#### `FundedRules`
```python
@dataclass
class FundedRules:
    profit_split: float    # e.g., 80% = 0.80
    scaling_plan: bool
    max_allocation: float
    consistency_rule: str  # e.g., "max_daily_pct_of_total_profit: 30"
    payout_frequency: str  # "biweekly", "monthly"
    activation_fee: float
```

#### `Restrictions`
```python
@dataclass
class Restrictions:
    allow_bots: bool
    allow_ea: bool
    max_positions: int
    news_filter: bool
    weekend_hold: bool
```

### Core Functions

#### `run(trades, firm_rules, starting_balance=100000, n_simulations=10000)` → `SimResult`
Main entry point. Runs Monte Carlo simulation of trades through firm rules.

**Returns `SimResult` with:**
- `phase_1_pass_rate` — % of sims passing Phase 1
- `phase_2_pass_rate` — % passing Phase 2 (conditional on Phase 1)
- `funded_pass_rate` — % reaching funded (Phase 1 + Phase 2)
- `expected_payout` — Mean payout per attempt
- `ev_per_ticket` — Expected value per challenge fee
- `median_time_to_funded` — Median days to funded
- `blowup_rate` — % hitting max DD

#### `coin_flip_baseline(firm_rules)` → `CoinFlipResult`
Computes theoretical pass probability assuming random trading (coin flip).

**Formula:**
```
pass_prob = DD / (Target + DD)
ev_per_ticket = pass_prob × profit_split × DD × balance / fee
```

**Returns:**
- `phase_1_prob` — Theoretical Phase 1 pass probability
- `phase_2_prob` — Theoretical Phase 2 pass probability
- `overall_prob` — Combined probability
- `ev_per_ticket` — Expected value per ticket
- `roi` — Return on investment (ev / fee)

#### `compare_strategy_vs_coinflip(trades, firm_rules)` → `ComparisonResult`
Runs strategy through simulator and compares to coin-flip baseline.

**Key Metric: `edge_ratio` = strategy_ev / coinflip_ev**
- > 1.0: Strategy has edge over random
- < 1.0: Worse than random (don't deploy)

#### `simulate_portfolio(strategies_dict, firm_rules)` → `PortfolioSimResult`
Simulates multiple strategies together (router picks one per account).

---

## 📊 COIN-FLIP BASELINE THEORY

### Perpetual Firms ($15 eval) — Best ROI
- Cheap tickets, static DD
- Example: $15 fee, 10% DD, 8% target, 80% split
- `pass_prob = 0.10 / (0.08 + 0.10) = 55.6%`
- `ev = 0.556 × 0.80 × 0.10 × 100000 / 15 = $3,700 per ticket`

### CFD Firms ($100-500) — Higher Absolute Payouts
- 6-10× coin-flip baseline
- Higher fees but larger account sizes

### Futures Firms ($100+) — Forced Live Migration
- Kills scaling (must move to live after funded)
- Lower effective ROI

---

## 🔧 USAGE EXAMPLES

### Load Firm Rules & Run Simulation
```python
from dash.quant_dash.simulator.prop_simulator import (
    run, coin_flip_baseline, compare_strategy_vs_coinflip, load_firm_rules
)
from dash.quant_dash.core.trade_schema import TradeList

# Load trades
trades = TradeList.from_mt5_backtest(backtest_result)

# Load firm rules (from config/firms.yaml)
firm = load_firm_rules("FTMO", "100K 2-Step")

# Coin-flip baseline
baseline = coin_flip_baseline(firm)
print(f"Coin-flip EV/ticket: ${baseline.ev_per_ticket:.0f}")

# Strategy simulation
result = run(trades, firm, n_simulations=10000)
print(f"Strategy Phase 1 Pass: {result.phase_1_pass_rate:.1%}")
print(f"Strategy EV/ticket: ${result.ev_per_ticket:.0f}")

# Comparison
comparison = compare_strategy_vs_coinflip(trades, firm)
print(f"Edge Ratio: {comparison.edge_ratio:.2f}")
```

### Batch Test All Firms
```python
from dash.quant_dash.simulator.prop_simulator import load_all_firms

firms = load_all_firms()  # Loads from config/firms.yaml

results = []
for firm_name, programs in firms.items():
    for program in programs:
        result = run(trades, program)
        baseline = coin_flip_baseline(program)
        if result.ev_per_ticket > baseline.ev_per_ticket:
            results.append((firm_name, program.name, result.ev_per_ticket))

# Sort by EV
results.sort(key=lambda x: x[2], reverse=True)
for firm, prog, ev in results[:10]:
    print(f"{firm} {prog}: ${ev:.0f}/ticket")
```

---

## 📋 SIMULATION RULES (Implemented)

### Phase 1 (Challenge)
- Daily P&L tracked from starting balance
- Daily DD breach = fail (daily_dd_pct)
- Total DD breach = fail (max_dd_pct)
- Target reached = pass (target_pct)
- Minimum trading days enforced (min_days)

### Phase 2 (Verification)
- Same rules, typically lower target (5% vs 8%)
- Same DD limits
- Minimum days enforced

### Funded Account
- Profit split applied (e.g., 80%)
- Consistency rule: no single day > X% of total profit
- Scaling plan: account size increases at milestones
- Payout frequency: biweekly/monthly
- Max allocation cap

### Restrictions Checked
- `allow_bots` / `allow_ea` — Must be true for Meta EA
- `news_filter` — If true, no trades during high-impact news
- `weekend_hold` — If false, must close Friday
- `max_positions` — Concurrent position limit

---

## 🎯 INTEGRATION WITH GATE

The simulator is **Gate 9** (Prop Firm Sim):
> "Positive EV after fees, realistic pass rate"

A strategy passes Gate 9 if:
1. `edge_ratio > 1.0` (beats coin-flip)
2. `phase_1_pass_rate > 20%` (realistic pass rate)
3. `ev_per_ticket > fee * 2` (worth the cost)
4. `blowup_rate < 5%` (controlled risk)

---

## 🧪 TESTING

```bash
cd dash/quant_dash/simulator && python -m prop_simulator
```

Runs tests against known firm configs with synthetic trades.