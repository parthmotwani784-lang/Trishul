# CLAUDE.md — Obsidian Vault (Knowledge Base)

> **Location**: `vault/obsidian/`
> **Purpose**: Structured knowledge base for strategy research, patterns, regimes, firm analysis

---

## 🎯 VAULT OVERVIEW

The Obsidian vault is the **long-term memory** of the trading factory. Research agent reads from it, writes to it, and all human knowledge is captured here.

---

## 📁 STRUCTURE

```
vault/obsidian/
├── 01_Hypotheses/           # Strategy ideas, tagged by asset class + regime
├── 02_Backtests/            # Gate results, linked to strategy files
├── 03_Patterns/             # Verified edges (Donchian, Keltner, ORB, etc.)
├── 04_Regimes/              # Market condition definitions + detection rules
├── 05_Firms/                # Firm analysis, rule changes, payout history
├── 06_Books/                # Carver, Davy, Zuckerman, Simons — structured notes
├── 07_Sessions/             # Research session logs (auto-captured from Claude)
└── 08_Kill_Conditions/      # Per-strategy death criteria
```

---

## 📝 NOTE TEMPLATES

### Hypothesis Note (`01_Hypotheses/`)
```markdown
---
tags: [hypothesis, futures, indices, trend, 15m]
status: proposed  # proposed, coding, backtesting, validated, deployed, killed
created: 2025-01-15
author: claude
---

# Donchian Breakout NQ 15m

## Entry
Price breaks 20-period Donchian high (long) / low (short)

## Exit
- Target: 2R (2× risk)
- Trail: 10-period Donchian opposite direction

## Stop
1.5× ATR(14) from entry

## Sizing
0.5% risk per trade, max 2 concurrent positions

## Regime Filter
ADX(14) > 25 (trend regime only)

## Instruments
NQ, ES, YM, RTY (all index futures)

## Timeframes
15m (primary), 30m, 1h, 4h (consistency check)

## Kill Conditions
- Drawdown > 16% (2× backtest max DD of 8%)
- Win rate drops > 15% below backtest in trend regime (backtest WR: 55% → kill at 40%)
- Profit factor < 1.0 for 60 consecutive trades
- Regime change: ADX drops below 20 for 10 consecutive days

## Backtest Links
- [[02_Backtests/Donchian_Breakout_NQ_15m_20250115]]
- [[02_Backtests/Donchian_Breakout_ES_15m_20250115]]

## Related Patterns
- [[03_Patterns/Donchian_Breakout]]
- [[03_Patterns/Opening_Range_Breakout]]
```

### Backtest Note (`02_Backtests/`)
```markdown
---
tags: [backtest, nq, 15m, donchian]
strategy: Donchian_Breakout_NQ_15m
date: 2025-01-15
status: passed  # passed, failed, partial
---

# Donchian Breakout NQ 15m — Backtest 2025-01-15

## Configuration
- Symbol: NQ
- Timeframe: 15m
- Date Range: 2018-01-01 to 2024-12-31
- Data: CME tick via NT8
- Commission: $2.50/rt, Slippage: 1 tick

## Gate Results

| Gate | Test | Result | Details |
|------|------|--------|---------|
| 1 | In-Sample (2018+) | ✅ PASS | Net P&L: +$127,450 |
| 2 | Out-of-Sample (25%) | ✅ PASS | Net P&L: +$31,200 |
| 3 | Param Robustness (±25%) | ✅ PASS | All 27 variations profitable |
| 4 | Multi-Timeframe | ✅ PASS | 15m/30m/1h/4h all positive |
| 5 | Multi-Instrument | ✅ PASS | 22/24 index futures profitable |
| 6 | Statistical Significance | ✅ PASS | p = 0.003, t-stat = 3.12 |
| 7 | Monte Carlo (10k) | ✅ PASS | 95%ile DD: 4.2% < 5% daily limit |
| 8 | Portfolio Fit | ✅ PASS | Max DD corr: 0.34 vs portfolio |
| 9 | Prop Firm Sim | ✅ PASS | Edge ratio: 2.1× (FTMO 100K) |
| 10 | Paper → Live | ⏳ PENDING | Paper trading starts 2025-01-16 |

## Key Metrics
- Total Trades: 2,847
- Win Rate: 54.3%
- Profit Factor: 1.78
- Sharpe: 2.14
- Max DD: 7.8%
- Avg Trade: +$44.70
- Avg Win: +$287
- Avg Loss: -$192

## Monte Carlo
- Profit Probability: 99.2%
- Median Max DD: 5.1%
- 95%ile Max DD: 4.2%
- Ruin Prob (10%): 0.1%
- Blowup Prob (20%): 0.0%

## Prop Firm Simulation (FTMO 100K 2-Step)
- Phase 1 Pass Rate: 67%
- Phase 2 Pass Rate: 72%
- Funded Rate: 48%
- EV/Ticket: $1,840
- Coin-flip EV/Ticket: $870
- Edge Ratio: 2.11×

## Files
- TradeList: `data/backtests/Donchian_Breakout_NQ_15m/20250115_143022.json`
- Equity Curve: `data/backtests/Donchian_Breakout_NQ_15m/20250115_143022_equity.png`
```

### Pattern Note (`03_Patterns/`)
```markdown
---
tags: [pattern, verified, breakout, trend]
verified: true
win_rate_range: [50%, 58%]
best_regime: trend
---

# Donchian Breakout

## Description
Price breaks N-period high/low channel. Classic trend-following breakout.

## Variants
- **Standard**: 20-period channel, 10-period trail
- **Turtle**: 55-period entry, 20-period exit (original Turtle rules)
- **Short-term**: 10-period channel, 5-period trail (scalping)

## Optimal Parameters (by asset class)
| Asset Class | Entry Period | Exit Period | Stop ATR Mult |
|-------------|--------------|-------------|---------------|
| Indices Futures | 20 | 10 | 1.5 |
| Metals Futures | 20 | 10 | 2.0 |
| FX Majors | 20 | 10 | 1.5 |
| Crypto | 20 | 10 | 2.5 |

## Regime Performance
| Regime | Win Rate | Profit Factor | Notes |
|--------|----------|---------------|-------|
| Strong Trend | 62% | 2.4 | Best performance |
| Weak Trend | 52% | 1.6 | Acceptable |
| Chop/Range | 38% | 0.8 | **AVOID** — use regime filter |
| High Vol | 45% | 1.1 | Wider stops needed |

## Related Strategies
- [[01_Hypotheses/Donchian_Breakout_NQ_15m]]
- [[01_Hypotheses/Donchian_Breakout_GC_1h]]
- [[03_Patterns/Keltner_Channel_Breakout]]
- [[03_Patterns/Opening_Range_Breakout]]

## References
- [[06_Books/Carver_Advanced_Futures_Trading_Strategies]] Ch. 4
- [[06_Books/Davy_Trading_Systems]] Donchian section
```

### Regime Note (`04_Regimes/`)
```markdown
---
tags: [regime, detection, trend, chop]
---

# Trend Regime Detection

## Definition
Market with persistent directional movement, low noise.

## Detection Rules (All must be true)
1. ADX(14) > 25
2. |DI+ - DI-| > 15
3. Price > SMA(50) for uptrend / < SMA(50) for downtrend
4. ATR(14) < 2× median ATR(100) (not extremely volatile)

## MQL5 Implementation
```cpp
bool IsTrendRegime() {
    double adx = iADX(_Symbol, _Period, 14, 0);
    double di_plus = iADX(_Symbol, _Period, 14, 1, 0);
    double di_minus = iADX(_Symbol, _Period, 14, 2, 0);
    double sma50 = iMA(_Symbol, _Period, 50, 0, MODE_SMA, PRICE_CLOSE, 0);
    double atr = iATR(_Symbol, _Period, 14, 0);
    double atr_median = Median(atr_array, 100);
    
    return (adx > 25 && 
            MathAbs(di_plus - di_minus) > 15 &&
            ((Close[0] > sma50) || (Close[0] < sma50)) &&
            atr < 2 * atr_median);
}
```

## Transition Signals
- **Trend → Chop**: ADX crosses below 20
- **Trend → Volatile**: ATR > 2.5× median
- **Chop → Trend**: ADX crosses above 25 + DI separation

## Strategy Mapping
| Regime | Favorable Strategies | Unfavorable |
|--------|---------------------|-------------|
| Trend | Donchian, Turtle, Supertrend, EMA Crossover | Mean Reversion, RSI(2), Bollinger Bands |
| Chop | Mean Reversion, RSI(2), Bollinger Bands, VWAP | Breakout, Trend Follow |
| Volatile | Wide-stop Breakout, Volatility Breakout | Tight-stop Mean Reversion |
```

### Firm Note (`05_Firms/`)
```markdown
---
tags: [firm, ftmo, cfd, 2-step]
last_updated: 2025-01-15
---

# FTMO

## Current Programs (as of 2025-01-15)
| Program | Fee | Phase 1 Target | Max DD | Daily DD | Min Days | Split | Scaling |
|---------|-----|----------------|--------|----------|----------|-------|---------|
| 10K 2-Step | €155 | 8% | 10% | 5% | 4 | 80% | Yes |
| 25K 2-Step | €250 | 8% | 10% | 5% | 4 | 80% | Yes |
| 50K 2-Step | €345 | 8% | 10% | 5% | 4 | 80% | Yes |
| 100K 2-Step | €540 | 8% | 10% | 5% | 4 | 80% | Yes |
| 200K 2-Step | €1,080 | 8% | 10% | 5% | 4 | 80% | Yes |

## Restrictions
- ✅ Allow Bots/EAs
- ❌ News Filter (no trading 2min before/after high impact)
- ✅ Weekend Hold Allowed
- Max Positions: 200

## Payout History
- Biweekly payouts
- 80% split (90% after 4 months)
- Scaling: +25% account size at 10% profit milestones
- Max allocation: $600K (2× $200K + $200K)

## Rule Changes Log
| Date | Change | Impact |
|------|--------|--------|
| 2024-06 | Added consistency rule (max daily 30% of total profit) | Medium |
| 2024-03 | Increased fee by €40 (100K) | Low |
| 2023-12 | Removed weekend hold restriction | High (positive) |

## Coin-Flip Baseline (100K)
- Pass Prob: 55.6%
- EV/Ticket: $3,700
- ROI: 685%

## Strategies Deployed
- [[01_Hypotheses/Donchian_Breakout_NQ_15m]]
- [[01_Hypotheses/TrendFollow_ES_1h]]
```

---

## 🤖 AGENT ACCESS

Research agent reads vault for:
1. **Hypothesis generation** — Scan `01_Hypotheses/` for proposed ideas
2. **Pattern mining** — Read `03_Patterns/` for verified edges
3. **Regime awareness** — Check `04_Regimes/` for current regime detection
4. **Firm selection** — Query `05_Firms/` for best EV firms
5. **Kill conditions** — Load `08_Kill_Conditions/` per strategy

Research agent writes to vault:
1. **New hypotheses** → `01_Hypotheses/`
2. **Backtest results** → `02_Backtests/`
3. **Session logs** → `07_Sessions/` (auto-captured)
4. **Kill conditions** → `08_Kill_Conditions/`

---

## 🔗 INTEGRATION

- **Research Pipeline** (`loops/research/`) — Primary consumer/producer
- **Quant Dash** — Reads backtest results for correlation/Monte Carlo
- **Rules Watcher** (`loops/rules_watcher/`) — Updates `05_Firms/` on rule changes
- **Audit Agent** (`loops/audit/`) — Logs regime divergence to `07_Sessions/`

---

## 📝 STATUS

**DIRECTORY EXISTS** — Needs initial notes populated.

Priority: Create seed notes for `03_Patterns/` (verified edges) and `04_Regimes/` (detection rules) to bootstrap research pipeline.