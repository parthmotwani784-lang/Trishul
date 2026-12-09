# CLAUDE.md — Trishul Autonomous Trading Factory

> **Place this file at repo root: `trishul/CLAUDE.md`**
> Every Claude Code session reads this first. It is the single most important file for agent effectiveness.

---

## 🎯 PROJECT IDENTITY

**Project**: Trishul — Fully autonomous algorithmic trading factory for prop firm portfolio  
**Mission**: Build a self-running research → validation → deployment → monitoring pipeline that operates 24/7 with minimal human intervention  
**Philosophy**: "Build the machine that builds the strategies" — not a single strategy, but a factory  
**Human Role**: Taste (which hypotheses to test), Judgment (kill conditions, portfolio construction), Capital allocation decisions  
**Agent Role**: Everything else — coding, debugging, backtesting, optimization, monitoring, rule-tracking, deployment

---

## 🏗️ SYSTEM ARCHITECTURE (Three Loops)

```
LOOP 1: AUDIT AGENT          LOOP 2: RULES WATCHER         LOOP 3: RESEARCH PIPELINE
├─ Nightly live trade pull   ├─ 6hr firm rule scrape       ├─ Idea → Code → Backtest
├─ Compare vs backtest       ├─ Diff detection             ├─ Robustness (±25% params)
├─ Flag regime divergence    ├─ Auto-resimulate            ├─ Multi-TF / Multi-inst
└─ Report only (no modify)   └─ Rank firms by ROI          └─ Deploy → Loop 1 watches
```

**Core Brain**: Quant Dash (correlation engine, prop sim, Monte Carlo, portfolio optimizer)  
**Execution**: Meta EA (MQL5, 20+ strategies, router, firm templates, kill switches)  
**Bridges**: NT8 (futures), MT5 (CFDs), TradingView (screening)  
**Orchestration**: Claude Code + Codex Live Voice

---

## 🛠️ PLATFORMS & CONVENTIONS

### NinjaTrader 8 (Futures)
- **Path**: `Documents/NinjaTrader 8/bin/Custom/Strategies/`
- **Compile**: F5 in NinjaScript Editor → BacktestBridge.cs writes `compile_signal.txt`
- **Backtest**: Strategy Analyzer → pyautogui automation → results in `Documents/NinjaTrader 8/db/backtest/`
- **Data**: CME via NT8 (tick/second/minute), commission templates pre-set
- **Instruments**: NQ, ES, YM, RTY, GC, SI, CL, ZB, ZN, 6E, 6J, 6A, 6B, 6C

### MetaTrader 5 (CFDs)
- **Terminal ID**: `File → Open Data Folder` → folder name (long hex string)
- **Bridge EA**: Drag onto any chart → `Allow DLL Imports` checked
- **MCP Server**: Exposes `compile_backtest()`, `run_backtest()`, `get_results()`
- **Data Sources**: 
  - Dukascopy (tick, free, 2003+)
  - IC Markets (live spread/commission)
  - DarwinX (verified, normalized)
- **Instruments**: XAUUSD, US30, US100, US500, BTCUSD, ETHUSD, EURUSD, GBPUSD, USDJPY, AUDUSD, NZDUSD, USDCAD, USDCHF

### TradingView (Screening Only)
- **Desktop App**: Electron → Chrome DevTools Protocol (port 9222)
- **Use Case**: Fast high-TF screening → promote to NT8/MT5 for serious test
- **Limitation**: Engine less accurate; treat as filter only

---

## 📊 STRATEGY DEVELOPMENT GATE (ALL MUST PASS)

| # | Test | Criteria |
|---|------|----------|
| 1 | In-Sample | Profitable 2018+ (intraday) / 2008+ (daily) |
| 2 | Out-of-Sample | Profitable on 25% locked data (never seen) |
| 3 | Param Robustness | ±25% all params → all variations profitable |
| 4 | Multi-Timeframe | Directional consistency: 15m → 30m → 1h → 4h |
| 5 | Multi-Instrument | Works on 20+ symbols same asset class |
| 6 | Statistical Significance | P-value < 0.05 (Sharpe × √(N/252) → t-stat) |
| 7 | Monte Carlo | 95%ile drawdown < prop firm daily limit |
| 8 | Portfolio Fit | Drawdown correlation < 0.5 vs ALL existing |
| 9 | Prop Firm Sim | Positive EV after fees, realistic pass rate |
| 10 | Paper → Live | Paper 30 days → small real → scale |

**Kill Conditions (defined BEFORE deploy):**
- Drawdown > 2× backtest max DD
- Win rate drops > 15% below backtest in winning regime
- Profit factor < 1.0 for 60 consecutive trades
- Regime change detected (trend → chop / chop → trend)

---

## 🏦 PROP FIRM RULES (Config-Driven)

**File**: `config/firms.yaml` — All firms, all programs, all rules as structured data

### Key Rule Categories (Every Firm)
```yaml
firm_name:
  programs:
    - name: "100K 2-Step"
      fee: 500
      phase_1:
        target_pct: 8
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

### Coin-Flip Baseline Formula
```
pass_prob = DD / (Target + DD)
ev_per_ticket = pass_prob × profit_split × DD / fee
```
**Perpetual firms** ($15 eval): Best ROI — cheap tickets, static DD  
**CFD firms** ($100-500): Higher absolute payouts, 6-10× coin-flip  
**Futures firms** ($100+): Forced live migration kills scaling

---

## 📁 FILE STRUCTURE CONVENTIONS

```
trishul/
├── CLAUDE.md                          # THIS FILE
├── bridges/
│   ├── nt8/
│   │   ├── python/pipeline.py         # Main entry: deploy → compile → run → parse
│   │   ├── csharp/BacktestBridge.cs   # NT8 addon: compile signal + results export
│   │   └── config.json                # Default backtest params
│   ├── mt5/
│   │   ├── mcp_server.py              # MCP server for Claude
│   │   ├── connector/                 # .NET 8 project
│   │   └── ea/BridgeEA.mq5            # Bridge EA (Allow DLL Imports)
│   └── tradingview/
├── ea/meta_ea/
│   ├── src/
│   │   ├── MetaEA.mq5                 # Main EA
│   │   ├── Router.mqh                 # Trade routing logic
│   │   ├── RiskManager.mqh            # Daily/weekly caps, kill switches
│   │   ├── FirmTemplates.mqh          # All firm rules as structs
│   │   └── StrategyInterface.mqh      # Standard strategy interface
│   ├── strategies/                    # Compiled strategy includes (.mqh)
│   └── config/                        # Account mapping, sizing, firm assignment
├── dash/quant_dash/
│   ├── core/
│   │   ├── trade_schema.py            # Unified TradeList class
│   │   ├── correlation.py             # 5 correlation types
│   │   ├── prop_simulator.py          # Rule engine + coin-flip baseline
│   │   ├── monte_carlo.py             # Shuffle trades, drawdown dist
│   │   └── statistics.py              # P-value, Sharpe, t-stat
│   ├── optimizer/
│   │   ├── portfolio_builder.py       # Group by DD corr < 0.5
│   │   └── router_sim.py              # Simulate router + firm rules
│   └── ui/                            # React dashboard
├── loops/
│   ├── audit/audit_agent.py
│   ├── rules_watcher/watcher.py
│   └── research/pipeline.py
├── voice/codex_orchestrator/
├── vault/obsidian/                    # Knowledge base
├── config/
│   ├── firms.yaml                     # All 71 firms' rules
│   └── instruments.yaml               # Symbol specs, sessions, costs
├── data/
│   ├── tick/                          # Raw tick data (gitignored)
│   ├── backtests/                     # Results cache
│   └── live/                          # Live trade logs from EA
└── tests/
```

---

## 💻 CODING STANDARDS

### Python (Bridges, Dash, Loops)
- **Version**: 3.10+ (match-case, union types)
- **Style**: Ruff (lint), Black (format), type hints mandatory
- **Async**: Use `asyncio` for I/O (bridge comms, file ops, web scraping)
- **Config**: Pydantic settings from YAML
- **Logging**: Structured JSON (structlog) — every operation traceable

### C# (NT8 Addon, MT5 Connector)
- **Target**: .NET 8
- **Style**: Microsoft conventions, nullable enabled
- **NT8**: BacktestBridge.cs must write `compile_signal.txt` on `OnStateChange → Active`
- **MT5 Connector**: Named pipes / TCP, protobuf for speed

### MQL5 (Meta EA, Bridge EA, Strategies)
- **Standard**: MQL5 (not MQL4), strict OOP
- **Strategy Interface**: Every strategy implements `IStrategy` (OnInit, OnTick, OnTrade, GetParams)
- **No Global Variables**: All state in classes
- **Error Handling**: Every external call checked, retry with backoff
- **Firm Templates**: Data-driven — rules in YAML → parsed to structs at init

### TypeScript/React (Dashboard)
- **Stack**: React 18, TypeScript, Vite, Tailwind, Recharts
- **State**: TanStack Query (server state), Zustand (client state)
- **Real-time**: WebSocket from Python backend → live equity updates

---

## 🔧 AGENT WORKFLOW RULES

### When Writing Code
1. **Read existing files first** — Never assume structure; explore the module
2. **Follow module CLAUDE.md** — Each subfolder has its own context file
3. **Write tests with code** — Unit test for every public function
4. **Compile/Run immediately** — Verify it works before moving on
5. **Commit atomic changes** — One logical change per commit

### When Backtesting
1. **Always include costs** — Commission + slippage (1-2 ticks futures, spread+1pt CFD)
2. **Real data only** — Dukascopy tick for MT5, CME tick for NT8
3. **Structured output** — JSON with: metrics, equity_curve[], trades[]
4. **Version results** — Save to `data/backtests/{strategy}/{timestamp}.json`

### When Modifying Meta EA
1. **Never break StrategyInterface** — Backward compatibility mandatory
2. **Test router logic** — Simulate multi-strategy, multi-account scenarios
3. **Verify firm templates** — Each rule change = re-run prop sim
4. **Kill switches first** — New strategy = kill conditions coded before deploy

---

## 📋 COMMON TASKS — AGENT PROMPTS

### New Strategy Development
> "Create a [breakout/trend/mean_reversion] strategy for [instrument] on [timeframe].
> Entry: [exact rule]. Exit: [exact rule]. Stop: [exact rule]. Sizing: [exact rule].
> Backtest [date range] on [NT8/MT5] with real costs. Return full gate report."

### Add Firm to Config
> "Add [firm name] to config/firms.yaml with all current programs and rules.
> Scrape their website for: fee, target, DD, daily DD, min days, split, scaling, restrictions.
> Run coin-flip baseline through prop_simulator.py and append to Quant Dash comparison."

### Debug Bridge
> "NT8 Bridge compile failed. Read compile_signal.txt and compiler output.
> Fix the NinjaScript error. Re-compile. Return success/failure."

### Portfolio Analysis
> "Import trade file at [path]. Compute drawdown correlation matrix vs all portfolio strategies.
> Flag any pair > 0.5. Run router simulation for top 3 firm configs. Output payouts/month, cost/payout."

---

## 🚫 NEVER DO THESE

- ❌ Skip out-of-sample test ("it looks good in-sample")
- ❌ Optimize parameters (round numbers only: 20, 50, 100, 200)
- ❌ Deploy without prop firm simulation
- ❌ Copy trades to multiple accounts (router picks ONE)
- ❌ Ignore drawdown correlation (>0.5 = no deploy together)
- ❌ Use simulated/approximate data for validation
- ❌ Hardcode firm rules in EA (config-driven only)
- ❌ Deploy without kill conditions defined
- ❌ Risk more than challenge fee per account (capped downside)
- ❌ Trade without VPS watchdog + auto-reconnect

---

## 🔑 KEY FILES TO READ ON STARTUP

| File | Why |
|------|-----|
| `CLAUDE.md` (this) | Master context |
| `bridges/nt8/CLAUDE.md` | NT8 paths, compiler, config |
| `bridges/mt5/CLAUDE.md` | Terminal ID, MCP tools, data sources |
| `ea/meta_ea/CLAUDE.md` | Router, firm templates, strategy interface |
| `dash/quant_dash/CLAUDE.md` | Data schemas, simulator API, correlation methods |
| `config/firms.yaml` | All firm rules (source of truth) |
| `config/instruments.yaml` | Symbol specs, sessions, costs |

---

## 📈 SUCCESS METRICS (Track in Quant Dash)

| Metric | Target |
|--------|--------|
| Months with ≥1 payout | >88% |
| Cost per payout | <$200 |
| Portfolio Sharpe | >2.0 |
| Max portfolio DD | <10% |
| Strategies in portfolio | 20+ (Phase 2), 50+ (Phase 3) |
| Active prop accounts | 40+ (Phase 2), 100+ (Phase 3) |
| Firms diversified | 8+ |
| Research throughput | 50 strategies/week |

---

## 🎙️ VOICE ORCHESTRATION (Codex Live Voice)

**Commands I Use:**
- "Heart" / "Hey Claude" — Wake word
- "Run gold breakout backtest 2018 to now" → NT8 Bridge
- "Switch to MT5, same strategy, real ticks" → MT5 Bridge
- "How's the audit agent?" → Loop 1 status
- "Any firm rule changes today?" → Loop 2 status
- "Read me the drawdown numbers" → Quant Dash query

**Agent Sessions (Persistent):**
1. `nt8-bridge` — NT8 project folder
2. `mt5-bridge` — MT5 project folder  
3. `quant-dash` — Dash project folder
4. `meta-ea` — EA project folder
5. `loops` — Loops project folder

---

## 📚 KNOWLEDGE BASE (Obsidian Vault)

**Path**: `vault/obsidian/`

**Structure:**
```
vault/obsidian/
├── 01_Hypotheses/           # Strategy ideas, tagged by asset class + regime
├── 02_Backtests/            # Gate results, linked to strategy files
├── 03_Patterns/             # Verified edges (Donchian, Keltner, Opening Range, etc.)
├── 04_Regimes/              # Market condition definitions + detection rules
├── 05_Firms/                # Firm analysis, rule changes, payout history
├── 06_Books/                # Carver, Davy, Zuckerman, Simons — structured notes
├── 07_Sessions/             # Research session logs (auto-captured from Claude)
└── 08_Kill_Conditions/      # Per-strategy death criteria
```

**Agent Access**: Research agent reads vault → proposes hypotheses → codes → tests

---

## 🚀 DEPLOYMENT CHECKLIST (Per Strategy)

- [ ] Gate 1-10 all PASS (documented in Quant Dash)
- [ ] Kill conditions defined + coded in Meta EA
- [ ] Drawdown correlation < 0.5 vs ALL portfolio
- [ ] Prop sim: positive EV for target firm(s)
- [ ] Router tested: strategy gets trades on correct accounts
- [ ] Paper trading: 30 days on demo, no rule breaches
- [ ] Small live: 1 account, minimum size, monitor daily
- [ ] Scale: add accounts per portfolio optimizer output
- [ ] Loop 1 monitoring: audit agent active
- [ ] Documentation: vault updated with strategy card

---

> **"The goal was never to find the strategy and trade it forever because Alpha has a half-life. What you watch today is one step of that loop. The step almost nobody does because until about a year ago, it took a quant team. Eventually, I want the whole research process running 24/7, stopping only where actual human judgment is needed."**
> 
> — *Trishul*

---

*This CLAUDE.md is the constitution. Every agent decision should be traceable to a rule here. Update it as the system evolves.*