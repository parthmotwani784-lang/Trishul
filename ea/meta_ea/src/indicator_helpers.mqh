//+------------------------------------------------------------------+
//| MQL4-style Indicator Helper Functions (for strategy compatibility) |
//+------------------------------------------------------------------+
// These functions provide MQL4-compatible indicator calls using MQL5 standard library

// Global indicator handles cache (simple approach for strategies)
static int g_adx_handle = INVALID_HANDLE;
static int g_atr_handle = INVALID_HANDLE;
static int g_plusdi_handle = INVALID_HANDLE;
static int g_minusdi_handle = INVALID_HANDLE;

// iADX - returns main ADX line value (MQL4 style)
double iADXValue(const string symbol, ENUM_TIMEFRAMES timeframe, int period, int shift=0)
{
   if(g_adx_handle == INVALID_HANDLE)
      g_adx_handle = iADX(symbol, timeframe, period);

   double buffer[];
   if(CopyBuffer(g_adx_handle, 0, shift, 1, buffer) > 0)
      return buffer[0];
   return 0.0;
}

// iPlusDI - returns +DI value (MQL4 style)
double iPlusDIValue(const string symbol, ENUM_TIMEFRAMES timeframe, int period, int shift=0)
{
   if(g_plusdi_handle == INVALID_HANDLE)
      g_plusdi_handle = iADX(symbol, timeframe, period);

   double buffer[];
   if(CopyBuffer(g_plusdi_handle, 1, shift, 1, buffer) > 0)  // Buffer 1 = +DI
      return buffer[0];
   return 0.0;
}

// iMinusDI - returns -DI value (MQL4 style)
double iMinusDIValue(const string symbol, ENUM_TIMEFRAMES timeframe, int period, int shift=0)
{
   if(g_minusdi_handle == INVALID_HANDLE)
      g_minusdi_handle = iADX(symbol, timeframe, period);

   double buffer[];
   if(CopyBuffer(g_minusdi_handle, 2, shift, 1, buffer) > 0)  // Buffer 2 = -DI
      return buffer[0];
   return 0.0;
}

// iATR - returns ATR value (MQL4 style)
double iATRValue(const string symbol, ENUM_TIMEFRAMES timeframe, int period, int shift=0)
{
   static int atr_handle = INVALID_HANDLE;
   if(atr_handle == INVALID_HANDLE)
      atr_handle = iATR(symbol, timeframe, period);

   double buffer[];
   if(CopyBuffer(atr_handle, 0, shift, 1, buffer) > 0)
      return buffer[0];
   return 0.0;
}

// iHighest - returns highest high over period (MQL4 style)
double iHighestValue(const string symbol, ENUM_TIMEFRAMES timeframe, int type, int count, int start=0)
{
   double high[];
   int copied = CopyHigh(symbol, timeframe, start, count, high);
   if(copied > 0)
   {
      int idx = ArrayMaximum(high);
      return high[idx];
   }
   return 0.0;
}

// iLowest - returns lowest low over period (MQL4 style)
double iLowestValue(const string symbol, ENUM_TIMEFRAMES timeframe, int type, int count, int start=0)
{
   double low[];
   int copied = CopyLow(symbol, timeframe, start, count, low);
   if(copied > 0)
   {
      int idx = ArrayMinimum(low);
      return low[idx];
   }
   return 0.0;
}

// NOTE: PositionsTotal() is built-in in MQL5, do not redefine
// Use ::PositionsTotal() directly in strategies if needed

// iMA - Moving Average (MQL4 style) - accepts both enum and int for MQL4 compatibility
int iMAHandle(const string symbol, ENUM_TIMEFRAMES timeframe, int period, int shift, ENUM_MA_METHOD method, ENUM_APPLIED_PRICE price)
{
   static int ma_handle = INVALID_HANDLE;
   if(ma_handle == INVALID_HANDLE)
      ma_handle = iMA(symbol, timeframe, period, shift, method, price);
   return ma_handle;
}

// Overload for integer method/price (MQL4 compatibility)
int iMAHandle(const string symbol, ENUM_TIMEFRAMES timeframe, int period, int shift, int method, int price)
{
   return iMAHandle(symbol, timeframe, period, shift, (ENUM_MA_METHOD)method, (ENUM_APPLIED_PRICE)price);
}

// Overload for int method, enum price (for strategies using int for mode)
int iMAHandle(const string symbol, ENUM_TIMEFRAMES timeframe, int period, int shift, int method, ENUM_APPLIED_PRICE price)
{
   return iMAHandle(symbol, timeframe, period, shift, (ENUM_MA_METHOD)method, price);
}

double iMAValue(const string symbol, ENUM_TIMEFRAMES timeframe, int period, int shift, ENUM_MA_METHOD method, ENUM_APPLIED_PRICE price, int index=0)
{
   int handle = iMAHandle(symbol, timeframe, period, shift, method, price);
   double buffer[];
   if(CopyBuffer(handle, 0, index, 1, buffer) > 0)
      return buffer[0];
   return 0.0;
}

// Overload for integer method/price (MQL4 compatibility)
double iMAValue(const string symbol, ENUM_TIMEFRAMES timeframe, int period, int shift, int method, int price, int index=0)
{
   return iMAValue(symbol, timeframe, period, shift, (ENUM_MA_METHOD)method, (ENUM_APPLIED_PRICE)price, index);
}

// Overload for int method, enum price (for strategies using int for mode)
double iMAValue(const string symbol, ENUM_TIMEFRAMES timeframe, int period, int shift, int method, ENUM_APPLIED_PRICE price, int index=0)
{
   return iMAValue(symbol, timeframe, period, shift, (ENUM_MA_METHOD)method, price, index);
}

// iStdDev - Standard Deviation (MQL4 style) - accepts both enum and int for MQL4 compatibility
int iStdDevHandle(const string symbol, ENUM_TIMEFRAMES timeframe, int period, int shift, ENUM_MA_METHOD method, ENUM_APPLIED_PRICE price)
{
   static int stddev_handle = INVALID_HANDLE;
   if(stddev_handle == INVALID_HANDLE)
      stddev_handle = iStdDev(symbol, timeframe, period, shift, method, price);
   return stddev_handle;
}

// Overload for integer method/price (MQL4 compatibility)
int iStdDevHandle(const string symbol, ENUM_TIMEFRAMES timeframe, int period, int shift, int method, int price)
{
   return iStdDevHandle(symbol, timeframe, period, shift, (ENUM_MA_METHOD)method, (ENUM_APPLIED_PRICE)price);
}

// Overload for int method, enum price (for strategies using int for mode)
int iStdDevHandle(const string symbol, ENUM_TIMEFRAMES timeframe, int period, int shift, int method, ENUM_APPLIED_PRICE price)
{
   return iStdDevHandle(symbol, timeframe, period, shift, (ENUM_MA_METHOD)method, price);
}

double iStdDevValue(const string symbol, ENUM_TIMEFRAMES timeframe, int period, int shift, ENUM_MA_METHOD method, ENUM_APPLIED_PRICE price, int index=0)
{
   int handle = iStdDevHandle(symbol, timeframe, period, shift, method, price);
   double buffer[];
   if(CopyBuffer(handle, 0, index, 1, buffer) > 0)
      return buffer[0];
   return 0.0;
}

// Overload for integer method/price (MQL4 compatibility)
double iStdDevValue(const string symbol, ENUM_TIMEFRAMES timeframe, int period, int shift, int method, int price, int index=0)
{
   return iStdDevValue(symbol, timeframe, period, shift, (ENUM_MA_METHOD)method, (ENUM_APPLIED_PRICE)price, index);
}

// Overload for int method, enum price (for strategies using int for mode)
double iStdDevValue(const string symbol, ENUM_TIMEFRAMES timeframe, int period, int shift, int method, ENUM_APPLIED_PRICE price, int index=0)
{
   return iStdDevValue(symbol, timeframe, period, shift, (ENUM_MA_METHOD)method, price, index);
}

// iClose - Close price (MQL4 style)
double iCloseValue(const string symbol, ENUM_TIMEFRAMES timeframe, int shift)
{
   double close[];
   if(CopyClose(symbol, timeframe, shift, 1, close) > 0)
      return close[0];
   return 0.0;
}

// iHigh - High price (MQL4 style)
double iHighValue(const string symbol, ENUM_TIMEFRAMES timeframe, int shift)
{
   double high[];
   if(CopyHigh(symbol, timeframe, shift, 1, high) > 0)
      return high[0];
   return 0.0;
}

// iLow - Low price (MQL4 style)
double iLowValue(const string symbol, ENUM_TIMEFRAMES timeframe, int shift)
{
   double low[];
   if(CopyLow(symbol, timeframe, shift, 1, low) > 0)
      return low[0];
   return 0.0;
}

// iRSI - RSI (MQL4 style)
int iRSIHandle(const string symbol, ENUM_TIMEFRAMES timeframe, int period, ENUM_APPLIED_PRICE price)
{
   static int rsi_handle = INVALID_HANDLE;
   if(rsi_handle == INVALID_HANDLE)
      rsi_handle = iRSI(symbol, timeframe, period, price);
   return rsi_handle;
}

double iRSIValue(const string symbol, ENUM_TIMEFRAMES timeframe, int period, ENUM_APPLIED_PRICE price, int index=0)
{
   int handle = iRSIHandle(symbol, timeframe, period, price);
   double buffer[];
   if(CopyBuffer(handle, 0, index, 1, buffer) > 0)
      return buffer[0];
   return 0.0;
}

// Type() default implementation for strategies that don't override
string DefaultStrategyType()
{
   return "Custom";
}