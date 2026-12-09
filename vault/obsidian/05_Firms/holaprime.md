---
tags: [firm, holaprime, cfd, 1-step, 2-step]
last_updated: 2025-01-15
status: active
---

# Hola Prime

*CFD firm — MT5 only, standard rules*

---

## Current Programs (as of 2025-01-15)

### 2-Step Programs
| Program | Fee | Phase 1 Target | Max DD | Daily DD | Min Days | Split | Scaling |
|---------|-----|----------------|--------|----------|----------|-------|---------|
| 10K 2-Step | $99 | 8% | 10% | 5% | 4 | 80% | Yes |
| 25K 2-Step | $199 | 8% | 10% | 5% | 4 | 80% | Yes |
| 50K 2-Step | $299 | 8% | 10% | 5% | 4 | 80% | Yes |
| 100K 2-Step | $499 | 8% | 10% | 5% | 4 | 80% | Yes |
| 200K 2-Step | $899 | 8% | 10% | 5% | 4 | 80% | Yes |

### 1-Step Programs
| Program | Fee | Target | Max DD | Daily DD | Min Days | Split |
|---------|-----|--------|--------|----------|----------|-------|
| 10K 1-Step | $149 | 10% | 10% | 3% | 4 | 80% |
| 25K 1-Step | $299 | 10% | 10% | 3% | 4 | 80% |
| 50K 1-Step | $499 | 10% | 10% | 3% | 4 | 80% |
| 100K 1-Step | $899 | 10% | 10% | 3% | 4 | 80% |
| 200K 1-Step | $1,599 | 10% | 10% | 3% | 4 | 80% |

### Instant Funding
| Program | Fee | Target | Max DD | Daily DD | Min Days | Split |
|---------|-----|--------|--------|----------|----------|-------|
| 10K Instant | $199 | 10% | 10% | 5% | 1 | 80% |
| 25K Instant | $399 | 10% | 10% | 5% | 1 | 80% |
| 50K Instant | $699 | 10% | 10% | 5% | 1 | 80% |

---

## Restrictions
- ✅ Allow Bots/EAs
- ❌ News Filter (2min before/after high impact)
- ✅ Weekend Hold Allowed
- Max Positions: 200
- Platform: MT5 only
- Leverage: 1:30 FX, 1:20 Indices, 1:10 Commodities, 1:5 Crypto

---

## Funded Account Rules
- **Profit Split**: 80% (up to 90%)
- **Scaling**: +25% at 10% profit milestones
- **Max Allocation**: $500K
- **Payout Frequency**: Biweekly
- **Consistency Rule**: Max daily profit ≤ 30% of total profit

---

## Coin-Flip Baseline Analysis (100K 2-Step)

- Phase 1 Pass: 10 / 18 = **55.6%**
- Phase 2 Pass: 10 / 18 = **55.6%**
- Overall: **30.9%**
- Cost: $499
- EV/Ticket: 0.309 × 0.80 × $10,000 / $499 = **4.93× fee**

---

## Strategy Fit Assessment

| Strategy Type | Compatibility | Notes |
|---------------|---------------|-------|
| Trend Follow (15m-4h) | ★★★★☆ | Standard rules |
| Breakout (Donchian, Keltner) | ★★★★☆ | 5% daily DD OK |
| Mean Reversion (RSI, VWAP) | ★★★☆☆ | Risk in trend |
| High Frequency/Scalping | ★★☆☆☆ | News filter + spread |
| Swing (D1/W1) | ★★★★☆ | Weekend hold OK |

**Best Instruments**: XAUUSD, US30, US100, EURUSD, GBPUSD, BTCUSD

---

## Rule Changes Log

| Date | Change | Impact |
|------|--------|--------|
| 2024-10 | Added instant funding | MEDIUM |
| 2024-07 | Standardized rules | LOW |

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
- Standard rules (easy to model)
- Multiple challenge types
- MT5 native

**Risks**:
- Newer firm (2022)
- MT5 only (no MT4/cTrader)
- News filter
- Less verified payout history

**Mitigation**:
- Start with smaller accounts
- Monitor payouts

---

## Related Notes
- [[05_Firms/ftmo]]
- [[05_Firms/fundednext]]