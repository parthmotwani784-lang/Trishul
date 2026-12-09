---
tags: [firm, apextraderfunding, futures, rithmic, 1-step]
last_updated: 2025-01-15
status: active
---

# Apex Trader Funding

*Futures firm — Rithmic feed, generous rules, high payouts*

---

## Current Programs (as of 2025-01-15)

### Evaluation Programs (1-Step)
| Program | Fee | Target | Max DD | Daily DD | Min Days | Split | Scaling |
|---------|-----|--------|--------|----------|----------|-------|---------|
| 25K | $87 | 6% | 5% | 3% | 3 | 90% | Yes |
| 50K | $147 | 6% | 5% | 3% | 3 | 90% | Yes |
| 75K | $197 | 6% | 5% | 3% | 3 | 90% | Yes |
| 100K | $247 | 6% | 5% | 3% | 3 | 90% | Yes |
| 150K | $327 | 6% | 5% | 3% | 3 | 90% | Yes |
| 250K | $497 | 6% | 5% | 3% | 3 | 90% | Yes |
| 300K | $597 | 6% | 5% | 3% | 3 | 90% | Yes |

### Instant Funding (No Evaluation)
| Program | Fee | Target | Max DD | Daily DD | Min Days | Split |
|---------|-----|--------|--------|----------|----------|-------|
| 25K Instant | $297 | 8% | 5% | 3% | 3 | 80% |
| 50K Instant | $497 | 8% | 5% | 3% | 3 | 80% |
| 100K Instant | $897 | 8% | 5% | 3% | 3 | 80% |

---

## Restrictions
- ✅ Allow Bots/EAs
- ✅ News Filter: **NONE** (trade through news!)
- ✅ Weekend Hold: **ALLOWED** (positions carry)
- Max Positions: 200
- Platform: Rithmic (primary), Tradovate, CQG
- Data: Rithmic CME feed

---

## Funded Account Rules
- **Profit Split**: 90% (first $25K), then 80% — BEST IN INDUSTRY
- **Scaling Plan**: +25% at each $5K profit milestone
- **Max Allocation**: $2.5M (up to 10 accounts)
- **Payout Frequency**: Biweekly
- **Consistency Rule**: Max daily profit ≤ 30% of total profit
- **Trailing Drawdown**: Max DD trails highest equity (stops at initial balance + $100)

---

## Coin-Flip Baseline Analysis (100K Evaluation)

- Target: 6% ($6,000)
- Max DD: 5% ($5,000) — TRAILING (stops at +$100)
- Daily DD: 3% ($3,000)
- Pass Probability: 5 / 11 = **45.5%**
- Cost: $247
- Funded Capital: $100,000
- Profit Split: 90%
- EV per Ticket: 0.455 × 0.90 × $5,000 / $247 = **8.30× fee** (ignoring trailing)

**Note**: Trailing DD stops at $100 above start — after small profit, DD becomes very generous.

---

## Strategy Fit Assessment

| Strategy Type | Compatibility | Notes |
|---------------|---------------|-------|
| Trend Follow (15m-4h) | ★★★★☆ | 3% daily DD manageable |
| Breakout (Donchian, Keltner) | ★★★★★ | No news filter = huge edge |
| Mean Reversion (RSI, VWAP) | ★★★★☆ | Weekend hold helps |
| Scalping (M1-M5) | ★★★★★ | No news filter, high freq OK |
| Swing (D1/W1) | ★★★★★ | Weekend hold + trailing DD cap |

**Best Instruments**: NQ, ES, YM, RTY, GC, SI, CL, ZB, ZN, 6E, 6J, 6A, 6B, 6C

---

## Rule Changes Log

| Date | Change | Impact |
|------|--------|--------|
| 2024-10 | Removed news filter entirely | HIGH (positive) — unique! |
| 2024-08 | Weekend hold allowed | HIGH (positive) |
| 2024-05 | Increased split to 90% | HIGH (positive) |
| 2024-03 | Trailing DD cap at +$100 | HIGH (positive) |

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
- **NO NEWS FILTER** — only major firm allowing this
- Weekend hold allowed (rare for futures)
- 90% split on first $25K profit
- Trailing DD caps at +$100 (becomes very generous)
- Rithmic feed (fast, reliable)
- 200 max positions (good diversification)

**Risks**:
- Trailing DD during evaluation (tight early on)
- 3% daily DD still challenging
- Newer firm (2021) — shorter track record
- Must use Rithmic (not all VPS support)

**Mitigation**:
- Trade through news — major edge for breakout strategies
- Use trailing DD cap to scale after small profit
- VPS with Rithmic support mandatory

---

## Related Notes
- [[05_Firms/topstep]] (comparison)
- [[05_Firms/the_trading_pit]] (futures alternative)
- [[03_Patterns/verified_edges#Donchian Breakout]] (no news filter = perfect fit)