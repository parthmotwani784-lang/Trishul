//+------------------------------------------------------------------+
//| Supertrend_NZDUSD_D1.mqh - Supertrend Strategy for Meta EA       |
//| Auto-generated from Trishul validation pipeline                  |
//+------------------------------------------------------------------+
#property copyright "Trishul Auto-Generated"
#property link      "https://trishul.trading"
#property version   "1.00"
#property strict

#include "..\src\StrategyInterface.mqh"

class CSupertrend_NZDUSD_D1 : public CBaseStrategy
{
private:
    // Parameters
    int m_entryPeriod;
    int m_exitPeriod;
    int m_atrPeriod;
    double m_atrMultSL;
    double m_atrMultTP;
    double m_riskPct;
    int m_adxPeriod;
    double m_adxThreshold;

public:
    CSupertrend_NZDUSD_D1()
    {
        m_entryPeriod = 7;
        m_exitPeriod = 7;
        m_atrPeriod = 10;
        m_atrMultSL = 2.0;
        m_atrMultTP = 2.0;
        m_riskPct = 0.3;
        m_adxPeriod = 10;
        m_adxThreshold = 15.0;
        m_params.name = "Supertrend_NZDUSD_D1";
        m_params.type = "Supertrend";
        m_params.symbol = "NZDUSD";
        m_params.timeframe = PERIOD_D1;
        m_params.risk_per_trade_pct = 0.003;
        m_params.max_drawdown_pct = 0.10;
        m_params.max_daily_loss_pct = 0.03;
        m_params.max_consecutive_losses = 8;
        m_params.regime_filter = "trend";
        m_params.target_dd_pct = 0.10;
        m_params.target_profit_pct = 0.08;
        m_params.min_trading_days = 4;
    }

    virtual bool OnInit(const string& params_json) override
    {
        if(!ParseParams(params_json)) return false;

        m_entryPeriod = GetParamInt("entry_period", 7);
        m_exitPeriod = GetParamInt("exit_period", 7);
        m_atrPeriod = GetParamInt("atr_period", 10);
        m_atrMultSL = GetParam("atr_mult_sl", 2.0);
        m_atrMultTP = GetParam("atr_mult_tp", 2.0);
        m_riskPct = GetParam("risk_pct", 0.3);
        m_adxPeriod = GetParamInt("adx_period", 10);
        m_adxThreshold = GetParam("adx_threshold", 15.0);

        m_params.risk_per_trade_pct = m_riskPct / 100.0;
        m_params.AddParam("entry_period", m_entryPeriod);
        m_params.AddParam("exit_period", m_exitPeriod);
        m_params.AddParam("atr_period", m_atrPeriod);
        m_params.AddParam("atr_mult_sl", m_atrMultSL);
        m_params.AddParam("atr_mult_tp", m_atrMultTP);
        m_params.AddParam("risk_pct", m_riskPct);
        m_params.AddParam("adx_period", m_adxPeriod);
        m_params.AddParam("adx_threshold", m_adxThreshold);

        m_status = STRATEGY_ACTIVE;
        Print(Name(), ": Initialized successfully");
        return true;
    }

    virtual void OnTick() override
    {
        if(m_status != STRATEGY_ACTIVE) return;
        if(!IsTradingSession()) return;
        if(::PositionsTotal() > 0) return;

        string symbol = m_params.symbol;
        ENUM_TIMEFRAMES timeframe = m_params.timeframe;

        double close = iCloseValue(symbol, timeframe, 0);
        double upper = iHighestValue(symbol, timeframe, m_entryPeriod, 1);
        double lower = iLowestValue(symbol, timeframe, m_entryPeriod, 1);
        double atrVal = iATRValue(symbol, timeframe, m_atrPeriod, 0);
        double adxVal = iADXValue(symbol, timeframe, m_adxPeriod, 0);
        double plusDIVal = iPlusDIValue(symbol, timeframe, m_adxPeriod, 0);
        double minusDIVal = iMinusDIValue(symbol, timeframe, m_adxPeriod, 0);

        bool trendUp = (adxVal > m_adxThreshold) && (plusDIVal > minusDIVal);
        bool trendDown = (adxVal > m_adxThreshold) && (minusDIVal > plusDIVal);

        if(close > upper && trendUp)
        {
            double sl = close - atrVal * m_atrMultSL;
            double tp = close + atrVal * m_atrMultTP;
            double lot = CalculateLotSize(close, sl);
            if(lot > 0)
            {
                m_trade.PositionOpen(symbol, ORDER_TYPE_BUY, lot, 0, sl, tp, "Supertrend Long");
                Print("Long entry: ", lot, " lots at ", close, " SL: ", sl, " TP: ", tp);
                m_trades_today++;
            }
        }
        else if(close < lower && trendDown)
        {
            double sl = close + atrVal * m_atrMultSL;
            double tp = close - atrVal * m_atrMultTP;
            double lot = CalculateLotSize(close, sl);
            if(lot > 0)
            {
                m_trade.PositionOpen(symbol, ORDER_TYPE_SELL, lot, 0, sl, tp, "Supertrend Short");
                Print("Short entry: ", lot, " lots at ", close, " SL: ", sl, " TP: ", tp);
                m_trades_today++;
            }
        }
    }

    virtual void OnTrade(const TradeResult& result) override
    {
        double pnl = result.profit + result.commission + result.swap;
        if(pnl >= 0) RecordWin(); else RecordLoss();
        UpdatePeakEquity(AccountInfoDouble(ACCOUNT_EQUITY));
        UpdateDailyPnL(pnl);

        if(CheckKillConditions(AccountInfoDouble(ACCOUNT_EQUITY), AccountInfoDouble(ACCOUNT_BALANCE)))
        {
            SetStatus(STRATEGY_KILLED);
            Print(Name(), ": KILL CONDITION TRIGGERED");
        }
    }

    virtual StrategyParams GetParams() const override { return m_params; }

    virtual string Name() const override { return "Supertrend_NZDUSD_D1"; }

    virtual string Type() const override { return "Supertrend"; }

    virtual ENUM_MARKET_REGIME DetectRegime() override
    {
        string symbol = m_params.symbol;
        ENUM_TIMEFRAMES timeframe = m_params.timeframe;

        double adxVal = iADXValue(symbol, timeframe, m_adxPeriod, 0);
        double plusDIVal = iPlusDIValue(symbol, timeframe, m_adxPeriod, 0);
        double minusDIVal = iMinusDIValue(symbol, timeframe, m_adxPeriod, 0);

        if(adxVal > m_adxThreshold)
            return (plusDIVal > minusDIVal) ? REGIME_TREND_UP : REGIME_TREND_DOWN;
        return REGIME_CHOP;
    }

    virtual bool GetSignal(Signal& signal) override
    {
        if(m_status != STRATEGY_ACTIVE) return false;

        string symbol = m_params.symbol;
        ENUM_TIMEFRAMES timeframe = m_params.timeframe;

        double close = iCloseValue(symbol, timeframe, 0);
        double upper = iHighestValue(symbol, timeframe, m_entryPeriod, 1);
        double lower = iLowestValue(symbol, timeframe, m_entryPeriod, 1);
        double atrVal = iATRValue(symbol, timeframe, m_atrPeriod, 0);
        double adxVal = iADXValue(symbol, timeframe, m_adxPeriod, 0);
        double plusDIVal = iPlusDIValue(symbol, timeframe, m_adxPeriod, 0);
        double minusDIVal = iMinusDIValue(symbol, timeframe, m_adxPeriod, 0);

        bool trendUp = (adxVal > m_adxThreshold) && (plusDIVal > minusDIVal);
        bool trendDown = (adxVal > m_adxThreshold) && (minusDIVal > plusDIVal);

        if(close > upper && trendUp)
        {
            signal.type = SIGNAL_LONG;
            signal.symbol = symbol;
            signal.price = close;
            signal.sl = close - atrVal * m_atrMultSL;
            signal.tp = close + atrVal * m_atrMultTP;
            signal.volume = CalculateLotSize(close, signal.sl);
            signal.risk_pct = m_params.risk_per_trade_pct;
            signal.magic = 100300;
            signal.comment = Name() + "_Long";
            signal.expiry = TimeCurrent() + PeriodSeconds(timeframe) * 3;
            signal.regime = REGIME_TREND_UP;
            signal.confidence = 0.75;
            return true;
        }
        else if(close < lower && trendDown)
        {
            signal.type = SIGNAL_SHORT;
            signal.symbol = symbol;
            signal.price = close;
            signal.sl = close + atrVal * m_atrMultSL;
            signal.tp = close - atrVal * m_atrMultTP;
            signal.volume = CalculateLotSize(close, signal.sl);
            signal.risk_pct = m_params.risk_per_trade_pct;
            signal.magic = 100300;
            signal.comment = Name() + "_Short";
            signal.expiry = TimeCurrent() + PeriodSeconds(timeframe) * 3;
            signal.regime = REGIME_TREND_DOWN;
            signal.confidence = 0.75;
            return true;
        }
        return false;
    }

    virtual bool IsActive() const override { return m_status == STRATEGY_ACTIVE; }

    virtual void Reset() override
    {
        CBaseStrategy::Reset();
        Print(Name(), ": Reset");
    }

private:
    bool IsTradingSession() { return true; }

    double CalculateLotSize(double entry, double sl)
    {
        double riskAmount = AccountInfoDouble(ACCOUNT_BALANCE) * m_riskPct / 100.0;
        double slPoints = MathAbs(entry - sl);
        double tickValue = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_VALUE);
        double point = SymbolInfoDouble(_Symbol, SYMBOL_POINT);

        if(slPoints <= 0 || tickValue <= 0) return 0;

        double lot = riskAmount / (slPoints / point * tickValue);

        double lotStep = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);
        double lotMin = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
        double lotMax = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MAX);

        lot = MathFloor(lot / lotStep) * lotStep;
        lot = MathMax(lot, lotMin);
        lot = MathMin(lot, lotMax);

        return lot;
    }
};

CSupertrend_NZDUSD_D1* CreateSupertrend_NZDUSD_D1() { return new CSupertrend_NZDUSD_D1(); }
