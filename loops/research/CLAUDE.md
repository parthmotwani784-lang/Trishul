# CLAUDE.md — Loop 3: Research Pipeline

> **Location**: `loops/research/`
> **Purpose**: Idea → Code → Backtest → Robustness → Multi-TF/Inst → Deploy → Loop 1 watches

---

## 🎯 LOOP OVERVIEW

**Schedule**: Continuous (50 strategies/week target)
**Human Input**: Hypothesis selection (taste), kill conditions (judgment)
**Agent Does**: Everything else — coding, debugging, backtesting, optimization, validation

### Pipeline Stages
```
1. IDEA GENERATION
   ├── Read vault/obsidian/01_Hypotheses/
   ├── Read vault/obsidian/03_Patterns/ (verified edges)
   └── Read vault/obsidian/04_Regimes/ (regime detection)
   → Output: Hypothesis card (entry/exit/stop/sizing)

2. CODE GENERATION
   ├── Generate strategy code (MQL5/Pine/Python)
   ├── Implement IStrategy interface
   └── Define kill conditions in StrategyParams
   → Output: Strategy file in ea/meta_ea/strategies/ or bridges/

3. BACKTEST (NT8/MT5)
   ├── In-sample (2018+ intraday / 2008+ daily)
   ├── Out-of-sample (25% locked data)
   ├── Param robustness (±25% all params)
   ├── Multi-timeframe (15m→30m→1h→4h consistency)
   ├── Multi-instrument (20+ same asset class)
   └── Statistical significance (p < 0.05)
   → Output: TradeList + full gate report

4. QUANT DASH VALIDATION
   ├── Monte Carlo (10k sims, block bootstrap)
   ├── Prop firm simulation (all firms)
   ├── Drawdown correlation vs portfolio (< 0.5)
   └── Portfolio fit check
   → Output: Gate 1-10 PASS/FAIL

5. DEPLOY
   ├── Paper trading (30 days demo)
   ├── Small live (1 account, min size)
   └── Scale per portfolio optimizer
   → Loop 1 (Audit) begins monitoring
```

---

## 🔧 KEY FILES (Planned)

| File | Purpose |
|------|---------|
| `pipeline.py` | Main orchestrator — runs full pipeline |
| `hypothesis_generator.py` | Generate hypotheses from vault patterns |
| `code_generator.py` | Generate MQL5/Pine/Python strategy code |
| `backtest_runner.py` | Run backtests on NT8/MT5 via bridges |
| `gate_validator.py` | Run all 10 gate checks |
| `deploy_manager.py` | Handle paper → live → scale deployment |

---

## 📋 GATE VALIDATOR (Gate 1-10)

```python
class GateValidator:
    def __init__(self, trades: TradeList, strategy_config: dict):
        self.trades = trades
        self.config = strategy_config
        self.results = {}
    
    def run_all_gates(self) -> GateReport:
        self.results[1] = self.gate_1_in_sample()
        self.results[2] = self.gate_2_out_of_sample()
        self.results[3] = self.gate_3_param_robustness()
        self.results[4] = self.gate_4_multi_timeframe()
        self.results[5] = self.gate_5_multi_instrument()
        self.results[6] = self.gate_6_statistical_significance()
        self.results[7] = self.gate_7_monte_carlo()
        self.results[8] = self.gate_8_portfolio_fit()
        self.results[9] = self.gate_9_prop_firm_sim()
        self.results[10] = self.gate_10_paper_live()
        
        return GateReport(self.results)
    
    def gate_1_in_sample(self) -> GateResult:
        """Profitable 2018+ (intraday) / 2008+ (daily)"""
        stats = self.trades.summary_stats()
        passed = stats['total_pnl'] > 0
        return GateResult(1, "In-Sample", passed, stats['total_pnl'])
    
    def gate_2_out_of_sample(self) -> GateResult:
        """Profitable on 25% locked data"""
        oos_trades = self.trades.filter_date(
            self.config['oos_start'], self.config['oos_end']
        )
        passed = oos_trades.summary_stats()['total_pnl'] > 0
        return GateResult(2, "Out-of-Sample", passed, oos_trades.summary_stats()['total_pnl'])
    
    def gate_3_param_robustness(self) -> GateResult:
        """±25% all params → all variations profitable"""
        # Requires running backtest variations
        # For now, check if param sensitivity analysis exists
        passed = self.config.get('robustness_verified', False)
        return GateResult(3, "Param Robustness", passed, "Requires variation backtests")
    
    def gate_4_multi_timeframe(self) -> GateResult:
        """Directional consistency: 15m → 30m → 1h → 4h"""
        # Check if strategy profitable on multiple TFs
        passed = self.config.get('multi_tf_verified', False)
        return GateResult(4, "Multi-Timeframe", passed, "Requires multi-TF backtests")
    
    def gate_5_multi_instrument(self) -> GateResult:
        """Works on 20+ symbols same asset class"""
        symbols = self.trades.df['symbol'].nunique()
        passed = symbols >= 20
        return GateResult(5, "Multi-Instrument", passed, f"{symbols} symbols")
    
    def gate_6_statistical_significance(self) -> GateResult:
        """P-value < 0.05 (Sharpe × √(N/252) → t-stat)"""
        from dash.quant_dash.core.statistics import statistical_significance
        p_value, passed = statistical_significance(self.trades)
        return GateResult(6, "Statistical Significance", passed, f"p={p_value:.4f}")
    
    def gate_7_monte_carlo(self) -> GateResult:
        """95%ile drawdown < prop firm daily limit"""
        from dash.quant_dash.core.monte_carlo import MonteCarloEngine, MonteCarloConfig
        config = MonteCarloConfig(n_simulations=10000, method="block_bootstrap")
        result = MonteCarloEngine().run(self.trades, config)
        # Check against typical prop firm daily DD (5%)
        passed = result.max_drawdown_pct['p95'] < 0.05
        return GateResult(7, "Monte Carlo", passed, f"95%ile DD: {result.max_drawdown_pct['p95']:.2%}")
    
    def gate_8_portfolio_fit(self) -> GateResult:
        """Drawdown correlation < 0.5 vs ALL existing"""
        from dash.quant_dash.core.correlation import CorrelationEngine
        portfolio_strategies = load_portfolio_strategies()
        portfolio_strategies[self.config['name']] = self.trades
        
        engine = CorrelationEngine()
        pairs = engine.find_diverse_pairs(portfolio_strategies, dd_corr_threshold=0.5)
        
        # Check if THIS strategy has any violations
        violations = [p for p in pairs if self.config['name'] in (p[0], p[1]) and p[2].drawdown_corr >= 0.5]
        passed = len(violations) == 0
        return GateResult(8, "Portfolio Fit", passed, f"Violations: {len(violations)}")
    
    def gate_9_prop_firm_sim(self) -> GateResult:
        """Positive EV after fees, realistic pass rate"""
        from dash.quant_dash.simulator.prop_simulator import run, coin_flip_baseline, load_all_firms
        
        firms = load_all_firms()
        best_edge = 0
        best_firm = None
        
        for firm_name, programs in firms.items():
            for program in programs:
                if compatible(self.config['symbol'], program):
                    result = run(self.trades, program)
                    baseline = coin_flip_baseline(program)
                    edge = result.ev_per_ticket / baseline.ev_per_ticket if baseline.ev_per_ticket > 0 else 0
                    if edge > best_edge:
                        best_edge = edge
                        best_firm = f"{firm_name} {program.name}"
        
        passed = best_edge > 1.0
        return GateResult(9, "Prop Firm Sim", passed, f"Best: {best_firm}, Edge: {best_edge:.2f}")
    
    def gate_10_paper_live(self) -> GateResult:
        """Paper 30 days → small real → scale"""
        # This is a deployment gate, not a backtest gate
        passed = self.config.get('paper_verified', False) and self.config.get('live_verified', False)
        return GateResult(10, "Paper → Live", passed, "Requires live deployment")
```

---

## 💡 HYPOTHESIS GENERATION

From vault patterns:
```python
# Verified patterns in vault/obsidian/03_Patterns/
PATTERNS = [
    "Donchian Breakout",
    "Keltner Channel Breakout", 
    "Opening Range Breakout (ORB)",
    "EMA Trend Follow (9/21 crossover)",
    "VWAP Mean Reversion",
    "RSI(2) Mean Reversion",
    "Bollinger Band Squeeze",
    "Heikin Ashi Trend",
    "Supertrend Trailing",
    "Volume Profile POC/VAH/VAL",
]
```

Generate hypothesis cards:
```markdown
# Hypothesis: Donchian Breakout NQ 15m

**Entry**: Price breaks 20-period Donchian high/low
**Exit**: 2R target or trailing stop at 10-period Donchian
**Stop**: 1.5× ATR(14) from entry
**Sizing**: 0.5% risk per trade, max 2 positions
**Regime**: Trend (ADX > 25)
**Instruments**: NQ, ES, YM, RTY (indices futures)
**Timeframes**: 15m, 30m, 1h
**Kill Conditions**:
  - DD > 2× backtest max DD (16%)
  - Win rate drop > 15% in trend regime
  - PF < 1.0 for 60 trades
```

---

## 🚀 USAGE

```bash
# Run full pipeline for one hypothesis
cd loops/research
python -m pipeline --hypothesis "Donchian Breakout NQ 15m"

# Run continuous (daemon mode)
python -m pipeline --daemon --target 50  # 50 strategies/week
```

---

## 🔗 INTEGRATION

- **Reads from**: `vault/obsidian/` (hypotheses, patterns, regimes)
- **Uses**: 
  - `bridges/nt8/` (NT8 backtest)
  - `bridges/mt5/` (MT5 backtest)
  - `dash/quant_dash/core/` (correlation, monte_carlo, statistics)
  - `dash/quant_dash/simulator/` (prop simulator)
  - `dash/quant_dash/optimizer/` (portfolio fit)
  - `ea/meta_ea/` (strategy deployment)
- **Writes to**: `vault/obsidian/02_Backtests/` (gate results), `ea/meta_ea/strategies/`
- **Triggers**: Loop 1 (audit) begins monitoring deployed strategies

---

## 📝 STATUS

**NOT YET IMPLEMENTED** — Phase 0 item

Priority: After all bridges, Quant Dash core, and Meta EA are complete.