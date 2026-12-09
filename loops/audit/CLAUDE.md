# CLAUDE.md — Loop 1: Audit Agent

> **Location**: `loops/audit/`
> **Purpose**: Nightly live trade pull → compare vs backtest → flag regime divergence → report only

---

## 🎯 LOOP OVERVIEW

**Schedule**: Nightly (after market close, ~22:00 UTC)
**Output**: Audit report (no modifications — read only)

### Three Functions
1. **Pull Live Trades** — From Meta EA log files / database
2. **Compare vs Backtest** — Statistical comparison (win rate, PF, avg win/loss, DD)
3. **Flag Regime Divergence** — Detect if live market regime differs from backtest regime

---

## 🔧 KEY FILES (Planned)

| File | Purpose |
|------|---------|
| `audit_agent.py` | Main entry point — orchestrates the audit |
| `trade_ingest.py` | Pull live trades from EA logs |
| `backtest_compare.py` | Statistical comparison live vs backtest |
| `regime_detector.py` | Detect current market regime |
| `report.py` | Generate audit report (Markdown/HTML) |

---

## 📊 AUDIT PROCESS

### 1. Pull Live Trades
```python
# From dash/quant_dash/data/live_trades.py
live_trades = ingest_live_trades(account_ids, date_from=yesterday)
```

### 2. Load Corresponding Backtests
```python
# From dash/quant_dash/data/backtest_cache.py
for strategy in live_strategies:
    backtest = load_latest(strategy)
```

### 3. Compare Metrics
| Metric | Backtest | Live | Delta | Alert Threshold |
|--------|----------|------|-------|-----------------|
| Win Rate | 55% | 42% | -13% | > 15% drop |
| Profit Factor | 1.8 | 1.1 | -0.7 | < 1.0 for 60 trades |
| Avg Win | $200 | $150 | -25% | > 20% drop |
| Avg Loss | -$150 | -$180 | +20% | > 20% increase |
| Max DD | 8% | 12% | +50% | > 2× backtest max DD |
| Sharpe | 2.1 | 0.8 | -62% | < 1.0 |

### 4. Regime Detection
Compare current market regime vs backtest regime:
- **Trend** (ADX > 25, clear direction)
- **Chop** (ADX < 20, range-bound)
- **Volatile** (ATR > 2× median)

If strategy backtested in "trend" but live is "chop" → **FLAG**

### 5. Generate Report
```markdown
# Audit Report — 2025-01-15

## Summary
- Accounts audited: 12
- Strategies audited: 8
- ⚠️ Alerts: 3
- ✅ Clean: 5

## Alerts
### 🔴 Breakout_NQ_15m (Account 12345)
- Win rate: 55% → 38% (-17%, **THRESHOLD BREACH**)
- Max DD: 8% → 14% (1.75× backtest)
- **Regime shift**: Backtest=Trend, Live=Chop
- **Action**: Consider kill switch activation

### 🟡 TrendFollow_ES_1h (Account 12346)
- Profit factor: 1.6 → 1.05 (approaching 1.0)
- 45 consecutive trades with PF < 1.2
- **Watch**: Approaching 60-trade kill condition

## Clean Strategies
- MeanRev_GC_4h: All metrics within tolerance
- Breakout_EURUSD_1h: Win rate 52% → 50% (OK)
```

---

## 🚀 USAGE

```bash
# Run manually
cd loops/audit
python -m audit_agent --date 2025-01-15

# Scheduled (cron / Task Scheduler)
0 22 * * 1-5 cd /path/to/Trishul/loops/audit && python -m audit_agent
```

---

## 🔗 INTEGRATION

- **Reads from**: `dash/quant_dash/data/live_trades.py`, `dash/quant_dash/data/backtest_cache.py`
- **Uses**: `dash/quant_dash/core/statistics.py` (significance testing)
- **Outputs to**: `logs/audit/{date}.md`, Quant Dash UI
- **Triggers**: Kill switch alerts → Meta EA (via config reload)

---

## 📝 STATUS

**NOT YET IMPLEMENTED** — Phase 0 item

Priority: After Meta EA core and Quant Dash core are complete.