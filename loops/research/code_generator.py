"""
Strategy Code Generator — Generates NinjaScript (NT8) and MQL5 (MT5) strategy code
from hypothesis parameters for automated backtesting in Loop 3.
"""

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from jinja2 import Environment, FileSystemLoader, BaseLoader
import ruamel.yaml as yaml


@dataclass
class StrategyHypothesis:
    """Complete strategy hypothesis for code generation."""
    name: str
    asset_class: str  # 'futures' or 'cfd'
    entry_logic: str  # Description of entry rules
    exit_logic: str   # Description of exit rules
    stop_logic: str   # Description of stop loss rules
    sizing_logic: str # Description of position sizing
    timeframe: str    # Primary timeframe
    symbols: List[str]
    parameters: Dict[str, Any] = field(default_factory=dict)
    regime_filter: Optional[str] = None  # e.g., "ADX > 25"
    notes: str = ""

    def to_dict(self) -> Dict:
        return {
            'name': self.name,
            'asset_class': self.asset_class,
            'entry_logic': self.entry_logic,
            'exit_logic': self.exit_logic,
            'stop_logic': self.stop_logic,
            'sizing_logic': self.sizing_logic,
            'timeframe': self.timeframe,
            'symbols': self.symbols,
            'parameters': self.parameters,
            'regime_filter': self.regime_filter,
            'notes': self.notes,
        }


# ============================================================
# JINJA2 TEMPLATES (embedded for portability)
# ============================================================

NT8_TEMPLATE = '''// {{ strategy_name }}.cs — Auto-generated NinjaScript strategy
// Generated: {{ timestamp }}
// Hypothesis: {{ hypothesis_name }}
//
// Place in: Documents/NinjaTrader 8/bin/Custom/Strategies/
// Compile in NinjaScript Editor (F5)

#region Using declarations
using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.ComponentModel.DataAnnotations;
using NinjaTrader.Data;
using NinjaTrader.Gui.Chart;
using NinjaTrader.NinjaScript;
using NinjaTrader.NinjaScript.DrawingTools;
using NinjaTrader.NinjaScript.Indicators;
using NinjaTrader.NinjaScript.Strategies;
#endregion

namespace NinjaTrader.NinjaScript.Strategies
{
    public class {{ strategy_name }} : Strategy
    {
        // === Indicators ===
{% for indicator in indicators %}
        private {{ indicator.type }} {{ indicator.name }};
{% endfor %}

        // === Parameters ===
{% for param in parameters %}
        [NinjaScriptProperty]
        [Range({{ param.min }}, {{ param.max }})]
        [Display(Name = "{{ param.display_name }}", GroupName = "Parameters", Order = {{ param.order }})]
        public {{ param.type }} {{ param.name }} { get; set; } = {{ param.default }};
{% endfor %}

        protected override void OnStateChange()
        {
            if (State == State.SetDefaults)
            {
                Description = "{{ description }}";
                Name = "{{ strategy_name }}";
                Calculate = Calculate.OnBarClose;
                EntriesPerDirection = 1;
                EntryHandling = EntryHandling.AllEntries;
                IsExitOnSessionCloseStrategy = {{ exit_on_session_close }};
                ExitOnSessionCloseSeconds = 30;
                IsFillLimitOnTouch = false;
                MaximumBarsLookBack = MaximumBarsLookBack.TwoHundredFiftySix;
                OrderFillResolution = OrderFillResolution.Standard;
                Slippage = {{ slippage }};
                StartBehavior = StartBehavior.WaitUntilFlat;
                TimeInForce = TimeInForce.Gtc;
                TraceOrders = false;
                RealtimeErrorHandling = RealtimeErrorHandling.StopCancelClose;
                StopTargetHandling = StopTargetHandling.PerEntryExecution;
                BarsRequiredToTrade = {{ bars_required }};
            }
            else if (State == State.Configure)
            {
                // Add additional data series if needed
{% for series in additional_series %}
                AddDataSeries(Data.BarsPeriodType.{{ series.type }}, {{ series.value }}, Data.MarketDataType.Last);
{% endfor %}
            }
            else if (State == State.DataLoaded)
            {
                // Initialize indicators
{% for indicator in indicators %}
                {{ indicator.name }} = {{ indicator.init }};
{% endfor %}
            }
        }

        protected override void OnBarUpdate()
        {
            if (CurrentBar < BarsRequiredToTrade) return;

            // Session filter
            if ({{ session_filter }}) return;

            // Regime filter
{% if regime_filter %}
            if (!({{ regime_filter }})) return;
{% endif %}

            // === ENTRY LOGIC ===
            // {{ entry_logic }}

            // Long entry
            if ({{ long_condition }})
            {
                EnterLong({{ position_size }}, @"Long Entry");
                // Set initial stop
                SetStopLoss(@"Long Entry", CalculationMode.Price, {{ long_stop_price }}, false);
                // Set target
                SetProfitTarget(@"Long Entry", CalculationMode.Price, {{ long_target_price }}, false);
            }

            // Short entry
            if ({{ short_condition }})
            {
                EnterShort({{ position_size }}, @"Short Entry");
                SetStopLoss(@"Short Entry", CalculationMode.Price, {{ short_stop_price }}, false);
                SetProfitTarget(@"Short Entry", CalculationMode.Price, {{ short_target_price }}, false);
            }
        }

        protected override void OnExecutionUpdate(Execution execution, string executionId, double price, int quantity, MarketPosition marketPosition, string orderId, DateTime time)
        {
            // Trail stop logic
{% if trailing_stop %}
            if (marketPosition == MarketPosition.Long && execution.Order.OrderType == OrderType.Market)
            {
                double trailPrice = {{ trail_long_price }};
                ExitLongStopMarket(0, true, execution.Quantity, trailPrice, @"Trail Stop", @"Long Entry");
            }
            else if (marketPosition == MarketPosition.Short && execution.Order.OrderType == OrderType.Market)
            {
                double trailPrice = {{ trail_short_price }};
                ExitShortStopMarket(0, true, execution.Quantity, trailPrice, @"Trail Stop", @"Short Entry");
            }
{% endif %}
        }
    }
}
'''

MT5_TEMPLATE = '''//+------------------------------------------------------------------+
//| {{ strategy_name }}.mq5 — Auto-generated MQL5 strategy           |
//| Generated: {{ timestamp }}                                       |
//| Hypothesis: {{ hypothesis_name }}                                |
//| Implements IStrategy interface for Meta EA                      |
//+------------------------------------------------------------------+
#property copyright "Trishul Auto-Generated"
#property link      "https://trishul.trading"
#property version   "1.00"
#property strict

#include <Trade\\Trade.mqh>
#include <Indicators\\Indicators.mqh>

// Interface implementation
#include "..\\src\\StrategyInterface.mqh"

class {{ strategy_name }} : public IStrategy
{
private:
    // === Indicators ===
{% for indicator in indicators %}
    {{ indicator.mq5_type }}* m_{{ indicator.name }};
{% endfor %}

    CTrade m_trade;

    // === Parameters ===
{% for param in parameters %}
    {{ param.mq5_type }} m_{{ param.name }} = {{ param.default }};
{% endfor %}

public:
    {{ strategy_name }}()
    {
        m_trade.SetExpertMagicNumber({{ magic_number }});
    }

    ~{{ strategy_name }}()
    {
{% for indicator in indicators %}
        delete m_{{ indicator.name }};
{% endfor %}
    }

    // IStrategy interface
    virtual bool OnInit(const string& params) override
    {
        // Parse parameters from JSON string
        if(!ParseParams(params))
            return false;

        // Initialize indicators
{% for indicator in indicators %}
        m_{{ indicator.name }} = new {{ indicator.mq5_type }}({{ indicator.mq5_init }});
        if(!m_{{ indicator.name }}.Create(_Symbol, _Period))
            return false;
{% endfor %}

        return true;
    }

    virtual void OnTick() override
    {
        // Wait for indicators to be ready
{% for indicator in indicators %}
        if(!m_{{ indicator.name }}.IsReady())
            return;
{% endfor %}

        // Regime filter
{% if regime_filter %}
        if(!({{ regime_filter }}))
            return;
{% endif %}

        // Session filter
        if(!IsTradingSession())
            return;

        // Position management
        if(m_trade.PositionsTotal() > 0)
            ManagePositions();

        // === ENTRY LOGIC ===
        // {{ entry_logic }}

        // Long entry
        if({{ long_condition }})
        {
            double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
            double sl = ask - {{ long_stop_distance }};
            double tp = ask + {{ long_target_distance }};
            double volume = CalculateVolume();

            if(m_trade.PositionOpen(_Symbol, ORDER_TYPE_BUY, volume,
                ask, sl, tp, "{{ strategy_name }} Long"))
            {
                Print("Long entry: ", volume, " lots at ", ask, " SL: ", sl, " TP: ", tp);
            }
        }

        // Short entry
        if({{ short_condition }})
        {
            double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
            double sl = bid + {{ short_stop_distance }};
            double tp = bid - {{ short_target_distance }};
            double volume = CalculateVolume();

            if(m_trade.PositionOpen(_Symbol, ORDER_TYPE_SELL, volume,
                bid, sl, tp, "{{ strategy_name }} Short"))
            {
                Print("Short entry: ", volume, " lots at ", bid, " SL: ", sl, " TP: ", tp);
            }
        }
    }

    virtual void OnTrade(const TradeResult& result) override
    {
        // Handle trade events (fill, reject, etc.)
        if(result.retcode != TRADE_RETCODE_DONE)
        {
            Print("Trade failed: ", result.retcode, " - ", result.comment);
        }
    }

    virtual StrategyParams GetParams() const override
    {
        StrategyParams params;
{% for param in parameters %}
        params.{{ param.name }} = m_{{ param.name }};
{% endfor %}
        return params;
    }

    virtual string Name() const override
    {
        return "{{ strategy_name }}";
    }

private:
    bool ParseParams(const string& jsonParams)
    {
        // Simple JSON parsing for parameters
        // In production, use a proper JSON parser
        return true;
    }

    bool IsTradingSession()
    {
        // Implement session filter logic
        MqlDateTime dt;
        TimeCurrent(dt);
        // Add session logic based on asset class
        return true;
    }

    void ManagePositions()
    {
{% if trailing_stop %}
        // Trailing stop logic
        for(int i = m_trade.PositionsTotal() - 1; i >= 0; i--)
        {
            ulong ticket = m_trade.GetPositionTicket(i);
            if(m_trade.PositionSelectByTicket(ticket))
            {
                if(m_trade.PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY)
                {
                    double trailPrice = {{ trail_long_price }};
                    m_trade.PositionModify(ticket, trailPrice, m_trade.PositionGetDouble(POSITION_TP));
                }
                else if(m_trade.PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_SELL)
                {
                    double trailPrice = {{ trail_short_price }};
                    m_trade.PositionModify(ticket, trailPrice, m_trade.PositionGetDouble(POSITION_TP));
                }
            }
        }
{% endif %}
    }

    double CalculateVolume()
    {
        // Risk-based position sizing
        double riskAmount = AccountInfoDouble(ACCOUNT_BALANCE) * m_RiskPerTradePct / 100.0;
        double slPoints = {{ long_stop_distance }};  // Distance in price points
        double slValue = slPoints * SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_VALUE);

        if(slValue > 0)
            return NormalizeDouble(riskAmount / slValue, 2);

        return 0.01;
    }
};
'''

STRATEGY_INTERFACE_MQH = '''//+------------------------------------------------------------------+
//| StrategyInterface.mqh — Standard interface for all strategies    |
//+------------------------------------------------------------------+
#property copyright "Trishul"
#property link      "https://trishul.trading"
#property version   "1.00"
#property strict

#include <Trade\\Trade.mqh>

struct TradeResult
{
    uint retcode;
    ulong order;
    ulong deal;
    string comment;
};

struct StrategyParams
{
    // Common parameters - strategies can add their own
    double RiskPerTrade;
    int MagicNumber;
    // Strategy-specific params accessed via GetParams()
};

class IStrategy
{
public:
    virtual bool OnInit(const string& params) = 0;
    virtual void OnTick() = 0;
    virtual void OnTrade(const TradeResult& result) = 0;
    virtual StrategyParams GetParams() const = 0;
    virtual string Name() const = 0;
    virtual ~IStrategy() {}
};
'''


class StrategyCodeGenerator:
    """Generates strategy code for NT8 and MT5 from hypothesis."""

    def __init__(self, templates_dir: Optional[str] = None):
        self.templates_dir = Path(templates_dir) if templates_dir else Path(__file__).parent / "templates"
        self.templates_dir.mkdir(parents=True, exist_ok=True)

        # Create embedded template environment
        self.env = Environment(loader=BaseLoader())
        self.env.globals.update({
            'now': datetime.now,
        })

    def generate_nt8_strategy(self, hypothesis: StrategyHypothesis) -> str:
        """Generate NinjaScript (C#) strategy code for NT8."""
        # Parse hypothesis into template variables
        template_vars = self._build_nt8_template_vars(hypothesis)

        template = self.env.from_string(NT8_TEMPLATE)
        return template.render(**template_vars)

    def generate_mt5_strategy(self, hypothesis: StrategyHypothesis) -> str:
        """Generate MQL5 strategy code for MT5."""
        template_vars = self._build_mt5_template_vars(hypothesis)

        template = self.env.from_string(MT5_TEMPLATE)
        return template.render(**template_vars)

    def _build_nt8_template_vars(self, h: StrategyHypothesis) -> Dict:
        """Build template variables for NT8 from hypothesis."""
        # Determine indicators needed from entry/exit logic
        indicators = self._extract_indicators(h)

        # Build parameter list
        parameters = []
        for i, (name, value) in enumerate(h.parameters.items()):
            param_type = "int" if isinstance(value, int) else "double"
            param_min = 1 if isinstance(value, int) else 0.1
            param_max = 500 if isinstance(value, int) else 100.0
            display_name = name.replace("_", " ").title()
            parameters.append({
                'name': name,
                'type': param_type,
                'min': param_min,
                'max': param_max,
                'default': value,
                'display_name': display_name,
                'order': i + 1,
            })

        # Determine additional data series
        additional_series = []
        if h.timeframe not in ["Minute15", "Minute30", "Hour", "Hour4", "Day"]:
            # Add primary timeframe as additional series if not standard
            pass

        # Build conditions (simplified - in production would parse logic)
        long_condition = self._build_nt8_long_condition(h)
        short_condition = self._build_nt8_short_condition(h)

        # Stop/target prices (using ATR-based defaults)
        long_stop_price = "Close[0] - atr[0] * AtrMultiplier"
        short_stop_price = "Close[0] + atr[0] * AtrMultiplier"
        long_target_price = "Close[0] + atr[0] * AtrMultiplier * 2"
        short_target_price = "Close[0] - atr[0] * AtrMultiplier * 2"

        # Trailing stop
        trailing_stop = "trail" in h.stop_logic.lower() or "trailing" in h.stop_logic.lower()
        trail_long_price = "Close[0] - atr[0] * AtrMultiplier"
        trail_short_price = "Close[0] + atr[0] * AtrMultiplier"

        # Session filter
        session_filter = "ToTime(Time[0]) < 93000 || ToTime(Time[0]) > 160000"

        return {
            'strategy_name': h.name,
            'hypothesis_name': h.name,
            'timestamp': datetime.now().isoformat(),
            'description': f"Auto-generated: {h.entry_logic} | {h.exit_logic} | {h.stop_logic}",
            'indicators': indicators,
            'parameters': parameters,
            'additional_series': additional_series,
            'exit_on_session_close': "true" if "session" in h.exit_logic.lower() else "false",
            'slippage': 1,
            'bars_required': max(50, max((p.get('default', 1) for p in parameters if isinstance(p.get('default'), int)), default=50)),
            'long_condition': long_condition,
            'short_condition': short_condition,
            'long_stop_price': long_stop_price,
            'short_stop_price': short_stop_price,
            'long_target_price': long_target_price,
            'short_target_price': short_target_price,
            'position_size': "1",  # Would calculate from sizing_logic
            'trailing_stop': trailing_stop,
            'trail_long_price': trail_long_price,
            'trail_short_price': trail_short_price,
            'session_filter': session_filter,
            'regime_filter': self._translate_regime_filter_nt8(h.regime_filter) if h.regime_filter else None,
            'entry_logic': h.entry_logic,
            'exit_logic': h.exit_logic,
            'stop_logic': h.stop_logic,
            'sizing_logic': h.sizing_logic,
        }

    def _build_mt5_template_vars(self, h: StrategyHypothesis) -> Dict:
        """Build template variables for MT5 from hypothesis."""
        indicators = self._extract_indicators_mt5(h)

        parameters = []
        for name, value in h.parameters.items():
            mq5_type = "int" if isinstance(value, int) else "double"
            parameters.append({
                'name': name,
                'mq5_type': mq5_type,
                'default': value,
            })

        long_condition = self._build_mt5_long_condition(h)
        short_condition = self._build_mt5_short_condition(h)

        trailing_stop = "trail" in h.stop_logic.lower() or "trailing" in h.stop_logic.lower()

        return {
            'strategy_name': h.name,
            'hypothesis_name': h.name,
            'timestamp': datetime.now().isoformat(),
            'indicators': indicators,
            'parameters': parameters,
            'magic_number': 123456,
            'long_condition': long_condition,
            'short_condition': short_condition,
            'long_stop_distance': "m_atr.Main(0) * m_AtrMultiplier",
            'short_stop_distance': "m_atr.Main(0) * m_AtrMultiplier",
            'long_target_distance': "m_atr.Main(0) * m_AtrMultiplier * 2",
            'short_target_distance': "m_atr.Main(0) * m_AtrMultiplier * 2",
            'trailing_stop': trailing_stop,
            'trail_long_price': "SymbolInfoDouble(_Symbol, SYMBOL_BID) - m_atr.Main(0) * m_AtrMultiplier",
            'trail_short_price': "SymbolInfoDouble(_Symbol, SYMBOL_ASK) + m_atr.Main(0) * m_AtrMultiplier",
            'regime_filter': self._translate_regime_filter_mt5(h.regime_filter) if h.regime_filter else None,
            'entry_logic': h.entry_logic,
            'exit_logic': h.exit_logic,
            'stop_logic': h.stop_logic,
            'sizing_logic': h.sizing_logic,
        }

    def _extract_indicators(self, h: StrategyHypothesis) -> List[Dict]:
        """Extract indicator definitions from hypothesis logic."""
        indicators = []
        logic_text = f"{h.entry_logic} {h.exit_logic} {h.stop_logic}".lower()

        # Default ATR for stops
        indicators.append({
            'name': 'atr',
            'type': 'ATR',
            'init': 'ATR(AtrPeriod)',
        })

        # Check for common indicators in logic
        if 'ema' in logic_text or 'exponential' in logic_text:
            indicators.append({
                'name': 'emaFast',
                'type': 'EMA',
                'init': 'EMA(Close, FastPeriod)',
            })
            indicators.append({
                'name': 'emaSlow',
                'type': 'EMA',
                'init': 'EMA(Close, SlowPeriod)',
            })

        if 'sma' in logic_text or 'simple' in logic_text:
            indicators.append({
                'name': 'sma',
                'type': 'SMA',
                'init': 'SMA(Close, SmaPeriod)',
            })

        if 'donchian' in logic_text or 'channel' in logic_text:
            indicators.append({
                'name': 'donchianHigh',
                'type': 'MAX',
                'init': 'MAX(High, EntryPeriod)',
            })
            indicators.append({
                'name': 'donchianLow',
                'type': 'MIN',
                'init': 'MIN(Low, EntryPeriod)',
            })

        if 'keltner' in logic_text:
            indicators.append({
                'name': 'keltner',
                'type': 'KeltnerChannels',
                'init': 'KeltnerChannels(EMA(Close, KcPeriod), ATR(KcAtrPeriod), KcMultiplier)',
            })

        if 'bollinger' in logic_text or 'bb' in logic_text:
            indicators.append({
                'name': 'bollinger',
                'type': 'Bollinger',
                'init': 'Bollinger(Close, BbPeriod, BbDeviation)',
            })

        if 'rsi' in logic_text:
            indicators.append({
                'name': 'rsi',
                'type': 'RSI',
                'init': 'RSI(Close, RsiPeriod)',
            })

        if 'adx' in logic_text or (h.regime_filter and 'adx' in h.regime_filter.lower()):
            indicators.append({
                'name': 'adx',
                'type': 'ADX',
                'init': 'ADX(AdxPeriod)',
            })

        if 'vwap' in logic_text:
            indicators.append({
                'name': 'vwap',
                'type': 'VWAP',
                'init': 'VWAP()',
            })

        if 'supertrend' in logic_text:
            indicators.append({
                'name': 'supertrend',
                'type': 'Supertrend',
                'init': 'Supertrend(StPeriod, StMultiplier)',
            })

        return indicators

    def _extract_indicators_mt5(self, h: StrategyHypothesis) -> List[Dict]:
        """Extract indicator definitions for MT5."""
        indicators = []
        logic_text = f"{h.entry_logic} {h.exit_logic} {h.stop_logic}".lower()

        # Default ATR
        indicators.append({
            'name': 'atr',
            'mq5_type': 'iATR',
            'mq5_init': '_Symbol, _Period, m_AtrPeriod',
        })

        if 'ema' in logic_text or 'exponential' in logic_text:
            indicators.append({
                'name': 'emaFast',
                'mq5_type': 'iMA',
                'mq5_init': '_Symbol, _Period, m_FastPeriod, 0, MODE_EMA, PRICE_CLOSE',
            })
            indicators.append({
                'name': 'emaSlow',
                'mq5_type': 'iMA',
                'mq5_init': '_Symbol, _Period, m_SlowPeriod, 0, MODE_EMA, PRICE_CLOSE',
            })

        if 'donchian' in logic_text or 'channel' in logic_text:
            indicators.append({
                'name': 'donchianHigh',
                'mq5_type': 'iHighest',
                'mq5_init': '_Symbol, _Period, MODE_HIGH, m_EntryPeriod, 0',
            })
            indicators.append({
                'name': 'donchianLow',
                'mq5_type': 'iLowest',
                'mq5_init': '_Symbol, _Period, MODE_LOW, m_EntryPeriod, 0',
            })

        if 'rsi' in logic_text:
            indicators.append({
                'name': 'rsi',
                'mq5_type': 'iRSI',
                'mq5_init': '_Symbol, _Period, m_RsiPeriod, PRICE_CLOSE',
            })

        if 'adx' in logic_text or (h.regime_filter and 'adx' in h.regime_filter.lower()):
            indicators.append({
                'name': 'adx',
                'mq5_type': 'iADX',
                'mq5_init': '_Symbol, _Period, m_AdxPeriod',
            })

        return indicators

    def _build_nt8_long_condition(self, h: StrategyHypothesis) -> str:
        """Build NT8 long entry condition from hypothesis."""
        logic = h.entry_logic.lower()

        if 'donchian' in logic or 'channel breakout' in logic:
            return "Close[0] > donchianHigh[1]"
        elif 'ema' in logic and 'cross' in logic:
            return "CrossAbove(emaFast, emaSlow, 1)"
        elif 'keltner' in logic:
            return "Close[0] > keltner.Upper[1]"
        elif 'bollinger' in logic and 'breakout' in logic:
            return "Close[0] > bollinger.Upper[1]"
        elif 'opening range' in logic or 'orb' in logic:
            return "Time[0].Hour == 9 && Time[0].Minute == 30 && Close[0] > Open[0]"
        elif 'mean reversion' in logic or 'rsi' in logic:
            return "rsi[0] < 30 && Close[0] > Open[0]"
        else:
            # Default: EMA crossover
            return "CrossAbove(emaFast, emaSlow, 1)"

    def _build_nt8_short_condition(self, h: StrategyHypothesis) -> str:
        """Build NT8 short entry condition from hypothesis."""
        logic = h.entry_logic.lower()

        if 'donchian' in logic or 'channel breakout' in logic:
            return "Close[0] < donchianLow[1]"
        elif 'ema' in logic and 'cross' in logic:
            return "CrossBelow(emaFast, emaSlow, 1)"
        elif 'keltner' in logic:
            return "Close[0] < keltner.Lower[1]"
        elif 'bollinger' in logic and 'breakout' in logic:
            return "Close[0] < bollinger.Lower[1]"
        elif 'opening range' in logic or 'orb' in logic:
            return "Time[0].Hour == 9 && Time[0].Minute == 30 && Close[0] < Open[0]"
        elif 'mean reversion' in logic or 'rsi' in logic:
            return "rsi[0] > 70 && Close[0] < Open[0]"
        else:
            return "CrossBelow(emaFast, emaSlow, 1)"

    def _build_mt5_long_condition(self, h: StrategyHypothesis) -> str:
        """Build MT5 long entry condition from hypothesis."""
        logic = h.entry_logic.lower()

        if 'donchian' in logic or 'channel breakout' in logic:
            return "Close[1] > m_donchianHigh.Main(1)"
        elif 'ema' in logic and 'cross' in logic:
            return "m_emaFast.Main(1) > m_emaSlow.Main(1) && m_emaFast.Main(2) <= m_emaSlow.Main(2)"
        elif 'keltner' in logic:
            return "Close[1] > m_keltner.Upper.Main(1)"
        elif 'rsi' in logic:
            return "m_rsi.Main(1) < 30 && Close[1] > Open[1]"
        else:
            return "m_emaFast.Main(1) > m_emaSlow.Main(1) && m_emaFast.Main(2) <= m_emaSlow.Main(2)"

    def _build_mt5_short_condition(self, h: StrategyHypothesis) -> str:
        """Build MT5 short entry condition from hypothesis."""
        logic = h.entry_logic.lower()

        if 'donchian' in logic or 'channel breakout' in logic:
            return "Close[1] < m_donchianLow.Main(1)"
        elif 'ema' in logic and 'cross' in logic:
            return "m_emaFast.Main(1) < m_emaSlow.Main(1) && m_emaFast.Main(2) >= m_emaSlow.Main(2)"
        elif 'keltner' in logic:
            return "Close[1] < m_keltner.Lower.Main(1)"
        elif 'rsi' in logic:
            return "m_rsi.Main(1) > 70 && Close[1] < Open[1]"
        else:
            return "m_emaFast.Main(1) < m_emaSlow.Main(1) && m_emaFast.Main(2) >= m_emaSlow.Main(2)"

    def _translate_regime_filter_nt8(self, regime_filter: str) -> str:
        """Translate regime filter to NT8 syntax."""
        if not regime_filter:
            return ""

        # Simple translations
        filter_map = {
            'ADX > 25': 'adx[0] > 25',
            'ADX < 20': 'adx[0] < 20',
            'TREND': 'adx[0] > 25',
            'CHOP': 'adx[0] < 20',
        }

        for key, value in filter_map.items():
            if key in regime_filter.upper():
                return value

        return regime_filter

    def _translate_regime_filter_mt5(self, regime_filter: str) -> str:
        """Translate regime filter to MT5 syntax."""
        if not regime_filter:
            return ""

        filter_map = {
            'ADX > 25': 'm_adx.Main(0) > 25',
            'ADX < 20': 'm_adx.Main(0) < 20',
            'TREND': 'm_adx.Main(0) > 25',
            'CHOP': 'm_adx.Main(0) < 20',
        }

        for key, value in filter_map.items():
            if key in regime_filter.upper():
                return value

        return regime_filter

    def save_strategy(self, hypothesis: StrategyHypothesis, output_dir: str, platforms: List[str] = None):
        """Generate and save strategy files for specified platforms."""
        platforms = platforms or ["nt8", "mt5"]
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)

        saved_files = []

        if "nt8" in platforms:
            nt8_code = self.generate_nt8_strategy(hypothesis)
            nt8_file = output_path / f"{hypothesis.name}.cs"
            nt8_file.write_text(nt8_code)
            saved_files.append(str(nt8_file))
            print(f"Saved NT8 strategy: {nt8_file}")

        if "mt5" in platforms:
            mt5_code = self.generate_mt5_strategy(hypothesis)
            mt5_file = output_path / f"{hypothesis.name}.mq5"
            mt5_file.write_text(mt5_code)
            saved_files.append(str(mt5_file))
            print(f"Saved MT5 strategy: {mt5_file}")

        # Save hypothesis as JSON for reference
        hypothesis_file = output_path / f"{hypothesis.name}_hypothesis.json"
        hypothesis_file.write_text(json.dumps(hypothesis.to_dict(), indent=2))
        saved_files.append(str(hypothesis_file))

        return saved_files


def create_hypothesis_from_vault(vault_path: str, hypothesis_name: str) -> Optional[StrategyHypothesis]:
    """Load hypothesis from Obsidian vault."""
    vault = Path(vault_path)
    hypothesis_dir = vault / "01_Hypotheses"

    # Try to find markdown file
    for ext in [".md", ".markdown"]:
        hyp_file = hypothesis_dir / f"{hypothesis_name}{ext}"
        if hyp_file.exists():
            return parse_hypothesis_markdown(hyp_file)

    return None


def parse_hypothesis_markdown(file_path: Path) -> StrategyHypothesis:
    """Parse hypothesis from markdown file."""
    content = file_path.read_text()

    # Simple parsing - in production use frontmatter + structured sections
    lines = content.split('\n')

    hypothesis = StrategyHypothesis(
        name=file_path.stem,
        asset_class="cfd",
        entry_logic="",
        exit_logic="",
        stop_logic="",
        sizing_logic="",
        timeframe="15m",
        symbols=["EURUSD"],
    )

    current_section = ""
    for line in lines:
        line = line.strip()
        if line.startswith("## ") or line.startswith("# "):
            current_section = line.lstrip("# ").strip().lower()
        elif line.startswith("**Entry**:") or line.startswith("Entry:"):
            hypothesis.entry_logic = line.split(":", 1)[1].strip()
        elif line.startswith("**Exit**:") or line.startswith("Exit:"):
            hypothesis.exit_logic = line.split(":", 1)[1].strip()
        elif line.startswith("**Stop**:") or line.startswith("Stop:"):
            hypothesis.stop_logic = line.split(":", 1)[1].strip()
        elif line.startswith("**Sizing**:") or line.startswith("Sizing:"):
            hypothesis.sizing_logic = line.split(":", 1)[1].strip()
        elif line.startswith("**Timeframe**:") or line.startswith("Timeframe:"):
            hypothesis.timeframe = line.split(":", 1)[1].strip()
        elif line.startswith("**Symbols**:") or line.startswith("Symbols:"):
            symbols_str = line.split(":", 1)[1].strip()
            hypothesis.symbols = [s.strip() for s in symbols_str.split(",")]
        elif line.startswith("**Regime**:") or line.startswith("Regime:"):
            hypothesis.regime_filter = line.split(":", 1)[1].strip()

    return hypothesis


async def main():
    """CLI entry point for testing."""
    import argparse

    parser = argparse.ArgumentParser(description="Strategy Code Generator")
    parser.add_argument("--name", required=True, help="Strategy name")
    parser.add_argument("--entry", required=True, help="Entry logic description")
    parser.add_argument("--exit", required=True, help="Exit logic description")
    parser.add_argument("--stop", required=True, help="Stop loss logic")
    parser.add_argument("--sizing", default="0.5% risk per trade", help="Position sizing")
    parser.add_argument("--timeframe", default="Minute15", help="Primary timeframe")
    parser.add_argument("--symbols", default="EURUSD,GBPUSD", help="Comma-separated symbols")
    parser.add_argument("--asset-class", default="cfd", choices=["futures", "cfd"])
    parser.add_argument("--regime", help="Regime filter (e.g., ADX > 25)")
    parser.add_argument("--params", default="{}", help="JSON parameters")
    parser.add_argument("--output", default="generated_strategies", help="Output directory")
    parser.add_argument("--platforms", default="nt8,mt5", help="Comma-separated platforms")
    parser.add_argument("--from-vault", help="Load hypothesis from vault by name")
    parser.add_argument("--vault-path", default="vault/obsidian", help="Vault path")

    args = parser.parse_args()

    generator = StrategyCodeGenerator()

    if args.from_vault:
        hypothesis = create_hypothesis_from_vault(args.vault_path, args.from_vault)
        if not hypothesis:
            print(f"Hypothesis not found in vault: {args.from_vault}")
            return
    else:
        hypothesis = StrategyHypothesis(
            name=args.name,
            asset_class=args.asset_class,
            entry_logic=args.entry,
            exit_logic=args.exit,
            stop_logic=args.stop,
            sizing_logic=args.sizing,
            timeframe=args.timeframe,
            symbols=[s.strip() for s in args.symbols.split(",")],
            parameters=json.loads(args.params),
            regime_filter=args.regime,
        )

    platforms = [p.strip() for p in args.platforms.split(",")]
    generator.save_strategy(hypothesis, args.output, platforms)

    print(f"\nStrategy {hypothesis.name} generated for platforms: {platforms}")


if __name__ == "__main__":
    asyncio.run(main())