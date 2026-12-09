/*
 * MetaEABridgeConnector — C# sidecar that bridges MQL5 (named pipes) to MetaEABridge gRPC server.
 *
 * Architecture:
 *   Meta EA (MQL5)  <--named pipe-->  MetaEABridgeConnector (this)  <--gRPC-->  MetaEABridge Server
 *
 * The connector runs as a separate process on the same machine as MT5.
 * MQL5 communicates via simple JSON-over-named-pipes; the connector translates to gRPC.
 */

using System;
using System.IO;
using System.IO.Pipes;
using System.Text;
using System.Text.Json;
using System.Threading.Tasks;
using Grpc.Net.Client;
using MetaEABridge.Grpc;
using Microsoft.Extensions.Logging;

namespace MetaEABridgeConnector
{
    // --- JSON request/response types for named pipe protocol ---
    public class PipeRequest
    {
        public int Cmd { get; set; }
        public string InstanceId { get; set; } = "";
        public string Payload { get; set; } = "{}";
    }

    public class PipeResponse
    {
        public int Code { get; set; }
        public bool Success { get; set; }
        public string Message { get; set; } = "";
        public string Data { get; set; } = "{}";
    }

    // --- Command codes (match MQL5 ENUM_BRIDGE_CMD) ---
    public enum BridgeCmd : int
    {
        RegisterStrategy = 1,
        RegisterAccount = 2,
        RouteSignal = 3,
        ReportTrade = 4,
        CheckRisk = 5,
        CheckKill = 6,
        GetHealth = 7,
        GetFirmRules = 8,
        UpdateRequirements = 9,
        SetDdCorr = 10,
        Shutdown = 99
    }

    public enum BridgeResp : int
    {
        Ok = 100,
        Error = 101
    }

    class Program
    {
        // Configuration
        private static string _pipeName = @"\\.\pipe\MetaEABridge";
        private static string _grpcHost = "127.0.0.1";
        private static int _grpcPort = 50051;
        private static GrpcChannel _channel;
        private static MetaEABridge.Grpc.MetaEABridge.MetaEABridgeClient _grpcClient;
        private static ILogger _logger;
        private static bool _shutdown = false;

        // Named pipe server
        private static NamedPipeServerStream _pipeServer;

        static async Task Main(string[] args)
        {
            // Parse arguments
            for (int i = 0; i < args.Length; i++)
            {
                switch (args[i])
                {
                    case "--pipe":
                        _pipeName = args[++i];
                        break;
                    case "--grpc-host":
                        _grpcHost = args[++i];
                        break;
                    case "--grpc-port":
                        _grpcPort = int.Parse(args[++i]);
                        break;
                }
            }

            // Setup logging
            using var loggerFactory = LoggerFactory.Create(builder =>
            {
                builder.AddConsole();
                builder.SetMinimumLevel(LogLevel.Information);
            });
            _logger = loggerFactory.CreateLogger<Program>();

            _logger.LogInformation("MetaEABridgeConnector starting...");
            _logger.LogInformation("Pipe: {Pipe}, gRPC: {Host}:{Port}", _pipeName, _grpcHost, _grpcPort);

            // Connect to gRPC server
            var grpcUrl = $"http://{_grpcHost}:{_grpcPort}";
            _channel = GrpcChannel.ForAddress(grpcUrl);
            _grpcClient = new MetaEABridge.Grpc.MetaEABridge.MetaEABridgeClient(_channel);

            // Test gRPC connection
            try
            {
                var health = await _grpcClient.GetHealthAsync(new GetHealthRequest());
                _logger.LogInformation("gRPC server health: {Status}", health.Status);
            }
            catch (Exception ex)
            {
                _logger.LogError(ex, "Failed to connect to gRPC server at {Url}", grpcUrl);
                _logger.LogWarning("Will retry on first pipe request...");
            }

            // Start named pipe server
            await RunPipeServer();

            // Cleanup
            _channel?.Dispose();
            _logger.LogInformation("MetaEABridgeConnector stopped");
        }

        static async Task RunPipeServer()
        {
            _logger.LogInformation("Starting named pipe server on {Pipe}", _pipeName);

            while (!_shutdown)
            {
                _pipeServer = new NamedPipeServerStream(
                    "MetaEABridge",
                    PipeDirection.InOut,
                    1, // max instances
                    PipeTransmissionMode.Message,
                    PipeOptions.Asynchronous,
                    65536, // in buffer
                    65536  // out buffer
                );

                try
                {
                    _logger.LogInformation("Waiting for Meta EA connection...");
                    await _pipeServer.WaitForConnectionAsync();
                    _logger.LogInformation("Meta EA connected");

                    await HandleClientAsync();
                }
                catch (Exception ex) when (!_shutdown)
                {
                    _logger.LogError(ex, "Pipe server error");
                    await Task.Delay(1000);
                }
                finally
                {
                    _pipeServer?.Dispose();
                }
            }
        }

        static async Task HandleClientAsync()
        {
            var buffer = new byte[65536];
            var reader = new StreamReader(_pipeServer, Encoding.UTF8, false, 65536, true);
            var writer = new StreamWriter(_pipeServer, Encoding.UTF8, 65536, true);

            while (_pipeServer.IsConnected && !_shutdown)
            {
                try
                {
                    string line = await reader.ReadLineAsync();
                    if (line == null) break; // Client disconnected

                    var request = JsonSerializer.Deserialize<PipeRequest>(line);
                    if (request == null) continue;

                    var response = await ProcessRequest(request);
                    string responseJson = JsonSerializer.Serialize(response);
                    await writer.WriteLineAsync(responseJson);
                    await writer.FlushAsync();
                }
                catch (IOException)
                {
                    break; // Client disconnected
                }
                catch (Exception ex)
                {
                    _logger.LogError(ex, "Error handling pipe message");
                    var errorResp = new PipeResponse { Code = (int)BridgeResp.Error, Success = false, Message = ex.Message };
                    await writer.WriteLineAsync(JsonSerializer.Serialize(errorResp));
                    await writer.FlushAsync();
                }
            }

            _logger.LogInformation("Meta EA disconnected");
        }

        static async Task<PipeResponse> ProcessRequest(PipeRequest request)
        {
            try
            {
                switch ((BridgeCmd)request.Cmd)
                {
                    case BridgeCmd.RegisterStrategy:
                        return await HandleRegisterStrategy(request);
                    case BridgeCmd.RegisterAccount:
                        return await HandleRegisterAccount(request);
                    case BridgeCmd.RouteSignal:
                        return await HandleRouteSignal(request);
                    case BridgeCmd.ReportTrade:
                        return await HandleReportTrade(request);
                    case BridgeCmd.CheckRisk:
                        return await HandleCheckRisk(request);
                    case BridgeCmd.CheckKill:
                        return await HandleCheckKill(request);
                    case BridgeCmd.GetHealth:
                        return await HandleGetHealth(request);
                    case BridgeCmd.GetFirmRules:
                        return await HandleGetFirmRules(request);
                    case BridgeCmd.UpdateRequirements:
                        return await HandleUpdateRequirements(request);
                    case BridgeCmd.SetDdCorr:
                        return await HandleSetDdCorr(request);
                    case BridgeCmd.Shutdown:
                        _shutdown = true;
                        return new PipeResponse { Code = (int)BridgeResp.Ok, Success = true, Message = "Shutting down" };
                    default:
                        return new PipeResponse { Code = (int)BridgeResp.Error, Success = false, Message = $"Unknown command: {request.Cmd}" };
                }
            }
            catch (Exception ex)
            {
                _logger.LogError(ex, "Error processing command {Cmd}", request.Cmd);
                return new PipeResponse { Code = (int)BridgeResp.Error, Success = false, Message = ex.Message };
            }
        }

        // --- Handler methods ---

        static async Task<PipeResponse> HandleRegisterStrategy(PipeRequest request)
        {
            var payload = JsonSerializer.Deserialize<JsonElement>(request.Payload);
            var req = new RegisterStrategyRequest
            {
                Requirements = JsonElementToStrategyRequirements(payload),
                MetaEaInstanceId = request.InstanceId
            };
            var resp = await _grpcClient.RegisterStrategyAsync(req);
            return new PipeResponse { Code = (int)BridgeResp.Ok, Success = resp.Success, Message = resp.Message, Data = JsonSerializer.Serialize(new { strategy_id = resp.StrategyId }) };
        }

        static async Task<PipeResponse> HandleRegisterAccount(PipeRequest request)
        {
            var payload = JsonSerializer.Deserialize<JsonElement>(request.Payload);
            var req = new RegisterAccountRequest
            {
                Account = JsonElementToAccountInfo(payload),
                MetaEaInstanceId = request.InstanceId
            };
            var resp = await _grpcClient.RegisterAccountAsync(req);
            return new PipeResponse { Code = (int)BridgeResp.Ok, Success = resp.Success, Message = resp.Message };
        }

        static async Task<PipeResponse> HandleRouteSignal(PipeRequest request)
        {
            var payload = JsonSerializer.Deserialize<JsonElement>(request.Payload);
            var req = new RouteSignalRequest
            {
                StrategyName = payload.GetProperty("strategy_name").GetString(),
                Signal = JsonElementToSignal(payload.GetProperty("signal")),
                AccountId = payload.GetProperty("account_id").GetInt64(),
                AccountEquity = payload.GetProperty("account_equity").GetDouble(),
                AccountBalance = payload.GetProperty("account_balance").GetDouble()
            };
            var resp = await _grpcClient.RouteSignalAsync(req);
            return new PipeResponse
            {
                Code = (int)BridgeResp.Ok,
                Success = true,
                Data = JsonSerializer.Serialize(new
                {
                    routed = resp.Decision.Routed,
                    account_id = resp.Decision.AccountId,
                    reason = resp.Decision.Reason,
                    confidence = resp.Decision.Confidence,
                    firm_key = resp.Decision.FirmKey,
                    program_name = resp.Decision.ProgramName,
                    phase = resp.Decision.Phase
                })
            };
        }

        static async Task<PipeResponse> HandleReportTrade(PipeRequest request)
        {
            var payload = JsonSerializer.Deserialize<JsonElement>(request.Payload);
            var req = new ReportTradeRequest
            {
                Trade = JsonElementToTradeResult(payload.GetProperty("trade")),
                StrategyName = payload.GetProperty("strategy_name").GetString(),
                AccountId = payload.GetProperty("account_id").GetInt64()
            };
            var resp = await _grpcClient.ReportTradeAsync(req);
            return new PipeResponse { Code = (int)BridgeResp.Ok, Success = resp.Success, Message = resp.Message };
        }

        static async Task<PipeResponse> HandleCheckRisk(PipeRequest request)
        {
            var payload = JsonSerializer.Deserialize<JsonElement>(request.Payload);
            var req = new CheckRiskRequest
            {
                StrategyName = payload.GetProperty("strategy_name").GetString(),
                AccountId = payload.GetProperty("account_id").GetInt64(),
                Signal = JsonElementToSignal(payload.GetProperty("signal")),
                AccountEquity = payload.GetProperty("account_equity").GetDouble(),
                AccountBalance = payload.GetProperty("account_balance").GetDouble()
            };
            var resp = await _grpcClient.CheckRiskAsync(req);
            return new PipeResponse
            {
                Code = (int)BridgeResp.Ok,
                Success = true,
                Data = JsonSerializer.Serialize(new
                {
                    allowed = resp.Result.Allowed,
                    reason = resp.Result.Reason,
                    max_volume = resp.Result.MaxVolume,
                    suggested_volume = resp.Result.SuggestedVolume,
                    kill_switch = resp.Result.KillSwitch
                })
            };
        }

        static async Task<PipeResponse> HandleCheckKill(PipeRequest request)
        {
            var payload = JsonSerializer.Deserialize<JsonElement>(request.Payload);
            var req = new CheckKillRequest
            {
                StrategyName = payload.GetProperty("strategy_name").GetString(),
                AccountId = payload.GetProperty("account_id").GetInt64(),
                AccountEquity = payload.GetProperty("account_equity").GetDouble(),
                AccountBalance = payload.GetProperty("account_balance").GetDouble()
            };
            var resp = await _grpcClient.CheckKillConditionsAsync(req);
            return new PipeResponse
            {
                Code = (int)BridgeResp.Ok,
                Success = true,
                Data = JsonSerializer.Serialize(new { killed = resp.Killed, reason = resp.Reason })
            };
        }

        static async Task<PipeResponse> HandleGetHealth(PipeRequest request)
        {
            var resp = await _grpcClient.GetHealthAsync(new GetHealthRequest { MetaEaInstanceId = request.InstanceId });
            return new PipeResponse
            {
                Code = (int)BridgeResp.Ok,
                Success = true,
                Data = JsonSerializer.Serialize(new
                {
                    status = resp.Status,
                    active_strategies = resp.ActiveStrategies,
                    active_accounts = resp.ActiveAccounts,
                    portfolio_dd_pct = resp.PortfolioDdPct,
                    daily_pnl_pct = resp.DailyPnlPct
                })
            };
        }

        static async Task<PipeResponse> HandleGetFirmRules(PipeRequest request)
        {
            var payload = JsonSerializer.Deserialize<JsonElement>(request.Payload);
            var req = new GetFirmRulesRequest
            {
                FirmKey = payload.GetProperty("firm_key").GetString(),
                ProgramName = payload.GetProperty("program_name").GetString(),
                Phase = payload.GetProperty("phase").GetString()
            };
            var resp = await _grpcClient.GetFirmRulesAsync(req);
            return new PipeResponse
            {
                Code = (int)BridgeResp.Ok,
                Success = true,
                Data = JsonSerializer.Serialize(new
                {
                    daily_dd_limit = resp.DailyDdLimit,
                    max_dd_limit = resp.MaxDdLimit,
                    profit_target = resp.ProfitTarget,
                    min_trading_days = resp.MinTradingDays,
                    max_positions = resp.MaxPositions,
                    news_filter = resp.NewsFilter,
                    weekend_hold = resp.WeekendHold,
                    profit_split = resp.ProfitSplit
                })
            };
        }

        static async Task<PipeResponse> HandleUpdateRequirements(PipeRequest request)
        {
            var payload = JsonSerializer.Deserialize<JsonElement>(request.Payload);
            var req = new UpdateStrategyRequirementsRequest
            {
                Requirements = JsonElementToStrategyRequirements(payload)
            };
            var resp = await _grpcClient.UpdateStrategyRequirementsAsync(req);
            return new PipeResponse { Code = (int)BridgeResp.Ok, Success = resp.Success, Message = resp.Message };
        }

        static async Task<PipeResponse> HandleSetDdCorr(PipeRequest request)
        {
            var payload = JsonSerializer.Deserialize<JsonElement>(request.Payload);
            var req = new SetDDCorrelationRequest
            {
                Strategy1 = payload.GetProperty("strategy1").GetString(),
                Strategy2 = payload.GetProperty("strategy2").GetString(),
                Correlation = payload.GetProperty("correlation").GetDouble()
            };
            var resp = await _grpcClient.SetDDCorrelationAsync(req);
            return new PipeResponse { Code = (int)BridgeResp.Ok, Success = resp.Success, Message = resp.Message };
        }

        // --- JSON element converters ---

        static MetaEABridge.Grpc.StrategyRequirements JsonElementToStrategyRequirements(JsonElement payload)
        {
            var req = new MetaEABridge.Grpc.StrategyRequirements
            {
                Name = payload.GetProperty("name").GetString(),
                Type = payload.GetProperty("type").GetString(),
                Symbol = payload.GetProperty("symbol").GetString(),
                Timeframe = payload.GetProperty("timeframe").GetInt32(),
                RiskPerTradePct = payload.GetProperty("risk_per_trade_pct").GetDouble(),
                MaxDrawdownPct = payload.GetProperty("max_drawdown_pct").GetDouble(),
                RegimeFilter = (MetaEABridge.Grpc.MarketRegime)payload.GetProperty("regime_filter").GetInt32(),
                RequiresFunded = payload.GetProperty("requires_funded").GetBoolean(),
                AssetClass = payload.GetProperty("asset_class").GetString(),
                MinAccountSize = payload.GetProperty("min_account_size").GetDouble(),
                MaxAccountSize = payload.GetProperty("max_account_size").GetDouble(),
                TargetDdPct = payload.GetProperty("target_dd_pct").GetDouble(),
                TargetProfitPct = payload.GetProperty("target_profit_pct").GetDouble(),
                MinTradingDays = payload.GetProperty("min_trading_days").GetInt32(),
                RequiresNewsFilter = payload.GetProperty("requires_news_filter").GetBoolean(),
                AllowsWeekendHold = payload.GetProperty("allows_weekend_hold").GetBoolean(),
                MaxPositions = payload.GetProperty("max_positions").GetInt32(),
                ExpectedSharpe = payload.GetProperty("expected_sharpe").GetDouble(),
                ExpectedDdCorr = payload.GetProperty("expected_dd_corr").GetDouble()
            };

            if (payload.TryGetProperty("firm_preference", out var prefs) && prefs.ValueKind == JsonValueKind.Array)
            {
                foreach (var p in prefs.EnumerateArray())
                {
                    req.FirmPreference.Add(p.GetString());
                }
            }

            return req;
        }

        static MetaEABridge.Grpc.AccountInfo JsonElementToAccountInfo(JsonElement payload)
        {
            return new MetaEABridge.Grpc.AccountInfo
            {
                AccountId = payload.GetProperty("account_id").GetInt64(),
                FirmKey = payload.GetProperty("firm_key").GetString(),
                ProgramName = payload.GetProperty("program_name").GetString(),
                Phase = payload.GetProperty("phase").GetString(),
                Balance = payload.GetProperty("balance").GetDouble(),
                Equity = payload.GetProperty("equity").GetDouble(),
                StartingBalance = payload.GetProperty("starting_balance").GetDouble(),
                IsActive = payload.GetProperty("is_active").GetBoolean(),
                MaxRiskPct = payload.GetProperty("max_risk_pct").GetDouble(),
                SymbolFilter = payload.GetProperty("symbol_filter").GetString(),
                TfFilter = payload.GetProperty("tf_filter").GetInt32(),
                AssignedStrategy = ""
            };
        }

        static MetaEABridge.Grpc.Signal JsonElementToSignal(JsonElement payload)
        {
            return new MetaEABridge.Grpc.Signal
            {
                Type = (MetaEABridge.Grpc.SignalType)payload.GetProperty("type").GetInt32(),
                Symbol = payload.GetProperty("symbol").GetString(),
                Price = payload.GetProperty("price").GetDouble(),
                Sl = payload.GetProperty("sl").GetDouble(),
                Tp = payload.GetProperty("tp").GetDouble(),
                Volume = payload.GetProperty("volume").GetDouble(),
                RiskPct = payload.GetProperty("risk_pct").GetDouble(),
                Magic = payload.GetProperty("magic").GetInt32(),
                Comment = payload.GetProperty("comment").GetString(),
                Expiry = payload.GetProperty("expiry").GetInt64(),
                Regime = (MetaEABridge.Grpc.MarketRegime)payload.GetProperty("regime").GetInt32(),
                Confidence = payload.GetProperty("confidence").GetDouble()
            };
        }

        static MetaEABridge.Grpc.TradeResult JsonElementToTradeResult(JsonElement payload)
        {
            return new MetaEABridge.Grpc.TradeResult
            {
                Ticket = payload.GetProperty("ticket").GetUInt64(),
                Symbol = payload.GetProperty("symbol").GetString(),
                Type = payload.GetProperty("type").GetInt32(),
                Volume = payload.GetProperty("volume").GetDouble(),
                PriceOpen = payload.GetProperty("price_open").GetDouble(),
                PriceClose = payload.GetProperty("price_close").GetDouble(),
                Profit = payload.GetProperty("profit").GetDouble(),
                Commission = payload.GetProperty("commission").GetDouble(),
                Swap = payload.GetProperty("swap").GetDouble(),
                TimeOpen = payload.GetProperty("time_open").GetInt64(),
                TimeClose = payload.GetProperty("time_close").GetInt64(),
                Magic = payload.GetProperty("magic").GetInt32(),
                Comment = payload.GetProperty("comment").GetString(),
                Retcode = payload.GetProperty("retcode").GetInt32()
            };
        }
    }
}
