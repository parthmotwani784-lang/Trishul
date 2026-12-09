//+------------------------------------------------------------------+
//|                                                    RiskManager.mqh |
//|                         Trishul Meta EA                          |
//|                                                                  |
//|  Daily/weekly caps, kill switches, DD limits, firm rule checks  |
//+------------------------------------------------------------------+
#property copyright "Trishul 2024"
#property link      "https://github.com/trishul"
#property version   "1.00"
#property strict

#ifndef RISK_MANAGER_MQH
#define RISK_MANAGER_MQH

#include "StrategyInterface.mqh"
#include "FirmTemplates.mqh"

// NOTE: RiskCheckResult, AccountRiskState, StrategyAccountState, PortfolioRiskLimits
// are defined in StrategyInterface.mqh - do NOT duplicate here

//--- Risk Manager Class
class CRiskManager
{
private:
    // Account states (max 50 accounts)
    AccountRiskState m_account_states[50];
    int m_account_count;

    // Strategy states (max 200 strategy-account pairs)
    StrategyAccountState m_strategy_states[200];
    int m_strategy_count;

    PortfolioRiskLimits m_limits;
    CFirmTemplateRegistry* m_firm_registry;
    datetime m_last_daily_reset;
    int m_last_week_number;

    //--- Find account index
    int FindAccountIndex(long account_id) const
    {
        for(int i = 0; i < m_account_count; i++)
            if(m_account_states[i].account_id == account_id) return i;
        return -1;
    }

    //--- Find strategy state index
    int FindStrategyIndex(const string& strategy_name, long account_id) const
    {
        string key = strategy_name + "|" + IntegerToString(account_id);
        for(int i = 0; i < m_strategy_count; i++)
        {
            string k = m_strategy_states[i].strategy_name + "|" + IntegerToString(m_strategy_states[i].account_id);
            if(k == key) return i;
        }
        return -1;
    }

    //--- Get or create strategy state
    int GetOrCreateStrategyState(const string& strategy_name, long account_id)
    {
        int idx = FindStrategyIndex(strategy_name, account_id);
        if(idx >= 0) return idx;

        if(m_strategy_count >= 200) return -1;
        idx = m_strategy_count;
        m_strategy_states[idx].strategy_name = strategy_name;
        m_strategy_states[idx].account_id = account_id;
        m_strategy_count++;
        return idx;
    }

public:
    CRiskManager()
    {
        m_account_count = 0;
        m_strategy_count = 0;
        m_firm_registry = NULL;
        m_last_daily_reset = 0;
        m_last_week_number = -1;
    }

    void Init(CFirmTemplateRegistry* registry)
    {
        m_firm_registry = registry;
        ResetDailyCounters();
        Print("RiskManager initialized");
    }

    void SetLimits(const PortfolioRiskLimits& limits) { m_limits = limits; }

    void RegisterAccount(long account_id, const string& firm_key, const string& program_name,
                         const string& phase, double starting_equity)
    {
        if(m_account_count >= 50) return;

        int idx = m_account_count;
        m_account_states[idx].account_id = account_id;
        m_account_states[idx].firm_key = firm_key;
        m_account_states[idx].program_name = program_name;
        m_account_states[idx].phase = phase;
        m_account_states[idx].starting_equity = starting_equity;
        m_account_states[idx].peak_equity = starting_equity;
        m_account_states[idx].current_equity = starting_equity;
        m_account_states[idx].last_reset_time = TimeCurrent();
        m_account_count++;

        Print("RiskManager: Registered account ", account_id, " (", firm_key, " ", program_name, " ", phase, ")");
    }

    void RegisterStrategy(const string& strategy_name, long account_id)
    {
        GetOrCreateStrategyState(strategy_name, account_id);
    }

    void CheckTrade(const string& strategy_name, long account_id,
                       Signal& signal, double account_equity, double account_balance, RiskCheckResult& result)
    {
        result.allowed = true; result.reason = ""; result.max_volume = 0;
        result.suggested_volume = 0; result.kill_switch = false;

        int acc_idx = FindAccountIndex(account_id);
        if(acc_idx < 0)
        {
            result.allowed = false; result.reason = "Account not registered";
            return;
        }

        // Work on a copy; persist back after mutation (MQL5 has no local references)
        AccountRiskState acc_state = m_account_states[acc_idx];
        acc_state.current_equity = account_equity;
        UpdatePeakEquityAcc(acc_state);

        if(acc_state.killed)
        {
            result.allowed = false; result.reason = "Account killed"; result.kill_switch = true;
            return;
        }

        CheckDailyResetRet(acc_state);
        m_account_states[acc_idx] = acc_state; // Persist daily reset immediately (fix: was lost on early return)

        int strat_idx = GetOrCreateStrategyState(strategy_name, account_id);
        if(strat_idx < 0)
        {
            result.allowed = false; result.reason = "Strategy state limit reached";
            return;
        }
        StrategyAccountState strat_state = m_strategy_states[strat_idx];

        //--- FIRM RULE CHECKS ---
        if(m_firm_registry != NULL)
        {
            double daily_dd_limit = m_firm_registry.GetDailyDDLimit(acc_state.firm_key, acc_state.program_name, acc_state.phase);
            if(daily_dd_limit > 0 && acc_state.daily_pnl < 0)
            {
                double daily_dd_pct = MathAbs(acc_state.daily_pnl) / acc_state.starting_equity;
                if(daily_dd_pct >= daily_dd_limit)
                {
                    result.allowed = false;
                    result.reason = "Firm daily DD limit breached: " + DoubleToString(daily_dd_pct*100, 2) + "% >= " + DoubleToString(daily_dd_limit*100, 2) + "%";
                    acc_state.daily_dd_breached = true; acc_state.killed = true; result.kill_switch = true;
                    Print("KILL: Account ", account_id, " daily DD limit breached");
                    m_account_states[acc_idx] = acc_state;
                    return;
                }
            }

            double max_dd_limit = m_firm_registry.GetMaxDDLimit(acc_state.firm_key, acc_state.program_name, acc_state.phase);
            if(max_dd_limit > 0)
            {
                double dd_pct = (acc_state.peak_equity - account_equity) / acc_state.peak_equity;
                if(dd_pct >= max_dd_limit)
                {
                    result.allowed = false;
                    result.reason = "Firm max DD limit breached: " + DoubleToString(dd_pct*100, 2) + "% >= " + DoubleToString(max_dd_limit*100, 2) + "%";
                    acc_state.max_dd_breached = true; acc_state.killed = true; result.kill_switch = true;
                    Print("KILL: Account ", account_id, " max DD limit breached");
                    m_account_states[acc_idx] = acc_state;
                    return;
                }
            }

            int max_positions = m_firm_registry.GetMaxPositions(acc_state.firm_key, acc_state.program_name);
            int open_positions = CountOpenPositions(account_id);
            if(open_positions >= max_positions)
            {
                result.allowed = false;
                result.reason = "Max positions reached: " + IntegerToString(open_positions) + "/" + IntegerToString(max_positions);
                return;
            }

            if(m_firm_registry.HasNewsFilter(acc_state.firm_key, acc_state.program_name))
            {
                if(IsHighImpactNews(signal.symbol))
                {
                    result.allowed = false; result.reason = "High impact news detected";
                    return;
                }
            }

            if(!m_firm_registry.AllowsWeekendHold(acc_state.firm_key, acc_state.program_name))
            {
                if(IsWeekend())
                {
                    result.allowed = false; result.reason = "Weekend holding not allowed";
                    return;
                }
            }
        }

        //--- PORTFOLIO RISK CHECKS ---
        double portfolio_dd = CalculatePortfolioDD();
        if(portfolio_dd >= m_limits.max_portfolio_dd_pct)
        {
            result.allowed = false;
            result.reason = "Portfolio DD limit: " + DoubleToString(portfolio_dd*100, 2) + "%";
            result.kill_switch = true; return;
        }

        double daily_portfolio_loss = CalculateDailyPortfolioLoss();
        if(daily_portfolio_loss <= -m_limits.max_daily_portfolio_loss_pct)
        {
            result.allowed = false;
            result.reason = "Portfolio daily loss limit: " + DoubleToString(daily_portfolio_loss*100, 2) + "%";
            result.kill_switch = true; return;
        }

        //--- STRATEGY RISK CHECKS ---
        if(strat_state.peak_equity > 0)
        {
            double strat_dd = (strat_state.peak_equity - account_equity) / strat_state.peak_equity;
            if(strat_dd >= m_limits.max_strategy_dd_pct)
            {
                result.allowed = false; result.reason = "Strategy DD limit: " + DoubleToString(strat_dd*100, 2) + "%";
                strat_state.killed = true; result.kill_switch = true;
                Print("KILL: Strategy ", strategy_name, " on account ", account_id, " DD limit breached");
                m_strategy_states[strat_idx] = strat_state;
                return;
            }
        }

        if(strat_state.daily_pnl < 0)
        {
            double strat_daily_loss_pct = MathAbs(strat_state.daily_pnl) / account_equity;
            if(strat_daily_loss_pct >= m_limits.max_strategy_daily_loss_pct)
            {
                result.allowed = false; result.reason = "Strategy daily loss limit: " + DoubleToString(strat_daily_loss_pct*100, 2) + "%";
                strat_state.killed = true; result.kill_switch = true;
                Print("KILL: Strategy ", strategy_name, " daily loss limit breached");
                m_strategy_states[strat_idx] = strat_state;
                return;
            }
        }

        //--- POSITION SIZING ---
        if(signal.risk_pct > 0 && signal.sl > 0 && signal.price > 0)
        {
            double risk_amount = account_equity * signal.risk_pct;
            double sl_distance = MathAbs(signal.price - signal.sl);
            double tick_value = GetTickValue(signal.symbol);
            if(sl_distance > 0 && tick_value > 0)
            {
                result.suggested_volume = risk_amount / (sl_distance * tick_value);
                result.suggested_volume = NormalizeLot(signal.symbol, result.suggested_volume);
            }
        }

        double final_volume = signal.volume > 0 ? signal.volume : result.suggested_volume;
        double max_vol = GetMaxVolume(account_id, signal.symbol);
        if(final_volume > max_vol) final_volume = max_vol;

        result.max_volume = max_vol; result.suggested_volume = final_volume;

        if(final_volume <= 0)
        {
            result.allowed = false; result.reason = "Calculated volume <= 0";
            return;
        }

        acc_state.trades_today++;
        strat_state.trades_today++;
        UpdatePeakEquityStrat(strat_state);
        m_account_states[acc_idx] = acc_state;
        m_strategy_states[strat_idx] = strat_state;
    }

    void RecordTrade(const TradeResult& trade, long account_id, const string& strategy_name)
    {
        int acc_idx = FindAccountIndex(account_id);
        if(acc_idx >= 0)
        {
            AccountRiskState acc_state = m_account_states[acc_idx];
            double pnl = trade.profit + trade.commission + trade.swap;
            acc_state.daily_pnl += pnl;
            acc_state.weekly_pnl += pnl;
            acc_state.phase_pnl += pnl;
            acc_state.current_equity += pnl;
            acc_state.last_trade_time = trade.time_close;

            if(pnl >= 0) { acc_state.consecutive_wins++; acc_state.consecutive_losses = 0; }
            else { acc_state.consecutive_losses++; acc_state.consecutive_wins = 0; }

            UpdatePeakEquityAcc(acc_state);
            m_account_states[acc_idx] = acc_state;
        }

        int strat_idx = FindStrategyIndex(strategy_name, account_id);
        if(strat_idx >= 0)
        {
            StrategyAccountState strat_state = m_strategy_states[strat_idx];
            double pnl = trade.profit + trade.commission + trade.swap;
            strat_state.daily_pnl += pnl;

            if(pnl >= 0) { strat_state.consecutive_wins++; strat_state.consecutive_losses = 0; }
            else { strat_state.consecutive_losses++; strat_state.consecutive_wins = 0; }

            if(strat_state.peak_equity == 0 || m_account_states[acc_idx].current_equity > strat_state.peak_equity)
                strat_state.peak_equity = m_account_states[acc_idx].current_equity;

            strat_state.last_trade_time = trade.time_close;
        }
    }

    void UpdateEquity(long account_id, double equity)
    {
        int idx = FindAccountIndex(account_id);
        if(idx >= 0)
        {
            m_account_states[idx].current_equity = equity;
            UpdatePeakEquityAcc(m_account_states[idx]);
        }
    }

    bool CheckStrategyKillConditions(const string& strategy_name, long account_id,
                                     double account_equity, double account_balance)
    {
        int strat_idx = FindStrategyIndex(strategy_name, account_id);
        if(strat_idx < 0) return false;

        StrategyAccountState strat_state = m_strategy_states[strat_idx];

        int acc_idx = FindAccountIndex(account_id);
        if(acc_idx >= 0)
        {
            AccountRiskState acc_state = m_account_states[acc_idx];
            FirmProgram prog;
            if(m_firm_registry != NULL && m_firm_registry.GetProgramForAccount(acc_state.firm_key, acc_state.starting_equity, prog))
            {
                if(strat_state.consecutive_losses >= 60)
                {
                    Print("KILL: Strategy ", strategy_name, " 60 consecutive losses");
                    strat_state.killed = true;
                    m_strategy_states[strat_idx] = strat_state;
                    return true;
                }
            }
        }
        return strat_state.killed;
    }

    void ResetDailyCounters()
    {
        datetime now = TimeCurrent();
        MqlDateTime dt_now;
        TimeToStruct(now, dt_now);
        int day = dt_now.day, month = dt_now.mon, year = dt_now.year;

        // Gate: only run if day has changed since last reset
        MqlDateTime dt_last;
        TimeToStruct(m_last_daily_reset, dt_last);
        if(dt_last.day == day && dt_last.mon == month && dt_last.year == year)
            return;

        for(int i = 0; i < m_account_count; i++)
        {
            AccountRiskState state = m_account_states[i];
            TimeToStruct(state.last_reset_time, dt_last);
            int last_day = dt_last.day;
            int last_month = dt_last.mon;
            int last_year = dt_last.year;

            if(day != last_day || month != last_month || year != last_year)
            {
                state.daily_pnl = 0; state.trades_today = 0; state.daily_dd_breached = false;
                state.last_reset_time = now; state.trading_days++;
                m_account_states[i] = state;
            }
        }

        for(int i = 0; i < m_strategy_count; i++)
        {
            StrategyAccountState strat_state = m_strategy_states[i];
            strat_state.daily_pnl = 0;
            strat_state.trades_today = 0;
            m_strategy_states[i] = strat_state;
        }

        m_last_daily_reset = now;
        Print("RiskManager: Daily counters reset");
    }

    void CheckWeeklyReset()
    {
        datetime now = TimeCurrent();
        MqlDateTime dt_now;
        TimeToStruct(now, dt_now);
        int week = dt_now.day_of_year / 7;
        if(week != m_last_week_number)
        {
            for(int i = 0; i < m_account_count; i++)
            {
                AccountRiskState state = m_account_states[i];
                state.weekly_pnl = 0;
                state.trades_this_week = 0;
                m_account_states[i] = state;
            }
            m_last_week_number = week;
            Print("RiskManager: Weekly counters reset");
        }
    }

    void CheckDailyResetRet(AccountRiskState& state)
    {
        datetime now = TimeCurrent();
        MqlDateTime dt_now;
        TimeToStruct(now, dt_now);
        int day = dt_now.day, month = dt_now.mon, year = dt_now.year;

        MqlDateTime dt_last;
        TimeToStruct(state.last_reset_time, dt_last);
        int last_day = dt_last.day;
        int last_month = dt_last.mon;
        int last_year = dt_last.year;

        if(day != last_day || month != last_month || year != last_year)
        {
            state.daily_pnl = 0; state.trades_today = 0; state.daily_dd_breached = false;
            state.last_reset_time = now; state.trading_days++;
            state.current_equity = state.peak_equity; // Reset current equity to peak for new day
        }
    }

    void UpdatePeakEquityAcc(AccountRiskState& state)
    {
        if(state.current_equity > state.peak_equity)
            state.peak_equity = state.current_equity;
    }

    void UpdatePeakEquityStrat(StrategyAccountState& state)
    {
        if(state.peak_equity == 0 || state.current_equity > state.peak_equity)
            state.peak_equity = state.current_equity;
    }

    double CalculatePortfolioDD()
    {
        double total_peak = 0, total_current = 0;
        for(int i = 0; i < m_account_count; i++)
        {
            total_peak += m_account_states[i].peak_equity;
            total_current += m_account_states[i].current_equity;
        }
        if(total_peak <= 0) return 0;
        return (total_peak - total_current) / total_peak;
    }

    double CalculateDailyPortfolioLoss()
    {
        double total_daily_pnl = 0, total_equity = 0;
        for(int i = 0; i < m_account_count; i++)
        {
            total_daily_pnl += m_account_states[i].daily_pnl;
            total_equity += m_account_states[i].current_equity;
        }
        if(total_equity <= 0) return 0;
        return total_daily_pnl / total_equity;
    }

    AccountRiskState GetAccountState(long account_id) const
    {
        int idx = FindAccountIndex(account_id);
        if(idx < 0) return AccountRiskState();
        return m_account_states[idx];
    }

    bool GetAccountState(long account_id, AccountRiskState& state) const
    {
        int idx = FindAccountIndex(account_id);
        if(idx < 0) return false;
        state = m_account_states[idx];
        return true;
    }

    StrategyAccountState GetStrategyState(const string& strategy_name, long account_id) const
    {
        int idx = FindStrategyIndex(strategy_name, account_id);
        if(idx < 0) return StrategyAccountState();
        return m_strategy_states[idx];
    }

    bool GetStrategyState(const string& strategy_name, long account_id, StrategyAccountState& state) const
    {
        int idx = FindStrategyIndex(strategy_name, account_id);
        if(idx < 0) return false;
        state = m_strategy_states[idx];
        return true;
    }

    int CountOpenPositions(long account_id)
    {
        int count = 0;
        for(int i = PositionsTotal() - 1; i >= 0; i--)
        {
            ulong ticket = PositionGetTicket(i);
            if(PositionSelectByTicket(ticket))
            {
                if(PositionGetString(POSITION_SYMBOL) == Symbol()) count++;
            }
        }
        return count;
    }

    bool IsHighImpactNews(const string& symbol) { return false; }
    bool IsWeekend()
    {
        MqlDateTime dt;
        TimeCurrent(dt);
        int day = dt.day_of_week;
        return (day == 0 || day == 6);
    }

    double GetTickValue(const string& symbol)
    {
        double tv = SymbolInfoDouble(symbol, SYMBOL_TRADE_TICK_VALUE);
        if(tv <= 0) tv = SymbolInfoDouble(symbol, SYMBOL_TRADE_TICK_VALUE_PROFIT);
        return tv;
    }

    double NormalizeLot(const string& symbol, double volume)
    {
        double step = SymbolInfoDouble(symbol, SYMBOL_VOLUME_STEP);
        double min_lot = SymbolInfoDouble(symbol, SYMBOL_VOLUME_MIN);
        double max_lot = SymbolInfoDouble(symbol, SYMBOL_VOLUME_MAX);
        if(step > 0) volume = MathFloor(volume / step) * step;
        if(volume < min_lot) volume = min_lot;
        if(volume > max_lot) volume = max_lot;
        return NormalizeDouble(volume, (int)MathLog10(1/step));
    }

    double GetMaxVolume(long account_id, const string& symbol)
    {
        double margin_free = AccountInfoDouble(ACCOUNT_MARGIN_FREE);
        double margin_req = SymbolInfoDouble(symbol, SYMBOL_MARGIN_INITIAL);
        if(margin_req > 0 && margin_free > 0)
            return NormalizeLot(symbol, margin_free / margin_req * 0.95);
        return SymbolInfoDouble(symbol, SYMBOL_VOLUME_MAX);
    }

    bool CanStrategyTrade(const string& strategy_name, long account_id)
    {
        int idx = FindStrategyIndex(strategy_name, account_id);
        if(idx < 0) return true;
        return !m_strategy_states[idx].killed;
    }

    void KillStrategy(const string& strategy_name, long account_id, const string& reason)
    {
        int idx = FindStrategyIndex(strategy_name, account_id);
        if(idx >= 0)
        {
            m_strategy_states[idx].killed = true;
            Print("KILL: Strategy ", strategy_name, " on account ", account_id, " - ", reason);
        }
    }

    void KillAccount(long account_id, const string& reason)
    {
        int idx = FindAccountIndex(account_id);
        if(idx >= 0)
        {
            m_account_states[idx].killed = true;
            Print("KILL: Account ", account_id, " - ", reason);
        }
    }

    string GetPortfolioStatus()
    {
        string status = "=== PORTFOLIO RISK STATUS ===\n";
        status += "Portfolio DD: " + DoubleToString(CalculatePortfolioDD()*100, 2) + "%\n";
        status += "Daily Portfolio PnL: " + DoubleToString(CalculateDailyPortfolioLoss()*100, 2) + "%\n";
        status += "Active Accounts: " + IntegerToString(m_account_count) + "\n";

        for(int i = 0; i < m_account_count; i++)
        {
            AccountRiskState s = m_account_states[i];
            double dd = 0;
            if(s.peak_equity > 0) dd = (s.peak_equity - s.current_equity) / s.peak_equity * 100;
            status += "  Account " + IntegerToString(s.account_id) + ": Equity=" + DoubleToString(s.current_equity, 2)
                    + " DD=" + DoubleToString(dd, 2) + "% DailyPnL=" + DoubleToString(s.daily_pnl, 2)
                    + " Phase=" + s.phase + " " + (s.killed ? "KILLED" : "OK") + "\n";
        }
        return status;
    }
};

//--- Global instance (defined in MetaEA.mq5)
extern CRiskManager g_risk_manager;

#endif // RISK_MANAGER_MQH