# Market Regime Detection Rules

*Source: Trishul Quant Dash — regime detection engine*

---

## Regime Definitions

### 1. TREND (Directional)
**Characteristics**: Persistent directional movement, low noise, clear higher highs/lows (uptrend) or lower highs/lows (downtrend)

**Detection (ALL must be true)**:
- ADX(14) > 25
- |DI+ - DI-| > 15
- Price > SMA(50) for uptrend / Price < SMA(50) for downtrend
- ATR(14) < 2× median ATR(100) (not extreme vol)

**MQL5**:
```cpp
bool IsTrendRegime() {
    double adx = iADXValue(_Symbol, _Period, 14, 0);
    double di_plus = iADXValue(_Symbol, _Period, 14, 1, 0);
    double di_minus = iADXValue(_Symbol, _Period, 14, 2, 0);
    double sma50 = iMAValue(_Symbol, _Period, 50, 0, MODE_SMA, PRICE_CLOSE, 0);
    double atr = iATRValue(_Symbol, _Period, 14, 0);
    double atr_median = Median(atr_array, 100);
    
    return (adx > 25 && 
            MathAbs(di_plus - di_minus) > 15 &&
            ((Close[0] > sma50) || (Close[0] < sma50)) &&
            atr < 2 * atr_median);
}
```

**Favorable Strategies**: Donchian, Turtle, Supertrend, EMA Crossover, Keltner Breakout
**Unfavorable**: Mean Reversion, RSI(2), Bollinger Bands, VWAP Fade

---

### 2. CHOP / RANGE (Mean-Reverting)
**Characteristics**: Price oscillates in defined range, no clear direction, ADX low

**Detection (ALL must be true)**:
- ADX(14) < 20
- Price within 2× ATR of SMA(50) for > 20 bars
- |DI+ - DI-| < 10
- Bollinger Band width < 0.05% of price

**MQL5**:
```cpp
bool IsChopRegime() {
    double adx = iADXValue(_Symbol, _Period, 14, 0);
    double di_plus = iADXValue(_Symbol, _Period, 14, 1, 0);
    double di_minus = iADXValue(_Symbol, _Period, 14, 2, 0);
    double sma50 = iMAValue(_Symbol, _Period, 50, 0, MODE_SMA, PRICE_CLOSE, 0);
    double bb_upper = iBandsValue(_Symbol, _Period, 20, 2, 0, 1, 0);
    double bb_lower = iBandsValue(_Symbol, _Period, 20, 2, 0, 2, 0);
    double bb_width = (bb_upper - bb_lower) / Close[0];
    
    return (adx < 20 && 
            MathAbs(di_plus - di_minus) < 10 &&
            MathAbs(Close[0] - sma50) < 2 * iATRValue(_Symbol, _Period, 14, 0) &&
            bb_width < 0.0005);
}
```

**Favorable Strategies**: RSI(2), VWAP Reversion, Bollinger Bands, Vol Profile POC
**Unfavorable**: Breakout, Trend Follow, Donchian, Supertrend

---

### 3. VOLATILE / EXPANSION (Breakout-Prone)
**Characteristics**: ATR expanding rapidly, price making large moves, often precedes trend

**Detection (ANY true)**:
- ATR(14) > 2.5× median ATR(100)
- Bollinger Band width > 0.1% of price (expanding)
- 3+ consecutive candles with body > 1.5× avg body(20)
- VIX / volatility index > 90th percentile (if available)

**MQL5**:
```cpp
bool IsVolatileRegime() {
    double atr = iATRValue(_Symbol, _Period, 14, 0);
    double atr_median = Median(atr_array, 100);
    double bb_upper = iBandsValue(_Symbol, _Period, 20, 2, 0, 1, 0);
    double bb_lower = iBandsValue(_Symbol, _Period, 20, 2, 0, 2, 0);
    double bb_width = (bb_upper - bb_lower) / Close[0];
    
    // Check for expanding BB width
    double bb_width_prev = iBandsValue(_Symbol, _Period, 20, 2, 0, 1, 5) - 
                           iBandsValue(_Symbol, _Period, 20, 2, 0, 2, 5);
    bb_width_prev /= Close[5];
    
    return (atr > 2.5 * atr_median || 
            bb_width > 0.001 ||
            bb_width > 1.5 * bb_width_prev);
}
```

**Favorable Strategies**: Wide-stop Breakout, Volatility Breakout, BB Squeeze, ORB
**Unfavorable**: Tight-stop Mean Reversion, RSI(2), Scalping

---

### 4. CRISIS / CRASH (Extreme)
**Characteristics**: Extreme downside moves, correlation → 1 across assets, liquidity evaporation

**Detection**:
- Daily return < -3× ATR(14)
- VIX > 40 (if available)
- Correlation across portfolio > 0.8
- Spread widening > 3× normal

**Action**: KILL ALL STRATEGIES → flatten positions, reduce to min size
**Favorable**: None (capital preservation only)

---

## Regime Transition Signals

| From → To | Signal | Action |
|-----------|--------|--------|
| Trend → Chop | ADX crosses below 20 | Reduce trend size, enable mean reversion |
| Trend → Volatile | ATR > 2.5× median | Widen stops, reduce size |
| Chop → Trend | ADX crosses above 25 + DI sep | Enable breakout, disable mean reversion |
| Chop → Volatile | BB width expanding rapidly | Enable volatility breakout |
| Volatile → Trend | ADX > 25 + direction clear | Switch to trend follow |
| Any → Crisis | Extreme move + correlation spike | FLATTEN ALL |

---

## Regime-Aware Strategy Selection

```cpp
// In Meta EA Router.mqh
void SelectStrategiesForRegime(RegimeType regime) {
    switch(regime) {
        case REGIME_TREND:
            Activate("Donchian", "Supertrend", "EMA_Crossover", "Keltner");
            Deactivate("RSI2", "VWAP_Reversion", "BB_MeanRev");
            break;
        case REGIME_CHOP:
            Activate("RSI2", "VWAP_Reversion", "BB_MeanRev", "VolProfile");
            Deactivate("Donchian", "Supertrend", "EMA_Crossover");
            break;
        case REGIME_VOLATILE:
            Activate("BB_Squeeze", "ORB", "Vol_Breakout", "Wide_Donchian");
            Deactivate("RSI2", "VWAP_Reversion", "Tight_Scalper");
            break;
        case REGIME_CRISIS:
            DeactivateAll();
            FlattenPositions();
            break;
    }
}
```

---

## Regime Persistence

- **Minimum bars in regime**: 20 bars before switching
- **Hysteresis**: Require 5 bars of new regime signal before switching
- **Lookback**: Use 100-bar median for ATR, 50-bar for SMA

---

## Backtest Validation

Regime detection must be tested on historical data:
1. Label each bar with regime (using future data for ground truth)
2. Measure detection accuracy (lag, false positives)
3. Test strategy performance conditional on detected regime
4. Only deploy regime-aware routing if conditional performance improves

---

## References
- [[06_Books/Carver_Advanced_Futures_Trading_Strategies]] Ch. 7 (Regime Detection)
- [[06_Books/Davy_Trading_Systems]] Ch. 3 (Market States)
- [[03_Patterns/verified_edges]] (Regime performance table)