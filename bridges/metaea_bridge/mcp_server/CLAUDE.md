# CLAUDE.md — MetaEABridge MCP Server

> **Location**: `bridges/metaea_bridge/mcp_server/`
> **Purpose**: gRPC server for MetaEABridge, connects MT5-only prop firms to Quant Dash pipeline

---

## 🎯 MODULE OVERVIEW

The MetaEABridge MCP server provides a **thin gRPC bridge** between the Trishul Meta EA (running on MT5 at prop firms) and the Quant Dash pipeline. This enables:

- **Signal routing** — Meta EA signals routed through Quant Dash for intelligent account selection
- **Firm rule enforcement** — Real-time DD limits, DD correlation, kill conditions from config/firms.yaml
- **Live trade capture** — Closed trades written to unified TradeList JSON for Loop 1 (audit agent)
- **Health monitoring** — Streaming alerts and equity updates for the dashboard and Loop 1
- **DD correlation** — Auto-tracking between strategies across accounts

### Why a Bridge? (MT5-only prop firms)

Some prop firms only offer MT5 terminals (no NinjaTrader, no direct bridge). The MetaEABridge:

1. **Stays thin** — All firm rules, kill conditions, and DD limits live in `config/firms.yaml` (source of truth)
2. **Minimal overhead** — gRPC messages are small JSON blobs, no heavy serialization
3. **Fault-tolerant** — Falls back to local Meta EA router/risk if bridge disconnects
4. **Observable** — Every signal, trade, and alert is logged and streamed to the dashboard

### Architecture

```
┌─────────────────────┐   gRPC :50051   ┌─────────────────────┐
│   Meta EA (MQL5/MT5)│────────────────▶│ MetaEABridge Server │
│   (gRPC client)     │                 │   (this module)     │
└─────────────────────┘                 └─────────────────────┘
          │                                        │
          │  Named pipes / JSON (sidecar)        │
          ▼                                        ▼
   MetaTrader 5                          Python gRPC server
   (Strategy Tester / Real ticks)         (Quant Dash pipeline)

Responsibilities (bridge stays THIN — rules live in Quant Dash + EA):
  1. Registry      — Meta EA instances, strategies, accounts
  2. Signal routing — persist route decisions, log every signal
  3. Trade capture — write closed trades as unified TradeList JSON
  4. Risk queries  — firm rules served from config/firms.yaml (source of truth)
  5. Health/alerts — streaming for the dashboard and Loop 1 (audit agent)

### Quick Start

```bash
# 1. Start the bridge server
cd bridges/metaea_bridge/server
python -m bridge_server

# 2. Start the .NET connector (needed for MT5 data)
cd bridges/mt5/connector
./bin/Release/net8.0/win-x64/MT5Connector.exe --terminal-id YOUR_TERMINAL_ID

# 3. Start Meta EA with bridge enabled
# In Meta EA parameters:
#   InpEnableBridge = true
#   InpBridgeHost = "127.0.0.1"
#   InpBridgePort = 50051

# 4. Test the connection
# Use test_client.py to verify all gRPC endpoints
```

### MCP Tools (for Claude Code integration)

```yaml
# These are available via MCP protocol - Claude Code auto-discovers them

mt5_compile    — Compile MQL5 strategy code
mt5_backtest   — Run backtest on compiled strategy (auto mode, no MT5 terminal needed)
mt5_get_results — Get cached backtest results
mt5_status     — Get bridge connection status
```

### Configuration

The bridge reads from `config/firms.yaml` (source of truth for all prop firm rules):

```yaml
# Example: config/firms.yaml structure
FTMO:
  programs:
    - name: "100K 2-Step"
      fee: 540
      account_size: 100000
      profit_split: 80
      phase_1:
        target_pct: 10
        max_dd_pct: 10
        daily_dd_pct: 5
        min_days: 4
      phase_2:
        target_pct: 5
        max_dd_pct: 10
        daily_dd_pct: 5
        min_days: 4
      funded:
        profit_split: 80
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

Bridge config (`config/metaea_bridge/config.yaml`):

```yaml
server:
  host: "0.0.0.0"
  port: 50051
  max_workers: 10
  keepalive_timeout: 30

alerts:
  max_portfolio_dd_pct: 0.10
  max_daily_loss_pct: 0.03
  max_strategy_dd_pct: 0.15

live_trades_dir: "./data/live"  # Written by bridge for Loop 1
```

### Integration with Trishul Loops

#### Loop 1 — Audit Agent
- Bridge writes closed trades to `data/live/{strategy}/{date}.json` as TradeList JSON
- Audit agent reads these files for live vs backtest comparison
- DD correlation and regime detection uses data from bridge + Quant Dash

#### Loop 2 — Rules Watcher
- Bridge serves current firm rules via GetFirmRules gRPC
- Watcher detects fee/DD changes, triggers auto-resimulation
- Quant Dash prop simulator runs updated rules

#### Loop 3 — Research Pipeline
- Bridge shares strategy requirements with Quant Dash
- DD correlations updated from research findings
- New strategies registered through bridge, gated through all 10 gates

### MQL5 Client API (MetaEABridgeClient.mqh)

The included `MetaEABridgeClient.mqh` provides MQL5-callable functions:

| Function | Description |
|----------|-------------|
| `Bridge_Init(host, port, instance_id)` | Initialize bridge client |
| `Bridge_Heartbeat()` | Ping bridge, update connection status |
| `Bridge_IsConnected()` | Check if bridge is connected |
| `Bridge_RegisterStrategy(req)` | Register strategy with bridge |
| `Bridge_RegisterAccount(acc)` | Register account with bridge |
| `Bridge_RouteSignal(strat, signal, decision)` | Route signal via bridge |
| `Bridge_ReportTrade(trade, strategy_name)` | Report closed trade |
| `Bridge_CheckRisk(strat, signal, result)` | Check trade risk via bridge |
| `Bridge_CheckKillConditions(equity, balance, killed, reason)` | Check kill conditions |
| `Bridge_GetHealth(status, active_strats, active_accs, portfolio_dd)` | Get health summary |
| `Bridge_GetFirmRules(firm, prog, phase, ...)` | Get firm rule parameters |
| `Bridge_UpdateStrategyRequirements(req)` | Update requirements from Quant Dash |
| `Bridge_SetDDCorrelation(strat1, strat2, corr)` | Set DD correlation |
| `Bridge_SendRequest(request_json, response_json)` | Low-level HTTP/JSON request |

### Troubleshooting

| Issue | Solution |
|-------|----------|
| `Connection refused` | Ensure bridge_server.py is running; check port is free |
| `Bridge not starting` | Check config/metaea_bridge/config.yaml exists |
| `Firm rules empty` | Verify config/firms.yaml exists and has correct format |
| `Trade not recorded` | Ensure InpEnableBridge=true in Meta EA inputs |
| `DD limits not enforced` | Bridge reads from config/firms.yaml — verify it's valid YAML |
| `Bridge disconnects` | Check MT5 terminal connection, reduce message rate |
| `MQL5 compile errors` | Ensure MetaEABridgeClient.mqh is in EA includes folder |

### Development

- **Proto files**: `bridges/metaea_bridge/proto/metaea_bridge.proto`
- **Python server**: `bridges/metaea_bridge/server/bridge_server.py`
- **C# connector**: `bridges/metaea_bridge/connector/MetaEABridgeConnector.csproj`
- **MQL5 client**: `bridges/metaea_bridge/mql5/MetaEABridgeClient.mqh`
- **Python stubs**: `bridges/metaea_bridge/server/metaea_bridge_pb2.py`

### Related Files

| File | Purpose |
|------|---------|
| `bridges/mt5/mcp_server/CLAUDE.md` | Original MT5 MCP server (superseded by MetaEABridge) |
| `bridges/mt5/connector/` | .NET connector for MT5 data pipeline |
| `ea/meta_ea/CLAUDE.md` | Main Meta EA documentation |
| `bridges/metaea_bridge/server/config.yaml` | Bridge server configuration |
| `config/firms.yaml` | Prop firm rules (source of truth) |
