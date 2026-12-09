# CLAUDE.md — MT5 MCP Server

> **Location**: `bridges/mt5/mcp_server/`
> **Purpose**: MCP (Model Context Protocol) server exposing MT5 backtest tools to Claude Code

---

## 🎯 MODULE OVERVIEW

The MCP server provides stdio and HTTP interfaces for Claude Code to:
- Compile strategies for backtesting
- Run backtests with parameters
- Retrieve results as structured data

---

## 🔧 KEY FILES

| File | Purpose |
|------|---------|
| `mcp_server.py` | Main MCP server (stdio + HTTP) |
| `__init__.py` | Package init, exports `main()` |

---

## 🏗️ ARCHITECTURE

```
Claude Code (MCP Client)
        │
        ▼
┌───────────────────────┐
│   MCP Server          │  stdio (default) or HTTP :8080
│   mcp_server.py       │
└───────────┬───────────┘
            │ JSON-RPC 2.0
            ▼
┌───────────────────────┐
│   MT5Connector.exe    │  TCP localhost:5555
│   (.NET 8, self-contained) │
└───────────┬───────────┘
            │ Protobuf/TCP
            ▼
┌───────────────────────┐
│   BridgeEA.mq5        │  Named Pipes + DLL Import
│   (MT5 Expert Advisor)│
└───────────┬───────────┘
            │
            ▼
      MetaTrader 5
      (Strategy Tester)
```

---

## 🚀 USAGE

### Stdio Mode (for Claude Code)
```bash
cd bridges/mt5/mcp_server
python -m mcp_server
```

### HTTP Mode (for external clients)
```bash
cd bridges/mt5/mcp_server
python -m mcp_server --http --port 8080
```

### With Custom Connector Path
```bash
python -m mcp_server --connector-path /path/to/MT5Connector.exe
```

---

## 📡 MCP TOOLS

### 1. `compile_backtest`
Compile strategy + Bridge EA for backtesting.

**Input:**
```json
{
  "strategy_name": "TestStrategy",
  "source_code": "// MQL5 strategy code...",
  "parameters": {"fast_ma": 10, "slow_ma": 50}
}
```

**Output:**
```json
{
  "success": true,
  "compile_output": "...",
  "executable_path": "C:/MT5/TestStrategy.ex5"
}
```

### 2. `run_backtest`
Run backtest in MT5 Strategy Tester.

**Input:**
```json
{
  "symbol": "EURUSD",
  "timeframe": "M15",
  "from_date": "2024-01-01",
  "to_date": "2024-12-31",
  "strategy": "TestStrategy",
  "parameters": {"fast_ma": 10, "slow_ma": 50},
  "deposit": 100000,
  "leverage": 100,
  "commission": 7.0
}
```

**Output:**
```json
{
  "success": true,
  "backtest_id": "bt_20240115_143022",
  "metrics": {
    "net_profit": 15420.50,
    "max_drawdown": 3200.00,
    "profit_factor": 1.85,
    "sharpe_ratio": 1.42,
    "total_trades": 342,
    "win_rate": 58.2
  },
  "trades": [...],
  "equity_curve": [...]
}
```

### 3. `get_results`
Retrieve backtest results by ID.

**Input:**
```json
{
  "backtest_id": "bt_20240115_143022"
}
```

**Output:** Same as `run_backtest` output.

---

## ⚙️ CONFIGURATION

### Environment Variables
| Variable | Default | Description |
|----------|---------|-------------|
| `MT5_CONNECTOR_HOST` | `localhost` | Connector TCP host |
| `MT5_CONNECTOR_PORT` | `5555` | Connector TCP port |
| `MT5_TERMINAL_ID` | (required) | MT5 data folder name (hex) |
| `MCP_SERVER_PORT` | `8080` | HTTP server port |

### MT5 Terminal ID
Get from MT5: `File → Open Data Folder` → folder name (e.g., `1A2B3C4D5E6F7890`)
Set in Bridge EA parameter `TerminalID` or env var `MT5_TERMINAL_ID`.

---

## 🔧 DEVELOPMENT

### Test Imports
```bash
cd bridges/mt5/mcp_server
python -c "import mcp_server; print('OK')"
```

### Test Connector Connection
```bash
# Start connector first
cd bridges/mt5/connector
./bin/Release/net8.0/win-x64/MT5Connector.exe --terminal-id YOUR_TERMINAL_ID

# Then test MCP
cd bridges/mt5/mcp_server
python -c "
import asyncio
from mcp_server import MCPServer
server = MCPServer()
# Test tools...
"
```

---

## 🐛 TROUBLESHOOTING

| Issue | Solution |
|-------|----------|
| Connector not found | Build connector: `dotnet build -c Release -r win-x64 --self-contained true` |
| Connection refused | Ensure MT5Connector.exe is running on port 5555 |
| Terminal ID mismatch | Verify `MT5_TERMINAL_ID` matches MT5 data folder name |
| Backtest hangs | Increase timeout, check MT5 Strategy Tester for stuck test |
| No trades in result | Verify symbol data exists in MT5 (download via data pipeline) |

---

## 🔗 INTEGRATION

- **Claude Code**: Uses stdio mode automatically via MCP config
- **Quant Dash**: `dash.quant_dash.core.trade_schema.TradeList.from_mt5_backtest(result)`
- **Data Pipeline**: `bridges/mt5/data_pipeline/dukascopy_downloader.py` for tick data

---

## 📝 STATUS

**IMPLEMENTED & VERIFIED** — MCP server imports successfully, tools defined, connector builds successfully.

Files verified:
- `mcp_server.py` — ✅ Imports OK
- `connector/Program.cs` — ✅ Builds to MT5Connector.exe
- `ea/BridgeEA.mq5` — ✅ Exists (named pipes + DLL)
- `ea/TestStrategy.mq5` — ✅ Exists (MA Crossover, IStrategy)
- `data_pipeline/dukascopy_downloader.py` — ✅ Imports OK