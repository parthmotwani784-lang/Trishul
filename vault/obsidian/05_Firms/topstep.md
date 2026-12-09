---
tags: [firm, topstep, futures, 1-step, combine]
last_updated: 2025-01-15
status: active
---

# TopStep (formerly TopstepTrader)

*Premier futures prop firm — Combine program, CME exchange data*

---

## Current Programs (as of 2025-01-15)

### Trading Combine (1-Step Evaluation)
| Program | Fee | Target | Max DD | Daily DD | Min Days | Split | Scaling |
|---------|-----|--------|--------|----------|----------|-------|---------|
| 50K Combine | $165 | 6% | 4% | 2% | 5 | 90% | Yes |
| 100K Combine | $325 | 6% | 4% | 2% | 5 | 90% | Yes |
| 150K Combine | $450 | 6% | 4% | 2% | 5 | 90% | Yes |

### Express Funded (Instant Funding)
| Program | Fee | Target | Max DD | Daily DD | Min Days | Split |
|---------|-----|--------|--------|----------|----------|-------|
| 50K Express | $375 | 8% | 4% | 2% | 5 | 80% |
| 100K Express | $725 | 8% | 4% | 2% | 5 | 80% |
| 150K Express | $995 | 8% | 4% | 2% | 5 | 80% |

---

## Restrictions
- ✅ Allow Bots/EAs (with approval)
- ❌ News Filter (no trading 5min before/after high impact)
- ❌ Weekend Hold (futures — CME closed)
- Max Positions: 20 (tight!)
- Platform: Rithmic / Tradovate / CQG
- Data: CME exchange feed (not broker)

---

## Funded Account Rules
- **Profit Split**: 90% (Combine), 80% (Express) — BEST IN INDUSTRY
- **Scaling**: Automatic at $5K profit increments
- **Max Allocation**: $2.5M (multiple accounts)
- **Payout Frequency**: Monthly (first 3 months), then biweekly
- **Consistency Rule**: Max daily profit ≤ 30% of total profit
- **Trailing Drawdown**: Max DD trails highest equity (unique!)

---

## Coin-Flip Baseline Analysis (100K Combine)

- Target: 6% ($6,000)
- Max DD: 4% ($4,000) — TRAILING
- Daily DD: 2% ($2,000)
- Pass Probability: 4 / 10 = **40%**
- Cost: $325
- Funded Capital: $100,000
- Profit Split: 90%
- EV per Ticket: 0.40 × 0.90 × $4,000 / $325 = **4.43× fee**

⚠️ **Trailing DD makes coin-flip formula inaccurate** — actual pass rate much lower.

---

## Strategy Fit Assessment

| Strategy Type | Compatibility | Notes |
|---------------|---------------|-------|
| Trend Follow (15m-4h) | ★★★☆☆ | 2% daily DD extremely tight |
| Breakout (Donchian, Keltner) | ★★☆☆☆ | High risk of daily DD breach |
| Mean Reversion (RSI, VWAP) | ★★★★☆ | Better for tight DD — quick exits |
| Scalping (M1-M5) | ★★★★★ | Low DD per trade, high frequency |
| Swing (D1/W1) | ❌ | No weekend hold, trailing DD kills |

**Best Instruments**: NQ, ES (most liquid, tightest spreads)
**Micro Futures**: MNQ, MES (smaller size, same DD %)

---

## Rule Changes Log

| Date | Change | Impact |
|------|--------|--------|
| 2024-11 | Increased split to 90% (Combine) | HIGH (positive) |
| 2024-08 | Reduced max positions to 20 | NEGATIVE (was 50) |
| 2024-05 | Added Express Funded | MEDIUM |
| 2023-12 | Trailing DD introduced | HIGH (negative for scaling) |

---

## Payout History (Trishul Tracker)

| Date | Account | Program | Payout | Cumulative |
|------|---------|---------|--------|------------|
| — | — | — | — | $0 |

---

## Deployment Status

- **Strategies Approved**: 0
- **Accounts Active**: 0
- **Accounts Funded**: 0
- **Total Capital**: $0

---

## Risk Assessment

**Strengths**:
- 90% profit split is industry best
- CME exchange data (no broker spread markup)
- $2.5M max allocation
- Established since 2012 — most trusted futures firm

**Risks**:
- **2% daily DD is brutal** — kills most strategies
- Trailing DD means you can't scale position size after profits
- Max 20 positions limits diversification
- No weekend hold (CME closed)
- EA approval process required

**Mitigation**:
- Only deploy ultra-low-DD strategies (scalping, high-win-rate mean reversion)
- Use Micro futures (MNQ, MES) for granular sizing
- Daily DD kill switch at 1.5% (buffer)
- Apply for EA approval before deploy

---

## Related Notes
- [[05_Firms/apextraderfunding]] (competitor, better DD)
- [[03_Patterns/verified_edges#Mean Reversion]]
- [[03_Patterns/verified_edges#Scalping]]