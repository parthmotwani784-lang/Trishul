# Trishul — Autonomous Algo Trading Factory

> **Build the machine that builds the strategies** — Not a single strategy, but a factory.

## 🎯 Overview

Trishul is a fully automated research → validation → deployment → monitoring pipeline for prop firm portfolio trading. It operates 24/7 with three autonomous loops:

```
┌─────────────────────────────────────────────────────────────────┐
│                      TRISHUL TRADING FACTORY                    │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  LOOP 1: AUDIT          LOOP 2: RULES          LOOP 3: RESEARCH│
│  ├─ Live vs backtest    ├─ 71 firm scrape      ├─ Idea→Code     │
│  ├─ Regime divergence   ├─ Diff detection      ├─ Robustness    │
│  └─ Report only         └─ Re-simulate         └─ Deploy→Loop1  │
│           │                     │                      │        │
│           └─────────────────────┼──────────────────────┘        │
│                                 ▼                                │
│                    ┌─────────────────────────┐                   │
│                    │     QUANT DASH (Brain)  │                   │
│                    │  • Correlation Engine   │                   │
│                    │  • Prop Firm Simulator  │                   │
│                    │  • Monte Carlo / P-val  │                   │
│                    │  • Portfolio Optimizer  │                   │
│                    └───────────┬─────────────┘                   │
│                                │                                 │
│              ┌─────────────────┼─────────────────┐               │
│              ▼                 ▼                 ▼               │
│       ┌────────────┐    ┌────────────┐    ┌────────────┐        │
│       │ NT8 Bridge │    │ MT5 Bridge │    │ TV Bridge  │        │
│       │ (Futures)  │    │ (CFDs)     │    │(Screening) │        │
│       └─────┬──────┘    └─────┬──────┘    └─────┬──────┘        │
│             └─────────────────┼─────────────────┘               │
│                               ▼                                 │
│                    ┌─────────────────────────┐                   │
│                    │      META EA (Executor) │                   │
│                    │  • 20+ strategies       │                   │
│                    │  • Router (1 trade/acct)│                   │
│                    │  • Firm rule templates  │                   │
│                    │  • Kill switches        │                   │
│                    └─────────────────────────┘                   │
└─────────────────────────────────────────────────────────────────┘
```

## 🚀 Quick Start

### 1. Install Dependencies

```bash
# Python dependencies
pip install -r requirements.txt

# Optional: For YAML config loading
pip install pyyaml
```

### 2. Install MetaTrader 5
- Download from [metaquotes.net](https://www.metaquotes.net/en/metatrader5)
- Install build 4000+ (64-bit)
- Note the installation path (default: `C:\Program Files\MetaTrader 5\terminal64.exe`)

### 3. Build .NET Connector

```bash
cd bridges/mt5/connector
dotnet publish -c Release -r win-x64 --self-contained true
# Output: bin/Release/net8.0/win-x64/publish/MT5Connector.exe
```

### 4. Configure MT5 Bridge

Edit `bridges/mt5/config.yaml` with your MT5 path:
```yaml
mt5_terminal_path: "C:\\Program Files\\MetaTrader 5\\terminal64.exe"
```

### 5. Run Components

#### A. Download Dukascopy Tick Data
```bash
# Download EURUSD for January 2024
python bridges/mt5/data_pipeline/dukascopy_downloader.py --symbol EURUSD --year 2024 --month 1

# Download date range
python bridges/mt5/data_pipeline/dukascopy_downloader.py --symbol XAUUSD --start 2023-01-01 --end 2023-12-31
```

#### B. Start Streamlit Simulator GUI
```bash
streamlit run dash/quant_dash/ui/streamlit/simulator_gui.py
# Opens at http://localhost:8501
```

#### C. Start MT5 Bridge MCP Server
```bash
# HTTP mode (for testing)
python bridges/mt5/mcp_server/mcp_server.py --config bridges/mt5/config.yaml

# STDIO mode (for Claude Code integration)
python bridges/mt5/mcp_server/mcp_server.py --config bridges/mt5/config.yaml --stdio
```

## 📁 Project Structure

```
trishul/
├── CLAUDE.md                          # Master agent instructions
├── config/
│   └── firms.yaml                     # 15+ prop firms, all programs, rules
├── bridges/
│   ├── nt8/                           # NinjaTrader 8 bridge (Python + C#)
│   ├── mt5/
│   │   ├── config.yaml                # MT5 bridge config
│   │   ├── connector/                 # .NET 8 connector (DLL)
│   │   ├── ea/BridgeEA.mq5            # MQL5 Bridge EA
│   │   ├── mcp_server/                # MCP server for Claude Code
│   │   └── data_pipeline/             # Dukascopy → MT5 converter
│   └── tradingview/                   # TradingView bridge (Node.js)
├── ea/meta_ea/                        # Meta EA (MQL5) - executor
├── dash/quant_dash/
│   ├── simulator/
│   │   └── prop_simulator.py          # Core rule engine (offline)
│   └── ui/streamlit/
│       └── simulator_gui.py           # Streamlit GUI
├── loops/
│   ├── audit/                         # Loop 1: Nightly audit
│   ├── rules_watcher/                 # Loop 2: Firm rule scraper
│   └── research/                      # Loop 3: Research pipeline
├── tests/
│   └── test_prop_simulator.py         # Comprehensive tests
└── data/
    ├── tick/                          # Raw tick data (Dukascopy)
    ├── backtests/                     # Backtest results cache
    └── live/                          # Live trade logs
```

## 🎯 Prop Firm Simulator (Core)

The simulator runs **entirely offline** — no real accounts needed. It models exact prop firm rules:

| Rule Type | Modeled? |
|-----------|----------|
| Daily Drawdown | ✅ |
| Max Drawdown (trailing) | ✅ |
| Profit Target | ✅ |
| Min Trading Days | ✅ |
| Consistency Rule (max daily % of profit) | ✅ |
| News Filter | ✅ (warning) |
| Weekend Hold | ✅ |
| Max Positions | ✅ |

### Usage from Python
```python
from dash.quant_dash.simulator.prop_simulator import simulate_trades

trades = [...]  # Your backtest trades
result = simulate_trades(trades, firm="ftmo", account_size=100000)

print(result.summary())
# FTMO - 100K 2-Step (PHASE_1) — ✅ PASSED
#   Final Equity: $108,500.00 (+8.50%)
#   Max DD: 4.20%
#   Trading Days: 45
#   Days to Target: 38
```

### Streamlit GUI
```bash
streamlit run dash/quant_dash/ui/streamlit/simulator_gui.py
```
- Upload CSV/JSON trade files
- Select firm & phase
- Visual equity curve with breach markers
- Export JSON report

## 🏦 Supported Firms (config/firms.yaml)

| Firm | Type | Fee | Target | Max DD | Daily DD | Split | EA Allowed |
|------|------|-----|--------|--------|----------|-------|------------|
| FTMO | 2-Step | $540 | 10% | 10% | 5% | 80% | ✅ |
| FundedNext | 2-Step | $300 | 10% | 10% | 5% | 80% | ✅ |
| Apex | 1-Step | $150 | 6% | 4% | 3% | 90% | ✅ |
| Topstep | 1-Step | $165 | 6% | 3% | 2% | 90% | ✅ |
| Tradeify | 2-Step | $297 | 8% | 10% | 5% | 80% | ✅ |
| The Trading Pit | 2-Step | $349 | 8% | 10% | 5% | 80% | ✅ |
| Funding Pips | 2-Step | $297 | 8% | 10% | 5% | 80% | ✅ |
| Hola Prime | 2-Step | $297 | 8% | 10% | 5% | 80% | ✅ |
| Fintokei | 2-Step | $349 | 8% | 10% | 5% | 80% | ✅ |
| Hantec | 2-Step | $297 | 8% | 10% | 5% | 80% | ✅ |
| Fexify | 2-Step | $297 | 8% | 10% | 5% | 80% | ✅ |
| Eightcap | 2-Step | $297 | 8% | 10% | 5% | 80% | ✅ |
| Darwinex | DarwinIA | $0 | 5% | 10% | 5% | 15% | ✅ |

**⚠️ Key Restrictions Coded:**
- **Apex/Topstep**: News filter + No weekend hold
- **FTMO/FundedNext/others**: Consistency rule (max 30% daily profit of total)
- **Apex**: Max 20 positions, **Topstep**: Max 15 positions

## 📊 10-Gate Strategy Validation

Every strategy must pass ALL gates:

| # | Gate | Criteria |
|---|------|----------|
| 1 | In-Sample | Profitable 2018+ (intraday) / 2008+ (daily) |
| 2 | Out-of-Sample | Profitable on 25% locked data |
| 3 | Param Robustness | ±25% all params → all profitable |
| 4 | Multi-TF | Directional consistency: 15m→30m→1h→4h |
| 5 | Multi-Instrument | Works on 20+ symbols same asset class |
| 6 | Statistical | P-value < 0.05 (Sharpe × √(N/252)) |
| 7 | Monte Carlo | 95%ile DD < prop firm daily limit |
| 8 | Portfolio Fit | Drawdown correlation < 0.5 vs ALL |
| 9 | Prop Sim | Positive EV after fees, realistic pass rate |
| 10 | Paper → Live | 30 days paper → small real → scale |

## 🔧 Development

### Running Tests
```bash
python tests/test_prop_simulator.py
```

### Adding a New Firm
1. Edit `config/firms.yaml`
2. Add firm config following existing schema
3. Run tests to verify simulator works

### MT5 Bridge Development
1. Build connector: `dotnet publish -c Release`
2. Copy `BridgeEA.mq5` to MT5 `Experts` folder
3. Compile in MetaEditor (F7)
4. Drag EA onto chart, enable "Allow DLL Imports"
5. Start MCP server

## 📈 Roadmap

- [x] Monorepo structure
- [x] Prop Firm Simulator (core rule engine)
- [x] Streamlit GUI
- [x] Dukascopy → MT5 data pipeline
- [x] MT5 Bridge MCP server skeleton
- [ ] .NET Connector build & test
- [ ] MQL5 Bridge EA compilation
- [ ] NT8 Bridge (when NT8 available)
- [ ] Quant Dash core (correlation, Monte Carlo, optimizer)
- [ ] Loop 1: Audit Agent
- [ ] Loop 2: Rules Watcher
- [ ] Loop 3: Research Pipeline
- [ ] Meta EA (router, risk, firm templates)

## 📝 License

Proprietary — Trishul Trading Factory

---

**Next**: Install MT5, build .NET connector, test end-to-end backtest pipeline.