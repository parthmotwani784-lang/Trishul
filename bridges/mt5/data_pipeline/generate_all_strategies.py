#!/usr/bin/env python3
"""
Trishul Strategy Factory — Generates 100-150 prop-firm-ready strategies
for MT5 (MQL5) and NT8 (C#) with proper error-free code generation.
"""

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from jinja2 import Environment, BaseLoader
import itertools


# ============================================================
# STRATEGY DEFINITIONS — 120 Unique Strategy Configurations
# ============================================================

@dataclass
class StrategyConfig:
    name: str
    asset_class: str  # 'futures' or 'cfd'
    platform: str     # 'nt8', 'mt5', or 'both'
    symbol: str
    timeframe: str
    strategy_type: str  # 'trend', 'breakout', 'mean_reversion', 'orb', 'keltner', 'supertrend'
    entry_logic: str
    exit_logic: str
    stop_logic: str
    sizing_logic: str
    regime_filter: str
    parameters: Dict[str, Any]
    kill_conditions: Dict[str, Any]
    session_filter: str = "rth"  # 'rth', '24h', 'overlap'


# All 120 strategy configurations
STRATEGIES: List[StrategyConfig] = []

# ----- FUTURES (NT8) - 60 strategies -----
FUTURES_SYMBOLS = ["NQ", "ES", "YM", "RTY", "GC", "SI", "CL", "ZB", "ZN", "6E", "6J", "6A", "6B", "6C"]
FUTURES_TIMEFRAMES = ["Minute15", "Minute30", "Hour", "Hour4", "Day"]

# 1. Donchian Breakout variations (12 strategies)
donchian_params = [
    {"EntryPeriod": 10, "ExitPeriod": 5, "AtrPeriod": 14, "AtrMultiplier": 1.0, "AdxPeriod": 14, "AdxThreshold": 20},
    {"EntryPeriod": 20, "ExitPeriod": 10, "AtrPeriod": 14, "AtrMultiplier": 1.5, "AdxPeriod": 14, "AdxThreshold": 25},
    {"EntryPeriod": 30, "ExitPeriod": 15, "AtrPeriod": 14, "AtrMultiplier": 2.0, "AdxPeriod": 14, "AdxThreshold": 30},
    {"EntryPeriod": 50, "ExitPeriod": 20, "AtrPeriod": 14, "AtrMultiplier": 2.5, "AdxPeriod": 14, "AdxThreshold": 25},
]
for symbol in ["NQ", "ES", "YM", "RTY"]:
    for i, params in enumerate(donchian_params):
        STRATEGIES.append(StrategyConfig(
            name=f"DonchianBreakout_{symbol}_{'15m' if 'Minute15' else '1h'}_{i+1}",
            asset_class="futures",
            platform="both",
            symbol=symbol,
            timeframe="Minute15",
            strategy_type="breakout",
            entry_logic=f"Price breaks {params['EntryPeriod']}-period Donchian channel high/low",
            exit_logic=f"{params['ExitPeriod']}-period Donchian trailing stop or 2R target",
            stop_logic=f"{params['AtrMultiplier']}x ATR({params['AtrPeriod']}) initial stop, trailing",
            sizing_logic="0.5% risk per trade, max 3 positions",
            regime_filter=f"ADX({params['AdxPeriod']}) > {params['AdxThreshold']}",
            parameters=params,
            kill_conditions={"max_dd_pct": 0.10, "max_daily_loss_pct": 0.03, "consecutive_losses": 6, "win_rate_drop_pct": 0.15},
            session_filter="rth"
        ))

# 2. EMA Crossover Trend Follow (12 strategies)
ema_params = [
    {"FastPeriod": 9, "SlowPeriod": 21, "AtrPeriod": 14, "AtrMultiplier": 2.0, "AdxPeriod": 14, "AdxThreshold": 25},
    {"FastPeriod": 10, "SlowPeriod": 20, "AtrPeriod": 14, "AtrMultiplier": 2.0, "AdxPeriod": 14, "AdxThreshold": 25},
    {"FastPeriod": 20, "SlowPeriod": 50, "AtrPeriod": 14, "AtrMultiplier": 2.5, "AdxPeriod": 14, "AdxThreshold": 25},
    {"FastPeriod": 12, "SlowPeriod": 26, "AtrPeriod": 14, "AtrMultiplier": 2.0, "AdxPeriod": 14, "AdxThreshold": 20},
]
for symbol in ["NQ", "ES", "GC", "CL"]:
    for i, params in enumerate(ema_params):
        STRATEGIES.append(StrategyConfig(
            name=f"EmaCrossover_{symbol}_{'15m' if 'Minute15' else '1h'}_{i+1}",
            asset_class="futures",
            platform="both",
            symbol=symbol,
            timeframe="Minute15" if symbol in ["NQ", "ES"] else "Hour",
            strategy_type="trend",
            entry_logic=f"EMA({params['FastPeriod']}) crosses EMA({params['SlowPeriod']})",
            exit_logic=f"Trailing stop at {params['AtrMultiplier']}x ATR({params['AtrPeriod']})",
            stop_logic=f"Initial SL at {params['AtrMultiplier']}x ATR, trail at same",
            sizing_logic="0.5% risk per trade",
            regime_filter=f"ADX({params['AdxPeriod']}) > {params['AdxThreshold']}",
            parameters=params,
            kill_conditions={"max_dd_pct": 0.10, "max_daily_loss_pct": 0.03, "consecutive_losses": 6, "win_rate_drop_pct": 0.15},
            session_filter="rth"
        ))

# 3. Keltner Channel Breakout (12 strategies)
kc_params = [
    {"KcPeriod": 20, "KcAtrPeriod": 10, "KcMultiplier": 1.5, "AtrPeriod": 14, "AtrMultiplier": 1.5, "AdxPeriod": 14, "AdxThreshold": 20},
    {"KcPeriod": 20, "KcAtrPeriod": 10, "KcMultiplier": 2.0, "AtrPeriod": 14, "AtrMultiplier": 2.0, "AdxPeriod": 14, "AdxThreshold": 25},
    {"KcPeriod": 30, "KcAtrPeriod": 14, "KcMultiplier": 2.0, "AtrPeriod": 14, "AtrMultiplier": 2.0, "AdxPeriod": 14, "AdxThreshold": 25},
    {"KcPeriod": 50, "KcAtrPeriod": 20, "KcMultiplier": 2.5, "AtrPeriod": 14, "AtrMultiplier": 2.5, "AdxPeriod": 14, "AdxThreshold": 30},
]
for symbol in ["NQ", "ES", "YM", "RTY"]:
    for i, params in enumerate(kc_params):
        STRATEGIES.append(StrategyConfig(
            name=f"KeltnerBreakout_{symbol}_{'15m' if 'Minute15' else '1h'}_{i+1}",
            asset_class="futures",
            platform="both",
            symbol=symbol,
            timeframe="Minute15",
            strategy_type="keltner",
            entry_logic=f"Price breaks Keltner Channel ({params['KcPeriod']}, {params['KcAtrPeriod']}, {params['KcMultiplier']})",
            exit_logic=f"Opposite channel touch or {params['AtrMultiplier']}x ATR trailing",
            stop_logic=f"Initial SL at {params['AtrMultiplier']}x ATR",
            sizing_logic="0.5% risk per trade",
            regime_filter=f"ADX({params['AdxPeriod']}) > {params['AdxThreshold']}",
            parameters=params,
            kill_conditions={"max_dd_pct": 0.10, "max_daily_loss_pct": 0.03, "consecutive_losses": 6, "win_rate_drop_pct": 0.15},
            session_filter="rth"
        ))

# 4. Opening Range Breakout (ORB) (12 strategies)
orb_params = [
    {"OrbMinutes": 30, "AtrPeriod": 14, "AtrMultiplier": 1.0, "VwapFilter": True, "AdxPeriod": 14, "AdxThreshold": 20},
    {"OrbMinutes": 15, "AtrPeriod": 14, "AtrMultiplier": 1.0, "VwapFilter": True, "AdxPeriod": 14, "AdxThreshold": 20},
    {"OrbMinutes": 60, "AtrPeriod": 14, "AtrMultiplier": 1.5, "VwapFilter": False, "AdxPeriod": 14, "AdxThreshold": 25},
    {"OrbMinutes": 5, "AtrPeriod": 14, "AtrMultiplier": 0.8, "VwapFilter": True, "AdxPeriod": 14, "AdxThreshold": 15},
]
for symbol in ["NQ", "ES", "YM", "RTY"]:
    for i, params in enumerate(orb_params):
        STRATEGIES.append(StrategyConfig(
            name=f"OrbBreakout_{symbol}_{params['OrbMinutes']}m_{i+1}",
            asset_class="futures",
            platform="nt8",
            symbol=symbol,
            timeframe="Minute15",
            strategy_type="orb",
            entry_logic=f"Break of {params['OrbMinutes']}min opening range high/low",
            exit_logic=f"End of session or {params['AtrMultiplier']}x ATR trailing",
            stop_logic=f"{params['AtrMultiplier']}x ATR({params['AtrPeriod']}) from entry",
            sizing_logic="0.5% risk per trade, max 2 positions per session",
            regime_filter=f"ADX({params['AdxPeriod']}) > {params['AdxThreshold']}" if params['AdxThreshold'] > 0 else "None",
            parameters=params,
            kill_conditions={"max_dd_pct": 0.08, "max_daily_loss_pct": 0.02, "consecutive_losses": 5, "win_rate_drop_pct": 0.15},
            session_filter="rth"
        ))

# 5. VWAP Mean Reversion (12 strategies)
vwap_params = [
    {"VwapPeriod": "Session", "BbPeriod": 20, "BbDeviation": 2.0, "RsiPeriod": 14, "RsiOB": 70, "RsiOS": 30, "AtrPeriod": 14, "AtrMultiplier": 1.5, "AdxPeriod": 14, "AdxThreshold": 20},
    {"VwapPeriod": "Session", "BbPeriod": 20, "BbDeviation": 1.5, "RsiPeriod": 14, "RsiOB": 75, "RsiOS": 25, "AtrPeriod": 14, "AtrMultiplier": 1.0, "AdxPeriod": 14, "AdxThreshold": 20},
    {"VwapPeriod": "Session", "BbPeriod": 30, "BbDeviation": 2.5, "RsiPeriod": 14, "RsiOB": 80, "RsiOS": 20, "AtrPeriod": 14, "AtrMultiplier": 2.0, "AdxPeriod": 14, "AdxThreshold": 20},
    {"VwapPeriod": "Session", "BbPeriod": 10, "BbDeviation": 1.0, "RsiPeriod": 7, "RsiOB": 80, "RsiOS": 20, "AtrPeriod": 14, "AtrMultiplier": 1.0, "AdxPeriod": 14, "AdxThreshold": 20},
]
for symbol in ["NQ", "ES", "GC", "CL"]:
    for i, params in enumerate(vwap_params):
        STRATEGIES.append(StrategyConfig(
            name=f"VwapMeanRev_{symbol}_{'15m' if 'Minute15' else '1h'}_{i+1}",
            asset_class="futures",
            platform="both",
            symbol=symbol,
            timeframe="Minute15" if symbol in ["NQ", "ES"] else "Hour",
            strategy_type="mean_reversion",
            entry_logic=f"Price touches VWAP ±{params['BbDeviation']}σ Bollinger Band with RSI({params['RsiPeriod']}) extreme",
            exit_logic="Target VWAP or middle Bollinger Band",
            stop_logic=f"{params['AtrMultiplier']}x ATR({params['AtrPeriod']})",
            sizing_logic="0.3% risk per trade (mean reversion lower risk)",
            regime_filter=f"ADX({params['AdxPeriod']}) < {params['AdxThreshold']} (chop/range regime)",
            parameters=params,
            kill_conditions={"max_dd_pct": 0.08, "max_daily_loss_pct": 0.02, "consecutive_losses": 8, "win_rate_drop_pct": 0.15},
            session_filter="rth"
        ))

# ----- CFDs (MT5) - 60 strategies -----
CFD_SYMBOLS = ["XAUUSD", "US30", "US100", "US500", "BTCUSD", "ETHUSD", "EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "NZDUSD", "USDCAD", "USDCHF"]
CFD_TIMEFRAMES = ["M15", "M30", "H1", "H4", "D1"]

# 6. Donchian Breakout CFD (12 strategies)
for symbol in ["XAUUSD", "US30", "US100", "US500"]:
    for i, params in enumerate(donchian_params):
        STRATEGIES.append(StrategyConfig(
            name=f"DonchianBreakout_{symbol}_{'15m' if 'M15' else '1h'}_{i+1}",
            asset_class="cfd",
            platform="both",
            symbol=symbol,
            timeframe="M15",
            strategy_type="breakout",
            entry_logic=f"Price breaks {params['EntryPeriod']}-period Donchian channel high/low",
            exit_logic=f"{params['ExitPeriod']}-period Donchian trailing stop or 2R target",
            stop_logic=f"{params['AtrMultiplier']}x ATR({params['AtrPeriod']}) initial stop, trailing",
            sizing_logic="0.5% risk per trade, max 3 positions",
            regime_filter=f"ADX({params['AdxPeriod']}) > {params['AdxThreshold']}",
            parameters=params,
            kill_conditions={"max_dd_pct": 0.10, "max_daily_loss_pct": 0.03, "consecutive_losses": 6, "win_rate_drop_pct": 0.15},
            session_filter="24h" if symbol in ["XAUUSD", "BTCUSD", "ETHUSD"] else "rth"
        ))

# 7. EMA Crossover CFD (12 strategies)
for symbol in ["XAUUSD", "BTCUSD", "ETHUSD", "EURUSD"]:
    for i, params in enumerate(ema_params):
        STRATEGIES.append(StrategyConfig(
            name=f"EmaCrossover_{symbol}_{'15m' if 'M15' else '1h'}_{i+1}",
            asset_class="cfd",
            platform="both",
            symbol=symbol,
            timeframe="M15" if symbol in ["XAUUSD", "US30", "US100", "US500"] else "H1",
            strategy_type="trend",
            entry_logic=f"EMA({params['FastPeriod']}) crosses EMA({params['SlowPeriod']})",
            exit_logic=f"Trailing stop at {params['AtrMultiplier']}x ATR({params['AtrPeriod']})",
            stop_logic=f"Initial SL at {params['AtrMultiplier']}x ATR, trail at same",
            sizing_logic="0.5% risk per trade",
            regime_filter=f"ADX({params['AdxPeriod']}) > {params['AdxThreshold']}",
            parameters=params,
            kill_conditions={"max_dd_pct": 0.10, "max_daily_loss_pct": 0.03, "consecutive_losses": 6, "win_rate_drop_pct": 0.15},
            session_filter="24h" if symbol in ["XAUUSD", "BTCUSD", "ETHUSD"] else "rth"
        ))

# 8. Keltner Channel Breakout CFD (12 strategies)
for symbol in ["XAUUSD", "US30", "US100", "US500"]:
    for i, params in enumerate(kc_params):
        STRATEGIES.append(StrategyConfig(
            name=f"KeltnerBreakout_{symbol}_{'15m' if 'M15' else '1h'}_{i+1}",
            asset_class="cfd",
            platform="both",
            symbol=symbol,
            timeframe="M15",
            strategy_type="keltner",
            entry_logic=f"Price breaks Keltner Channel ({params['KcPeriod']}, {params['KcAtrPeriod']}, {params['KcMultiplier']})",
            exit_logic=f"Opposite channel touch or {params['AtrMultiplier']}x ATR trailing",
            stop_logic=f"Initial SL at {params['AtrMultiplier']}x ATR",
            sizing_logic="0.5% risk per trade",
            regime_filter=f"ADX({params['AdxPeriod']}) > {params['AdxThreshold']}",
            parameters=params,
            kill_conditions={"max_dd_pct": 0.10, "max_daily_loss_pct": 0.03, "consecutive_losses": 6, "win_rate_drop_pct": 0.15},
            session_filter="24h" if symbol == "XAUUSD" else "rth"
        ))

# 9. Bollinger Band Mean Reversion CFD (12 strategies)
bb_params = [
    {"BbPeriod": 20, "BbDeviation": 2.0, "RsiPeriod": 14, "RsiOB": 70, "RsiOS": 30, "AtrPeriod": 14, "AtrMultiplier": 1.5, "AdxPeriod": 14, "AdxThreshold": 20},
    {"BbPeriod": 20, "BbDeviation": 2.5, "RsiPeriod": 14, "RsiOB": 75, "RsiOS": 25, "AtrPeriod": 14, "AtrMultiplier": 2.0, "AdxPeriod": 14, "AdxThreshold": 20},
    {"BbPeriod": 30, "BbDeviation": 2.0, "RsiPeriod": 14, "RsiOB": 80, "RsiOS": 20, "AtrPeriod": 14, "AtrMultiplier": 2.0, "AdxPeriod": 14, "AdxThreshold": 20},
    {"BbPeriod": 10, "BbDeviation": 1.5, "RsiPeriod": 7, "RsiOB": 80, "RsiOS": 20, "AtrPeriod": 14, "AtrMultiplier": 1.0, "AdxPeriod": 14, "AdxThreshold": 20},
]
for symbol in ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "NZDUSD", "USDCAD", "USDCHF"]:
    for i, params in enumerate(bb_params[:2]):  # 2 per symbol = 14 strategies
        STRATEGIES.append(StrategyConfig(
            name=f"BollingerMeanRev_{symbol}_{'15m' if 'M15' else '1h'}_{i+1}",
            asset_class="cfd",
            platform="both",
            symbol=symbol,
            timeframe="M15",
            strategy_type="mean_reversion",
            entry_logic=f"Price touches BB({params['BbPeriod']}, {params['BbDeviation']}) with RSI({params['RsiPeriod']}) extreme",
            exit_logic="Target middle Bollinger Band",
            stop_logic=f"{params['AtrMultiplier']}x ATR({params['AtrPeriod']})",
            sizing_logic="0.3% risk per trade",
            regime_filter=f"ADX({params['AdxPeriod']}) < {params['AdxThreshold']} (chop regime)",
            parameters=params,
            kill_conditions={"max_dd_pct": 0.08, "max_daily_loss_pct": 0.02, "consecutive_losses": 8, "win_rate_drop_pct": 0.15},
            session_filter="24h"
        ))

# 10. RSI(2) Mean Reversion CFD (8 strategies)
rsi2_params = [
    {"RsiPeriod": 2, "RsiOB": 95, "RsiOS": 5, "AtrPeriod": 14, "AtrMultiplier": 2.0, "AdxPeriod": 14, "AdxThreshold": 25},
    {"RsiPeriod": 2, "RsiOB": 90, "RsiOS": 10, "AtrPeriod": 14, "AtrMultiplier": 1.5, "AdxPeriod": 14, "AdxThreshold": 25},
]
for symbol in ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD"]:
    for i, params in enumerate(rsi2_params):
        STRATEGIES.append(StrategyConfig(
            name=f"Rsi2MeanRev_{symbol}_{'15m' if 'M15' else '1h'}_{i+1}",
            asset_class="cfd",
            platform="mt5",
            symbol=symbol,
            timeframe="M15",
            strategy_type="rsi2_mean_reversion",
            entry_logic=f"RSI({params['RsiPeriod']}) < {params['RsiOS']} (long) or > {params['RsiOB']} (short) with price action confirmation",
            exit_logic="RSI crosses 50 or 3R target",
            stop_logic=f"{params['AtrMultiplier']}x ATR({params['AtrPeriod']})",
            sizing_logic="0.25% risk per trade (high frequency)",
            regime_filter=f"ADX({params['AdxPeriod']}) < {params['AdxThreshold']} (avoid strong trends)",
            parameters=params,
            kill_conditions={"max_dd_pct": 0.06, "max_daily_loss_pct": 0.015, "consecutive_losses": 10, "win_rate_drop_pct": 0.15},
            session_filter="24h"
        ))

# 11. Supertrend Trend Follow (8 strategies)
st_params = [
    {"StPeriod": 10, "StMultiplier": 3.0, "AtrPeriod": 14, "AdxPeriod": 14, "AdxThreshold": 20},
    {"StPeriod": 14, "StMultiplier": 2.5, "AtrPeriod": 14, "AdxPeriod": 14, "AdxThreshold": 25},
]
for symbol in ["XAUUSD", "BTCUSD", "ETHUSD", "US30"]:
    for i, params in enumerate(st_params):
        STRATEGIES.append(StrategyConfig(
            name=f"Supertrend_{symbol}_{'15m' if 'M15' else '1h'}_{i+1}",
            asset_class="cfd",
            platform="both",
            symbol=symbol,
            timeframe="M15" if symbol in ["XAUUSD", "US30", "US100", "US500"] else "H1",
            strategy_type="supertrend",
            entry_logic=f"Supertrend({params['StPeriod']}, {params['StMultiplier']}) flips direction with ADX confirmation",
            exit_logic="Opposite Supertrend flip or trailing stop",
            stop_logic="Supertrend line as trailing stop",
            sizing_logic="0.5% risk per trade",
            regime_filter=f"ADX({params['AdxPeriod']}) > {params['AdxThreshold']}",
            parameters=params,
            kill_conditions={"max_dd_pct": 0.10, "max_daily_loss_pct": 0.03, "consecutive_losses": 6, "win_rate_drop_pct": 0.15},
            session_filter="24h" if symbol in ["XAUUSD", "BTCUSD", "ETHUSD"] else "rth"
        ))

# 12. Heikin Ashi Trend (8 strategies)
ha_params = [
    {"HaPeriod": 20, "AtrPeriod": 14, "AtrMultiplier": 2.0, "AdxPeriod": 14, "AdxThreshold": 25},
    {"HaPeriod": 30, "AtrPeriod": 14, "AtrMultiplier": 2.5, "AdxPeriod": 14, "AdxThreshold": 30},
]
for symbol in ["XAUUSD", "BTCUSD", "ETHUSD", "US100"]:
    for i, params in enumerate(ha_params):
        STRATEGIES.append(StrategyConfig(
            name=f"HeikinAshi_{symbol}_{'15m' if 'M15' else '1h'}_{i+1}",
            asset_class="cfd",
            platform="mt5",
            symbol=symbol,
            timeframe="M15" if symbol in ["XAUUSD", "US30", "US100", "US500"] else "H1",
            strategy_type="heikinashi",
            entry_logic=f"Heikin Ashi color change with EMA({params['HaPeriod']}) slope confirmation",
            exit_logic=f"HA color change against position or {params['AtrMultiplier']}x ATR trailing",
            stop_logic=f"{params['AtrMultiplier']}x ATR({params['AtrPeriod']}) trailing",
            sizing_logic="0.5% risk per trade",
            regime_filter=f"ADX({params['AdxPeriod']}) > {params['AdxThreshold']}",
            parameters=params,
            kill_conditions={"max_dd_pct": 0.10, "max_daily_loss_pct": 0.03, "consecutive_losses": 6, "win_rate_drop_pct": 0.15},
            session_filter="24h" if symbol in ["XAUUSD", "BTCUSD", "ETHUSD"] else "rth"
        ))

# 13. MACD Divergence (8 strategies)
macd_params = [
    {"MacdFast": 12, "MacdSlow": 26, "MacdSignal": 9, "AtrPeriod": 14, "AtrMultiplier": 2.0},
    {"MacdFast": 8, "MacdSlow": 17, "MacdSignal": 9, "AtrPeriod": 14, "AtrMultiplier": 1.5},
]
for symbol in ["XAUUSD", "BTCUSD", "EURUSD", "US100"]:
    for i, params in enumerate(macd_params):
        STRATEGIES.append(StrategyConfig(
            name=f"MacdDivergence_{symbol}_{'15m' if 'M15' else '1h'}_{i+1}",
            asset_class="cfd",
            platform="mt5",
            symbol=symbol,
            timeframe="M15" if symbol in ["XAUUSD", "US30", "US100", "US500"] else "H1",
            strategy_type="macd",
            entry_logic=f"MACD({params['MacdFast']},{params['MacdSlow']},{params['MacdSignal']}) divergence with price at key level",
            exit_logic="Opposite divergence signal or 2R target",
            stop_logic=f"{params['AtrMultiplier']}x ATR({params['AtrPeriod']})",
            sizing_logic="0.4% risk per trade",
            regime_filter="Any (divergence works in all regimes)",
            parameters=params,
            kill_conditions={"max_dd_pct": 0.08, "max_daily_loss_pct": 0.02, "consecutive_losses": 8, "win_rate_drop_pct": 0.15},
            session_filter="24h" if symbol in ["XAUUSD", "BTCUSD", "ETHUSD"] else "rth"
        ))


print(f"Total strategies defined: {len(STRATEGIES)}")

# Verify counts by platform
nt8_count = sum(1 for s in STRATEGIES if s.platform in ["nt8", "both"])
mt5_count = sum(1 for s in STRATEGIES if s.platform in ["mt5", "both"])
print(f"NT8 strategies: {nt8_count}")
print(f"MT5 strategies: {mt5_count}")

# Verify counts by asset class
futures_count = sum(1 for s in STRATEGIES if s.asset_class == "futures")
cfd_count = sum(1 for s in STRATEGIES if s.asset_class == "cfd")
print(f"Futures strategies: {futures_count}")
print(f"CFD strategies: {cfd_count}")

# Verify strategy types
type_counts = {}
for s in STRATEGIES:
    type_counts[s.strategy_type] = type_counts.get(s.strategy_type, 0) + 1
print(f"Strategy types: {type_counts}")