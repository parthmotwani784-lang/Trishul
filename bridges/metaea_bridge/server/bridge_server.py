"""
MetaEABridge gRPC Server — Thin bridge for MT5-only prop firms.

Connects the Meta EA (MQL5, running on MT5 terminals at prop firms) to the
Quant Dash pipeline: signal routing, risk enforcement, live trade capture.

Architecture:
┌──────────────┐   gRPC :50051   ┌──────────────────┐    imports    ┌──────────────┐
│   Meta EA    │────────────────▶│  bridge_server   │──────────────▶│  Quant Dash  │
│  (MQL5/MT5)  │◀────────────────│  (this module)   │               │  core modules│
└──────────────┘                 └──────────────────┘               └──────────────┘

Responsibilities (bridge stays THIN — rules live in Quant Dash + EA):
  1. Registry      — Meta EA instances, strategies, accounts
  2. Signal routing — persist route decisions, log every signal
  3. Trade capture — write closed trades as unified TradeList JSON (data/live/)
  4. Risk queries  — firm rules served from config/firms.yaml (source of truth)
  5. Health/alerts — streaming for the dashboard and Loop 1 (audit agent)

Usage:
    python bridge_server.py --config config.yaml
    python bridge_server.py --port 50051 --regen-proto
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import struct
import sys
import time
from collections import defaultdict, deque
from concurrent import futures
from dataclasses import dataclass, field
from datetime import datetime, timezone, date
from pathlib import Path

# ---------------------------------------------------------------------------
# Repo root on sys.path so dash.* imports resolve when run from anywhere
# ---------------------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import grpc  # type: ignore

import metaea_bridge_pb2 as pb
import metaea_bridge_pb2_grpc as pb_grpc

from dash.quant_dash.core.trade_schema import Trade, TradeList

# ---------------------------------------------------------------------------
# Logging (structured JSON per CLAUDE.md coding standards)
# ---------------------------------------------------------------------------
LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload)


handler = logging.FileHandler(LOG_DIR / "metaea_bridge.log", encoding="utf-8")
handler.setFormatter(JsonFormatter())
console = logging.StreamHandler()
console.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))

logger = logging.getLogger("metaea_bridge")
logger.setLevel(logging.INFO)
logger.addHandler(handler)
logger.addHandler(console)
logger.propagate = False


# ---------------------------------------------------------------------------
# In-memory state
# ---------------------------------------------------------------------------
@dataclass
class StrategyEntry:
    requirements: object          # pb.StrategyRequirements
    instance_id: str = ""
    registered_at: float = 0.0


@dataclass
class AccountEntry:
    account: object               # pb.AccountInfo
    instance_id: str = ""
    registered_at: float = 0.0


@dataclass
class BridgeState:
    strategies: dict[str, StrategyEntry] = field(default_factory=dict)
    accounts: dict[int, AccountEntry] = field(default_factory=dict)
    # strategy -> account assignment (mirrors EA-side router for observability)
    assignments: dict[str, int] = field(default_factory=dict)
    # strategy pair (sorted) -> DD correlation
    dd_correlations: dict[tuple[str, str], float] = field(default_factory=dict)
    # per-account daily pnl for portfolio checks
    daily_pnl: dict[int, float] = field(default_factory=dict)
    peak_equity: dict[int, float] = field(default_factory=dict)
    alert_queue: deque = field(default_factory=deque)
    alert_subscribers: list = field(default_factory=list)
    signals_routed: int = 0
    trades_recorded: int = 0
    started_at: float = field(default_factory=time.time)


# ---------------------------------------------------------------------------
# Firm rules loader — config/firms.yaml is the single source of truth
# ---------------------------------------------------------------------------
class FirmRules:
    """Loads firm rules from config/firms.yaml and answers GetFirmRules."""

    def __init__(self, firms_yaml_path: Path):
        self.path = firms_yaml_path
        self._rules: dict = {}
        self.reload()

    def reload(self) -> None:
        if not self.path.exists():
            logger.warning("firms.yaml not found at %s — firm rules empty", self.path)
            self._rules = {}
            return
        import ruamel.yaml as yaml
        with open(self.path, encoding="utf-8") as f:
            data = yaml.YAML(typ="safe").load(f) or {}
        # YAML is keyed by display name; normalize to lowercase keys
        self._rules = {str(k).lower(): v for k, v in data.items()}
        logger.info("Loaded %d firms from %s", len(self._rules), self.path)

    def get(self, firm_key: str, program_name: str, phase: str) -> dict:
        """Return flat rule dict for firm/program/phase, with sane defaults."""
        firm = self._rules.get((firm_key or "").lower(), {})
        programs = firm.get("programs", []) or []
        prog = next(
            (p for p in programs if str(p.get("name", "")).lower() == (program_name or "").lower()),
            programs[0] if programs else {},
        )
        phase_map = {
            "phase_1": "phase_1",
            "phase_2": "phase_2",
            "funded": "funded",
        }
        key = phase_map.get((phase or "phase_1").lower(), "phase_1")
        phase_rules = prog.get(key, {}) or {}

        daily_dd = phase_rules.get("daily_dd_pct")
        max_dd = phase_rules.get("max_dd_pct")
        if key == "funded":
            # funded block may carry its own dd fields; fall back to phase_1
            funded = prog.get("funded", {}) or {}
            daily_dd = daily_dd or funded.get("daily_dd_pct") or (prog.get("phase_1", {}) or {}).get("daily_dd_pct")
            max_dd = max_dd or funded.get("max_dd_pct") or (prog.get("phase_1", {}) or {}).get("max_dd_pct")

        restrictions = prog.get("restrictions", {}) or {}
        return {
            "daily_dd_limit": float(daily_dd or 0.0) / 100.0,   # yaml stores 5 (%)
            "max_dd_limit": float(max_dd or 0.0) / 100.0,
            "profit_target": float(phase_rules.get("target_pct", 0.0) or 0.0) / 100.0,
            "min_trading_days": int(phase_rules.get("min_days", 0) or 0),
            "max_positions": int(restrictions.get("max_positions", 200) or 200),
            "news_filter": bool(restrictions.get("news_filter", False)),
            "weekend_hold": bool(restrictions.get("weekend_hold", True)),
            "profit_split": float((prog.get("funded", {}) or {}).get("profit_split", 80) or 80) / 100.0,
        }


# ---------------------------------------------------------------------------
# Live trade writer — unified TradeList JSON (consumed by Loop 1 audit agent)
# ---------------------------------------------------------------------------
class LiveTradeWriter:
    """Writes closed trades to data/live/{strategy}/{date}.json as TradeList."""

    def __init__(self, live_root: Path):
        self.root = live_root
        self.root.mkdir(parents=True, exist_ok=True)

    def write(self, strategy: str, trade: Trade) -> Path:
        day_dir = self.root / strategy
        day_dir.mkdir(parents=True, exist_ok=True)
        fname = day_dir / f"{date.today().isoformat()}.json"

        existing: list[Trade] = []
        if fname.exists():
            try:
                import json
                with open(fname) as f:
                    data = json.load(f)
                logger.info("LiveTradeWriter: read existing file %s, data length=%d", fname, len(data))
                tl = TradeList.from_prop_simulator_format(data)
                existing = list(tl.trades)
                logger.info("LiveTradeWriter: parsed %d existing trades", len(existing))
            except Exception as e:
                logger.warning("Could not parse existing %s — starting fresh: %s", fname, e)

        existing.append(trade)
        logger.info("LiveTradeWriter: writing %d trades to %s", len(existing), fname)
        TradeList(trades=existing).to_json(fname)
        return fname


# ---------------------------------------------------------------------------
# gRPC Servicer
# ---------------------------------------------------------------------------
class MetaEABridgeServicer(pb_grpc.MetaEABridgeServicer):
    def __init__(
        self,
        state: BridgeState,
        firm_rules: FirmRules,
        live_writer: LiveTradeWriter,
        config: dict,
    ):
        self.state = state
        self.firm_rules = firm_rules
        self.live_writer = live_writer
        self.config = config
        self.alert_cfg = config.get("alerts", {})

    # -- helpers ------------------------------------------------------------
    def _queue_alert(self, severity: int, strategy: str, metric: str,
                     message: str, current: float = 0.0, threshold: float = 0.0) -> None:
        alert = pb.Alert(
            severity=severity,
            strategy_name=strategy,
            metric=metric,
            message=message,
            current_value=current,
            threshold=threshold,
            timestamp=int(time.time()),
        )
        self.state.alert_queue.append(alert)
        logger.info("ALERT [%s] %s: %s", pb.AlertSeverity.Name(severity) if severity in pb.AlertSeverity.values() else severity, metric, message)

    def _check_portfolio_limits(self, account_id: int, equity: float) -> None:
        max_dd = float(self.alert_cfg.get("max_portfolio_dd_pct", 0.10))
        peak = self.state.peak_equity.get(account_id, equity)
        if equity > peak:
            self.state.peak_equity[account_id] = equity
            peak = equity
        if peak > 0:
            dd = (peak - equity) / peak
            if dd >= max_dd:
                self._queue_alert(pb.ALERT_CRITICAL, "", "Portfolio DD",
                                  f"Account {account_id} DD {dd:.1%} >= {max_dd:.0%}",
                                  dd, max_dd)

    # -- Registration --------------------------------------------------------
    def RegisterStrategy(self, request, context):
        req = request.requirements
        name = req.name
        if not name:
            return pb.RegisterStrategyResponse(success=False, message="requirements.name required")
        self.state.strategies[name] = StrategyEntry(
            requirements=req,
            instance_id=request.meta_ea_instance_id,
            registered_at=time.time(),
        )
        logger.info("Registered strategy %s (instance=%s)", name, request.meta_ea_instance_id)
        return pb.RegisterStrategyResponse(success=True, message=f"Registered {name}", strategy_id=name)

    def RegisterAccount(self, request, context):
        acc = request.account
        if acc.account_id == 0:
            return pb.RegisterAccountResponse(success=False, message="account_id required")
        self.state.accounts[acc.account_id] = AccountEntry(
            account=acc,
            instance_id=request.meta_ea_instance_id,
            registered_at=time.time(),
        )
        self.state.peak_equity.setdefault(acc.account_id, acc.equity or acc.balance)
        self.state.daily_pnl.setdefault(acc.account_id, 0.0)
        logger.info("Registered account %s (%s %s %s)", acc.account_id, acc.firm_key,
                    acc.program_name, acc.phase)
        return pb.RegisterAccountResponse(success=True, message=f"Registered account {acc.account_id}")

    # -- Signal routing ------------------------------------------------------
    def RouteSignal(self, request, context):
        signal = request.signal
        strategy = request.strategy_name

        # Simple passthrough router: reuse EA-assigned account, else first active.
        account_id = request.account_id
        decision = pb.RoutingDecision(routed=False, reason="")
        if account_id == 0:
            active = [a for a in self.state.accounts.values() if a.account.is_active]
            if active:
                account_id = active[0].account.account_id

        if account_id in self.state.accounts:
            acc = self.state.accounts[account_id].account
            decision.routed = True
            decision.account_id = account_id
            decision.reason = "Bridge routed"
            decision.confidence = 1.0
            decision.firm_key = acc.firm_key
            decision.program_name = acc.program_name
            decision.phase = acc.phase
            self.state.assignments[strategy] = account_id
            self.state.signals_routed += 1
        else:
            decision.reason = "No active account registered with bridge"

        logger.info("RouteSignal %s %s vol=%.2f -> account=%s (%s)",
                    strategy, pb.SignalType.Name(signal.type) if signal.type in pb.SignalType.values() else signal.type,
                    signal.volume, decision.account_id, decision.reason)
        return pb.RouteSignalResponse(decision=decision)

    def ReportTrade(self, request, context):
        trade = request.trade
        strategy = request.strategy_name or f"magic_{trade.magic}"
        account_id = request.account_id

        pnl = trade.profit + trade.commission + trade.swap
        self.state.daily_pnl[account_id] = self.state.daily_pnl.get(account_id, 0.0) + pnl
        self.state.trades_recorded += 1

        try:
            t = Trade(
                entry_time=datetime.fromtimestamp(trade.time_open or time.time(), tz=timezone.utc).replace(tzinfo=None),
                exit_time=datetime.fromtimestamp(trade.time_close or time.time(), tz=timezone.utc).replace(tzinfo=None),
                symbol=trade.symbol,
                direction="long" if trade.type == 0 else "short",
                entry_price=trade.price_open,
                exit_price=trade.price_close,
                size=trade.volume,
                pnl=pnl,
                commission=trade.commission,
                swap=trade.swap,
                strategy=strategy,
                ticket=str(trade.ticket),
                tags=[],
            )
            logger.info("ReportTrade: created Trade strategy=%s ticket=%s symbol=%s", t.strategy, t.ticket, t.symbol)
            path = self.live_writer.write(strategy, t)
            logger.info("Trade recorded %s %s pnl=%.2f -> %s", strategy, trade.symbol, pnl, path)
        except Exception as exc:
            logger.error("Failed to persist trade: %s", exc)
            return pb.ReportTradeResponse(success=False, message=str(exc))

        # Get equity from registered account (EA updates equity via CheckRisk calls)
        entry = self.state.accounts.get(account_id)
        equity = entry.account.equity if entry else 0.0
        self._check_portfolio_limits(account_id, equity)
        return pb.ReportTradeResponse(success=True, message="Recorded")

    # -- Risk ----------------------------------------------------------------
    def CheckRisk(self, request, context):
        account_id = request.account_id
        entry = self.state.accounts.get(account_id)
        result = pb.RiskCheckResult(allowed=True)

        if entry is None:
            result.allowed = False
            result.reason = "Account not registered with bridge"
            return pb.CheckRiskResponse(result=result)

        acc = entry.account
        rules = self.firm_rules.get(acc.firm_key, acc.program_name, acc.phase)

        # Daily loss vs firm limit
        daily_pnl = self.state.daily_pnl.get(account_id, 0.0)
        daily_limit = rules["daily_dd_limit"]
        if daily_limit > 0 and daily_pnl < 0 and request.account_balance > 0:
            daily_dd = abs(daily_pnl) / request.account_balance
            if daily_dd >= daily_limit:
                result.allowed = False
                result.reason = f"Daily DD {daily_dd:.2%} >= firm limit {daily_limit:.2%}"
                result.kill_switch = True
                self._queue_alert(pb.ALERT_CRITICAL, request.strategy_name, "Daily DD", result.reason, daily_dd, daily_limit)
                return pb.CheckRiskResponse(result=result)

        # Portfolio DD
        equity = request.account_equity
        peak = self.state.peak_equity.get(account_id, equity)
        if equity > peak:
            self.state.peak_equity[account_id] = peak = equity
        max_dd_limit = rules["max_dd_limit"]
        if max_dd_limit > 0 and peak > 0:
            dd = (peak - equity) / peak
            if dd >= max_dd_limit:
                result.allowed = False
                result.reason = f"Max DD {dd:.2%} >= firm limit {max_dd_limit:.2%}"
                result.kill_switch = True
                self._queue_alert(pb.ALERT_CRITICAL, request.strategy_name, "Max DD", result.reason, dd, max_dd_limit)
                return pb.CheckRiskResponse(result=result)

        # Sizing suggestion (fixed-fractional from signal risk)
        sig = request.signal
        if sig and sig.sl > 0 and sig.price > 0 and request.account_equity > 0:
            risk_amount = request.account_equity * (sig.risk_pct if sig.risk_pct > 0 else 0.005)
            sl_distance = abs(sig.price - sig.sl)
            if sl_distance > 0:
                result.suggested_volume = max(0.01, risk_amount / (sl_distance * 1.0))
                result.max_volume = result.suggested_volume

        return pb.CheckRiskResponse(result=result)

    def CheckKillConditions(self, request, context):
        # Portfolio-level kill decisions live in the EA (fast path); the bridge
        # re-checks daily loss so a dead EA connection can't hide a breach.
        account_id = request.account_id
        entry = self.state.accounts.get(account_id)
        if entry is None:
            return pb.CheckKillResponse(killed=False, reason="unknown account")

        rules = self.firm_rules.get(entry.account.firm_key, entry.account.program_name, entry.account.phase)
        daily_pnl = self.state.daily_pnl.get(account_id, 0.0)
        daily_limit = rules["daily_dd_limit"]
        if daily_limit > 0 and request.account_balance > 0 and daily_pnl < 0:
            if abs(daily_pnl) / request.account_balance >= daily_limit:
                self._queue_alert(pb.ALERT_CRITICAL, request.strategy_name, "Kill (daily DD)",
                                  f"account {account_id} daily loss breach")
                return pb.CheckKillResponse(killed=True, reason="Daily DD breach")
        return pb.CheckKillResponse(killed=False, reason="OK")

    # -- Health / streaming ---------------------------------------------------
    def GetHealth(self, request, context):
        active_strats = sum(1 for s in self.state.strategies.values()
                            if s.requirements and s.requirements.name)
        portfolio_dd = 0.0
        for acc_id, peak in self.state.peak_equity.items():
            entry = self.state.accounts.get(acc_id)
            if entry and peak > 0:
                dd = (peak - entry.account.equity) / peak
                portfolio_dd = max(portfolio_dd, dd)
        daily = sum(self.state.daily_pnl.values())
        return pb.HealthStatus(
            connected=True,
            status="running",
            timestamp=int(time.time()),
            active_strategies=active_strats,
            total_strategies=len(self.state.strategies),
            active_accounts=sum(1 for a in self.state.accounts.values() if a.account.is_active),
            portfolio_dd_pct=portfolio_dd,
            daily_pnl_pct=daily,
        )

    def SubscribeAlerts(self, request, context):
        min_sev = request.min_severity or pb.ALERT_INFO
        # Replay recent alerts, then stream live ones.
        for alert in list(self.state.alert_queue)[-50:]:
            if alert.severity >= min_sev:
                yield alert
        seen = len(self.state.alert_queue)
        while context.is_active():
            current = list(self.state.alert_queue)
            while seen < len(current):
                alert = current[seen]
                seen += 1
                if alert.severity >= min_sev:
                    yield alert
            time.sleep(0.5)

    def SubscribeEquity(self, request, context):
        while context.is_active():
            now = int(time.time())
            for acc_id in (request.account_ids or list(self.state.accounts.keys())):
                entry = self.state.accounts.get(acc_id)
                if not entry:
                    continue
                acc = entry.account
                peak = self.state.peak_equity.get(acc_id, acc.equity)
                dd = (peak - acc.equity) / peak if peak > 0 else 0.0
                yield pb.AccountEquityUpdate(
                    account_id=acc_id, equity=acc.equity, balance=acc.balance,
                    dd_pct=dd, timestamp=now,
                )
            time.sleep(5.0)

    # -- Config ---------------------------------------------------------------
    def GetFirmRules(self, request, context):
        rules = self.firm_rules.get(request.firm_key, request.program_name, request.phase)
        return pb.GetFirmRulesResponse(**rules)

    def UpdateStrategyRequirements(self, request, context):
        name = request.requirements.name
        if not name:
            return pb.UpdateStrategyRequirementsResponse(success=False, message="name required")
        entry = self.state.strategies.get(name)
        if entry:
            entry.requirements.CopyFrom(request.requirements)
        else:
            self.state.strategies[name] = StrategyEntry(
                requirements=request.requirements, registered_at=time.time())
        logger.info("Updated requirements for %s (from Quant Dash)", name)
        return pb.UpdateStrategyRequirementsResponse(success=True, message="updated")

    def SetDDCorrelation(self, request, context):
        key = tuple(sorted((request.strategy1, request.strategy2)))
        self.state.dd_correlations[key] = request.correlation
        logger.info("DD corr %s <-> %s = %.3f", request.strategy1, request.strategy2, request.correlation)
        return pb.SetDDCorrelationResponse(success=True, message="set")

    # -- Shutdown ---------------------------------------------------------------
    def Shutdown(self, request, context):
        logger.info("Shutdown requested by %s", request.meta_ea_instance_id)
        return pb.ShutdownResponse(success=True, message="acknowledged")


# ---------------------------------------------------------------------------
# Config loader
# ---------------------------------------------------------------------------
def load_config(path: str | None) -> dict:
    base = {
        "server": {"host": "0.0.0.0", "port": 50051, "max_workers": 10},
        "alerts": {
            "max_portfolio_dd_pct": 0.10,
            "max_daily_loss_pct": 0.03,
            "max_strategy_dd_pct": 0.15,
        },
        "live_trades_dir": str(REPO_ROOT / "data" / "live"),
    }
    if path and Path(path).exists():
        import ruamel.yaml as yaml
        with open(path, encoding="utf-8") as f:
            user = yaml.YAML(typ="safe").load(f) or {}
        for k, v in user.items():
            if isinstance(v, dict) and isinstance(base.get(k), dict):
                base[k].update(v)
            else:
                base[k] = v
    return base


def serve(config_path: str | None = None, port_override: int | None = None,
          regen_proto: bool = False) -> None:
    if regen_proto:
        regenerate_proto()
        return

    config = load_config(config_path)
    host = config["server"].get("host", "0.0.0.0")
    port = port_override or int(config["server"].get("port", 50051))

    repo_root = REPO_ROOT
    firm_rules = FirmRules(repo_root / "config" / "firms.yaml")
    live_writer = LiveTradeWriter(Path(config["live_trades_dir"]))
    state = BridgeState()
    servicer = MetaEABridgeServicer(state, firm_rules, live_writer, config)

    server = grpc.server(
        futures.ThreadPoolExecutor(max_workers=int(config["server"].get("max_workers", 10))),
        options=[
            ("grpc.max_message_length", 16 * 1024 * 1024),
            ("grpc.max_receive_message_length", 16 * 1024 * 1024),
        ],
    )
    pb_grpc.add_MetaEABridgeServicer_to_server(servicer, server)
    bound = server.add_insecure_port(f"{host}:{port}")
    if bound == 0:
        logger.error("Failed to bind %s:%s", host, port)
        sys.exit(1)
    server.start()
    logger.info("MetaEABridge gRPC server listening on %s:%s", host, port)
    try:
        server.wait_for_termination()
    except KeyboardInterrupt:
        logger.info("Shutting down bridge server")
        server.stop(grace=2)


# ---------------------------------------------------------------------------
# Proto regeneration helper
# ---------------------------------------------------------------------------
def regenerate_proto() -> None:
    proto_dir = Path(__file__).resolve().parent.parent / "proto"
    cmd = [
        sys.executable, "-m", "grpc_tools.protoc",
        f"--proto_path={proto_dir}",
        f"--python_out={proto_dir}",
        f"--grpc_python_out={proto_dir}",
        str(proto_dir / "metaea_bridge.proto"),
    ]
    import subprocess
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        logger.error("protoc failed: %s", result.stderr)
        sys.exit(1)
    logger.info("Generated protobuf stubs in %s", proto_dir)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="MetaEABridge gRPC server")
    parser.add_argument("--config", default=str(Path(__file__).resolve().parent / "config.yaml"))
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--regen-proto", action="store_true", help="Regenerate protobuf stubs and exit")
    args = parser.parse_args()
    serve(args.config, args.port, args.regen_proto)
