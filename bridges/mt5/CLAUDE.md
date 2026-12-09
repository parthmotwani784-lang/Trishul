# CLAUDE.md — MT5 Bridge Module

> **Location**: `bridges/mt5/`
> **Purpose**: MCP server, .NET connector, Bridge EA, data pipeline for MT5 backtesting

---

## 🎯 MODULE OVERVIEW

This module provides the complete MT5 bridge for Trishul:
- **MCP Server** (`mcp_server/`) — Stdio/HTTP server exposing `compile_backtest`, `run_backtest`, `get_results` tools
- **Connector** (`connector/`) — .NET 8 TCP client (`MT5Connector.exe`) that talks to Bridge EA
- **Bridge EA** (`ea/BridgeEA.mq5`) — MQL5 EA handling named pipe communication with connector
- **Test Strategy** (`ea/TestStrategy.mq5`) — MA Crossover implementing `IStrategy` interface
- **Data Pipeline** (`data_pipeline/`) — Dukascopy tick downloader + MT5 .fxt/.hst converter

---

## 🔧 KEY FILES

| File | Purpose |
|------|---------|
| `mcp_server/mcp_server.py` | MCP server (stdio + HTTP) |
| `mcp_server/__init__.py` | Package init |
| `connector/Program.cs` | .NET 8 TCP connector entry point |
| `connector/MT5Connector.csproj` | Project file |
| `ea/BridgeEA.mq5` | Bridge EA (named pipes, Allow DLL Imports) |
| `ea/TestStrategy.mq5` | Test strategy (MA Crossover, IStrategy) |
| `data_pipeline/dukascopy_downloader.py` | Tick download + MT5 format conversion |

---

## 🏗️ ARCHITECTURE

```
Claude Code (MCP Client)
        │
        ▼
┌───────────────────────┐
│   MCP Server          │  (stdio or HTTP :8080)
│   mcp_server.py       │
└───────────┬───────────┘
            │ JSON-RPC
            ▼
┌───────────────────────┐
│   MT5Connector.exe    │  (.NET 8, TCP localhost:5555)
│   Program.cs          │
└───────────┬───────────┘
            │ TCP/Protobuf
            ▼
┌───────────────────────┐
│   BridgeEA.mq5        │  (Named Pipes + DLL Import)
│   OnTick() → pipe     │
└───────────┬───────────┘
            │
            ▼
      MetaTrader 5
      (Backtest Engine)
```

---

## 🚀 USAGE

### Start MCP Server (stdio - for Claude Code)
```bash
cd bridges/mt5/mcp_server
python -m mcp_server
```

### Start MCP Server (HTTP - for external clients)
```bash
cd bridges/mt5/mcp_server
python -m mcp_server --http --port 8080
```

### Build Connector
```bash
cd bridges/mt5/connector
dotnet build -c Release -r win-x64 --self-contained true
# Output: bin/Release/net8.0/win-x64/MT5Connector.exe
```

### Install Bridge EA
1. Open MT5 → `File → Open Data Folder` → note folder name (Terminal ID)
2. Copy `bridges/mt5/ea/BridgeEA.mq5` to `MQL5/Experts/`
3. Copy `bridges/mt5/ea/TestStrategy.mq5` to `MQL5/Experts/`
4. Compile both in MetaEditor (F7)
5. Drag `BridgeEA` onto any chart
6. **Check "Allow DLL Imports"** in EA settings
7. Set `TerminalID` parameter to your MT5 data folder name

### Download Data
```bash
cd bridges/mt5/data_pipeline
python -m dukascopy_downloader --symbol EURUSD --start 2020-01-01 --end 2024-12-31
```

---

## 📡 MCP TOOLS

| Tool | Description |
|------|-------------|
| `compile_backtest` | Compile EA + strategy for backtesting |
| `run_backtest` | Run backtest with symbol, timeframe, date range, params |
| `get_results` | Retrieve backtest results (trades, equity, metrics) |

### Example: Run Backtest via MCP
```json
{
  "tool": "run_backtest",
  "arguments": {
    "symbol": "EURUSD",
    "timeframe": "M15",
    "from_date": "2024-01-01",
    "to_date": "2024-12-31",
    "strategy": "TestStrategy",
    "params": {"fast_ma": 10, "slow_ma": 50}
  }
}
```

---

## ⚙️ CONFIGURATION

### MT5 Terminal ID
Get from: `File → Open Data Folder` → folder name (long hex string)
Set in Bridge EA parameter `TerminalID` or env var `MT5_TERMINAL_ID`.

### Connector Connection
- Default: `localhost:5555` (TCP)
- Configurable via `MT5_CONNECTOR_HOST` / `MT5_CONNECTOR_PORT`

### Data Paths
- Dukascopy cache: `data/tick/dukascopy/`
- MT5 import files: `data/tick/mt5_import/`

---

## 🧪 TESTING

```bash
# Test MCP server imports
cd bridges/mt5/mcp_server && python -c "import mcp_server; print('OK')"

# Test data pipeline
cd bridges/mt5/data_pipeline && python -c "import dukascopy_downloader; print('OK')"

# Test connector build
cd bridges/mt5/connector && dotnet build
```

---

## 📋 DEVELOPMENT NOTES

### Adding New Strategy
1. Create `MyStrategy.mqh` implementing `IStrategy` interface
2. Include in `BridgeEA.mq5` strategy registry
3. Recompile Bridge EA
4. Test via MCP `run_backtest` with `strategy: "MyStrategy"`

### IStrategy Interface (from TestStrategy.mq5)
```cpp
class IStrategy {
public:
    virtual bool OnInit(const string& params) = 0;
    virtual void OnTick() = 0;
    virtual void OnTrade(const TradeResult& result) = 0;
    virtual StrategyParams GetParams() const = 0;
    virtual string Name() const = 0;
    virtual ~IStrategy() {}
};
```

### Named Pipe Protocol
- Pipe name: `\\.\pipe\trishul_mt5_<TerminalID>`
- Commands: `COMPILE`, `BACKTEST`, `GET_RESULTS`, `PING`
- Responses: JSON over pipe

---

## 🔗 DEPENDENCIES

| Component | Dependency |
|-----------|------------|
| MCP Server | `mcp`, `fastapi`, `uvicorn`, `pydantic` |
| Connector | .NET 8, `System.CommandLine`, `System.IO.Pipes` |
| Bridge EA | MQL5, `kernel32.dll` (named pipes) |
| Data Pipeline | `requests`, `pandas`, `numpy`, `struct` |

---

## 🐛 KNOWN ISSUES

- Connector must be running before MCP server starts backtest
- MT5 only allows one backtest at a time per terminal
- Dukascopy data has gaps on weekends/holidays — handle in backtest
- Named pipes require "Allow DLL Imports" checked in EA settings
- **MT5 build 6320+ (current)**: Command-line Strategy Tester (`/test` parameter) is **deprecated and non-functional**.
  - The `/report` parameter does not generate HTML/CSV reports.
  - **Workaround**: Run backtests manually in MT5 Strategy Tester GUI, then export reports.
  - See: https://www.mql5.com/en/docs/basics/testing/start_testing

## ⚠️ MT5 BACKTEST WORKAROUND (Build 6320+)

### Manual Backtest Procedure
1. Open MT5 terminal
2. Open **Strategy Tester** (Ctrl+R)
3. Select Expert: `TestStrategy` (or your compiled strategy)
4. Set Symbol: `EURUSD`, Timeframe: `M15` (or desired)
5. Set Date Range: From `2022.01.01` To `2022.12.31`
6. Set Deposit: `100000`, Leverage: `100`
7. Check **Use date** for custom date range
8. Click **Start**
9. After completion, right-click **Results** tab → **Save as Report** → HTML or CSV
10. Save report to: `bridges/mt5/connector/bin/Release/net8.0/win-x64/publish/data/backtests/{expert}_{symbol}_{from}_{to}.html`

### Automated Alternative: NT8 Bridge
For fully automated backtesting, use the **NinjaTrader 8 bridge** (`bridges/nt8/`):
- NT8 Strategy Analyzer supports command-line automation via pyautogui
- CME tick data available via NT8
- See `bridges/nt8/CLAUDE.md` for setup

---

## 📝 CHANGELOG

| Date | Change |
|------|--------|
| 2025-01 | Initial MCP server, connector, Bridge EA, data pipeline |
| 2025-01 | Added TestStrategy (MA Crossover) as reference implementation |