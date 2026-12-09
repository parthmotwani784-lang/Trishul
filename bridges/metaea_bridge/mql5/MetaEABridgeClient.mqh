//+------------------------------------------------------------------+
//| MetaEABridgeClient.mqh - MQL5 gRPC Client for Meta EA            |
//| Connects Meta EA (running on MT5) to MetaEABridge gRPC server    |
//+------------------------------------------------------------------+
#property copyright "Trishul 2024"
#property link      "https://github.com/trishul"
#property version   "1.00"
#property strict

#ifndef META_EA_BRIDGE_CLIENT_MQH
#define META_EA_BRIDGE_CLIENT_MQH

#include <WinAPI/winbase.mqh>
#include <WinAPI/winnt.mqh>
#include <Trade\Trade.mqh>
#include "StrategyInterface.mqh"

/// DLL imports for gRPC via gRPC-CSharp or custom HTTP/2 wrapper
/// For MQL5, we use a lightweight HTTP/2 implementation via WinHTTP (DLL)
/// Alternatively, use the included C# connector as a sidecar process
/// This header provides the MQL5-facing interface; implementation uses HTTP/2 + JSON

//--- Bridge client config
#define BRIDGE_DEFAULT_HOST "127.0.0.1"
#define BRIDGE_DEFAULT_PORT 50051
#define BRIDGE_TIMEOUT_MS   5000

//--- Message types for HTTP/JSON fallback
enum ENUM_BRIDGE_CMD
{
    BRIDGE_CMD_REGISTER_STRATEGY   = 1,
    BRIDGE_CMD_REGISTER_ACCOUNT    = 2,
    BRIDGE_CMD_ROUTE_SIGNAL        = 3,
    BRIDGE_CMD_REPORT_TRADE        = 4,
    BRIDGE_CMD_CHECK_RISK          = 5,
    BRIDGE_CMD_CHECK_KILL          = 6,
    BRIDGE_CMD_GET_HEALTH          = 7,
    BRIDGE_CMD_GET_FIRM_RULES      = 8,
    BRIDGE_CMD_UPDATE_REQUIREMENTS = 9,
    BRIDGE_CMD_SET_DD_CORR         = 10,
    BRIDGE_CMD_SHUTDOWN            = 99
};

enum ENUM_BRIDGE_RESP
{
    BRIDGE_RESP_OK  = 100,
    BRIDGE_RESP_ERR = 101
};

//--- Global state
string g_bridge_host = BRIDGE_DEFAULT_HOST;
int    g_bridge_port = BRIDGE_DEFAULT_PORT;
string g_meta_ea_instance_id = "";
datetime g_bridge_last_ping = 0;
bool   g_bridge_connected = false;
int    g_bridge_failures = 0;

//--- Helper: Build HTTP/JSON request to bridge server
string Bridge_BuildRequest(int cmd, const string& payload_json)
{
    string req = "{";
    req += "\"cmd\":" + IntegerToString(cmd) + ",";
    req += "\"instance_id\":\"" + g_meta_ea_instance_id + "\",";
    req += "\"payload\":" + payload_json;
    req += "}";
    return req;
}

//--- Helper: Send HTTP POST to bridge server (via WinHTTP DLL)
/// In production, this calls a C# sidecar or gRPC-CSharp interop
/// For now, we provide the interface; actual HTTP call is in MetaEABridge.mq5
bool Bridge_SendRequest(const string& request_json, string& response_json);

//--- Helper: Simple JSON value extraction (same as MetaEA.mq5)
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
    while(pos < StringLen(json) && (json[pos] == ' ' || json[pos] == '\t' || json[pos] == '\n' || json[pos] == '\r')) pos++;
    string val = "";
    while(pos < StringLen(json))
    {
        ushort c = json[pos];
        bool is_digit = (c >= '0' && c <= '9');
        if(is_digit || c == '.' || c == '-' || c == 'e' || c == 'E')
        {
            val += json[pos];
            pos++;
        }
        else break;
    }
    return val != "" ? StringToDouble(val) : default_val;
}

int JsonExtractInt(const string& json, const string& key, int default_val = 0)
{
    return (int)JsonExtractDouble(json, key, default_val);
}

bool JsonExtractBool(const string& json, const string& key, bool default_val = false)
{
    string val = JsonExtractString(json, key, "");
    if(val == "true") return true;
    if(val == "false") return false;
    return default_val;
}

//--- Strategy registration
bool Bridge_RegisterStrategy(const StrategyRequirements& req)
{
    // Convert StrategyRequirements to JSON
    string payload = "{";
    payload += "\"name\":\"" + req.name + "\",";
    payload += "\"type\":\"" + req.type + "\",";
    payload += "\"symbol\":\"" + req.symbol + "\",";
    payload += "\"timeframe\":" + IntegerToString(req.timeframe) + ",";
    payload += "\"risk_per_trade_pct\":" + DoubleToString(req.risk_per_trade_pct, 6) + ",";
    payload += "\"max_drawdown_pct\":" + DoubleToString(req.max_drawdown_pct, 6) + ",";
    payload += "\"regime_filter\":" + IntegerToString(req.regime_filter) + ",";
    payload += "\"requires_funded\":" + (req.requires_funded ? "true" : "false") + ",";
    payload += "\"asset_class\":\"" + req.asset_class + "\",";
    payload += "\"min_account_size\":" + DoubleToString(req.min_account_size, 2) + ",";
    payload += "\"max_account_size\":" + DoubleToString(req.max_account_size, 2) + ",";
    payload += "\"target_dd_pct\":" + DoubleToString(req.target_dd_pct, 6) + ",";
    payload += "\"target_profit_pct\":" + DoubleToString(req.target_profit_pct, 6) + ",";
    payload += "\"min_trading_days\":" + IntegerToString(req.min_trading_days) + ",";
    payload += "\"requires_news_filter\":" + (req.requires_news_filter ? "true" : "false") + ",";
    payload += "\"allows_weekend_hold\":" + (req.allows_weekend_hold ? "true" : "false") + ",";
    payload += "\"max_positions\":" + IntegerToString(req.max_positions) + ",";
    payload += "\"expected_sharpe\":" + DoubleToString(req.expected_sharpe, 3) + ",";
    payload += "\"expected_dd_corr\":" + DoubleToString(req.expected_dd_corr, 3);
    payload += "}";

    string request = Bridge_BuildRequest(BRIDGE_CMD_REGISTER_STRATEGY, payload);
    string response;
    if(Bridge_SendRequest(request, response))
    {
        return JsonExtractBool(response, "success", false);
    }
    return false;
}

//--- Account registration
bool Bridge_RegisterAccount(const AccountInfo& acc)
{
    string payload = "{";
    payload += "\"account_id\":" + LongToString(acc.account_id) + ",";
    payload += "\"firm_key\":\"" + acc.firm_key + "\",";
    payload += "\"program_name\":\"" + acc.program_name + "\",";
    payload += "\"phase\":\"" + acc.phase + "\",";
    payload += "\"balance\":" + DoubleToString(acc.balance, 2) + ",";
    payload += "\"equity\":" + DoubleToString(acc.equity, 2) + ",";
    payload += "\"starting_balance\":" + DoubleToString(acc.starting_balance, 2) + ",";
    payload += "\"is_active\":" + (acc.is_active ? "true" : "false") + ",";
    payload += "\"max_risk_pct\":" + DoubleToString(acc.max_risk_pct, 6) + ",";
    payload += "\"symbol_filter\":\"" + acc.symbol_filter + "\",";
    payload += "\"tf_filter\":" + IntegerToString(acc.tf_filter);
    payload += "}";

    string request = Bridge_BuildRequest(BRIDGE_CMD_REGISTER_ACCOUNT, payload);
    string response;
    if(Bridge_SendRequest(request, response))
    {
        return JsonExtractBool(response, "success", false);
    }
    return false;
}

//--- Signal routing
bool Bridge_RouteSignal(const string& strategy_name, Signal& signal, RoutingDecision& decision)
{
    string signal_json = "{";
    signal_json += "\"type\":" + IntegerToString(signal.type) + ",";
    signal_json += "\"symbol\":\"" + signal.symbol + "\",";
    signal_json += "\"price\":" + DoubleToString(signal.price, 5) + ",";
    signal_json += "\"sl\":" + DoubleToString(signal.sl, 5) + ",";
    signal_json += "\"tp\":" + DoubleToString(signal.tp, 5) + ",";
    signal_json += "\"volume\":" + DoubleToString(signal.volume, 2) + ",";
    signal_json += "\"risk_pct\":" + DoubleToString(signal.risk_pct, 6) + ",";
    signal_json += "\"magic\":" + IntegerToString(signal.magic) + ",";
    signal_json += "\"comment\":\"" + signal.comment + "\",";
    signal_json += "\"expiry\":" + IntegerToString(signal.expiry) + ",";
    signal_json += "\"regime\":" + IntegerToString(signal.regime) + ",";
    signal_json += "\"confidence\":" + DoubleToString(signal.confidence, 3);
    signal_json += "}";

    string payload = "{";
    payload += "\"strategy_name\":\"" + strategy_name + "\",";
    payload += "\"signal\":" + signal_json + ",";
    payload += "\"account_id\":" + LongToString(AccountInfoInteger(ACCOUNT_LOGIN)) + ",";
    payload += "\"account_equity\":" + DoubleToString(AccountInfoDouble(ACCOUNT_EQUITY), 2) + ",";
    payload += "\"account_balance\":" + DoubleToString(AccountInfoDouble(ACCOUNT_BALANCE), 2);
    payload += "}";

    string request = Bridge_BuildRequest(BRIDGE_CMD_ROUTE_SIGNAL, payload);
    string response;
    if(Bridge_SendRequest(request, response))
    {
        if(JsonExtractBool(response, "success", false))
        {
            decision.routed = JsonExtractBool(response, "routed", false);
            decision.account_id = (long)JsonExtractDouble(response, "account_id", 0);
            decision.reason = JsonExtractString(response, "reason", "");
            decision.confidence = JsonExtractDouble(response, "confidence", 0);
            decision.firm_key = JsonExtractString(response, "firm_key", "");
            decision.program_name = JsonExtractString(response, "program_name", "");
            decision.phase = JsonExtractString(response, "phase", "");
            return true;
        }
    }
    return false;
}

//--- Trade reporting
bool Bridge_ReportTrade(const TradeResult& trade, const string& strategy_name)
{
    string trade_json = "{";
    trade_json += "\"ticket\":" + LongToString(trade.ticket) + ",";
    trade_json += "\"symbol\":\"" + trade.symbol + "\",";
    trade_json += "\"type\":" + IntegerToString(trade.type) + ",";
    trade_json += "\"volume\":" + DoubleToString(trade.volume, 2) + ",";
    trade_json += "\"price_open\":" + DoubleToString(trade.price_open, 5) + ",";
    trade_json += "\"price_close\":" + DoubleToString(trade.price_close, 5) + ",";
    trade_json += "\"profit\":" + DoubleToString(trade.profit, 2) + ",";
    trade_json += "\"commission\":" + DoubleToString(trade.commission, 2) + ",";
    trade_json += "\"swap\":" + DoubleToString(trade.swap, 2) + ",";
    trade_json += "\"time_open\":" + IntegerToString(trade.time_open) + ",";
    trade_json += "\"time_close\":" + IntegerToString(trade.time_close) + ",";
    trade_json += "\"magic\":" + IntegerToString(trade.magic) + ",";
    trade_json += "\"comment\":\"" + trade.comment + "\",";
    trade_json += "\"retcode\":" + IntegerToString(trade.retcode);
    trade_json += "}";

    string payload = "{";
    payload += "\"trade\":" + trade_json + ",";
    payload += "\"strategy_name\":\"" + strategy_name + "\",";
    payload += "\"account_id\":" + LongToString(AccountInfoInteger(ACCOUNT_LOGIN));
    payload += "}";

    string request = Bridge_BuildRequest(BRIDGE_CMD_REPORT_TRADE, payload);
    string response;
    if(Bridge_SendRequest(request, response))
    {
        return JsonExtractBool(response, "success", false);
    }
    return false;
}

//--- Risk check
bool Bridge_CheckRisk(const string& strategy_name, Signal& signal, RiskCheckResult& result)
{
    string signal_json = "{";
    signal_json += "\"type\":" + IntegerToString(signal.type) + ",";
    signal_json += "\"symbol\":\"" + signal.symbol + "\",";
    signal_json += "\"price\":" + DoubleToString(signal.price, 5) + ",";
    signal_json += "\"sl\":" + DoubleToString(signal.sl, 5) + ",";
    signal_json += "\"tp\":" + DoubleToString(signal.tp, 5) + ",";
    signal_json += "\"volume\":" + DoubleToString(signal.volume, 2) + ",";
    signal_json += "\"risk_pct\":" + DoubleToString(signal.risk_pct, 6) + ",";
    signal_json += "\"magic\":" + IntegerToString(signal.magic) + ",";
    signal_json += "\"comment\":\"" + signal.comment + "\",";
    signal_json += "\"expiry\":" + IntegerToString(signal.expiry) + ",";
    signal_json += "\"regime\":" + IntegerToString(signal.regime) + ",";
    signal_json += "\"confidence\":" + DoubleToString(signal.confidence, 3);
    signal_json += "}";

    string payload = "{";
    payload += "\"strategy_name\":\"" + strategy_name + "\",";
    payload += "\"account_id\":" + LongToString(AccountInfoInteger(ACCOUNT_LOGIN)) + ",";
    payload += "\"signal\":" + signal_json + ",";
    payload += "\"account_equity\":" + DoubleToString(AccountInfoDouble(ACCOUNT_EQUITY), 2) + ",";
    payload += "\"account_balance\":" + DoubleToString(AccountInfoDouble(ACCOUNT_BALANCE), 2);
    payload += "}";

    string request = Bridge_BuildRequest(BRIDGE_CMD_CHECK_RISK, payload);
    string response;
    if(Bridge_SendRequest(request, response))
    {
        if(JsonExtractBool(response, "success", false))
        {
            result.allowed = JsonExtractBool(response, "allowed", true);
            result.reason = JsonExtractString(response, "reason", "");
            result.max_volume = JsonExtractDouble(response, "max_volume", 0);
            result.suggested_volume = JsonExtractDouble(response, "suggested_volume", 0);
            result.kill_switch = JsonExtractBool(response, "kill_switch", false);
            return true;
        }
    }
    return false;
}

//--- Kill conditions check
bool Bridge_CheckKillConditions(const string& strategy_name, double equity, double balance, bool& killed, string& reason)
{
    string payload = "{";
    payload += "\"strategy_name\":\"" + strategy_name + "\",";
    payload += "\"account_id\":" + LongToString(AccountInfoInteger(ACCOUNT_LOGIN)) + ",";
    payload += "\"account_equity\":" + DoubleToString(equity, 2) + ",";
    payload += "\"account_balance\":" + DoubleToString(balance, 2);
    payload += "}";

    string request = Bridge_BuildRequest(BRIDGE_CMD_CHECK_KILL, payload);
    string response;
    if(Bridge_SendRequest(request, response))
    {
        killed = JsonExtractBool(response, "killed", false);
        reason = JsonExtractString(response, "reason", "");
        return true;
    }
    return false;
}

//--- Health check
bool Bridge_GetHealth(string& status, int& active_strategies, int& active_accounts, double& portfolio_dd)
{
    string request = Bridge_BuildRequest(BRIDGE_CMD_GET_HEALTH, "{}");
    string response;
    if(Bridge_SendRequest(request, response))
    {
        if(JsonExtractBool(response, "success", false))
        {
            status = JsonExtractString(response, "status", "");
            active_strategies = JsonExtractInt(response, "active_strategies", 0);
            active_accounts = JsonExtractInt(response, "active_accounts", 0);
            portfolio_dd = JsonExtractDouble(response, "portfolio_dd_pct", 0);
            return true;
        }
    }
    return false;
}

//--- Get firm rules
bool Bridge_GetFirmRules(const string& firm_key, const string& program_name, const string& phase,
                         double& daily_dd_limit, double& max_dd_limit, double& profit_target,
                         int& min_trading_days, int& max_positions, bool& news_filter,
                         bool& weekend_hold, double& profit_split)
{
    string payload = "{";
    payload += "\"firm_key\":\"" + firm_key + "\",";
    payload += "\"program_name\":\"" + program_name + "\",";
    payload += "\"phase\":\"" + phase + "\"";
    payload += "}";

    string request = Bridge_BuildRequest(BRIDGE_CMD_GET_FIRM_RULES, payload);
    string response;
    if(Bridge_SendRequest(request, response))
    {
        if(JsonExtractBool(response, "success", false))
        {
            daily_dd_limit = JsonExtractDouble(response, "daily_dd_limit", 0);
            max_dd_limit = JsonExtractDouble(response, "max_dd_limit", 0);
            profit_target = JsonExtractDouble(response, "profit_target", 0);
            min_trading_days = JsonExtractInt(response, "min_trading_days", 0);
            max_positions = JsonExtractInt(response, "max_positions", 200);
            news_filter = JsonExtractBool(response, "news_filter", false);
            weekend_hold = JsonExtractBool(response, "weekend_hold", true);
            profit_split = JsonExtractDouble(response, "profit_split", 0.8);
            return true;
        }
    }
    return false;
}

//--- Update strategy requirements (from Quant Dash)
bool Bridge_UpdateStrategyRequirements(const StrategyRequirements& req)
{
    string payload = "{";
    payload += "\"name\":\"" + req.name + "\",";
    payload += "\"type\":\"" + req.type + "\",";
    payload += "\"symbol\":\"" + req.symbol + "\",";
    payload += "\"timeframe\":" + IntegerToString(req.timeframe) + ",";
    payload += "\"risk_per_trade_pct\":" + DoubleToString(req.risk_per_trade_pct, 6) + ",";
    payload += "\"max_drawdown_pct\":" + DoubleToString(req.max_drawdown_pct, 6) + ",";
    payload += "\"regime_filter\":" + IntegerToString(req.regime_filter) + ",";
    payload += "\"requires_funded\":" + (req.requires_funded ? "true" : "false") + ",";
    payload += "\"asset_class\":\"" + req.asset_class + "\",";
    payload += "\"min_account_size\":" + DoubleToString(req.min_account_size, 2) + ",";
    payload += "\"max_account_size\":" + DoubleToString(req.max_account_size, 2) + ",";
    payload += "\"target_dd_pct\":" + DoubleToString(req.target_dd_pct, 6) + ",";
    payload += "\"target_profit_pct\":" + DoubleToString(req.target_profit_pct, 6) + ",";
    payload += "\"min_trading_days\":" + IntegerToString(req.min_trading_days) + ",";
    payload += "\"requires_news_filter\":" + (req.requires_news_filter ? "true" : "false") + ",";
    payload += "\"allows_weekend_hold\":" + (req.allows_weekend_hold ? "true" : "false") + ",";
    payload += "\"max_positions\":" + IntegerToString(req.max_positions) + ",";
    payload += "\"expected_sharpe\":" + DoubleToString(req.expected_sharpe, 3) + ",";
    payload += "\"expected_dd_corr\":" + DoubleToString(req.expected_dd_corr, 3);
    payload += "}";

    string request = Bridge_BuildRequest(BRIDGE_CMD_UPDATE_REQUIREMENTS, payload);
    string response;
    if(Bridge_SendRequest(request, response))
    {
        return JsonExtractBool(response, "success", false);
    }
    return false;
}

//--- Set DD correlation
bool Bridge_SetDDCorrelation(const string& strat1, const string& strat2, double corr)
{
    string payload = "{";
    payload += "\"strategy1\":\"" + strat1 + "\",";
    payload += "\"strategy2\":\"" + strat2 + "\",";
    payload += "\"correlation\":" + DoubleToString(corr, 4);
    payload += "}";

    string request = Bridge_BuildRequest(BRIDGE_CMD_SET_DD_CORR, payload);
    string response;
    if(Bridge_SendRequest(request, response))
    {
        return JsonExtractBool(response, "success", false);
    }
    return false;
}

//--- Initialize bridge client
void Bridge_Init(const string& host, int port, const string& instance_id)
{
    g_bridge_host = host;
    g_bridge_port = port;
    g_meta_ea_instance_id = instance_id;
    g_bridge_connected = false;
    g_bridge_failures = 0;
    g_bridge_last_ping = 0;
    Print("MetaEABridgeClient initialized: ", host, ":", port, " instance=", instance_id);
}

//--- Heartbeat / health check
void Bridge_Heartbeat()
{
    datetime now = TimeCurrent();
    if(now - g_bridge_last_ping > 30)
    {
        string status;
        int active_strats, active_accs;
        double portfolio_dd;
        if(Bridge_GetHealth(status, active_strats, active_accs, portfolio_dd))
        {
            g_bridge_connected = true;
            g_bridge_failures = 0;
        }
        else
        {
            g_bridge_failures++;
            if(g_bridge_failures > 3)
            {
                g_bridge_connected = false;
                Print("WARNING: Bridge connection lost (", g_bridge_failures, " failures)");
            }
        }
        g_bridge_last_ping = now;
    }
}

//--- Check if bridge is connected
bool Bridge_IsConnected()
{
    return g_bridge_connected;
}

//--- Get failure count
int Bridge_GetFailureCount()
{
    return g_bridge_failures;
}

#endif // META_EA_BRIDGE_CLIENT_MQH