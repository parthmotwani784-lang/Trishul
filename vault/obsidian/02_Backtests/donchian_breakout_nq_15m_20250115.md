---
tags: [backtest, nq, 15m, donchian, futures]
strategy: Donchian_Breakout_NQ_15m
date: 2025-01-15
status: passed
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

## Related
- [[01_Hypotheses/donchian_breakout_nq_15m]]
- [[03_Patterns/verified_edges#Donchian Breakout]]