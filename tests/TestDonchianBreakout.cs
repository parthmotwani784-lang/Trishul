// TestDonchianBreakout.cs — Auto-generated NinjaScript strategy
// Generated: 2026-11-15T03:48:24.391264
// Hypothesis: TestDonchianBreakout
//
// Place in: Documents/NinjaTrader 8/bin/Custom/Strategies/
// Compile in NinjaScript Editor (F5)

#region Using declarations
using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.ComponentModel.DataAnnotations;
using NinjaTrader.Data;
using NinjaTrader.Gui.Chart;
using NinjaTrader.NinjaScript;
using NinjaTrader.NinjaScript.DrawingTools;
using NinjaTrader.NinjaScript.Indicators;
using NinjaTrader.NinjaScript.Strategies;
#endregion

namespace NinjaTrader.NinjaScript.Strategies
{
    public class TestDonchianBreakout : Strategy
    {
        // === Indicators ===

        private ATR atr;

        private MAX donchianHigh;

        private MIN donchianLow;

        private ADX adx;


        // === Parameters ===

        [NinjaScriptProperty]
        [Range(1, 500)]
        [Display(Name = "Entryperiod", GroupName = "Parameters", Order = 1)]
        public int EntryPeriod { get; set; } = 20;

        [NinjaScriptProperty]
        [Range(1, 500)]
        [Display(Name = "Exitperiod", GroupName = "Parameters", Order = 2)]
        public int ExitPeriod { get; set; } = 10;

        [NinjaScriptProperty]
        [Range(1, 500)]
        [Display(Name = "Atrperiod", GroupName = "Parameters", Order = 3)]
        public int AtrPeriod { get; set; } = 14;

        [NinjaScriptProperty]
        [Range(0.1, 100.0)]
        [Display(Name = "Atrmultiplier", GroupName = "Parameters", Order = 4)]
        public double AtrMultiplier { get; set; } = 1.5;


        protected override void OnStateChange()
        {
            if (State == State.SetDefaults)
            {
                Description = "Auto-generated: Price breaks 20-period Donchian channel high/low | 2R target or trailing stop at 10-period Donchian | 1.5x ATR(14) trailing stop";
                Name = "TestDonchianBreakout";
                Calculate = Calculate.OnBarClose;
                EntriesPerDirection = 1;
                EntryHandling = EntryHandling.AllEntries;
                IsExitOnSessionCloseStrategy = false;
                ExitOnSessionCloseSeconds = 30;
                IsFillLimitOnTouch = false;
                MaximumBarsLookBack = MaximumBarsLookBack.TwoHundredFiftySix;
                OrderFillResolution = OrderFillResolution.Standard;
                Slippage = 1;
                StartBehavior = StartBehavior.WaitUntilFlat;
                TimeInForce = TimeInForce.Gtc;
                TraceOrders = false;
                RealtimeErrorHandling = RealtimeErrorHandling.StopCancelClose;
                StopTargetHandling = StopTargetHandling.PerEntryExecution;
                BarsRequiredToTrade = 50;
            }
            else if (State == State.Configure)
            {
                // Add additional data series if needed

            }
            else if (State == State.DataLoaded)
            {
                // Initialize indicators

                atr = ATR(AtrPeriod);

                donchianHigh = MAX(High, EntryPeriod);

                donchianLow = MIN(Low, EntryPeriod);

                adx = ADX(AdxPeriod);

            }
        }

        protected override void OnBarUpdate()
        {
            if (CurrentBar < BarsRequiredToTrade) return;

            // Session filter
            if (ToTime(Time[0]) < 93000 || ToTime(Time[0]) > 160000) return;

            // Regime filter

            if (!(adx[0] > 25)) return;


            // === ENTRY LOGIC ===
            // Price breaks 20-period Donchian channel high/low

            // Long entry
            if (Close[0] > donchianHigh[1])
            {
                EnterLong(1, @"Long Entry");
                // Set initial stop
                SetStopLoss(@"Long Entry", CalculationMode.Price, Close[0] - atr[0] * AtrMultiplier, false);
                // Set target
                SetProfitTarget(@"Long Entry", CalculationMode.Price, Close[0] + atr[0] * AtrMultiplier * 2, false);
            }

            // Short entry
            if (Close[0] < donchianLow[1])
            {
                EnterShort(1, @"Short Entry");
                SetStopLoss(@"Short Entry", CalculationMode.Price, Close[0] + atr[0] * AtrMultiplier, false);
                SetProfitTarget(@"Short Entry", CalculationMode.Price, Close[0] - atr[0] * AtrMultiplier * 2, false);
            }
        }

        protected override void OnExecutionUpdate(Execution execution, string executionId, double price, int quantity, MarketPosition marketPosition, string orderId, DateTime time)
        {
            // Trail stop logic

            if (marketPosition == MarketPosition.Long && execution.Order.OrderType == OrderType.Market)
            {
                double trailPrice = Close[0] - atr[0] * AtrMultiplier;
                ExitLongStopMarket(0, true, execution.Quantity, trailPrice, @"Trail Stop", @"Long Entry");
            }
            else if (marketPosition == MarketPosition.Short && execution.Order.OrderType == OrderType.Market)
            {
                double trailPrice = Close[0] + atr[0] * AtrMultiplier;
                ExitShortStopMarket(0, true, execution.Quantity, trailPrice, @"Trail Stop", @"Short Entry");
            }

        }
    }
}