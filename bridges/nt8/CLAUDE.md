# NT8 Bridge — Trishul NinjaTrader 8 Integration

## Overview
Automated bridge for compiling strategies and running backtests in NinjaTrader 8 via file-based signaling.

## Architecture
```
Python Pipeline (pipeline.py)          NT8 Addon (BacktestBridge.cs)
┌─────────────────────────┐             ┌─────────────────────────┐
│ 1. Write strategy .cs   │────signal──▶│ FileSystemWatcher picks │
│ 2. Write compile_signal │   .txt      │ up signal file          │
│ 3. Wait for .result     │◀──result───│ Compiles, backtests,    │
│ 4. Parse JSON results   │   .json     │ writes result JSON      │
└─────────────────────────┘             └─────────────────────────┘
```

## Files
- `csharp/BacktestBridge.cs` — NT8 Addon (install to `Documents/NinjaTrader 8/bin/Custom/AddOns/TrishulBridge/`)
- `python/pipeline.py` — Main entry point: `deploy → compile → run → parse`
- `config.json` — Default backtest params, instrument specs, session templates

## Quick Start

### 1. Install NT8 Addon
```bash
# The pipeline auto-installs on first run, or manually:
cp bridges/nt8/csharp/BacktestBridge.cs \
   "~/Documents/NinjaTrader 8/bin/Custom/AddOns/TrishulBridge/"
# Then in NT8: Tools → NinjaScript Editor → F5 (compile addon)
```

### 2. Run Backtest via CLI
```bash
cd bridges/nt8/python
python pipeline.py \
  --strategy MyStrategy \
  --source /path/to/MyStrategy.cs \
  --symbol NQ \
  --timeframe Minute15 \
  --start 2020-01-01 \
  --end 2024-12-31 \
  --params '{"Period": 20, "Multiplier": 2.0}'
```

### 3. Run Backtest via Python API
```python
from pipeline import NT8Bridge, BacktestRequest

bridge = NT8Bridge()
request = BacktestRequest(
    strategy_name="MyStrategy",
    source_code=open("MyStrategy.cs").read(),
    symbol="NQ",
    timeframe="Minute15",
    start_date="2020-01-01",
    end_date="2024-12-31",
    parameters={"Period": 20, "Multiplier": 2.0}
)
result = await bridge.run_backtest(request)

if result.success:
    print(f"Net Profit: ${result.metrics.get('net_profit', 0):,.2f}")
    print(f"Max DD: ${result.metrics.get('max_drawdown', 0):,.2f}")
    print(f"Profit Factor: {result.metrics.get('profit_factor', 0):.2f}")
    print(f"Trades: {result.metrics.get('total_trades', 0)}")
```

## Signal File Protocol

### Input: `compile_signal.txt`
```json
{
  "strategy_name": "MyStrategy",
  "source_code": "// NinjaScript strategy code...",
  "symbol": "NQ",
  "timeframe": "Minute15",
  "start_date": "2020-01-01",
  "end_date": "2024-12-31",
  "parameters": {"Period": 20, "Multiplier": 2.0},
  "commission": 2.50,
  "slippage": 1,
  "session_template": "CME US Index Futures RTH"
}
```

### Output: `compile_signal.txt.result`
```json
{
  "success": true,
  "strategy_name": "MyStrategy",
  "compile_success": true,
  "backtest_success": true,
  "metrics": {
    "net_profit": 45230.50,
    "max_drawdown": 3200.00,
    "profit_factor": 1.85,
    "sharpe_ratio": 1.42,
    "total_trades": 342,
    "win_rate": 58.2
  },
  "equity_curve": [100000, 102000, 101500, ...],
  "trades": [
    {"entry_time": "2020-01-02T09:30:00", "exit_time": "2020-01-02T11:00:00", 
     "direction": "Long", "entry_price": 8500.25, "exit_price": 8520.75,
     "quantity": 2, "profit": 41.00, "commission": 5.00, "exit_reason": "Target"}
  ],
  "result_file_path": "~/Documents/NinjaTrader 8/db/backtest/MyStrategy_NQ_20200101_20241231.json",
  "timestamp": "2024-01-15T14:30:00Z"
}
```

## Strategy Template (NinjaScript)
```csharp
// Place in Documents/NinjaTrader 8/bin/Custom/Strategies/MyStrategy.cs
#region Using declarations
using System;
using System.Collections.Generic;
using NinjaTrader.Data;
using NinjaTrader.Gui.Chart;
using NinjaTrader.NinjaScript;
using NinjaTrader.NinjaScript.Strategies;
#endregion

namespace NinjaTrader.NinjaScript.Strategies
{
    public class MyStrategy : Strategy
    {
        private EMA emaFast;
        private EMA emaSlow;
        private ATR atr;

        [NinjaScriptProperty]
        [Range(1, int.MaxValue)]
        public int FastPeriod { get; set; } = 10;

        [NinjaScriptProperty]
        [Range(1, int.MaxValue)]
        public int SlowPeriod { get; set; } = 20;

        [NinjaScriptProperty]
        [Range(1, int.MaxValue)]
        public int AtrPeriod { get; set; } = 14;

        [NinjaScriptProperty]
        [Range(0.1, double.MaxValue)]
        public double AtrMultiplier { get; set; } = 2.0;

        protected override void OnStateChange()
        {
            if (State == State.SetDefaults)
            {
                Description = "EMA Crossover with ATR Trailing Stop";
                Name = "MyStrategy";
                Calculate = Calculate.OnBarClose;
                EntriesPerDirection = 1;
                EntryHandling = EntryHandling.AllEntries;
                IsExitOnSessionCloseStrategy = true;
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
                BarsRequiredToTrade = 20;
            }
            else if (State == State.Configure)
            {
                // Add data series if needed
            }
            else if (State == State.DataLoaded)
            {
                emaFast = EMA(Close, FastPeriod);
                emaSlow = EMA(Close, SlowPeriod);
                atr = ATR(AtrPeriod);
            }
        }

        protected override void OnBarUpdate()
        {
            if (CurrentBar < BarsRequiredToTrade) return;

            // Long entry: fast EMA crosses above slow EMA
            if (CrossAbove(emaFast, emaSlow, 1))
            {
                EnterLong(1, @"Long Entry");
                // Set initial stop
                SetStopLoss(@"Long Entry", CalculationMode.Price, Close[0] - atr[0] * AtrMultiplier, false);
            }

            // Short entry: fast EMA crosses below slow EMA
            if (CrossBelow(emaFast, emaSlow, 1))
            {
                EnterShort(1, @"Short Entry");
                SetStopLoss(@"Short Entry", CalculationMode.Price, Close[0] + atr[0] * AtrMultiplier, false);
            }

            // Trail stop logic in OnExecutionUpdate or managed orders
        }

        protected override void OnExecutionUpdate(Execution execution, string executionId, double price, int quantity, MarketPosition marketPosition, string orderId, DateTime time)
        {
            // Trail stop for long positions
            if (marketPosition == MarketPosition.Long && execution.Order.OrderType == OrderType.Market)
            {
                double trailPrice = Close[0] - atr[0] * AtrMultiplier;
                ExitLongStopMarket(0, true, execution.Quantity, trailPrice, @"Trail Stop", @"Long Entry");
            }
            // Trail stop for short positions
            else if (marketPosition == MarketPosition.Short && execution.Order.OrderType == OrderType.Market)
            {
                double trailPrice = Close[0] + atr[0] * AtrMultiplier;
                ExitShortStopMarket(0, true, execution.Quantity, trailPrice, @"Trail Stop", @"Short Entry");
            }
        }
    }
}
```

## Config Reference (`config.json`)

### Instrument Specs
All CME futures with tick size, tick value, margin, session template, commission.

### Timeframes
| Key | NT8 BarsPeriodType | Value |
|-----|-------------------|-------|
| Tick | Tick | 1 |
| Second | Second | 30 |
| Minute | Minute | 1 |
| Minute5 | Minute | 5 |
| Minute15 | Minute | 15 |
| Minute30 | Minute | 30 |
| Hour | Minute | 60 |
| Hour4 | Minute | 240 |
| Day | Day | 1 |
| Week | Week | 1 |
| Month | Month | 1 |

### Session Templates
- `CME US Index Futures RTH` — Regular trading hours (8:30-15:00 CT)
- `CME US Index Futures ETH` — Extended hours (17:00-16:00 CT)
- `CME Metals/Energy/Interest Rate/FX Futures RTH/ETH`
- `Default 24/7` — Continuous

## Troubleshooting

### Compile Fails
1. Check `compile_signal.txt.result` for errors
2. Check NT8 Output window (Tools → Output Window)
3. Verify strategy compiles manually in NinjaScript Editor (F5)

### Backtest Hangs
- Increase `backtest_timeout` in config
- Check NT8 Strategy Analyzer for stuck backtest
- Ensure data exists for symbol/date range

### No Results
- Check `Documents/NinjaTrader 8/db/backtest/` for JSON output
- Verify addon is loaded (Tools → NinjaScript Editor → AddOns tab)
- Restart NT8 after addon changes

### Signal File Not Processed
- Ensure NT8 is running with addon loaded
- Check file permissions on `Documents/NinjaTrader 8/`
- Verify FileSystemWatcher not blocked by antivirus

## Integration with Quant Dash
```python
from dash.quant_dash.core.trade_schema import TradeList

# Convert NT8 trades to TradeList
trades = TradeList.from_nt8_backtest(result.trades)
# Now use correlation, monte_carlo, prop_simulator, etc.
```

## Requirements
- NinjaTrader 8 (latest)
- .NET 8 SDK (for addon compilation)
- Python 3.10+
- CME market data (Kinetick, Rithmic, or NT8 built-in)