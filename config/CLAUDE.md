# CLAUDE.md — Config Module

> **Location**: `config/`
> **Purpose**: All configuration files as structured data (YAML)

---

## 🎯 MODULE OVERVIEW

Centralized configuration for the entire trading factory. All firm rules, instrument specs, and system settings live here as YAML.

---

## 🔧 KEY FILES

| File | Purpose | Status |
|------|---------|--------|
| `firms.yaml` | All 71+ prop firms, programs, rules | ✅ Complete |
| `instruments.yaml` | All instrument specs, sessions, costs | ✅ Complete |
| `system.yaml` | System-wide settings (paths, ports, defaults) | ⬜ Pending |

---

## 🏦 FIRMS.YAML (`firms.yaml`)

### Structure
```yaml
firm_name:
  programs:
    - name: "Program Name"
      fee: 500
      phase_1:
        target_pct: 0.08
        max_dd_pct: 0.10
        daily_dd_pct: 0.05
        min_days: 4
      phase_2:
        target_pct: 0.05
        max_dd_pct: 0.10
        daily_dd_pct: 0.05
        min_days: 4
      funded:
        profit_split: 0.80
        scaling_plan: true
        max_allocation: 500000
        consistency_rule: "max_daily_pct_of_total_profit: 30"
        payout_frequency: "biweekly"
        activation_fee: 0
      restrictions:
        allow_bots: true
        allow_ea: true
        max_positions: 200
        news_filter: false
        weekend_hold: true
```

### Key Rule Categories
- **Fee** — Challenge cost
- **Phase 1/2** — Target %, DD limits, min days
- **Funded** — Profit split, scaling, max allocation, consistency rule, payout frequency
- **Restrictions** — Bot/EA allowance, news filter, weekend hold, max positions

### Coin-Flip Baseline Formula
```python
pass_prob = DD / (Target + DD)
ev_per_ticket = pass_prob * profit_split * DD * balance / fee
```

### Firm Categories
1. **Perpetual** ($15 eval) — Best ROI, cheap tickets, static DD
2. **CFD** ($100-500) — Higher absolute payouts, 6-10× coin-flip
3. **Futures** ($100+) — Forced live migration kills scaling

---

## 📊 INSTRUMENTS.YAML (`instruments.yaml`)

### Futures (NT8/CME)
| Symbol | Name | Tick Size | Tick Value | Point Value | Commission | Session (UTC) |
|--------|------|-----------|------------|-------------|------------|---------------|
| NQ | Nasdaq 100 | 0.25 | $5 | $20 | $2.50 | 13:30-20:00 |
| ES | S&P 500 | 0.25 | $12.50 | $50 | $2.50 | 13:30-20:00 |
| YM | Dow Jones | 1.0 | $5 | $5 | $2.50 | 13:30-20:00 |
| RTY | Russell 2000 | 0.1 | $5 | $50 | $2.50 | 13:30-20:00 |
| GC | Gold | 0.10 | $10 | $100 | $2.50 | 13:20-18:30 |
| SI | Silver | 0.005 | $25 | $5000 | $2.50 | 13:20-18:30 |
| CL | Crude Oil | 0.01 | $10 | $1000 | $2.50 | 13:00-18:30 |
| ZB | 30Y Bond | 1/32 | $31.25 | $1000 | $2.50 | 13:00-19:00 |
| ZN | 10Y Note | 1/64 | $15.625 | $1000 | $2.50 | 13:00-19:00 |
| 6E | Euro FX | 0.00005 | $6.25 | $125000 | $2.50 | 13:00-20:00 |
| 6J | JPY | 0.0000005 | $6.25 | $12500000 | $2.50 | 13:00-20:00 |
| 6A | AUD | 0.00005 | $5 | $100000 | $2.50 | 13:00-20:00 |
| 6B | GBP | 0.00005 | $6.25 | $62500 | $2.50 | 13:00-20:00 |
| 6C | CAD | 0.00005 | $5 | $100000 | $2.50 | 13:00-20:00 |

### CFDs (MT5/IC Markets)
| Symbol | Contract Size | Tick Value | Commission | Spread | Margin | Session |
|--------|--------------|------------|------------|--------|--------|---------|
| XAUUSD | 100 oz | $1/tick | $7/rt | 1.5 pip | 1% | 24h |
| US30 | 1 | $0.1/tick | $0 | 2 pip | 1% | RTH |
| US100 | 1 | $0.1/tick | $0 | 1.5 pip | 1% | RTH |
| US500 | 1 | $0.1/tick | $0 | 1 pip | 1% | RTH |
| BTCUSD | 1 | $0.01/tick | $0 | $20 | 50% | 24h |
| ETHUSD | 1 | $0.01/tick | $0 | $3 | 50% | 24h |
| EURUSD | 100000 | $1/pip | $7/rt | 0.8 pip | 1% | 24h |
| GBPUSD | 100000 | $1/pip | $7/rt | 1.0 pip | 1% | 24h |
| USDJPY | 100000 | ~$0.70/pip | $7/rt | 1.0 pip | 1% | 24h |
| AUDUSD | 100000 | $1/pip | $7/rt | 1.0 pip | 1% | 24h |
| NZDUSD | 100000 | $1/pip | $7/rt | 1.5 pip | 1% | 24h |
| USDCAD | 100000 | ~$0.72/pip | $7/rt | 1.0 pip | 1% | 24h |
| USDCHF | 100000 | ~$1.15/pip | $7/rt | 1.2 pip | 1% | 24h |

### Sessions
- **Asian**: 00:00-08:00 UTC
- **London**: 08:00-16:00 UTC
- **New York**: 13:00-21:00 UTC
- **Overlap**: 13:00-16:00 UTC (London/NY)
- **Overnight**: 21:00-00:00 UTC

### Asset Class Groupings
For multi-instrument testing (Gate 5):
- `indices_futures`: NQ, ES, YM, RTY
- `indices_cfd`: US30, US100, US500
- `metals_futures`: GC, SI
- `metals_cfd`: XAUUSD
- `energy_futures`: CL
- `bonds_futures`: ZB, ZN
- `fx_futures`: 6E, 6J, 6A, 6B, 6C
- `fx_major_cfd`: EURUSD, GBPUSD, USDJPY, AUDUSD, NZDUSD, USDCAD, USDCHF
- `crypto_cfd`: BTCUSD, ETHUSD

---

## ⚙️ SYSTEM.YAML (`system.yaml`) — PLANNED

```yaml
# System-wide configuration
paths:
  nt8_documents: "~/Documents/NinjaTrader 8"
  mt5_terminal_id: ""  # Set per environment
  data_root: "data"
  backtest_cache: "data/backtests"
  live_trades: "data/live"
  vault: "vault/obsidian"

ports:
  mt5_connector: 5555
  mcp_http: 8080
  voice_ws: 8765
  dashboard_api: 8000
  dashboard_ws: 8001

defaults:
  starting_balance: 100000
  risk_per_trade_pct: 0.005
  max_portfolio_dd_pct: 0.10
  monte_carlo_sims: 10000
  correlation_window: 60
  dd_corr_threshold: 0.5

schedule:
  audit_agent: "0 22 * * 1-5"      # Nightly 22:00 UTC weekdays
  rules_watcher: "0 */6 * * *"     # Every 6 hours
  research_pipeline: "continuous"  # Daemon mode

logging:
  level: "INFO"
  format: "json"
  file: "logs/trishul.log"
  max_size_mb: 100
  backup_count: 10
```

---

## 🔧 LOADING CONFIG

### Python (Pydantic Settings)
```python
from pydantic_settings import BaseSettings, SettingsConfigDict
import yaml

class FirmsConfig(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="FIRMS_")
    
    @classmethod
    def load(cls) -> dict:
        with open("config/firms.yaml") as f:
            return yaml.safe_load(f)

class InstrumentsConfig(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="INST_")
    
    @classmethod
    def load(cls) -> dict:
        with open("config/instruments.yaml") as f:
            return yaml.safe_load(f)
```

### MQL5 (Compile-Time)
Firm rules parsed from YAML → MQL5 structs at build time via code generation script.

---

## 📝 CHANGELOG

| Date | Change |
|------|--------|
| 2025-01 | firms.yaml created with 71+ firms |
| 2025-01 | instruments.yaml created with all specs |