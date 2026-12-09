---
tags: [firm, fundednext, cfd, 1-step, 2-step]
last_updated: 2025-01-15
status: active
---

# FundedNext

*Strong alternative to FTMO — good for CFD strategies*

---

## Current Programs (as of 2025-01-15)

### 2-Step Programs
| Program | Fee | Phase 1 Target | Max DD | Daily DD | Min Days | Split | Scaling |
|---------|-----|----------------|--------|----------|----------|-------|---------|
| 6K 2-Step | $49 | 6% | 10% | 5% | 3 | 80% | Yes |
| 15K 2-Step | $99 | 6% | 10% | 5% | 3 | 80% | Yes |
| 50K 2-Step | $249 | 6% | 10% | 5% | 3 | 80% | Yes |
| 100K 2-Step | $449 | 6% | 10% | 5% | 3 | 80% | Yes |
| 200K 2-Step | $799 | 6% | 10% | 5% | 3 | 80% | Yes |

### 1-Step Programs
| Program | Fee | Target | Max DD | Daily DD | Min Days | Split |
|---------|-----|--------|--------|----------|----------|-------|
| 5K 1-Step | $55 | 10% | 10% | 5% | 3 | 80% |
| 10K 1-Step | $89 | 10% | 10% | 5% | 3 | 80% |
| 25K 1-Step | $179 | 10% | 10% | 5% | 3 | 80% |
| 50K 1-Step | $299 | 10% | 10% | 5% | 3 | 80% |
| 100K 1-Step | $499 | 10% | 10% | 5% | 3 | 80% |

### Stellar 1-Step (No Daily DD)
| Program | Fee | Target | Max DD | Daily DD | Min Days | Split |
|---------|-----|--------|--------|----------|----------|-------|
| 5K Stellar | $65 | 10% | 10% | NONE | 3 | 80% |
| 10K Stellar | $109 | 10% | 10% | NONE | 3 | 80% |
| 25K Stellar | $219 | 10% | 10% | NONE | 3 | 80% |
| 50K Stellar | $369 | 10% | 10% | NONE | 3 | 80% |
| 100K Stellar | $639 | 10% | 10% | NONE | 3 | 80% |

---

## Restrictions
- ✅ Allow Bots/EAs
- ❌ News Filter (15min before/after high impact)
- ✅ Weekend Hold Allowed
- Max Positions: 200
- Leverage: 1:30 FX, 1:20 Indices, 1:10 Commodities, 1:5 Crypto

---

## Funded Account Rules
- **Profit Split**: 80% (up to 90% with consistency)
- **Scaling**: +25% at 10% profit milestones
- **Max Allocation**: $300K
- **Payout Frequency**: Biweekly
- **Consistency Rule**: Max daily profit ≤ 40% of total profit

---

## Coin-Flip Baseline Analysis (100K 2-Step)

### Phase 1
- Target: 6% ($6,000)
- Max DD: 10% ($10,000)
- Pass Probability: 10 / 16 = **62.5%**

### Phase 2
- Target: 6% ($6,000)
- Max DD: 10% ($10,000)
- Pass Probability: 10 / 16 = **62.5%**

### Combined
- Overall Pass Rate: 62.5% × 62.5% = **39.1%**
- Cost: $449
- Funded Capital: $100,000
- Profit Split: 80%
- EV per Ticket (coin-flip): 0.391 × 0.80 × $10,000 / $449 = **6.95× fee**

---

## Strategy Fit Assessment

| Strategy Type | Compatibility | Notes |
|---------------|---------------|-------|
| Trend Follow (15m-4h) | ★★★★☆ | Good — lower target than FTMO |
| Breakout (Donchian, Keltner) | ★★★★★ | Excellent — 6% target easier |
| Mean Reversion (RSI, VWAP) | ★★★☆☆ | Risk of consecutive losses |
| High Frequency/Scalping | ★★☆☆☆ | Spread costs, news filter |
| Stellar (no daily DD) | ★★★★★ | Best for swing/position trading |

**Best Instruments**: XAUUSD, US30, US100, EURUSD, GBPUSD, BTCUSD

---

## Rule Changes Log

| Date | Change | Impact |
|------|--------|--------|
| 2024-09 | Added Stellar (no daily DD) | HIGH (positive) |
| 2024-05 | Increased consistency rule to 40% | MEDIUM |
| 2024-02 | Reduced min days from 4 to 3 | LOW (positive) |

---

## Payout History (Trishul Tracker)

| Date | Account | Program | Payout | Cumulative |
|------|---------|---------|--------|------------|
| — | — | — | — | $0 |

---

## Deployment Status

- **Strategies Approved**: 0
- **Accounts Active**: 0 (paper trading)
- **Accounts Funded**: 0
- **Total Capital**: $0

---

## Risk Assessment

**Strengths**:
- Stellar program removes daily DD constraint
- Lower target (6%) vs FTMO (8%)
- 3 minimum days (vs 4 at FTMO)
- Good EV at 6.95× coin-flip

**Risks**:
- Newer firm (since 2022) — less track record
- Max allocation $300K (vs FTMO $600K)
- News filter still applies
- Consistency rule 40% (stricter than FTMO 30%)

**Mitigation**:
- Use Stellar for swing strategies
- Diversify across firms
- Monitor payout reliability

---

## Related Notes
- [[03_Patterns/verified_edges]]
- [[04_Regimes/regime_detection]]
- [[05_Firms/ftmo]] (comparison)