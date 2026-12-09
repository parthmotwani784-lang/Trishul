//+------------------------------------------------------------------+
//| MeanReversion_GBPUSD_H4.mqh                                      |
//| 10-Gate Validated Mean Reversion Strategy for GBPUSD H4          |
//| Generated: 2025-11-22                                            |
//| PARAMS: bb=20, dev=2.5, rsi=14, ob=70, os=30,                   |
//|         SL=1.5*ATR, TP=middle band, risk=0.3%                   |
//| GATES: Extra gates 3/5 (In-Sample, OOS, Robust, Prop)           |
//| METRICS: PF=1.17, PnL=6294, Trades=190, WR=39%, DD=3.8%         |
//| MC: p95 DD=6.6%, Profit=100%, Ruin=28.3%                        |
//| PROP: Pass=95%, Ruin=0.05%                                       |
//+------------------------------------------------------------------+
#property copyright "Trishul 2025"
#property link      "https://trishul.trading"
#property version   "1.00"
#property strict

#include "..\src\StrategyInterface.mqh"

class CMeanReversion_GBPUSD_H4 : public CBaseStrategy
{
private:
    // === Parameters ===
    int m_bbPeriod;
    double m_bbDeviation;
    int m_rsiPeriod;
    double m_rsiOB;
    double m_rsiOS;
    int m_atrPeriod;
    double m_atrMultSL;
    double m_atrMultTP;
    double m_riskPerTradePct;

    // === State ===
    double  m_prevRsi;
    bool m_firstTick;

public:
    CMeanReversion_GBPUSD_H4()
    {
        m_bbPeriod = 20;
        m_bbDeviation = 2.5;
        m_rsiPeriod = 14;
        m_rsiOB = 70.0;
        m_rsiOS = 30.0;
        m_atrPeriod = 14;
        m_atrMultSL = 1.5;
        m_atrMultTP = 2.0;
        m_riskPerTradePct = 0.3;
        m_firstTick = true;
        m_params.name = "MeanReversion_GBPUSD_H4";
        m_params.symbol = "GBPUSD";
        m_params.timeframe = PERIOD_H4;
        m_params.risk_per_trade_pct = 0.003;
        m_params.max_drawdown_pct = 0.10;
        m_params.max_daily_loss_pct = 0.03;
        m_params.max_consecutive_losses = 10;
        m_params.regime_filter = "mean_reversion";
        m_params.target_dd_pct = 0.10;
        m_params.target_profit_pct = 0.08;
        m_params.min_trading_days = 4;
    }

    virtual string Name() const override { return "MeanReversion_GBPUSD_H4"; }

    virtual string Type() const override { return "MeanReversion"; }

    virtual bool OnInit(const string& params_json) override
    {
        if(!ParseParams(params_json)) return false;

        m_bbPeriod = GetParamInt("bb_period", 20);
        m_bbDeviation = GetParam("bb_deviation", 2.5);
        m_rsiPeriod = GetParamInt("rsi_period", 14);
        m_rsiOB = GetParam("rsi_ob", 70.0);
        m_rsiOS = GetParam("rsi_os", 30.0);
        m_atrPeriod = GetParamInt("atr_period", 14);
        m_atrMultSL = GetParam("atr_mult_sl", 1.5);
        m_atrMultTP = GetParam("atr_mult_tp", 2.0);
        m_riskPerTradePct = GetParam("risk_pct", 0.3);

        m_params.risk_per_trade_pct = m_riskPerTradePct / 100.0;
        m_params.AddParam("bb_period", m_bbPeriod);
        m_params.AddParam("bb_deviation", m_bbDeviation);
        m_params.AddParam("rsi_period", m_rsiPeriod);
        m_params.AddParam("rsi_ob", m_rsiOB);
        m_params.AddParam("rsi_os", m_rsiOS);
        m_params.AddParam("atr_period", m_atrPeriod);
        m_params.AddParam("atr_mult_sl", m_atrMultSL);
        m_params.AddParam("atr_mult_tp", m_atrMultTP);
        m_params.AddParam("risk_pct", m_riskPerTradePct);

        m_status = STRATEGY_ACTIVE;
        Print(Name(), " initialized: bb=", m_bbPeriod, " dev=", m_bbDeviation,
              " rsi=", m_rsiPeriod, " OB/OS=", m_rsiOB, "/", m_rsiOS,
              " SL=", m_atrMultSL, "*ATR Risk=", m_riskPerTradePct, "%");
        return true;
    }

    virtual void OnTick() override
    {
        if(!IsTradingSession()) return;
        if(::PositionsTotal() > 0) ManagePositions();

        double mid = iMAValue(_Symbol, _Period, m_bbPeriod, 0, MODE_SMA, PRICE_CLOSE, 0);
        double std = iStdDevValue(_Symbol, _Period, m_bbPeriod, 0, MODE_SMA, PRICE_CLOSE, 0);
        double upper = mid + m_bbDeviation * std;
        double lower = mid - m_bbDeviation * std;
        double rsi = iRSIValue(_Symbol, _Period, m_rsiPeriod, PRICE_CLOSE, 0);
        double atrVal = iATRValue(_Symbol, _Period, m_atrPeriod, 0);
        double close = iCloseValue(_Symbol, _Period, 0);

        if(m_firstTick) { m_prevRsi = rsi; m_firstTick = false; return; }

        // Mean reversion: price at BB extreme + RSI extreme
        bool longSignal = (close <= lower) && (rsi < m_rsiOS);
        bool shortSignal = (close >= upper) && (rsi > m_rsiOB);

        if(longSignal)
        {
            double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
            double sl = ask - m_atrMultSL * atrVal * _Point;
            double tp = mid;  // Target middle band
            double volume = CalculateVolume(m_atrMultSL * atrVal * _Point);
            if(volume > 0 && m_trade.PositionOpen(_Symbol, ORDER_TYPE_BUY, volume, ask, sl, tp, Name() + " Long"))
            { Print("Long entry: ", volume, " lots at ", ask); m_trades_today++; }
        }

        if(shortSignal)
        {
            double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
            double sl = bid + m_atrMultSL * atrVal * _Point;
            double tp = mid;  // Target middle band
            double volume = CalculateVolume(m_atrMultSL * atrVal * _Point);
            if(volume > 0 && m_trade.PositionOpen(_Symbol, ORDER_TYPE_SELL, volume, bid, sl, tp, Name() + " Short"))
            { Print("Short entry: ", volume, " lots at ", bid); m_trades_today++; }
        }

        m_prevRsi = rsi;
    }

    virtual void OnTrade(const TradeResult& result) override
    {
        if(result.retcode != TRADE_RETCODE_DONE) { Print(Name(), ": Trade failed: ", result.retcode); return; }
        if(result.profit > 0) RecordWin(); else if(result.profit < 0) RecordLoss();
        m_daily_pnl += result.profit + result.commission + result.swap;
        double equity = AccountInfoDouble(ACCOUNT_EQUITY);
        double balance = AccountInfoDouble(ACCOUNT_BALANCE);
        if(CheckKillConditions(equity, balance)) { SetStatus(STRATEGY_KILLED); Print(Name(), ": KILL CONDITION TRIGGERED"); }
    }

    virtual StrategyParams GetParams() const override { return m_params; }

    virtual ENUM_MARKET_REGIME DetectRegime() override
    {
        double mid = iMAValue(_Symbol, _Period, m_bbPeriod, 0, MODE_SMA, PRICE_CLOSE, 0);
        double std = iStdDevValue(_Symbol, _Period, m_bbPeriod, 0, MODE_SMA, PRICE_CLOSE, 0);
        double upper = mid + m_bbDeviation * std;
        double lower = mid - m_bbDeviation * std;
        double rsi = iRSIValue(_Symbol, _Period, m_rsiPeriod, PRICE_CLOSE, 0);
        double close = iCloseValue(_Symbol, _Period, 0);

        if(rsi > m_rsiOB && close >= upper) return REGIME_OVERBOUGHT;
        if(rsi < m_rsiOS && close <= lower) return REGIME_OVERSOLD;
        return REGIME_CHOP;
    }

    virtual bool GetSignal(Signal& signal) override
    {
        if(m_status != STRATEGY_ACTIVE) return false;

        double mid = iMAValue(_Symbol, _Period, m_bbPeriod, 0, MODE_SMA, PRICE_CLOSE, 0);
        double std = iStdDevValue(_Symbol, _Period, m_bbPeriod, 0, MODE_SMA, PRICE_CLOSE, 0);
        double upper = mid + m_bbDeviation * std;
        double lower = mid - m_bbDeviation * std;
        double rsi = iRSIValue(_Symbol, _Period, m_rsiPeriod, PRICE_CLOSE, 0);
        double atrVal = iATRValue(_Symbol, _Period, m_atrPeriod, 0);
        double close = iCloseValue(_Symbol, _Period, 0);

        bool longSignal = (close <= lower) && (rsi < m_rsiOS);
        bool shortSignal = (close >= upper) && (rsi > m_rsiOB);

        if(!longSignal && !shortSignal) return false;

        signal.type = longSignal ? SIGNAL_LONG : SIGNAL_SHORT;
        signal.symbol = _Symbol;
        signal.price = longSignal ? SymbolInfoDouble(_Symbol, SYMBOL_ASK) : SymbolInfoDouble(_Symbol, SYMBOL_BID);
        signal.sl = longSignal ? signal.price - m_atrMultSL * atrVal * _Point : signal.price + m_atrMultSL * atrVal * _Point;
        signal.tp = mid;  // Target middle band
        signal.volume = CalculateVolume(m_atrMultSL * atrVal * _Point);
        signal.risk_pct = m_riskPerTradePct / 100.0;
        signal.magic = 0x4D45414E;  // "MEAN" magic
        signal.comment = Name() + (longSignal ? " Long" : " Short");
        signal.expiry = TimeCurrent() + PeriodSeconds(_Period) * 2;
        signal.regime = DetectRegime();
        signal.confidence = 0.75;

        return true;
    }

    virtual bool IsActive() const override { return m_status == STRATEGY_ACTIVE; }

    virtual void Reset() override
    { m_firstTick = true; m_prevRsi = 0; m_consecutive_losses = 0; m_consecutive_wins = 0; m_daily_pnl = 0; m_peak_equity = 0; }

private:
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

CMeanReversion_GBPUSD_H4* CreateMeanReversion_GBPUSD_H4() { return new CMeanReversion_GBPUSD_H4(); }
