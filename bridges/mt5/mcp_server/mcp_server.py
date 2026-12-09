"""
MT5 Bridge MCP Server — Exposes MT5 backtesting to Claude Code

Architecture:
┌─────────────┐     ┌──────────────┐     ┌─────────────┐     ┌──────────────┐
│  Claude     │────▶│  MCP Server  │────▶│ .NET Conn.  │────▶│  Bridge EA   │
│  Code       │     │  (Python)    │     │  (DLL)      │     │  (MQL5)      │
└─────────────┘     └──────────────┘     └─────────────┘     └──────────────┘
                           │                                        │
                           ▼                                        ▼
                    Tools: compile,                        Strategy Tester
                    run_backtest,                          Real tick data
                    get_results                            Results via DLL
"""

import asyncio
import json
import logging
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, asdict
from enum import Enum
import aiohttp
from aiohttp import web
import aiohttp_cors
import sys

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class BridgeStatus(Enum):
    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    COMPILING = "compiling"
    BACKTESTING = "backtesting"
    ERROR = "error"


@dataclass
class CompileResult:
    success: bool
    errors: List[str]
    warnings: List[str]
    expert_name: str = ""


@dataclass
class BacktestResult:
    success: bool
    equity_curve: List[float]
    trades: List[Dict[str, Any]]
    metrics: Dict[str, float]
    error: str = ""


class MT5BridgeMCP:
    """MCP Server for MT5 Bridge."""

    def __init__(self, config_path: str = None):
        self.config = self._load_config(config_path)
        self.status = BridgeStatus.DISCONNECTED
        self.connector_process: Optional[subprocess.Popen] = None
        self.connector_port = self.config.get('connector_port', 5555)
        self.mt5_terminal_path = self.config.get('mt5_terminal_path', '')
        self.bridge_ea_path = self.config.get('bridge_ea_path', '')
        self.results_dir = Path(self.config.get('results_dir')).resolve()
        self.results_dir.mkdir(parents=True, exist_ok=True)

        # Path to auto_backtest.py
        self.auto_backtest_path = Path(__file__).parent.parent / "auto_backtest.py"
        self.history_dir = Path(self.config.get('history_dir')).resolve()

    def _load_config(self, config_path: str) -> Dict:
        # Base directory for MT5 bridge (where auto_backtest.py lives)
        bridge_base = Path(__file__).parent.parent
        default = {
            'connector_port': 5555,
            'mt5_terminal_path': r"C:\Program Files\MetaTrader 5\terminal64.exe",
            'bridge_ea_path': str(bridge_base / "ea" / "BridgeEA.mq5"),
            'results_dir': str(bridge_base / "data" / "backtests"),
            'dukascopy_data_dir': str(bridge_base / "data" / "tick"),
            'history_dir': str(bridge_base / "data" / "history"),
            'timeout_compile': 60,
            'timeout_backtest': 300,
        }
        if config_path and Path(config_path).exists():
            import ruamel.yaml as yaml
            with open(config_path) as f:
                user_config = yaml.YAML(typ='safe').load(f)
            default.update(user_config)
        return default

    async def start_connector(self) -> bool:
        """Start the .NET connector process."""
        if self.connector_process and self.connector_process.poll() is None:
            return True

        connector_exe = Path(__file__).parent.parent / "connector" / "bin" / "Release" / "net8.0" / "win-x64" / "publish" / "MT5Connector.exe"
        if not connector_exe.exists():
            logger.error(f"Connector not found at {connector_exe}. Build the .NET project first.")
            return False

        self.status = BridgeStatus.CONNECTING
        try:
            self.connector_process = subprocess.Popen(
                [str(connector_exe), "--port", str(self.connector_port)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )

            # Start tasks to read stdout/stderr to prevent blocking
            async def read_stream(stream, prefix):
                loop = asyncio.get_event_loop()
                while True:
                    line = await loop.run_in_executor(None, stream.readline)
                    if not line:
                        break
                    logger.info(f"{prefix}: {line.decode().strip()}")

            asyncio.create_task(read_stream(self.connector_process.stdout, "CONNECTOR"))
            asyncio.create_task(read_stream(self.connector_process.stderr, "CONNECTOR_ERR"))

            # Wait for connector to start
            await asyncio.sleep(2)
            if self.connector_process.poll() is None:
                self.status = BridgeStatus.CONNECTED
                logger.info(f"Connector started on port {self.connector_port}")
                return True
            else:
                stdout, stderr = self.connector_process.communicate()
                logger.error(f"Connector failed to start: {stderr.decode()}")
                self.status = BridgeStatus.ERROR
                return False
        except Exception as e:
            logger.error(f"Failed to start connector: {e}")
            self.status = BridgeStatus.ERROR
            return False

    async def stop_connector(self):
        """Stop the connector process."""
        if self.connector_process:
            self.connector_process.terminate()
            try:
                await asyncio.wait_for(
                    asyncio.get_event_loop().run_in_executor(None, self.connector_process.wait),
                    timeout=5
                )
            except asyncio.TimeoutError:
                self.connector_process.kill()
            self.connector_process = None
            self.status = BridgeStatus.DISCONNECTED

    async def _send_command(self, command: Dict) -> Dict:
        """Send command to .NET connector via TCP."""
        import socket
        try:
            reader, writer = await asyncio.open_connection('127.0.0.1', self.connector_port)
            writer.write(json.dumps(command).encode() + b'\n')
            await writer.drain()

            data = await reader.readline()
            writer.close()
            await writer.wait_closed()

            return json.loads(data.decode())
        except Exception as e:
            logger.error(f"Connector communication error: {e}")
            return {"success": False, "error": str(e)}

    async def compile_strategy(self, mql5_code: str, strategy_name: str = "Strategy") -> CompileResult:
        """Compile MQL5 strategy code."""
        logger.info(f"[COMPILE_STRATEGY] Called with strategy_name={strategy_name}, code_length={len(mql5_code)}")
        self.status = BridgeStatus.COMPILING

        # Path to shared StrategyInterface.mqh
        main_ea_src = Path(__file__).parent.parent.parent.parent / "ea" / "meta_ea" / "src"
        interface_path = main_ea_src / "StrategyInterface.mqh"

        if not interface_path.exists():
            self.status = BridgeStatus.CONNECTED
            return CompileResult(
                success=False,
                errors=[f"StrategyInterface.mqh not found at {interface_path}"],
                warnings=[],
                expert_name=strategy_name
            )

        # Create persistent temp directory (not auto-cleaned)
        temp_dir_path = Path(tempfile.mkdtemp(prefix=f"trishul_compile_{strategy_name}_"))
        source_path = temp_dir_path / f"{strategy_name}.mq5"

        try:
            # Write strategy code
            source_path.write_text(mql5_code, encoding='utf-8')
            logger.info(f"Wrote strategy to {source_path}, exists: {source_path.exists()}")

            # Copy StrategyInterface.mqh to SAME directory as strategy file
            # MT5 compiler with #include "..." searches current directory first
            interface_dest = temp_dir_path / "StrategyInterface.mqh"
            interface_dest.write_text(interface_path.read_text(encoding='utf-8'), encoding='utf-8')
            logger.info(f"Copied StrategyInterface to {interface_dest}, exists: {interface_dest.exists()}")

            # Also copy indicator_helpers.mqh (dependency of StrategyInterface)
            indicator_helpers_path = main_ea_src / "indicator_helpers.mqh"
            if indicator_helpers_path.exists():
                indicator_dest = temp_dir_path / "indicator_helpers.mqh"
                indicator_dest.write_text(indicator_helpers_path.read_text(encoding='utf-8'), encoding='utf-8')
                logger.info(f"Copied indicator_helpers to {indicator_dest}, exists: {indicator_dest.exists()}")

            # Send compile command to connector - NO custom include paths
            # MT5 compiler will use standard MQL5 include paths for <Trade\Trade.mqh>
            # and find StrategyInterface.mqh in the same directory via #include "..."
            cmd = {
                "action": "compile",
                "source_path": str(source_path),
                "expert_name": strategy_name,
                "mt5_path": self.mt5_terminal_path,
                "include_paths": [],
            }

            result = await self._send_command(cmd)
            self.status = BridgeStatus.CONNECTED
            return CompileResult(
                success=result.get("success", False),
                errors=result.get("errors", []),
                warnings=result.get("warnings", []),
                expert_name=strategy_name
            )
        except Exception as e:
            self.status = BridgeStatus.CONNECTED
            return CompileResult(
                success=False,
                errors=[str(e)],
                warnings=[],
                expert_name=strategy_name
            )
        # Note: Temp directory cleanup is handled by connector after compilation completes
        # or on next startup (persistent temp dirs avoid race conditions)

    async def run_backtest(
        self,
        expert_name: str,
        symbol: str,
        timeframe: str,
        start_date: str,
        end_date: str,
        parameters: Dict = None,
        deposit: float = 100000,
        leverage: int = 100,
        use_auto_backtest: bool = True
    ) -> BacktestResult:
        """Run backtest on compiled strategy.

        Args:
            use_auto_backtest: If True, use StrategyTester5 (no MT5 terminal needed).
                               If False, use .NET connector + MT5 terminal (legacy).
        """
        if use_auto_backtest:
            return await self.run_auto_backtest(
                expert_name, symbol, timeframe, start_date, end_date,
                parameters, deposit, leverage
            )

        # Legacy: use .NET connector + MT5 terminal
        self.status = BridgeStatus.BACKTESTING

        cmd = {
            "action": "backtest",
            "expert_name": expert_name,
            "symbol": symbol,
            "timeframe": timeframe,
            "start_date": start_date,
            "end_date": end_date,
            "parameters": parameters or {},
            "deposit": deposit,
            "leverage": leverage,
            "mt5_path": self.mt5_terminal_path,
            "data_path": self.config.get('dukascopy_data_dir'),
            "output_dir": str(self.results_dir),
        }

        result = await self._send_command(cmd)

        self.status = BridgeStatus.CONNECTED

        if result.get("success"):
            # Parse results file
            result_file = self.results_dir / f"{expert_name}_{symbol}_{start_date}_{end_date}.json"
            if result_file.exists():
                with open(result_file) as f:
                    data = json.load(f)
                return BacktestResult(
                    success=True,
                    equity_curve=data.get("equity_curve", []),
                    trades=data.get("trades", []),
                    metrics=data.get("metrics", {})
                )

        return BacktestResult(
            success=False,
            equity_curve=[],
            trades=[],
            metrics={},
            error=result.get("error", "Unknown error")
        )

    async def get_results(self, expert_name: str, symbol: str, start_date: str, end_date: str) -> Optional[BacktestResult]:
        """Retrieve cached backtest results."""
        result_file = self.results_dir / f"{expert_name}_{symbol}_{start_date}_{end_date}.json"
        if result_file.exists():
            with open(result_file) as f:
                data = json.load(f)
            return BacktestResult(
                success=True,
                equity_curve=data.get("equity_curve", []),
                trades=data.get("trades", []),
                metrics=data.get("metrics", {})
            )
        return None

    async def run_auto_backtest(
        self,
        expert_name: str,
        symbol: str,
        timeframe: str,
        start_date: str,
        end_date: str,
        parameters: Dict = None,
        deposit: float = 100000,
        leverage: int = 100,
        modelling: str = "new_bar"
    ) -> BacktestResult:
        """Run automated backtest using StrategyTester5 (no MT5 terminal required)."""
        logger.info(f"[AUTO_BACKTEST] Starting {expert_name} on {symbol} {timeframe} from {start_date} to {end_date}")
        self.status = BridgeStatus.BACKTESTING

        try:
            # Convert date format: YYYY.MM.DD -> DD.MM.YYYY HH:MM
            # Assuming start_date and end_date are in YYYY.MM.DD format
            start_parts = start_date.split('.')
            end_parts = end_date.split('.')
            if len(start_parts) == 3:
                start_formatted = f"{start_parts[2]}.{start_parts[1]}.{start_parts[0]} 00:00"
                end_formatted = f"{end_parts[2]}.{end_parts[1]}.{end_parts[0]} 23:59"
            else:
                # Already in DD.MM.YYYY HH:MM format
                start_formatted = start_date
                end_formatted = end_date

            # Build command
            import os
            env = os.environ.copy()
            env['OPENBLAS_NUM_THREADS'] = '1'  # Fix OpenBLAS memory allocation issues
            env['MKL_NUM_THREADS'] = '1'
            env['NUMEXPR_NUM_THREADS'] = '1'
            env['OMP_NUM_THREADS'] = '1'
            env['TQDM_DISABLE'] = '1'  # Disable tqdm progress bar to avoid verbose stderr

            cmd = [
                sys.executable, str(self.auto_backtest_path),
                "--expert", expert_name,
                "--symbol", symbol,
                "--timeframe", timeframe,
                "--start", start_formatted,
                "--end", end_formatted,
                "--deposit", str(deposit),
                "--leverage", str(leverage),
                "--modelling", modelling,
                "--history-dir", str(self.history_dir),
                "--reports-dir", str(self.results_dir)
            ]

            logger.info(f"[AUTO_BACKTEST] Running: {' '.join(cmd)}")

            # Run backtest as subprocess
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=str(self.auto_backtest_path.parent),
                env=env
            )

            stdout, stderr = await process.communicate()

            if stdout:
                logger.info(f"[AUTO_BACKTEST] stdout: {stdout.decode()[-2000:]}")
            if stderr:
                stderr_text = stderr.decode()
                # OpenBLAS warnings are common but don't indicate failure
                # Only log as warning if it's not just OpenBLAS thread warnings
                if "OpenBLAS" not in stderr_text or "Memory allocation" not in stderr_text:
                    logger.warning(f"[AUTO_BACKTEST] stderr: {stderr_text[-2000:]}")
                else:
                    logger.debug(f"[AUTO_BACKTEST] OpenBLAS warning (non-fatal): {stderr_text[-500:]}")

            self.status = BridgeStatus.CONNECTED

            # Check return code first - OpenBLAS warnings in stderr don't mean failure
            if process.returncode == 0:
                # Find the generated result file - use broad glob and pick most recent
                result_files = list(self.results_dir.glob(f"{expert_name}_{symbol}*.json"))
                if result_files:
                    latest_result = max(result_files, key=lambda f: f.stat().st_mtime)
                    with open(latest_result) as f:
                        data = json.load(f)
                    return BacktestResult(
                        success=True,
                        equity_curve=data.get("equity_curve", []),
                        trades=data.get("trades", []),
                        metrics=data.get("metrics", {})
                    )

            return BacktestResult(
                success=False,
                equity_curve=[],
                trades=[],
                metrics={},
                error=f"Backtest failed with return code {process.returncode}: {stderr.decode()}"
            )

        except Exception as e:
            self.status = BridgeStatus.CONNECTED
            logger.error(f"[AUTO_BACKTEST] Error: {e}")
            return BacktestResult(
                success=False,
                equity_curve=[],
                trades=[],
                metrics={},
                error=str(e)
            )


# MCP Tool Definitions (for Claude Code)
MCP_TOOLS = [
    {
        "name": "mt5_compile",
        "description": "Compile MQL5 strategy code for MT5",
        "inputSchema": {
            "type": "object",
            "properties": {
                "code": {"type": "string", "description": "MQL5 strategy source code"},
                "name": {"type": "string", "description": "Strategy name", "default": "CustomStrategy"}
            },
            "required": ["code"]
        }
    },
    {
        "name": "mt5_backtest",
        "description": "Run backtest on compiled strategy",
        "inputSchema": {
            "type": "object",
            "properties": {
                "expert_name": {"type": "string", "description": "Compiled expert name"},
                "symbol": {"type": "string", "description": "Symbol (e.g., EURUSD, XAUUSD)", "default": "EURUSD"},
                "timeframe": {"type": "string", "description": "Timeframe (M1, M5, M15, M30, H1, H4, D1)", "default": "M15"},
                "start_date": {"type": "string", "description": "Start date YYYY.MM.DD", "default": "2024.01.01"},
                "end_date": {"type": "string", "description": "End date YYYY.MM.DD", "default": "2024.12.31"},
                "parameters": {"type": "object", "description": "Strategy parameters", "default": {}},
                "deposit": {"type": "number", "description": "Initial deposit", "default": 100000},
                "leverage": {"type": "integer", "description": "Leverage", "default": 100}
            },
            "required": ["expert_name"]
        }
    },
    {
        "name": "mt5_get_results",
        "description": "Get cached backtest results",
        "inputSchema": {
            "type": "object",
            "properties": {
                "expert_name": {"type": "string"},
                "symbol": {"type": "string", "default": "EURUSD"},
                "start_date": {"type": "string"},
                "end_date": {"type": "string"}
            },
            "required": ["expert_name", "start_date", "end_date"]
        }
    },
    {
        "name": "mt5_status",
        "description": "Get bridge connection status",
        "inputSchema": {"type": "object", "properties": {}}
    }
]


class MCPHttpServer:
    """HTTP wrapper for MCP tools (for testing without full MCP protocol)."""

    def __init__(self, bridge: MT5BridgeMCP, port: int = 8080):
        self.bridge = bridge
        self.port = port
        self.app = web.Application()
        self._setup_routes()
        self._setup_cors()

    def _setup_routes(self):
        self.app.router.add_get('/health', self.health)
        self.app.router.add_post('/tools/mt5_compile', self.compile)
        self.app.router.add_post('/tools/mt5_backtest', self.backtest)
        self.app.router.add_post('/tools/mt5_get_results', self.get_results)
        self.app.router.add_get('/tools/mt5_status', self.status)

    def _setup_cors(self):
        """Configure CORS for dashboard access."""
        cors = aiohttp_cors.setup(self.app, defaults={
            "http://localhost:5173": aiohttp_cors.ResourceOptions(
                allow_credentials=True,
                expose_headers="*",
                allow_headers="*",
                allow_methods=["GET", "POST", "OPTIONS"],
            ),
            "http://127.0.0.1:5173": aiohttp_cors.ResourceOptions(
                allow_credentials=True,
                expose_headers="*",
                allow_headers="*",
                allow_methods=["GET", "POST", "OPTIONS"],
            ),
            "http://[::1]:5173": aiohttp_cors.ResourceOptions(
                allow_credentials=True,
                expose_headers="*",
                allow_headers="*",
                allow_methods=["GET", "POST", "OPTIONS"],
            ),
            "http://localhost:5174": aiohttp_cors.ResourceOptions(
                allow_credentials=True,
                expose_headers="*",
                allow_headers="*",
                allow_methods=["GET", "POST", "OPTIONS"],
            ),
            "http://127.0.0.1:5174": aiohttp_cors.ResourceOptions(
                allow_credentials=True,
                expose_headers="*",
                allow_headers="*",
                allow_methods=["GET", "POST", "OPTIONS"],
            ),
            "http://[::1]:5174": aiohttp_cors.ResourceOptions(
                allow_credentials=True,
                expose_headers="*",
                allow_headers="*",
                allow_methods=["GET", "POST", "OPTIONS"],
            ),
        })
        # Apply CORS to all routes
        for route in list(self.app.router.routes()):
            cors.add(route)

    async def health(self, request):
        return web.json_response({"status": "ok", "bridge": self.bridge.status.value})

    async def status(self, request):
        return web.json_response({"status": self.bridge.status.value})

    async def compile(self, request):
        data = await request.json()
        logger.info(f"[HTTP COMPILE] Request received: name={data.get('name', 'Strategy')}, code_length={len(data.get('code', ''))}")
        result = await self.bridge.compile_strategy(data.get('code', ''), data.get('name', 'Strategy'))
        logger.info(f"[HTTP COMPILE] Result: success={result.success}, errors={result.errors}")
        return web.json_response(asdict(result))

    async def backtest(self, request):
        data = await request.json()
        result = await self.bridge.run_backtest(
            data['expert_name'],
            data.get('symbol', 'EURUSD'),
            data.get('timeframe', 'M15'),
            data.get('start_date', '2024.01.01'),
            data.get('end_date', '2024.12.31'),
            data.get('parameters', {}),
            data.get('deposit', 100000),
            data.get('leverage', 100),
            data.get('use_auto_backtest', True)
        )
        return web.json_response(asdict(result))

    async def get_results(self, request):
        data = await request.json()
        result = await self.bridge.get_results(
            data['expert_name'],
            data.get('symbol', 'EURUSD'),
            data['start_date'],
            data['end_date']
        )
        if result:
            return web.json_response(asdict(result))
        return web.json_response({"success": False, "error": "Results not found"}, status=404)

    async def start(self):
        runner = web.AppRunner(self.app)
        await runner.setup()
        site = web.TCPSite(runner, 'localhost', self.port)
        await site.start()
        logger.info(f"MCP HTTP server started on http://localhost:{self.port}")
        return runner


async def main():
    """Main entry point for running as MCP server."""
    import argparse

    parser = argparse.ArgumentParser(description="MT5 Bridge MCP Server")
    parser.add_argument('--config', help='Config YAML path')
    parser.add_argument('--http-port', type=int, default=8080, help='HTTP port for testing')
    parser.add_argument('--stdio', action='store_true', help='Run as stdio MCP server')
    args = parser.parse_args()

    bridge = MT5BridgeMCP(args.config)

    # Start connector
    if not await bridge.start_connector():
        logger.error("Failed to start connector")
        return

    if args.stdio:
        # Run as stdio MCP server (for Claude Code)
        await run_stdio_mcp(bridge)
    else:
        # Run HTTP server for testing
        server = MCPHttpServer(bridge, args.http_port)
        runner = await server.start()

        try:
            await asyncio.Event().wait()  # Run forever
        finally:
            await runner.cleanup()
            await bridge.stop_connector()


async def run_stdio_mcp(bridge: MT5BridgeMCP):
    """Run MCP server over stdio (for Claude Code integration)."""
    import sys

    async def handle_request(request: Dict) -> Dict:
        method = request.get('method')
        params = request.get('params', {})

        if method == 'tools/list':
            return {"tools": MCP_TOOLS}

        elif method == 'tools/call':
            tool = params.get('name')
            args = params.get('arguments', {})

            if tool == 'mt5_compile':
                result = await bridge.compile_strategy(args.get('code', ''), args.get('name', 'Strategy'))
                return {"content": [{"type": "text", "text": json.dumps(asdict(result))}]}

            elif tool == 'mt5_backtest':
                result = await bridge.run_backtest(
                    args['expert_name'],
                    args.get('symbol', 'EURUSD'),
                    args.get('timeframe', 'M15'),
                    args.get('start_date', '2024.01.01'),
                    args.get('end_date', '2024.12.31'),
                    args.get('parameters', {}),
                    args.get('deposit', 100000),
                    args.get('leverage', 100),
                    args.get('use_auto_backtest', True)
                )
                return {"content": [{"type": "text", "text": json.dumps(asdict(result))}]}

            elif tool == 'mt5_get_results':
                result = await bridge.get_results(
                    args['expert_name'],
                    args.get('symbol', 'EURUSD'),
                    args['start_date'],
                    args['end_date']
                )
                return {"content": [{"type": "text", "text": json.dumps(asdict(result) if result else {"success": False})}]}

            elif tool == 'mt5_status':
                return {"content": [{"type": "text", "text": json.dumps({"status": bridge.status.value})}]}

        return {"error": f"Unknown method: {method}"}

    logger.info("MCP stdio server started")
    while True:
        try:
            line = await asyncio.get_event_loop().run_in_executor(None, sys.stdin.readline)
            if not line:
                break
            request = json.loads(line.strip())
            response = await handle_request(request)
            print(json.dumps(response), flush=True)
        except json.JSONDecodeError:
            continue
        except Exception as e:
            logger.error(f"MCP error: {e}")
            print(json.dumps({"error": str(e)}), flush=True)


if __name__ == "__main__":
    asyncio.run(main())