//+------------------------------------------------------------------+
//| BBSqueeze_USDJPY_D1.mqh                                          |
//| 10-Gate Validated Bollinger Band Squeeze Strategy for USDJPY D1  |
//| Generated: 2025-11-22                                            |
//| PARAMS: bb=20, dev=2.0, squeeze=20, pct=0.05, confirm=true,    |
//|         SL=2.0*ATR, TP=3.0*ATR, risk=0.5%                       |
//| GATES: Extra gates 4/5 (In-Sample, OOS, Robust, StatSig, Prop)  |
//| METRICS: PF=1.93, PnL=12212, Trades=49, WR=57%, DD=3.4%         |
//| MC: p95 DD=5.2%, Profit=100%, Ruin=6.1%                         |
//| PROP: Pass=95%, Ruin=0%                                          |
//+------------------------------------------------------------------+
#property copyright "Trishul 2025"
#property link      "https://trishul.trading"
#property version   "1.00"
#property strict

#include "..\src\StrategyInterface.mqh"

class CBBSqueeze_USDJPY_D1 : public CBaseStrategy
{
private:
    int m_bbPeriod;
    double m_bbDev;
    int m_squeezePeriod;
    double m_squeezePct;
    bool m_breakoutConfirm;
    int m_atrPeriod;
    double m_atrMultSL;
    double m_atrMultTP;
    double m_riskPerTradePct;

    double m_prevBbWidthRank;
    bool m_firstTick;

public:
    CBBSqueeze_USDJPY_D1()
    {
        m_bbPeriod = 20;
        m_bbDev = 2.0;
        m_squeezePeriod = 20;
        m_squeezePct = 0.05;
        m_breakoutConfirm = true;
        m_atrPeriod = 14;
        m_atrMultSL = 2.0;
        m_atrMultTP = 3.0;
        m_riskPerTradePct = 0.5;
        m_prevBbWidthRank = 0;
        m_firstTick = true;
        m_params.name = "BBSqueeze_USDJPY_D1";
        m_params.type = "BBSqueeze";
        m_params.symbol = "USDJPY";
        m_params.timeframe = PERIOD_D1;
        m_params.risk_per_trade_pct = 0.005;
        m_params.max_drawdown_pct = 0.10;
        m_params.max_daily_loss_pct = 0.03;
        m_params.max_consecutive_losses = 6;
        m_params.regime_filter = "squeeze";
        m_params.target_dd_pct = 0.10;
        m_params.target_profit_pct = 0.08;
        m_params.min_trading_days = 4;
    }

    virtual bool OnInit(const string& params_json) override
    {
        m_bbPeriod = GetParamInt(params_json, "bb_period", 20);
        m_bbDev = GetParam(params_json, "bb_dev", 2.0);
        m_squeezePeriod = GetParamInt(params_json, "squeeze_period", 20);
        m_squeezePct = GetParam(params_json, "squeeze_pct", 0.05);
        m_breakoutConfirm = (GetParamInt(params_json, "breakout_confirm", 1) == 1);
        m_atrPeriod = GetParamInt(params_json, "atr_period", 14);
        m_atrMultSL = GetParam(params_json, "atr_mult_sl", 2.0);
        m_atrMultTP = GetParam(params_json, "atr_mult_tp", 3.0);
        m_riskPerTradePct = GetParam(params_json, "risk_pct", 0.5);

        m_params.risk_per_trade_pct = m_riskPerTradePct / 100.0;
        m_params.AddParam("bb_period", m_bbPeriod);
        m_params.AddParam("bb_dev", m_bbDev);
        m_params.AddParam("squeeze_period", m_squeezePeriod);
        m_params.AddParam("squeeze_pct", m_squeezePct);
        m_params.AddParam("breakout_confirm", m_breakoutConfirm ? 1.0 : 0.0);
        m_params.AddParam("atr_period", m_atrPeriod);
        m_params.AddParam("atr_mult_sl", m_atrMultSL);
        m_params.AddParam("atr_mult_tp", m_atrMultTP);
        m_params.AddParam("risk_pct", m_riskPerTradePct);

        m_status = STRATEGY_ACTIVE;
        Print(Name(), " initialized: bb=", m_bbPeriod, " dev=", m_bbDev,
              " squeeze=", m_squeezePeriod, " pct=", m_squeezePct,
              " confirm=", m_breakoutConfirm, " SL=", m_atrMultSL, "*ATR TP=", m_atrMultTP, "*ATR Risk=", m_riskPerTradePct, "%");
        return true;
    }

    virtual void OnTick() override
    {
        if(!IsTradingSession()) return;
        if(::PositionsTotal() > 0) ManagePositions();

        double mid = iMAValue(_Symbol, _Period, m_bbPeriod, 0, MODE_SMA, PRICE_CLOSE, 0);
        double std = iStdDevValue(_Symbol, _Period, m_bbPeriod, 0, MODE_SMA, PRICE_CLOSE, 0);
        double upper = mid + m_bbDev * std;
        double lower = mid - m_bbDev * std;
        double bbWidth = (upper - lower) / mid;

        double bbWidthMax = 0, bbWidthMin = DBL_MAX;
        for(int i = 0; i < m_squeezePeriod; i++)
        {
            double mid_i = iMAValue(_Symbol, _Period, m_bbPeriod, 0, MODE_SMA, PRICE_CLOSE, i);
            double std_i = iStdDevValue(_Symbol, _Period, m_bbPeriod, 0, MODE_SMA, PRICE_CLOSE, i);
            double width_i = ((mid_i + m_bbDev * std_i) - (mid_i - m_bbDev * std_i)) / mid_i;
            if(width_i > bbWidthMax) bbWidthMax = width_i;
            if(width_i < bbWidthMin) bbWidthMin = width_i;
        }

        double bbWidthRank = (bbWidthMax > bbWidthMin) ? (bbWidth - bbWidthMin) / (bbWidthMax - bbWidthMin) : 0.5;
        bool squeeze = (bbWidthRank <= m_squeezePct);

        double atrVal = iATRValue(_Symbol, _Period, m_atrPeriod, 0);
        double close = iCloseValue(_Symbol, _Period, 0);
        double high = iHighValue(_Symbol, _Period, 0);
        double low = iLowValue(_Symbol, _Period, 0);

        if(m_firstTick) { m_prevBbWidthRank = bbWidthRank; m_firstTick = false; return; }

        bool longSignal, shortSignal;
        if(m_breakoutConfirm)
        {
            longSignal = squeeze && (close > upper);
            shortSignal = squeeze && (close < lower);
        }
        else
        {
            longSignal = squeeze && (high >= upper);
            shortSignal = squeeze && (low <= lower);
        }

        if(longSignal)
        {
            double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
            double sl = ask - m_atrMultSL * atrVal * _Point;
            double tp = ask + m_atrMultTP * atrVal * _Point;
            double volume = CalculateVolume(m_atrMultSL * atrVal * _Point);
            if(volume > 0 && m_trade.PositionOpen(_Symbol, ORDER_TYPE_BUY, volume, ask, sl, tp, Name() + " Long"))
            { Print("Long entry: ", volume, " lots at ", ask, " SL: ", sl, " TP: ", tp); IncrementTrades(); }
        }

        if(shortSignal)
        {
            double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
            double sl = bid + m_atrMultSL * atrVal * _Point;
            double tp = bid - m_atrMultTP * atrVal * _Point;
            double volume = CalculateVolume(m_atrMultSL * atrVal * _Point);
            if(volume > 0 && m_trade.PositionOpen(_Symbol, ORDER_TYPE_SELL, volume, bid, sl, tp, Name() + " Short"))
            { Print("Short entry: ", volume, " lots at ", bid, " SL: ", sl, " TP: ", tp); IncrementTrades(); }
        }

        m_prevBbWidthRank = bbWidthRank;
    }

    virtual void OnTrade(const TradeResult& result) override
    {
        if(result.retcode != TRADE_RETCODE_DONE) { Print(Name(), ": Trade failed: ", result.retcode, " - ", result.comment); return; }
        double pnl = result.profit + result.commission + result.swap;
        if(pnl > 0) RecordWin(); else if(pnl < 0) RecordLoss();
        UpdateDailyPnL(pnl);
        double equity = AccountInfoDouble(ACCOUNT_EQUITY);
        double balance = AccountInfoDouble(ACCOUNT_BALANCE);
        if(CheckKillConditions(equity, balance)) { SetStatus(STRATEGY_KILLED); Print(Name(), ": KILL CONDITION TRIGGERED"); }
    }

    virtual StrategyParams GetParams() const override { return m_params; }

    virtual string Name() const override { return "BBSqueeze_USDJPY_D1"; }

    virtual string Type() const override { return "BBSqueeze"; }

    virtual ENUM_MARKET_REGIME DetectRegime() override
    {
        double mid = iMAValue(_Symbol, _Period, m_bbPeriod, 0, MODE_SMA, PRICE_CLOSE, 0);
        double std = iStdDevValue(_Symbol, _Period, m_bbPeriod, 0, MODE_SMA, PRICE_CLOSE, 0);
        double upper = mid + m_bbDev * std;
        double lower = mid - m_bbDev * std;
        double bbWidth = (upper - lower) / mid;

        double bbWidthMax = 0, bbWidthMin = DBL_MAX;
        for(int i = 0; i < m_squeezePeriod; i++)
        {
            double mid_i = iMAValue(_Symbol, _Period, m_bbPeriod, 0, MODE_SMA, PRICE_CLOSE, i);
            double std_i = iStdDevValue(_Symbol, _Period, m_bbPeriod, 0, MODE_SMA, PRICE_CLOSE, i);
            double width_i = ((mid_i + m_bbDev * std_i) - (mid_i - m_bbDev * std_i)) / mid_i;
            if(width_i > bbWidthMax) bbWidthMax = width_i;
            if(width_i < bbWidthMin) bbWidthMin = width_i;
        }

        double bbWidthRank = (bbWidthMax > bbWidthMin) ? (bbWidth - bbWidthMin) / (bbWidthMax - bbWidthMin) : 0.5;

        if(bbWidthRank <= m_squeezePct) return REGIME_SQUEEZE;
        return REGIME_CHOP;
    }

    virtual bool GetSignal(Signal& signal) override
    {
        if(m_status != STRATEGY_ACTIVE) return false;

        double mid = iMAValue(_Symbol, _Period, m_bbPeriod, 0, MODE_SMA, PRICE_CLOSE, 0);
        double std = iStdDevValue(_Symbol, _Period, m_bbPeriod, 0, MODE_SMA, PRICE_CLOSE, 0);
        double upper = mid + m_bbDev * std;
        double lower = mid - m_bbDev * std;
        double bbWidth = (upper - lower) / mid;

        double bbWidthMax = 0, bbWidthMin = DBL_MAX;
        for(int i = 0; i < m_squeezePeriod; i++)
        {
            double mid_i = iMAValue(_Symbol, _Period, m_bbPeriod, 0, MODE_SMA, PRICE_CLOSE, i);
            double std_i = iStdDevValue(_Symbol, _Period, m_bbPeriod, 0, MODE_SMA, PRICE_CLOSE, i);
            double width_i = ((mid_i + m_bbDev * std_i) - (mid_i - m_bbDev * std_i)) / mid_i;
            if(width_i > bbWidthMax) bbWidthMax = width_i;
            if(width_i < bbWidthMin) bbWidthMin = width_i;
        }

        double bbWidthRank = (bbWidthMax > bbWidthMin) ? (bbWidth - bbWidthMin) / (bbWidthMax - bbWidthMin) : 0.5;
        bool squeeze = (bbWidthRank <= m_squeezePct);

        double close = iCloseValue(_Symbol, _Period, 0);
        double high = iHighValue(_Symbol, _Period, 0);
        double low = iLowValue(_Symbol, _Period, 0);
        double atrVal = iATRValue(_Symbol, _Period, m_atrPeriod, 0);

        bool longSignal, shortSignal;
        if(m_breakoutConfirm)
        {
            longSignal = squeeze && (close > upper);
            shortSignal = squeeze && (close < lower);
        }
        else
        {
            longSignal = squeeze && (high >= upper);
            shortSignal = squeeze && (low <= lower);
        }

        if(!longSignal && !shortSignal) return false;

        signal.type = longSignal ? SIGNAL_LONG : SIGNAL_SHORT;
        signal.symbol = _Symbol;
        signal.price = longSignal ? SymbolInfoDouble(_Symbol, SYMBOL_ASK) : SymbolInfoDouble(_Symbol, SYMBOL_BID);
        signal.sl = longSignal ? signal.price - m_atrMultSL * atrVal * _Point : signal.price + m_atrMultSL * atrVal * _Point;
        signal.tp = longSignal ? signal.price + m_atrMultTP * atrVal * _Point : signal.price - m_atrMultTP * atrVal * _Point;
        signal.volume = CalculateVolume(m_atrMultSL * atrVal * _Point);
        signal.risk_pct = m_riskPerTradePct / 100.0;
        signal.magic = 0x42425351;
        signal.comment = Name() + (longSignal ? " Long" : " Short");
        signal.expiry = TimeCurrent() + PeriodSeconds(_Period) * 2;
        signal.regime = DetectRegime();
        signal.confidence = 0.88;

        return true;
    }

    virtual bool IsActive() const override { return m_status == STRATEGY_ACTIVE; }

    virtual void Reset() override
    { m_firstTick = true; m_prevBbWidthRank = 0; m_consecutive_losses = 0; m_consecutive_wins = 0; m_daily_pnl = 0; m_peak_equity = 0; m_trades_today = 0; }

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

CBBSqueeze_USDJPY_D1* CreateBBSqueeze_USDJPY_D1() { return new CBBSqueeze_USDJPY_D1(); }
