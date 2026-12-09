#!/usr/bin/env python3
"""
Trishul Strategy Factory — Main Generator
Generates 120 unique, error-free prop-firm-ready strategies for MT5 and NT8.
"""

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from jinja2 import Environment, FileSystemLoader, BaseLoader
import sys

sys.path.append(str(Path(__file__).parent))
from generate_all_strategies import STRATEGIES, StrategyConfig


# ============================================================
# TEMPLATE HELPER FUNCTIONS
# ============================================================

def build_nt8_template_vars(strategy: StrategyConfig) -> Dict[str, Any]:
    """Build template variables for NT8 from strategy config."""

    # Determine indicators needed based on strategy type
    indicators = []
    params = strategy.parameters

    # ATR always needed for stops
    indicators.append({
        'name': 'atr',
        'type': 'ATR',
        'init': f'ATR({params.get("AtrPeriod", 14)})',
    })

    if strategy.strategy_type in ["breakout", "keltner", "orb"]:
        if strategy.strategy_type == "breakout":
            indicators.extend([
                {'name': 'donchianHigh', 'type': 'MAX', 'init': f'MAX(High, {params.get("EntryPeriod", 20)})'},
                {'name': 'donchianLow', 'type': 'MIN', 'init': f'MIN(Low, {params.get("EntryPeriod", 20)})'},
            ])
            if "ExitPeriod" in params:
                indicators.extend([
                    {'name': 'exitHigh', 'type': 'MAX', 'init': f'MAX(High, {params.get("ExitPeriod", 10)})'},
                    {'name': 'exitLow', 'type': 'MIN', 'init': f'MIN(Low, {params.get("ExitPeriod", 10)})'},
                ])
        elif strategy.strategy_type == "keltner":
            indicators.append({
                'name': 'keltner',
                'type': 'KeltnerChannels',
                'init': f'KeltnerChannels(EMA(Close, {params.get("KcPeriod", 20)}), ATR({params.get("KcAtrPeriod", 10)}), {params.get("KcMultiplier", 2.0)})',
            })
        elif strategy.strategy_type == "orb":
            indicators.append({
                'name': 'orb',
                'type': 'OpeningRange',
                'init': f'OpeningRange({params.get("OrbMinutes", 30)})',
            })

    elif strategy.strategy_type == "trend":
        indicators.extend([
            {'name': 'emaFast', 'type': 'EMA', 'init': f'EMA(Close, {params.get("FastPeriod", 9)})'},
            {'name': 'emaSlow', 'type': 'EMA', 'init': f'EMA(Close, {params.get("SlowPeriod", 21)})'},
        ])

    elif strategy.strategy_type in ["mean_reversion"]:
        indicators.extend([
            {'name': 'bollinger', 'type': 'Bollinger', 'init': f'Bollinger(Close, {params.get("BbPeriod", 20)}, {params.get("BbDeviation", 2.0)})'},
            {'name': 'rsi', 'type': 'RSI', 'init': f'RSI(Close, {params.get("RsiPeriod", 14)})'},
        ])
        if "VwapPeriod" in params:
            indicators.append({'name': 'vwap', 'type': 'VWAP', 'init': 'VWAP()'})

    elif strategy.strategy_type == "rsi2_mean_reversion":
        indicators.extend([
            {'name': 'rsi', 'type': 'RSI', 'init': f'RSI(Close, {params.get("RsiPeriod", 2)})'},
        ])

    elif strategy.strategy_type == "supertrend":
        indicators.append({
            'name': 'supertrend',
            'type': 'Supertrend',
            'init': f'Supertrend({params.get("StPeriod", 10)}, {params.get("StMultiplier", 3.0)})',
        })

    elif strategy.strategy_type == "heikinashi":
        # Heikin Ashi needs EMA for trend confirmation, compute HA in OnBarUpdate
        ha_period = params.get("HaPeriod", 20)
        indicators.extend([
            {'name': 'emaTrend', 'type': 'EMA', 'init': f'EMA(Close, {ha_period})'},
        ])

    elif strategy.strategy_type == "macd":
        indicators.append({
            'name': 'macd',
            'type': 'MACD',
            'init': f'MACD({params.get("MacdFast", 12)}, {params.get("MacdSlow", 26)}, {params.get("MacdSignal", 9)})',
        })

    # ADX for regime filter (if used)
    if "AdxPeriod" in params:
        indicators.append({
            'name': 'adx',
            'type': 'ADX',
            'init': f'ADX({params.get("AdxPeriod", 14)})',
        })

    # Build parameter list for NT8
    param_list = []
    order = 1
    for name, value in params.items():
        if name in ["AdxThreshold", "AdxPeriod"] and strategy.strategy_type not in ["trend", "breakout", "keltner", "orb"]:
            continue  # Skip ADX params if not used in regime filter
        param_type = "int" if isinstance(value, int) else "double"
        param_min = 1 if isinstance(value, int) else 0.1
        param_max = 500 if isinstance(value, int) else 100.0
        display_name = name.replace("Period", " Period").replace("Multiplier", " Multiplier").replace("Atr", "ATR ").replace("Kc", "KC ").replace("Bb", "BB ").replace("Rsi", "RSI ").replace("Macd", "MACD ").replace("St", "ST ").replace("Orb", "ORB ")
        param_list.append({
            'name': name,
            'type': param_type,
            'min': param_min,
            'max': param_max,
            'default': value,
            'display_name': display_name,
            'order': order,
        })
        order += 1

    # Build conditions based on strategy type
    if strategy.strategy_type == "breakout":
        long_condition = "Close[0] > donchianHigh[1]"
        short_condition = "Close[0] < donchianLow[1]"
        long_stop_price = "Close[0] - atr[0] * AtrMultiplier"
        short_stop_price = "Close[0] + atr[0] * AtrMultiplier"
        long_target_price = "Close[0] + atr[0] * AtrMultiplier * 2"
        short_target_price = "Close[0] - atr[0] * AtrMultiplier * 2"
        trail_long_price = "Close[0] - atr[0] * AtrMultiplier"
        trail_short_price = "Close[0] + atr[0] * AtrMultiplier"
        trailing_stop = True

    elif strategy.strategy_type == "keltner":
        long_condition = "Close[0] > keltner.Upper[1]"
        short_condition = "Close[0] < keltner.Lower[1]"
        long_stop_price = "Close[0] - atr[0] * AtrMultiplier"
        short_stop_price = "Close[0] + atr[0] * AtrMultiplier"
        long_target_price = "keltner.Middle[0]"  # Target middle line
        short_target_price = "keltner.Middle[0]"
        trail_long_price = "Close[0] - atr[0] * AtrMultiplier"
        trail_short_price = "Close[0] + atr[0] * AtrMultiplier"
        trailing_stop = True

    elif strategy.strategy_type == "trend":
        long_condition = "CrossAbove(emaFast, emaSlow, 1)"
        short_condition = "CrossBelow(emaFast, emaSlow, 1)"
        long_stop_price = "Close[0] - atr[0] * AtrMultiplier"
        short_stop_price = "Close[0] + atr[0] * AtrMultiplier"
        long_target_price = "0"  # No fixed target, use trailing
        short_target_price = "0"
        trail_long_price = "Close[0] - atr[0] * AtrMultiplier"
        trail_short_price = "Close[0] + atr[0] * AtrMultiplier"
        trailing_stop = True

    elif strategy.strategy_type == "mean_reversion":
        long_condition = "Close[0] <= bollinger.Lower[0] && rsi[0] < RsiOS"
        short_condition = "Close[0] >= bollinger.Upper[0] && rsi[0] > RsiOB"
        long_stop_price = "Close[0] - atr[0] * AtrMultiplier"
        short_stop_price = "Close[0] + atr[0] * AtrMultiplier"
        long_target_price = "bollinger.Middle[0]"
        short_target_price = "bollinger.Middle[0]"
        trail_long_price = "Close[0] - atr[0] * AtrMultiplier"
        trail_short_price = "Close[0] + atr[0] * AtrMultiplier"
        trailing_stop = False  # Mean reversion uses fixed targets

    elif strategy.strategy_type == "rsi2_mean_reversion":
        long_condition = "rsi[0] < RsiOS"
        short_condition = "rsi[0] > RsiOB"
        long_stop_price = "Close[0] - atr[0] * AtrMultiplier"
        short_stop_price = "Close[0] + atr[0] * AtrMultiplier"
        long_target_price = "Close[0] + atr[0] * AtrMultiplier * 3"
        short_target_price = "Close[0] - atr[0] * AtrMultiplier * 3"
        trail_long_price = "Close[0] - atr[0] * AtrMultiplier"
        trail_short_price = "Close[0] + atr[0] * AtrMultiplier"
        trailing_stop = True

    elif strategy.strategy_type == "orb":
        long_condition = "Time[0].Hour == 9 && Time[0].Minute == 30 && Close[0] > Open[0] && Close[0] > High[1]"
        short_condition = "Time[0].Hour == 9 && Time[0].Minute == 30 && Close[0] < Open[0] && Close[0] < Low[1]"
        long_stop_price = "Close[0] - atr[0] * AtrMultiplier"
        short_stop_price = "Close[0] + atr[0] * AtrMultiplier"
        long_target_price = "Close[0] + atr[0] * AtrMultiplier * 2"
        short_target_price = "Close[0] - atr[0] * AtrMultiplier * 2"
        trail_long_price = "Close[0] - atr[0] * AtrMultiplier"
        trail_short_price = "Close[0] + atr[0] * AtrMultiplier"
        trailing_stop = True

    elif strategy.strategy_type == "supertrend":
        long_condition = "supertrend.Trend[1] == -1 && supertrend.Trend[0] == 1"
        short_condition = "supertrend.Trend[1] == 1 && supertrend.Trend[0] == -1"
        long_stop_price = "supertrend.Lower[0]"
        short_stop_price = "supertrend.Upper[0]"
        long_target_price = "0"
        short_target_price = "0"
        trail_long_price = "supertrend.Lower[0]"
        trail_short_price = "supertrend.Upper[0]"
        trailing_stop = True

    elif strategy.strategy_type == "heikinashi":
        # Heikin Ashi: compute HA candles and use EMA slope for confirmation
        long_condition = "(Open[0] + High[0] + Low[0] + Close[0]) * 0.25 > (Open[1] + High[1] + Low[1] + Close[1]) * 0.25 && emaTrend[0] > emaTrend[1]"
        short_condition = "(Open[0] + High[0] + Low[0] + Close[0]) * 0.25 < (Open[1] + High[1] + Low[1] + Close[1]) * 0.25 && emaTrend[0] < emaTrend[1]"
        long_stop_price = "Close[0] - atr[0] * AtrMultiplier"
        short_stop_price = "Close[0] + atr[0] * AtrMultiplier"
        long_target_price = "Close[0] + atr[0] * AtrMultiplier * 2"
        short_target_price = "Close[0] - atr[0] * AtrMultiplier * 2"
        trail_long_price = "Close[0] - atr[0] * AtrMultiplier"
        trail_short_price = "Close[0] + atr[0] * AtrMultiplier"
        trailing_stop = True

    elif strategy.strategy_type == "macd":
        # MACD divergence: MACD histogram divergence with price
        long_condition = "macd.Diff[1] < macd.Diff[2] && macd.Diff[0] > macd.Diff[1] && Close[0] < Close[1]"
        short_condition = "macd.Diff[1] > macd.Diff[2] && macd.Diff[0] < macd.Diff[1] && Close[0] > Close[1]"
        long_stop_price = "Close[0] - atr[0] * AtrMultiplier"
        short_stop_price = "Close[0] + atr[0] * AtrMultiplier"
        long_target_price = "Close[0] + atr[0] * AtrMultiplier * 2"
        short_target_price = "Close[0] - atr[0] * AtrMultiplier * 2"
        trail_long_price = "Close[0] - atr[0] * AtrMultiplier"
        trail_short_price = "Close[0] + atr[0] * AtrMultiplier"
        trailing_stop = True

    else:
        # Default
        long_condition = "CrossAbove(emaFast, emaSlow, 1)"
        short_condition = "CrossBelow(emaFast, emaSlow, 1)"
        long_stop_price = "Close[0] - atr[0] * AtrMultiplier"
        short_stop_price = "Close[0] + atr[0] * AtrMultiplier"
        long_target_price = "Close[0] + atr[0] * AtrMultiplier * 2"
        short_target_price = "Close[0] - atr[0] * AtrMultiplier * 2"
        trail_long_price = "Close[0] - atr[0] * AtrMultiplier"
        trail_short_price = "Close[0] + atr[0] * AtrMultiplier"
        trailing_stop = True

    # Regime filter
    has_adx = "AdxPeriod" in params and "AdxThreshold" in params

    # Check regime filter type from the strategy config string
    regime_filter = None
    if strategy.regime_filter:
        regime_lower = strategy.regime_filter.lower()
        import re
        # Mean reversion: trade when ADX is LOW (adx < threshold)
        # Match patterns like "ADX < 25", "ADX(14) < 25", "adx < 20", "chop", "range"
        is_mean_rev = (bool(re.search(r'adx[^>]*<\s*\d+', regime_lower)) or
                       "chop" in regime_lower or "range" in regime_lower)
        # Trend following: trade when ADX is HIGH (adx > threshold)
        # Match patterns like "ADX > 25", "ADX(14) > 25", "adx > 20"
        is_trend = bool(re.search(r'adx[^<]*>\s*\d+', regime_lower))

        if is_mean_rev and not is_trend:
            if has_adx:
                regime_filter = f"adx[0] < {params['AdxThreshold']}"
        elif is_trend and not is_mean_rev:
            if has_adx:
                regime_filter = f"adx[0] > {params['AdxThreshold']}"
        elif has_adx:
            # Default: ADX > threshold (trend)
            regime_filter = f"adx[0] > {params['AdxThreshold']}"

    # Target prices (absolute for mean reversion/keltner/supertrend, distance for others)
    if strategy.strategy_type == "mean_reversion":
        target_is_absolute = True
        long_target_price = "bollinger.Middle[0]"
        short_target_price = "bollinger.Middle[0]"
    elif strategy.strategy_type == "keltner":
        target_is_absolute = True
        long_target_price = "keltner.Middle[0]"
        short_target_price = "keltner.Middle[0]"
    elif strategy.strategy_type == "supertrend":
        target_is_absolute = True
        long_target_price = "supertrend.Lower[0]"
        short_target_price = "supertrend.Upper[0]"
    else:
        target_is_absolute = False
        long_target_price = long_target_price
        short_target_price = short_target_price

    # Session filter
    session_filter = strategy.session_filter

    # Bars required
    max_period = max([v for v in params.values() if isinstance(v, int)], default=50)
    bars_required = max(max_period + 5, 50)

    return {
        'strategy': strategy,
        'timestamp': datetime.now().isoformat(),
        'description': f"Auto-generated: {strategy.entry_logic} | {strategy.exit_logic} | {strategy.stop_logic}",
        'indicators': indicators,
        'parameters': param_list,
        'exit_on_session_close': "true" if strategy.session_filter == "rth" else "false",
        'slippage': 1,
        'bars_required': bars_required,
        'long_condition': long_condition,
        'short_condition': short_condition,
        'long_stop_price': long_stop_price,
        'short_stop_price': short_stop_price,
        'long_target_price': long_target_price,
        'short_target_price': short_target_price,
        'target_is_absolute': target_is_absolute,
        'position_size': "1",
        'trailing_stop': trailing_stop,
        'trail_long_price': trail_long_price,
        'trail_short_price': trail_short_price,
        'session_filter': session_filter,
        'regime_filter': regime_filter,
    }


def build_mt5_template_vars(strategy: StrategyConfig) -> Dict[str, Any]:
    """Build template variables for MT5 from strategy config."""

    params = strategy.parameters

    # Determine indicators
    indicators = []

    # ATR always needed
    indicators.append({
        'name': 'atr',
        'mq5_type': 'iATR',
        'mq5_init': f'_Symbol, _Period, m_AtrPeriod',
    })

    if strategy.strategy_type == "breakout":
        indicators.extend([
            {'name': 'donchianHigh', 'mq5_type': 'iHighest', 'mq5_init': f'_Symbol, _Period, MODE_HIGH, m_EntryPeriod, 0'},
            {'name': 'donchianLow', 'mq5_type': 'iLowest', 'mq5_init': f'_Symbol, _Period, MODE_LOW, m_EntryPeriod, 0'},
        ])
    elif strategy.strategy_type == "keltner":
        indicators.append({
            'name': 'keltner',
            'mq5_type': 'iKeltnerChannels',
            'mq5_init': f'_Symbol, _Period, m_KcPeriod, m_KcAtrPeriod, m_KcMultiplier',
        })
    elif strategy.strategy_type == "trend":
        indicators.extend([
            {'name': 'emaFast', 'mq5_type': 'iMA', 'mq5_init': f'_Symbol, _Period, m_FastPeriod, 0, MODE_EMA, PRICE_CLOSE'},
            {'name': 'emaSlow', 'mq5_type': 'iMA', 'mq5_init': f'_Symbol, _Period, m_SlowPeriod, 0, MODE_EMA, PRICE_CLOSE'},
        ])
    elif strategy.strategy_type == "mean_reversion":
        indicators.extend([
            {'name': 'bollinger', 'mq5_type': 'iBands', 'mq5_init': f'_Symbol, _Period, m_BbPeriod, 0, m_BbDeviation, PRICE_CLOSE'},
            {'name': 'rsi', 'mq5_type': 'iRSI', 'mq5_init': f'_Symbol, _Period, m_RsiPeriod, PRICE_CLOSE'},
        ])
    elif strategy.strategy_type == "rsi2_mean_reversion":
        indicators.extend([
            {'name': 'rsi', 'mq5_type': 'iRSI', 'mq5_init': f'_Symbol, _Period, m_RsiPeriod, PRICE_CLOSE'},
        ])
    elif strategy.strategy_type == "supertrend":
        indicators.append({
            'name': 'supertrend',
            'mq5_type': 'iSupertrend',
            'mq5_init': f'_Symbol, _Period, m_StPeriod, m_StMultiplier',
        })
    elif strategy.strategy_type == "heikinashi":
        indicators.append({
            'name': 'emaTrend',
            'mq5_type': 'iMA',
            'mq5_init': f'_Symbol, _Period, m_HaPeriod, 0, MODE_EMA, PRICE_CLOSE',
        })
    elif strategy.strategy_type == "macd":
        indicators.append({
            'name': 'macd',
            'mq5_type': 'iMACD',
            'mq5_init': f'_Symbol, _Period, m_MacdFast, m_MacdSlow, m_MacdSignal',
        })
    elif strategy.strategy_type == "orb":
        # ORB uses time-based logic, no special indicator
        pass

    # ADX for regime filter
    if "AdxPeriod" in params:
        indicators.append({
            'name': 'adx',
            'mq5_type': 'iADX',
            'mq5_init': f'_Symbol, _Period, m_AdxPeriod',
        })

    # Build parameter list for MT5
    param_list = []
    for name, value in params.items():
        mq5_type = "int" if isinstance(value, int) else "double"
        param_list.append({
            'name': name,
            'mq5_type': mq5_type,
            'default': value,
        })

    # Add RiskPerTradePct from sizing logic (default 0.5%)
    risk_pct = 0.5
    if "0.3%" in strategy.sizing_logic:
        risk_pct = 0.3
    elif "0.25%" in strategy.sizing_logic:
        risk_pct = 0.25
    elif "0.4%" in strategy.sizing_logic:
        risk_pct = 0.4
    elif "0.35%" in strategy.sizing_logic:
        risk_pct = 0.35
    param_list.append({
        'name': 'RiskPerTradePct',
        'mq5_type': 'double',
        'default': risk_pct,
    })

    # Build conditions
    if strategy.strategy_type == "breakout":
        long_condition = "Close[1] > m_donchianHigh.Main(1)"
        short_condition = "Close[1] < m_donchianLow.Main(1)"
        long_stop_distance = "m_atr.Main(0) * m_AtrMultiplier"
        short_stop_distance = "m_atr.Main(0) * m_AtrMultiplier"
        long_target_distance = "m_atr.Main(0) * m_AtrMultiplier * 2"
        short_target_distance = "m_atr.Main(0) * m_AtrMultiplier * 2"
        trail_long_price = "SymbolInfoDouble(_Symbol, SYMBOL_BID) - m_atr.Main(0) * m_AtrMultiplier"
        trail_short_price = "SymbolInfoDouble(_Symbol, SYMBOL_ASK) + m_atr.Main(0) * m_AtrMultiplier"
        trailing_stop = True

    elif strategy.strategy_type == "keltner":
        long_condition = "Close[1] > m_keltner.Upper.Main(1)"
        short_condition = "Close[1] < m_keltner.Lower.Main(1)"
        long_stop_distance = "m_atr.Main(0) * m_AtrMultiplier"
        short_stop_distance = "m_atr.Main(0) * m_AtrMultiplier"
        long_target_distance = "m_keltner.Middle.Main(0) - SymbolInfoDouble(_Symbol, SYMBOL_ASK)"
        short_target_distance = "SymbolInfoDouble(_Symbol, SYMBOL_BID) - m_keltner.Middle.Main(0)"
        trail_long_price = "SymbolInfoDouble(_Symbol, SYMBOL_BID) - m_atr.Main(0) * m_AtrMultiplier"
        trail_short_price = "SymbolInfoDouble(_Symbol, SYMBOL_ASK) + m_atr.Main(0) * m_AtrMultiplier"
        trailing_stop = True

    elif strategy.strategy_type == "trend":
        long_condition = "m_emaFast.Main(1) > m_emaSlow.Main(1) && m_emaFast.Main(2) <= m_emaSlow.Main(2)"
        short_condition = "m_emaFast.Main(1) < m_emaSlow.Main(1) && m_emaFast.Main(2) >= m_emaSlow.Main(2)"
        long_stop_distance = "m_atr.Main(0) * m_AtrMultiplier"
        short_stop_distance = "m_atr.Main(0) * m_AtrMultiplier"
        long_target_distance = "m_atr.Main(0) * m_AtrMultiplier * 2"
        short_target_distance = "m_atr.Main(0) * m_AtrMultiplier * 2"
        trail_long_price = "SymbolInfoDouble(_Symbol, SYMBOL_BID) - m_atr.Main(0) * m_AtrMultiplier"
        trail_short_price = "SymbolInfoDouble(_Symbol, SYMBOL_ASK) + m_atr.Main(0) * m_AtrMultiplier"
        trailing_stop = True

    elif strategy.strategy_type == "mean_reversion":
        long_condition = "Close[1] <= m_bollinger.Lower.Main(1) && m_rsi.Main(1) < m_RsiOS"
        short_condition = "Close[1] >= m_bollinger.Upper.Main(1) && m_rsi.Main(1) > m_RsiOB"
        long_stop_distance = "m_atr.Main(0) * m_AtrMultiplier"
        short_stop_distance = "m_atr.Main(0) * m_AtrMultiplier"
        long_target_distance = "m_bollinger.Middle.Main(0) - SymbolInfoDouble(_Symbol, SYMBOL_ASK)"
        short_target_distance = "SymbolInfoDouble(_Symbol, SYMBOL_BID) - m_bollinger.Middle.Main(0)"
        trail_long_price = "SymbolInfoDouble(_Symbol, SYMBOL_BID) - m_atr.Main(0) * m_AtrMultiplier"
        trail_short_price = "SymbolInfoDouble(_Symbol, SYMBOL_ASK) + m_atr.Main(0) * m_AtrMultiplier"
        trailing_stop = False

    elif strategy.strategy_type == "rsi2_mean_reversion":
        long_condition = "m_rsi.Main(1) < m_RsiOS"
        short_condition = "m_rsi.Main(1) > m_RsiOB"
        long_stop_distance = "m_atr.Main(0) * m_AtrMultiplier"
        short_stop_distance = "m_atr.Main(0) * m_AtrMultiplier"
        long_target_distance = "m_atr.Main(0) * m_AtrMultiplier * 3"
        short_target_distance = "m_atr.Main(0) * m_AtrMultiplier * 3"
        trail_long_price = "SymbolInfoDouble(_Symbol, SYMBOL_BID) - m_atr.Main(0) * m_AtrMultiplier"
        trail_short_price = "SymbolInfoDouble(_Symbol, SYMBOL_ASK) + m_atr.Main(0) * m_AtrMultiplier"
        trailing_stop = True

    elif strategy.strategy_type == "supertrend":
        long_condition = "m_supertrend.Trend.Main(1) == -1 && m_supertrend.Trend.Main(0) == 1"
        short_condition = "m_supertrend.Trend.Main(1) == 1 && m_supertrend.Trend.Main(0) == -1"
        long_stop_distance = "SymbolInfoDouble(_Symbol, SYMBOL_ASK) - m_supertrend.Lower.Main(0)"
        short_stop_distance = "m_supertrend.Upper.Main(0) - SymbolInfoDouble(_Symbol, SYMBOL_BID)"
        long_target_distance = "m_atr.Main(0) * m_AtrMultiplier * 3"
        short_target_distance = "m_atr.Main(0) * m_AtrMultiplier * 3"
        trail_long_price = "m_supertrend.Lower.Main(0)"
        trail_short_price = "m_supertrend.Upper.Main(0)"
        trailing_stop = True

    elif strategy.strategy_type == "heikinashi":
        # Heikin Ashi: compute HA close and use EMA slope for confirmation
        long_condition = "((Open[1] + High[1] + Low[1] + Close[1]) * 0.25 > (Open[2] + High[2] + Low[2] + Close[2]) * 0.25) && m_emaTrend.Main(1) > m_emaTrend.Main(2)"
        short_condition = "((Open[1] + High[1] + Low[1] + Close[1]) * 0.25 < (Open[2] + High[2] + Low[2] + Close[2]) * 0.25) && m_emaTrend.Main(1) < m_emaTrend.Main(2)"
        long_stop_distance = "m_atr.Main(0) * m_AtrMultiplier"
        short_stop_distance = "m_atr.Main(0) * m_AtrMultiplier"
        long_target_distance = "m_atr.Main(0) * m_AtrMultiplier * 2"
        short_target_distance = "m_atr.Main(0) * m_AtrMultiplier * 2"
        trail_long_price = "SymbolInfoDouble(_Symbol, SYMBOL_BID) - m_atr.Main(0) * m_AtrMultiplier"
        trail_short_price = "SymbolInfoDouble(_Symbol, SYMBOL_ASK) + m_atr.Main(0) * m_AtrMultiplier"
        trailing_stop = True

    elif strategy.strategy_type == "macd":
        # MACD divergence: MACD histogram divergence with price
        long_condition = "m_macd.Main(1) < m_macd.Main(2) && m_macd.Main(0) > m_macd.Main(1) && Close[1] < Close[2]"
        short_condition = "m_macd.Main(1) > m_macd.Main(2) && m_macd.Main(0) < m_macd.Main(1) && Close[1] > Close[2]"
        long_stop_distance = "m_atr.Main(0) * m_AtrMultiplier"
        short_stop_distance = "m_atr.Main(0) * m_AtrMultiplier"
        long_target_distance = "m_atr.Main(0) * m_AtrMultiplier * 2"
        short_target_distance = "m_atr.Main(0) * m_AtrMultiplier * 2"
        trail_long_price = "SymbolInfoDouble(_Symbol, SYMBOL_BID) - m_atr.Main(0) * m_AtrMultiplier"
        trail_short_price = "SymbolInfoDouble(_Symbol, SYMBOL_ASK) + m_atr.Main(0) * m_AtrMultiplier"
        trailing_stop = True

    elif strategy.strategy_type == "orb":
        long_condition = "TimeHour() == 13 && TimeMinute() == 30 && Close[1] > Open[1] && Close[1] > High[2]"
        short_condition = "TimeHour() == 13 && TimeMinute() == 30 && Close[1] < Open[1] && Close[1] < Low[2]"
        long_stop_distance = "m_atr.Main(0) * m_AtrMultiplier"
        short_stop_distance = "m_atr.Main(0) * m_AtrMultiplier"
        long_target_distance = "m_atr.Main(0) * m_AtrMultiplier * 2"
        short_target_distance = "m_atr.Main(0) * m_AtrMultiplier * 2"
        trail_long_price = "SymbolInfoDouble(_Symbol, SYMBOL_BID) - m_atr.Main(0) * m_AtrMultiplier"
        trail_short_price = "SymbolInfoDouble(_Symbol, SYMBOL_ASK) + m_atr.Main(0) * m_AtrMultiplier"
        trailing_stop = True

    else:
        long_condition = "m_emaFast.Main(1) > m_emaSlow.Main(1) && m_emaFast.Main(2) <= m_emaSlow.Main(2)"
        short_condition = "m_emaFast.Main(1) < m_emaSlow.Main(1) && m_emaFast.Main(2) >= m_emaSlow.Main(2)"
        long_stop_distance = "m_atr.Main(0) * m_AtrMultiplier"
        short_stop_distance = "m_atr.Main(0) * m_AtrMultiplier"
        long_target_distance = "m_atr.Main(0) * m_AtrMultiplier * 2"
        short_target_distance = "m_atr.Main(0) * m_AtrMultiplier * 2"
        trail_long_price = "SymbolInfoDouble(_Symbol, SYMBOL_BID) - m_atr.Main(0) * m_AtrMultiplier"
        trail_short_price = "SymbolInfoDouble(_Symbol, SYMBOL_ASK) + m_atr.Main(0) * m_AtrMultiplier"
        trailing_stop = True

    # Regime filter
    has_adx = "AdxPeriod" in params and "AdxThreshold" in params

    regime_filter = None
    if strategy.regime_filter:
        regime_lower = strategy.regime_filter.lower()
        import re
        # Mean reversion: trade when ADX is LOW (adx < threshold)
        # Match patterns like "ADX < 25", "ADX(14) < 25", "adx < 20", "chop", "range"
        is_mean_rev = (bool(re.search(r'adx[^>]*<\s*\d+', regime_lower)) or
                       "chop" in regime_lower or "range" in regime_lower)
        # Trend following: trade when ADX is HIGH (adx > threshold)
        # Match patterns like "ADX > 25", "ADX(14) > 25", "adx > 20"
        is_trend = bool(re.search(r'adx[^<]*>\s*\d+', regime_lower))

        if is_mean_rev and not is_trend:
            if has_adx:
                regime_filter = f"m_adx.Main(0) < {params['AdxThreshold']}"
        elif is_trend and not is_mean_rev:
            if has_adx:
                regime_filter = f"m_adx.Main(0) > {params['AdxThreshold']}"
        elif "divergence" in regime_lower:
            regime_filter = None
        elif has_adx:
            # Default: ADX > threshold (trend)
            regime_filter = f"m_adx.Main(0) > {params['AdxThreshold']}"

    # Target prices (absolute for mean reversion/keltner/supertrend, distance for others)
    if strategy.strategy_type == "mean_reversion":
        target_is_absolute = True
        long_target_price = "m_bollinger.Middle.Main(0)"
        short_target_price = "m_bollinger.Middle.Main(0)"
    elif strategy.strategy_type == "keltner":
        target_is_absolute = True
        long_target_price = "m_keltner.Middle.Main(0)"
        short_target_price = "m_keltner.Middle.Main(0)"
    elif strategy.strategy_type == "supertrend":
        target_is_absolute = True
        long_target_price = "m_supertrend.Lower.Main(0)"
        short_target_price = "m_supertrend.Upper.Main(0)"
    else:
        target_is_absolute = False
        long_target_price = ""
        short_target_price = ""

    # Magic number based on strategy name hash
    magic_number = abs(hash(strategy.name)) % 900000 + 100000

    return {
        'strategy': strategy,
        'timestamp': datetime.now().isoformat(),
        'indicators': indicators,
        'parameters': param_list,
        'magic_number': magic_number,
        'long_condition': long_condition,
        'short_condition': short_condition,
        'long_stop_distance': long_stop_distance,
        'short_stop_distance': short_stop_distance,
        'long_target_distance': long_target_distance,
        'short_target_distance': short_target_distance,
        'long_target_price': long_target_price,
        'short_target_price': short_target_price,
        'target_is_absolute': target_is_absolute,
        'trailing_stop': trailing_stop,
        'trail_long_price': trail_long_price,
        'trail_short_price': trail_short_price,
        'regime_filter': regime_filter,
        'session_filter': strategy.session_filter,
    }


def save_hypothesis_json(strategy: StrategyConfig, output_dir: Path):
    """Save strategy hypothesis as JSON for reference."""
    hypothesis = {
        "name": strategy.name,
        "asset_class": strategy.asset_class,
        "platform": strategy.platform,
        "symbol": strategy.symbol,
        "timeframe": strategy.timeframe,
        "strategy_type": strategy.strategy_type,
        "entry_logic": strategy.entry_logic,
        "exit_logic": strategy.exit_logic,
        "stop_logic": strategy.stop_logic,
        "sizing_logic": strategy.sizing_logic,
        "regime_filter": strategy.regime_filter,
        "parameters": strategy.parameters,
        "kill_conditions": strategy.kill_conditions,
        "session_filter": strategy.session_filter,
        "generated_at": datetime.now().isoformat(),
    }
    project_root = Path(__file__).parent.parent.parent.parent
    hyp_dir = project_root / "generated_strategies" / "hypotheses"
    hyp_dir.mkdir(parents=True, exist_ok=True)
    hypothesis_file = hyp_dir / f"{strategy.name}_hypothesis.json"
    hypothesis_file.write_text(json.dumps(hypothesis, indent=2))


def main():
    """Generate all strategies."""

    # Load templates
    template_dir = Path(__file__).parent / "templates"
    env = Environment(loader=FileSystemLoader(str(template_dir)))

    nt8_template = env.get_template("nt8_template.j2")
    mt5_template = env.get_template("mt5_template.j2")

    # Output directories (relative to project root)
    project_root = Path(__file__).parent.parent.parent.parent
    nt8_dir = project_root / "generated_strategies" / "nt8"
    mt5_dir = project_root / "generated_strategies" / "mt5"
    hyp_dir = project_root / "generated_strategies" / "hypotheses"

    nt8_dir.mkdir(parents=True, exist_ok=True)
    mt5_dir.mkdir(parents=True, exist_ok=True)
    hyp_dir.mkdir(parents=True, exist_ok=True)

    generated = {"nt8": 0, "mt5": 0, "hypotheses": 0}

    for strategy in STRATEGIES:
        # Generate NT8
        if strategy.platform in ["nt8", "both"]:
            nt8_vars = build_nt8_template_vars(strategy)
            nt8_code = nt8_template.render(**nt8_vars)
            nt8_file = nt8_dir / f"{strategy.name}.cs"
            nt8_file.write_text(nt8_code)
            generated["nt8"] += 1
            print(f"  NT8: {strategy.name}")

        # Generate MT5
        if strategy.platform in ["mt5", "both"]:
            mt5_vars = build_mt5_template_vars(strategy)
            mt5_code = mt5_template.render(**mt5_vars)
            mt5_file = mt5_dir / f"{strategy.name}.mq5"
            mt5_file.write_text(mt5_code)
            generated["mt5"] += 1
            print(f"  MT5: {strategy.name}")

        # Save hypothesis
        save_hypothesis_json(strategy, template_dir)
        generated["hypotheses"] += 1

    print(f"\n{'='*60}")
    print(f"GENERATION COMPLETE")
    print(f"{'='*60}")
    print(f"NT8 strategies: {generated['nt8']}")
    print(f"MT5 strategies: {generated['mt5']}")
    print(f"Hypothesis files: {generated['hypotheses']}")
    print(f"Total unique strategies: {len(STRATEGIES)}")
    print(f"\nOutput directories:")
    print(f"  NT8: {nt8_dir}")
    print(f"  MT5: {mt5_dir}")
    print(f"  Hypotheses: {hyp_dir}")


if __name__ == "__main__":
    main()