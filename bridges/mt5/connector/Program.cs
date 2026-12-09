using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Text.Json;
using System.Text.Json.Serialization;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using Microsoft.Extensions.Logging;

namespace MT5Connector
{
    class Program
    {
        static async Task<int> Main(string[] args)
        {
            var logger = CreateLogger();
            var port = 5555;
            var mt5Path = @"C:\Program Files\MetaTrader 5\terminal64.exe";

            // Parse command line args
            for (int i = 0; i < args.Length; i++)
            {
                if (args[i] == "--port" && i + 1 < args.Length)
                    port = int.Parse(args[++i]);
                else if (args[i] == "--mt5" && i + 1 < args.Length)
                    mt5Path = args[++i];
            }

            logger.LogInformation("Starting MT5 Connector on port {Port}", port);

            var server = new ConnectorServer(port, mt5Path, logger);
            await server.StartAsync();

            // Keep running
            await Task.Delay(Timeout.Infinite);
            return 0;
        }

        static ILogger CreateLogger()
        {
            using var factory = LoggerFactory.Create(builder =>
            {
                builder.AddConsole()
                       .SetMinimumLevel(LogLevel.Information);
            });
            return factory.CreateLogger("MT5Connector");
        }
    }

    public class ConnectorServer
    {
        private readonly int _port;
        private readonly string _mt5Path;
        private readonly ILogger _logger;
        private TcpListener? _listener;
        private CancellationTokenSource? _cts;

        public ConnectorServer(int port, string mt5Path, ILogger logger)
        {
            _port = port;
            _mt5Path = mt5Path;
            _logger = logger;
        }

        public async Task StartAsync()
        {
            _cts = new CancellationTokenSource();
            _listener = new TcpListener(IPAddress.Loopback, _port);
            _listener.Start();

            _logger.LogInformation("Connector listening on 127.0.0.1:{Port}", _port);

            while (!_cts.Token.IsCancellationRequested)
            {
                try
                {
                    var client = await _listener.AcceptTcpClientAsync(_cts.Token);
                    _ = HandleClientAsync(client, _cts.Token);
                }
                catch (OperationCanceledException) { break; }
                catch (Exception ex)
                {
                    _logger.LogError(ex, "Error accepting client");
                }
            }
        }

        private async Task HandleClientAsync(TcpClient client, CancellationToken ct)
        {
            using (client)
            using (var stream = client.GetStream())
            {
                // Use UTF8 without BOM to avoid JSON decode issues
                var utf8NoBom = new UTF8Encoding(false);
                using (var reader = new StreamReader(stream, utf8NoBom))
                using (var writer = new StreamWriter(stream, utf8NoBom) { AutoFlush = true })
                {
                    string? line;
                    while ((line = await reader.ReadLineAsync(ct)) != null)
                    {
                        if (string.IsNullOrWhiteSpace(line)) continue;

                        try
                        {
                            var request = JsonSerializer.Deserialize<ConnectorRequest>(line);
                            if (request == null) continue;

                            var response = await ProcessRequestAsync(request);
                            var json = JsonSerializer.Serialize(response);
                            await writer.WriteLineAsync(json);
                        }
                        catch (JsonException ex)
                        {
                            _logger.LogError(ex, "Invalid JSON received");
                            await writer.WriteLineAsync(JsonSerializer.Serialize(new ConnectorResponse
                            {
                                Success = false,
                                Error = "Invalid JSON"
                            }));
                        }
                    }
                }
            }
        }

        private async Task<ConnectorResponse> ProcessRequestAsync(ConnectorRequest request)
        {
            return request.Action switch
            {
                "compile" => await CompileStrategyAsync(request),
                "backtest" => await RunBacktestAsync(request),
                "status" => new ConnectorResponse { Success = true, Status = "connected" },
                _ => new ConnectorResponse { Success = false, Error = $"Unknown action: {request.Action}" }
            };
        }

        private async Task<ConnectorResponse> CompileStrategyAsync(ConnectorRequest request)
        {
            var sourcePath = request.SourcePath;
            var expertName = request.ExpertName ?? "Strategy";
            var includePaths = request.IncludePaths ?? default(JsonElement?);

            if (string.IsNullOrEmpty(sourcePath) || !File.Exists(sourcePath))
            {
                return new ConnectorResponse { Success = false, Error = "Source file not found" };
            }

            // Build metaeditor command
            var metaEditor = Path.Combine(Path.GetDirectoryName(_mt5Path)!, "metaeditor64.exe");
            if (!File.Exists(metaEditor))
            {
                return new ConnectorResponse { Success = false, Error = "metaeditor64.exe not found" };
            }

            var includes = new List<string>();
            if (includePaths.HasValue && includePaths.Value.ValueKind == JsonValueKind.Array)
            {
                foreach (var p in includePaths.Value.EnumerateArray())
                    includes.Add(p.GetString()!);
            }

            var args = $"/compile:\"{sourcePath}\" /log:\"{Path.ChangeExtension(sourcePath, ".log")}\"";
            if (includes.Count > 0)
                args += " " + string.Join(" ", includes.Select(p => $"/inc:\"{p}\""));

            _logger.LogInformation("Compiling {Expert}: {Args}", expertName, args);

            var psi = new ProcessStartInfo
            {
                FileName = metaEditor,
                Arguments = args,
                UseShellExecute = false,
                RedirectStandardOutput = true,
                RedirectStandardError = true,
                CreateNoWindow = true
            };

            using var proc = Process.Start(psi);
            if (proc == null)
                return new ConnectorResponse { Success = false, Error = "Failed to start compiler" };

            await proc.WaitForExitAsync();

            var output = await proc.StandardOutput.ReadToEndAsync();
            var errors = await proc.StandardError.ReadToEndAsync();

            // Parse log for errors/warnings
            var logPath = Path.ChangeExtension(sourcePath, ".log");
            var compileErrors = new List<string>();
            var compileWarnings = new List<string>();

            if (File.Exists(logPath))
            {
                var logLines = await File.ReadAllLinesAsync(logPath);
                foreach (var line in logLines)
                {
                    // Match actual error lines (e.g., "file.mq5(10,5) : error 106: message")
                    // Skip the summary line "Result: 0 errors, 0 warnings"
                    if (Regex.IsMatch(line, @"\serror\s\d+:", RegexOptions.IgnoreCase))
                        compileErrors.Add(line.Trim());
                    // Match actual warning lines (e.g., "file.mq5(10,5) : warning 123: message")
                    else if (Regex.IsMatch(line, @"\swarning\s\d+:", RegexOptions.IgnoreCase))
                        compileWarnings.Add(line.Trim());
                }
            }

            // metaeditor64.exe returns exit code 1 even on success - rely on log parsing
            var success = compileErrors.Count == 0;

            // Clean up temp directory after compilation
            try
            {
                var tempDir = Path.GetDirectoryName(sourcePath);
                if (!string.IsNullOrEmpty(tempDir) && tempDir.Contains("trishul_compile_"))
                {
                    Directory.Delete(tempDir, true);
                    _logger.LogInformation("Cleaned up temp directory: {TempDir}", tempDir);
                }
            }
            catch (Exception ex)
            {
                _logger.LogWarning(ex, "Failed to clean up temp directory");
            }

            return new ConnectorResponse
            {
                Success = success,
                Errors = compileErrors,
                Warnings = compileWarnings,
                ExpertName = expertName
            };
        }

        private async Task<ConnectorResponse> RunBacktestAsync(ConnectorRequest request)
        {
            var expertName = request.ExpertName;
            var symbol = request.Symbol ?? "EURUSD";
            var timeframe = request.Timeframe ?? "M15";
            var startDate = request.StartDate ?? "2024.01.01";
            var endDate = request.EndDate ?? "2024.12.31";
            var deposit = request.Deposit ?? 100000;
            var leverage = request.Leverage ?? 100;
            var parameters = request.Parameters != null && request.Parameters.ContainsKey("parameters")
                ? request.Parameters["parameters"]
                : default(JsonElement?);
            var dataPath = request.DataPath;
            var outputDir = request.OutputDir;

            if (string.IsNullOrEmpty(expertName))
                return new ConnectorResponse { Success = false, Error = "Expert name required" };

            // MT5 terminal command for headless backtest
            // MT5 generates HTML report by default - we'll parse it
            var reportDir = outputDir ?? Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "data", "backtests");
            Directory.CreateDirectory(reportDir);

            var reportFileName = $"{expertName}_{symbol}_{startDate.Replace(".", "-")}_{endDate.Replace(".", "-")}";
            var htmlReportPath = Path.Combine(reportDir, $"{reportFileName}.html");
            var csvReportPath = Path.ChangeExtension(htmlReportPath, ".csv");

            var args = $"/skipupdates " +
                       $"/test:{expertName} " +
                       $"/symbol:{symbol} " +
                       $"/timeframe:{timeframe} " +
                       $"/from:{startDate} " +
                       $"/to:{endDate} " +
                       $"/deposit:{deposit} " +
                       $"/leverage:{leverage} " +
                       $"/report:\"{htmlReportPath}\"";

            if (parameters?.ValueKind == JsonValueKind.Object)
            {
                // Write parameters to set file
                var setFile = Path.ChangeExtension(htmlReportPath, ".set");
                var setContent = new StringBuilder();
                foreach (var prop in parameters.Value.EnumerateObject())
                {
                    setContent.AppendLine($"{prop.Name}={prop.Value}");
                }
                await File.WriteAllTextAsync(setFile, setContent.ToString());
                args += $" /inputs:\"{setFile}\"";
            }

            if (!string.IsNullOrEmpty(dataPath))
            {
                args += $" /datapath:\"{dataPath}\"";
            }

            _logger.LogInformation("Running backtest: {Args}", args);

            var psi = new ProcessStartInfo
            {
                FileName = _mt5Path,
                Arguments = args,
                UseShellExecute = false,
                RedirectStandardOutput = true,
                RedirectStandardError = true,
                CreateNoWindow = true
            };

            using var proc = Process.Start(psi);
            if (proc == null)
                return new ConnectorResponse { Success = false, Error = "Failed to start MT5" };

            // Wait for backtest to complete (with timeout)
            using var cts = new CancellationTokenSource(TimeSpan.FromMinutes(10));
            try
            {
                await proc.WaitForExitAsync(cts.Token);
            }
            catch (OperationCanceledException)
            {
                proc.Kill();
                return new ConnectorResponse { Success = false, Error = "Backtest timeout" };
            }

            var output = await proc.StandardOutput.ReadToEndAsync();
            var errors = await proc.StandardError.ReadToEndAsync();

            _logger.LogInformation("MT5 exit code: {ExitCode}", proc.ExitCode);
            if (!string.IsNullOrEmpty(output)) _logger.LogDebug("MT5 stdout: {Output}", output);
            if (!string.IsNullOrEmpty(errors)) _logger.LogDebug("MT5 stderr: {Errors}", errors);

            // NOTE: MT5 build 6320+ deprecated command-line Strategy Tester (/test parameter).
            // The /report parameter does not generate HTML reports in current builds.
            // Workaround: Run backtests manually in MT5 Strategy Tester GUI, then import results.
            // See: https://www.mql5.com/en/docs/basics/testing/start_testing

            // Parse HTML report and convert to JSON (if generated)
            var result = await ParseBacktestReportAsync(htmlReportPath, csvReportPath, expertName, symbol, timeframe,
startDate, endDate, deposit);

            if (result.Success)
            {
                // Save parsed JSON for caching
                var jsonPath = Path.ChangeExtension(htmlReportPath, ".json");
                var jsonContent = JsonSerializer.Serialize(result.Result, new JsonSerializerOptions { WriteIndented =
true });
                await File.WriteAllTextAsync(jsonPath, jsonContent);
                result.ResultPath = jsonPath;
            }

            return result;
        }

        private async Task<ConnectorResponse> ParseBacktestReportAsync(string htmlPath, string csvPath, string
expertName, string symbol, string timeframe, string startDate, string endDate, double deposit)
        {
            // Wait a moment for file to be written
            await Task.Delay(500);

            // Try HTML first (MT5 primary output)
            if (File.Exists(htmlPath))
            {
                var html = await File.ReadAllTextAsync(htmlPath);
                var parsed = ParseHtmlReport(html, expertName, symbol, timeframe, startDate, endDate, deposit);
                if (parsed.Success) return parsed;
            }

            // Fallback to CSV if available
            if (File.Exists(csvPath))
            {
                var csv = await File.ReadAllTextAsync(csvPath);
                var parsed = ParseCsvReport(csv, expertName, symbol, timeframe, startDate, endDate, deposit);
                if (parsed.Success) return parsed;
            }

            return new ConnectorResponse
            {
                Success = false,
                Error = $"Backtest report not found. MT5 build 6320+ does not support command-line Strategy Tester (/test parameter). " +
                        $"Run backtest manually in MT5 Strategy Tester GUI: " +
                        $"Expert={expertName}, Symbol={symbol}, Timeframe={timeframe}, From={startDate}, To={endDate}. " +
                        $"Then export report as HTML/CSV and place at: {htmlPath} or {csvPath}. " +
                        $"See: https://www.mql5.com/en/docs/basics/testing/start_testing"
            };
        }

        private ConnectorResponse ParseHtmlReport(string html, string expertName, string symbol, string timeframe,
string startDate, string endDate, double deposit)
        {
            try
            {
                var metrics = new Dictionary<string, double>();
                var equityCurve = new List<double>();
                var trades = new List<Dictionary<string, object>>();

                // Extract key metrics from HTML using regex
                // MT5 HTML report has specific patterns
                var patterns = new Dictionary<string, string>
                {
                    ["net_profit"] = @"Net Profit[\s\S]*?<td[^>]*>([\d\.\,\-\+]+)</td>",
                    ["gross_profit"] = @"Gross Profit[\s\S]*?<td[^>]*>([\d\.\,\-\+]+)</td>",
                    ["gross_loss"] = @"Gross Loss[\s\S]*?<td[^>]*>([\d\.\,\-\+]+)</td>",
                    ["profit_factor"] = @"Profit Factor[\s\S]*?<td[^>]*>([\d\.\,\-\+]+)</td>",
                    ["expected_payoff"] = @"Expected Payoff[\s\S]*?<td[^>]*>([\d\.\,\-\+]+)</td>",
                    ["max_drawdown"] = @"Maximal Drawdown[\s\S]*?<td[^>]*>([\d\.\,\-\+]+)</td>",
                    ["max_drawdown_pct"] = @"Maximal Drawdown\s*\([\s\S]*?([\d\.]+)\s*%\)",
                    ["recovery_factor"] = @"Recovery Factor[\s\S]*?<td[^>]*>([\d\.\,\-\+]+)</td>",
                    ["sharpe_ratio"] = @"Sharpe Ratio[\s\S]*?<td[^>]*>([\d\.\,\-\+]+)</td>",
                    ["total_trades"] = @"Total Trades[\s\S]*?<td[^>]*>([\d]+)</td>",
                    ["short_trades"] = @"Short Trades \(won [\d\s\.%]*\)[\s\S]*?<td[^>]*>([\d]+)</td>",
                    ["long_trades"] = @"Long Trades \(won [\d\s\.%]*\)[\s\S]*?<td[^>]*>([\d]+)</td>",
                    ["profit_trades"] = @"Profit Trades \([\d\.]+%\)[\s\S]*?<td[^>]*>([\d]+)</td>",
                    ["loss_trades"] = @"Loss Trades \([\d\.]+%\)[\s\S]*?<td[^>]*>([\d]+)</td>",
                    ["largest_profit"] = @"Largest profit trade[\s\S]*?<td[^>]*>([\d\.\,\-\+]+)</td>",
                    ["largest_loss"] = @"Largest loss trade[\s\S]*?<td[^>]*>([\d\.\,\-\+]+)</td>",
                    ["avg_profit"] = @"Average profit trade[\s\S]*?<td[^>]*>([\d\.\,\-\+]+)</td>",
                    ["avg_loss"] = @"Average loss trade[\s\S]*?<td[^>]*>([\d\.\,\-\+]+)</td>",
                    ["max_consecutive_wins"] = @"Maximum consecutive wins \(profit in
money\)[\s\S]*?<td[^>]*>([\d]+)</td>",
                    ["max_consecutive_losses"] = @"Maximum consecutive losses \(loss in
money\)[\s\S]*?<td[^>]*>([\d]+)</td>",
                    ["max_consecutive_profit"] = @"Maximal consecutive profit
\(count\)[\s\S]*?<td[^>]*>([\d\.\,\-\+]+)</td>",
                    ["max_consecutive_loss_money"] = @"Maximal consecutive loss
\(count\)[\s\S]*?<td[^>]*>([\d\.\,\-\+]+)</td>",
                    ["avg_consecutive_wins"] = @"Average consecutive wins[\s\S]*?<td[^>]*>([\d]+)</td>",
                    ["avg_consecutive_losses"] = @"Average consecutive losses[\s\S]*?<td[^>]*>([\d]+)</td>",
                };

                foreach (var (key, pattern) in patterns)
                {
                    var match = Regex.Match(html, pattern, RegexOptions.IgnoreCase);
                    if (match.Success)
                    {
                        var valueStr = match.Groups[1].Value.Replace(",", "").Replace(" ", "");
                        if (double.TryParse(valueStr, NumberStyles.Float, CultureInfo.InvariantCulture, out var value))
                        {
                            metrics[key] = value;
                        }
                    }
                }

                // Calculate derived metrics
                if (metrics.TryGetValue("net_profit", out var np) && metrics.TryGetValue("gross_loss", out var gl) &&
gl != 0)
                {
                    metrics["profit_factor"] = Math.Abs(np / gl);
                }
                if (metrics.TryGetValue("profit_trades", out var pt) && metrics.TryGetValue("total_trades", out var
tt) && tt > 0)
                {
                    metrics["win_rate"] = pt / tt * 100;
                }

                // Extract equity curve from chart data (if embedded in HTML)
                // MT5 sometimes embeds equity data in JavaScript arrays
                var equityMatch = Regex.Match(html, @"equity[_\s]*data\s*[:=]\s*\[([^\]]+)\]",
RegexOptions.IgnoreCase);
                if (equityMatch.Success)
                {
                    var equityData = equityMatch.Groups[1].Value;
                    var values = equityData.Split(',').Select(v => v.Trim()).Where(v => !string.IsNullOrEmpty(v));
                    foreach (var v in values)
                    {
                        if (double.TryParse(v, NumberStyles.Float, CultureInfo.InvariantCulture, out var val))
                            equityCurve.Add(val);
                    }
                }

                // If no equity curve found, create basic one from deposit + net profit
                if (equityCurve.Count == 0 && metrics.ContainsKey("net_profit"))
                {
                    equityCurve.Add(deposit);
                    equityCurve.Add(deposit + metrics["net_profit"]);
                }

                // Extract trades table
                trades = ExtractTradesFromHtml(html);

                var resultJson = new
                {
                    success = true,
                    expert = expertName,
                    symbol = symbol,
                    timeframe = timeframe,
                    from = startDate,
                    to = endDate,
                    deposit = deposit,
                    equity_curve = equityCurve,
                    trades = trades,
                    metrics = metrics
                };

                return new ConnectorResponse
                {
                    Success = true,
                    ResultPath = "",
                    Result = JsonSerializer.SerializeToElement(resultJson)
                };
            }
            catch (Exception ex)
            {
                return new ConnectorResponse { Success = false, Error = $"HTML parse error: {ex.Message}" };
            }
        }

        private List<Dictionary<string, object>> ExtractTradesFromHtml(string html)
        {
            var trades = new List<Dictionary<string, object>>();

            // Find the trades table - MT5 typically has a table with trade history
            var tableMatch = Regex.Match(html,
@"<table[^>]*>\s*<thead>\s*<tr>[\s\S]*?</tr>\s*</thead>\s*<tbody>([\s\S]*?)</tbody>\s*</table>",
RegexOptions.IgnoreCase);
            if (!tableMatch.Success)
            {
                // Try simpler pattern
                tableMatch = Regex.Match(html, @"<table[^>]*>[\s\S]*?<tbody>([\s\S]*?)</tbody>[\s\S]*?</table>",
RegexOptions.IgnoreCase);
            }

            if (tableMatch.Success)
            {
                var tbody = tableMatch.Groups[1].Value;
                var rowMatches = Regex.Matches(tbody, @"<tr[^>]*>([\s\S]*?)</tr>", RegexOptions.IgnoreCase);

                foreach (Match rowMatch in rowMatches)
                {
                    var row = rowMatch.Groups[1].Value;
                    var cells = Regex.Matches(row, @"<td[^>]*>([\s\S]*?)</td>", RegexOptions.IgnoreCase);

                    if (cells.Count >= 10) // MT5 trade table has many columns
                    {
                        var trade = new Dictionary<string, object>();
                        var cellValues = cells.Cast<Match>().Select(m => m.Groups[1].Value.Trim()).ToList();

                        // Clean HTML tags from cell values
                        cellValues = cellValues.Select(v => Regex.Replace(v, "<[^>]+>", "")).ToList();

                        // MT5 trade columns: Ticket, Open Time, Type, Size, Symbol, Price, S/L, T/P, Close Time, Price, Commission, Swap, Profit
                        if (cellValues.Count >= 13)
                        {
                            trade["ticket"] = cellValues[0];
                            trade["open_time"] = cellValues[1];
                            trade["type"] = cellValues[2];
                            trade["size"] = cellValues[3];
                            trade["symbol"] = cellValues[4];
                            trade["open_price"] = cellValues[5];
                            trade["sl"] = cellValues[6];
                            trade["tp"] = cellValues[7];
                            trade["close_time"] = cellValues[8];
                            trade["close_price"] = cellValues[9];
                            trade["commission"] = cellValues[10];
                            trade["swap"] = cellValues[11];
                            trade["profit"] = cellValues[12];

                            trades.Add(trade);
                        }
                    }
                }
            }

            return trades;
        }

        private ConnectorResponse ParseCsvReport(string csv, string expertName, string symbol, string timeframe,
string startDate, string endDate, double deposit)
        {
            try
            {
                var lines = csv.Split('\n', StringSplitOptions.RemoveEmptyEntries);
                var metrics = new Dictionary<string, double>();
                var equityCurve = new List<double>();
                var trades = new List<Dictionary<string, object>>();

                var inTradesSection = false;
                var tradeHeaders = new List<string>();

                foreach (var line in lines)
                {
                    var parts = line.Split(',').Select(p => p.Trim().Trim('"')).ToArray();

                    if (parts.Length >= 2)
                    {
                        // Metrics section (key,value pairs)
                        if (!inTradesSection && parts.Length == 2 && double.TryParse(parts[1], NumberStyles.Float,
CultureInfo.InvariantCulture, out var val))
                        {
                            var key = parts[0].ToLower().Replace(" ", "_").Replace("(", "").Replace(")",
"").Replace("%", "pct");
                            metrics[key] = val;
                        }
                        // Trade headers
                        else if (!inTradesSection && parts.Length > 5 && parts[0].ToLower().Contains("ticket"))
                        {
                            tradeHeaders = parts.ToList();
                            inTradesSection = true;
                        }
                        // Trade data
                        else if (inTradesSection && parts.Length >= tradeHeaders.Count)
                        {
                            var trade = new Dictionary<string, object>();
                            for (int i = 0; i < tradeHeaders.Count && i < parts.Length; i++)
                            {
                                trade[tradeHeaders[i].ToLower().Replace(" ", "_")] = parts[i];
                            }
                            trades.Add(trade);
                        }
                    }
                }

                // Basic equity curve
                if (metrics.TryGetValue("net_profit", out var np))
                {
                    equityCurve.Add(deposit);
                    equityCurve.Add(deposit + np);
                }

                var resultJson = new
                {
                    success = true,
                    expert = expertName,
                    symbol = symbol,
                    timeframe = timeframe,
                    from = startDate,
                    to = endDate,
                    deposit = deposit,
                    equity_curve = equityCurve,
                    trades = trades,
                    metrics = metrics
                };

                return new ConnectorResponse
                {
                    Success = true,
                    ResultPath = "",
                    Result = JsonSerializer.SerializeToElement(resultJson)
                };
            }
            catch (Exception ex)
            {
                return new ConnectorResponse { Success = false, Error = $"CSV parse error: {ex.Message}" };
            }
        }
    }

    // Request/Response models
    public class ConnectorRequest
    {
        [JsonPropertyName("action")]
        public string Action { get; set; } = "";

        [JsonPropertyName("expert_name")]
        public string? ExpertName { get; set; }

        [JsonPropertyName("symbol")]
        public string? Symbol { get; set; }

        [JsonPropertyName("timeframe")]
        public string? Timeframe { get; set; }

        [JsonPropertyName("start_date")]
        public string? StartDate { get; set; }

        [JsonPropertyName("end_date")]
        public string? EndDate { get; set; }

        [JsonPropertyName("deposit")]
        public double? Deposit { get; set; }

        [JsonPropertyName("leverage")]
        public int? Leverage { get; set; }

        [JsonPropertyName("parameters")]
        public Dictionary<string, JsonElement>? Parameters { get; set; }

        [JsonPropertyName("data_path")]
        public string? DataPath { get; set; }

        [JsonPropertyName("output_dir")]
        public string? OutputDir { get; set; }

        [JsonPropertyName("mt5_path")]
        public string? Mt5Path { get; set; }

        [JsonPropertyName("include_paths")]
        public JsonElement? IncludePaths { get; set; }

        [JsonPropertyName("source_path")]
        public string? SourcePath { get; set; }
    }

    public class ConnectorResponse
    {
        [JsonPropertyName("success")]
        public bool Success { get; set; }

        [JsonPropertyName("error")]
        public string? Error { get; set; }

        [JsonPropertyName("expert_name")]
        public string? ExpertName { get; set; }

        [JsonPropertyName("errors")]
        public List<string>? Errors { get; set; }

        [JsonPropertyName("warnings")]
        public List<string>? Warnings { get; set; }

        [JsonPropertyName("result_path")]
        public string? ResultPath { get; set; }

        [JsonPropertyName("result")]
        public JsonElement? Result { get; set; }

        [JsonPropertyName("status")]
        public string? Status { get; set; }
    }
}