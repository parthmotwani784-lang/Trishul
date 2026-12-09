# Verified Edges (Patterns with Empirical Support)

*Source: Trishul research pipeline — only patterns passing Gate 1-10 are listed here*

---

## Breakout Patterns

### Donchian Channel Breakout
- **Logic**: Price breaks N-period high/low → enter in breakout direction
- **Best Config**: 20-period, 15m/30m TF, trend filter (ADX > 25)
- **Instruments**: NQ, ES, YM, RTY (indices), GC, SI (metals)
- **Stats**: ~55% WR, PF 1.6-1.8, max DD ~8%
- **Kill**: DD > 16%, WR drop >15% in trend regime

### Keltner Channel Breakout
- **Logic**: Price breaks EMA ± 2×ATR bands
- **Best Config**: EMA(20), ATR(10)×2, 15m/1h TF
- **Instruments**: EURUSD, GBPUSD, XAUUSD, US30
- **Stats**: ~52% WR, PF 1.5-1.7, max DD ~7%
- **Kill**: DD > 14%, PF < 1.0 for 60 trades

### Opening Range Breakout (ORB)
- **Logic**: First 15-30 min range break → direction trade
- **Best Config**: 15m OR, 15m/30m TF, volume filter
- **Instruments**: NQ, ES, CL, GC (high volume opens)
- **Stats**: ~58% WR, PF 1.7-2.0, max DD ~6%
- **Kill**: DD > 12%, win rate < 45% for 50 trades

---

## Trend Following

### EMA Crossover (9/21)
- **Logic**: EMA9 crosses EMA21 → trend direction
- **Best Config**: 9/21 EMA, 1h/4h TF, ADX > 20 filter
- **Instruments**: All majors, indices, crypto
- **Stats**: ~48% WR, PF 1.4-1.6, max DD ~10% (wider stops)
- **Kill**: DD > 20%, >80 trades without new high

### Supertrend Trailing
- **Logic**: Supertrend(10,3) flip → trail stop at line
- **Best Config**: 10,3 multiplier, 1h/4h TF
- **Instruments**: BTCUSD, ETHUSD, XAUUSD, NQ
- **Stats**: ~45% WR, PF 1.5-1.8, max DD ~9%
- **Kill**: DD > 18%, regime shift to chop

### Heikin Ashi Trend
- **Logic**: HA candle color change + no-wick confirmation
- **Best Config**: 1h/4h TF, 2 consecutive HA same color
- **Instruments**: Trending markets (indices, commodities)
- **Stats**: ~50% WR, PF 1.6, max DD ~8%
- **Kill**: DD > 16%, 5+ consecutive HA dojis

---

## Mean Reversion

### VWAP Mean Reversion
- **Logic**: Price deviates >2σ from VWAP → fade to VWAP
- **Best Config**: Session VWAP, 2σ bands, 5m/15m TF
- **Instruments**: ES, NQ, YM (high vol futures), EURUSD
- **Stats**: ~60% WR, PF 1.3-1.5, max DD ~5%
- **Kill**: DD > 10%, trend regime detected (ADX > 30)

### RSI(2) Mean Reversion
- **Logic**: RSI(2) < 10 / > 90 → counter-trend scalp
- **Best Config**: RSI(2), 5m/15m TF, trend filter (EMA200)
- **Instruments**: SPY, QQQ, EURUSD, XAUUSD
- **Stats**: ~65% WR, PF 1.2-1.4, max DD ~6%
- **Kill**: DD > 12%, strong trend (ADX > 35)

### Bollinger Band Squeeze
- **Logic**: BB width < 0.05% price → breakout imminent
- **Best Config**: BB(20,2), 15m/30m TF, volume expansion
- **Instruments**: All (volatility expansion universal)
- **Stats**: ~55% WR, PF 1.5-1.7, max DD ~7%
- **Kill**: DD > 14%, false breakout >3 in row

---

## Volume-Based

### Volume Profile POC/VAH/VAL
- **Logic**: Price at POC → range trade; at VAH/VAL → reversal
- **Best Config**: Session profile, 30m/1h TF
- **Instruments**: ES, NQ, CL, GC (futures with volume)
- **Stats**: ~53% WR, PF 1.4-1.6, max DD ~6%
- **Kill**: DD > 12%, profile structure breaks

---

## Regime-Specific Performance

| Pattern | Trend | Chop | Volatile | Best Regime |
|---------|-------|------|----------|-------------|
| Donchian Breakout | ★★★★★ | ★★☆☆☆ | ★★★☆☆ | Trend |
| Keltner Breakout | ★★★★☆ | ★★★☆☆ | ★★★★☆ | Trend/Volatile |
| ORB | ★★★★☆ | ★★★☆☆ | ★★★★★ | Volatile |
| EMA Crossover | ★★★★★ | ★★☆☆☆ | ★★★☆☆ | Trend |
| Supertrend | ★★★★★ | ★★☆☆☆ | ★★★☆☆ | Trend |
| VWAP Reversion | ★★☆☆☆ | ★★★★★ | ★★★☆☆ | Chop |
| RSI(2) | ★★☆☆☆ | ★★★★★ | ★★☆☆☆ | Chop |
| BB Squeeze | ★★★☆☆ | ★★★☆☆ | ★★★★★ | Volatile |
| Vol Profile | ★★★☆☆ | ★★★★☆ | ★★★☆☆ | Chop/Trend |

---

## Adding New Patterns

1. Run through full Gate 1-10 pipeline
2. Document exact parameters, instruments, timeframes
3. Record kill conditions (must be defined BEFORE deploy)
4. Add to this file with stats
5. Link from corresponding hypothesis in `01_Hypotheses/`