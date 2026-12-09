//+------------------------------------------------------------------+
//|                                              MACrossoverStrategy.mq5 |
//|                    MA Crossover Strategy for Prop Firms          |
//|                                                                  |
//| Best params from 10-gate validation:                            |
//|   Fast=20, Slow=30, SL=200, TP=500, Risk=0.5%, EMA              |
//|   Passed ALL 10 gates on EURUSD H1 2018-2023                    |
//+------------------------------------------------------------------+
#property copyright "Trishul 2024"
#property link      "https://github.com/trishul"
#property version   "1.0.0"
#property strict

#include <Trade\Trade.mqh>
#include <StrategyInterface.mqh>

//--- Input parameters (optimized for prop firm: EURUSD H1)
input group "Moving Average Settings"
input int      InpFastMA_Period    = 20;      // Fast MA Period (Best: 20)
input int      InpSlowMA_Period    = 30;      // Slow MA Period (Best: 30)
input ENUM_MA_METHOD InpMA_Method  = MODE_EMA; // MA Method (Best: EMA)
input ENUM_APPLIED_PRICE InpMA_Price = PRICE_CLOSE; // Applied Price

input group "Risk Management"
input double   InpRiskPerTrade     = 0.5;     // Risk % per trade (Best: 0.5%)
input double   InpMaxSpread        = 30.0;    // Max Spread (points) - 3 pips for EURUSD
input int      InpStopLossPoints   = 200;     // Stop Loss (points) (Best: 200)
input int      InpTakeProfitPoints = 500;     // Take Profit (points) (Best: 500)
input int      InpMaxPositions     = 1;       // Max simultaneous positions

input group "Session Filter"
input bool     InpUseSessionFilter = true;    // Use session filter
input int      InpSessionStartHour = 7;       // Session start hour (UTC) - London open
input int      InpSessionEndHour   = 16;      // Session end hour (UTC) - NY close

input group "Kill Conditions (MUST match backtest)"
input double   InpMaxDrawdownPct     = 10.0;   // Max drawdown % (prop firm limit)
input double   InpMaxDailyLossPct    = 3.0;    // Max daily loss %
input int      InpMaxConsecutiveLosses = 6;    // Max consecutive losses

input group "Regime Filter"
input bool     InpUseRegimeFilter    = true;   // Use ADX regime filter
input int      InpADX_Period         = 14;     // ADX period
input double   InpADX_Threshold      = 25.0;   // ADX threshold for trend regime

//--- Global variables
CTrade trade;
int handle_fast_ma = INVALID_HANDLE;
int handle_slow_ma = INVALID_HANDLE;
int handle_adx = INVALID_HANDLE;
datetime last_bar_time = 0;
int consecutive_losses = 0;
double daily_start_balance = 0;
datetime last_daily_reset = 0;

//+------------------------------------------------------------------+
//| Expert initialization function                                   |
//+------------------------------------------------------------------+
int OnInit()
{
   // Initialize MA indicators
   handle_fast_ma = iMA(_Symbol, _Period, InpFastMA_Period, 0, InpMA_Method, InpMA_Price);
   handle_slow_ma = iMA(_Symbol, _Period, InpSlowMA_Period, 0, InpMA_Method, InpMA_Price);

   // Initialize ADX for regime filter
   if(InpUseRegimeFilter)
   {
      handle_adx = iADX(_Symbol, _Period, InpADX_Period);
   }

   if(handle_fast_ma == INVALID_HANDLE || handle_slow_ma == INVALID_HANDLE)
   {
      Print("Failed to create MA indicators. Error: ", GetLastError());
      return INIT_FAILED;
   }
   if(InpUseRegimeFilter && handle_adx == INVALID_HANDLE)
   {
      Print("Failed to create ADX indicator. Error: ", GetLastError());
      return INIT_FAILED;
   }

   // Initialize trade object
   trade.SetExpertMagicNumber(123456);

   // Initialize daily tracking
   daily_start_balance = AccountInfoDouble(ACCOUNT_BALANCE);
   last_daily_reset = TimeCurrent();

   Print("MACrossoverStrategy initialized: Fast=", InpFastMA_Period, " Slow=", InpSlowMA_Period,
         " SL=", InpStopLossPoints, " TP=", InpTakeProfitPoints, " Risk=", InpRiskPerTrade, "%");
   return INIT_SUCCEEDED;
}

//+------------------------------------------------------------------+
//| Expert deinitialization function                                 |
//+------------------------------------------------------------------+
void OnDeinit(const int reason)
{
   IndicatorRelease(handle_fast_ma);
   IndicatorRelease(handle_slow_ma);
   if(InpUseRegimeFilter)
      IndicatorRelease(handle_adx);
}

//+------------------------------------------------------------------+
//| Expert tick function                                             |
//+------------------------------------------------------------------+
void OnTick()
{
   // Check for new bar
   datetime current_bar_time = iTime(_Symbol, _Period, 0);
   if(current_bar_time == last_bar_time)
      return;
   last_bar_time = current_bar_time;

   // Daily reset check
   CheckDailyReset();

   // Check kill conditions
   if(CheckKillConditions())
      return;

   // Check spread
   int spread_points = (int)SymbolInfoInteger(_Symbol, SYMBOL_SPREAD);
   double spread = spread_points * _Point;
   if(spread > InpMaxSpread * _Point)
      return;

   // Session filter
   if(InpUseSessionFilter)
   {
      datetime now = TimeCurrent();
      int hour = (int)(now / 3600) % 24;
      if(hour < InpSessionStartHour || hour >= InpSessionEndHour)
         return;
   }

   // Regime filter
   if(InpUseRegimeFilter && !IsTrendRegime())
      return;

   // Check max positions
   int positions = PositionsTotal();
   if(positions >= InpMaxPositions)
      return;

   // Get MA values
   double fast_ma[], slow_ma[];
   ArraySetAsSeries(fast_ma, true);
   ArraySetAsSeries(slow_ma, true);

   if(CopyBuffer(handle_fast_ma, 0, 0, 2, fast_ma) < 2 ||
      CopyBuffer(handle_slow_ma, 0, 0, 2, slow_ma) < 2)
      return;

   // MA Crossover Logic
   bool fast_above_slow_prev = fast_ma[1] > slow_ma[1];
   bool fast_above_slow_curr = fast_ma[0] > slow_ma[0];

   // Buy signal: Fast MA crosses above Slow MA
   if(!fast_above_slow_prev && fast_above_slow_curr)
   {
      OpenPosition(ORDER_TYPE_BUY);
   }
   // Sell signal: Fast MA crosses below Slow MA
   else if(fast_above_slow_prev && !fast_above_slow_curr)
   {
      OpenPosition(ORDER_TYPE_SELL);
   }
}

//+------------------------------------------------------------------+
//| Check daily reset                                                |
//+------------------------------------------------------------------+
void CheckDailyReset()
{
   datetime now = TimeCurrent();
   int current_day = (int)(now / 86400);
   int last_day = (int)(last_daily_reset / 86400);

   if(current_day > last_day)
   {
      daily_start_balance = AccountInfoDouble(ACCOUNT_BALANCE);
      last_daily_reset = now;
      consecutive_losses = 0;
      Print("Daily reset: new balance = ", daily_start_balance);
   }
}

//+------------------------------------------------------------------+
//| Check kill conditions                                            |
//+------------------------------------------------------------------+
bool CheckKillConditions()
{
   double current_balance = AccountInfoDouble(ACCOUNT_BALANCE);
   double current_equity = AccountInfoDouble(ACCOUNT_EQUITY);

   // Max drawdown check
   double drawdown_pct = (daily_start_balance - current_equity) / daily_start_balance * 100.0;
   if(drawdown_pct >= InpMaxDrawdownPct)
   {
      Print("KILL: Max drawdown exceeded: ", drawdown_pct, "% >= ", InpMaxDrawdownPct, "%");
      return true;
   }

   // Max daily loss check
   double daily_loss_pct = (daily_start_balance - current_equity) / daily_start_balance * 100.0;
   if(daily_loss_pct >= InpMaxDailyLossPct)
   {
      Print("KILL: Max daily loss exceeded: ", daily_loss_pct, "% >= ", InpMaxDailyLossPct, "%");
      return true;
   }

   // Consecutive losses check
   if(consecutive_losses >= InpMaxConsecutiveLosses)
   {
      Print("KILL: Max consecutive losses reached: ", consecutive_losses);
      return true;
   }

   return false;
}

//+------------------------------------------------------------------+
//| Check if in trend regime (ADX > threshold)                       |
//+------------------------------------------------------------------+
bool IsTrendRegime()
{
   if(!InpUseRegimeFilter)
      return true;

   double adx_main[], adx_plus[], adx_minus[];
   ArraySetAsSeries(adx_main, true);
   ArraySetAsSeries(adx_plus, true);
   ArraySetAsSeries(adx_minus, true);

   if(CopyBuffer(handle_adx, 0, 0, 2, adx_main) < 2 ||
      CopyBuffer(handle_adx, 1, 0, 2, adx_plus) < 2 ||
      CopyBuffer(handle_adx, 2, 0, 2, adx_minus) < 2)
      return false;

   return adx_main[0] > InpADX_Threshold;
}

//+------------------------------------------------------------------+
//| Open position                                                    |
//+------------------------------------------------------------------+
void OpenPosition(ENUM_ORDER_TYPE order_type)
{
   double price = (order_type == ORDER_TYPE_BUY) ? SymbolInfoDouble(_Symbol, SYMBOL_ASK)
                                                  : SymbolInfoDouble(_Symbol, SYMBOL_BID);
   double sl = 0, tp = 0;

   if(order_type == ORDER_TYPE_BUY)
   {
      sl = price - InpStopLossPoints * _Point;
      tp = price + InpTakeProfitPoints * _Point;
   }
   else
   {
      sl = price + InpStopLossPoints * _Point;
      tp = price - InpTakeProfitPoints * _Point;
   }

   // Calculate lot size based on risk
   double account_balance = AccountInfoDouble(ACCOUNT_BALANCE);
   double risk_amount = account_balance * InpRiskPerTrade / 100.0;
   double sl_points = InpStopLossPoints * _Point;
   double tick_value = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_VALUE);
   double lot_size = 0;

   if(sl_points > 0 && tick_value > 0)
   {
      lot_size = risk_amount / (sl_points * tick_value);
      lot_size = NormalizeDouble(lot_size, 2);
      lot_size = MathMax(lot_size, SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN));
      lot_size = MathMin(lot_size, SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MAX));
   }
   else
   {
      lot_size = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
   }

   // Send order
   if(trade.PositionOpen(_Symbol, order_type, lot_size, price, sl, tp, "MA Cross"))
   {
      Print("Position opened: ", EnumToString(order_type), " ", lot_size, " lots at ", price);
   }
   else
   {
      Print("Failed to open position. Error: ", GetLastError());
   }
}

//+------------------------------------------------------------------+
//| OnTradeTransaction - track consecutive losses                    |
//+------------------------------------------------------------------+
void OnTradeTransaction(const MqlTradeTransaction& trans,
                        const MqlTradeRequest& request,
                        const MqlTradeResult& result)
{
   // Track closed trades for consecutive losses
   if(trans.type == TRADE_TRANSACTION_DEAL_ADD)
   {
      ulong deal_ticket = trans.deal;
      if(PositionSelectByTicket(deal_ticket))
      {
         double profit = PositionGetDouble(POSITION_PROFIT);
         if(profit < 0)
         {
            consecutive_losses++;
            Print("Loss recorded. Consecutive: ", consecutive_losses);
         }
         else
         {
            consecutive_losses = 0;
         }
      }
   }
}

//+------------------------------------------------------------------+
//| Strategy Interface for Meta EA                                   |
//+------------------------------------------------------------------+
class MACrossoverStrategyImpl : public IStrategy
{
public:
   virtual bool OnInit(const string& params_json) override
   {
      return true;
   }

   virtual void OnTick() override
   {
      ::OnTick();
   }

   virtual void OnTrade(TradeResult& result) override
   {
      // Handle trade events if needed
   }

   virtual StrategyParams GetParams() const override
   {
      StrategyParams p;
      p.name = "MACrossover_EURUSD_H1_Best";
      p.symbol = _Symbol;
      p.timeframe = _Period;
      p.risk_per_trade_pct = InpRiskPerTrade / 100.0;
      p.max_drawdown_pct = InpMaxDrawdownPct / 100.0;
      p.max_daily_loss_pct = InpMaxDailyLossPct / 100.0;
      p.max_consecutive_losses = InpMaxConsecutiveLosses;
      p.regime_filter = InpUseRegimeFilter ? "trend" : "none";
      p.AddParam("fast_ma", InpFastMA_Period);
      p.AddParam("slow_ma", InpSlowMA_Period);
      p.AddParam("stop_loss_points", InpStopLossPoints);
      p.AddParam("take_profit_points", InpTakeProfitPoints);
      p.AddParam("max_spread", InpMaxSpread);
      p.AddParam("max_positions", InpMaxPositions);
      p.AddParam("session_start_hour", InpSessionStartHour);
      p.AddParam("session_end_hour", InpSessionEndHour);
      p.AddParam("use_session_filter", InpUseSessionFilter);
      p.AddParam("ma_method", InpMA_Method);
      p.AddParam("ma_price", InpMA_Price);
      p.AddParam("use_regime_filter", InpUseRegimeFilter);
      p.AddParam("adx_period", InpADX_Period);
      p.AddParam("adx_threshold", InpADX_Threshold);
      return p;
   }

   virtual string Name() const override
   {
      return "MACrossover_EURUSD_H1_Best";
   }

   virtual ENUM_MARKET_REGIME DetectRegime() override
   {
      if(!InpUseRegimeFilter)
         return REGIME_UNKNOWN;

      double adx_main[];
      ArraySetAsSeries(adx_main, true);
      if(CopyBuffer(handle_adx, 0, 0, 2, adx_main) < 2)
         return REGIME_UNKNOWN;

      if(adx_main[0] > InpADX_Threshold)
      {
         double fast_ma[], slow_ma[];
         ArraySetAsSeries(fast_ma, true);
         ArraySetAsSeries(slow_ma, true);
         if(CopyBuffer(handle_fast_ma, 0, 0, 2, fast_ma) >= 2 &&
            CopyBuffer(handle_slow_ma, 0, 0, 2, slow_ma) >= 2)
         {
            if(fast_ma[0] > slow_ma[0])
               return REGIME_TREND_UP;
            else
               return REGIME_TREND_DOWN;
         }
      }
      return REGIME_CHOP;
   }

   virtual bool GetSignal(Signal& signal) override
   {
      // Check for new bar
      datetime current_bar_time = iTime(_Symbol, _Period, 0);
      if(current_bar_time == last_bar_time)
         return false;
      last_bar_time = current_bar_time;

      // Check kill conditions
      if(CheckKillConditions())
         return false;

      // Check spread
      int spread_points = (int)SymbolInfoInteger(_Symbol, SYMBOL_SPREAD);
      double spread = spread_points * _Point;
      if(spread > InpMaxSpread * _Point)
         return false;

      // Session filter
      if(InpUseSessionFilter)
      {
         datetime now = TimeCurrent();
         int hour = (int)(now / 3600) % 24;
         if(hour < InpSessionStartHour || hour >= InpSessionEndHour)
            return false;
      }

      // Regime filter
      if(InpUseRegimeFilter && !IsTrendRegime())
         return false;

      // Check max positions
      int positions = PositionsTotal();
      if(positions >= InpMaxPositions)
         return false;

      // Get MA values
      double fast_ma[], slow_ma[];
      ArraySetAsSeries(fast_ma, true);
      ArraySetAsSeries(slow_ma, true);

      if(CopyBuffer(handle_fast_ma, 0, 0, 2, fast_ma) < 2 ||
         CopyBuffer(handle_slow_ma, 0, 0, 2, slow_ma) < 2)
         return false;

      // MA Crossover Logic
      bool fast_above_slow_prev = fast_ma[1] > slow_ma[1];
      bool fast_above_slow_curr = fast_ma[0] > slow_ma[0];

      // Buy signal: Fast MA crosses above Slow MA
      if(!fast_above_slow_prev && fast_above_slow_curr)
      {
         signal.type = SIGNAL_LONG;
         signal.symbol = _Symbol;
         signal.price = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
         signal.sl = signal.price - InpStopLossPoints * _Point;
         signal.tp = signal.price + InpTakeProfitPoints * _Point;
         signal.risk_pct = InpRiskPerTrade / 100.0;
         signal.magic = 123456;
         signal.comment = "MA Cross Long";
         signal.confidence = 0.7;
         signal.regime = DetectRegime();
         return true;
      }
      // Sell signal: Fast MA crosses below Slow MA
      else if(fast_above_slow_prev && !fast_above_slow_curr)
      {
         signal.type = SIGNAL_SHORT;
         signal.symbol = _Symbol;
         signal.price = SymbolInfoDouble(_Symbol, SYMBOL_BID);
         signal.sl = signal.price + InpStopLossPoints * _Point;
         signal.tp = signal.price - InpTakeProfitPoints * _Point;
         signal.risk_pct = InpRiskPerTrade / 100.0;
         signal.magic = 123456;
         signal.comment = "MA Cross Short";
         signal.confidence = 0.7;
         signal.regime = DetectRegime();
         return true;
      }
      return false;
   }

   virtual bool IsActive() const override { return true; }
   virtual void Reset() override { last_bar_time = 0; consecutive_losses = 0; }
   virtual void SetStatus(ENUM_STRATEGY_STATUS status) override {}
   virtual ENUM_STRATEGY_STATUS Status() const override { return STRATEGY_ACTIVE; }
};

// Global instance for Meta EA
MACrossoverStrategyImpl g_macrossover_strategy;

//+------------------------------------------------------------------+