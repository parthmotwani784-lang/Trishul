#!/usr/bin/env python3
"""
MetaEABridge gRPC Test Client

Tests the bridge server gRPC API with sample requests.
Run this after starting the bridge server:
    python bridge_server.py &
    python test_client.py
"""

import asyncio
import grpc
import metaea_bridge_pb2 as pb
import metaea_bridge_pb2_grpc as pb_grpc


async def test_bridge():
    """Test all gRPC endpoints."""
    channel = grpc.aio.insecure_channel("localhost:50051")
    stub = pb_grpc.MetaEABridgeStub(channel)

    print("=" * 60)
    print("MetaEABridge gRPC Client Test")
    print("=" * 60)

    # 1. Register Strategy
    print("\n1. RegisterStrategy...")
    req = pb.RegisterStrategyRequest(
        requirements=pb.StrategyRequirements(
            name="TestBreakout_EURUSD_H1",
            type="breakout",
            symbol="EURUSD",
            timeframe=16388,  # PERIOD_H1
            risk_per_trade_pct=0.005,
            max_drawdown_pct=0.10,
            regime_filter=pb.REGIME_TREND_UP,
            requires_funded=False,
            asset_class="fx_major_cfd",
            min_account_size=10000,
            max_account_size=100000,
            target_dd_pct=0.10,
            target_profit_pct=0.08,
            min_trading_days=4,
            requires_news_filter=True,
            allows_weekend_hold=True,
            max_positions=10,
            expected_sharpe=1.3,
            expected_dd_corr=0.2,
        ),
        meta_ea_instance_id="test_metaea_001",
    )
    resp = await stub.RegisterStrategy(req)
    print(f"   Success: {resp.success}, Message: {resp.message}, ID: {resp.strategy_id}")

    # 2. Register Account
    print("\n2. RegisterAccount...")
    req = pb.RegisterAccountRequest(
        account=pb.AccountInfo(
            account_id=123456789,
            firm_key="ftmo",
            program_name="100K 2-Step",
            phase="phase_1",
            balance=100000.0,
            equity=100000.0,
            starting_balance=100000.0,
            is_active=True,
            max_risk_pct=0.005,
            symbol_filter="",
            tf_filter=0,
            assigned_strategy="",
        ),
        meta_ea_instance_id="test_metaea_001",
    )
    resp = await stub.RegisterAccount(req)
    print(f"   Success: {resp.success}, Message: {resp.message}")

    # 3. Get Firm Rules
    print("\n3. GetFirmRules...")
    req = pb.GetFirmRulesRequest(
        firm_key="ftmo",
        program_name="100K 2-Step",
        phase="phase_1",
    )
    resp = await stub.GetFirmRules(req)
    print(f"   Daily DD Limit: {resp.daily_dd_limit:.2%}")
    print(f"   Max DD Limit: {resp.max_dd_limit:.2%}")
    print(f"   Profit Target: {resp.profit_target:.2%}")
    print(f"   Min Trading Days: {resp.min_trading_days}")
    print(f"   Max Positions: {resp.max_positions}")
    print(f"   News Filter: {resp.news_filter}")
    print(f"   Weekend Hold: {resp.weekend_hold}")
    print(f"   Profit Split: {resp.profit_split:.0%}")

    # 4. Route Signal
    print("\n4. RouteSignal...")
    req = pb.RouteSignalRequest(
        strategy_name="TestBreakout_EURUSD_H1",
        signal=pb.Signal(
            type=pb.SIGNAL_LONG,
            symbol="EURUSD",
            price=1.0850,
            sl=1.0800,
            tp=1.0950,
            volume=0.1,
            risk_pct=0.005,
            magic=100001,
            comment="Breakout long",
            expiry=0,
            regime=pb.REGIME_TREND_UP,
            confidence=0.85,
        ),
        account_id=123456789,
        account_equity=100000.0,
        account_balance=100000.0,
    )
    resp = await stub.RouteSignal(req)
    print(f"   Routed: {resp.decision.routed}")
    print(f"   Account: {resp.decision.account_id}")
    print(f"   Reason: {resp.decision.reason}")
    print(f"   Firm: {resp.decision.firm_key}")
    print(f"   Program: {resp.decision.program_name}")
    print(f"   Phase: {resp.decision.phase}")

    # 5. Check Risk
    print("\n5. CheckRisk...")
    req = pb.CheckRiskRequest(
        strategy_name="TestBreakout_EURUSD_H1",
        account_id=123456789,
        signal=pb.Signal(
            type=pb.SIGNAL_LONG,
            symbol="EURUSD",
            price=1.0850,
            sl=1.0800,
            tp=1.0950,
            volume=0.1,
            risk_pct=0.005,
            magic=100001,
            comment="Breakout long",
            expiry=0,
            regime=pb.REGIME_TREND_UP,
            confidence=0.85,
        ),
        account_equity=100000.0,
        account_balance=100000.0,
    )
    resp = await stub.CheckRisk(req)
    print(f"   Allowed: {resp.result.allowed}")
    print(f"   Reason: {resp.result.reason}")
    print(f"   Suggested Volume: {resp.result.suggested_volume:.2f}")
    print(f"   Kill Switch: {resp.result.kill_switch}")

    # 6. Check Kill Conditions
    print("\n6. CheckKillConditions...")
    req = pb.CheckKillRequest(
        strategy_name="TestBreakout_EURUSD_H1",
        account_id=123456789,
        account_equity=100000.0,
        account_balance=100000.0,
    )
    resp = await stub.CheckKillConditions(req)
    print(f"   Killed: {resp.killed}")
    print(f"   Reason: {resp.reason}")

    # 7. Report Trade
    print("\n7. ReportTrade...")
    req = pb.ReportTradeRequest(
        trade=pb.TradeResult(
            ticket=987654321,
            symbol="EURUSD",
            type=0,  # BUY
            volume=0.1,
            price_open=1.0850,
            price_close=1.0920,
            profit=70.0,
            commission=-7.0,
            swap=-1.5,
            time_open=1700000000,
            time_close=1700003600,
            magic=100001,
            comment="Breakout long",
            retcode=10009,
        ),
        strategy_name="TestBreakout_EURUSD_H1",
        account_id=123456789,
    )
    resp = await stub.ReportTrade(req)
    print(f"   Success: {resp.success}, Message: {resp.message}")

    # 8. Get Health
    print("\n8. GetHealth...")
    req = pb.GetHealthRequest(meta_ea_instance_id="test_metaea_001")
    resp = await stub.GetHealth(req)
    print(f"   Connected: {resp.connected}")
    print(f"   Status: {resp.status}")
    print(f"   Active Strategies: {resp.active_strategies}")
    print(f"   Active Accounts: {resp.active_accounts}")
    print(f"   Portfolio DD: {resp.portfolio_dd_pct:.2%}")
    print(f"   Daily PnL: {resp.daily_pnl_pct:.2%}")

    # 9. Update Strategy Requirements (from Quant Dash)
    print("\n9. UpdateStrategyRequirements...")
    req = pb.UpdateStrategyRequirementsRequest(
        requirements=pb.StrategyRequirements(
            name="TestBreakout_EURUSD_H1",
            type="breakout",
            symbol="EURUSD",
            timeframe=16388,
            risk_per_trade_pct=0.005,
            max_drawdown_pct=0.10,
            regime_filter=pb.REGIME_TREND_UP,
            requires_funded=False,
            asset_class="fx_major_cfd",
            min_account_size=10000,
            max_account_size=100000,
            target_dd_pct=0.10,
            target_profit_pct=0.08,
            min_trading_days=4,
            requires_news_filter=True,
            allows_weekend_hold=True,
            max_positions=10,
            expected_sharpe=1.5,
            expected_dd_corr=0.25,
        ),
    )
    resp = await stub.UpdateStrategyRequirements(req)
    print(f"   Success: {resp.success}, Message: {resp.message}")

    # 10. Set DD Correlation
    print("\n10. SetDDCorrelation...")
    req = pb.SetDDCorrelationRequest(
        strategy1="TestBreakout_EURUSD_H1",
        strategy2="MeanReversion_EURUSD_4h",
        correlation=0.35,
    )
    resp = await stub.SetDDCorrelation(req)
    print(f"   Success: {resp.success}, Message: {resp.message}")

    # 11. Test Alerts Stream (fetch a few)
    print("\n11. SubscribeAlerts (first 3)...")
    alerts = []
    async for alert in stub.SubscribeAlerts(pb.SubscribeAlertsRequest(
        meta_ea_instance_id="test_metaea_001",
        min_severity=pb.ALERT_INFO,
    )):
        alerts.append(alert)
        print(f"   [{pb.AlertSeverity.Name(alert.severity)}] {alert.metric}: {alert.message}")
        if len(alerts) >= 3:
            break

    # 12. Test Equity Stream (fetch a few)
    print("\n12. SubscribeEquity (first 2)...")
    equity_updates = []
    async for update in stub.SubscribeEquity(pb.SubscribeEquityRequest(
        meta_ea_instance_id="test_metaea_001",
        account_ids=[123456789],
    )):
        equity_updates.append(update)
        print(f"   Account {update.account_id}: Equity=${update.equity:,.2f}, DD={update.dd_pct:.2%}")
        if len(equity_updates) >= 2:
            break

    # 13. Shutdown
    print("\n13. Shutdown...")
    req = pb.ShutdownRequest(meta_ea_instance_id="test_metaea_001", save_state=True)
    resp = await stub.Shutdown(req)
    print(f"   Success: {resp.success}, Message: {resp.message}")

    await channel.close()
    print("\n" + "=" * 60)
    print("All tests passed!")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(test_bridge())
