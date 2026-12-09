---
tags: [firm, fintokei, cfd, 2-step, 1-step]
last_updated: 2025-01-15
status: active
---

# Fintokei

*CFD firm — multiple challenge types, cTrader + MT5 support*

---

## Current Programs (as of 2025-01-15)

### 2-Step Programs
| Program | Fee | Phase 1 Target | Max DD | Daily DD | Min Days | Split | Scaling |
|---------|-----|----------------|--------|----------|----------|-------|---------|
| 10K 2-Step | €149 | 10% | 10% | 5% | 3 | 80% | Yes |
| 25K 2-Step | €249 | 10% | 10% | 5% | 3 | 80% | Yes |
| 50K 2-Step | €399 | 10% | 10% | 5% | 3 | 80% | Yes |
| 100K 2-Step | €649 | 10% | 10% | 5% | 3 | 80% | Yes |
| 200K 2-Step | €1,199 | 10% | 10% | 5% | 3 | 80% | Yes |
| 400K 2-Step | €2,249 | 10% | 10% | 5% | 3 | 80% | Yes |

### 1-Step Programs
| Program | Fee | Target | Max DD | Daily DD | Min Days | Split |
|---------|-----|--------|--------|----------|----------|-------|
| 10K 1-Step | €199 | 10% | 10% | 3% | 3 | 80% |
| 25K 1-Step | €329 | 10% | 10% | 3% | 3 | 80% |
| 50K 1-Step | €529 | 10% | 10% | 3% | 3 | 80% |
| 100K 1-Step | €849 | 10% | 10% | 3% | 3 | 80% |
| 200K 1-Step | €1,599 | 10% | 10% | 3% | 3 | 80% |

### Instant Funding
| Program | Fee | Target | Max DD | Daily DD | Min Days | Split |
|---------|-----|--------|--------|----------|----------|-------|
| 10K Instant | €299 | 10% | 10% | 5% | 1 | 80% |
| 25K Instant | €499 | 10% | 10% | 5% | 1 | 80% |
| 50K Instant | €799 | 10% | 10% | 5% | 1 | 80% |

---

## Restrictions
- ✅ Allow Bots/EAs
- ❌ News Filter (2min before/after high impact)
- ✅ Weekend Hold Allowed
- Max Positions: 200
- Platforms: MT4, MT5, cTrader
- Leverage: 1:30 FX, 1:20 Indices, 1:10 Commodities, 1:5 Crypto

---

## Funded Account Rules
- **Profit Split**: 80% (up to 90% with consistency)
- **Scaling**: +25% at 10% profit milestones
- **Max Allocation**: $1M
- **Payout Frequency**: Biweekly
- **Consistency Rule**: Max daily profit ≤ 30% of total profit

---

## Coin-Flip Baseline Analysis (100K 2-Step)

### Phase 1
- Target: 10% ($10,000)
- Max DD: 10% ($10,000)
- Pass Probability: 10 / 20 = **50%**

### Phase 2
- Target: 10% ($10,000)
- Max DD: 10% ($10,000)
- Pass Probability: 10 / 20 = **50%**

### Combined
- Overall Pass Rate: 50% × 50% = **25%**
- Cost: €649
- Funded Capital: $100,000
- Profit Split: 80%
- EV per Ticket: 0.25 × 0.80 × $10,000 / $649 = **3.08× fee**

---

## Strategy Fit Assessment

| Strategy Type | Compatibility | Notes |
|---------------|---------------|-------|
| Trend Follow (15m-4h) | ★★★★☆ | Standard rules |
| Breakout (Donchian, Keltner) | ★★★★☆ | News filter 2min is tight |
| Mean Reversion (RSI, VWAP) | ★★★☆☆ | Risk in trend |
| High Frequency/Scalping | ★★☆☆☆ | News filter + spread costs |
| Swing (D1/W1) | ★★★★☆ | Weekend hold OK |

**Best Instruments**: XAUUSD, US30, US100, EURUSD, GBPUSD, BTCUSD

---

## Rule Changes Log

| Date | Change | Impact |
|------|--------|--------|
| 2024-11 | Added cTrader support | MEDIUM (positive) |
| 2024-08 | Increased max allocation to $1M | HIGH (positive) |
| 2024-05 | Reduced min days to 3 | LOW (positive) |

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
- Multiple platforms (MT4/MT5/cTrader)
- $1M max allocation
- 3 min days (lower barrier)
- Instant funding option

**Risks**:
- Higher fees than FTMO/FundedNext
- 25% coin-flip pass rate (lower)
- News filter 2min window
- Euro-denominated fees (FX risk)

**Mitigation**:
- Use EUR account to avoid FX on fees
- Focus on 2-step for better DD

---

## Related Notes
- [[05_Firms/ftmo]]
- [[05_Firms/fundednext]]
- [[03_Patterns/verified_edges]]