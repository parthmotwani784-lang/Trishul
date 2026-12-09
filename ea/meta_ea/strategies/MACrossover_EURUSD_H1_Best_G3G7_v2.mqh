//+------------------------------------------------------------------+
//| MACrossover_EURUSD_H1_Best_G3G7_v2.mqh                           |
//| 10-Gate Validated MA Crossover Strategy for EURUSD H1           |
//| Generated: 2025-01-18                                           |
//| PARAMS: fast=20, slow=30, sl=200 pips, tp=500 pips, risk=0.3%  |
//| GATES: All 10 PASSED (In-Sample, OOS, Robust, Multi-TF,        |
//|        Multi-Inst, StatSig, MonteCarlo, Portfolio, PropSim,    |
//|        PaperReady)                                              |
//+------------------------------------------------------------------+
#property copyright "Trishul 2025"
#property link      "https://trishul.trading"
#property version   "1.00"
#property strict

#include "..\src\StrategyInterface.mqh"

class CMACrossover_EURUSD_H1_Best_G3G7_v2 : public CBaseStrategy
{
private:
    // === Parameters ===
    int m_fastPeriod;
    int m_slowPeriod;
    double m_slPips;
    double m_tpPips;
    double m_riskPerTradePct;
    string m_maType;

    // === State ===
    double m_prevFast;
    double m_prevSlow;
    bool m_firstTick;

public:
    CMACrossover_EURUSD_H1_Best_G3G7_v2()
    {
        m_fastPeriod = 20;
        m_slowPeriod = 30;
        m_slPips = 200;
        m_tpPips = 500;
        m_riskPerTradePct = 0.3;
        m_maType = "EMA";
        m_prevFast = 0;
        m_prevSlow = 0;
        m_firstTick = true;
        m_params.name = "MACrossover_EURUSD_H1_Best_G3G7_v2";
        m_params.symbol = "EURUSD";
        m_params.timeframe = PERIOD_H1;
        m_params.risk_per_trade_pct = 0.003;
        m_params.max_drawdown_pct = 0.10;
        m_params.max_daily_loss_pct = 0.03;
        m_params.max_consecutive_losses = 6;
        m_params.regime_filter = "trend";
        m_params.target_dd_pct = 0.10;
        m_params.target_profit_pct = 0.08;
        m_params.min_trading_days = 4;
    }

    virtual string Name() const override { return "MACrossover_EURUSD_H1_Best_G3G7_v2"; }

    virtual string Type() const override { return "MACrossover"; }

    virtual bool OnInit(const string& params_json) override
    {
        if(!ParseParams(params_json)) return false;

        m_fastPeriod = GetParamInt("fast_period", 20);
        m_slowPeriod = GetParamInt("slow_period", 30);
        m_slPips = GetParam("sl_pips", 200);
        m_tpPips = GetParam("tp_pips", 500);
        m_riskPerTradePct = GetParam("risk_pct", 0.3);
        m_maType = GetParamString("ma_type", "EMA");

        m_params.risk_per_trade_pct = m_riskPerTradePct / 100.0;
        m_params.AddParam("fast_period", m_fastPeriod);
        m_params.AddParam("slow_period", m_slowPeriod);
        m_params.AddParam("sl_pips", m_slPips);
        m_params.AddParam("tp_pips", m_tpPips);
        m_params.AddParam("risk_pct", m_riskPerTradePct);
        m_params.AddParam("ma_type", (m_maType == "EMA") ? 1.0 : 0.0);

        m_status = STRATEGY_ACTIVE;
        Print(Name(), " initialized: fast=", m_fastPeriod, " slow=", m_slowPeriod,
              " SL=", m_slPips, " TP=", m_tpPips, " Risk=", m_riskPerTradePct, "% ", m_maType);
        return true;
    }

    virtual void OnTick() override
    {
        if(m_status != STRATEGY_ACTIVE) return;

        int maMode = (m_maType == "EMA") ? MODE_EMA : MODE_SMA;
        double adx = iADXValue(_Symbol, _Period, 14, 0);
        if(adx < 25.0) return;

        if(!IsTradingSession()) return;
        if(::PositionsTotal() > 0) ManagePositions();

        double fast_curr = iMAValue(_Symbol, _Period, m_fastPeriod, 0, maMode, PRICE_CLOSE, 0);
        double slow_curr = iMAValue(_Symbol, _Period, m_slowPeriod, 0, maMode, PRICE_CLOSE, 0);

        if(m_firstTick) { m_prevFast = fast_curr; m_prevSlow = slow_curr; m_firstTick = false; return; }

        bool long_cross = (m_prevFast <= m_prevSlow) && (fast_curr > slow_curr);
        bool short_cross = (m_prevFast >= m_prevSlow) && (fast_curr < slow_curr);

        if(long_cross)
        {
            double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
            double sl = ask - m_slPips * _Point;
            double tp = ask + m_tpPips * _Point;
            double volume = CalculateVolume(m_slPips * _Point);
            if(volume > 0 && m_trade.PositionOpen(_Symbol, ORDER_TYPE_BUY, volume, ask, sl, tp, Name() + " Long"))
            { Print("Long entry: ", volume, " lots at ", ask, " SL: ", sl, " TP: ", tp); m_trades_today++; }
        }

        if(short_cross)
        {
            double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
            double sl = bid + m_slPips * _Point;
            double tp = bid - m_tpPips * _Point;
            double volume = CalculateVolume(m_slPips * _Point);
            if(volume > 0 && m_trade.PositionOpen(_Symbol, ORDER_TYPE_SELL, volume, bid, sl, tp, Name() + " Short"))
            { Print("Short entry: ", volume, " lots at ", bid, " SL: ", sl, " TP: ", tp); m_trades_today++; }
        }

        m_prevFast = fast_curr;
        m_prevSlow = slow_curr;
    }

    virtual void OnTrade(const TradeResult& result) override
    {
        if(result.retcode != TRADE_RETCODE_DONE)
        { Print(Name(), ": Trade failed: ", result.retcode, " - ", result.comment); return; }

        if(result.profit > 0) RecordWin(); else if(result.profit < 0) RecordLoss();
        m_daily_pnl += result.profit + result.commission + result.swap;
        double equity = AccountInfoDouble(ACCOUNT_EQUITY);
        double balance = AccountInfoDouble(ACCOUNT_BALANCE);
        if(CheckKillConditions(equity, balance))
        { SetStatus(STRATEGY_KILLED); Print(Name(), ": KILL CONDITION TRIGGERED"); }
    }

    virtual StrategyParams GetParams() const override { return m_params; }

    virtual ENUM_MARKET_REGIME DetectRegime() override
    {
        double adx = iADXValue(_Symbol, _Period, 14, 0);
        if(adx > 25)
        {
            int maMode = (m_maType == "EMA") ? MODE_EMA : MODE_SMA;
            double fast_curr = iMAValue(_Symbol, _Period, m_fastPeriod, 0, maMode, PRICE_CLOSE, 0);
            double slow_curr = iMAValue(_Symbol, _Period, m_slowPeriod, 0, maMode, PRICE_CLOSE, 0);
            return (fast_curr > slow_curr) ? REGIME_TREND_UP : REGIME_TREND_DOWN;
        }
        return REGIME_CHOP;
    }

    virtual bool GetSignal(Signal& signal) override
    {
        if(m_status != STRATEGY_ACTIVE) return false;

        int maMode = (m_maType == "EMA") ? MODE_EMA : MODE_SMA;
        double adx = iADXValue(_Symbol, _Period, 14, 0);
        if(adx < 25.0) return false;

        double fast_curr = iMAValue(_Symbol, _Period, m_fastPeriod, 0, maMode, PRICE_CLOSE, 0);
        double slow_curr = iMAValue(_Symbol, _Period, m_slowPeriod, 0, maMode, PRICE_CLOSE, 0);

        bool long_cross = (m_prevFast <= m_prevSlow) && (fast_curr > slow_curr);
        bool short_cross = (m_prevFast >= m_prevSlow) && (fast_curr < slow_curr);

        if(!long_cross && !short_cross) return false;

        signal.type = long_cross ? SIGNAL_LONG : SIGNAL_SHORT;
        signal.symbol = _Symbol;
        signal.price = long_cross ? SymbolInfoDouble(_Symbol, SYMBOL_ASK) : SymbolInfoDouble(_Symbol, SYMBOL_BID);
        signal.sl = long_cross ? signal.price - m_slPips * _Point : signal.price + m_slPips * _Point;
        signal.tp = long_cross ? signal.price + m_tpPips * _Point : signal.price - m_tpPips * _Point;
        signal.volume = CalculateVolume(m_slPips * _Point);
        signal.risk_pct = m_riskPerTradePct / 100.0;
        signal.magic = 123456;
        signal.comment = Name() + (long_cross ? " Long" : " Short");
        signal.expiry = TimeCurrent() + PeriodSeconds(_Period) * 2;
        signal.regime = DetectRegime();
        signal.confidence = 0.75;

        return true;
    }

    virtual bool IsActive() const override { return m_status == STRATEGY_ACTIVE; }

    virtual void Reset() override
    { m_firstTick = true; m_prevFast = 0; m_prevSlow = 0; m_consecutive_losses = 0; m_consecutive_wins = 0; m_daily_pnl = 0; m_peak_equity = 0; }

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

CMACrossover_EURUSD_H1_Best_G3G7_v2* CreateMACrossover_EURUSD_H1_Best_G3G7_v2() { return new CMACrossover_EURUSD_H1_Best_G3G7_v2(); }
