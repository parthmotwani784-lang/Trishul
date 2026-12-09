# CLAUDE.md — MT5 Connector (.NET 8)

> **Location**: `bridges/mt5/connector/`
> **Purpose**: .NET 8 TCP client that communicates with Bridge EA via named pipes

---

## 🎯 MODULE OVERVIEW

The connector is a self-contained .NET 8 executable (`MT5Connector.exe`) that:
1. Listens for TCP connections from MCP server (port 5555)
2. Communicates with Bridge EA via Windows named pipes
3. Handles compile/backtest/results commands

---

## 🔧 KEY FILES

| File | Purpose |
|------|---------|
| `Program.cs` | Entry point, TCP server, command routing |
| `MT5Connector.csproj` | Project file (self-contained win-x64) |
| `BridgeClient.cs` | Named pipe client for Bridge EA communication |
| `Models/` | Request/response DTOs |
| `Proto/` | Protobuf definitions (if used) |

---

## 🏗️ ARCHITECTURE

```
MCP Server (Python)
        │ TCP :5555
        ▼
┌───────────────────────┐
│   MT5Connector.exe    │  .NET 8, self-contained
│   Program.cs          │
│   TcpListener         │
│   CommandRouter       │
└───────────┬───────────┘
            │ Named Pipe
            ▼
┌───────────────────────┐
│   BridgeClient.cs     │  \\.\pipe\trishul_mt5_<TerminalID>
│   SendCommand()       │
│   ReceiveResponse()   │
└───────────┬───────────┘
            │
            ▼
      BridgeEA.mq5
      (in MT5)
```

---

## 🚀 BUILD & RUN

### Build (Self-Contained, win-x64)
```bash
cd bridges/mt5/connector
dotnet build -c Release -r win-x64 --self-contained true
# Output: bin/Release/net8.0/win-x64/MT5Connector.exe
```

### Run
```bash
# With terminal ID
./MT5Connector.exe --terminal-id YOUR_TERMINAL_ID

# With custom port
./MT5Connector.exe --terminal-id YOUR_TERMINAL_ID --port 5555

# Help
./MT5Connector.exe --help
```

---

## 📡 COMMAND PROTOCOL (TCP)

### Request Format (JSON)
```json
{
  "id": "req_123",
  "command": "COMPILE|BACKTEST|GET_RESULTS|PING",
  "payload": { ... }
}
```

### Response Format (JSON)
```json
{
  "id": "req_123",
  "success": true,
  "data": { ... },
  "error": ""
}
```

### Commands

#### COMPILE
```json
{
  "command": "COMPILE",
  "payload": {
    "strategy_name": "TestStrategy",
    "source_code": "// MQL5 code...",
    "parameters": {"fast_ma": 10, "slow_ma": 50}
  }
}
```

#### BACKTEST
```json
{
  "command": "BACKTEST",
  "payload": {
    "symbol": "EURUSD",
    "timeframe": "M15",
    "from_date": "2024-01-01",
    "to_date": "2024-12-31",
    "strategy": "TestStrategy",
    "parameters": {"fast_ma": 10, "slow_ma": 50},
    "deposit": 100000,
    "leverage": 100
  }
}
```

#### GET_RESULTS
```json
{
  "command": "GET_RESULTS",
  "payload": {
    "backtest_id": "bt_20240115_143022"
  }
}
```

#### PING
```json
{
  "command": "PING",
  "payload": {}
}
```

---

## 🔌 NAMED PIPE PROTOCOL (Bridge EA)

### Pipe Name
`\\.\pipe\trishul_mt5_<TerminalID>`

### Commands (sent to Bridge EA)
| Command | Payload | Description |
|---------|---------|-------------|
| `COMPILE` | Strategy source + params | Compile strategy in MT5 |
| `BACKTEST` | Symbol, TF, dates, params | Run Strategy Tester |
| `GET_RESULTS` | Backtest ID | Retrieve results |
| `PING` | {} | Health check |

### Responses (from Bridge EA)
JSON with `success`, `data`, `error` fields.

---

## ⚙️ CONFIGURATION

### Terminal ID (Required)
MT5 data folder name (hex string from `File → Open Data Folder`).
Passed via `--terminal-id` or `MT5_TERMINAL_ID` env var.

### TCP Port
Default: 5555. Configurable via `--port` or `MT5_CONNECTOR_PORT`.

### Bridge EA Pipe Timeout
Default: 30 seconds. Configurable in `BridgeClient.cs`.

---

## 🐛 TROUBLESHOOTING

| Issue | Solution |
|-------|----------|
| Build fails | Ensure .NET 8 SDK installed, run `dotnet restore` first |
| Pipe connection failed | Bridge EA not running, "Allow DLL Imports" not checked, wrong Terminal ID |
| TCP connection refused | Connector not started, wrong port, firewall blocking |
| Backtest timeout | Increase timeout, check MT5 Strategy Tester |
| No data for symbol | Run Dukascopy downloader first |
| **Backtest report not found** | **MT5 build 6320+ deprecated `/test` command-line parameter. Run backtest manually in MT5 Strategy Tester GUI, export HTML/CSV report, save to expected path.** |

## ⚠️ MT5 BACKTEST LIMITATION (Build 6320+)

**The command-line Strategy Tester (`/test` parameter) is deprecated and non-functional in MT5 build 6320+.**

### What doesn't work:
- `/test:ExpertName` — starts Strategy Tester but exits immediately
- `/report:path.html` — does not generate reports
- `/datapath` — ignored

### Workaround: Manual Backtest in GUI
1. Open MT5 terminal
2. Open **Strategy Tester** (Ctrl+R)
3. Expert: `TestStrategy` (or your strategy)
4. Symbol: `EURUSD`, Timeframe: `M15`
5. Date Range: From `2022.01.01` To `2022.12.31`
6. Deposit: `100000`, Leverage: `100`
7. Check **Use date** for custom range
8. Click **Start**
9. After completion: Right-click **Results** tab → **Save as Report** → HTML or CSV
10. Save to: `data/backtests/{expert}_{symbol}_{from}_{to}.html`

### Automated Alternative: NT8 Bridge
For fully automated backtesting, use **NinjaTrader 8 bridge** (`bridges/nt8/`):
- NT8 Strategy Analyzer supports pyautogui automation
- CME tick data via NT8
- See `bridges/nt8/CLAUDE.md` for setup

---

## 🔗 INTEGRATION

- **MCP Server**: `bridges/mt5/mcp_server/mcp_server.py` connects via TCP
- **Bridge EA**: `bridges/mt5/ea/BridgeEA.mq5` communicates via named pipe
- **Quant Dash**: Uses `TradeList.from_mt5_backtest(result)` to parse results

---

## 📝 STATUS

**IMPLEMENTED & VERIFIED** — Builds successfully to `MT5Connector.exe`.

Files verified:
- `Program.cs` — ✅ TCP server, command routing
- `MT5Connector.csproj` — ✅ Self-contained win-x64
- `BridgeClient.cs` — ✅ Named pipe client
- Build output: `bin/Release/net8.0/win-x64/MT5Connector.exe` ✅