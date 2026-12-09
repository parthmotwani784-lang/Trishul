---
tags: [book, carver, futures, systematic, portfolio]
title: "Advanced Futures Trading Strategies"
author: "Robert Carver"
year: 2015
---

# Advanced Futures Trading Strategies — Robert Carver

*Key reference for Trishul portfolio construction and regime-aware trading*

---

## Chapter 1: The Case for Systematic Trading

> "The goal of a trading system is not to predict the future, but to have a plan for every possible future."

**Core Principles**:
1. **Diversification is the only free lunch** — across instruments, timeframes, strategies
2. **Costs matter more than alpha** — optimize for net after costs
3. **Position sizing > entry signals** — risk management is the strategy
4. **Robustness > optimization** — round numbers, wide parameter ranges

---

## Chapter 4: Breakout Strategies

### Donchian Channel (Turtle) System
- **Entry**: 55-day high/low break (long/short)
- **Exit**: 20-day opposite break
- **Stop**: 2× ATR from entry (original: N = ATR)
- **Position Sizing**: Volatility targeting (1% risk per trade)
- **Pyramiding**: Add 0.5N units every 0.5N favorable move, max 4 units

**Carver's Modifications for Modern Markets**:
- Shorter lookbacks work better now (20/10 vs 55/20)
- Use ATR-based stops instead of channel exits
- Filter by trend regime (ADX > 25)

### Keltner Channel Breakout
- **Bands**: EMA(20) ± 2×ATR(10)
- **Entry**: Close outside band
- **Exit**: Touch opposite band or 2R target
- **Advantage**: Adapts to volatility better than Donchian

---

## Chapter 7: Regime Detection

### Market States Framework
Carver identifies 4 primary regimes:
1. **Trending** — Low noise, directional
2. **Mean-Reverting** — Range-bound, oscillating  
3. **Volatile/Expansion** — Breakout-prone
4. **Crisis** — Correlation → 1, liquidity crisis

### Detection Methodology
- **Primary**: ADX(14) + DI separation
- **Secondary**: Bollinger Band width percentile
- **Tertiary**: Correlation regime (rolling 60-day corr matrix)

### Regime-Aware Position Sizing
```python
# Carver's approach
def regime_position_multiplier(regime):
    multipliers = {
        'trending': 1.0,      # Full size for trend strategies
        'mean_reverting': 0.5, # Half size for trend, full for MR
        'volatile': 0.7,      # Reduced size, wider stops
        'crisis': 0.0         # Flat
    }
    return multipliers.get(regime, 0.5)
```

---

## Chapter 10: Portfolio Construction

### Correlation-Based Diversification
- **Target**: < 0.5 drawdown correlation between strategies
- **Method**: Hierarchical clustering on return correlation
- **Allocation**: Risk parity within clusters

### Instrument Diversification
- **Futures**: 20+ instruments across 6 sectors
  - Indices: ES, NQ, YM, RTY
  - Bonds: ZB, ZN, ZF, ZT
  - Metals: GC, SI, HG, PL
  - Energy: CL, HO, RB, NG
  - FX: 6E, 6J, 6A, 6B, 6C
  - Ags: ZC, ZS, ZW, ZM

### Strategy Diversification
- **Target**: 20+ strategies in portfolio (Phase 2)
- **Types**: Breakout, Trend Follow, Mean Reversion, Carry, Volatility
- **Timeframes**: 5m, 15m, 30m, 1h, 4h, D1

---

## Chapter 11: Costs and Execution

### Realistic Cost Assumptions
| Instrument | Commission (rt) | Slippage (ticks) | Spread (ticks) |
|------------|-----------------|------------------|----------------|
| ES/NQ      | $2.50           | 1                | 0.25           |
| GC/SI      | $2.50           | 1                | 0.5            |
| CL         | $2.50           | 2                | 1              |
| FX Majors  | $7/100k         | 0.5              | 0.5-1          |

### Cost Impact on Strategy Selection
- High-frequency MR: **Costs kill alpha** — need > 1.5 PF gross
- Daily trend: **Costs negligible** — 1.2 PF gross acceptable
- Always backtest with FULL costs (comm + slippage + spread)

---

## Chapter 15: Risk Management

### Position Sizing Formula
```
Position Size = Account Risk % × Account Equity / (Stop Distance × Tick Value × Contracts)
```

### Daily/Weekly/Monthly Caps
- **Daily**: 2% of equity (hard stop)
- **Weekly**: 4% of equity (reduce size 50%)
- **Monthly**: 8% of equity (stop trading)

### Drawdown Control
- **Max DD**: 15% (prop firm compatible)
- **DD Recovery**: Reduce size by DD% / MaxDD
- **Kill Switch**: 20% DD → full flatten + review

---

## Trishul Integration Notes

### Directly Applied
- ✅ 20+ instrument universe (indices, bonds, metals, energy, FX, ags)
- ✅ Drawdown correlation < 0.5 threshold
- ✅ Regime detection (ADX + DI + BB width)
- ✅ Cost-aware backtesting (commission + slippage + spread)
- ✅ Volatility-targeted position sizing
- ✅ Round number parameters (no optimization)

### Adapted for Prop Firms
- Carver targets 15-20% annual vol → Prop firms need 8-10% target DD
- Scale position sizing by firm daily DD limit (typically 5%)
- Consistency rule (max daily 30% of profit) → limits position size after big wins

### Not Applied (Yet)
- ⏳ Carry strategies (need term structure data)
- ⏳ Volatility strategies (need options data)
- ⏳ Multi-leg spreads (need more capital)

---

## Key Quotes

> "A strategy that works on one instrument but fails on 19 others is not a strategy — it's a coincidence."

> "The best parameter is the one that works across the widest range of values."

> "If you can't explain your edge in one sentence, you don't have an edge."

> "Backtest without costs is fiction. Backtest without out-of-sample is delusion."

---

## Related Vault Notes
- [[03_Patterns/Donchian_Breakout]]
- [[03_Patterns/Keltner_Channel_Breakout]]
- [[04_Regimes/regime_detection]]
- [[01_Hypotheses/donchian_breakout_nq_15m]]