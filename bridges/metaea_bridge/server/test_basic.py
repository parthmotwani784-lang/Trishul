#!/usr/bin/env python3
"""Quick smoke test for MetaEABridge gRPC server."""

import asyncio
import grpc
import metaea_bridge_pb2 as pb
import metaea_bridge_pb2_grpc as pb_grpc


async def test_basic():
    """Test basic connectivity."""
    channel = grpc.aio.insecure_channel("localhost:50051")
    stub = pb_grpc.MetaEABridgeStub(channel)

    # Test health endpoint
    print("Testing GetHealth...")
    resp = await stub.GetHealth(pb.GetHealthRequest(meta_ea_instance_id="test"))
    print(f"  Connected: {resp.connected}, Status: {resp.status}")
    print(f"  Active strategies: {resp.active_strategies}")
    print(f"  Active accounts: {resp.active_accounts}")

    # Test firm rules
    print("Testing GetFirmRules...")
    resp = await stub.GetFirmRules(pb.GetFirmRulesRequest(
        firm_key="ftmo", program_name="100K 2-Step", phase="phase_1"
    ))
    print(f"  Daily DD: {resp.daily_dd_limit:.2%}")
    print(f"  Max DD: {resp.max_dd_limit:.2%}")
    print(f"  Profit target: {resp.profit_target:.2%}")
    print(f"  Min days: {resp.min_trading_days}")
    print(f"  Max positions: {resp.max_positions}")
    print(f"  News filter: {resp.news_filter}")
    print(f"  Weekend hold: {resp.weekend_hold}")
    print(f"  Profit split: {resp.profit_split:.0%}")

    await channel.close()
    print("All basic tests passed!")


if __name__ == "__main__":
    asyncio.run(test_basic())
