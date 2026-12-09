---
tags: [hypothesis, futures, indices, trend, 15m, nq, es, ym, rty]
status: proposed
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