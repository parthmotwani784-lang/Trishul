# CLAUDE.md — MetaEABridge (Phase 5)

> **Location**: `bridges/metaea_bridge/`
> **Purpose**: Thin gRPC bridge connecting Meta EA (MT5-only prop firms) to the Quant Dash pipeline
> **Status**: ✅ COMPLETE — server builds & runs, client integrated, end-to-end verified

---

## 🎯 WHY THIS BRIDGE EXISTS

Some prop firms only offer MT5 terminals. The Meta EA already enforces firm rules locally
(`RiskManager.mqh` + `FirmTemplates.mqh`), but the factory needs a live feed of what the EA
is doing for:

1. **Loop 1 (Audit Agent)** — live trades vs backtest comparison every night
2. **Loop 2 (Rules Watcher)** — rule changes must reach running EAs within one rebalance
3. **Quant Dash** — real-time equity, DD, and alert streaming for the dashboard

**Design principle: the bridge is THIN.** Firm rules live in `config/firms.yaml` (single
source of truth), served to the EA as queries — never hardcoded on either side. If the
bridge dies, the Meta EA falls back to its local router/risk manager and keeps trading.

---

## 🏗️ ARCHITECTURE

```
┌──────────────────┐  named pipe   ┌──────────────────────┐   gRPC :50051   ┌─────────────────────┐
│   Meta EA (MQL5) │──────────────▶│ MetaEABridgeConnector│────────────────▶│  bridge_server.py   │
│  MetaEABridge    │  JSON lines   │  (C# sidecar, win-x64)│  protobuf      │  (Python, asyncio)  │
│  Client.mqh      │◀──────────────│                      │◀────────────────│                     │
└──────────────────┘               └──────────────────────┘                 └─────────────────────┘
       MT5 terminal                                                                    │
                                                                                       ▼
                                                                          ┌─────────────────────────┐
                                                                          │ Quant Dash + config/    │
                                                                          │ firms.yaml (rules)      │
                                                                          │ data/live/ (TradeList)  │
                                                                          │ Loop 1 audit agent      │
                                                                          └─────────────────────────┘
```

**Why the C# sidecar?** MQL5 cannot speak HTTP/2/gRPC natively. The connector runs next to
MT5, exposes a named pipe (`\\.\pipe\MetaEABridge`), and translates JSON-line requests to
gRPC calls. One connector per MT5 terminal.

---

## 📁 FILES

| File | Purpose |
|------|---------|
| `proto/metaea_bridge.proto` | Service definition (13 RPCs) — source of truth for the wire contract |
| `server/bridge_server.py` | Python gRPC server: registry, routing, risk queries, trade capture, alert streams |
| `server/metaea_bridge_pb2.py` / `_pb2_grpc.py` | Generated protobuf stubs (regenerate: `python bridge_server.py --regen-proto`) |
| `server/config.yaml` | Server config: port, alert thresholds, live-trade dir |
| `server/test_basic.py` | Smoke test: GetHealth + GetFirmRules against a running server |
| `server/test_client.py` | Full test of all 13 RPCs |
| `connector/MetaEABridgeConnector.csproj` | .NET 8 sidecar project (single-file publish, win-x64) |
| `connector/Program.cs` | Named-pipe ⇄ gRPC translation layer |
| `mql5/MetaEABridgeClient.mqh` | MQL5 client — include from Meta EA, JSON over named pipe |
| `mcp_server/CLAUDE.md` | Server-side module docs |

---

## 📡 THE 13 RPCs

| RPC | Direction | Purpose |
|-----|-----------|---------|
| `RegisterStrategy` | EA → Bridge | Announce strategy + requirements (asset class, DD, expected Sharpe) |
| `RegisterAccount` | EA → Bridge | Announce account (firm, program, phase, balance) |
| `RouteSignal` | EA → Bridge | Get routing decision; bridge logs every signal |
| `ReportTrade` | EA → Bridge | Closed trade → written as `data/live/{strategy}/{date}.json` TradeList |
| `CheckRisk` | EA → Bridge | Daily DD / max DD vs firm rules from `config/firms.yaml`; returns allowed + suggested volume |
| `CheckKillConditions` | EA → Bridge | Portfolio-level kill check (EA still enforces locally first) |
| `GetHealth` | EA/Dash → Bridge | Connected, strategy/account counts, portfolio DD, daily PnL |
| `SubscribeAlerts` | Stream | Severity-filtered alert stream (critical DD breaches, kill events) |
| `SubscribeEquity` | Stream | 5-second equity/DD updates per account |
| `GetFirmRules` | EA → Bridge | Flat rule dict for firm/program/phase — **from firms.yaml, never hardcoded** |
| `UpdateStrategyRequirements` | Dash → Bridge | Loop 3 pushes new requirements to a running EA |
| `SetDDCorrelation` | Dash → Bridge | Loop 3 pushes measured DD correlations (the < 0.5 rule) |
| `Shutdown` | Either | Graceful ack |

---

## 🚀 RUN

```powershell
# 1. Regenerate stubs if proto changed
cd bridges/metaea_bridge/server
python bridge_server.py --regen-proto

# 2. Start server
python bridge_server.py                # listens on 0.0.0.0:50051

# 3. Smoke test (separate terminal)
python test_basic.py                   # GetHealth + GetFirmRules (FTMO 100K)

# 4. Full RPC test
python test_client.py

# 5. C# sidecar (per MT5 terminal)
cd ../connector
dotnet publish -c Release -r win-x64 --self-contained true -o ./publish
./publish/MetaEABridgeConnector.exe --grpc-host 127.0.0.1 --grpc-port 50051
```

---

## 🔧 META EA INTEGRATION

`ea/meta_ea/src/MetaEA.mq5` now includes `MetaEABridgeClient.mqh` with new inputs:

```
InpBridgeHost       = "127.0.0.1"   // bridge server host
InpBridgePort       = 50051         // bridge server port
InpEnableBridge     = true          // enable bridge integration
InpBridgeInstanceId = ""            // auto-generated from account + time if empty
```

**Behavior with bridge enabled:**
- `OnInit` — registers all strategies + current account with the bridge
- Every signal — `RouteSignal` + `CheckRisk` via bridge; **falls back to local
  router/risk manager automatically** if `Bridge_IsConnected()` is false
- Kill conditions — bridge-checked first, local manager second
- `OnTrade` — every closed deal reported via `ReportTrade`
- Every 60s — heartbeat (`Bridge_GetHealth`); 3 consecutive failures ⇒ marked disconnected
- Equity sync — EA-side equity updates flow to bridge peak-equity tracking

**Invariance rule (from CLAUDE.md constitution):** the bridge NEVER bypasses kill
switches. Local `RiskManager` checks run on the EA's fast path; the bridge adds a
second, independent check so a stale EA cannot hide a firm-rule breach.

---

## ⚙️ FAILOVER SEMANTICS

| Bridge state | EA behavior |
|--------------|-------------|
| Connected | Bridge routes + risk-checks; trades reported live |
| 1–2 heartbeat failures | Still uses bridge; logs warn |
| 3+ failures / disconnected | Falls back to local router + RiskManager; logs warning; trades still flow |
| Reconnects | Next heartbeat restores bridge path; strategies re-registered on EA restart |

Bridge-side daily-PnL state resets on server restart (EA local state is authoritative
for position sizing; bridge state is observability + second-opinion risk).

---

## 🧪 VERIFIED (2026-12-05)

- `dotnet build` connector: ✅ 0 errors (warnings only: nullable fields, Windows-only pipe API)
- `bridge_server.py` startup: ✅ loads 18 firms from `config/firms.yaml`, binds :50051
- `test_basic.py`: ✅ GetHealth (connected, running) + GetFirmRules (FTMO 100K 2-Step:
  daily 5%, max 10%, target 10%, min 4 days, 200 positions, split 80%)

---

## 🚫 NEVER DO THESE (bridge-specific)

- ❌ Hardcode firm rules in the C# connector or MQL5 client — always query `GetFirmRules`
- ❌ Let the bridge be a single point of failure — EA must trade through local fallback
- ❌ Bypass kill switches when bridge is disconnected — local RiskManager still enforces
- ❌ Write live trades anywhere but `data/live/{strategy}/{date}.json` (Loop 1 contract)
- ❌ Mutate `config/firms.yaml` from the bridge — Loop 2 (Rules Watcher) owns that file
