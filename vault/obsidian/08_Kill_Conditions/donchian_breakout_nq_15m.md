---
tags: [kill_conditions, donchian, nq, 15m, deployed]
strategy: Donchian_Breakout_NQ_15m
created: 2025-01-15
status: active
---

# Kill Conditions — Donchian Breakout NQ 15m

## Overview
These conditions are **hard stops**. If ANY trigger, strategy is immediately removed from all live accounts. No exceptions.

## Kill Triggers

### 1. Drawdown Breach
- **Threshold**: > 16% (2× backtest max DD of 8%)
- **Measurement**: Rolling 30-day max drawdown on live account
- **Action**: IMMEDIATE stop — close all positions, disable strategy

### 2. Win Rate Degradation
- **Threshold**: Win rate drops > 15% below backtest in **trend regime only**
- **Backtest Win Rate (trend)**: 55%
- **Kill Level**: 40% win rate in trend regime
- **Measurement**: Rolling 60 trades in ADX > 25 regime
- **Action**: IMMEDIATE stop

### 3. Profit Factor Collapse
- **Threshold**: Profit factor < 1.0 for 60 consecutive trades
- **Measurement**: Rolling 60-trade window
- **Action**: IMMEDIATE stop

### 4. Regime Change Detection
- **Trigger**: ADX(14) drops below 20 for 10 consecutive trading days
- **Meaning**: Trend regime has ended, chop/range regime detected
- **Action**: PAUSE strategy (not kill) — resume when ADX > 25 for 5 days
- **Hard Kill**: If paused > 30 calendar days → KILL

### 5. Daily Loss Limit
- **Threshold**: Daily loss > 4% (buffer vs 5% firm limit)
- **Measurement**: End-of-day account equity
- **Action**: IMMEDIATE stop for remainder of day + next day

### 6. Consecutive Losses
- **Threshold**: 8 consecutive losing trades
- **Measurement**: Any market condition
- **Action**: PAUSE for 24 hours, then reassess

### 7. Correlation Spike
- **Threshold**: Drawdown correlation > 0.7 with another live strategy for 20 trades
- **Measurement**: Rolling 20-trade DD correlation
- **Action**: Reduce position size 50% on BOTH strategies; if persists > 40 trades → KILL weaker

## Monitoring Dashboard
- **Quant Dash**: Live equity curve + kill condition flags
- **Meta EA**: On-chart kill switches (RiskManager class)
- **Alerts**: Telegram/Email on any trigger

## Recovery Protocol
After a PAUSE (not kill):
1. Root cause analysis (regime change? data issue? bug?)
2. Backtest on recent data (last 60 days)
3. If backtest passes Gates 1-7 on recent data → resume with 50% size
4. Full size restored after 20 profitable trades

## Kill History
| Date | Trigger | Action | Notes |
|------|---------|--------|-------|
| — | — | — | No kills yet (paper trading) |

## Related
- [[01_Hypotheses/donchian_breakout_nq_15m]]
- [[02_Backtests/donchian_breakout_nq_15m_20250115]]
- [[07_Sessions/2025-01-15_research_session]]