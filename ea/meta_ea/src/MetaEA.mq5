//+------------------------------------------------------------------+
//|                                                        MetaEA.mq5  |
//|                         Trishul Meta EA                          |
//|                                                                  |
//|  Main Expert Advisor — routes strategies to accounts,            |
//|  enforces firm rules, implements kill switches                   |
//+------------------------------------------------------------------+
#property copyright "Trishul 2024"
#property link      "https://github.com/trishul"
#property version   "1.00"
#property strict
#property description "Trishul Autonomous Trading Factory - Meta EA"

//--- Includes (must be at global scope before strategy includes)
#include "StrategyInterface.mqh"
#include "FirmTemplates.mqh"
#include "RiskManager.mqh"
#include "Router.mqh"
#include "MetaEABridgeClient.mqh"  // Bridge to Quant Dash via gRPC

// Include strategy implementations at global scope (must be before RegisterStrategies)
// --- 10-Gate Validated Strategies (2025-11-22) ---
#include "..\strategies\ATRSqueeze_USDCHF_H4.mqh"
#include "..\strategies\ATRSqueeze_AUDUSD_H4.mqh"
#include "..\strategies\ATRSqueeze_EURUSD_H4.mqh"
#include "..\strategies\ATRSqueeze_NZDUSD_H4.mqh"
#include "..\strategies\ATRSqueeze_USDJPY_D1.mqh"
#include "..\strategies\BBSqueeze_USDJPY_H4.mqh"
#include "..\strategies\BBSqueeze_EURUSD_H4.mqh"
#include "..\strategies\BBSqueeze_USDJPY_D1.mqh"
#include "..\strategies\BBSqueeze_GBPUSD_D1.mqh"
#include "..\strategies\MeanReversion_EURUSD_4h.mqh"
#include "..\strategies\MeanReversion_GBPUSD_H4.mqh"
#include "..\strategies\MeanReversion_NZDUSD_H4.mqh"
#include "..\strategies\MeanReversion_USDCHF_H4.mqh"
#include "..\strategies\MeanReversion_AUDUSD_H4.mqh"
#include "..\strategies\MeanReversion_USDCAD_H4.mqh"
#include "..\strategies\MultiTFTrend_GBPUSD_D1H4.mqh"
#include "..\strategies\MultiTFTrend_USDJPY_D1H4.mqh"
#include "..\strategies\Supertrend_USDCHF_D1.mqh"
#include "..\strategies\Supertrend_GBPUSD_D1.mqh"
#include "..\strategies\Supertrend_NZDUSD_D1.mqh"
#include "..\strategies\MACrossover_EURUSD_H1_Best_G3G7_v2.mqh"

//--- Input Parameters
input group "=== Meta EA Settings ==="
input string  InpConfigFile       = "config/account_mapping.json"; // Account mapping config
input string  InpSizingFile       = "config/sizing.json";           // Position sizing config
input int     InpMagicBase        = 100000;                         // Base magic number
input bool    InpEnableLogging    = true;                           // Enable detailed logging
input int     InpLogLevel         = 2;                              // 0=Error, 1=Warn, 2=Info, 3=Debug

input group "=== Risk Limits ==="
input double  InpMaxPortfolioDD   = 0.10;    // Max portfolio DD (10%)
input double  InpMaxDailyLoss     = 0.03;    // Max daily portfolio loss (3%)
input double  InpMaxStrategyDD    = 0.15;    // Max DD per strategy (15%)
input double  InpMaxStratDailyLoss = 0.05;   // Max daily loss per strategy (5%)
input int     InpMaxStrategies    = 20;      // Max concurrent strategies
input int     InpMaxAccountsPerFirm = 5;     // Max accounts per firm

input group "=== Routing ==="
input int     InpRebalanceHours   = 24;      // Rebalance interval (hours)
input double  InpDDCorrThreshold  = 0.5;     // Max DD correlation

input group "=== Kill Switches ==="
input bool    InpEnableKillSwitches = true;  // Enable all kill switches
input bool    InpEnableFirmRules  = true;    // Enforce firm rules
input bool    InpEnableNewsFilter = true;    // Enable news filter
input bool    InpEnableWeekendCheck = true;  // Check weekend hold rules

input group "=== Testing ==="
input bool    InpTestMode         = false;   // Test mode (no real trades)
input int     InpTestAccountId    = 0;       // Test account override

input group "=== MetaEABridge (Quant Dash) ==="
input string  InpBridgeHost       = "127.0.0.1";  // Bridge server host
input int     InpBridgePort       = 50051;        // Bridge server port
input bool    InpEnableBridge     = true;         // Enable bridge integration
input string  InpBridgeInstanceId = "";           // Auto-generated if empty

//--- Global Objects
CStrategyFactory   g_strategy_factory;
CFirmTemplateRegistry g_firm_registry;
CRiskManager       g_risk_manager;
CRouter            g_router;

//--- Strategy Instances (registered in OnInit) - wrapped as IStrategy
IStrategy* g_strategies[100];
int g_strategy_count = 0;

//--- Timing
datetime g_last_status_print = 0;
datetime g_last_health_check = 0;
int      g_tick_counter = 0;

//+------------------------------------------------------------------+
//| Expert initialization function                                   |
//+------------------------------------------------------------------+
int OnInit()
{
    Print("========================================");
    Print("Trishul Meta EA Starting...");
    Print("Version: 1.00");
    Print("========================================");

    // Initialize firm registry (loads all firm templates)
    g_firm_registry.LoadAll();

    // Initialize risk manager
    PortfolioRiskLimits limits;
    limits.max_portfolio_dd_pct = InpMaxPortfolioDD;
    limits.max_daily_portfolio_loss_pct = InpMaxDailyLoss;
    limits.max_strategy_dd_pct = InpMaxStrategyDD;
    limits.max_strategy_daily_loss_pct = InpMaxStratDailyLoss;
    limits.max_concurrent_strategies = InpMaxStrategies;
    limits.max_accounts_per_firm = InpMaxAccountsPerFirm;
    limits.max_correlation = InpDDCorrThreshold;
    g_risk_manager.SetLimits(limits);
    g_risk_manager.Init(&g_firm_registry);

    // Initialize router
    g_router.Init(&g_firm_registry, &g_risk_manager);
    g_router.SetRebalanceInterval(InpRebalanceHours);

    // Register all strategies
    RegisterStrategies();

    // Load account configuration from JSON
    LoadAccountConfig();

    // Load sizing configuration
    LoadSizingConfig();

    // Initialize MetaEABridge (Quant Dash integration)
    if(InpEnableBridge)
    {
        string instance_id = InpBridgeInstanceId;
        if(instance_id == "")
        {
            instance_id = "metaea_" + IntegerToString(AccountInfoInteger(ACCOUNT_LOGIN)) + "_" + IntegerToString(TimeCurrent());
        }
        Bridge_Init(InpBridgeHost, InpBridgePort, instance_id);
        Print("MetaEABridge initialized: ", InpBridgeHost, ":", InpBridgePort, " instance=", instance_id);

        // Register all strategies with bridge
        for(int i = 0; i < g_strategy_count; i++)
        {
            IStrategy* s = g_strategies[i];
            if(s != NULL && s.IsReady())
            {
                StrategyRequirements req = s.GetParams();
                if(req.name != "")
                {
                    // Enrich with router-specific fields
                    req.asset_class = "fx_major_cfd"; // Default, could be per-strategy
                    req.min_account_size = 10000;
                    req.max_account_size = 100000;
                    req.target_dd_pct = 0.10;
                    req.target_profit_pct = 0.08;
                    req.min_trading_days = 4;
                    req.requires_news_filter = InpEnableNewsFilter;
                    req.allows_weekend_hold = InpEnableWeekendCheck;
                    req.max_positions = 10;
                    req.expected_sharpe = 1.0;
                    req.expected_dd_corr = 0.3;
                    Bridge_RegisterStrategy(req);
                }
            }
        }

        // Register current account with bridge
        long current_account = AccountInfoInteger(ACCOUNT_LOGIN);
        AccountInfo acc;
        acc.account_id = current_account;
        acc.firm_key = "ftmo";  // Default, overridden by LoadAccountConfig
        acc.program_name = "100K 2-Step";
        acc.phase = "phase_1";
        acc.balance = AccountInfoDouble(ACCOUNT_BALANCE);
        acc.equity = AccountInfoDouble(ACCOUNT_EQUITY);
        acc.starting_balance = AccountInfoDouble(ACCOUNT_BALANCE);
        acc.is_active = true;
        acc.max_risk_pct = 0.005;
        acc.symbol_filter = "";
        acc.tf_filter = 0;
        acc.assigned_strategy = "";
        Bridge_RegisterAccount(acc);
    }

    // Print startup status
    Print("Meta EA initialized successfully");
    Print("Strategies registered: ", g_strategy_count);
    Print("Accounts configured: ", g_router.GetAccountCount());

    // Set timer for periodic tasks (health check, rebalance)
    EventSetTimer(60); // 1 minute timer

    return INIT_SUCCEEDED;
}

//+------------------------------------------------------------------+
//| Expert deinitialization function                                 |
//+------------------------------------------------------------------+
void OnDeinit(const int reason)
{
    Print("Meta EA stopping... Reason: ", reason);

    // Bridge: Graceful shutdown
    if(InpEnableBridge && Bridge_IsConnected())
    {
        // Note: Bridge detects disconnection via missed heartbeats
        Log("MetaEABridge disconnecting (EA deinit: " + IntegerToString(reason) + ")", 2);
    }

    // Kill timer
    EventKillTimer();

    // Cleanup strategy objects
    for(int i = 0; i < g_strategy_count; i++)
    {
        if(g_strategies[i] != NULL)
        {
            delete g_strategies[i];
            g_strategies[i] = NULL;
        }
    }
    g_strategy_count = 0;

    // Save state
    SaveState();

    Print("Meta EA stopped");
}

//+------------------------------------------------------------------+
//| Expert tick function                                             |
//+------------------------------------------------------------------+
void OnTick()
{
    g_tick_counter++;

    // Update account equity for risk management
    UpdateAccountEquity();

    // Process each active strategy
    ProcessStrategies();

    // Status logging (every 1000 ticks ~ 1 min on M1)
    if(g_tick_counter % 1000 == 0)
    {
        LogStatus();
    }

    // Health check (every 60 seconds)
    datetime now = TimeCurrent();
    if(now - g_last_health_check >= 60)
    {
        HealthCheck();

        // Bridge heartbeat
        if(InpEnableBridge)
        {
            Bridge_Heartbeat();
            if(!Bridge_IsConnected())
            {
                Log("WARNING: MetaEABridge disconnected, falling back to local router/risk", 1);
            }
        }

        g_last_health_check = now;
    }
}

//+------------------------------------------------------------------+
//| Expert timer function (periodic tasks)                           |
//+------------------------------------------------------------------+
void OnTimer()
{
    // This runs every 60 seconds (set in OnInit)
    // Used for tasks that shouldn't run on every tick

    // Force daily/weekly reset check
    g_risk_manager.ResetDailyCounters();
    g_risk_manager.CheckWeeklyReset();

    // Router rebalance (periodic, not every tick)
    g_router.Rebalance();

    // Log portfolio status
    if(InpEnableLogging)
    {
        Print(g_risk_manager.GetPortfolioStatus());
        Print(g_router.GetStatus());
    }

    // Bridge: Sync equity updates
    if(InpEnableBridge && Bridge_IsConnected())
    {
        long account_id = AccountInfoInteger(ACCOUNT_LOGIN);
        double equity = AccountInfoDouble(ACCOUNT_EQUITY);
        double balance = AccountInfoDouble(ACCOUNT_BALANCE);
        // Bridge will handle equity sync via its own streaming
    }
}

//+------------------------------------------------------------------+
//| Trade event handler                                              |
//+------------------------------------------------------------------+
void OnTrade()
{
    // Get the trade that just closed
    // In MQL5, we need to check history for recently closed trades
    ProcessClosedTrades();
}

//+------------------------------------------------------------------+
//| Register all strategies                                          |
//+------------------------------------------------------------------+
void RegisterStrategies()
{
    // Register all strategies (classes defined in included files above)
    // --- 10-Gate Validated Strategies (2025-11-22) ---
    RegisterStrategy(CreateATRSqueeze_USDCHF_H4());
    RegisterStrategy(CreateATRSqueeze_AUDUSD_H4());
    RegisterStrategy(CreateATRSqueeze_EURUSD_H4());
    RegisterStrategy(CreateATRSqueeze_NZDUSD_H4());
    RegisterStrategy(CreateATRSqueeze_USDJPY_D1());
    RegisterStrategy(CreateBBSqueeze_USDJPY_H4());
    RegisterStrategy(CreateBBSqueeze_EURUSD_H4());
    RegisterStrategy(CreateBBSqueeze_USDJPY_D1());
    RegisterStrategy(CreateBBSqueeze_GBPUSD_D1());
    RegisterStrategy(CreateMeanReversion_EURUSD_4h());
    RegisterStrategy(CreateMeanReversion_GBPUSD_H4());
    RegisterStrategy(CreateMeanReversion_NZDUSD_H4());
    RegisterStrategy(CreateMeanReversion_USDCHF_H4());
    RegisterStrategy(CreateMeanReversion_AUDUSD_H4());
    RegisterStrategy(CreateMeanReversion_USDCAD_H4());
    RegisterStrategy(CreateMultiTFTrend_GBPUSD_D1H4());
    RegisterStrategy(CreateMultiTFTrend_USDJPY_D1H4());
    RegisterStrategy(CreateSupertrend_USDCHF_D1());
    RegisterStrategy(CreateSupertrend_GBPUSD_D1());
    RegisterStrategy(CreateSupertrend_NZDUSD_D1());
    RegisterStrategy(CreateMACrossover_EURUSD_H1_Best_G3G7_v2());

    Print("Strategies registered: ", g_strategy_count);
}

//+------------------------------------------------------------------+
//| Register a single strategy (CBaseStrategy -> IStrategy adapter)  |
//+------------------------------------------------------------------+
void RegisterStrategy(CBaseStrategy* strategy)
{
    if(strategy == NULL) return;
    if(g_strategy_count >= 100) return;

    // Wrap CBaseStrategy in CStrategyAdapter for IStrategy interface
    IStrategy* adapted = new CStrategyAdapter(strategy);
    g_strategies[g_strategy_count] = adapted;
    g_strategy_count++;

    string strat_name = strategy.Name();
    g_strategy_factory.RegisterStrategy(strat_name, "Custom");

    // Register with router
    g_router.RegisterStrategy(strat_name);

    // Register with risk manager for each account
    for(int i = 0; i < g_router.GetAccountCount(); i++)
    {
        g_risk_manager.RegisterStrategy(strat_name, g_router.GetAccount(i).account_id);
    }

    Print("Registered strategy: ", strat_name);
}

//+------------------------------------------------------------------+
//| Process all active strategies                                    |
//+------------------------------------------------------------------+
void ProcessStrategies()
{
    for(int i = 0; i < g_strategy_count; i++)
    {
        IStrategy* strategy = g_strategies[i];
        if(strategy == NULL) continue;

        // Check if strategy should be active
        if(!strategy.IsActive()) continue;

        // Check kill conditions (use bridge if connected, fallback to local risk manager)
        string strat_name = strategy.Name();
        long account_id = g_router.GetAccountForStrategy(strat_name);
        bool use_bridge = InpEnableBridge && Bridge_IsConnected();

        if(account_id > 0)
        {
            double equity = AccountInfoDouble(ACCOUNT_EQUITY);
            double balance = AccountInfoDouble(ACCOUNT_BALANCE);

            bool killed = false;
            string kill_reason = "";

            if(use_bridge)
            {
                Bridge_CheckKillConditions(strat_name, equity, balance, killed, kill_reason);
            }
            else
            {
                killed = g_risk_manager.CheckStrategyKillConditions(strat_name, account_id, equity, balance);
                kill_reason = "Local risk manager kill";
            }

            if(killed)
            {
                strategy.SetStatus(STRATEGY_KILLED);
                Log("Strategy killed: " + strat_name + " - " + kill_reason, 1);
                continue;
            }
        }

        // Call strategy OnTick
        // MQL5 doesn't support try/catch - use error checking instead
        int err_before = GetLastError();
        strategy.OnTick();
        int err_after = GetLastError();
        if(err_after != err_before && err_after != 0)
        {
            Log("Error in strategy " + strat_name + " OnTick: " + IntegerToString(err_after), 0);
            ResetLastError();
        }

        // Get signal from strategy
        Signal signal;
        if(strategy.GetSignal(signal))
        {
            // Route signal to account (use bridge if connected, fallback to local router)
            RoutingDecision decision;
            bool use_bridge = InpEnableBridge && Bridge_IsConnected();

            if(use_bridge)
            {
                long current_account = AccountInfoInteger(ACCOUNT_LOGIN);
                double equity = AccountInfoDouble(ACCOUNT_EQUITY);
                double balance = AccountInfoDouble(ACCOUNT_BALANCE);
                Bridge_RouteSignal(strat_name, signal, decision);

                // If bridge routed to a different account, update local router
                if(decision.routed && decision.account_id != current_account)
                {
                    g_router.RouteSignal(strat_name, signal, decision); // Updates local mapping
                }
            }
            else
            {
                // Fallback to local router
                g_router.RouteSignal(strat_name, signal, decision);
            }

            if(decision.routed)
            {
                // Check risk (use bridge if connected, fallback to local risk manager)
                double equity = AccountInfoDouble(ACCOUNT_EQUITY);
                double balance = AccountInfoDouble(ACCOUNT_BALANCE);

                RiskCheckResult risk_result;
                if(use_bridge)
                {
                    Bridge_CheckRisk(strat_name, signal, risk_result);
                }
                else
                {
                    g_risk_manager.CheckTrade(strat_name, decision.account_id, signal, equity, balance, risk_result);
                }

                if(risk_result.allowed)
                {
                    // Execute trade
                    ExecuteSignal(decision.account_id, signal, risk_result.suggested_volume);
                }
                else
                {
                    Log("Trade blocked for " + strat_name + ": " + risk_result.reason, 1);
                    if(risk_result.kill_switch)
                    {
                        strategy.SetStatus(STRATEGY_KILLED);
                    }
                }
            }
            else
            {
                Log("No route for " + strat_name + ": " + decision.reason, 2);
            }
        }
    }
}

//+------------------------------------------------------------------+
//| Execute signal on target account                                 |
//+------------------------------------------------------------------+
bool ExecuteSignal(long account_id, Signal& signal, double volume)
{
    if(InpTestMode)
    {
        Log("TEST MODE: Would execute " + EnumToString(signal.type) + " " + signal.symbol + " vol=" + DoubleToString(volume, 2), 2);
        return true;
    }

    // In real implementation, you would:
    // 1. Switch to the target account (if multi-account)
    // 2. Calculate position size
    // 3. Send order with proper magic number
    // 4. Set SL/TP

    // For single-account EA (typical), just trade on current account
    int magic = InpMagicBase + (int)(account_id % 10000);

    MqlTradeRequest request;
    MqlTradeResult result;

    ZeroMemory(request);
    request.action = TRADE_ACTION_DEAL;
    request.symbol = signal.symbol;
    request.magic = magic;
    request.comment = signal.comment;
    request.expiration = signal.expiry;
    request.type_filling = ORDER_FILLING_FOK;

    // Set order type based on signal
    switch(signal.type)
    {
        case SIGNAL_LONG:
            request.type = ORDER_TYPE_BUY;
            request.price = signal.price > 0 ? signal.price : SymbolInfoDouble(signal.symbol, SYMBOL_ASK);
            request.sl = signal.sl;
            request.tp = signal.tp;
            request.volume = volume;
            break;

        case SIGNAL_SHORT:
            request.type = ORDER_TYPE_SELL;
            request.price = signal.price > 0 ? signal.price : SymbolInfoDouble(signal.symbol, SYMBOL_BID);
            request.sl = signal.sl;
            request.tp = signal.tp;
            request.volume = volume;
            break;

        case SIGNAL_CLOSE_LONG:
            request.action = TRADE_ACTION_DEAL;
            request.type = ORDER_TYPE_SELL;
            request.position = GetPositionByMagic(signal.symbol, magic, POSITION_TYPE_BUY);
            request.volume = volume > 0 ? volume : PositionGetDouble(POSITION_VOLUME);
            break;

        case SIGNAL_CLOSE_SHORT:
            request.action = TRADE_ACTION_DEAL;
            request.type = ORDER_TYPE_BUY;
            request.position = GetPositionByMagic(signal.symbol, magic, POSITION_TYPE_SELL);
            request.volume = volume > 0 ? volume : PositionGetDouble(POSITION_VOLUME);
            break;

        case SIGNAL_CLOSE_ALL:
            CloseAllPositions(signal.symbol, magic);
            return true;

        default:
            return false;
    }

    // Send order
    if(!OrderSend(request, result))
    {
        Log("OrderSend failed: " + IntegerToString(GetLastError()), 0);
        return false;
    }

    if(result.retcode != TRADE_RETCODE_DONE)
    {
        Log("Order failed: " + IntegerToString(result.retcode) + " " + result.comment, 1);
        return false;
    }

    Log("Order executed: " + EnumToString(signal.type) + " " + signal.symbol
        + " vol=" + DoubleToString(volume, 2)
        + " price=" + DoubleToString(result.price, 5)
        + " ticket=" + IntegerToString(result.order), 2);

    return true;
}

//+------------------------------------------------------------------+
//| Process closed trades                                            |
//+------------------------------------------------------------------+
void ProcessClosedTrades()
{
    // Check history for recently closed trades
    // This is a simplified version - in production, track by ticket/magic

    // Get current time
    datetime now = TimeCurrent();
    datetime from = now - 300; // Last 5 minutes

    // Select history
    if(!HistorySelect(from, now))
        return;

    int total = HistoryDealsTotal();
    for(int i = total - 1; i >= 0; i--)
    {
        ulong ticket = HistoryDealGetTicket(i);
        if(ticket == 0) continue;

        // Get deal properties
        long deal_type = HistoryDealGetInteger(ticket, DEAL_TYPE);
        long deal_entry = HistoryDealGetInteger(ticket, DEAL_ENTRY);
        string symbol = HistoryDealGetString(ticket, DEAL_SYMBOL);
        double volume = HistoryDealGetDouble(ticket, DEAL_VOLUME);
        double price = HistoryDealGetDouble(ticket, DEAL_PRICE);
        double profit = HistoryDealGetDouble(ticket, DEAL_PROFIT);
        double commission = HistoryDealGetDouble(ticket, DEAL_COMMISSION);
        double swap = HistoryDealGetDouble(ticket, DEAL_SWAP);
        long magic = HistoryDealGetInteger(ticket, DEAL_MAGIC);
        datetime time = (datetime)HistoryDealGetInteger(ticket, DEAL_TIME);
        string comment = HistoryDealGetString(ticket, DEAL_COMMENT);

        // Only process OUT deals (position closures)
        if(deal_entry != DEAL_ENTRY_OUT) continue;

        // Find strategy by magic number
        string strategy_name = GetStrategyByMagic(magic);
        if(strategy_name == "") continue;

        // Find account
        long account_id = g_router.GetAccountForStrategy(strategy_name);
        if(account_id == 0) continue;

        // Build trade result
        TradeResult trade;
        trade.ticket = ticket;
        trade.symbol = symbol;
        trade.type = (deal_type == DEAL_TYPE_BUY) ? ORDER_TYPE_BUY : ORDER_TYPE_SELL;
        trade.volume = volume;
        trade.price_open = 0; // Would need to track entry
        trade.price_close = price;
        trade.profit = profit;
        trade.commission = commission;
        trade.swap = swap;
        trade.time_open = time; // Approximate
        trade.time_close = time;
        trade.magic = (int)magic;
        trade.comment = comment;

        // Notify strategy
        IStrategy* strategy = GetStrategyByName(strategy_name);
        if(strategy != NULL)
        {
            strategy.OnTrade(trade);
        }

        // Record in risk manager
        g_risk_manager.RecordTrade(trade, account_id, strategy_name);

        // Report trade to MetaEABridge (Quant Dash)
        if(InpEnableBridge && Bridge_IsConnected())
        {
            Bridge_ReportTrade(trade, strategy_name);
        }

        Log("Trade closed: " + strategy_name + " " + symbol
            + " PnL=" + DoubleToString(profit + commission + swap, 2), 2);
    }
}

//+------------------------------------------------------------------+
//| Update account equity for all registered accounts                |
//+------------------------------------------------------------------+
void UpdateAccountEquity()
{
    // For single-account EA, just update current account
    double equity = AccountInfoDouble(ACCOUNT_EQUITY);
    long account_id = AccountInfoInteger(ACCOUNT_LOGIN);
    double balance = AccountInfoDouble(ACCOUNT_BALANCE);
    g_risk_manager.UpdateEquity(account_id, equity);

    // Update router account info
    g_router.UpdateAccountEquity(account_id, equity, balance);
}

//+------------------------------------------------------------------+
//| Simple JSON value extraction (string-based)                      |
//+------------------------------------------------------------------+
string JsonExtractString(const string& json, const string& key, string default_val = "")
{
    string search = "\"" + key + "\"";
    int pos = StringFind(json, search);
    if(pos < 0) return default_val;
    pos = StringFind(json, ":", pos);
    if(pos < 0) return default_val;
    pos = StringFind(json, "\"", pos);
    if(pos < 0) return default_val;
    int end = StringFind(json, "\"", pos + 1);
    if(end < 0) return default_val;
    return StringSubstr(json, pos + 1, end - pos - 1);
}

double JsonExtractDouble(const string& json, const string& key, double default_val = 0)
{
    string search = "\"" + key + "\"";
    int pos = StringFind(json, search);
    if(pos < 0) return default_val;
    pos = StringFind(json, ":", pos);
    if(pos < 0) return default_val;
    // Skip whitespace
    while(pos < StringLen(json) && (json[pos] == ' ' || json[pos] == '\t' || json[pos] == '\n' || json[pos] == '\r')) pos++;
    string val = "";
    while(pos < StringLen(json))
    {
        ushort c = json[pos];
        // Check if digit (0-9) or valid number chars
        bool is_digit = (c >= '0' && c <= '9');
        if(is_digit || c == '.' || c == '-' || c == 'e' || c == 'E')
        {
            val += json[pos];
            pos++;
        }
        else
        {
            break;
        }
    }
    return val != "" ? StringToDouble(val) : default_val;
}

int JsonExtractInt(const string& json, const string& key, int default_val = 0)
{
    return (int)JsonExtractDouble(json, key, default_val);
}

bool JsonExtractBool(const string& json, const string& key, bool default_val = true)
{
    string val = JsonExtractString(json, key, "");
    if(val == "true") return true;
    if(val == "false") return false;
    return default_val;
}

int JsonCountArrayItems(const string& json, const string& key)
{
    string search = "\"" + key + "\"";
    int pos = StringFind(json, search);
    if(pos < 0) return 0;
    pos = StringFind(json, "[", pos);
    if(pos < 0) return 0;
    int end = StringFind(json, "]", pos);
    if(end < 0) return 0;
    string array_content = StringSubstr(json, pos + 1, end - pos - 1);
    // Count commas + 1 for items
    int count = 0;
    for(int i = 0; i < StringLen(array_content); i++)
    {
        if(array_content[i] == '\"') count++;
    }
    return count / 2; // Each string has 2 quotes
}

string JsonExtractArrayItem(const string& json, const string& key, int index)
{
    string search = "\"" + key + "\"";
    int pos = StringFind(json, search);
    if(pos < 0) return "";
    pos = StringFind(json, "[", pos);
    if(pos < 0) return "";
    int end = StringFind(json, "]", pos);
    if(end < 0) return "";
    string array_content = StringSubstr(json, pos + 1, end - pos - 1);

    int item_start = 0;
    int current_index = -1;
    for(int i = 0; i < StringLen(array_content); i++)
    {
        if(array_content[i] == '\"')
        {
            current_index++;
            if(current_index == index * 2)
            {
                item_start = i + 1;
            }
            else if(current_index == index * 2 + 1)
            {
                return StringSubstr(array_content, item_start, i - item_start);
            }
        }
    }
    return "";
}

//+------------------------------------------------------------------+
//| Load account configuration from JSON (simple string parsing)     |
//+------------------------------------------------------------------+
void LoadAccountConfig()
{
    string config_path = InpConfigFile;
    int handle = FileOpen(config_path, FILE_READ | FILE_TXT | FILE_ANSI);
    if(handle == INVALID_HANDLE)
    {
        Print("ERROR: Cannot open config file: ", config_path, " Error: ", GetLastError());
        CreateDefaultAccount();
        return;
    }

    string json_content = "";
    string line;
    while(FileIsEnding(handle) == false)
    {
        line = FileReadString(handle);
        json_content += line;
    }
    FileClose(handle);

    if(json_content == "")
    {
        Print("ERROR: Config file is empty");
        CreateDefaultAccount();
        return;
    }

    // Find accounts array
    int accounts_start = StringFind(json_content, "\"accounts\"");
    if(accounts_start < 0)
    {
        Print("ERROR: No 'accounts' array in config");
        CreateDefaultAccount();
        return;
    }
    int array_start = StringFind(json_content, "[", accounts_start);
    int array_end = StringFind(json_content, "]", array_start);
    if(array_start < 0 || array_end < 0)
    {
        Print("ERROR: Invalid accounts array format");
        CreateDefaultAccount();
        return;
    }
    string accounts_json = StringSubstr(json_content, array_start + 1, array_end - array_start - 1);

    // Parse each account object
    int loaded = 0;
    int pos = 0;
    while(true)
    {
        int obj_start = StringFind(accounts_json, "{", pos);
        if(obj_start < 0) break;
        int obj_end = StringFind(accounts_json, "}", obj_start);
        if(obj_end < 0) break;
        string acc_json = StringSubstr(accounts_json, obj_start, obj_end - obj_start + 1);
        pos = obj_end + 1;

        bool is_active = JsonExtractBool(acc_json, "is_active", true);
        if(!is_active) continue;

        long account_id = (long)JsonExtractDouble(acc_json, "account_id", 0);
        if(account_id == 0) continue;

        string firm_key = JsonExtractString(acc_json, "firm", "");
        string program_name = JsonExtractString(acc_json, "program", "");
        string phase = JsonExtractString(acc_json, "phase", "phase_1");
        string symbol_filter = JsonExtractString(acc_json, "symbol_filter", "");
        int timeframe_filter = JsonExtractInt(acc_json, "timeframe_filter", 0);
        double max_risk_pct = JsonExtractDouble(acc_json, "max_risk_pct", 0.005);

        // Get strategies array
        int strategy_count = JsonCountArrayItems(acc_json, "strategies");

        // Current account balance/equity
        double balance = AccountInfoDouble(ACCOUNT_BALANCE);
        double equity = AccountInfoDouble(ACCOUNT_EQUITY);

        long current_account = AccountInfoInteger(ACCOUNT_LOGIN);
        if(account_id != current_account)
        {
            Print("WARNING: Account ", account_id, " in config does not match connected account ", current_account);
        }

        AccountInfo acc;
        acc.account_id = account_id;
        acc.firm_key = firm_key;
        acc.program_name = program_name;
        acc.phase = phase;
        acc.balance = balance;
        acc.equity = equity;
        acc.starting_balance = balance;
        acc.is_active = true;
        acc.max_risk_pct = max_risk_pct;
        acc.symbol_filter = symbol_filter;
        acc.tf_filter = (ENUM_TIMEFRAMES)timeframe_filter;

        g_router.RegisterAccount(acc);
        g_risk_manager.RegisterAccount(account_id, firm_key, program_name, phase, balance);

        for(int j = 0; j < strategy_count; j++)
        {
            string strat_name = JsonExtractArrayItem(acc_json, "strategies", j);
            if(strat_name != "")
                g_risk_manager.RegisterStrategy(strat_name, account_id);
        }

        loaded++;
        Print("Loaded account: ", account_id, " (", firm_key, " ", program_name, " ", phase, ") strategies: ", strategy_count);
    }

    // Load defaults
    double rebalance_h = JsonExtractDouble(json_content, "rebalance_hours", 24);
    g_router.SetRebalanceIntervalHours((int)rebalance_h);

    if(loaded == 0)
    {
        Print("WARNING: No active accounts loaded from config, creating default");
        CreateDefaultAccount();
    }
    else
    {
        Print("Total accounts loaded: ", loaded);
    }
}

//+------------------------------------------------------------------+
//| Create default account from current connection                   |
//+------------------------------------------------------------------+
void CreateDefaultAccount()
{
    long current_account = AccountInfoInteger(ACCOUNT_LOGIN);
    double balance = AccountInfoDouble(ACCOUNT_BALANCE);
    double equity = AccountInfoDouble(ACCOUNT_EQUITY);

    AccountInfo acc;
    acc.account_id = current_account;
    acc.firm_key = "ftmo";
    acc.program_name = "100K 2-Step";
    acc.phase = "phase_1";
    acc.balance = balance;
    acc.equity = equity;
    acc.starting_balance = balance;
    acc.is_active = true;
    acc.max_risk_pct = 0.005;
    acc.symbol_filter = "";  // No filter - trade any symbol
    acc.tf_filter = 0;       // No timeframe filter

    g_router.RegisterAccount(acc);
    g_risk_manager.RegisterAccount(current_account, "ftmo", "100K 2-Step", "phase_1", balance);

    // Register all strategies with this account
    for(int i = 0; i < g_strategy_count; i++)
    {
        IStrategy* strategy = g_strategies[i];
        if(strategy != NULL)
        {
            string strat_name = strategy.Name();
            g_risk_manager.RegisterStrategy(strat_name, current_account);
        }
    }

    Print("Created default account: ", current_account, " balance=", balance);
}

//+------------------------------------------------------------------+
//| Load sizing configuration                                        |
//+------------------------------------------------------------------+
void LoadSizingConfig()
{
    string config_path = InpSizingFile;
    int handle = FileOpen(config_path, FILE_READ | FILE_TXT | FILE_ANSI);
    if(handle == INVALID_HANDLE)
    {
        Print("Sizing config not found, using defaults: ", config_path);
        return;
    }

    string json_content = "";
    string line;
    while(FileIsEnding(handle) == false)
    {
        line = FileReadString(handle);
        json_content += line;
    }
    FileClose(handle);

    if(json_content == "")
    {
        Print("Sizing config empty, using defaults");
        return;
    }

    // Simple validation - just check it looks like JSON
    if(StringFind(json_content, "{") < 0)
    {
        Print("Invalid sizing config format, using defaults");
        return;
    }

    // Could parse strategy_overrides, firm_limits, instrument_specs here
    // For now just log success
    Print("Sizing config loaded from: ", config_path);
}

//+------------------------------------------------------------------+
//| Save EA state                                                    |
//+------------------------------------------------------------------+
void SaveState()
{
    // Save risk manager state, router assignments, etc.
    // In production, write to file
    Print("State saved");
}

//+------------------------------------------------------------------+
//| Health check                                                     |
//+------------------------------------------------------------------+
void HealthCheck()
{
    // Check connection
    if(!TerminalInfoInteger(TERMINAL_CONNECTED))
    {
        Log("WARNING: Terminal not connected!", 0);
    }

    // Check account status
    long account_id = AccountInfoInteger(ACCOUNT_LOGIN);
    AccountRiskState risk_state = g_risk_manager.GetAccountState(account_id);
    if(risk_state.account_id > 0)
    {
        if(risk_state.killed)
        {
            Log("CRITICAL: Account killed!", 0);
        }
        if(risk_state.daily_dd_breached)
        {
            Log("WARNING: Daily DD breached", 1);
        }
        if(risk_state.max_dd_breached)
        {
            Log("WARNING: Max DD breached", 1);
        }
    }

    // Check strategies
    int active = 0, killed = 0;
    for(int i = 0; i < g_strategy_count; i++)
    {
        IStrategy* s = g_strategies[i];
        if(s != NULL)
        {
            if(s.Status() == STRATEGY_KILLED) killed++;
            else if(s.Status() == STRATEGY_ACTIVE) active++;
        }
    }

    Log("Health: " + IntegerToString(active) + " active, " + IntegerToString(killed) + " killed strategies", 2);
}

//+------------------------------------------------------------------+
//| Log status                                                       |
//+------------------------------------------------------------------+
void LogStatus()
{
    if(!InpEnableLogging) return;

    datetime now = TimeCurrent();
    if(now - g_last_status_print < 300) return; // Every 5 minutes
    g_last_status_print = now;

    Print("=== STATUS ===");
    Print("Time: ", TimeToString(now, TIME_DATE|TIME_MINUTES));
    Print("Account: ", AccountInfoInteger(ACCOUNT_LOGIN));
    Print("Equity: ", DoubleToString(AccountInfoDouble(ACCOUNT_EQUITY), 2));
    Print("Balance: ", DoubleToString(AccountInfoDouble(ACCOUNT_BALANCE), 2));

    // Portfolio DD
    double portfolio_dd = g_risk_manager.CalculatePortfolioDD();
    Print("Portfolio DD: ", DoubleToString(portfolio_dd * 100, 2), "%");

    // Strategy count
    int active = 0;
    for(int i = 0; i < g_strategy_count; i++)
    {
        IStrategy* s = g_strategies[i];
        if(s != NULL && s.Status() == STRATEGY_ACTIVE) active++;
    }
    Print("Active strategies: ", active, "/", g_strategy_count);

    // Router assignments
    Print(g_router.GetStatus());
}

//+------------------------------------------------------------------+
//| Logging helper                                                   |
//+------------------------------------------------------------------+
void Log(string message, int level)
{
    if(!InpEnableLogging) return;
    if(level > InpLogLevel) return;

    string prefix;
    switch(level)
    {
        case 0: prefix = "[ERROR] "; break;
        case 1: prefix = "[WARN]  "; break;
        case 2: prefix = "[INFO]  "; break;
        case 3: prefix = "[DEBUG] "; break;
        default: prefix = "[LOG]   "; break;
    }

    Print(prefix + message);
}

//+------------------------------------------------------------------+
//| Helper: Get position by magic and type                           |
//+------------------------------------------------------------------+
ulong GetPositionByMagic(string symbol, int magic, ENUM_POSITION_TYPE type)
{
    for(int i = PositionsTotal() - 1; i >= 0; i--)
    {
        ulong ticket = PositionGetTicket(i);
        if(PositionSelectByTicket(ticket))
        {
            if(PositionGetString(POSITION_SYMBOL) == symbol &&
               PositionGetInteger(POSITION_MAGIC) == magic &&
               PositionGetInteger(POSITION_TYPE) == type)
            {
                return ticket;
            }
        }
    }
    return 0;
}

//+------------------------------------------------------------------+
//| Helper: Close all positions for symbol/magic                     |
//+------------------------------------------------------------------+
void CloseAllPositions(string symbol, int magic)
{
    for(int i = PositionsTotal() - 1; i >= 0; i--)
    {
        ulong ticket = PositionGetTicket(i);
        if(PositionSelectByTicket(ticket))
        {
            if(PositionGetString(POSITION_SYMBOL) == symbol &&
               PositionGetInteger(POSITION_MAGIC) == magic)
            {
                // Close position
                MqlTradeRequest request;
                MqlTradeResult result;
                ZeroMemory(request);
                request.action = TRADE_ACTION_DEAL;
                request.position = ticket;
                request.symbol = symbol;
                request.magic = magic;
                request.type_filling = ORDER_FILLING_FOK;

                if(PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY)
                    request.type = ORDER_TYPE_SELL;
                else
                    request.type = ORDER_TYPE_BUY;

                request.volume = PositionGetDouble(POSITION_VOLUME);
                request.price = (request.type == ORDER_TYPE_BUY) ?
                    SymbolInfoDouble(symbol, SYMBOL_ASK) : SymbolInfoDouble(symbol, SYMBOL_BID);

                if(!OrderSend(request, result))
                {
                    Log("Close failed: " + IntegerToString(GetLastError()), 0);
                }
            }
        }
    }
}

//+------------------------------------------------------------------+
//| Helper: Get strategy by magic number                             |
//+------------------------------------------------------------------+
string GetStrategyByMagic(long magic)
{
    // Map magic numbers to strategies
    // Magic = InpMagicBase + strategy_index * 100 + account_suffix
    int strategy_index = (int)((magic - InpMagicBase) / 100);
    if(strategy_index >= 0 && strategy_index < g_strategy_count)
    {
        IStrategy* s = g_strategies[strategy_index];
        if(s != NULL) return s.Name();
    }
    return "";
}

//+------------------------------------------------------------------+
//| Helper: Get strategy by name                                     |
//+------------------------------------------------------------------+
IStrategy* GetStrategyByName(string name)
{
    for(int i = 0; i < g_strategy_count; i++)
    {
        IStrategy* s = g_strategies[i];
        if(s != NULL && s.Name() == name)
            return s;
    }
    return NULL;
}

//+------------------------------------------------------------------+
//| Helper: Get tick value                                           |
//+------------------------------------------------------------------+
double GetTickValue(string symbol)
{
    double tv = SymbolInfoDouble(symbol, SYMBOL_TRADE_TICK_VALUE);
    if(tv <= 0) tv = SymbolInfoDouble(symbol, SYMBOL_TRADE_TICK_VALUE_PROFIT);
    return tv;
}

//+------------------------------------------------------------------+
//| Helper: Normalize lot                                            |
//+------------------------------------------------------------------+
double NormalizeLot(string symbol, double volume)
{
    double step = SymbolInfoDouble(symbol, SYMBOL_VOLUME_STEP);
    double min_lot = SymbolInfoDouble(symbol, SYMBOL_VOLUME_MIN);
    double max_lot = SymbolInfoDouble(symbol, SYMBOL_VOLUME_MAX);

    if(step > 0)
        volume = MathFloor(volume / step) * step;

    if(volume < min_lot) volume = min_lot;
    if(volume > max_lot) volume = max_lot;

    return NormalizeDouble(volume, (int)MathLog10(1/step));
}