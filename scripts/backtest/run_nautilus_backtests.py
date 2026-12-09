#!/usr/bin/env python3
"""
NautilusTrader Backtest Runner for AI-Backbone Kickoff Package Strategies
Runs all 4 XAUUSD strategies with their optimized parameters.
"""

import json
import sys
from pathlib import Path
from decimal import Decimal
from datetime import datetime, timezone

import polars as pl
from nautilus_trader.backtest import BacktestEngine, BacktestEngineConfig
from nautilus_trader.model import (
    InstrumentId, Venue, Money, Quantity, Bar, BarType, BarSpecification,
    CurrencyPair, OrderSide, PositionSide, PriceType, Price, TraderId,
    OmsType, AccountType, BookType
)
from nautilus_trader.backtest import BacktestEngine, BacktestEngineConfig
from nautilus_trader.execution import FixedFeeModel
from nautilus_trader.config import LoggerConfig, RiskEngineConfig
from nautilus_trader.testkit.providers import TestInstrumentProvider
from nautilus_trader.persistence import ParquetDataCatalog
from nautilus_trader.indicators import AverageTrueRange, DirectionalMovement, ExponentialMovingAverage, MovingAverageType
from nautilus_trader.backtest import SimulationModule, SimulationModuleContext

# Add strategy paths
strategy_base = Path(r"C:\Users\motwa\Downloads\ai_backbone_kickoff_package")
sys.path.insert(0, str(strategy_base / "demark_vwap"))
sys.path.insert(0, str(strategy_base / "post_vwap"))
sys.path.insert(0, str(strategy_base / "post_brooks_knowledge_hub"))
sys.path.insert(0, str(strategy_base / "post_1perday_orb"))

from demark_vwap_reversal import DeMarkVwapStrategy, DeMarkVwapConfig
from vwap_trendfollow import ADXVwapAnchorStrategy, ADXVwapAnchorConfig
from brooks_code import MicroPullbackStrategy, MicroPullbackConfig
from london_session_orb_strategy import SessionCorrelationStrategy, SessionCorrelationConfig


# =============================================================================
# XAUUSD Instrument Configuration
# =============================================================================
def create_xauusd_instrument():
    """Create XAUUSD instrument for backtesting."""
    d = {
        'type': 'CurrencyPair',
        'id': 'XAUUSD.SIM',
        'raw_symbol': 'XAUUSD',
        'base_currency': 'XAU',
        'quote_currency': 'USD',
        'price_precision': 2,
        'size_precision': 2,
        'price_increment': '0.01',
        'size_increment': '0.01',
        'multiplier': '1',
        'margin_init': '0.01',
        'margin_maint': '0.01',
        'info': {},
        'ts_event': 0,
        'ts_init': 0,
        'lot_size': '100',
        'max_quantity': '10000',
        'min_quantity': '0.01',
        'max_notional': '100000000.00 USD',
        'min_notional': '100.00 USD',
        'max_price': None,
        'min_price': None,
        'tick_scheme': None,
    }
    return CurrencyPair.from_dict(d)


# =============================================================================
# Data Loading
# =============================================================================
def load_bars_to_catalog(data_dir: Path, instrument_id: InstrumentId, catalog: ParquetDataCatalog, price_precision: int = 2):
    """Load parquet bars into NautilusTrader catalog."""
    print(f"Loading bars from {data_dir}...")

    timeframe_map = {
        "M1": "1-MINUTE",
        "M5": "5-MINUTE",
        "M15": "15-MINUTE",
        "M30": "30-MINUTE",
        "H1": "1-HOUR",
        "H4": "4-HOUR",
        "D1": "1-DAY",
    }

    for tf_str, spec_str in timeframe_map.items():
        parquet_file = data_dir / f"XAUUSD_{tf_str}.parquet"
        if not parquet_file.exists():
            print(f"  Skipping {tf_str} - file not found")
            continue

        df = pl.read_parquet(parquet_file)
        if len(df) == 0:
            continue

        bar_type = BarType(instrument_id, BarSpecification.from_str(f"{spec_str}-LAST"))

        bars = []
        for row in df.iter_rows(named=True):
            # Convert tick volume to lots (1 lot = 100 oz for XAUUSD)
            # Tick volume ~10000-30000, so divide by 10000 to get ~1-3 lots
            volume_lots = int(row["volume"]) / 10000.0
            bar = Bar(
                bar_type=bar_type,
                open=Price(row["open"], price_precision),
                high=Price(row["high"], price_precision),
                low=Price(row["low"], price_precision),
                close=Price(row["close"], price_precision),
                volume=Quantity(volume_lots, 2),
                ts_event=int(row["datetime"].timestamp() * 1e9),
                ts_init=int(row["datetime"].timestamp() * 1e9),
            )
            bars.append(bar)

        print(f"  Writing {len(bars)} bars for {tf_str}...")
        catalog.write_bars(bars)


# =============================================================================
# Strategy Runners
# =============================================================================
def run_backtest(strategy_name: str, strategy_class, config_class, config_params: dict,
                 data_dir: Path, catalog: ParquetDataCatalog, engine: BacktestEngine):
    """Run a single strategy backtest."""
    print(f"\n{'='*60}")
    print(f"Running {strategy_name}...")
    print(f"{'='*60}")

    # Create strategy config - all fields must be set after creation due to NautilusTrader 2.0.0rc9 quirk
    config = config_class()
    config.instrument_id = "XAUUSD.SIM"
    config.bar_type = "XAUUSD.SIM-5m-LAST-EXTERNAL"
    # Set strategy-specific params from config_params
    for key, value in config_params.items():
        setattr(config, key, value)

    # Create strategy instance and add to engine
    strategy = strategy_class(config)
    engine.add_strategy(strategy)

    # Run backtest with date range
    start_date = datetime(2023, 1, 1, tzinfo=timezone.utc)
    end_date = datetime(2023, 11, 1, tzinfo=timezone.utc)
    start_ns = int(start_date.timestamp() * 1e9)
    end_ns = int(end_date.timestamp() * 1e9)
    engine.run(start=start_ns, end=end_ns)

    # Get results
    result = engine.get_result()

    # Print summary
    print(f"\n{strategy_name} Results:")
    print(f"  Net PnL: ${result.net_pnl:.2f}")
    print(f"  Max Drawdown: ${result.max_drawdown:.2f} ({result.max_drawdown_pct:.2f}%)")
    print(f"  Total Trades: {result.total_trades}")
    print(f"  Win Rate: {result.win_rate:.2f}%")
    print(f"  Profit Factor: {result.profit_factor:.2f}")
    print(f"  Sharpe Ratio: {result.sharpe_ratio:.2f}")

    # Reset engine for next strategy
    engine.reset()
    engine.clear_strategies()

    return result


def main():
    # Setup paths
    base_dir = Path(__file__).parent
    data_dir = base_dir / "data" / "tick" / "parquet"
    output_dir = base_dir / "data" / "backtests" / "nautilus"
    output_dir.mkdir(parents=True, exist_ok=True)

    # Create catalog
    catalog_dir = output_dir / "catalog"
    catalog_dir.mkdir(parents=True, exist_ok=True)
    catalog = ParquetDataCatalog(str(catalog_dir))

    # Create instrument first to get price precision
    instrument = create_xauusd_instrument()
    catalog.write_instruments([instrument])

    # Load data into catalog
    instrument_id = InstrumentId.from_str("XAUUSD.SIM")
    load_bars_to_catalog(data_dir, instrument_id, catalog, instrument.price_precision)

    # Configure backtest engine
    engine_config = BacktestEngineConfig(
        trader_id=TraderId("BACKTEST-001"),
        logging=LoggerConfig.from_spec("stdout=INFO"),
        risk_engine=RiskEngineConfig(
            max_order_submit_rate="1000/00:00:01",
        ),
    )

    engine = BacktestEngine(config=engine_config)

    # Add venue with required parameters
    engine.add_venue(
        venue=Venue("SIM"),
        oms_type=OmsType.NETTING,
        account_type=AccountType.MARGIN,
        starting_balances=[Money(100000, instrument.quote_currency)],
        base_currency=instrument.quote_currency,
        default_leverage=Decimal("100"),
        book_type=BookType.L1_MBP,
        fee_model=FixedFeeModel(commission=Money(0, instrument.quote_currency)),
    )
    engine.add_instrument(instrument)

    # Define date range (use available data range)
    start_date = datetime(2023, 1, 1, tzinfo=timezone.utc)
    end_date = datetime(2023, 11, 1, tzinfo=timezone.utc)
    start_ns = int(start_date.timestamp() * 1e9)
    end_ns = int(end_date.timestamp() * 1e9)

    # Load bars from catalog for the date range
    bars = catalog.query_bars(start=start_ns, end=end_ns)
    print(f"Loaded {len(bars)} bars from catalog")
    engine.add_data(bars)

    # =========================================================================
    # Strategy 1: DeMark VWAP Reversal
    # =========================================================================
    print("\n" + "="*60)
    print("RUNNING STRATEGY 1: DeMark VWAP Reversal")
    print("="*60)

    with open(strategy_base / "demark_vwap" / "params.json") as f:
        demark_params = json.load(f)

    # Convert timeframe to full bar type (e.g., "5m" -> "XAUUSD.SIM-5-MINUTE-LAST")
    def tf_to_bar_type(tf: str) -> str:
        tf_map = {
            "1m": "1-MINUTE",
            "5m": "5-MINUTE",
            "15m": "15-MINUTE",
            "30m": "30-MINUTE",
            "1h": "1-HOUR",
            "4h": "4-HOUR",
            "1d": "1-DAY",
        }
        spec = tf_map.get(tf, tf)
        return f"XAUUSD.SIM-{spec}-LAST"

    demark_params_typed = {
        "entry_tf": tf_to_bar_type(demark_params["entry_tf"]),
        "exit_tf": tf_to_bar_type(demark_params["exit_tf"]),
        "timeframe_vwap": tf_to_bar_type(demark_params["timeframe_vwap"]),
        "use_demark_setup": demark_params["use_demark_setup"] == "True",
        "use_demark_countdown": demark_params["use_demark_countdown"] == "True",
        "spike_cooldown_bars": int(demark_params["spike_cooldown_bars"]),
        "min_vwap_distance": float(demark_params["min_vwap_distance"]),
        "use_breakeven": demark_params["use_breakeven"] == "True",
        "breakeven_r_mult": float(demark_params["breakeven_r_mult"]),
        "use_acceptance_filter": demark_params["use_acceptance_filter"] == "True",
        "partial_tp_pct": float(demark_params["partial_tp_pct"]),
        "min_bars_inside_vwap": int(demark_params["min_bars_inside_vwap"]),
        "sl_atr_mult": float(demark_params["sl_atr_mult"]),
        "atr_period": int(demark_params["atr_period"]),
        "max_hold_bars": int(demark_params["max_hold_bars"]),
        "cooldown_bars": int(demark_params["cooldown_bars"]),
        "max_positions": int(demark_params["max_positions"]),
        "position_size": Decimal(demark_params["position_size"]),
        "debug": demark_params["debug"] == "True",
    }

    result1 = run_backtest(
        "DeMark VWAP Reversal",
        DeMarkVwapStrategy,
        DeMarkVwapConfig,
        demark_params_typed,
        data_dir, catalog, engine
    )

    # Save intermediate results
    output_dir = base_dir / "data" / "backtests" / "nautilus"
    output_dir.mkdir(parents=True, exist_ok=True)
    with open(output_dir / "backtest_results.json", "w") as f:
        json.dump({
            "DeMark VWAP Reversal": {
                "net_pnl": float(result1.net_pnl) if result1 else 0,
                "max_drawdown": float(result1.max_drawdown) if result1 else 0,
                "max_drawdown_pct": float(result1.max_drawdown_pct) if result1 else 0,
                "total_trades": result1.total_trades if result1 else 0,
                "win_rate": float(result1.win_rate) if result1 else 0,
                "profit_factor": float(result1.profit_factor) if result1 else 0,
                "sharpe_ratio": float(result1.sharpe_ratio) if result1 else 0,
            }
        }, f, indent=2)

    print("\nStrategy 1 complete. Results saved. Run again for Strategy 2.")
    import sys
    sys.exit(0)

    # =========================================================================
    # Summary
    # =========================================================================
    print(f"\n{'='*60}")
    print("SUMMARY - All 4 Strategies on XAUUSD (Jan-Nov 2023)")
    print(f"{'='*60}")

    results = [
        ("DeMark VWAP Reversal", result1),
        ("ADX VWAP Trend Following", result2),
        ("Brooks Micro Pullback", result3),
        ("London Session ORB", result4),
    ]

    for name, result in results:
        if result:
            print(f"\n{name}:")
            print(f"  Net PnL: ${result.net_pnl:>10.2f}")
            print(f"  Max DD:  ${result.max_drawdown:>10.2f} ({result.max_drawdown_pct:.2f}%)")
            print(f"  Trades:  {result.total_trades:>10d}")
            print(f"  Win%:    {result.win_rate:>10.2f}%")
            print(f"  PF:      {result.profit_factor:>10.2f}")
            print(f"  Sharpe:  {result.sharpe_ratio:>10.2f}")

    # Save results
    output_file = output_dir / "backtest_results.json"
    results_dict = {
        name: {
            "net_pnl": float(result.net_pnl),
            "max_drawdown": float(result.max_drawdown),
            "max_drawdown_pct": float(result.max_drawdown_pct),
            "total_trades": result.total_trades,
            "win_rate": float(result.win_rate),
            "profit_factor": float(result.profit_factor),
            "sharpe_ratio": float(result.sharpe_ratio),
        }
        for name, result in results if result
    }

    with open(output_file, "w") as f:
        json.dump(results_dict, f, indent=2)

    print(f"\nResults saved to {output_file}")


if __name__ == "__main__":
    main()