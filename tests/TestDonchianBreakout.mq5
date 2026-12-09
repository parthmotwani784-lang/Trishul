//+------------------------------------------------------------------+
//| TestDonchianBreakout.mq5 — Auto-generated MQL5 strategy           |
//| Generated: 2026-11-15T03:48:24.401473                                       |
//| Hypothesis: TestDonchianBreakout                                |
//| Implements IStrategy interface for Meta EA                      |
//+------------------------------------------------------------------+
#property copyright "Trishul Auto-Generated"
#property link      "https://trishul.trading"
#property version   "1.00"
#property strict

#include <Trade\Trade.mqh>
#include <Indicators\Indicators.mqh>

// Interface implementation
#include "..\src\StrategyInterface.mqh"

class TestDonchianBreakout : public IStrategy
{
private:
    // === Indicators ===

    iATR* m_atr;

    iHighest* m_donchianHigh;

    iLowest* m_donchianLow;

    iADX* m_adx;


    CTrade m_trade;

    // === Parameters ===

    int m_EntryPeriod = 20;

    int m_ExitPeriod = 10;

    int m_AtrPeriod = 14;

    double m_AtrMultiplier = 1.5;


public:
    TestDonchianBreakout()
    {
        m_trade.SetExpertMagicNumber(123456);
    }

    ~TestDonchianBreakout()
    {

        delete m_atr;

        delete m_donchianHigh;

        delete m_donchianLow;

        delete m_adx;

    }

    // IStrategy interface
    virtual bool OnInit(const string& params) override
    {
        // Parse parameters from JSON string
        if(!ParseParams(params))
            return false;

        // Initialize indicators

        m_atr = new iATR(_Symbol, _Period, m_AtrPeriod);
        if(!m_atr.Create(_Symbol, _Period))
            return false;

        m_donchianHigh = new iHighest(_Symbol, _Period, MODE_HIGH, m_EntryPeriod, 0);
        if(!m_donchianHigh.Create(_Symbol, _Period))
            return false;

        m_donchianLow = new iLowest(_Symbol, _Period, MODE_LOW, m_EntryPeriod, 0);
        if(!m_donchianLow.Create(_Symbol, _Period))
            return false;

        m_adx = new iADX(_Symbol, _Period, m_AdxPeriod);
        if(!m_adx.Create(_Symbol, _Period))
            return false;


        return true;
    }

    virtual void OnTick() override
    {
        // Wait for indicators to be ready

        if(!m_atr.IsReady())
            return;

        if(!m_donchianHigh.IsReady())
            return;

        if(!m_donchianLow.IsReady())
            return;

        if(!m_adx.IsReady())
            return;


        // Regime filter

        if(!(m_adx.Main(0) > 25))
            return;


        // Session filter
        if(!IsTradingSession())
            return;

        // Position management
        if(m_trade.PositionsTotal() > 0)
            ManagePositions();

        // === ENTRY LOGIC ===
        // Price breaks 20-period Donchian channel high/low

        // Long entry
        if(Close[1] > m_donchianHigh.Main(1))
        {
            double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
            double sl = ask - m_atr.Main(0) * m_AtrMultiplier;
            double tp = ask + m_atr.Main(0) * m_AtrMultiplier * 2;
            double volume = CalculateVolume();

            if(m_trade.PositionOpen(_Symbol, ORDER_TYPE_BUY, volume,
                ask, sl, tp, "TestDonchianBreakout Long"))
            {
                Print("Long entry: ", volume, " lots at ", ask, " SL: ", sl, " TP: ", tp);
            }
        }

        // Short entry
        if(Close[1] < m_donchianLow.Main(1))
        {
            double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
            double sl = bid + m_atr.Main(0) * m_AtrMultiplier;
            double tp = bid - m_atr.Main(0) * m_AtrMultiplier * 2;
            double volume = CalculateVolume();

            if(m_trade.PositionOpen(_Symbol, ORDER_TYPE_SELL, volume,
                bid, sl, tp, "TestDonchianBreakout Short"))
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

        params.EntryPeriod = m_EntryPeriod;

        params.ExitPeriod = m_ExitPeriod;

        params.AtrPeriod = m_AtrPeriod;

        params.AtrMultiplier = m_AtrMultiplier;

        return params;
    }

    virtual string Name() const override
    {
        return "TestDonchianBreakout";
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

        // Trailing stop logic
        for(int i = m_trade.PositionsTotal() - 1; i >= 0; i--)
        {
            ulong ticket = m_trade.GetPositionTicket(i);
            if(m_trade.PositionSelectByTicket(ticket))
            {
                if(m_trade.PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY)
                {
                    double trailPrice = SymbolInfoDouble(_Symbol, SYMBOL_BID) - m_atr.Main(0) * m_AtrMultiplier;
                    m_trade.PositionModify(ticket, trailPrice, m_trade.PositionGetDouble(POSITION_TP));
                }
                else if(m_trade.PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_SELL)
                {
                    double trailPrice = SymbolInfoDouble(_Symbol, SYMBOL_ASK) + m_atr.Main(0) * m_AtrMultiplier;
                    m_trade.PositionModify(ticket, trailPrice, m_trade.PositionGetDouble(POSITION_TP));
                }
            }
        }

    }

    double CalculateVolume()
    {
        // Risk-based position sizing
        double riskAmount = AccountInfoDouble(ACCOUNT_BALANCE) * m_RiskPerTradePct / 100.0;
        double slPoints = m_atr.Main(0) * m_AtrMultiplier;  // Distance in price points
        double slValue = slPoints * SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_VALUE);

        if(slValue > 0)
            return NormalizeDouble(riskAmount / slValue, 2);

        return 0.01;
    }
};