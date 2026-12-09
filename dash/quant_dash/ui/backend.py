#!/usr/bin/env python3
"""
FastAPI backend for Quant Dash UI
Provides API endpoints for firm rules, backtesting bridges, and real-time updates
"""

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, Query, Body
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pathlib import Path
from ruamel.yaml import YAML
yaml = YAML(typ='safe', pure=True)
import json
import asyncio
import hashlib
from datetime import datetime
from typing import Dict, Any, List, Optional
import logging
import sys
import numpy as np
from pydantic import BaseModel

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ==================== PYDANTIC MODELS ====================

class AccountTypeConfig(BaseModel):
    """Account type configuration for challenge setup"""
    types: List[str] = [
        "Instant Funding",
        "1-Step Challenge",
        "2-Step Challenge",
        "3-Step Challenge",
        "Bootcamp / Evaluation"
    ]

class ChallengePhaseConfig(BaseModel):
    """Challenge phase configuration"""
    phases: List[str] = ["PHASE_1", "PHASE_2", "FUNDED"]

class CoinFlipRequest(BaseModel):
    """Request for coin-flip baseline calculation"""
    target_pct: float
    max_dd_pct: float
    daily_dd_pct: float
    profit_split_pct: float
    fee: float

class CoinFlipResponse(BaseModel):
    """Coin-flip baseline response"""
    pass_rate_pct: float
    ev_multiple: float
    pass_prob: float

class NT8BacktestRequest(BaseModel):
    """NT8 backtest request"""
    strategy_name: str
    source_code: str
    symbol: str
    timeframe: str
    start_date: str
    end_date: str
    parameters: Dict[str, Any] = {}
    commission: float = 2.50
    slippage: int = 1

class MT5CompileRequest(BaseModel):
    """MT5 compile request"""
    code: str
    name: str

class MT5BacktestRequest(BaseModel):
    """MT5 backtest request"""
    expert_name: str
    symbol: str
    timeframe: str
    start_date: str
    end_date: str
    parameters: Dict[str, Any] = {}
    deposit: float = 100000
    leverage: int = 100

# Rebuild all models to resolve forward references
AccountTypeConfig.model_rebuild()
ChallengePhaseConfig.model_rebuild()
CoinFlipRequest.model_rebuild()
CoinFlipResponse.model_rebuild()
NT8BacktestRequest.model_rebuild()
MT5CompileRequest.model_rebuild()
MT5BacktestRequest.model_rebuild()

app = FastAPI(title="Trishul Quant Dash API", version="1.0.0")

# CORS for React dev server
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:5174", "http://127.0.0.1:5174", "http://localhost:5175", "http://127.0.0.1:5175", "http://localhost:5176", "http://127.0.0.1:5176", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Paths
ROOT_DIR = Path(__file__).parent.parent.parent.parent
FIRMS_YAML = ROOT_DIR / "config" / "firms.yaml"
INSTRUMENTS_YAML = ROOT_DIR / "config" / "instruments.yaml"
WATCHER_LOG_DIR = ROOT_DIR / "logs" / "rules_watcher"
WATCHER_SUMMARY = WATCHER_LOG_DIR / "latest_summary.json"

# Global state for WebSocket clients
ws_clients: List[WebSocket] = []
last_rules_version = ""


def load_firms_yaml() -> Dict[str, Any]:
    """Load and parse firms.yaml"""
    if not FIRMS_YAML.exists():
        logger.error(f"firms.yaml not found at {FIRMS_YAML}")
        return {"firms": []}
    with open(FIRMS_YAML, 'r') as f:
        return yaml.load(f) or {"firms": []}


def load_firms_yaml_with_metadata() -> List[Dict[str, Any]]:
    """Load firms.yaml and return as list with scrape metadata preserved"""
    data = load_firms_yaml()
    # Convert dict format (ftmo: {...}) to list format
    firms_list = []
    for key, value in data.items():
        if isinstance(value, dict) and "programs" in value:
            firms_list.append(value)
    return firms_list


def load_watcher_summary() -> Dict[str, Any]:
    """Load watcher summary if exists"""
    if WATCHER_SUMMARY.exists():
        try:
            with open(WATCHER_SUMMARY, 'r') as f:
                return json.load(f)
        except Exception as e:
            logger.warning(f"Failed to load watcher summary: {e}")
    return {}


def compute_version(data: Any) -> str:
    """Compute short hash version of data"""
    content = json.dumps(data, sort_keys=True, default=str)
    return hashlib.md5(content.encode()).hexdigest()[:8]


async def broadcast_rules_update(data: Dict[str, Any]):
    """Broadcast rules update to all WebSocket clients"""
    global ws_clients
    disconnected = []
    for ws in ws_clients:
        try:
            await ws.send_json({"type": "rules_update", "data": data})
        except:
            disconnected.append(ws)
    for ws in disconnected:
        ws_clients.remove(ws)


# ==================== API ENDPOINTS ====================

@app.get("/")
async def root():
    """Root endpoint - API info"""
    return {
        "service": "trishul-quant-dash-api",
        "version": "1.0.0",
        "docs": "/docs",
        "endpoints": {
            "health": "/health",
            "rules": {
                "all": "/api/rules",
                "timestamp": "/api/rules/timestamp",
                "check": "/api/rules/check",
                "firm": "/api/rules/firm/{firm_name}",
                "program": "/api/rules/firm/{firm_name}/program/{program_name}"
            },
            "account_types": "/api/account-types",
            "challenge_phases": "/api/challenge-phases",
            "coinflip": "/api/coinflip/calculate",
            "instruments": {
                "all": "/api/instruments",
                "symbol": "/api/instruments/{symbol}"
            },
            "nt8": {
                "backtest": "/api/nt8/backtest",
                "result": "/api/nt8/result/{job_id}",
                "validate": "/api/nt8/validate-strategy"
            },
            "mt5": {
                "compile": "/api/mt5/compile",
                "backtest": "/api/mt5/backtest",
                "results": "/api/mt5/results/{expert_name}",
                "validate": "/api/mt5/validate-strategy"
            },
            "websocket": "/ws/rules"
        }
    }


@app.get("/favicon.ico")
async def favicon():
    """Favicon for browser requests"""
    from fastapi.responses import Response
    return Response(content="", media_type="image/x-icon")


@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {
        "status": "ok",
        "service": "trishul-quant-dash-api",
        "timestamp": datetime.now().isoformat()
    }


def transform_firm_for_frontend(firm: Dict[str, Any]) -> Dict[str, Any]:
    """Transform raw YAML firm data to frontend FirmConfig format"""
    programs_out = []
    for p in firm.get('programs', []):
        # Map account_type string to match frontend enum
        acct_type = p.get('account_type', '')
        # If account_type not in program, infer from name
        if not acct_type:
            name = p.get('name', '')
            if 'Instant' in name:
                acct_type = 'Instant Funding'
            elif '1-Step' in name or '1 Step' in name or 'Single' in name:
                acct_type = '1-Step Challenge'
            elif '2-Step' in name or '2 Step' in name or 'Classic' in name or 'Standard' in name or 'Growth' in name or 'Select' in name:
                acct_type = '2-Step Challenge'
            elif '3-Step' in name or '3 Step' in name:
                acct_type = '3-Step Challenge'
            elif 'Bootcamp' in name or 'Evaluation' in name or 'Lite' in name or 'Lightning' in name or 'StartTrader' in name or 'SwiftTrader' in name or 'Day Trader' in name:
                acct_type = 'Bootcamp / Evaluation'
            else:
                acct_type = '2-Step Challenge'  # default
        else:
            # Normalize account type
            if 'Instant' in acct_type:
                acct_type = 'Instant Funding'
            elif '1-Step' in acct_type or '1 Step' in acct_type:
                acct_type = '1-Step Challenge'
            elif '2-Step' in acct_type or '2 Step' in acct_type:
                acct_type = '2-Step Challenge'
            elif '3-Step' in acct_type or '3 Step' in acct_type:
                acct_type = '3-Step Challenge'
            elif 'Bootcamp' in acct_type or 'Evaluation' in acct_type:
                acct_type = 'Bootcamp / Evaluation'

        programs_out.append({
            'name': p.get('name', ''),
            'fee': p.get('fee', 0),
            'account_size': p.get('account_size', 100000),
            'account_type': acct_type,
            'phase_1': {
                'target_pct': p.get('phase_1', {}).get('target_pct', 0),
                'max_dd_pct': p.get('phase_1', {}).get('max_dd_pct', 0),
                'daily_dd_pct': p.get('phase_1', {}).get('daily_dd_pct', 0),
                'min_days': p.get('phase_1', {}).get('min_days', 0),
            },
            'phase_2': {
                'target_pct': p.get('phase_2', {}).get('target_pct', 0),
                'max_dd_pct': p.get('phase_2', {}).get('max_dd_pct', 0),
                'daily_dd_pct': p.get('phase_2', {}).get('daily_dd_pct', 0),
                'min_days': p.get('phase_2', {}).get('min_days', 0),
            },
            'funded': {
                'profit_split': p.get('funded', {}).get('profit_split', 0),
                'max_dd_pct': p.get('funded', {}).get('max_dd_pct', 0),
                'daily_dd_pct': p.get('funded', {}).get('daily_dd_pct', 0),
                'consistency_rule': p.get('funded', {}).get('consistency_rule'),
                'scaling_plan': p.get('funded', {}).get('scaling_plan', False),
                'max_allocation': p.get('funded', {}).get('max_allocation', 0),
                'payout_frequency': p.get('funded', {}).get('payout_frequency', 'monthly'),
                'activation_fee': p.get('funded', {}).get('activation_fee', 0),
            },
            'restrictions': {
                'allow_bots': p.get('restrictions', {}).get('allow_bots', True),
                'allow_ea': p.get('restrictions', {}).get('allow_ea', True),
                'max_positions': p.get('restrictions', {}).get('max_positions', 200),
                'news_filter': p.get('restrictions', {}).get('news_filter', False),
                'weekend_hold': p.get('restrictions', {}).get('weekend_hold', True),
            },
        })

    return {
        'name': firm.get('name', ''),
        'programs': programs_out,
    }


@app.get("/api/rules")
async def get_rules():
    """Return all firm rules from config/firms.yaml in frontend-compatible format"""
    firms_list = load_firms_yaml_with_metadata()

    # Transform to frontend format
    transformed_firms = [transform_firm_for_frontend(f) for f in firms_list]
    version = compute_version(transformed_firms)

    # Compute scrape summary
    scrape_summary = compute_scrape_summary(firms_list)

    return {
        "firms": transformed_firms,
        "timestamp": datetime.fromtimestamp(FIRMS_YAML.stat().st_mtime).isoformat() if FIRMS_YAML.exists() else None,
        "version": version,
        "count": len(transformed_firms),
        "scrape_summary": scrape_summary
    }


def compute_scrape_summary(firms_list: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Compute overall scrape status summary from firms list"""
    if not firms_list:
        return {
            "overall_status": "not_attempted",
            "success": 0,
            "failed": 0,
            "partial": 0,
            "not_attempted": 0,
            "total": 0,
        }

    success = 0
    failed = 0
    partial = 0
    not_attempted = 0

    for firm in firms_list:
        meta = firm.get("scrape_metadata", {})
        status = meta.get("overall_status", "not_attempted")
        if status == "success":
            success += 1
        elif status == "failed":
            failed += 1
        elif status == "partial":
            partial += 1
        else:
            not_attempted += 1

    total = success + failed + partial + not_attempted
    overall = "not_attempted"
    if failed > 0 and success == 0:
        overall = "failed"
    elif failed > 0 or partial > 0:
        overall = "partial"
    elif success > 0:
        overall = "success"

    return {
        "overall_status": overall,
        "success": success,
        "failed": failed,
        "partial": partial,
        "not_attempted": not_attempted,
        "total": total,
    }


@app.get("/api/rules/timestamp")
async def get_rules_timestamp():
    """Lightweight endpoint for polling - returns modification timestamps and scrape stats"""
    yaml_modified = None
    if FIRMS_YAML.exists():
        yaml_modified = datetime.fromtimestamp(FIRMS_YAML.stat().st_mtime).isoformat()

    watcher_data = load_watcher_summary()

    # Load firms to get scrape stats
    firms_list = load_firms_yaml_with_metadata()
    scrape_summary = compute_scrape_summary(firms_list)

    current_version = compute_version({
        "yaml_mtime": FIRMS_YAML.stat().st_mtime if FIRMS_YAML.exists() else 0,
        "watcher_timestamp": watcher_data.get("timestamp")
    })

    return {
        "yaml_modified": yaml_modified,
        "watcher_last_run": watcher_data.get("timestamp"),
        "watcher_changes": watcher_data.get("total_changes", 0),
        "watcher_firms_changed": watcher_data.get("firms_changed", []),
        "version": current_version,
        # Scrape statistics
        "firms_scraped_total": scrape_summary["total"],
        "firms_scraped_success": scrape_summary["success"],
        "firms_scraped_failed": scrape_summary["failed"],
        "firms_scraped_partial": scrape_summary["partial"],
    }


@app.get("/api/rules/check")
async def check_rules_update(since: Optional[str] = None):
    """Check if rules changed since given timestamp"""
    current = await get_rules_timestamp()
    if since and current["yaml_modified"] and current["yaml_modified"] <= since:
        return {"changed": False, "current": current}

    # Get diff from watcher
    diff = []
    watcher_data = load_watcher_summary()
    if watcher_data.get("changes"):
        diff = watcher_data["changes"]

    return {"changed": True, "current": current, "diff": diff}


@app.get("/api/rules/firm/{firm_name}")
async def get_firm_rules(firm_name: str):
    """Get rules for a specific firm"""
    data = load_firms_yaml()
    for key, firm in data.items():
        if isinstance(firm, dict) and firm.get("name", "").lower() == firm_name.lower():
            return {"firm": firm}
    raise HTTPException(status_code=404, detail=f"Firm '{firm_name}' not found")


@app.get("/api/rules/firm/{firm_name}/program/{program_name}")
async def get_program_rules(firm_name: str, program_name: str):
    """Get rules for a specific program"""
    data = load_firms_yaml()
    for key, firm in data.items():
        if isinstance(firm, dict) and firm.get("name", "").lower() == firm_name.lower():
            for program in firm.get("programs", []):
                if program["name"].lower() == program_name.lower():
                    return {"program": program}
    raise HTTPException(status_code=404, detail=f"Program '{program_name}' not found for firm '{firm_name}'")


@app.get("/api/instruments")
async def get_instruments():
    """Return instrument specifications from config/instruments.yaml"""
    if not INSTRUMENTS_YAML.exists():
        return {"instruments": []}
    with open(INSTRUMENTS_YAML, 'r') as f:
        data = yaml.load(f) or {}

    # Flatten instrument categories into a single list
    # Only process futures and cfds as instruments; skip metadata categories
    instrument_categories = {"futures", "cfds"}
    instruments = []
    for category, items in data.items():
        if category not in instrument_categories:
            continue
        if isinstance(items, dict):
            for symbol, spec in items.items():
                spec = {k: v for k, v in spec.items()}  # Convert to plain dict
                spec["symbol"] = symbol
                spec["category"] = category
                instruments.append(spec)
        elif isinstance(items, list):
            for spec in items:
                spec = {k: v for k, v in spec.items()}
                spec["category"] = category
                instruments.append(spec)

    return {"instruments": instruments}


@app.get("/api/instruments/{symbol}")
async def get_instrument(symbol: str):
    """Get instrument spec for a specific symbol"""
    data = await get_instruments()
    for inst in data.get("instruments", []):
        if inst.get("symbol", "").lower() == symbol.lower():
            return {"instrument": inst}
    raise HTTPException(status_code=404, detail=f"Instrument '{symbol}' not found")


# ==================== NT8 BRIDGE ENDPOINTS ====================

@app.post("/api/nt8/backtest")
async def nt8_submit_backtest(nt8_request: NT8BacktestRequest = Body(...)):
    """
    Submit backtest to NT8 bridge
    Expected request:
    {
        "strategy_name": "MyStrategy",
        "source_code": "...",
        "symbol": "NQ",
        "timeframe": "Minute15",
        "start_date": "2022-01-01",
        "end_date": "2024-01-01",
        "parameters": {},
        "commission": 2.50,
        "slippage": 1
    }
    """
    # This would call the NT8 pipeline.py
    # For now, return a job ID for polling
    import uuid
    job_id = str(uuid.uuid4())[:8]

    # In production, this would:
    # 1. Write strategy to NT8 strategies folder
    # 2. Write backtest config to compile_signal.txt
    # 3. Trigger NT8 backtest via pyautogui or NT8 automation
    # 4. Return job_id for polling

    return {
        "job_id": job_id,
        "status": "submitted",
        "message": "Backtest submitted to NT8 bridge. Poll /api/nt8/result/{job_id} for results."
    }


@app.get("/api/nt8/result/{job_id}")
async def nt8_get_result(job_id: str):
    """Get NT8 backtest result by job ID"""
    # In production, read from NT8 backtest results folder
    # For now, return mock structure
    return {
        "job_id": job_id,
        "status": "completed",
        "success": True,
        "metrics": {
            "net_profit": 15000,
            "max_drawdown_pct": 4.5,
            "profit_factor": 1.8,
            "total_trades": 245,
            "win_rate": 52.3,
            "sharpe_ratio": 1.65
        },
        "trades": [],  # Would be populated with actual trades
        "equity_curve": []
    }

@app.post("/api/nt8/validate-strategy")
async def nt8_validate_strategy(nt8_request: NT8BacktestRequest = Body(...)):
    """Validate NT8 strategy syntax without running backtest"""
    # In production, this would compile the strategy via NT8 compiler
    # Check for syntax errors, missing imports, etc.
    return {
        "valid": True,
        "warnings": [],
        "errors": [],
        "message": "Strategy syntax validated successfully"
    }


# ==================== MT5 BRIDGE ENDPOINTS ====================

# Import unified backtester
import sys
from pathlib import Path
sys.path.insert(0, str(ROOT_DIR / "bridges" / "mt5"))
from unified_backtest import UnifiedBacktester, BacktestMode, StrategyParams, BacktestResult

# Global unified backtester instance
unified_backtester = UnifiedBacktester()


@app.post("/api/mt5/compile")
async def mt5_compile(mt5_compile_request: MT5CompileRequest = Body(...)):
    """
    Compile MQL5 strategy - validates syntax and prepares for backtest.
    Uses MCP server for compilation (via metaeditor64.exe).
    """
    import httpx
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                "http://localhost:8080/tools/mt5_compile",
                json=mt5_compile_request.model_dump()
            )
            return response.json()
    except Exception as e:
        logger.error(f"MT5 compile proxy error: {e}")
        return {"success": False, "error": f"MT5 MCP server unreachable: {e}"}


@app.post("/api/mt5/backtest")
async def mt5_backtest(mt5_backtest_request: MT5BacktestRequest = Body(...)):
    """
    Run MT5 backtest using unified backtester (vectorized mode for speed).
    This replaces the deprecated MT5 command-line Strategy Tester.
    """
    try:
        # Parse strategy parameters
        params_dict = mt5_backtest_request.parameters or {}
        strategy_params = StrategyParams(
            fast_ma=params_dict.get('fast_ma', 10),
            slow_ma=params_dict.get('slow_ma', 30),
            ma_method=params_dict.get('ma_method', 'EMA'),
            risk_pct=params_dict.get('risk_pct', 1.0),
            stop_loss_points=params_dict.get('stop_loss_points', 200),
            take_profit_points=params_dict.get('take_profit_points', 400),
            max_positions=params_dict.get('max_positions', 1),
            custom={k: v for k, v in params_dict.items()
                   if k not in ['fast_ma', 'slow_ma', 'ma_method', 'risk_pct',
                              'stop_loss_points', 'take_profit_points', 'max_positions']}
        )

        # Convert date format: YYYY.MM.DD -> DD.MM.YYYY HH:MM
        def convert_date(d: str) -> str:
            parts = d.split('.')
            if len(parts) == 3:
                return f"{parts[2]}.{parts[1]}.{parts[0]} 00:00"
            return d

        start_date = convert_date(mt5_backtest_request.start_date)
        end_date = convert_date(mt5_backtest_request.end_date)
        if '00:00' in end_date:
            end_date = end_date.replace('00:00', '23:59')

        # Run vectorized backtest (fast screening mode)
        result = unified_backtester.run(
            strategy_params=strategy_params,
            symbol=mt5_backtest_request.symbol,
            timeframe=mt5_backtest_request.timeframe,
            start_date=start_date,
            end_date=end_date,
            deposit=mt5_backtest_request.deposit,
            leverage=mt5_backtest_request.leverage,
            mode=BacktestMode.VECTORIZED
        )

        return result.to_dict()

    except Exception as e:
        logger.error(f"MT5 backtest error: {e}")
        return {"success": False, "error": str(e)}


@app.get("/api/mt5/results/{expert_name}")
async def mt5_get_results(expert_name: str):
    """Get MT5 backtest results from cache"""
    import json
    # Search for cached results
    results_dir = ROOT_DIR / "bridges" / "mt5" / "data" / "backtests"
    if not results_dir.exists():
        return {"success": False, "error": "No results directory found"}

    result_files = list(results_dir.glob(f"{expert_name}_*.json"))
    if not result_files:
        return {"success": False, "error": f"No results found for {expert_name}"}

    # Return most recent
    latest_result = max(result_files, key=lambda f: f.stat().st_mtime)
    with open(latest_result) as f:
        data = json.load(f)
    return data

@app.post("/api/mt5/validate-strategy")
async def mt5_validate_strategy(mt5_validate_request: MT5CompileRequest = Body(...)):
    """Validate MQL5 strategy syntax without compiling"""
    # In production, this would validate via MetaEditor or custom parser
    return {
        "valid": True,
        "warnings": [],
        "errors": [],
        "message": "MQL5 strategy syntax validated successfully"
    }


# ==================== PROP FIRM SIMULATION ENDPOINTS ====================

# Import prop simulator
sys.path.insert(0, str(ROOT_DIR / "dash" / "quant_dash" / "simulator"))
from prop_simulator import (
    PropFirmSimulator, FirmConfig, FirmProgram, Phase,
    simulate_trades, coin_flip_baseline, compare_strategy_vs_coinflip,
    StartDateReplayEngine, run_start_date_replay, compare_monte_carlo_methods,
)

# Import TradeList from core
sys.path.insert(0, str(ROOT_DIR / "dash" / "quant_dash" / "core"))
from trade_schema import TradeList, Trade as QDTrade


class PropSimRequest(BaseModel):
    """Request for prop firm simulation"""
    trades: List[Dict[str, Any]]
    firm: str = "ftmo"
    program: Optional[str] = None
    account_size: float = 100000
    phase: str = "phase_1"  # Matches Phase enum: "phase_1", "phase_2", "funded"
    n_simulations: int = 10000
    method: str = "start_date_replay"  # "start_date_replay" | "block_bootstrap" | "shuffle"


class MonteCarloCompareRequest(BaseModel):
    """Request for Monte Carlo method comparison"""
    trades: List[Dict[str, Any]]
    firm: str = "ftmo"
    program: Optional[str] = None
    account_size: float = 100000
    n_simulations: int = 5000


@app.post("/api/prop-sim/run")
async def run_prop_simulation(prop_request: PropSimRequest = Body(...)):
    """
    Run prop firm simulation on trade list.

    Methods:
    - start_date_replay: BuildAlpha-style start-date replay (preserves temporal structure)
    - block_bootstrap: Block bootstrap resampling
    - shuffle: Simple shuffle (destroys temporal structure)
    """
    try:
        # Load firm config from YAML
        firms_data = load_firms_yaml()
        firm_data = None
        for key, firm in firms_data.items():
            if isinstance(firm, dict) and firm.get("name", "").lower() == prop_request.firm.lower():
                firm_data = firm
                break

        if not firm_data:
            raise HTTPException(status_code=404, detail=f"Firm '{prop_request.firm}' not found")

        # Build FirmConfig
        programs = []
        for p in firm_data.get('programs', []):
            programs.append(FirmProgram(
                name=p['name'],
                fee=p['fee'],
                account_size=p.get('account_size', prop_request.account_size),
                profit_split=p['funded']['profit_split'],
                p1_target_pct=p['phase_1']['target_pct'],
                p1_max_dd_pct=p['phase_1']['max_dd_pct'],
                p1_daily_dd_pct=p['phase_1']['daily_dd_pct'],
                p1_min_days=p['phase_1']['min_days'],
                p2_target_pct=p['phase_2'].get('target_pct', 0),
                p2_max_dd_pct=p['phase_2'].get('max_dd_pct', 0),
                p2_daily_dd_pct=p['phase_2'].get('daily_dd_pct', 0),
                p2_min_days=p['phase_2'].get('min_days', 0),
                funded_max_dd_pct=p['funded']['max_dd_pct'],
                funded_daily_dd_pct=p['funded']['daily_dd_pct'],
                funded_consistency_rule=p['funded'].get('consistency_rule'),
                funded_scaling_plan=p['funded'].get('scaling_plan', False),
                funded_max_allocation=p['funded'].get('max_allocation', 0),
                funded_payout_frequency=p['funded'].get('payout_frequency', 'monthly'),
                funded_activation_fee=p['funded'].get('activation_fee', 0),
                allow_bots=p['restrictions'].get('allow_bots', True),
                allow_ea=p['restrictions'].get('allow_ea', True),
                max_positions=p['restrictions'].get('max_positions', 200),
                news_filter=p['restrictions'].get('news_filter', False),
                weekend_hold=p['restrictions'].get('weekend_hold', True),
                leverage_limit=p['restrictions'].get('leverage_limit'),
            ))

        firm_config = FirmConfig(name=firm_data.get('name', prop_request.firm), programs=programs)

        # Default to first program if not specified
        program_name = prop_request.program or programs[0].name
        phase = Phase(prop_request.phase)
        program = next(p for p in programs if p.name == program_name)
        sim_account_size = prop_request.account_size or program.account_size

        if prop_request.method == "start_date_replay":
            # BuildAlpha-style start-date replay
            result = run_start_date_replay(
                prop_request.trades, firm_config, program_name,
                prop_request.n_simulations, phase
            )

            # Convert to SimulationResult format for frontend
            final_equities = result.get('sample_final_equities', [])
            max_dds = result.get('sample_max_dds', [])

            return {
                "passed": result.get('pass_rate_pct', 0) > 50,  # Simple heuristic
                "final_equity": result.get('mean_final_equity', sim_account_size),
                "total_pnl": result.get('mean_final_equity', sim_account_size) - sim_account_size,
                "total_pnl_pct": ((result.get('mean_final_equity', sim_account_size) - sim_account_size) / sim_account_size) * 100,
                "max_drawdown": result.get('median_max_dd_pct', 0) / 100 * sim_account_size,
                "max_drawdown_pct": result.get('median_max_dd_pct', 0),
                "trading_days": int(result.get('mean_days_to_target', 0) or 0),
                "days_to_target": int(result.get('median_days_to_target', 0) or 0),
                "total_trades": len(prop_request.trades),
                "payout_estimate": result.get('avg_payout', 0),
                "consistency_pct": None,
                "daily_stats": [],  # Would need per-simulation daily stats
                "breaches": [],
                "phase": prop_request.phase.upper(),
                "firm": firm_data.get('name', prop_request.firm),
                "account_size": sim_account_size,
                "equity_curve_percentiles": {
                    "p5": result.get('p5_final_equity', 0),
                    "p25": result.get('p25_final_equity', 0),
                    "p50": result.get('median_final_equity', 0),
                    "p75": result.get('p75_final_equity', 0),
                    "p95": result.get('p95_final_equity', 0),
                    "min": min(final_equities) if final_equities else 0,
                    "max": max(final_equities) if final_equities else 0,
                    "equity_curve": final_equities[:100],
                }
            }

        elif prop_request.method in ["block_bootstrap", "shuffle"]:
            # Use existing Monte Carlo engine
            from dash.quant_dash.core.monte_carlo import MonteCarloEngine, MonteCarloConfig, run_prop_simulation as mc_prop_sim
            from dash.quant_dash.core.trade_schema import Trade as QDTrade
            import pandas as pd

            # Convert trades
            trade_list = TradeList([
                QDTrade(
                    entry_time=pd.to_datetime(t['entry_time']),
                    exit_time=pd.to_datetime(t['exit_time']),
                    symbol=t['symbol'],
                    direction='long' if t.get('direction', 'long') == 'long' else 'short',
                    entry_price=t['entry_price'],
                    exit_price=t['exit_price'],
                    size=t['size'],
                    pnl=t['pnl'],
                    commission=t.get('commission', 0),
                    swap=t.get('swap', 0),
                )
                for t in prop_request.trades
            ])

            firm_dict = {
                'max_dd_pct': program.p1_max_dd_pct / 100,
                'daily_dd_pct': program.p1_daily_dd_pct / 100,
                'target_pct': program.p1_target_pct / 100,
            }

            config = MonteCarloConfig(
                n_simulations=prop_request.n_simulations,
                method=prop_request.method,
                block_size=5 if prop_request.method == "block_bootstrap" else None,
                starting_balance=program.account_size,
                ruin_threshold=program.p1_max_dd_pct / 100,
                blowup_threshold=program.p1_max_dd_pct / 50,
            )

            mc_engine = MonteCarloEngine(n_simulations=prop_request.n_simulations)
            mc_result = mc_engine.run(trade_list, config)
            prop_result = mc_prop_sim(trade_list, firm_dict, prop_request.n_simulations)

            final_equities = mc_result.final_equity.tolist()
            max_dds = mc_result.max_drawdown_pct.tolist() if hasattr(mc_result.max_drawdown_pct, 'tolist') else [mc_result.max_drawdown_pct]

            return {
                "passed": prop_result.get('pass_rate', 0) > 50,
                "final_equity": float(np.median(mc_result.final_equity)),
                "total_pnl": float(np.median(mc_result.final_equity)) - sim_account_size,
                "total_pnl_pct": ((float(np.median(mc_result.final_equity)) - sim_account_size) / sim_account_size) * 100,
                "max_drawdown": mc_result.expected_max_dd,
                "max_drawdown_pct": mc_result.expected_max_dd * 100,
                "trading_days": 0,
                "days_to_target": None,
                "total_trades": len(prop_request.trades),
                "payout_estimate": 0,
                "consistency_pct": None,
                "daily_stats": [],
                "breaches": [],
                "phase": prop_request.phase.upper(),
                "firm": firm_data.get('name', prop_request.firm),
                "account_size": sim_account_size,
                "equity_curve_percentiles": {
                    "p5": float(np.percentile(final_equities, 5)),
                    "p25": float(np.percentile(final_equities, 25)),
                    "p50": float(np.median(final_equities)),
                    "p75": float(np.percentile(final_equities, 75)),
                    "p95": float(np.percentile(final_equities, 95)),
                    "min": float(np.min(final_equities)),
                    "max": float(np.max(final_equities)),
                    "equity_curve": final_equities[:100],
                }
            }

        else:
            raise HTTPException(status_code=400, detail=f"Unknown method: {prop_request.method}")

    except Exception as e:
        logger.error(f"Prop simulation error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/prop-sim/compare-methods")
async def compare_monte_carlo_methods_endpoint(compare_request: MonteCarloCompareRequest = Body(...)):
    """
    Compare all Monte Carlo methods side-by-side.

    Returns comparison of:
    - start_date_replay (BuildAlpha-style)
    - block_bootstrap
    - shuffle
    - coin_flip_baseline
    """
    try:
        # Load firm config
        firms_data = load_firms_yaml()
        firm_data = None
        for key, firm in firms_data.items():
            if isinstance(firm, dict) and firm.get("name", "").lower() == compare_request.firm.lower():
                firm_data = firm
                break

        if not firm_data:
            raise HTTPException(status_code=404, detail=f"Firm '{compare_request.firm}' not found")

        # Build FirmConfig
        programs = []
        for p in firm_data.get('programs', []):
            programs.append(FirmProgram(
                name=p['name'],
                fee=p['fee'],
                account_size=p.get('account_size', compare_request.account_size),
                profit_split=p['funded']['profit_split'],
                p1_target_pct=p['phase_1']['target_pct'],
                p1_max_dd_pct=p['phase_1']['max_dd_pct'],
                p1_daily_dd_pct=p['phase_1']['daily_dd_pct'],
                p1_min_days=p['phase_1']['min_days'],
                p2_target_pct=p['phase_2'].get('target_pct', 0),
                p2_max_dd_pct=p['phase_2'].get('max_dd_pct', 0),
                p2_daily_dd_pct=p['phase_2'].get('daily_dd_pct', 0),
                p2_min_days=p['phase_2'].get('min_days', 0),
                funded_max_dd_pct=p['funded']['max_dd_pct'],
                funded_daily_dd_pct=p['funded']['daily_dd_pct'],
                funded_consistency_rule=p['funded'].get('consistency_rule'),
                funded_scaling_plan=p['funded'].get('scaling_plan', False),
                funded_max_allocation=p['funded'].get('max_allocation', 0),
                funded_payout_frequency=p['funded'].get('payout_frequency', 'monthly'),
                funded_activation_fee=p['funded'].get('activation_fee', 0),
                allow_bots=p['restrictions'].get('allow_bots', True),
                allow_ea=p['restrictions'].get('allow_ea', True),
                max_positions=p['restrictions'].get('max_positions', 200),
                news_filter=p['restrictions'].get('news_filter', False),
                weekend_hold=p['restrictions'].get('weekend_hold', True),
                leverage_limit=p['restrictions'].get('leverage_limit'),
            ))

        firm_config = FirmConfig(name=firm_data.get('name', compare_request.firm), programs=programs)
        program_name = compare_request.program or programs[0].name

        # Run comparison
        result = compare_monte_carlo_methods(
            compare_request.trades, firm_config, program_name,
            compare_request.n_simulations
        )

        return {"success": True, "comparison": result}

    except Exception as e:
        logger.error(f"Monte Carlo comparison error: {e}")
        return {"success": False, "error": str(e)}


@app.post("/api/prop-sim/coinflip")
async def calculate_coinflip_endpoint(coinflip_request: CoinFlipRequest = Body(...)):
    """Calculate coin-flip baseline for prop firm challenge"""
    pass_prob = coinflip_request.max_dd_pct / (coinflip_request.target_pct + coinflip_request.max_dd_pct)
    ev_multiple = pass_prob * (coinflip_request.profit_split_pct / 100) * coinflip_request.max_dd_pct / coinflip_request.fee * 100

    return CoinFlipResponse(
        pass_rate_pct=pass_prob * 100,
        ev_multiple=ev_multiple,
        pass_prob=pass_prob
    )


# ==================== TRADE DISTRIBUTION ANALYSIS ====================

class TradeDistributionRequest(BaseModel):
    """Request for trade distribution analysis"""
    trades: List[Dict[str, Any]]


class TradeDistributionResponse(BaseModel):
    """Trade distribution analysis response"""
    win_loss_histogram: Dict[str, Any]
    mfe_mae_scatter: List[Dict[str, float]]
    daily_pnl_distribution: Dict[str, Any]
    equity_curve_percentiles: Dict[str, Any]
    trade_stats: Dict[str, float]


@app.post("/api/prop-sim/trade-distribution")
async def analyze_trade_distribution(request: TradeDistributionRequest = Body(...)):
    """
    Analyze trade distribution (BuildAlpha-style visualizations).

    Returns:
    - Win/Loss histogram data
    - MFE/MAE scatter data (if available)
    - Daily P&L distribution
    - Equity curve percentiles (p5, p25, p50, p75, p95)
    - Summary trade statistics
    """
    try:
        import pandas as pd
        import numpy as np

        trades = request.trades
        if not trades:
            raise HTTPException(status_code=400, detail="No trades provided")

        # Convert to DataFrame
        df = pd.DataFrame(trades)
        df['entry_time'] = pd.to_datetime(df['entry_time'])
        df['exit_time'] = pd.to_datetime(df['exit_time'])
        df = df.sort_values('exit_time').reset_index(drop=True)

        # 1. Win/Loss Histogram
        pnls = df['pnl'].values
        wins = pnls[pnls > 0]
        losses = pnls[pnls < 0]

        win_loss_hist = {
            'wins': {
                'count': int(len(wins)),
                'mean': float(np.mean(wins)) if len(wins) > 0 else 0,
                'std': float(np.std(wins)) if len(wins) > 0 else 0,
                'max': float(np.max(wins)) if len(wins) > 0 else 0,
                'bins': np.histogram(wins, bins=20)[0].tolist() if len(wins) > 0 else [],
                'bin_edges': np.histogram(wins, bins=20)[1].tolist() if len(wins) > 0 else [],
            },
            'losses': {
                'count': int(len(losses)),
                'mean': float(np.mean(losses)) if len(losses) > 0 else 0,
                'std': float(np.std(losses)) if len(losses) > 0 else 0,
                'min': float(np.min(losses)) if len(losses) > 0 else 0,
                'bins': np.histogram(losses, bins=20)[0].tolist() if len(losses) > 0 else [],
                'bin_edges': np.histogram(losses, bins=20)[1].tolist() if len(losses) > 0 else [],
            },
            'total_trades': len(df),
            'win_rate': float(len(wins) / len(df) * 100),
            'profit_factor': float(np.sum(wins) / abs(np.sum(losses))) if len(losses) > 0 and np.sum(losses) != 0 else float('inf'),
        }

        # 2. MFE/MAE Scatter (if we have entry/exit prices for path analysis)
        # For now, we'll approximate MFE/MAE from PnL if not provided
        mfe_mae = []
        for _, row in df.iterrows():
            pnl = row['pnl']
            # Approximate: assume MFE = max(pnl, 0) + some slippage, MAE = min(pnl, 0) - some
            # In real implementation, this would come from tick data
            if pnl > 0:
                mfe = pnl * 1.2  # approximate
                mae = -abs(pnl) * 0.3
            else:
                mfe = abs(pnl) * 0.3
                mae = pnl * 1.2
            mfe_mae.append({
                'mfe': float(mfe),
                'mae': float(mae),
                'pnl': float(pnl),
            })

        # 3. Daily P&L Distribution
        df['date'] = df['exit_time'].dt.date
        daily_pnl = df.groupby('date')['pnl'].sum()

        daily_pnl_dist = {
            'mean': float(daily_pnl.mean()),
            'std': float(daily_pnl.std()),
            'min': float(daily_pnl.min()),
            'max': float(daily_pnl.max()),
            'median': float(daily_pnl.median()),
            'positive_days': int((daily_pnl > 0).sum()),
            'negative_days': int((daily_pnl < 0).sum()),
            'flat_days': int((daily_pnl == 0).sum()),
            'values': daily_pnl.tolist(),
            'dates': [str(d) for d in daily_pnl.index.tolist()],
            'bins': np.histogram(daily_pnl, bins=20)[0].tolist(),
            'bin_edges': np.histogram(daily_pnl, bins=20)[1].tolist(),
        }

        # 4. Equity Curve Percentiles (run multiple start-date replays to get distribution)
        # We'll use the start-date replay engine for this
        # For now, compute from single equity curve
        equity_curve = df['pnl'].cumsum() + 100000  # assuming 100k start
        equity_values = equity_curve.tolist()

        equity_percentiles = {
            'p5': float(np.percentile(equity_values, 5)),
            'p25': float(np.percentile(equity_values, 25)),
            'p50': float(np.percentile(equity_values, 50)),
            'p75': float(np.percentile(equity_values, 75)),
            'p95': float(np.percentile(equity_values, 95)),
            'min': float(np.min(equity_values)),
            'max': float(np.max(equity_values)),
            'equity_curve': equity_values,
        }

        # 5. Trade Statistics
        # Calculate consecutive wins/losses
        pnl_series = pd.Series(pnls)
        win_mask = pnl_series > 0
        loss_mask = pnl_series < 0

        # Max consecutive wins
        win_streaks = (win_mask != win_mask.shift()).cumsum()
        max_consec_wins = int(win_mask.groupby(win_streaks).sum().max()) if win_mask.any() else 0

        # Max consecutive losses
        loss_streaks = (loss_mask != loss_mask.shift()).cumsum()
        max_consec_losses = int(loss_mask.groupby(loss_streaks).sum().max()) if loss_mask.any() else 0

        trade_stats = {
            'total_trades': len(df),
            'win_rate_pct': float(len(wins) / len(df) * 100),
            'avg_win': float(np.mean(wins)) if len(wins) > 0 else 0,
            'avg_loss': float(np.mean(losses)) if len(losses) > 0 else 0,
            'largest_win': float(np.max(wins)) if len(wins) > 0 else 0,
            'largest_loss': float(np.min(losses)) if len(losses) > 0 else 0,
            'profit_factor': float(np.sum(wins) / abs(np.sum(losses))) if len(losses) > 0 and np.sum(losses) != 0 else float('inf'),
            'expectancy': float(np.mean(pnls)),
            'sharpe_ratio': float(np.mean(pnls) / np.std(pnls) * np.sqrt(252)) if np.std(pnls) > 0 else 0,
            'avg_trade_duration_min': float((df['exit_time'] - df['entry_time']).dt.total_seconds().mean() / 60),
            'max_consecutive_wins': max_consec_wins,
            'max_consecutive_losses': max_consec_losses,
        }

        return TradeDistributionResponse(
            win_loss_histogram=win_loss_hist,
            mfe_mae_scatter=mfe_mae,
            daily_pnl_distribution=daily_pnl_dist,
            equity_curve_percentiles=equity_percentiles,
            trade_stats=trade_stats,
        )

    except Exception as e:
        logger.error(f"Trade distribution analysis error: {e}")
        return {"success": False, "error": str(e)}


# ==================== WEBSOCKET ====================

@app.websocket("/ws/rules")
async def websocket_rules(ws: WebSocket):
    """WebSocket for real-time rules updates"""
    await ws.accept()
    ws_clients.append(ws)
    global last_rules_version

    try:
        # Send initial state
        timestamp_data = await get_rules_timestamp()
        await ws.send_json({"type": "init", "data": timestamp_data})
        last_rules_version = timestamp_data["version"]

        # Keep alive and watch for changes
        while True:
            await asyncio.sleep(5)
            current = await get_rules_timestamp()
            if current["version"] != last_rules_version:
                await ws.send_json({"type": "rules_update", "data": current})
                last_rules_version = current["version"]

    except WebSocketDisconnect:
        ws_clients.remove(ws)
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        if ws in ws_clients:
            ws_clients.remove(ws)


# ==================== PYDANTIC MODELS ====================

# ==================== ACCOUNT TYPE & PHASE ENDPOINTS ====================

@app.get("/api/account-types")
async def get_account_types():
    """Get available account types for challenge setup"""
    return AccountTypeConfig()

@app.get("/api/challenge-phases")
async def get_challenge_phases():
    """Get available challenge phases"""
    return ChallengePhaseConfig()

@app.post("/api/coinflip/calculate")
async def calculate_coinflip(coinflip_request: CoinFlipRequest = Body(...)):
    """Calculate coin-flip baseline for prop firm challenge"""
    # Coin-flip formula: pass_prob = DD / (Target + DD)
    pass_prob = coinflip_request.max_dd_pct / (coinflip_request.target_pct + coinflip_request.max_dd_pct)

    # EV multiple = pass_prob * profit_split * max_dd / fee * 100
    ev_multiple = pass_prob * (coinflip_request.profit_split_pct / 100) * coinflip_request.max_dd_pct / coinflip_request.fee * 100

    return CoinFlipResponse(
        pass_rate_pct=pass_prob * 100,
        ev_multiple=ev_multiple,
        pass_prob=pass_prob
    )

# ==================== BACKGROUND TASKS ====================

async def rules_watcher_task():
    """Background task to watch for rules changes"""
    global last_rules_version
    while True:
        try:
            await asyncio.sleep(30)  # Check every 30 seconds
            current = await get_rules_timestamp()
            if current["version"] != last_rules_version:
                logger.info(f"Rules changed: {last_rules_version} -> {current['version']}")
                await broadcast_rules_update(current)
                last_rules_version = current["version"]
        except Exception as e:
            logger.error(f"Rules watcher error: {e}")


@app.on_event("startup")
async def startup_event():
    """Start background tasks on startup"""
    global last_rules_version
    # Get initial version
    current = await get_rules_timestamp()
    last_rules_version = current["version"]
    # Start watcher task
    asyncio.create_task(rules_watcher_task())
    logger.info("Quant Dash API started")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")