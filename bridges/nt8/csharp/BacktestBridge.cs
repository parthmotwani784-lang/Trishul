using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Threading.Tasks;
using NinjaTrader.Cbi;
using NinjaTrader.NinjaScript;
using NinjaTrader.NinjaScript.Strategies;

namespace NinjaTrader.NinjaScript.AddOns
{
    public class BacktestBridge : AddOnBase
    {
        private FileSystemWatcher _watcher;
        private string _strategiesSourceDir;
        private string _strategiesTargetDir;
        private string _compileSignalPath;

        protected override void OnStateChange()
        {
            if (State == State.SetDefaults)
            {
                Name = "BacktestBridge";
                Description = "Autonomous NT8 backtesting bridge: watches strategy folder, deploys to Custom/Strategies, signals compile completion";
            }
            else if (State == State.Configure)
            {
                string documents = Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments);
                _strategiesSourceDir = Path.Combine(documents, @"NinjaTrader 8\bin\Custom\AddOns\TrishulBridge\Strategies");
                _strategiesTargetDir = Path.Combine(documents, @"NinjaTrader 8\bin\Custom\Strategies");
                _compileSignalPath = Path.Combine(_strategiesSourceDir, "compile_status.signal");

                EnsureDirectories();
                StartWatcher();
                DeployExistingStrategies();
            }
            else if (State == State.Terminated)
            {
                StopWatcher();
            }
        }

        private void EnsureDirectories()
        {
            if (!Directory.Exists(_strategiesSourceDir))
                Directory.CreateDirectory(_strategiesSourceDir);
            if (!Directory.Exists(_strategiesTargetDir))
                Directory.CreateDirectory(_strategiesTargetDir);
        }

        private void StartWatcher()
        {
            _watcher = new FileSystemWatcher(_strategiesSourceDir, "*.cs")
            {
                NotifyFilter = NotifyFilters.FileName | NotifyFilters.LastWrite,
                EnableRaisingEvents = true
            };
            _watcher.Created += OnStrategyFileCreated;
            _watcher.Changed += OnStrategyFileChanged;
        }

        private void DeployExistingStrategies()
        {
            try
            {
                if (Directory.Exists(_strategiesSourceDir))
                {
                    var files = Directory.GetFiles(_strategiesSourceDir, "*.cs");
                    foreach (var file in files)
                    {
                        DeployStrategy(file);
                    }
                }
            }
            catch (Exception ex)
            {
                Log($"Deploy existing error: {ex.Message}", LogLevel.Error);
            }
        }

        private void StopWatcher()
        {
            if (_watcher != null)
            {
                _watcher.EnableRaisingEvents = false;
                _watcher.Created -= OnStrategyFileCreated;
                _watcher.Changed -= OnStrategyFileChanged;
                _watcher.Dispose();
                _watcher = null;
            }
        }

        private void OnStrategyFileCreated(object sender, FileSystemEventArgs e)
        {
            DeployStrategy(e.FullPath);
        }

        private void OnStrategyFileChanged(object sender, FileSystemEventArgs e)
        {
            DeployStrategy(e.FullPath);
        }

        private void DeployStrategy(string sourcePath)
        {
            try
            {
                string fileName = Path.GetFileName(sourcePath);
                string targetPath = Path.Combine(_strategiesTargetDir, fileName);

                string content = File.ReadAllText(sourcePath);
                if (!content.Contains(": Strategy") || !content.Contains("namespace NinjaTrader.NinjaScript.Strategies"))
                {
                    Log($"Skipping {fileName}: not a valid NinjaScript Strategy", LogLevel.Warning);
                    return;
                }

                File.Copy(sourcePath, targetPath, true);
                Log($"Deployed strategy: {fileName}", LogLevel.Information);
            }
            catch (Exception ex)
            {
                Log($"Deploy error: {ex.Message}", LogLevel.Error);
            }
        }

        private void WriteCompileSignal(string status, List<CompileError> errors)
        {
            try
            {
                var sb = new StringBuilder();
                sb.AppendLine($"status={status}");
                sb.AppendLine($"timestamp={DateTime.UtcNow:O}");
                if (errors != null && errors.Count > 0)
                {
                    sb.AppendLine($"errors={errors.Count}");
                    foreach (var err in errors)
                    {
                        sb.AppendLine($"error={err.File}:{err.Line}:{err.Column}:[{err.Code}] {err.Error}");
                    }
                }
                File.WriteAllText(_compileSignalPath, sb.ToString());
            }
            catch (Exception ex)
            {
                Log($"Write compile signal error: {ex.Message}", LogLevel.Error);
            }
        }

        public static void WriteResults(Strategy strategy)
        {
            if (strategy == null) return;

            try
            {
                string resultsDir = Path.Combine(
                    Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments),
                    @"NinjaTrader 8\bin\Custom\AddOns\TrishulBridge\Results");
                if (!Directory.Exists(resultsDir))
                    Directory.CreateDirectory(resultsDir);

                string fileName = $"{strategy.Name}_{DateTime.Now:yyyyMMdd_HHmmss}.json";
                string filePath = Path.Combine(resultsDir, fileName);

                var json = new StringBuilder();
                json.AppendLine("{");
                json.AppendLine($"  \"Strategy\": \"{EscapeJson(strategy.Name)}\",");
                json.AppendLine($"  \"Timestamp\": \"{DateTime.Now:O}\",");
                json.AppendLine($"  \"Status\": \"Completed\",");

                // Use reflection to extract ALL available metrics
                var metrics = ExtractMetricsViaReflection(strategy);

                json.AppendLine("  \"Performance\": {");
                foreach (var kvp in metrics)
                {
                    json.AppendLine($"    \"{kvp.Key}\": {kvp.Value},");
                }
                // Remove trailing comma from last property
                var perfJson = json.ToString();
                if (perfJson.EndsWith(",\n"))
                    perfJson = perfJson.Substring(0, perfJson.Length - 2) + "\n";
                json.Clear();
                json.Append(perfJson);
                json.AppendLine("  },");

                // Trade list via reflection
                json.AppendLine("  \"Trades\": [");
                bool firstTrade = true;
                try
                {
                    var trades = GetTradesCollection(strategy);
                    if (trades != null)
                    {
                        foreach (var trade in trades)
                        {
                            if (!firstTrade) json.AppendLine(",");
                            firstTrade = false;
                            json.Append("    {");
                            json.Append($"\"EntryTime\": \"{GetProp(trade, \"EntryTime\"):O}\",");
                            json.Append($"\"ExitTime\": \"{GetProp(trade, \"ExitTime\"):O}\",");
                            json.Append($"\"Direction\": \"{GetProp(trade, \"MarketPosition\")}\",");
                            json.Append($"\"EntryPrice\": {Convert.ToDouble(GetProp(trade, \"EntryPrice\")):F5},");
                            json.Append($"\"ExitPrice\": {Convert.ToDouble(GetProp(trade, \"ExitPrice\")):F5},");
                            json.Append($"\"Quantity\": {Convert.ToInt32(GetProp(trade, \"Quantity\"))},");
                            json.Append($"\"Profit\": {Convert.ToDouble(GetProp(trade, \"ProfitLoss\")):F2},");
                            json.Append($"\"MAE\": {Convert.ToDouble(GetProp(trade, \"MAE\")):F2},");
                            json.Append($"\"MFE\": {Convert.ToDouble(GetProp(trade, \"MFE\")):F2}");
                            json.Append("}");
                        }
                    }
                }
                catch { }
                json.AppendLine();
                json.AppendLine("  ],");

                // Equity curve
                json.AppendLine("  \"EquityCurve\": [");
                firstTrade = true;
                double equity = 0;
                try
                {
                    var trades = GetTradesCollection(strategy);
                    if (trades != null)
                    {
                        var tradeList = new List<object>();
                        foreach (var t in trades) tradeList.Add(t);
                        var sorted = tradeList.OrderBy(t => (DateTime)GetProp(t, "ExitTime"));
                        foreach (var trade in sorted)
                        {
                            if (!firstTrade) json.AppendLine(",");
                            firstTrade = false;
                            equity += Convert.ToDouble(GetProp(trade, "ProfitLoss"));
                            json.Append("    {");
                            json.Append($"\"Time\": \"{GetProp(trade, \"ExitTime\"):O}\",");
                            json.Append($"\"Equity\": {equity:F2}");
                            json.Append("}");
                        }
                    }
                }
                catch { }
                json.AppendLine();
                json.AppendLine("  ],");

                // Daily PnL
                json.AppendLine("  \"DailyPnL\": [");
                firstTrade = true;
                try
                {
                    var trades = GetTradesCollection(strategy);
                    if (trades != null)
                    {
                        var tradeList = new List<object>();
                        foreach (var t in trades) tradeList.Add(t);

                        var dailyGroups = tradeList
                            .GroupBy(t => ((DateTime)GetProp(t, "ExitTime")).Date)
                            .OrderBy(g => g.Key);

                        foreach (var day in dailyGroups)
                        {
                            if (!firstTrade) json.AppendLine(",");
                            firstTrade = false;
                            double dayPnL = day.Sum(t => Convert.ToDouble(GetProp(t, "ProfitLoss")));
                            json.Append("    {");
                            json.Append($"\"Date\": \"{day.Key:yyyy-MM-dd}\",");
                            json.Append($"\"PnL\": {dayPnL:F2},");
                            json.Append($"\"Trades\": {day.Count()}");
                            json.Append("}");
                        }
                    }
                }
                catch { }
                json.AppendLine();
                json.AppendLine("  ]");
                json.AppendLine("}");

                File.WriteAllText(filePath, json.ToString());
            }
            catch (Exception ex)
            {
                // Silently fail - don't crash NT8
            }
        }

        private static Dictionary<string, object> ExtractMetricsViaReflection(Strategy strategy)
        {
            var metrics = new Dictionary<string, object>();
            try
            {
                var sysPerf = strategy.SystemPerformance;
                var allTrades = sysPerf.AllTrades;

                // Walk the object graph and extract all numeric properties
                ExtractNumericProperties(allTrades, "AllTrades", metrics, 0);
            }
            catch { }
            return metrics;
        }

        private static void ExtractNumericProperties(object obj, string prefix, Dictionary<string, object> metrics, int depth)
        {
            if (obj == null || depth > 3) return;

            var type = obj.GetType();
            // Skip system types
            if (type.Namespace != null && type.Namespace.StartsWith("System")) return;
            if (type.IsPrimitive || type == typeof(string) || type == typeof(DateTime)) return;

            foreach (var prop in type.GetProperties(BindingFlags.Public | BindingFlags.Instance))
            {
                if (prop.GetIndexParameters().Length > 0) continue; // Skip indexers

                try
                {
                    var value = prop.GetValue(obj);
                    if (value == null) continue;

                    var fullName = string.IsNullOrEmpty(prefix) ? prop.Name : $"{prefix}.{prop.Name}";

                    // If numeric, add to metrics
                    if (IsNumeric(value))
                    {
                        metrics[fullName] = value;
                    }
                    // Recurse into complex objects
                    else if (!value.GetType().Namespace?.StartsWith("System") == true && depth < 2)
                    {
                        ExtractNumericProperties(value, fullName, metrics, depth + 1);
                    }
                }
                catch { }
            }
        }

        private static bool IsNumeric(object value)
        {
            if (value == null) return false;
            var type = value.GetType();
            return type.IsPrimitive && type != typeof(bool) && type != typeof(char)
                || type == typeof(decimal)
                ;
        }

        private static System.Collections.IEnumerable GetTradesCollection(Strategy strategy)
        {
            try
            {
                var sysPerf = strategy.SystemPerformance;
                var allTrades = sysPerf.AllTrades;
                var type = allTrades.GetType();

                // Try TradesPerformance.Trades
                var tradesPerfProp = type.GetProperty("TradesPerformance");
                if (tradesPerfProp != null)
                {
                    var tradesPerf = tradesPerfProp.GetValue(allTrades);
                    if (tradesPerf != null)
                    {
                        var tradesProp = tradesPerf.GetType().GetProperty("Trades");
                        if (tradesProp != null)
                        {
                            return tradesProp.GetValue(tradesPerf) as System.Collections.IEnumerable;
                        }
                    }
                }

                // Try AllTrades.Trades directly
                var tradesProp2 = type.GetProperty("Trades");
                if (tradesProp2 != null)
                {
                    return tradesProp2.GetValue(allTrades) as System.Collections.IEnumerable;
                }
            }
            catch { }
            return null;
        }

        private static object GetProp(object obj, string propName)
        {
            if (obj == null) return null;
            var prop = obj.GetType().GetProperty(propName);
            return prop?.GetValue(obj);
        }

        private static string EscapeJson(string s)
        {
            return s.Replace("\\", "\\\\").Replace("\"", "\\\"").Replace("\n", "\\n").Replace("\r", "\\r").Replace("\t", "\\t");
        }

        public class CompileError
        {
            public string File { get; set; }
            public int Line { get; set; }
            public int Column { get; set; }
            public string Code { get; set; }
            public string Error { get; set; }
        }
    }
}