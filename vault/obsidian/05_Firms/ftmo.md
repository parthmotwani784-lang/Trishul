---
tags: [firm, ftmo, cfd, 2-step, futures]
last_updated: 2025-01-15
status: active
---

# FTMO

*Primary firm for Trishul — best all-around for systematic trading*

---

## Current Programs (as of 2025-01-15)

| Program | Fee | Phase 1 Target | Max DD | Daily DD | Min Days | Split | Scaling |
|---------|-----|----------------|--------|----------|----------|-------|---------|
| 10K 2-Step | €155 | 8% | 10% | 5% | 4 | 80% | Yes |
| 25K 2-Step | €250 | 8% | 10% | 5% | 4 | 80% | Yes |
| 50K 2-Step | €345 | 8% | 10% | 5% | 4 | 80% | Yes |
| 100K 2-Step | €540 | 8% | 10% | 5% | 4 | 80% | Yes |
| 200K 2-Step | €1,080 | 8% | 10% | 5% | 4 | 80% | Yes |

### 1-Step Programs (New)
| Program | Fee | Target | Max DD | Daily DD | Min Days | Split |
|---------|-----|--------|--------|----------|----------|-------|
| 10K 1-Step | €280 | 10% | 10% | 5% | 4 | 80% |
| 25K 1-Step | €450 | 10% | 10% | 5% | 4 | 80% |
| 50K 1-Step | €650 | 10% | 10% | 5% | 4 | 80% |
| 100K 1-Step | €990 | 10% | 10% | 5% | 4 | 80% |

---

## Restrictions
- ✅ Allow Bots/EAs
- ❌ News Filter (no trading 2min before/after high impact news)
- ✅ Weekend Hold Allowed
- Max Positions: 200
- Max Lot Size: 200 lots (standard)
- Leverage: 1:30 (FX), 1:20 (indices), 1:10 (commodities), 1:5 (crypto)

---

## Funded Account Rules
- **Profit Split**: 80% (90% after 4 months of consistent profits)
- **Scaling Plan**: +25% account size at each 10% profit milestone
- **Max Allocation**: $600K (multiple accounts combined)
- **Payout Frequency**: Biweekly (14 days)
- **Consistency Rule**: Max daily profit ≤ 30% of total profit
- **Inactivity**: 30 days no trade → account archived
- **Drawdown**: 10% max, 5% daily (same as challenge)

---

## Coin-Flip Baseline Analysis (100K 2-Step)

### Phase 1
- Target: 8% ($8,000)
- Max DD: 10% ($10,000)
- Daily DD: 5% ($5,000)
- Pass Probability: DD / (Target + DD) = 10 / 18 = **55.6%**

### Phase 2
- Target: 5% ($5,000)
- Max DD: 10% ($10,000)
- Daily DD: 5% ($5,000)
- Pass Probability: 10 / 15 = **66.7%**

### Combined
- Overall Pass Rate: 55.6% × 66.7% = **37.0%**
- Cost: €540
- Funded Capital: $100,000
- Profit Split: 80%
- EV per Ticket (coin-flip): 0.37 × 0.80 × $10,000 / $540 = **5.48× fee**

---

## Strategy Fit Assessment

| Strategy Type | Compatibility | Notes |
|---------------|---------------|-------|
| Trend Follow (15m-4h) | ★★★★★ | Core FTMO edge — trend regimes persist |
| Breakout (Donchian, Keltner) | ★★★★★ | High win rate in trend, fits 5% daily DD |
| Mean Reversion (RSI, VWAP) | ★★★☆☆ | Risk of consecutive losses in trend |
| High Frequency/Scalping | ★★☆☆☆ | Spread costs eat alpha, news filter risk |
| Swing (D1/W1) | ★★★★☆ | Low trade frequency, hard to hit min days |

**Best Instruments for FTMO**: NQ, ES, GC, XAUUSD, EURUSD, US30

---

## Rule Changes Log

| Date | Change | Impact on Trishul |
|------|--------|-------------------|
| 2024-06 | Added consistency rule (max daily 30% of total profit) | MEDIUM — limits position size after big wins |
| 2024-03 | Increased fee by €40 (100K 2-Step) | LOW — still best EV |
| 2023-12 | Removed weekend hold restriction | HIGH (positive) — can hold swing positions |
| 2023-08 | Added 1-Step programs | MEDIUM — alternative path, higher target |
| 2022-11 | Increased max allocation to $600K | HIGH (positive) — more scaling room |

---

## Payout History (Trishul Tracker)

| Date | Account | Program | Payout | Cumulative |
|------|---------|---------|--------|------------|
| — | — | — | — | $0 |

*First payout pending strategy deployment*

---

## Deployment Status

- **Strategies Approved**: 
  - [[01_Hypotheses/donchian_breakout_nq_15m]] (Gate 1-9 PASS, Gate 10 PENDING)
- **Accounts Active**: 0 (paper trading)
- **Accounts Funded**: 0
- **Total Capital**: $0

---

## Risk Assessment

**Strengths**:
- Most established firm (since 2015)
- Reliable payouts (thousands of verified payouts)
- EA-friendly, no hidden restrictions
- Scaling plan allows compounding
- 80-90% profit split is industry best

**Risks**:
- Consistency rule limits aggressive scaling
- News filter requires calendar awareness
- 5% daily DD is tight for volatile strategies
- 4 minimum trading days per phase

**Mitigation**:
- Regime-aware sizing (reduce in volatile regimes)
- News calendar integration in Meta EA
- Daily DD kill switch at 4% (buffer)
- Ensure strategies generate enough trades for min days

---

## Related Notes
- [[03_Patterns/verified_edges]] (Strategy performance on FTMO)
- [[04_Regimes/regime_detection]] (Regime-aware deployment)
- [[01_Hypotheses/donchian_breakout_nq_15m]] (Primary FTMO strategy)