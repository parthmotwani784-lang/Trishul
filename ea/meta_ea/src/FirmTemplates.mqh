//+------------------------------------------------------------------+
//|                                                    FirmTemplates.mqh |
//|                         Trishul Meta EA                          |
//|                                                                  |
//|  All firm rules as MQL5 structs â€” parsed from config/firms.yaml  |
//+------------------------------------------------------------------+
#property copyright "Trishul 2024"
#property link      "https://github.com/trishul"
#property version   "1.00"
#property strict

#ifndef FIRM_TEMPLATES_MQH
#define FIRM_TEMPLATES_MQH

#include "StrategyInterface.mqh"

// Forward declaration for generated code
class CFirmTemplateRegistry;

//--- Phase rules
struct FirmPhaseRules
{
    double      target_pct;
    double      max_dd_pct;
    double      daily_dd_pct;
    int         min_days;
    int         max_days;
    double      profit_split;

    void FirmPhaseRules()
    {
        target_pct = 0; max_dd_pct = 0; daily_dd_pct = 0;
        min_days = 0; max_days = 0; profit_split = 0;
    }
};

//--- Funded account rules
struct FirmFundedRules
{
    double      profit_split;
    bool        scaling_plan;
    double      max_allocation;
    string      consistency_rule;
    string      payout_frequency;
    double      activation_fee;
    double      daily_dd_pct;
    double      max_dd_pct;

    void FirmFundedRules()
    {
        profit_split = 0; scaling_plan = false; max_allocation = 0;
        consistency_rule = ""; payout_frequency = ""; activation_fee = 0;
        daily_dd_pct = 0; max_dd_pct = 0;
    }
};

//--- Restrictions
struct FirmRestrictions
{
    bool        allow_bots;
    bool        allow_ea;
    int         max_positions;
    bool        news_filter;
    bool        weekend_hold;

    void FirmRestrictions()
    {
        allow_bots = true; allow_ea = true; max_positions = 200;
        news_filter = false; weekend_hold = true;
    }
};

//--- Program definition
struct FirmProgram
{
    string              name;
    double              fee;
    double              account_size;
    FirmPhaseRules      phase_1;
    FirmPhaseRules      phase_2;
    FirmFundedRules     funded;
    FirmRestrictions    restrictions;
    bool                is_one_step;

    void FirmProgram()
    {
        fee = 0; account_size = 0; is_one_step = false;
    }
};

//--- Complete firm template
struct FirmTemplate
{
    string              firm_name;
    string              display_name;
    FirmProgram         programs[20];
    int                 program_count;

    void FirmTemplate()
    {
        program_count = 0;
    }

    void AddProgram(FirmProgram& program)
    {
        if(program_count >= 20) return;
        programs[program_count] = program;
        program_count++;
    }

    bool GetProgram(const string& program_name, FirmProgram& program) const
    {
        for(int i = 0; i < program_count; i++)
        {
            if(programs[i].name == program_name)
            {
                program = programs[i];
                return true;
            }
        }
        return false;
    }

    FirmProgram GetBestProgram(double account_balance) const
    {
        FirmProgram best;
        double best_ev = -1;
        bool found = false;

        for(int i = 0; i < program_count; i++)
        {
            if(programs[i].account_size == account_balance || programs[i].account_size == 0)
            {
                double dd = programs[i].phase_1.max_dd_pct;
                double target = programs[i].phase_1.target_pct;
                if(programs[i].is_one_step) target = programs[i].phase_1.target_pct;

                if(target > 0 && dd > 0)
                {
                    double pass_prob = dd / (target + dd);
                    double ev = pass_prob * programs[i].funded.profit_split * dd * account_balance / programs[i].fee;
                    if(ev > best_ev)
                    {
                        best_ev = ev;
                        best = programs[i];
                        found = true;
                    }
                }
            }
        }
        return best;
    }

    // Non-const version for when we need to modify
    FirmProgram GetBestProgramNonConst(double account_balance)
    {
        FirmProgram best;
        double best_ev = -1;
        bool found = false;

        for(int i = 0; i < program_count; i++)
        {
            if(programs[i].account_size == account_balance || programs[i].account_size == 0)
            {
                double dd = programs[i].phase_1.max_dd_pct;
                double target = programs[i].phase_1.target_pct;
                if(programs[i].is_one_step) target = programs[i].phase_1.target_pct;

                if(target > 0 && dd > 0)
                {
                    double pass_prob = dd / (target + dd);
                    double ev = pass_prob * programs[i].funded.profit_split * dd * account_balance / programs[i].fee;
                    if(ev > best_ev)
                    {
                        best_ev = ev;
                        best = programs[i];
                        found = true;
                    }
                }
            }
        }
        return best;
    }
};

//--- Account assignment
struct AccountAssignment
{
    long                account_id;
    string              firm_key;
    string              program_name;
    string              phase;
    double              starting_balance;
    double              current_equity;
    datetime            start_date;
    int                 trading_days;
    double              peak_equity;
    double              daily_pnl;
    int                 trades_today;
    bool                is_active;
    string              strategy_name;

    void AccountAssignment()
    {
        account_id = 0; phase = "phase_1"; starting_balance = 0;
        current_equity = 0; start_date = 0; trading_days = 0;
        peak_equity = 0; daily_pnl = 0; trades_today = 0;
        is_active = false; strategy_name = "";
    }
};

//--- Helper functions for struct initialization
FirmPhaseRules MakePhaseRules(double target, double max_dd, double daily_dd, int min_days, int max_days, double split)
{
    FirmPhaseRules r;
    r.target_pct = target;
    r.max_dd_pct = max_dd;
    r.daily_dd_pct = daily_dd;
    r.min_days = min_days;
    r.max_days = max_days;
    r.profit_split = split;
    return r;
}

FirmFundedRules MakeFundedRules(double split, bool scaling, double max_alloc, const string consistency, const string freq, double fee,
                                double daily_dd = 0, double max_dd = 0)
{
    FirmFundedRules r;
    r.profit_split = split;
    r.scaling_plan = scaling;
    r.max_allocation = max_alloc;
    r.consistency_rule = consistency;
    r.payout_frequency = freq;
    r.activation_fee = fee;
    r.daily_dd_pct = daily_dd;
    r.max_dd_pct = max_dd;
    return r;
}

FirmRestrictions MakeRestrictions(bool bots, bool ea, int max_pos, bool news, bool weekend)
{
    FirmRestrictions r;
    r.allow_bots = bots;
    r.allow_ea = ea;
    r.max_positions = max_pos;
    r.news_filter = news;
    r.weekend_hold = weekend;
    return r;
}

FirmProgram MakeProgram(const string name, double fee, double acc_size,
                        const FirmPhaseRules& p1, const FirmPhaseRules& p2,
                        const FirmFundedRules& funded, const FirmRestrictions& restr, bool one_step)
{
    FirmProgram p;
    p.name = name;
    p.fee = fee;
    p.account_size = acc_size;
    p.phase_1 = p1;
    p.phase_2 = p2;
    p.funded = funded;
    p.restrictions = restr;
    p.is_one_step = one_step;
    return p;
}

//--- Firm Template Registry
class CFirmTemplateRegistry
{
private:
    FirmTemplate m_firms[20];
    int m_firm_count;
    bool m_loaded;

public:
    //--- Helper: Add a firm (public for generated code)
    void AddFirm(FirmTemplate& firm)
    {
        if(m_firm_count >= 20) return;
        m_firms[m_firm_count] = firm;
        m_firm_count++;
    }

    //--- Alias for generated code
    void AddFirmGenerated(FirmTemplate& firm) { AddFirm(firm); }

    //--- Public factory methods for generated code
    FirmTemplate CreateFTMO()
    {
        FirmTemplate ftmo;
        ftmo.firm_name = "ftmo";
        ftmo.display_name = "FTMO";

        FirmPhaseRules p1 = MakePhaseRules(0.10, 0.10, 0.05, 4, 0, 0);
        FirmPhaseRules p2 = MakePhaseRules(0.05, 0.10, 0.05, 4, 0, 0);
        FirmFundedRules funded = MakeFundedRules(0.80, true, 500000, "max_daily_pct_of_total_profit: 30", "biweekly", 0);
        FirmRestrictions restr = MakeRestrictions(true, true, 200, false, true);

        ftmo.AddProgram(MakeProgram("10K 2-Step", 155, 10000, p1, p2, funded, restr, false));
        ftmo.AddProgram(MakeProgram("25K 2-Step", 250, 25000, p1, p2, funded, restr, false));
        ftmo.AddProgram(MakeProgram("50K 2-Step", 345, 50000, p1, p2, funded, restr, false));
        ftmo.AddProgram(MakeProgram("100K 2-Step", 540, 100000, p1, p2, funded, restr, false));
        ftmo.AddProgram(MakeProgram("200K 2-Step", 1080, 200000, p1, p2, funded, restr, false));

        return ftmo;
    }

    //--- Public factory method for generated code
    FirmTemplate CreateFundedNext()
    {
        FirmTemplate fn;
        fn.firm_name = "fundednext";
        fn.display_name = "FundedNext";

        FirmPhaseRules p1_std = MakePhaseRules(0.10, 0.10, 0.05, 5, 0, 0);
        FirmPhaseRules p2_std = MakePhaseRules(0.05, 0.10, 0.05, 5, 0, 0);
        FirmFundedRules funded_std = MakeFundedRules(0.80, true, 300000, "max_daily_pct_of_total_profit: 30", "biweekly", 0);
        FirmRestrictions restr = MakeRestrictions(true, true, 200, false, true);

        fn.AddProgram(MakeProgram("100K 2-Step", 300, 100000, p1_std, p2_std, funded_std, restr, false));
        fn.AddProgram(MakeProgram("50K 2-Step", 150, 50000, p1_std, p2_std, funded_std, restr, false));

        FirmPhaseRules p1_stellar = MakePhaseRules(0.08, 0.10, 0.04, 5, 0, 0);
        FirmPhaseRules p2_stellar = MakePhaseRules(0.05, 0.10, 0.04, 5, 0, 0);
        FirmFundedRules funded_stellar = MakeFundedRules(0.90, true, 300000, "max_daily_pct_of_total_profit: 30", "biweekly", 0);
        fn.AddProgram(MakeProgram("Stellar 2-Step (100K)", 300, 100000, p1_stellar, p2_stellar, funded_stellar, restr, false));

        return fn;
    }

    //--- Public factory method for generated code
    FirmTemplate CreateApex()
    {
        FirmTemplate apex;
        apex.firm_name = "apex";
        apex.display_name = "Apex Trader Funding";

        FirmPhaseRules p1 = MakePhaseRules(0.06, 0.04, 0.03, 7, 0, 0);
        FirmPhaseRules p2 = MakePhaseRules(0.00, 0.00, 0.00, 0, 0, 0);
        FirmFundedRules funded = MakeFundedRules(0.90, true, 300000, "", "monthly", 0);
        FirmRestrictions restr = MakeRestrictions(true, true, 20, true, false);

        apex.AddProgram(MakeProgram("50K 1-Step", 77, 50000, p1, p2, funded, restr, true));
        apex.AddProgram(MakeProgram("100K 1-Step", 150, 100000, p1, p2, funded, restr, true));
        apex.AddProgram(MakeProgram("300K 1-Step", 300, 300000, p1, p2, funded, restr, true));

        return apex;
    }

    //--- Public factory method for generated code
    FirmTemplate CreateTopstep()
    {
        FirmTemplate ts;
        ts.firm_name = "topstep";
        ts.display_name = "Topstep";

        FirmPhaseRules p1 = MakePhaseRules(0.06, 0.03, 0.02, 5, 0, 0);
        FirmPhaseRules p2 = MakePhaseRules(0.00, 0.00, 0.00, 0, 0, 0);
        FirmFundedRules funded = MakeFundedRules(0.90, true, 300000, "", "monthly", 0);
        FirmRestrictions restr = MakeRestrictions(true, true, 15, true, false);

        ts.AddProgram(MakeProgram("50K 1-Step", 165, 50000, p1, p2, funded, restr, true));
        ts.AddProgram(MakeProgram("100K 1-Step", 165, 100000, p1, p2, funded, restr, true));
        ts.AddProgram(MakeProgram("150K 1-Step", 375, 150000, p1, p2, funded, restr, true));

        return ts;
    }

    //--- Public factory method for generated code
    FirmTemplate CreateGeneric2Step(const string firm_key, const string display_name, double fee, double acc_size,
                                    double p1_target, double p1_dd, double p1_daily_dd, int p1_days,
                                    double p2_target, double p2_dd, double p2_daily_dd, int p2_days,
                                    double split, double max_alloc, const string consistency,
                                    const string freq, int max_pos, bool news, bool weekend)
    {
        FirmTemplate f;
        f.firm_name = firm_key;
        f.display_name = display_name;

        FirmPhaseRules p1 = MakePhaseRules(p1_target, p1_dd, p1_daily_dd, p1_days, 0, 0);
        FirmPhaseRules p2 = MakePhaseRules(p2_target, p2_dd, p2_daily_dd, p2_days, 0, 0);
        FirmFundedRules funded = MakeFundedRules(split, true, max_alloc, consistency, freq, 0);
        FirmRestrictions restr = MakeRestrictions(true, true, max_pos, news, weekend);

        f.AddProgram(MakeProgram("100K 2-Step", fee, acc_size, p1, p2, funded, restr, false));
        return f;
    }

public:
    CFirmTemplateRegistry() { m_firm_count = 0; m_loaded = false; }

    void LoadAll()
    {
        if(m_loaded) return;

        // Load all firms from config/firms.yaml (auto-generated)
        LoadAllGenerated(this);

        m_loaded = true;
    }

    bool GetFirm(const string& firm_key, FirmTemplate& firm) const
    {
        for(int i = 0; i < m_firm_count; i++)
        {
            if(m_firms[i].firm_name == firm_key)
            {
                firm = m_firms[i];
                return true;
            }
        }
        return false;
    }

    bool GetFirmByDisplayName(const string& display_name, FirmTemplate& firm) const
    {
        for(int i = 0; i < m_firm_count; i++)
        {
            if(m_firms[i].display_name == display_name)
            {
                firm = m_firms[i];
                return true;
            }
        }
        return false;
    }

    void GetFirmKeys(string& keys[])
    {
        ArrayResize(keys, m_firm_count);
        for(int i = 0; i < m_firm_count; i++)
            keys[i] = m_firms[i].firm_name;
    }

    bool GetProgramForAccount(const string& firm_key, double account_size, FirmProgram& program) const
    {
        FirmTemplate firm;
        if(!GetFirm(firm_key, firm)) return false;
        for(int i = 0; i < firm.program_count; i++)
        {
            if(firm.programs[i].account_size == account_size)
            {
                program = firm.programs[i];
                return true;
            }
        }
        return false;
    }

    double CalculateCoinFlipEV(const FirmProgram& program, double account_balance) const
    {
        double dd = program.phase_1.max_dd_pct;
        double target = program.phase_1.target_pct;

        if(program.is_one_step)
        {
            if(target <= 0 || dd <= 0) return 0;
            double pass_prob = dd / (target + dd);
            return pass_prob * program.funded.profit_split * dd * account_balance / program.fee;
        }
        else
        {
            double dd2 = program.phase_2.max_dd_pct;
            double target2 = program.phase_2.target_pct;
            if(target <= 0 || dd <= 0 || target2 <= 0 || dd2 <= 0) return 0;
            double pass_prob1 = dd / (target + dd);
            double pass_prob2 = dd2 / (target2 + dd2);
            double pass_prob = pass_prob1 * pass_prob2;
            return pass_prob * program.funded.profit_split * dd * account_balance / program.fee;
        }
    }

    bool AllowsEA(const string& firm_key, const string& program_name) const
    {
        FirmTemplate firm; if(!GetFirm(firm_key, firm)) return false;
        FirmProgram prog; if(!firm.GetProgram(program_name, prog)) return false;
        return prog.restrictions.allow_ea;
    }

    bool AllowsBots(const string& firm_key, const string& program_name) const
    {
        FirmTemplate firm; if(!GetFirm(firm_key, firm)) return false;
        FirmProgram prog; if(!firm.GetProgram(program_name, prog)) return false;
        return prog.restrictions.allow_bots;
    }

    int GetMaxPositions(const string& firm_key, const string& program_name) const
    {
        FirmTemplate firm; if(!GetFirm(firm_key, firm)) return 200;
        FirmProgram prog; if(!firm.GetProgram(program_name, prog)) return 200;
        return prog.restrictions.max_positions;
    }

    bool HasNewsFilter(const string& firm_key, const string& program_name) const
    {
        FirmTemplate firm; if(!GetFirm(firm_key, firm)) return false;
        FirmProgram prog; if(!firm.GetProgram(program_name, prog)) return false;
        return prog.restrictions.news_filter;
    }

    bool AllowsWeekendHold(const string& firm_key, const string& program_name) const
    {
        FirmTemplate firm; if(!GetFirm(firm_key, firm)) return true;
        FirmProgram prog; if(!firm.GetProgram(program_name, prog)) return true;
        return prog.restrictions.weekend_hold;
    }

    double GetDailyDDLimit(const string& firm_key, const string& program_name, const string& phase) const
    {
        FirmTemplate firm;
        if(!GetFirm(firm_key, firm)) return 0.05;
        FirmProgram prog;
        if(!firm.GetProgram(program_name, prog)) return 0.05;
        if(phase == "phase_1") return prog.phase_1.daily_dd_pct;
        else if(phase == "phase_2") return prog.phase_2.daily_dd_pct;
        else return prog.funded.daily_dd_pct;
    }

    double GetMaxDDLimit(const string& firm_key, const string& program_name, const string& phase) const
    {
        FirmTemplate firm;
        if(!GetFirm(firm_key, firm)) return 0.10;
        FirmProgram prog;
        if(!firm.GetProgram(program_name, prog)) return 0.10;
        if(phase == "phase_1") return prog.phase_1.max_dd_pct;
        else if(phase == "phase_2") return prog.phase_2.max_dd_pct;
        else return prog.funded.max_dd_pct;
    }

    double GetProfitTarget(const string& firm_key, const string& program_name, const string& phase) const
    {
        FirmTemplate firm; if(!GetFirm(firm_key, firm)) return 0;
        FirmProgram prog; if(!firm.GetProgram(program_name, prog)) return 0;
        if(phase == "phase_1") return prog.phase_1.target_pct;
        else if(phase == "phase_2") return prog.phase_2.target_pct;
        else return 0;
    }

    int GetMinTradingDays(const string& firm_key, const string& program_name, const string& phase) const
    {
        FirmTemplate firm; if(!GetFirm(firm_key, firm)) return 4;
        FirmProgram prog; if(!firm.GetProgram(program_name, prog)) return 4;
        if(phase == "phase_1") return prog.phase_1.min_days;
        else if(phase == "phase_2") return prog.phase_2.min_days;
        else return 0;
    }

    double GetProfitSplit(const string& firm_key, const string& program_name) const
    {
        FirmTemplate firm; if(!GetFirm(firm_key, firm)) return 0.80;
        FirmProgram prog; if(!firm.GetProgram(program_name, prog)) return 0.80;
        return prog.funded.profit_split;
    }

    string GetConsistencyRule(const string& firm_key, const string& program_name) const
    {
        FirmTemplate firm; if(!GetFirm(firm_key, firm)) return "";
        FirmProgram prog; if(!firm.GetProgram(program_name, prog)) return "";
        return prog.funded.consistency_rule;
    }

    bool HasScalingPlan(const string& firm_key, const string& program_name) const
    {
        FirmTemplate firm; if(!GetFirm(firm_key, firm)) return false;
        FirmProgram prog; if(!firm.GetProgram(program_name, prog)) return false;
        return prog.funded.scaling_plan;
    }

    double GetMaxAllocation(const string& firm_key, const string& program_name) const
    {
        FirmTemplate firm; if(!GetFirm(firm_key, firm)) return 500000;
        FirmProgram prog; if(!firm.GetProgram(program_name, prog)) return 500000;
        return prog.funded.max_allocation;
    }

    string GetPayoutFrequency(const string& firm_key, const string& program_name) const
    {
        FirmTemplate firm; if(!GetFirm(firm_key, firm)) return "biweekly";
        FirmProgram prog; if(!firm.GetProgram(program_name, prog)) return "biweekly";
        return prog.funded.payout_frequency;
    }

    double CalculateCoinFlipEVForAccount(AccountAssignment& acc) const
    {
        FirmProgram prog;
        if(GetProgramForAccount(acc.firm_key, acc.starting_balance, prog))
            return CalculateCoinFlipEV(prog, acc.starting_balance);
        return 0;
    }
};
 // Include generated code AFTER class is fully defined
#include "FirmTemplates_Generated.mqh"


//--- Global instance declaration (defined in MetaEA.mq5)
extern CFirmTemplateRegistry g_firm_registry;

#endif // FIRM_TEMPLATES_MQH


