# CLAUDE.md — MT5 Bridge EA & Strategies

> **Location**: `bridges/mt5/ea/`
> **Purpose**: MQL5 Bridge EA (named pipe server) and test strategies implementing IStrategy

---

## 🎯 MODULE OVERVIEW

| File | Purpose |
|------|---------|
| `BridgeEA.mq5` | Main bridge EA — named pipe server, command handler |
| `TestStrategy.mq5` | Reference strategy — MA Crossover implementing IStrategy |
| `IStrategy.mqh` | Strategy interface (shared with Meta EA) |

---

## 🔧 BRIDGE EA (`BridgeEA.mq5`)

### Responsibilities
1. **Named Pipe Server** — Listen for commands from connector
2. **Command Dispatch** — COMPILE, BACKTEST, GET_RESULTS, PING
3. **Strategy Registry** — Load and manage IStrategy implementations
4. **MT5 Integration** — Call Strategy Tester, retrieve results

### Key Functions
```cpp
// Named pipe handling
int OnInit() {
    // Create pipe: \\.\pipe\trishul_mt5_<TerminalID>
    // Start listener thread
}

void OnDeinit() {
    // Close pipe, cleanup
}

void OnTimer() {
    // Poll for pipe messages
    // Dispatch to handlers
}

// Command handlers
string HandleCompile(const string& json);
string HandleBacktest(const string& json);
string HandleGetResults(const string& json);
string HandlePing(const string& json);
```

### Installation
1. Copy `BridgeEA.mq5` to `MQL5/Experts/`
2. Copy `TestStrategy.mq5` to `MQL5/Experts/`
3. Compile both in MetaEditor (F7)
4. Drag `BridgeEA` onto any chart
5. **Check "Allow DLL Imports"** in EA settings
6. Set `TerminalID` parameter to your MT5 data folder name

### Parameters
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `TerminalID` | string | "" | MT5 data folder name (required) |
| `PipeTimeout` | int | 30000 | Pipe read timeout (ms) |
| `MaxStrategies` | int | 10 | Max concurrent strategies |

---

## 🧪 TEST STRATEGY (`TestStrategy.mq5`)

### Purpose
Reference implementation of `IStrategy` interface — MA Crossover with ATR trailing stop.

### Interface Implementation
```cpp
class TestStrategy : public IStrategy {
public:
    virtual bool OnInit(const string& params_json) override;
    virtual void OnTick() override;
    virtual void OnTrade(const TradeResult& result) override;
    virtual StrategyParams GetParams() const override;
    virtual string Name() const override { return "TestStrategy"; }
    
private:
    // MA Crossover logic
    int fast_ma_handle, slow_ma_handle, atr_handle;
    double fast_ma_period, slow_ma_period, atr_period, atr_mult;
};
```

### Parameters (via JSON)
```json
{
  "fast_ma": 10,
  "slow_ma": 50,
  "atr_period": 14,
  "atr_mult": 2.0,
  "risk_per_trade_pct": 0.5,
  "max_drawdown_pct": 0.10,
  "max_daily_loss_pct": 0.03,
  "max_consecutive_losses": 6,
  "regime_filter": "trend"
}
```

### Strategy Logic
- **Long**: Fast MA crosses above Slow MA
- **Short**: Fast MA crosses below Slow MA
- **Stop**: ATR × multiplier from entry
- **Trail**: ATR × multiplier from highest/lowest since entry
- **Regime Filter**: Only trade if ADX > 25 (trend)

---

## 📋 ISTRATEGY INTERFACE (`IStrategy.mqh`)

Shared with Meta EA (`ea/meta_ea/src/StrategyInterface.mqh`).

```cpp
class IStrategy {
public:
    virtual bool OnInit(const string& params_json) = 0;
    virtual void OnTick() = 0;
    virtual void OnTrade(const TradeResult& result) = 0;
    virtual StrategyParams GetParams() const = 0;
    virtual string Name() const = 0;
    virtual MarketRegime DetectRegime() { return REGIME_UNKNOWN; }
    virtual ~IStrategy() {}
};

struct StrategyParams {
    string name;
    string symbol;
    ENUM_TIMEFRAMES timeframe;
    map<string, double> params;
    double risk_per_trade_pct;
    int max_trades_per_day;
    // Kill conditions (MUST be defined)
    double max_drawdown_pct;
    double max_daily_loss_pct;
    int max_consecutive_losses;
    string regime_filter;
};

struct TradeResult {
    ulong ticket;
    string symbol;
    ENUM_ORDER_TYPE type;
    double volume;
    double price_open;
    double price_close;
    double profit;
    double commission;
    double swap;
    datetime time_open;
    datetime time_close;
};
```

---

## 🔧 ADDING NEW STRATEGY

1. Create `MyStrategy.mqh` implementing `IStrategy`
2. Include in `BridgeEA.mq5` strategy registry:
   ```cpp
   #include "MyStrategy.mqh"
   // In OnInit():
   RegisterStrategy(new MyStrategy());
   ```
3. Recompile `BridgeEA.mq5`
4. Test via MCP `run_backtest` with `strategy: "MyStrategy"`

---

## 🐛 TROUBLESHOOTING

| Issue | Solution |
|-------|----------|
| "Allow DLL Imports" error | Check the box in EA settings (required for named pipes) |
| Pipe not created | Wrong TerminalID, MT5 not running as admin |
| Strategy not found | Strategy not registered in BridgeEA.mq5 |
| Compile fails | Check MetaEditor errors, verify MQL5 syntax |
| Backtest returns no trades | No data for symbol/timeframe, date range issue |

---

## 🔗 INTEGRATION

- **Connector**: `bridges/mt5/connector/BridgeClient.cs` → named pipe
- **MCP Server**: `bridges/mt5/mcp_server/mcp_server.py` → TCP → connector
- **Quant Dash**: `TradeList.from_mt5_backtest(result)` parses results
- **Meta EA**: Shares `IStrategy.mqh` interface

---

## 📝 STATUS

**IMPLEMENTED** — Bridge EA and TestStrategy exist and compile.

Files verified:
- `BridgeEA.mq5` — ✅ Named pipe server, command handlers
- `TestStrategy.mq5` — ✅ MA Crossover, IStrategy implementation
- Both compile in MetaEditor ✅