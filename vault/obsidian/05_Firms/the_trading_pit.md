---
tags: [firm, thetradingpit, cfd, futures, 2-step]
last_updated: 2025-01-15
status: active
---

# The Trading Pit

*Futures + CFD firm — unique for offering both*

---

## Current Programs (as of 2025-01-15)

### Futures Programs (CME)
| Program | Fee | Phase 1 Target | Max DD | Daily DD | Min Days | Split | Scaling |
|---------|-----|----------------|--------|----------|----------|-------|---------|
| 25K Futures | $107 | 6% | 6% | 3% | 3 | 80% | Yes |
| 50K Futures | $197 | 6% | 6% | 3% | 3 | 80% | Yes |
| 100K Futures | $347 | 6% | 6% | 3% | 3 | 80% | Yes |
| 150K Futures | $497 | 6% | 6% | 3% | 3 | 80% | Yes |

### CFD Programs
| Program | Fee | Phase 1 Target | Max DD | Daily DD | Min Days | Split | Scaling |
|---------|-----|----------------|--------|----------|----------|-------|---------|
| 10K CFD | $89 | 8% | 10% | 5% | 3 | 80% | Yes |
| 25K CFD | $179 | 8% | 10% | 5% | 3 | 80% | Yes |
| 50K CFD | $299 | 8% | 10% | 5% | 3 | 80% | Yes |
| 100K CFD | $499 | 8% | 10% | 5% | 3 | 80% | Yes |
| 200K CFD | $899 | 8% | 10% | 5% | 3 | 80% | Yes |

---

## Restrictions
- ✅ Allow Bots/EAs
- ❌ News Filter (5min before/after high impact)
- ✅ Weekend Hold Allowed (futures: depends on CME)
- Max Positions: 200
- Futures: CME data feed (Rithmic/Tradovate)
- CFD: Standard MT5 spreads

---

## Funded Account Rules
- **Profit Split**: 80% (up to 90%)
- **Scaling**: +25% at 10% profit milestones
- **Max Allocation**: $1M (combined futures + CFD)
- **Payout Frequency**: Biweekly
- **Consistency Rule**: Max daily profit ≤ 30% of total profit

---

## Coin-Flip Baseline Analysis

### Futures 100K (6% target, 6% DD, 3% daily DD)
- Phase 1 Pass: 6 / 12 = **50%**
- Phase 2 Pass: 6 / 12 = **50%**
- Overall: **25%**
- EV/Ticket: 0.25 × 0.80 × $6,000 / $347 = **3.46× fee**

### CFD 100K (8% target, 10% DD, 5% daily DD)
- Phase 1 Pass: 10 / 18 = **55.6%**
- Phase 2 Pass: 10 / 18 = **55.6%**
- Overall: **30.9%**
- EV/Ticket: 0.309 × 0.80 × $10,000 / $499 = **4.95× fee**

---

## Strategy Fit Assessment

| Strategy Type | Futures | CFD | Notes |
|---------------|---------|-----|-------|
| Trend Follow (15m-4h) | ★★★★☆ | ★★★★☆ | Tight daily DD (3% futures) |
| Breakout (Donchian, Keltner) | ★★★☆☆ | ★★★★☆ | 3% daily DD is very tight |
| Mean Reversion | ★★★☆☆ | ★★★☆☆ | Risk in tight DD |
| Swing (D1/W1) | ★★★★★ | ★★★★☆ | Futures overnight hold OK |

**Best Instruments Futures**: NQ, ES, GC, CL, ZB, 6E
**Best Instruments CFD**: XAUUSD, US30, US100, EURUSD, BTCUSD

---

## Rule Changes Log

| Date | Change | Impact |
|------|--------|--------|
| 2024-10 | Added futures programs | HIGH (new asset class) |
| 2024-07 | Reduced daily DD to 3% futures | NEGATIVE (was 4%) |
| 2024-04 | Increased max allocation to $1M | HIGH (positive) |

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
- Only firm with both futures AND CFD
- $1M max allocation is industry-leading
- Futures on CME (real exchange data)
- 3 min days (lower barrier)

**Risks**:
- 3% daily DD on futures is EXTREMELY tight
- News filter 5min window
- Newer firm (2022)
- Futures requires Rithmic/Tradovate connection

**Mitigation**:
- Use CFD programs for tighter DD strategies
- Only deploy lowest-DD strategies to futures
- News calendar integration mandatory

---

## Related Notes
- [[05_Firms/ftmo]]
- [[05_Firms/fundednext]]
- [[01_Hypotheses/donchian_breakout_nq_15m]] (NQ futures candidate)