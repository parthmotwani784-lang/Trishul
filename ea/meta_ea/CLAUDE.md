# CLAUDE.md — Meta EA Module

> **Location**: `ea/meta_ea/`
> **Purpose**: Main MQL5 Expert Advisor — router, risk manager, firm templates, strategy interface

---

## 🎯 MODULE OVERVIEW

The Meta EA is the **single EA deployed on all prop firm accounts**. It routes trades from multiple strategies to the correct accounts, enforces firm rules, and implements kill switches.

| File | Purpose | Status |
|------|---------|--------|
| `src/MetaEA.mq5` | Main EA entry point, initialization, OnTick | ⬜ Pending |
| `src/Router.mqh` | Trade routing logic (strategy → account) | ⬜ Pending |
| `src/RiskManager.mqh` | Daily/weekly caps, kill switches, DD limits | ⬜ Pending |
| `src/FirmTemplates.mqh` | All firm rules as MQL5 structs (from config/firms.yaml) | ⬜ Pending |
| `src/StrategyInterface.mqh` | IStrategy interface — every strategy implements this | ⬜ Pending |
| `strategies/` | Compiled strategy includes (.mqh files) | ⬜ Pending |
| `config/` | Account mapping, sizing, firm assignment | ⬜ Pending |

---

## 🏗️ ARCHITECTURE

```
MetaEA.mq5 (Main)
    │
    ├── OnInit()
    │   ├── Load FirmTemplates from config
    │   ├── Load AccountMapping from config
    │   ├── Register Strategies (IStrategy implementations)
    │   └── Initialize RiskManager
    │
    ├── OnTick()
    │   ├── For each active strategy:
    │   │   ├── strategy.OnTick() → Signal?
    │   │   ├── Router.RouteSignal(strategy, signal, account)
    │   │   └── RiskManager.CheckLimits(account, signal)
    │   ├── RiskManager.UpdateDailyStats()
    │   └── Check Kill Switches
    │
    └── OnTrade()
        ├── strategy.OnTrade(result)
        └── RiskManager.RecordTrade(result)
```

---

## 🔧 KEY COMPONENTS

### StrategyInterface.mqh — MANDATORY INTERFACE

Every strategy MUST implement this interface. Backward compatibility is **mandatory**.

```cpp
class IStrategy {
public:
    // Initialization with JSON params
    virtual bool OnInit(const string& params_json) = 0;
    
    // Called on every tick
    virtual void OnTick() = 0;
    
    // Called when trade closes (for learning/regime detection)
    virtual void OnTrade(const TradeResult& result) = 0;
    
    // Return current parameters for optimization/UI
    virtual StrategyParams GetParams() const = 0;
    
    // Unique strategy name
    virtual string Name() const = 0;
    
    // Optional: regime detection
    virtual MarketRegime DetectRegime() { return REGIME_UNKNOWN; }
    
    virtual ~IStrategy() {}
};

// Strategy parameter structure
struct StrategyParams {
    string name;
    string symbol;
    ENUM_TIMEFRAMES timeframe;
    map<string, double> params;  // e.g., {"fast_ma": 10, "slow_ma": 50}
    double risk_per_trade_pct;   // e.g., 0.5% = 0.005
    int max_trades_per_day;
    // Kill conditions (MUST be defined before deploy)
    double max_drawdown_pct;     // e.g., 10% = 0.10
    double max_daily_loss_pct;   // e.g., 3% = 0.03
    int max_consecutive_losses;  // e.g., 6
    string regime_filter;        // "trend", "chop", "any"
};
```

### Router.mqh — Trade Routing Logic

**Rules:**
1. Each account runs **ONE strategy at a time**
2. Strategy → Firm mapping based on:
   - Instrument compatibility (futures ↔ futures firms, CFD ↔ CFD firms)
   - DD correlation (strategies on same firm must have DD corr < 0.5)
   - EV per ticket (prefer highest edge ratio)
3. Position sizing from `config/instruments.yaml` + firm rules
4. No copy trading — router picks ONE account per signal

```cpp
class Router {
public:
    // Route a signal to the best available account
    bool RouteSignal(const string& strategy_name, const Signal& signal, int& account_id);
    
    // Get account assignment for strategy
    int GetAccountForStrategy(const string& strategy_name);
    
    // Rebalance assignments (called daily)
    void Rebalance();
    
private:
    map<string, int> strategy_to_account;  // Current assignments
    map<int, FirmConfig> account_firm;     // Account → firm config
    map<int, string> account_strategy;     // Account → current strategy
};
```

### RiskManager.mqh — Kill Switches & Limits

**Per-Account Limits (from firm rules):**
- Daily DD limit (firm daily_dd_pct)
- Max DD limit (firm max_dd_pct)
- Min trading days (firm min_days)
- Max positions (firm max_positions)
- News filter (firm news_filter)
- Weekend hold (firm weekend_hold)

**Strategy Kill Conditions (defined BEFORE deploy):**
- Drawdown > 2× backtest max DD
- Win rate drops > 15% below backtest in winning regime
- Profit factor < 1.0 for 60 consecutive trades
- Regime change detected (trend → chop / chop → trend)

**Global Kill Switches:**
- Total portfolio DD > 10%
- Any single strategy blows up
- Firm rule change detected (Loop 2 alert)

### FirmTemplates.mqh — Data-Driven Firm Rules

All firm rules loaded from `config/firms.yaml` at init. Structured as:

```cpp
struct FirmPhaseRules {
    double target_pct;
    double max_dd_pct;
    double daily_dd_pct;
    int min_days;
    int max_days;
};

struct FirmFundedRules {
    double profit_split;
    bool scaling_plan;
    double max_allocation;
    string consistency_rule;
    string payout_frequency;
    double activation_fee;
};

struct FirmRestrictions {
    bool allow_bots;
    bool allow_ea;
    int max_positions;
    bool news_filter;
    bool weekend_hold;
};

struct FirmTemplate {
    string firm_name;
    string program_name;
    double fee;
    FirmPhaseRules phase_1;
    FirmPhaseRules phase_2;
    FirmFundedRules funded;
    FirmRestrictions restrictions;
};
```

---

## 📁 STRATEGIES FOLDER (`strategies/`)

Each strategy is a `.mqh` file implementing `IStrategy`.

**Naming Convention**: `{StrategyName}_{Symbol}_{Timeframe}.mqh`

**Examples:**
- `Breakout_NQ_15m.mqh`
- `TrendFollow_ES_1h.mqh`
- `MeanReversion_EURUSD_4h.mqh`
- `DonchianBreakout_XAUUSD_1h.mqh`

**Registration** (in MetaEA.mq5 OnInit):
```cpp
// Register all strategies
RegisterStrategy(new Breakout_NQ_15m());
RegisterStrategy(new TrendFollow_ES_1h());
// ...
```

---

## ⚙️ CONFIG FOLDER (`config/`)

### `account_mapping.json`
```json
{
  "accounts": [
    {
      "account_id": 12345678,
      "firm": "FTMO",
      "program": "100K 2-Step",
      "phase": "phase_1",
      "strategies": ["Breakout_NQ_15m", "TrendFollow_ES_1h"],
      "max_risk_pct": 0.5
    }
  ]
}
```

### `sizing.json`
```json
{
  "default_risk_per_trade_pct": 0.5,
  "max_risk_per_strategy_pct": 2.0,
  "max_risk_per_account_pct": 5.0,
  "position_sizing_method": "fixed_fractional"
}
```

---

## 🚀 DEPLOYMENT CHECKLIST

- [ ] All strategies implement `IStrategy` correctly
- [ ] Kill conditions coded in each strategy's `StrategyParams`
- [ ] Firm templates loaded from `config/firms.yaml` (parsed at build)
- [ ] Router tested: multi-strategy, multi-account scenarios
- [ ] RiskManager enforces ALL firm rules
- [ ] Backward compatibility: old strategies still work
- [ ] VPS watchdog + auto-reconnect configured

---

## 🔗 DEPENDENCIES

- MQL5 Standard Library
- `kernel32.dll` for named pipes (if needed for bridge comms)
- JSON parsing (MQL5 built-in `CJson`)

---

## 📝 CHANGELOG

| Date | Change |
|------|--------|
| 2025-01 | Module structure defined, interfaces specified |