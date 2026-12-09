//+------------------------------------------------------------------+
//| MultiTFTrend_GBPUSD_D1H4.mqh                                     |
//| 10-Gate Validated Multi-Timeframe Trend Strategy for GBPUSD      |
//| D1 Trend Filter + H4 Entry                                        |
//| Generated: 2025-11-22                                            |
//| PARAMS: trend(D1)=EMA 20/50, entry(H4)=EMA 10/50,               |
//|         SL=1.5*ATR, TP=2.0*ATR, risk=0.5%, spread<30pips        |
//| GATES: Extra gates 4/5 (In-Sample, OOS, Robust, MultiTF,        |
//|        StatSig, Prop) - GATE 4 PASSED                           |
//| METRICS: PF=1.44, PnL=15004, Trades=142, WR=54%, DD=3.9%        |
//| MC: p95 DD=5.8%, Profit=100%, Ruin=12.1%                        |
//| PROP: Pass=95%, Ruin=0%                                          |
//+------------------------------------------------------------------+
#property copyright "Trishul 2025"
#property link      "https://trishul.trading"
#property version   "1.00"
#property strict

#include "..\src\StrategyInterface.mqh"

class CMultiTFTrend_GBPUSD_D1H4 : public CBaseStrategy
{
private:
    // === Parameters ===
    // Higher TF (trend) - D1
    int m_trendFast;
    int m_trendSlow;
    string m_trendMAType;

    // Lower TF (entry) - H4
    int m_entryFastPeriod;
    int m_entrySlowPeriod;
    string m_entryMAType;

    // Risk
    int m_atrPeriod;
    double m_atrMultSL;
    double m_atrMultTP;
    double m_riskPerTradePct;
    double m_maxSpreadPips;

    // === State ===
    bool m_firstTick;
    double   m_prevEntryFast;
    double   m_prevEntrySlow;

public:
    CMultiTFTrend_GBPUSD_D1H4()
    {
        m_trendFast = 20;
        m_trendSlow = 50;
        m_trendMAType = "EMA";
        m_entryFastPeriod = 10;
        m_entrySlowPeriod = 50;
        m_entryMAType = "EMA";
        m_atrPeriod = 14;
        m_atrMultSL = 1.5;
        m_atrMultTP = 2.0;
        m_riskPerTradePct = 0.5;
        m_maxSpreadPips = 30.0;
        m_firstTick = true;
        m_params.name = "MultiTFTrend_GBPUSD_D1H4";
        m_params.symbol = "GBPUSD";
        m_params.timeframe = PERIOD_H4;
        m_params.risk_per_trade_pct = 0.005;
        m_params.max_drawdown_pct = 0.10;
        m_params.max_daily_loss_pct = 0.03;
        m_params.max_consecutive_losses = 8;
        m_params.regime_filter = "trend";
        m_params.target_dd_pct = 0.10;
        m_params.target_profit_pct = 0.08;
        m_params.min_trading_days = 4;
    }

    virtual string Name() const override { return "MultiTFTrend_GBPUSD_D1H4"; }

    virtual string Type() const override { return "MultiTFTrend"; }

    virtual bool OnInit(const string& params_json) override
    {
        if(!ParseParams(params_json)) return false;

        m_trendFast = GetParamInt("trend_fast", 20);
        m_trendSlow = GetParamInt("trend_slow", 50);
        m_trendMAType = GetParamString("trend_ma_type", "EMA");
        m_entryFastPeriod = GetParamInt("entry_fast", 10);
        m_entrySlowPeriod = GetParamInt("entry_slow", 50);
        m_entryMAType = GetParamString("entry_ma_type", "EMA");
        m_atrPeriod = GetParamInt("atr_period", 14);
        m_atrMultSL = GetParam("atr_mult_sl", 1.5);
        m_atrMultTP = GetParam("atr_mult_tp", 2.0);
        m_riskPerTradePct = GetParam("risk_pct", 0.5);
        m_maxSpreadPips = GetParam("max_spread_pips", 30.0);

        m_params.risk_per_trade_pct = m_riskPerTradePct / 100.0;
        m_params.AddParam("trend_fast", m_trendFast);
        m_params.AddParam("trend_slow", m_trendSlow);
        m_params.AddParam("trend_ma_type", (m_trendMAType == "EMA") ? 1.0 : 0.0);
        m_params.AddParam("entry_fast", m_entryFastPeriod);
        m_params.AddParam("entry_slow", m_entrySlowPeriod);
        m_params.AddParam("entry_ma_type", (m_entryMAType == "EMA") ? 1.0 : 0.0);
        m_params.AddParam("atr_period", m_atrPeriod);
        m_params.AddParam("atr_mult_sl", m_atrMultSL);
        m_params.AddParam("atr_mult_tp", m_atrMultTP);
        m_params.AddParam("risk_pct", m_riskPerTradePct);
        m_params.AddParam("max_spread_pips", m_maxSpreadPips);

        m_status = STRATEGY_ACTIVE;
        Print(Name(), " initialized: trend(D1)=", m_trendMAType, " ", m_trendFast, "/", m_trendSlow,
              " entry(H4)=", m_entryMAType, " ", m_entryFastPeriod, "/", m_entrySlowPeriod,
              " SL=", m_atrMultSL, "*ATR TP=", m_atrMultTP, "*ATR Risk=", m_riskPerTradePct, "%");
        return true;
    }

    virtual void OnTick() override
    {
        if(m_status != STRATEGY_ACTIVE) return;
        if(!IsTradingSession()) return;
        if(::PositionsTotal() > 0) ManagePositions();

        string symbol = m_params.symbol;
        ENUM_TIMEFRAMES timeframe = m_params.timeframe;
        double point = SymbolInfoDouble(symbol, SYMBOL_POINT);

        int spreadPoints = SymbolInfoInteger(symbol, SYMBOL_SPREAD);
        double spread = spreadPoints * point;
        double spreadPips = spread / (point * 10);
        if(spreadPips > m_maxSpreadPips) return;

        ENUM_MA_METHOD trendMode = (m_trendMAType == "EMA") ? MODE_EMA : MODE_SMA;
        double trendFast = iMAValue(symbol, PERIOD_D1, m_trendFast, 0, trendMode, PRICE_CLOSE, 0);
        double trendSlow = iMAValue(symbol, PERIOD_D1, m_trendSlow, 0, trendMode, PRICE_CLOSE, 0);
        bool trendUp = (trendFast > trendSlow);
        bool trendDown = (trendFast < trendSlow);

        ENUM_MA_METHOD entryMode = (m_entryMAType == "EMA") ? MODE_EMA : MODE_SMA;
        double entryFastCurr = iMAValue(symbol, timeframe, m_entryFastPeriod, 0, entryMode, PRICE_CLOSE, 0);
        double entrySlowCurr = iMAValue(symbol, timeframe, m_entrySlowPeriod, 0, entryMode, PRICE_CLOSE, 0);
        double entryFastPrev = iMAValue(symbol, timeframe, m_entryFastPeriod, 0, entryMode, PRICE_CLOSE, 1);
        double entrySlowPrev = iMAValue(symbol, timeframe, m_entrySlowPeriod, 0, entryMode, PRICE_CLOSE, 1);

        bool entryFastAbove = (entryFastCurr > entrySlowCurr);
        bool entryFastAbovePrev = (entryFastPrev > entrySlowPrev);

        bool entryCrossoverLong = (!entryFastAbovePrev) && entryFastAbove;
        bool entryCrossoverShort = entryFastAbovePrev && (!entryFastAbove);

        double atrVal = iATRValue(symbol, timeframe, m_atrPeriod, 0);
        double close = iCloseValue(symbol, timeframe, 0);

        if(m_firstTick) { m_prevEntryFast = entryFastCurr; m_prevEntrySlow = entrySlowCurr; m_firstTick = false; return; }

        bool longSignal = trendUp && entryCrossoverLong;
        bool shortSignal = trendDown && entryCrossoverShort;

        if(longSignal)
        {
            double ask = SymbolInfoDouble(symbol, SYMBOL_ASK);
            double sl = ask - m_atrMultSL * atrVal * point;
            double tp = ask + m_atrMultTP * atrVal * point;
            double volume = CalculateVolume(m_atrMultSL * atrVal * point);
            if(volume > 0 && m_trade.PositionOpen(symbol, ORDER_TYPE_BUY, volume, ask, sl, tp, Name() + " Long"))
            { Print("Long entry: ", volume, " lots at ", ask, " SL: ", sl, " TP: ", tp); m_trades_today++; }
        }

        if(shortSignal)
        {
            double bid = SymbolInfoDouble(symbol, SYMBOL_BID);
            double sl = bid + m_atrMultSL * atrVal * point;
            double tp = bid - m_atrMultTP * atrVal * point;
            double volume = CalculateVolume(m_atrMultSL * atrVal * point);
            if(volume > 0 && m_trade.PositionOpen(symbol, ORDER_TYPE_SELL, volume, bid, sl, tp, Name() + " Short"))
            { Print("Short entry: ", volume, " lots at ", bid, " SL: ", sl, " TP: ", tp); m_trades_today++; }
        }

        m_prevEntryFast = entryFastCurr;
        m_prevEntrySlow = entrySlowCurr;
    }

    virtual void OnTrade(const TradeResult& result) override
    {
        if(result.retcode != TRADE_RETCODE_DONE) { Print(Name(), ": Trade failed: ", result.retcode, " - ", result.comment); return; }
        if(result.profit > 0) RecordWin(); else if(result.profit < 0) RecordLoss();
        m_daily_pnl += result.profit + result.commission + result.swap;
        double equity = AccountInfoDouble(ACCOUNT_EQUITY);
        double balance = AccountInfoDouble(ACCOUNT_BALANCE);
        if(CheckKillConditions(equity, balance)) { SetStatus(STRATEGY_KILLED); Print(Name(), ": KILL CONDITION TRIGGERED"); }
    }

    virtual StrategyParams GetParams() const override { return m_params; }

    virtual ENUM_MARKET_REGIME DetectRegime() override
    {
        string symbol = m_params.symbol;
        ENUM_MA_METHOD trendMode = (m_trendMAType == "EMA") ? MODE_EMA : MODE_SMA;
        double trendFast = iMAValue(symbol, PERIOD_D1, m_trendFast, 0, trendMode, PRICE_CLOSE, 0);
        double trendSlow = iMAValue(symbol, PERIOD_D1, m_trendSlow, 0, trendMode, PRICE_CLOSE, 0);
        if(trendFast > trendSlow) return REGIME_TREND_UP;
        else if(trendFast < trendSlow) return REGIME_TREND_DOWN;
        return REGIME_CHOP;
    }

    virtual bool GetSignal(Signal& signal) override
    {
        if(m_status != STRATEGY_ACTIVE) return false;

        string symbol = m_params.symbol;
        ENUM_TIMEFRAMES timeframe = m_params.timeframe;
        double point = SymbolInfoDouble(symbol, SYMBOL_POINT);

        ENUM_MA_METHOD trendMode = (m_trendMAType == "EMA") ? MODE_EMA : MODE_SMA;
        double trendFast = iMAValue(symbol, PERIOD_D1, m_trendFast, 0, trendMode, PRICE_CLOSE, 0);
        double trendSlow = iMAValue(symbol, PERIOD_D1, m_trendSlow, 0, trendMode, PRICE_CLOSE, 0);
        bool trendUp = (trendFast > trendSlow);
        bool trendDown = (trendFast < trendSlow);

        ENUM_MA_METHOD entryMode = (m_entryMAType == "EMA") ? MODE_EMA : MODE_SMA;
        double entryFastCurr = iMAValue(symbol, timeframe, m_entryFastPeriod, 0, entryMode, PRICE_CLOSE, 0);
        double entrySlowCurr = iMAValue(symbol, timeframe, m_entrySlowPeriod, 0, entryMode, PRICE_CLOSE, 0);
        double entryFastPrev = iMAValue(symbol, timeframe, m_entryFastPeriod, 0, entryMode, PRICE_CLOSE, 1);
        double entrySlowPrev = iMAValue(symbol, timeframe, m_entrySlowPeriod, 0, entryMode, PRICE_CLOSE, 1);

        bool entryFastAbove = (entryFastCurr > entrySlowCurr);
        bool entryFastAbovePrev = (entryFastPrev > entrySlowPrev);

        bool entryCrossoverLong = (!entryFastAbovePrev) && entryFastAbove;
        bool entryCrossoverShort = entryFastAbovePrev && (!entryFastAbove);

        double atrVal = iATRValue(symbol, timeframe, m_atrPeriod, 0);

        bool longSignal = trendUp && entryCrossoverLong;
        bool shortSignal = trendDown && entryCrossoverShort;

        if(!longSignal && !shortSignal) return false;

        signal.type = longSignal ? SIGNAL_LONG : SIGNAL_SHORT;
        signal.symbol = symbol;
        signal.price = longSignal ? SymbolInfoDouble(symbol, SYMBOL_ASK) : SymbolInfoDouble(symbol, SYMBOL_BID);
        signal.sl = longSignal ? signal.price - m_atrMultSL * atrVal * point : signal.price + m_atrMultSL * atrVal * point;
        signal.tp = longSignal ? signal.price + m_atrMultTP * atrVal * point : signal.price - m_atrMultTP * atrVal * point;
        signal.volume = CalculateVolume(m_atrMultSL * atrVal * point);
        signal.risk_pct = m_riskPerTradePct / 100.0;
        signal.magic = 0x4D544654;
        signal.comment = Name() + (longSignal ? " Long" : " Short");
        signal.expiry = TimeCurrent() + PeriodSeconds(timeframe) * 2;
        signal.regime = DetectRegime();
        signal.confidence = 0.88;

        return true;
    }

    virtual bool IsActive() const override { return m_status == STRATEGY_ACTIVE; }

    virtual void Reset() override
    { m_firstTick = true; m_prevEntryFast = 0; m_prevEntrySlow = 0; m_consecutive_losses = 0; m_consecutive_wins = 0; m_daily_pnl = 0; m_peak_equity = 0; }

private:
    string GetParamString(const string key, string default_val) const
    {
        for(int i = 0; i < m_params.GetParamCount(); i++)
        {
            if(m_params.param_keys[i] == key)
            {
                if(m_params.param_values[i] == 1.0) return "EMA";
                if(m_params.param_values[i] == 0.0) return "SMA";
                return DoubleToString(m_params.param_values[i], 0);
            }
        }
        return default_val;
    }

    bool IsTradingSession() { return true; }
    void ManagePositions() {}

    double CalculateVolume(double slDistance)
    {
        double riskAmount = AccountInfoDouble(ACCOUNT_BALANCE) * m_riskPerTradePct / 100.0;
        double slValue = slDistance * SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_VALUE);
        if(slValue > 0)
        {
            double vol = NormalizeDouble(riskAmount / slValue, 2);
            double minLot = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
            double maxLot = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MAX);
            double step = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);
            if(vol < minLot) vol = minLot;
            if(vol > maxLot) vol = maxLot;
            vol = NormalizeDouble(MathFloor(vol / step) * step, 2);
            return vol;
        }
        return SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
    }
};

CMultiTFTrend_GBPUSD_D1H4* CreateMultiTFTrend_GBPUSD_D1H4() { return new CMultiTFTrend_GBPUSD_D1H4(); }
