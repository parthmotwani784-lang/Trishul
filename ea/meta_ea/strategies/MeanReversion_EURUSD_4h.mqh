//+------------------------------------------------------------------+
//|                                         MeanReversion_EURUSD_4h.mqh |
//|                         Trishul Meta EA                          |
//|                                                                  |
//|  Mean Reversion Strategy for EURUSD on 4h timeframe              |
//|  Implements IStrategy interface                                  |
//+------------------------------------------------------------------+
#property copyright "Trishul 2024"
#property link      "https://github.com/trishul"
#property version   "1.00"
#property strict

#ifndef MEANREVERSION_EURUSD_4H_MQH
#define MEANREVERSION_EURUSD_4H_MQH

#include "..\src\StrategyInterface.mqh"

//--- Mean Reversion Strategy Class
class CMeanReversion_EURUSD_4h : public CBaseStrategy
{
private:
    // Parameters
    int m_bbPeriod;
    double m_bbDeviation;
    int m_rsiPeriod;
    int m_rsiOverbought;
    int m_rsiOversold;
    int m_atrPeriod;
    double m_atrMultSL;
    double m_atrMultTP;
    int m_adxPeriod;
    double m_adxMax;

    // State
    double   m_bbUpper;
    double   m_bbLower;
    double   m_bbMiddle;
    datetime m_lastSignalTime;
    int m_signalCooldownBars;
    double   m_rsiVal;
    Signal   m_currentSignal;
    bool m_hasSignal;
    bool m_firstTick;

public:
    //--- Constructor
    CMeanReversion_EURUSD_4h()
    {
        m_bbPeriod = 20;
        m_bbDeviation = 2.0;
        m_rsiPeriod = 14;
        m_rsiOverbought = 70;
        m_rsiOversold = 30;
        m_atrPeriod = 14;
        m_atrMultSL = 1.5;
        m_atrMultTP = 1.0;
        m_adxPeriod = 14;
        m_adxMax = 25.0;
        m_signalCooldownBars = 2;
        m_hasSignal = false;
        m_firstTick = true;
        m_params.name = "MeanReversion_EURUSD_4h";
        m_params.symbol = "EURUSD";
        m_params.timeframe = PERIOD_H4;
        m_params.risk_per_trade_pct = 0.003;
        m_params.max_drawdown_pct = 0.10;
        m_params.max_daily_loss_pct = 0.03;
        m_params.max_consecutive_losses = 8;
        m_params.regime_filter = "chop";
        m_params.target_dd_pct = 0.10;
        m_params.target_profit_pct = 0.08;
        m_params.min_trading_days = 4;
    }

    //--- Name
    virtual string Name() const override
    {
        return "MeanReversion_EURUSD_4h";
    }

    virtual string Type() const override
    {
        return "MeanReversion";
    }

    //--- Initialize
    virtual bool OnInit(const string& params_json) override
    {
        if(!ParseParams(params_json)) return false;

        m_bbPeriod = GetParamInt("bb_period", 20);
        m_bbDeviation = GetParam("bb_deviation", 2.0);
        m_rsiPeriod = GetParamInt("rsi_period", 14);
        m_rsiOverbought = GetParamInt("rsi_overbought", 70);
        m_rsiOversold = GetParamInt("rsi_oversold", 30);
        m_atrPeriod = GetParamInt("atr_period", 14);
        m_atrMultSL = GetParam("atr_mult_sl", 1.5);
        m_atrMultTP = GetParam("atr_mult_tp", 1.0);
        m_adxPeriod = GetParamInt("adx_period", 14);
        m_adxMax = GetParam("adx_max", 25.0);

        m_params.risk_per_trade_pct = GetParam("risk_per_trade_pct", 0.003);
        m_params.max_drawdown_pct = GetParam("max_drawdown_pct", 0.10);
        m_params.max_daily_loss_pct = GetParam("max_daily_loss_pct", 0.03);
        m_params.max_consecutive_losses = GetParamInt("max_consecutive_losses", 8);

        m_params.AddParam("bb_period", m_bbPeriod);
        m_params.AddParam("bb_deviation", m_bbDeviation);
        m_params.AddParam("rsi_period", m_rsiPeriod);
        m_params.AddParam("rsi_overbought", m_rsiOverbought);
        m_params.AddParam("rsi_oversold", m_rsiOversold);
        m_params.AddParam("atr_period", m_atrPeriod);
        m_params.AddParam("atr_mult_sl", m_atrMultSL);
        m_params.AddParam("atr_mult_tp", m_atrMultTP);
        m_params.AddParam("adx_period", m_adxPeriod);
        m_params.AddParam("adx_max", m_adxMax);

        m_status = STRATEGY_ACTIVE;
        m_peak_equity = AccountInfoDouble(ACCOUNT_EQUITY);

        Print(Name(), ": Initialized successfully");
        Print("  Bollinger Bands: ", m_bbPeriod, " dev: ", m_bbDeviation);
        Print("  RSI: ", m_rsiPeriod, " OB: ", m_rsiOverbought, " OS: ", m_rsiOversold);
        Print("  ATR: ", m_atrPeriod, " SL mult: ", m_atrMultSL, " TP mult: ", m_atrMultTP);
        Print("  ADX max: ", m_adxMax, " (avoid trends)");
        Print("  Risk: ", m_params.risk_per_trade_pct * 100, "%");

        return true;
    }

    //--- OnTick - Main logic
    virtual void OnTick() override
    {
        if(m_status != STRATEGY_ACTIVE) return;
        if(!IsTradingSession()) return;
        if(m_trades_today >= 5) return;  // max 5 trades per day (hardcoded)

        // Check signal cooldown
        if(m_lastSignalTime > 0)
        {
            int barsSince = iBarShift(_Symbol, _Period, m_lastSignalTime);
            if(barsSince < m_signalCooldownBars) return;
        }

        // Check regime filter (must be chop/range)
        ENUM_MARKET_REGIME regime = DetectRegime();
        if(!(regime == REGIME_CHOP || m_params.regime_filter == "any")) return;

        // Generate signals
        double closePrice = iCloseValue(_Symbol, _Period, 0);
        double mid = iMAValue(_Symbol, _Period, m_bbPeriod, 0, MODE_SMA, PRICE_CLOSE, 0);
        double std = iStdDevValue(_Symbol, _Period, m_bbPeriod, 0, MODE_SMA, PRICE_CLOSE, 0);
        double upper = mid + m_bbDeviation * std;
        double lower = mid - m_bbDeviation * std;

        m_rsiVal = iRSIValue(_Symbol, _Period, m_rsiPeriod, PRICE_CLOSE, 0);

        double atrVal = iATRValue(_Symbol, _Period, m_atrPeriod, 0);

        if(atrVal <= 0) return;

        if(m_firstTick) { m_firstTick = false; return; }

        // Long: Price touches lower BB + RSI oversold
        if(closePrice <= lower && m_rsiVal < m_rsiOversold)
        {
            CreateLongSignal(closePrice, atrVal, mid);
            return;
        }

        // Short: Price touches upper BB + RSI overbought
        if(closePrice >= upper && m_rsiVal > m_rsiOverbought)
        {
            CreateShortSignal(closePrice, atrVal, mid);
            return;
        }
    }

    //--- OnTrade
    virtual void OnTrade(const TradeResult& result) override
    {
        double pnl = result.profit + result.commission + result.swap;

        if(pnl >= 0)
            RecordWin();
        else
            RecordLoss();

        double equity = AccountInfoDouble(ACCOUNT_EQUITY);
        UpdatePeakEquity(equity);
        UpdateDailyPnL(pnl);

        if(CheckKillConditions(equity, AccountInfoDouble(ACCOUNT_BALANCE)))
        {
            SetStatus(STRATEGY_KILLED);
            Print(Name(), ": KILL CONDITION TRIGGERED");
        }
    }

    //--- GetParams
    virtual StrategyParams GetParams() const override
    {
        return m_params;
    }

    //--- DetectRegime
    virtual ENUM_MARKET_REGIME DetectRegime() override
    {
        double adx = iADXValue(_Symbol, _Period, m_adxPeriod, 0);
        double plusDI = iPlusDIValue(_Symbol, _Period, m_adxPeriod, 0);
        double minusDI = iMinusDIValue(_Symbol, _Period, m_adxPeriod, 0);

        if(adx < m_adxMax)
            return REGIME_CHOP;
        else if(plusDI > minusDI)
            return REGIME_TREND_UP;
        else
            return REGIME_TREND_DOWN;
    }

    //--- GetSignal
    virtual bool GetSignal(Signal& signal) override
    {
        if(m_hasSignal)
        {
            signal = m_currentSignal;
            m_hasSignal = false;
            return true;
        }
        return false;
    }

    //--- Reset
    virtual void Reset() override
    {
        CBaseStrategy::Reset();
        m_hasSignal = false;
        m_lastSignalTime = 0;
        m_bbUpper = m_bbLower = m_bbMiddle = 0;
        m_firstTick = true;
        Print(Name(), ": Reset");
    }

private:
    //--- Create long signal
    void CreateLongSignal(double price, double atrVal, double mid)
    {
        m_currentSignal.type = SIGNAL_LONG;
        m_currentSignal.symbol = _Symbol;
        m_currentSignal.price = price;
        m_currentSignal.sl = price - atrVal * m_atrMultSL * _Point;
        m_currentSignal.tp = mid;
        m_currentSignal.volume = CalculateVolume(atrVal * m_atrMultSL * _Point);
        m_currentSignal.risk_pct = m_params.risk_per_trade_pct;
        m_currentSignal.magic = 100200;
        m_currentSignal.comment = Name() + "_Long";
        m_currentSignal.expiry = TimeCurrent() + PeriodSeconds(_Period) * 3;
        m_currentSignal.regime = REGIME_CHOP;
        m_currentSignal.confidence = 0.7;

        m_hasSignal = true;
        m_lastSignalTime = iTime(_Symbol, _Period, 0);

        Print(Name(), ": LONG signal at ", DoubleToString(price, 5)
            , " SL: ", DoubleToString(m_currentSignal.sl, 5)
            , " TP: ", DoubleToString(m_currentSignal.tp, 5)
            , " RSI: ", DoubleToString(m_rsiVal, 1));
    }

    //--- Create short signal
    void CreateShortSignal(double price, double atrVal, double mid)
    {
        m_currentSignal.type = SIGNAL_SHORT;
        m_currentSignal.symbol = _Symbol;
        m_currentSignal.price = price;
        m_currentSignal.sl = price + atrVal * m_atrMultSL * _Point;
        m_currentSignal.tp = mid;
        m_currentSignal.volume = CalculateVolume(atrVal * m_atrMultSL * _Point);
        m_currentSignal.risk_pct = m_params.risk_per_trade_pct;
        m_currentSignal.magic = 100200;
        m_currentSignal.comment = Name() + "_Short";
        m_currentSignal.expiry = TimeCurrent() + PeriodSeconds(_Period) * 3;
        m_currentSignal.regime = REGIME_CHOP;
        m_currentSignal.confidence = 0.7;

        m_hasSignal = true;
        m_lastSignalTime = iTime(_Symbol, _Period, 0);

        Print(Name(), ": SHORT signal at ", DoubleToString(price, 5)
            , " SL: ", DoubleToString(m_currentSignal.sl, 5)
            , " TP: ", DoubleToString(m_currentSignal.tp, 5)
            , " RSI: ", DoubleToString(m_rsiVal, 1));
    }

    bool IsTradingSession() { return true; }

    double CalculateVolume(double slDistance)
    {
        double riskAmount = AccountInfoDouble(ACCOUNT_BALANCE) * m_params.risk_per_trade_pct * 100.0;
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

//--- Factory function (global scope)
CMeanReversion_EURUSD_4h* CreateMeanReversion_EURUSD_4h()
{
    return new CMeanReversion_EURUSD_4h();
}

#endif // MEANREVERSION_EURUSD_4H_MQH
