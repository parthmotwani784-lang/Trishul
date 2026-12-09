//+------------------------------------------------------------------+
//|                                              FirmTemplates_Generated.mqh |
//|                         Trishul Meta EA                          |
//|                                                                  |
//|  AUTO-GENERATED FROM config/firms.yaml — DO NOT EDIT MANUALLY    |
//|  Run scripts/generate_firm_templates.py to regenerate            |
//+------------------------------------------------------------------+
#property copyright "Trishul 2025"
#property link      "https://github.com/trishul"
#property version   "1.00"
#property strict

#ifndef FIRM_TEMPLATES_GENERATED_MQH
#define FIRM_TEMPLATES_GENERATED_MQH

#include "FirmTemplates.mqh"

//--- LoadAllGenerated: Populate registry with all firms from config/firms.yaml
void LoadAllGenerated(CFirmTemplateRegistry& registry)
{
    // This function is called from CFirmTemplateRegistry::LoadAll()

    //--- FTMO (ftmo)
    FirmTemplate ftmo;
    ftmo.firm_name = "ftmo";
    ftmo.display_name = "FTMO";

    // Program: 10K 2-Step
    {
      FirmPhaseRules p1 = MakePhaseRules(0.10, 0.10, 0.05, 4, 0, 0);
      FirmPhaseRules p2 = MakePhaseRules(0.05, 0.10, 0.05, 4, 0, 0);
      FirmFundedRules f = MakeFundedRules(0.80, true, 500000, "max_daily_pct_of_total_profit: 30", "biweekly", 0, 0.05, 0.10);
      FirmRestrictions r = MakeRestrictions(true, true, 200, false, true);
    ftmo.AddProgram(MakeProgram("10K 2-Step", 155, 10000, p1, p2, f, r, false));
    }

    // Program: 25K 2-Step
    {
      FirmPhaseRules p1 = MakePhaseRules(0.10, 0.10, 0.05, 4, 0, 0);
      FirmPhaseRules p2 = MakePhaseRules(0.05, 0.10, 0.05, 4, 0, 0);
      FirmFundedRules f = MakeFundedRules(0.80, true, 500000, "max_daily_pct_of_total_profit: 30", "biweekly", 0, 0.05, 0.10);
      FirmRestrictions r = MakeRestrictions(true, true, 200, false, true);
    ftmo.AddProgram(MakeProgram("25K 2-Step", 250, 25000, p1, p2, f, r, false));
    }

    // Program: 50K 2-Step
    {
      FirmPhaseRules p1 = MakePhaseRules(0.10, 0.10, 0.05, 4, 0, 0);
      FirmPhaseRules p2 = MakePhaseRules(0.05, 0.10, 0.05, 4, 0, 0);
      FirmFundedRules f = MakeFundedRules(0.80, true, 500000, "max_daily_pct_of_total_profit: 30", "biweekly", 0, 0.05, 0.10);
      FirmRestrictions r = MakeRestrictions(true, true, 200, false, true);
    ftmo.AddProgram(MakeProgram("50K 2-Step", 345, 50000, p1, p2, f, r, false));
    }

    // Program: 100K 2-Step
    {
      FirmPhaseRules p1 = MakePhaseRules(0.10, 0.10, 0.05, 4, 0, 0);
      FirmPhaseRules p2 = MakePhaseRules(0.05, 0.10, 0.05, 4, 0, 0);
      FirmFundedRules f = MakeFundedRules(0.80, true, 500000, "max_daily_pct_of_total_profit: 30", "biweekly", 0, 0.05, 0.10);
      FirmRestrictions r = MakeRestrictions(true, true, 200, false, true);
    ftmo.AddProgram(MakeProgram("100K 2-Step", 540, 100000, p1, p2, f, r, false));
    }

    // Program: 200K 2-Step
    {
      FirmPhaseRules p1 = MakePhaseRules(0.10, 0.10, 0.05, 4, 0, 0);
      FirmPhaseRules p2 = MakePhaseRules(0.05, 0.10, 0.05, 4, 0, 0);
      FirmFundedRules f = MakeFundedRules(0.80, true, 500000, "max_daily_pct_of_total_profit: 30", "biweekly", 0, 0.05, 0.10);
      FirmRestrictions r = MakeRestrictions(true, true, 200, false, true);
    ftmo.AddProgram(MakeProgram("200K 2-Step", 1080, 200000, p1, p2, f, r, false));
    }

    registry.AddFirmGenerated(ftmo);

    //--- FundedNext (fundednext)
    FirmTemplate fundednext;
    fundednext.firm_name = "fundednext";
    fundednext.display_name = "FundedNext";

    // Program: 100K 2-Step
    {
      FirmPhaseRules p1 = MakePhaseRules(0.10, 0.10, 0.05, 5, 0, 0);
      FirmPhaseRules p2 = MakePhaseRules(0.05, 0.10, 0.05, 5, 0, 0);
      FirmFundedRules f = MakeFundedRules(0.80, true, 300000, "max_daily_pct_of_total_profit: 30", "biweekly", 0, 0.05, 0.10);
      FirmRestrictions r = MakeRestrictions(true, true, 200, false, true);
    fundednext.AddProgram(MakeProgram("100K 2-Step", 300, 100000, p1, p2, f, r, false));
    }

    // Program: 50K 2-Step
    {
      FirmPhaseRules p1 = MakePhaseRules(0.10, 0.10, 0.05, 5, 0, 0);
      FirmPhaseRules p2 = MakePhaseRules(0.05, 0.10, 0.05, 5, 0, 0);
      FirmFundedRules f = MakeFundedRules(0.80, true, 300000, "max_daily_pct_of_total_profit: 30", "biweekly", 0, 0.05, 0.10);
      FirmRestrictions r = MakeRestrictions(true, true, 200, false, true);
    fundednext.AddProgram(MakeProgram("50K 2-Step", 150, 50000, p1, p2, f, r, false));
    }

    // Program: Stellar 2-Step (100K)
    {
      FirmPhaseRules p1 = MakePhaseRules(0.08, 0.10, 0.04, 5, 0, 0);
      FirmPhaseRules p2 = MakePhaseRules(0.05, 0.10, 0.04, 5, 0, 0);
      FirmFundedRules f = MakeFundedRules(0.90, true, 300000, "max_daily_pct_of_total_profit: 30", "biweekly", 0, 0.04, 0.10);
      FirmRestrictions r = MakeRestrictions(true, true, 200, false, true);
    fundednext.AddProgram(MakeProgram("Stellar 2-Step (100K)", 300, 100000, p1, p2, f, r, false));
    }

    registry.AddFirmGenerated(fundednext);

    //--- Apex Trader Funding (apex)
    FirmTemplate apex;
    apex.firm_name = "apex";
    apex.display_name = "Apex Trader Funding";

    // Program: 50K 1-Step
    {
      FirmPhaseRules p1 = MakePhaseRules(0.06, 0.04, 0.03, 7, 0, 0);
      FirmPhaseRules p2 = MakePhaseRules(0, 0, 0, 0, 0, 0);
      FirmFundedRules f = MakeFundedRules(0.90, true, 300000, "", "monthly", 0, 0.03, 0.04);
      FirmRestrictions r = MakeRestrictions(true, true, 20, true, false);
    apex.AddProgram(MakeProgram("50K 1-Step", 77, 50000, p1, p2, f, r, true));
    }

    // Program: 100K 1-Step
    {
      FirmPhaseRules p1 = MakePhaseRules(0.06, 0.04, 0.03, 7, 0, 0);
      FirmPhaseRules p2 = MakePhaseRules(0, 0, 0, 0, 0, 0);
      FirmFundedRules f = MakeFundedRules(0.90, true, 300000, "", "monthly", 0, 0.03, 0.04);
      FirmRestrictions r = MakeRestrictions(true, true, 20, true, false);
    apex.AddProgram(MakeProgram("100K 1-Step", 150, 100000, p1, p2, f, r, true));
    }

    // Program: 300K 1-Step
    {
      FirmPhaseRules p1 = MakePhaseRules(0.06, 0.04, 0.03, 7, 0, 0);
      FirmPhaseRules p2 = MakePhaseRules(0, 0, 0, 0, 0, 0);
      FirmFundedRules f = MakeFundedRules(0.90, true, 300000, "", "monthly", 0, 0.03, 0.04);
      FirmRestrictions r = MakeRestrictions(true, true, 20, true, false);
    apex.AddProgram(MakeProgram("300K 1-Step", 300, 300000, p1, p2, f, r, true));
    }

    registry.AddFirmGenerated(apex);

    //--- Topstep (topstep)
    FirmTemplate topstep;
    topstep.firm_name = "topstep";
    topstep.display_name = "Topstep";

    // Program: 50K 1-Step
    {
      FirmPhaseRules p1 = MakePhaseRules(0.06, 0.03, 0.02, 5, 0, 0);
      FirmPhaseRules p2 = MakePhaseRules(0, 0, 0, 0, 0, 0);
      FirmFundedRules f = MakeFundedRules(0.90, true, 300000, "", "monthly", 0, 0.02, 0.03);
      FirmRestrictions r = MakeRestrictions(true, true, 15, true, false);
    topstep.AddProgram(MakeProgram("50K 1-Step", 165, 50000, p1, p2, f, r, true));
    }

    // Program: 100K 1-Step
    {
      FirmPhaseRules p1 = MakePhaseRules(0.06, 0.03, 0.02, 5, 0, 0);
      FirmPhaseRules p2 = MakePhaseRules(0, 0, 0, 0, 0, 0);
      FirmFundedRules f = MakeFundedRules(0.90, true, 300000, "", "monthly", 0, 0.02, 0.03);
      FirmRestrictions r = MakeRestrictions(true, true, 15, true, false);
    topstep.AddProgram(MakeProgram("100K 1-Step", 165, 100000, p1, p2, f, r, true));
    }

    // Program: 150K 1-Step
    {
      FirmPhaseRules p1 = MakePhaseRules(0.06, 0.03, 0.02, 5, 0, 0);
      FirmPhaseRules p2 = MakePhaseRules(0, 0, 0, 0, 0, 0);
      FirmFundedRules f = MakeFundedRules(0.90, true, 300000, "", "monthly", 0, 0.02, 0.03);
      FirmRestrictions r = MakeRestrictions(true, true, 15, true, false);
    topstep.AddProgram(MakeProgram("150K 1-Step", 375, 150000, p1, p2, f, r, true));
    }

    registry.AddFirmGenerated(topstep);

    //--- Tradeify (tradeify)
    FirmTemplate tradeify;
    tradeify.firm_name = "tradeify";
    tradeify.display_name = "Tradeify";

    // Program: 100K 2-Step
    {
      FirmPhaseRules p1 = MakePhaseRules(0.08, 0.10, 0.05, 4, 0, 0);
      FirmPhaseRules p2 = MakePhaseRules(0.05, 0.10, 0.05, 4, 0, 0);
      FirmFundedRules f = MakeFundedRules(0.80, true, 400000, "max_daily_pct_of_total_profit: 30", "biweekly", 0, 0.05, 0.10);
      FirmRestrictions r = MakeRestrictions(true, true, 200, false, true);
    tradeify.AddProgram(MakeProgram("100K 2-Step", 297, 100000, p1, p2, f, r, false));
    }

    registry.AddFirmGenerated(tradeify);

    //--- The Trading Pit (thetradingpit)
    FirmTemplate thetradingpit;
    thetradingpit.firm_name = "thetradingpit";
    thetradingpit.display_name = "The Trading Pit";

    // Program: 100K 2-Step
    {
      FirmPhaseRules p1 = MakePhaseRules(0.08, 0.10, 0.05, 4, 0, 0);
      FirmPhaseRules p2 = MakePhaseRules(0.05, 0.10, 0.05, 4, 0, 0);
      FirmFundedRules f = MakeFundedRules(0.80, true, 500000, "max_daily_pct_of_total_profit: 30", "biweekly", 0, 0.05, 0.10);
      FirmRestrictions r = MakeRestrictions(true, true, 200, false, true);
    thetradingpit.AddProgram(MakeProgram("100K 2-Step", 349, 100000, p1, p2, f, r, false));
    }

    registry.AddFirmGenerated(thetradingpit);

    //--- Funding Pips (fundingpips)
    FirmTemplate fundingpips;
    fundingpips.firm_name = "fundingpips";
    fundingpips.display_name = "Funding Pips";

    // Program: 100K 2-Step
    {
      FirmPhaseRules p1 = MakePhaseRules(0.08, 0.10, 0.05, 4, 0, 0);
      FirmPhaseRules p2 = MakePhaseRules(0.05, 0.10, 0.05, 4, 0, 0);
      FirmFundedRules f = MakeFundedRules(0.80, true, 400000, "max_daily_pct_of_total_profit: 30", "biweekly", 0, 0.05, 0.10);
      FirmRestrictions r = MakeRestrictions(true, true, 200, false, true);
    fundingpips.AddProgram(MakeProgram("100K 2-Step", 297, 100000, p1, p2, f, r, false));
    }

    registry.AddFirmGenerated(fundingpips);

    //--- Hola Prime (holaprime)
    FirmTemplate holaprime;
    holaprime.firm_name = "holaprime";
    holaprime.display_name = "Hola Prime";

    // Program: 100K 2-Step
    {
      FirmPhaseRules p1 = MakePhaseRules(0.08, 0.10, 0.05, 4, 0, 0);
      FirmPhaseRules p2 = MakePhaseRules(0.05, 0.10, 0.05, 4, 0, 0);
      FirmFundedRules f = MakeFundedRules(0.80, true, 500000, "max_daily_pct_of_total_profit: 30", "biweekly", 0, 0.05, 0.10);
      FirmRestrictions r = MakeRestrictions(true, true, 200, false, true);
    holaprime.AddProgram(MakeProgram("100K 2-Step", 297, 100000, p1, p2, f, r, false));
    }

    registry.AddFirmGenerated(holaprime);

    //--- Fintokei (fintokei)
    FirmTemplate fintokei;
    fintokei.firm_name = "fintokei";
    fintokei.display_name = "Fintokei";

    // Program: 100K 2-Step
    {
      FirmPhaseRules p1 = MakePhaseRules(0.08, 0.10, 0.05, 4, 0, 0);
      FirmPhaseRules p2 = MakePhaseRules(0.05, 0.10, 0.05, 4, 0, 0);
      FirmFundedRules f = MakeFundedRules(0.80, true, 500000, "max_daily_pct_of_total_profit: 30", "biweekly", 0, 0.05, 0.10);
      FirmRestrictions r = MakeRestrictions(true, true, 200, false, true);
    fintokei.AddProgram(MakeProgram("100K 2-Step", 349, 100000, p1, p2, f, r, false));
    }

    registry.AddFirmGenerated(fintokei);

    //--- Hantec Markets (hantec)
    FirmTemplate hantec;
    hantec.firm_name = "hantec";
    hantec.display_name = "Hantec Markets";

    // Program: 100K 2-Step
    {
      FirmPhaseRules p1 = MakePhaseRules(0.08, 0.10, 0.05, 4, 0, 0);
      FirmPhaseRules p2 = MakePhaseRules(0.05, 0.10, 0.05, 4, 0, 0);
      FirmFundedRules f = MakeFundedRules(0.80, true, 400000, "max_daily_pct_of_total_profit: 30", "biweekly", 0, 0.05, 0.10);
      FirmRestrictions r = MakeRestrictions(true, true, 200, false, true);
    hantec.AddProgram(MakeProgram("100K 2-Step", 297, 100000, p1, p2, f, r, false));
    }

    registry.AddFirmGenerated(hantec);

    //--- Fexify (fexify)
    FirmTemplate fexify;
    fexify.firm_name = "fexify";
    fexify.display_name = "Fexify";

    // Program: 100K 2-Step
    {
      FirmPhaseRules p1 = MakePhaseRules(0.08, 0.10, 0.05, 4, 0, 0);
      FirmPhaseRules p2 = MakePhaseRules(0.05, 0.10, 0.05, 4, 0, 0);
      FirmFundedRules f = MakeFundedRules(0.80, true, 400000, "max_daily_pct_of_total_profit: 30", "biweekly", 0, 0.05, 0.10);
      FirmRestrictions r = MakeRestrictions(true, true, 200, false, true);
    fexify.AddProgram(MakeProgram("100K 2-Step", 297, 100000, p1, p2, f, r, false));
    }

    registry.AddFirmGenerated(fexify);

    //--- Eightcap (eightcap)
    FirmTemplate eightcap;
    eightcap.firm_name = "eightcap";
    eightcap.display_name = "Eightcap";

    // Program: 100K 2-Step
    {
      FirmPhaseRules p1 = MakePhaseRules(0.08, 0.10, 0.05, 4, 0, 0);
      FirmPhaseRules p2 = MakePhaseRules(0.05, 0.10, 0.05, 4, 0, 0);
      FirmFundedRules f = MakeFundedRules(0.80, true, 400000, "max_daily_pct_of_total_profit: 30", "biweekly", 0, 0.05, 0.10);
      FirmRestrictions r = MakeRestrictions(true, true, 200, false, true);
    eightcap.AddProgram(MakeProgram("100K 2-Step", 297, 100000, p1, p2, f, r, false));
    }

    registry.AddFirmGenerated(eightcap);

    //--- Darwinex (darwinex)
    FirmTemplate darwinex;
    darwinex.firm_name = "darwinex";
    darwinex.display_name = "Darwinex";

    // Program: DarwinIA (No Fee)
    {
      FirmPhaseRules p1 = MakePhaseRules(0.05, 0.10, 0.05, 15, 0, 0);
      FirmPhaseRules p2 = MakePhaseRules(0, 0, 0, 0, 0, 0);
      FirmFundedRules f = MakeFundedRules(0.15, true, 1000000, "", "monthly", 0, 0.05, 0.10);
      FirmRestrictions r = MakeRestrictions(true, true, 200, false, true);
    darwinex.AddProgram(MakeProgram("DarwinIA (No Fee)", 0, 15000, p1, p2, f, r, true));
    }

    registry.AddFirmGenerated(darwinex);

    //--- Perpetual/Instant Category (perpetual_firms)
    FirmTemplate perpetual_firms;
    perpetual_firms.firm_name = "perpetual_firms";
    perpetual_firms.display_name = "Perpetual/Instant Category";

    // Program: Instant 100K (Generic)
    {
      FirmPhaseRules p1 = MakePhaseRules(0.10, 0.10, 0.05, 0, 0, 0);
      FirmPhaseRules p2 = MakePhaseRules(0, 0, 0, 0, 0, 0);
      FirmFundedRules f = MakeFundedRules(0.80, false, 100000, "", "monthly", 0, 0.05, 0.10);
      FirmRestrictions r = MakeRestrictions(true, true, 200, false, true);
    perpetual_firms.AddProgram(MakeProgram("Instant 100K (Generic)", 15, 100000, p1, p2, f, r, true));
    }

    registry.AddFirmGenerated(perpetual_firms);

    Print("Firm templates loaded from YAML: ", GetFirmCount(), " firms");
}

//--- GetFirmCount: Return number of firms loaded
int GetFirmCount()
{
    return 14;
}
#endif // FIRM_TEMPLATES_GENERATED_MQH
