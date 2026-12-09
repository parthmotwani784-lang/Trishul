# CLAUDE.md — Quant Dash UI Module

> **Location**: `dash/quant_dash/ui/`
> **Purpose**: React/TypeScript dashboard for visualizing portfolio, correlations, Monte Carlo, prop sim results

---

## 🎯 MODULE OVERVIEW

Real-time dashboard for monitoring the trading factory. Consumes data from Quant Dash core modules via WebSocket/API.

---

## 🔧 KEY FILES (Planned)

| File | Purpose |
|------|---------|
| `package.json` | Dependencies, scripts |
| `vite.config.ts` | Vite config |
| `src/main.tsx` | Entry point |
| `src/App.tsx` | Main app with routing |
| `src/pages/Dashboard.tsx` | Main portfolio view |
| `src/pages/Correlation.tsx` | Correlation heatmap |
| `src/pages/MonteCarlo.tsx` | Monte Carlo distributions |
| `src/pages/PropSim.tsx` | Prop firm simulation results |
| `src/pages/Strategies.tsx` | Strategy list with gate status |
| `src/pages/Audit.tsx` | Loop 1 audit reports |
| `src/pages/Firms.tsx` | Firm rankings & rule changes |
| `src/components/` | Reusable UI components |
| `src/hooks/` | Custom React hooks |
| `src/api/` | API client for Python backend |

---

## 🏗️ TECH STACK

- **React 18** + **TypeScript**
- **Vite** for build/dev
- **Tailwind CSS** for styling
- **TanStack Query** for server state
- **Zustand** for client state
- **Recharts** for charts
- **WebSocket** for real-time updates

---

## 📊 PAGES

### Dashboard (Portfolio Overview)
- Total equity curve (live + paper)
- Monthly P&L bars
- Active strategies count
- Portfolio Sharpe, Max DD, Win Rate
- Top 5 strategies by EV
- Firm allocation pie chart

### Correlation
- Drawdown correlation heatmap (primary)
- Returns correlation heatmap
- Tail correlation matrix
- Rolling correlation charts (per pair)
- Violation alerts (DD corr > 0.5)

### Monte Carlo
- Max DD distribution histogram
- Final equity distribution
- Sample equity curves (spaghetti plot)
- Ruin/blowup probability gauges
- Prop firm pass probability

### Prop Sim
- Firm comparison table (EV/ticket, edge ratio)
- Phase 1/2/funded pass rates
- Coin-flip baseline comparison
- Best firm per strategy

### Strategies
- Strategy table: name, symbol, TF, gates (1-10), status
- Gate status badges (✅/❌/⏳)
- Drill-down: backtest metrics, equity curve, trades
- Deploy button (paper → live → scale)

### Audit
- Latest audit report
- Alert history
- Live vs backtest comparison charts
- Kill switch status per strategy

### Firms
- Firm ranking table (edge ratio)
- Rule change log
- Program comparison
- Payout history

---

## 🔌 BACKEND API (Python)

```python
# dash/quant_dash/ui/backend.py (planned)
from fastapi import FastAPI, WebSocket
from dash.quant_dash.core import *

app = FastAPI()

@app.get("/api/portfolio")
async def get_portfolio():
    """Current portfolio state."""
    ...

@app.get("/api/correlation")
async def get_correlation():
    """DD correlation matrix."""
    ...

@app.get("/api/monte-carlo/{strategy}")
async def get_monte_carlo(strategy: str):
    """MC results for strategy."""
    ...

@app.get("/api/prop-sim/{strategy}")
async def get_prop_sim(strategy: str):
    """Prop firm sim results."""
    ...

@app.get("/api/strategies")
async def get_strategies():
    """All strategies with gate status."""
    ...

@app.get("/api/audit/latest")
async def get_latest_audit():
    """Latest audit report."""
    ...

@app.get("/api/firms/ranking")
async def get_firm_ranking():
    """Firm ROI rankings."""
    ...

@app.websocket("/ws/live")
async def websocket_live(ws: WebSocket):
    """Real-time equity, trades, alerts."""
    ...
```

---

## 🚀 USAGE

```bash
# Development
cd dash/quant_dash/ui
npm install
npm run dev

# Build
npm run build

# Preview build
npm run preview
```

---

## 🔗 INTEGRATION

- **Backend**: Python FastAPI (separate process) serving Quant Dash core data
- **WebSocket**: Real-time updates from Meta EA / Audit Agent
- **Data Source**: `dash/quant_dash/data/backtest_cache.py`, `live_trades.py`

---

## 📝 STATUS

**NOT YET IMPLEMENTED** — Phase 1 item

Priority: After Quant Dash core modules (correlation, monte_carlo, statistics, prop_simulator) are complete.