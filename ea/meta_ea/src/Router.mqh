//+------------------------------------------------------------------+
//|                                                      Router.mqh    |
//|                         Trishul Meta EA                          |
//|                                                                  |
//|  Trade routing logic: strategy → account assignment              |
//|  DD correlation enforcement, firm matching, EV optimization      |
//+------------------------------------------------------------------+
#property copyright "Trishul 2024"
#property link      "https://github.com/trishul"
#property version   "1.00"
#property strict

#ifndef ROUTER_MQH
#define ROUTER_MQH

#include "StrategyInterface.mqh"
#include "FirmTemplates.mqh"
#include "RiskManager.mqh"

// NOTE: RoutingDecision, AccountInfo, StrategyRequirements
// are defined in StrategyInterface.mqh - do NOT duplicate here

//--- Correlation entry
struct CorrelationEntry
{
    string      strategy1;
    string      strategy2;
    double      correlation;

    void CorrelationEntry()
    {
        strategy1 = ""; strategy2 = ""; correlation = 0;
    }
};

//--- Router Class
class CRouter
{
private:
    // Accounts (max 50)
    AccountInfo m_accounts[50];
    int m_account_count;

    // Strategy to account mapping (max 100)
    string m_strategy_names[100];
    long m_strategy_accounts[100];
    int m_strategy_count;

    // Account to strategy mapping (max 50)
    long m_account_ids[50];
    string m_account_strategies[50];
    int m_account_strat_count;

    // Strategy requirements (max 50)
    StrategyRequirements m_strategy_reqs[50];
    int m_req_count;

    // Correlations (max 200)
    CorrelationEntry m_correlations[200];
    int m_corr_count;

    CFirmTemplateRegistry* m_firm_registry;
    CRiskManager* m_risk_manager;

    datetime m_last_rebalance;
    int m_rebalance_interval_hours;

public:
    int GetRebalanceInterval() const { return m_rebalance_interval_hours; }
    void SetRebalanceIntervalHours(int hours) { m_rebalance_interval_hours = hours; }

private:
    //--- Find account index
    int FindAccountIndex(long account_id) const
    {
        for(int i = 0; i < m_account_count; i++)
            if(m_accounts[i].account_id == account_id) return i;
        return -1;
    }

    //--- Find strategy assignment index
    int FindStrategyAssignment(const string& strategy_name) const
    {
        for(int i = 0; i < m_strategy_count; i++)
            if(m_strategy_names[i] == strategy_name) return i;
        return -1;
    }

    //--- Find account strategy index
    int FindAccountStrategy(long account_id) const
    {
        for(int i = 0; i < m_account_strat_count; i++)
            if(m_account_ids[i] == account_id) return i;
        return -1;
    }

    //--- Find strategy requirement index
    int FindStrategyReq(const string& strategy_name) const
    {
        for(int i = 0; i < m_req_count; i++)
            if(m_strategy_reqs[i].name == strategy_name) return i;
        return -1;
    }

    //--- Get or create strategy requirement
    int GetOrCreateStrategyReq(const string& strategy_name)
    {
        int idx = FindStrategyReq(strategy_name);
        if(idx >= 0) return idx;
        if(m_req_count >= 50) return -1;
        idx = m_req_count;
        m_strategy_reqs[idx].name = strategy_name;
        m_req_count++;
        return idx;
    }

    //--- Get correlation between two strategies
    double GetCorrelation(const string& strat1, const string& strat2)
    {
        for(int i = 0; i < m_corr_count; i++)
        {
            if((m_correlations[i].strategy1 == strat1 && m_correlations[i].strategy2 == strat2) ||
               (m_correlations[i].strategy1 == strat2 && m_correlations[i].strategy2 == strat1))
                return m_correlations[i].correlation;
        }
        return -1; // Not found
    }

    //--- Set correlation
    void SetCorrelationInternal(const string& strat1, const string& strat2, double corr)
    {
        // Check if exists
        for(int i = 0; i < m_corr_count; i++)
        {
            if((m_correlations[i].strategy1 == strat1 && m_correlations[i].strategy2 == strat2) ||
               (m_correlations[i].strategy1 == strat2 && m_correlations[i].strategy2 == strat1))
            {
                m_correlations[i].correlation = corr;
                return;
            }
        }
        // Add new
        if(m_corr_count >= 200) return;
        m_correlations[m_corr_count].strategy1 = strat1;
        m_correlations[m_corr_count].strategy2 = strat2;
        m_correlations[m_corr_count].correlation = corr;
        m_corr_count++;
    }

public:
    CRouter()
    {
        m_account_count = 0; m_strategy_count = 0; m_account_strat_count = 0;
        m_req_count = 0; m_corr_count = 0;
        m_firm_registry = NULL; m_risk_manager = NULL;
        m_last_rebalance = 0; m_rebalance_interval_hours = 24;
    }

    void Init(CFirmTemplateRegistry* firm_registry, CRiskManager* risk_manager)
    {
        m_firm_registry = firm_registry;
        m_risk_manager = risk_manager;
        LoadStrategyRequirements();
        Print("Router initialized");
    }

    void LoadStrategyRequirements()
    {
        StrategyRequirements req;

        // Breakout_NQ_15m
        req.name = "Breakout_NQ_15m"; req.symbol = "NQ"; req.timeframe = PERIOD_M15;
        req.asset_class = "indices_futures"; req.min_account_size = 50000; req.max_account_size = 200000;
        req.target_dd_pct = 0.10; req.target_profit_pct = 0.08; req.min_trading_days = 4;
        req.requires_news_filter = false; req.allows_weekend_hold = false;
        req.max_positions = 5; req.expected_sharpe = 1.5; req.expected_dd_corr = 0.3;
        AddStrategyReq(req);

        // Breakout_ES_15m
        req.name = "Breakout_ES_15m"; req.symbol = "ES"; req.timeframe = PERIOD_M15;
        req.asset_class = "indices_futures"; req.min_account_size = 50000; req.max_account_size = 200000;
        req.target_dd_pct = 0.10; req.target_profit_pct = 0.08; req.min_trading_days = 4;
        req.requires_news_filter = false; req.allows_weekend_hold = false;
        req.max_positions = 5; req.expected_sharpe = 1.5; req.expected_dd_corr = 0.35;
        AddStrategyReq(req);

        // TrendFollow_NQ_1h
        req.name = "TrendFollow_NQ_1h"; req.symbol = "NQ"; req.timeframe = PERIOD_H1;
        req.asset_class = "indices_futures"; req.min_account_size = 50000; req.max_account_size = 200000;
        req.target_dd_pct = 0.10; req.target_profit_pct = 0.10; req.min_trading_days = 4;
        req.requires_news_filter = false; req.allows_weekend_hold = false;
        req.max_positions = 3; req.expected_sharpe = 1.2; req.expected_dd_corr = 0.25;
        AddStrategyReq(req);

        // MeanReversion_EURUSD_4h
        req.name = "MeanReversion_EURUSD_4h"; req.symbol = "EURUSD"; req.timeframe = PERIOD_H4;
        req.asset_class = "fx_major_cfd"; req.min_account_size = 10000; req.max_account_size = 100000;
        req.target_dd_pct = 0.10; req.target_profit_pct = 0.08; req.min_trading_days = 4;
        req.requires_news_filter = true; req.allows_weekend_hold = true;
        req.max_positions = 10; req.expected_sharpe = 1.3; req.expected_dd_corr = 0.2;
        AddStrategyReq(req);

        // Breakout_XAUUSD_1h
        req.name = "Breakout_XAUUSD_1h"; req.symbol = "XAUUSD"; req.timeframe = PERIOD_H1;
        req.asset_class = "metals_cfd"; req.min_account_size = 10000; req.max_account_size = 100000;
        req.target_dd_pct = 0.10; req.target_profit_pct = 0.08; req.min_trading_days = 4;
        req.requires_news_filter = false; req.allows_weekend_hold = true;
        req.max_positions = 5; req.expected_sharpe = 1.4; req.expected_dd_corr = 0.3;
        AddStrategyReq(req);

        // CryptoTrend_BTCUSD_4h
        req.name = "CryptoTrend_BTCUSD_4h"; req.symbol = "BTCUSD"; req.timeframe = PERIOD_H4;
        req.asset_class = "crypto_cfd"; req.min_account_size = 10000; req.max_account_size = 50000;
        req.target_dd_pct = 0.10; req.target_profit_pct = 0.10; req.min_trading_days = 4;
        req.requires_news_filter = false; req.allows_weekend_hold = true;
        req.max_positions = 3; req.expected_sharpe = 1.0; req.expected_dd_corr = 0.4;
        AddStrategyReq(req);

        Print("Router: Loaded ", m_req_count, " strategy requirements");
    }

    void AddStrategyReq(const StrategyRequirements& req)
    {
        if(m_req_count >= 50) return;
        m_strategy_reqs[m_req_count] = req;
        m_req_count++;
    }

    void RegisterAccount(const AccountInfo& account)
    {
        if(m_account_count >= 50) return;
        m_accounts[m_account_count] = account;
        m_account_count++;

        // Add to account-strategy mapping
        if(m_account_strat_count < 50)
        {
            m_account_ids[m_account_strat_count] = account.account_id;
            m_account_strategies[m_account_strat_count] = "";
            m_account_strat_count++;
        }

        Print("Router: Registered account ", account.account_id, " (", account.firm_key, " ", account.program_name, ")");
    }

    void UnregisterAccount(long account_id)
    {
        int idx = FindAccountIndex(account_id);
        if(idx < 0) return;

        // Clear strategy assignment
        if(m_accounts[idx].assigned_strategy != "")
        {
            int strat_idx = FindStrategyAssignment(m_accounts[idx].assigned_strategy);
            if(strat_idx >= 0)
            {
                // Remove by shifting
                for(int i = strat_idx; i < m_strategy_count - 1; i++)
                {
                    m_strategy_names[i] = m_strategy_names[i+1];
                    m_strategy_accounts[i] = m_strategy_accounts[i+1];
                }
                m_strategy_count--;
            }
        }

        // Remove account
        for(int i = idx; i < m_account_count - 1; i++)
            m_accounts[i] = m_accounts[i+1];
        m_account_count--;

        // Remove from account-strategy mapping
        int ast_idx = FindAccountStrategy(account_id);
        if(ast_idx >= 0)
        {
            for(int i = ast_idx; i < m_account_strat_count - 1; i++)
            {
                m_account_ids[i] = m_account_ids[i+1];
                m_account_strategies[i] = m_account_strategies[i+1];
            }
            m_account_strat_count--;
        }

        Print("Router: Unregistered account ", account_id);
    }

    void RegisterStrategy(const string& strategy_name)
    {
        int idx = FindStrategyReq(strategy_name);
        if(idx >= 0)
            Print("Router: Strategy available for routing: ", strategy_name);
        else
        {
            StrategyRequirements def;
            def.name = strategy_name;
            def.symbol = Symbol();
            def.timeframe = Period();
            AddStrategyReq(def);
            Print("Router: Strategy registered with defaults: ", strategy_name);
        }
    }

    void RouteSignal(const string& strategy_name, Signal& signal, RoutingDecision& decision)
    {
        decision.routed = false;
        decision.account_id = 0;
        decision.reason = "";
        decision.confidence = 0;
        decision.firm_key = "";
        decision.program_name = "";
        decision.phase = "";

        int req_idx = FindStrategyReq(strategy_name);
        if(req_idx < 0)
        {
            decision.reason = "Strategy not registered: " + strategy_name;
            return;
        }
        StrategyRequirements req = m_strategy_reqs[req_idx];

        // Check existing assignment
        int strat_idx = FindStrategyAssignment(strategy_name);
        if(strat_idx >= 0)
        {
            long existing_account = m_strategy_accounts[strat_idx];
            int acc_idx = FindAccountIndex(existing_account);
            if(acc_idx >= 0)
            {
                AccountInfo acc = m_accounts[acc_idx];
                if(acc.is_active && AccountMatchesStrategy(acc, req, signal))
                {
                    decision.routed = true; decision.account_id = existing_account;
                    decision.reason = "Existing assignment"; decision.confidence = 0.9;
                    decision.firm_key = acc.firm_key; decision.program_name = acc.program_name; decision.phase = acc.phase;
                    return;
                }
                else
                {
                    // Clear invalid assignment
                    m_strategy_names[strat_idx] = ""; m_strategy_accounts[strat_idx] = 0;
                    for(int i = strat_idx; i < m_strategy_count - 1; i++)
                    {
                        m_strategy_names[i] = m_strategy_names[i+1];
                        m_strategy_accounts[i] = m_strategy_accounts[i+1];
                    }
                    m_strategy_count--;
                    m_accounts[acc_idx].assigned_strategy = "";
                }
            }
        }

        // Find best account
        long best_account = FindBestAccount(req, signal, decision);
        if(best_account > 0)
        {
            decision.routed = true; decision.account_id = best_account;

            // Add assignment
            if(m_strategy_count < 100)
            {
                m_strategy_names[m_strategy_count] = strategy_name;
                m_strategy_accounts[m_strategy_count] = best_account;
                m_strategy_count++;
            }

            // Update account-strategy mapping
            int acc_idx = FindAccountIndex(best_account);
            if(acc_idx >= 0)
            {
                m_accounts[acc_idx].assigned_strategy = strategy_name;
                int ast_idx = FindAccountStrategy(best_account);
                if(ast_idx >= 0) m_account_strategies[ast_idx] = strategy_name;
                decision.firm_key = m_accounts[acc_idx].firm_key;
                decision.program_name = m_accounts[acc_idx].program_name;
                decision.phase = m_accounts[acc_idx].phase;
            }
        }
        else
        {
            decision.reason = "No suitable account found";
        }
    }

    bool AccountMatchesStrategy(const AccountInfo& acc, const StrategyRequirements& req, const Signal& signal)
    {
        if(!acc.is_active) return false;
        if(req.symbol != "" && req.symbol != signal.symbol && req.symbol != acc.symbol_filter) return false;
        if(req.timeframe != 0 && req.timeframe != acc.tf_filter) return false;
        if(req.min_account_size > 0 && acc.balance < req.min_account_size) return false;
        if(req.max_account_size > 0 && acc.balance > req.max_account_size) return false;

        if(m_firm_registry != NULL)
        {
            if(!m_firm_registry.AllowsEA(acc.firm_key, acc.program_name)) return false;
            if(req.requires_news_filter && !m_firm_registry.HasNewsFilter(acc.firm_key, acc.program_name)) return false;
            if(req.max_positions > 0)
            {
                int firm_max = m_firm_registry.GetMaxPositions(acc.firm_key, acc.program_name);
                if(req.max_positions > firm_max) return false;
            }
        }

        if(m_risk_manager != NULL)
        {
            AccountRiskState risk_state;
            if(m_risk_manager.GetAccountState(acc.account_id, risk_state))
                if(risk_state.killed) return false;
        }

        return true;
    }

    long FindBestAccount(StrategyRequirements& req, Signal& signal, RoutingDecision& decision)
    {
        long best_account = 0; double best_score = -1;

        for(int i = 0; i < m_account_count; i++)
        {
            AccountInfo acc = m_accounts[i];
            if(!AccountMatchesStrategy(acc, req, signal)) continue;
            if(acc.assigned_strategy != "" && acc.assigned_strategy != req.name) continue;
            if(!CheckDDCorrelation(acc, req)) continue;

            double score = CalculateAccountScore(acc, req, signal);
            if(score > best_score)
            {
                best_score = score; best_account = acc.account_id;
            }
        }

        if(best_account > 0)
        {
            decision.confidence = MathMin(best_score / 100.0, 1.0);
            decision.reason = "Best match score: " + DoubleToString(best_score, 1);
        }

        return best_account;
    }

    bool CheckDDCorrelation(const AccountInfo& acc, const StrategyRequirements& req)
    {
        for(int i = 0; i < m_strategy_count; i++)
        {
            string other_strat = m_strategy_names[i];
            long other_acc_id = m_strategy_accounts[i];
            if(other_acc_id == acc.account_id) continue;

            int other_acc_idx = FindAccountIndex(other_acc_id);
            if(other_acc_idx < 0) continue;
            if(m_accounts[other_acc_idx].firm_key != acc.firm_key) continue;

            double corr = GetDDCorrelation(req.name, other_strat);
            if(corr > 0.5)
            {
                Print("Router: DD correlation too high: ", req.name, " vs ", other_strat, " = ", corr);
                return false;
            }
        }
        return true;
    }

    double GetDDCorrelation(const string& strat1, const string& strat2)
    {
        double cached = GetCorrelation(strat1, strat2);
        if(cached >= 0) return cached;

        // Calculate default based on asset class
        int idx1 = FindStrategyReq(strat1);
        int idx2 = FindStrategyReq(strat2);
        if(idx1 < 0 || idx2 < 0) return 0.2;

        StrategyRequirements r1 = m_strategy_reqs[idx1];
        StrategyRequirements r2 = m_strategy_reqs[idx2];

        double corr = 0.0;
        if(r1.asset_class == r2.asset_class)
        {
            if(r1.symbol == r2.symbol) corr = 0.7;
            else corr = 0.4;
        }
        else if((r1.asset_class == "indices_futures" && r2.asset_class == "indices_cfd") ||
                (r1.asset_class == "indices_cfd" && r2.asset_class == "indices_futures"))
            corr = 0.6;
        else if((r1.asset_class == "metals_futures" && r2.asset_class == "metals_cfd") ||
                (r1.asset_class == "metals_cfd" && r2.asset_class == "metals_futures"))
            corr = 0.6;
        else if(r1.asset_class == "fx_major_cfd" || r2.asset_class == "fx_major_cfd")
            corr = 0.3;
        else
            corr = 0.2;

        SetCorrelationInternal(strat1, strat2, corr);
        return corr;
    }

    double CalculateAccountScore(const AccountInfo& acc, const StrategyRequirements& req, const Signal& signal)
    {
        double score = 50;

        if(m_firm_registry != NULL)
        {
            AccountAssignment dummy;
            dummy.firm_key = acc.firm_key;
            dummy.program_name = acc.program_name;
            dummy.starting_balance = acc.starting_balance;
            double ev = m_firm_registry.CalculateCoinFlipEVForAccount(dummy);
            score += ev * 1000;
        }

        if(req.min_account_size > 0)
        {
            double size_ratio = acc.balance / req.min_account_size;
            if(size_ratio >= 1.0 && size_ratio <= 2.0) score += 20;
            else if(size_ratio > 2.0) score += 10;
            else score -= 30;
        }

        if(acc.phase == "funded") score += 30;
        else if(acc.phase == "phase_2") score += 20;
        else if(acc.phase == "phase_1") score += 10;

        score += req.expected_sharpe * 20;

        if(acc.equity > 0 && acc.balance > 0)
        {
            double dd_pct = (acc.balance - acc.equity) / acc.balance;
            if(dd_pct < 0.02) score += 15;
            else if(dd_pct < 0.05) score += 5;
            else score -= 10;
        }

        if(m_risk_manager != NULL)
        {
            AccountRiskState risk_state = m_risk_manager.GetAccountState(acc.account_id);
            if(risk_state.account_id > 0)
            {
                if(risk_state.trades_today < 5) score += 10;
                else if(risk_state.trades_today < 10) score += 5;
                else score -= 5;
            }
        }

        if(req.symbol == signal.symbol) score += 10;
        if(req.timeframe != 0 && req.timeframe == (ENUM_TIMEFRAMES)Period()) score += 5;

        return score;
    }

    void Rebalance()
    {
        datetime now = TimeCurrent();
        if(now - m_last_rebalance < m_rebalance_interval_hours * 3600) return;

        Print("Router: Starting rebalance...");

        for(int i = m_strategy_count - 1; i >= 0; i--)
        {
            string strat = m_strategy_names[i];
            long acc_id = m_strategy_accounts[i];
            int acc_idx = FindAccountIndex(acc_id);
            if(acc_idx < 0 || !m_accounts[acc_idx].is_active)
            {
                // Remove assignment
                for(int j = i; j < m_strategy_count - 1; j++)
                {
                    m_strategy_names[j] = m_strategy_names[j+1];
                    m_strategy_accounts[j] = m_strategy_accounts[j+1];
                }
                m_strategy_count--;
                int ast_idx = FindAccountStrategy(acc_id);
                if(ast_idx >= 0) m_account_strategies[ast_idx] = "";
                Print("Router: Cleared assignment for ", strat, " (account inactive)");
            }
            else
            {
                int req_idx = FindStrategyReq(strat);
                if(req_idx >= 0)
                {
                    Signal dummy; dummy.symbol = m_strategy_reqs[req_idx].symbol;
                    if(!AccountMatchesStrategy(m_accounts[acc_idx], m_strategy_reqs[req_idx], dummy))
                    {
                        for(int j = i; j < m_strategy_count - 1; j++)
                        {
                            m_strategy_names[j] = m_strategy_names[j+1];
                            m_strategy_accounts[j] = m_strategy_accounts[j+1];
                        }
                        m_strategy_count--;
                        m_accounts[acc_idx].assigned_strategy = "";
                        int ast_idx = FindAccountStrategy(acc_id);
                        if(ast_idx >= 0) m_account_strategies[ast_idx] = "";
                        Print("Router: Cleared assignment for ", strat, " (no longer matches)");
                    }
                }
            }
        }

        m_last_rebalance = now;
        Print("Router: Rebalance complete");
    }

    long GetAccountForStrategy(const string& strategy_name)
    {
        int idx = FindStrategyAssignment(strategy_name);
        if(idx >= 0) return m_strategy_accounts[idx];
        return 0;
    }

    string GetStrategyForAccount(long account_id)
    {
        int idx = FindAccountStrategy(account_id);
        if(idx >= 0) return m_account_strategies[idx];
        return "";
    }

    void GetAssignments(string& strategies[], long& accounts[])
    {
        ArrayResize(strategies, m_strategy_count);
        ArrayResize(accounts, m_strategy_count);
        for(int i = 0; i < m_strategy_count; i++)
        {
            strategies[i] = m_strategy_names[i];
            accounts[i] = m_strategy_accounts[i];
        }
    }

    void SetDDCorrelation(const string& strat1, const string& strat2, double corr)
    {
        SetCorrelationInternal(strat1, strat2, corr);
    }

    void SetRebalanceInterval(int hours) { m_rebalance_interval_hours = hours; }

    int GetAccountCount() const { return m_account_count; }
    AccountInfo GetAccount(int index) const { return (index >= 0 && index < m_account_count) ? m_accounts[index] : AccountInfo(); }

    void UpdateAccountEquity(long account_id, double equity, double balance)
    {
        for(int i = 0; i < m_account_count; i++)
        {
            if(m_accounts[i].account_id == account_id)
            {
                m_accounts[i].equity = equity;
                m_accounts[i].balance = balance;
                break;
            }
        }
    }

    string GetStatus()
    {
        string status = "=== ROUTER STATUS ===\n";
        status += "Registered accounts: " + IntegerToString(m_account_count) + "\n";
        status += "Active assignments: " + IntegerToString(m_strategy_count) + "\n";
        status += "Registered strategies: " + IntegerToString(m_req_count) + "\n\n";

        for(int i = 0; i < m_account_count; i++)
        {
            AccountInfo acc = m_accounts[i];
            status += "Account " + IntegerToString(acc.account_id) + ": " + acc.firm_key + " " + acc.program_name + " " + acc.phase
                    + " Bal=" + DoubleToString(acc.balance, 0) + " Eq=" + DoubleToString(acc.equity, 0)
                    + " Strat=" + (acc.assigned_strategy == "" ? "NONE" : acc.assigned_strategy)
                    + " " + (acc.is_active ? "ACTIVE" : "INACTIVE") + "\n";
        }
        return status;
    }
};

//--- Global instance (defined in MetaEA.mq5)
extern CRouter g_router;

#endif // ROUTER_MQH