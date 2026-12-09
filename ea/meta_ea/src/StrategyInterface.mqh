//+------------------------------------------------------------------+
//| StrategyInterface.mqh - Standard Strategy Interface for Meta EA  |
//| All strategies must implement this interface                     |
//+------------------------------------------------------------------+
#property copyright "Trishul"
#property link      "https://trishul.trading"
#property version   "1.00"
#property strict

#ifndef STRATEGY_INTERFACE_MQH
#define STRATEGY_INTERFACE_MQH

#include <Trade\Trade.mqh>
#include <Trade\PositionInfo.mqh>
#include <Indicators\Indicators.mqh>

//+------------------------------------------------------------------+
//| Enums and Constants                                              |
//+------------------------------------------------------------------+
enum ENUM_STRATEGY_STATUS
{
   STRATEGY_INACTIVE  = 0,
   STRATEGY_ACTIVE    = 1,
   STRATEGY_PAUSED    = 2,
   STRATEGY_KILLED    = 3
};

enum ENUM_SIGNAL_TYPE
{
   SIGNAL_NONE       = 0,
   SIGNAL_LONG       = 1,
   SIGNAL_SHORT      = 2,
   SIGNAL_CLOSE_LONG = 3,
   SIGNAL_CLOSE_SHORT = 4,
   SIGNAL_CLOSE_ALL  = 5
};

enum ENUM_MARKET_REGIME
{
   REGIME_UNKNOWN      = 0,
   REGIME_TREND_UP     = 1,
   REGIME_TREND_DOWN   = 2,
   REGIME_CHOP         = 3,
   REGIME_SQUEEZE      = 4,
   REGIME_BREAKOUT     = 5,
   REGIME_OVERBOUGHT   = 6,
   REGIME_OVERSOLD     = 7
};

//+------------------------------------------------------------------+
//| Strategy parameter structure                                     |
//+------------------------------------------------------------------+
struct StrategyParams
{
   string name;
   string type;
   string symbol;
   ENUM_TIMEFRAMES timeframe;

   // Kill conditions (MUST be defined before deploy)
   double max_drawdown_pct;      // e.g., 10% = 0.10
   double max_daily_loss_pct;    // e.g., 3% = 0.03
   int    max_consecutive_losses; // e.g., 6
   string regime_filter;         // "trend", "chop", "any"

   // Target metrics for prop firm
   double target_dd_pct;
   double target_profit_pct;
   int    min_trading_days;
   double risk_per_trade_pct;    // e.g., 0.5% = 0.005

   // Dynamic parameter storage
   string param_keys[];
   double param_values[];

   int GetParamCount() const { return ArraySize(param_keys); }

   void AddParam(const string key, double value)
   {
      int idx = FindKey(key);
      if(idx >= 0)
      {
         param_values[idx] = value;
      }
      else
      {
         int n = ArraySize(param_keys);
         ArrayResize(param_keys, n+1);
         ArrayResize(param_values, n+1);
         param_keys[n] = key;
         param_values[n] = value;
      }
   }

   double GetParam(const string key, double default_value=0) const
   {
      int idx = FindKey(key);
      if(idx >= 0) return param_values[idx];
      return default_value;
   }

   int GetParamInt(const string key, int default_value=0) const
   {
      return (int)GetParam(key, default_value);
   }

private:
   int FindKey(const string key) const
   {
      for(int i=0; i<ArraySize(param_keys); i++)
      {
         if(param_keys[i] == key) return i;
      }
      return -1;
   }
};

//+------------------------------------------------------------------+
//| Signal structure (for router)                                    |
//+------------------------------------------------------------------+
struct Signal
{
   ENUM_SIGNAL_TYPE type;
   string symbol;
   double price;
   double sl;
   double tp;
   double volume;
   double risk_pct;
   int    magic;
   string comment;
   datetime expiry;
   ENUM_MARKET_REGIME regime;
   double confidence;

   void Signal()
   {
      type = SIGNAL_NONE;
      price = 0; sl = 0; tp = 0;
      volume = 0; risk_pct = 0;
      magic = 0; expiry = 0;
      regime = REGIME_UNKNOWN;
      confidence = 0;
   }
};

//+------------------------------------------------------------------+
//| Trade result structure                                           |
//+------------------------------------------------------------------+
struct TradeResult
{
   ulong  ticket;
   string symbol;
   int    type;
   double volume;
   double price_open;
   double price_close;
   double profit;
   double commission;
   double swap;
   datetime time_open;
   datetime time_close;
   int    magic;
   string comment;
   int    retcode;

   void TradeResult()
   {
      ticket = 0; type = 0; volume = 0;
      price_open = 0; price_close = 0;
      profit = 0; commission = 0; swap = 0;
      time_open = 0; time_close = 0;
      magic = 0; retcode = 0;
   }
};

//+------------------------------------------------------------------+
//| Routing decision structure                                       |
//+------------------------------------------------------------------+
struct RoutingDecision
{
   bool   routed;
   long   account_id;
   string reason;
   double confidence;
   string firm_key;
   string program_name;
   string phase;

   void RoutingDecision()
   {
      routed = false; account_id = 0;
      confidence = 0;
   }
};

//+------------------------------------------------------------------+
//| Risk check result structure                                      |
//+------------------------------------------------------------------+
struct RiskCheckResult
{
   bool   allowed;
   string reason;
   double max_volume;
   double suggested_volume;
   bool   kill_switch;

   void RiskCheckResult()
   {
      allowed = true; reason = "";
      max_volume = 0; suggested_volume = 0;
      kill_switch = false;
   }
};

//+------------------------------------------------------------------+
//| Account risk state                                               |
//+------------------------------------------------------------------+
struct AccountRiskState
{
   long   account_id;
   string firm_key;
   string program_name;
   string phase;
   double starting_equity;
   double current_equity;
   double peak_equity;
   double daily_pnl;
   double weekly_pnl;
   double phase_pnl;
   int    trades_today;
   int    trades_this_week;
   int    consecutive_wins;
   int    consecutive_losses;
   datetime last_trade_time;
   datetime last_reset_time;
   int    trading_days;
   bool   killed;
   bool   daily_dd_breached;
   bool   max_dd_breached;
   bool   weekly_dd_breached;

   void AccountRiskState()
   {
      account_id = 0;
      starting_equity = 0; current_equity = 0; peak_equity = 0;
      daily_pnl = 0; weekly_pnl = 0; phase_pnl = 0;
      trades_today = 0; trades_this_week = 0;
      consecutive_wins = 0; consecutive_losses = 0;
      last_trade_time = 0; last_reset_time = 0;
      trading_days = 0;
      killed = false; daily_dd_breached = false;
      max_dd_breached = false; weekly_dd_breached = false;
   }
};

//+------------------------------------------------------------------+
//| Strategy account state                                           |
//+------------------------------------------------------------------+
struct StrategyAccountState
{
   string strategy_name;
   long   account_id;
   double peak_equity;
   double current_equity;
   double daily_pnl;
   int    trades_today;
   int    consecutive_wins;
   int    consecutive_losses;
   bool   killed;
   datetime last_trade_time;

   void StrategyAccountState()
   {
      account_id = 0; peak_equity = 0; current_equity = 0; daily_pnl = 0;
      trades_today = 0; consecutive_wins = 0; consecutive_losses = 0;
      killed = false; last_trade_time = 0;
   }
};

//+------------------------------------------------------------------+
//| Account info for router                                          |
//+------------------------------------------------------------------+
struct AccountInfo
{
   long   account_id;
   string firm_key;
   string program_name;
   string phase;
   double balance;
   double equity;
   double starting_balance;
   bool   is_active;
   double max_risk_pct;
   string symbol_filter;
   ENUM_TIMEFRAMES tf_filter;
   string assigned_strategy;

   void AccountInfo()
   {
      account_id = 0; balance = 0; equity = 0; starting_balance = 0;
      is_active = false; max_risk_pct = 0; tf_filter = 0;
   }
};

//+------------------------------------------------------------------+
//| Portfolio risk limits                                            |
//+------------------------------------------------------------------+
struct PortfolioRiskLimits
{
   double max_portfolio_dd_pct;
   double max_daily_portfolio_loss_pct;
   double max_strategy_dd_pct;
   double max_strategy_daily_loss_pct;
   int    max_concurrent_strategies;
   int    max_accounts_per_firm;
   double max_correlation;

   void PortfolioRiskLimits()
   {
      max_portfolio_dd_pct = 0.10;
      max_daily_portfolio_loss_pct = 0.03;
      max_strategy_dd_pct = 0.15;
      max_strategy_daily_loss_pct = 0.05;
      max_concurrent_strategies = 20;
      max_accounts_per_firm = 5;
      max_correlation = 0.5;
   }
};

//+------------------------------------------------------------------+
//| Strategy Requirements for Router                                 |
//+------------------------------------------------------------------+
struct StrategyRequirements
{
   string name;
   string type;
   string symbol;
   ENUM_TIMEFRAMES timeframe;
   double risk_per_trade_pct;
   double max_drawdown_pct;
   ENUM_MARKET_REGIME regime_filter;
   bool   requires_funded;
   string firm_preference[];
   int    firm_pref_count;

   // Router-specific fields
   string asset_class;
   double min_account_size;
   double max_account_size;
   double target_dd_pct;
   double target_profit_pct;
   int    min_trading_days;
   bool   requires_news_filter;
   bool   allows_weekend_hold;
   int    max_positions;
   double expected_sharpe;
   double expected_dd_corr;

   void StrategyRequirements()
   {
      timeframe = PERIOD_CURRENT;
      risk_per_trade_pct = 0.005;
      max_drawdown_pct = 0.10;
      regime_filter = REGIME_UNKNOWN;
      requires_funded = false;
      firm_pref_count = 0;
      asset_class = "";
      min_account_size = 0;
      max_account_size = 0;
      target_dd_pct = 0;
      target_profit_pct = 0;
      min_trading_days = 4;
      requires_news_filter = false;
      allows_weekend_hold = true;
      max_positions = 10;
      expected_sharpe = 1.0;
      expected_dd_corr = 0.3;
   }

   void AddFirmPref(const string firm)
   {
      if(firm_pref_count >= 20) return;
      ArrayResize(firm_preference, firm_pref_count + 1);
      firm_preference[firm_pref_count] = firm;
      firm_pref_count++;
   }
};

//+------------------------------------------------------------------+
//| Base Strategy Class (CBaseStrategy)                              |
//| All strategies inherit from this                                 |
//+------------------------------------------------------------------+
class CBaseStrategy
{
protected:
   CTrade            m_trade;
   CPositionInfo     m_position_info;
   StrategyParams    m_params;
   ENUM_STRATEGY_STATUS m_status;
   int               m_consecutive_losses;
   int               m_consecutive_wins;
   double            m_daily_pnl;
   double            m_peak_equity;
   int               m_trades_today;

public:
   CBaseStrategy()
   {
      m_status = STRATEGY_INACTIVE;
      m_consecutive_losses = 0;
      m_consecutive_wins = 0;
      m_daily_pnl = 0;
      m_peak_equity = 0;
      m_trades_today = 0;

      // Default kill conditions
      m_params.max_drawdown_pct = 0.10;
      m_params.max_daily_loss_pct = 0.03;
      m_params.max_consecutive_losses = 8;
      m_params.regime_filter = "any";
      m_params.risk_per_trade_pct = 0.005;
   }

   virtual ~CBaseStrategy() {}

   // Initialize strategy with JSON params
   virtual bool OnInit(const string& params_json) = 0;

   // Cleanup on deinitialization
   virtual void OnDeinit() {}

   // Called on every tick - main strategy logic
   virtual void OnTick() = 0;

   // Called when a trade event occurs
   virtual void OnTrade(const TradeResult& result) {}

   // Return strategy parameters
   virtual StrategyParams GetParams() const { return m_params; }

   // Get strategy name
   virtual string Name() const = 0;

   // Get strategy type
   virtual string Type() const = 0;

   // Get current status
   ENUM_STRATEGY_STATUS Status() const { return m_status; }

   // Set status
   void SetStatus(ENUM_STRATEGY_STATUS status) { m_status = status; }

   // Check if strategy is ready to trade
   virtual bool IsReady() const { return m_status == STRATEGY_ACTIVE; }

   // Check if strategy is active (for router)
   virtual bool IsActive() const { return m_status == STRATEGY_ACTIVE; }

   // Get current signal for router
   virtual bool GetSignal(Signal& signal) { return false; }

   // Detect market regime
   virtual ENUM_MARKET_REGIME DetectRegime() { return REGIME_UNKNOWN; }

   // Reset strategy state
   virtual void Reset()
   {
      m_consecutive_losses = 0;
      m_consecutive_wins = 0;
      m_daily_pnl = 0;
      m_peak_equity = 0;
      m_trades_today = 0;
   }

   // Check kill conditions
   bool CheckKillConditions(double equity, double balance)
   {
      if(balance <= 0) return false;

      // Max drawdown
      if(m_peak_equity > 0)
      {
         double dd = (m_peak_equity - equity) / m_peak_equity;
         if(dd >= m_params.max_drawdown_pct)
            return true;
      }

      // Max daily loss
      if(m_daily_pnl < 0)
      {
         double daily_loss_pct = MathAbs(m_daily_pnl) / balance;
         if(daily_loss_pct >= m_params.max_daily_loss_pct)
            return true;
      }

      // Consecutive losses
      if(m_consecutive_losses >= m_params.max_consecutive_losses)
         return true;

      return false;
   }

   // Record win
   void RecordWin()
   {
      m_consecutive_wins++;
      m_consecutive_losses = 0;
   }

   // Record loss
   void RecordLoss()
   {
      m_consecutive_losses++;
      m_consecutive_wins = 0;
   }

   // Update daily P&L
   void UpdateDailyPnL(double pnl)
   {
      m_daily_pnl += pnl;
   }

   // Update peak equity
   void UpdatePeakEquity(double equity)
   {
      if(equity > m_peak_equity)
         m_peak_equity = equity;
   }

   // Increment trades today
   void IncrementTrades() { m_trades_today++; }

   // Get trades today
   int TradesToday() const { return m_trades_today; }

protected:
   // Open a position with risk-based sizing
   bool OpenPosition(const string symbol, ENUM_POSITION_TYPE type, double volume,
                     double sl, double tp, const string comment="")
   {
      if(volume <= 0) return false;

      double vol_step = SymbolInfoDouble(symbol, SYMBOL_VOLUME_STEP);
      double vol_min = SymbolInfoDouble(symbol, SYMBOL_VOLUME_MIN);
      double vol_max = SymbolInfoDouble(symbol, SYMBOL_VOLUME_MAX);

      if(vol_step > 0)
         volume = MathFloor(volume / vol_step) * vol_step;
      volume = MathMax(volume, vol_min);
      volume = MathMin(volume, vol_max);

      m_trade.SetDeviationInPoints(10);
      m_trade.SetExpertMagicNumber(0x5452495348554C); // "TRISHUL"

      bool result = false;
      if(type == POSITION_TYPE_BUY)
         result = m_trade.Buy(volume, symbol, 0, sl, tp, comment);
      else
         result = m_trade.Sell(volume, symbol, 0, sl, tp, comment);

      if(!result)
      {
         Print("Failed to open position: ", m_trade.ResultRetcode(), " - ", m_trade.ResultRetcodeDescription());
      }

      return result;
   }

   // Close position by ticket
   bool ClosePosition(ulong ticket)
   {
      return m_trade.PositionClose(ticket);
   }

   // Modify position SL/TP
   bool ModifyPosition(ulong ticket, double sl, double tp)
   {
      return m_trade.PositionModify(ticket, sl, tp);
   }

   // Calculate lot size based on risk percentage
   double CalculateLotSize(const string symbol, double entry, double sl, double risk_pct)
   {
      double risk_amount = AccountInfoDouble(ACCOUNT_BALANCE) * risk_pct;
      double sl_points = MathAbs(entry - sl);
      double tick_value = SymbolInfoDouble(symbol, SYMBOL_TRADE_TICK_VALUE);
      double point = SymbolInfoDouble(symbol, SYMBOL_POINT);

      if(sl_points <= 0 || tick_value <= 0 || point <= 0)
         return 0;

      double sl_price_points = sl_points / point;
      double lot = risk_amount / (sl_price_points * tick_value);

      double lot_step = SymbolInfoDouble(symbol, SYMBOL_VOLUME_STEP);
      double lot_min = SymbolInfoDouble(symbol, SYMBOL_VOLUME_MIN);
      double lot_max = SymbolInfoDouble(symbol, SYMBOL_VOLUME_MAX);

      if(lot_step > 0)
         lot = MathFloor(lot / lot_step) * lot_step;
      lot = MathMax(lot, lot_min);
      lot = MathMin(lot, lot_max);

      return lot;
   }

   // Check if we already have a position on this symbol
   bool HasPosition(const string symbol) const
   {
      for(int i=0; i<PositionsTotal(); i++)
      {
         ulong ticket = PositionGetTicket(i);
         if(PositionSelectByTicket(ticket))
         {
            if(PositionGetString(POSITION_SYMBOL) == symbol)
               return true;
         }
      }
      return false;
   }

   // Get current position info
   bool GetPositionInfo(const string symbol, ENUM_POSITION_TYPE& type, double& volume, double& open_price, double& sl, double& tp) const
   {
      for(int i=0; i<PositionsTotal(); i++)
      {
         ulong ticket = PositionGetTicket(i);
         if(PositionSelectByTicket(ticket))
         {
            if(PositionGetString(POSITION_SYMBOL) == symbol)
            {
               type = (ENUM_POSITION_TYPE)PositionGetInteger(POSITION_TYPE);
               volume = PositionGetDouble(POSITION_VOLUME);
               open_price = PositionGetDouble(POSITION_PRICE_OPEN);
               sl = PositionGetDouble(POSITION_SL);
               tp = PositionGetDouble(POSITION_TP);
               return true;
            }
         }
      }
      return false;
   }

   // Parse JSON params (simple string parsing)
   bool ParseParams(const string& json)
   {
      if(json == "") return true;
      return true; // Simplified - actual parsing in derived classes
   }

   double GetParam(const string json, const string key, double default_val=0)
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
         if((c >= '0' && c <= '9') || c == '.' || c == '-' || c == 'e' || c == 'E')
         {
            val += CharToString(c);
            pos++;
         }
         else break;
      }
      return val != "" ? StringToDouble(val) : default_val;
   }

   int GetParamInt(const string json, const string key, int default_val=0)
   {
      return (int)GetParam(json, key, default_val);
   }

   bool IsTradingSession()
   {
      return true; // FX trades 24h - override in derived for session-specific
   }
};

//+------------------------------------------------------------------+
//| IStrategy Interface (for MetaEA compatibility)                   |
//| Matches CBaseStrategy signatures                                 |
//+------------------------------------------------------------------+
class IStrategy
{
public:
   virtual ~IStrategy() {}

   // MetaEA calls these - matches CBaseStrategy signatures
   virtual bool OnInit(const string& params_json) = 0;
   virtual void OnDeinit() = 0;
   virtual void OnTick() = 0;
   virtual void OnTrade(const TradeResult& result) = 0;

   // Standard interface
   virtual StrategyParams GetParams() const = 0;
   virtual string Name() const = 0;
   virtual string Type() const = 0;
   virtual bool IsReady() const { return true; }
   virtual bool GetSignal(Signal& signal) { return false; }

   // Status management
   virtual ENUM_STRATEGY_STATUS Status() const { return STRATEGY_INACTIVE; }
   virtual void SetStatus(ENUM_STRATEGY_STATUS s) {}
   virtual bool IsActive() const { return Status() == STRATEGY_ACTIVE; }
};

//+------------------------------------------------------------------+
//| Adapter: Wraps CBaseStrategy as IStrategy                        |
//+------------------------------------------------------------------+
class CStrategyAdapter : public IStrategy
{
private:
   CBaseStrategy* m_strategy;

public:
   CStrategyAdapter(CBaseStrategy* strategy) : m_strategy(strategy) {}
   ~CStrategyAdapter()
   {
      if(m_strategy != NULL)
      {
         delete m_strategy;
         m_strategy = NULL;
      }
   }

   virtual bool OnInit(const string& params_json) override
   {
      return m_strategy.OnInit(params_json);
   }

   virtual void OnDeinit() override
   {
      m_strategy.OnDeinit();
   }

   virtual void OnTick() override
   {
      m_strategy.OnTick();
   }

   virtual void OnTrade(const TradeResult& result) override
   {
      m_strategy.OnTrade(result);
   }

   virtual StrategyParams GetParams() const override
   {
      return m_strategy.GetParams();
   }

   virtual string Name() const override
   {
      return m_strategy.Name();
   }

   virtual string Type() const override
   {
      return m_strategy.Type();
   }

   virtual bool IsReady() const override
   {
      return m_strategy.IsReady();
   }

   virtual bool GetSignal(Signal& signal) override
   {
      return m_strategy.GetSignal(signal);
   }

   virtual ENUM_STRATEGY_STATUS Status() const override
   {
      return m_strategy.Status();
   }

   virtual void SetStatus(ENUM_STRATEGY_STATUS s) override
   {
      m_strategy.SetStatus(s);
   }

   virtual bool IsActive() const override
   {
      return m_strategy.IsActive();
   }

   // Access to base strategy for extended methods
   CBaseStrategy* GetBase() { return m_strategy; }

   // Extended methods (not in IStrategy but available via cast)
   bool GetSignalExt(Signal& signal) { return m_strategy.GetSignal(signal); }
   ENUM_MARKET_REGIME DetectRegime() { return m_strategy.DetectRegime(); }
   void Reset() { m_strategy.Reset(); }
};

//+------------------------------------------------------------------+
//| Strategy Factory                                                 |
//+------------------------------------------------------------------+
class CStrategyFactory
{
private:
   struct StrategyRegistry
   {
      string names[50];
      int count;

      StrategyRegistry() : count(0) {}

      void Add(const string name)
      {
         if(count >= 50) return;
         for(int i=0; i<count; i++)
            if(names[i] == name) return; // Already registered
         names[count++] = name;
      }

      bool Exists(const string name) const
      {
         for(int i=0; i<count; i++)
            if(names[i] == name) return true;
         return false;
      }
   };

   StrategyRegistry m_registry;

public:
   CStrategyFactory() {}

   // Register a strategy name (for MetaEA tracking)
   void RegisterStrategy(const string name, const string type)
   {
      m_registry.Add(name);
   }

   bool IsRegistered(const string name) const
   {
      return m_registry.Exists(name);
   }

   int GetCount() const { return m_registry.count; }
   string GetName(int index) const { return (index >= 0 && index < m_registry.count) ? m_registry.names[index] : ""; }
};

//+------------------------------------------------------------------+
//| CiDonchian - Donchian Channel Indicator                         |
//+------------------------------------------------------------------+
class CiDonchian
{
private:
   string    m_symbol;
   ENUM_TIMEFRAMES m_timeframe;
   int       m_period;
   int       m_handle_upper;
   int       m_handle_lower;
   int       m_handle_middle;
   bool      m_created;

public:
   CiDonchian(const string symbol="", ENUM_TIMEFRAMES timeframe=PERIOD_CURRENT, int period=20)
   {
      m_symbol = symbol;
      m_timeframe = timeframe;
      m_period = period;
      m_handle_upper = INVALID_HANDLE;
      m_handle_lower = INVALID_HANDLE;
      m_handle_middle = INVALID_HANDLE;
      m_created = false;
   }

   ~CiDonchian()
   {
      Release();
   }

   bool Create()
   {
      if(m_created) return true;

      string sym = (m_symbol == "") ? _Symbol : m_symbol;
      ENUM_TIMEFRAMES tf = (m_timeframe == PERIOD_CURRENT) ? _Period : m_timeframe;

      // Donchian channels using iHighest/iLowest
      // We'll use custom calculation instead of indicator handles for simplicity
      m_created = true;
      return true;
   }

   bool IsReady() const { return m_created; }

   double GetUpper(int shift=0) const
   {
      string sym = (m_symbol == "") ? _Symbol : m_symbol;
      ENUM_TIMEFRAMES tf = (m_timeframe == PERIOD_CURRENT) ? _Period : m_timeframe;
      return iHighest(sym, tf, MODE_HIGH, m_period, shift);
   }

   double GetLower(int shift=0) const
   {
      string sym = (m_symbol == "") ? _Symbol : m_symbol;
      ENUM_TIMEFRAMES tf = (m_timeframe == PERIOD_CURRENT) ? _Period : m_timeframe;
      return iLowest(sym, tf, MODE_LOW, m_period, shift);
   }

   double GetMiddle(int shift=0) const
   {
      return (GetUpper(shift) + GetLower(shift)) / 2.0;
   }

   void Release()
   {
      m_created = false;
   }
};

//+------------------------------------------------------------------+
//| Global factory instance                                          |
//+------------------------------------------------------------------+
// CStrategyFactory g_strategy_factory;  // DEFINED IN MetaEA.mq5 - remove duplicate

#include "indicator_helpers.mqh"
#endif // STRATEGY_INTERFACE_MQH


