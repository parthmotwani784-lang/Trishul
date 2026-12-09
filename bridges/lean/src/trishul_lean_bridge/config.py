"""Configuration models for LEAN Bridge."""

from pathlib import Path
from typing import Literal
from pydantic import BaseModel, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class LeanEngineConfig(BaseSettings):
    """Global LEAN engine configuration."""

    model_config = SettingsConfigDict(
        env_prefix="LEAN_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    lean_cli_path: str = Field(
        default="lean",
        description="Path to lean CLI executable (assumes in PATH)",
    )
    temp_project_root: Path = Field(
        default=Path("data/backtests/lean_temp"),
        description="Root directory for temporary LEAN projects",
    )
    data_root: Path = Field(
        default=Path("data/tick"),
        description="Root directory for tick data (Dukascopy + NT8 exports)",
    )
    default_cash: float = Field(
        default=100_000.0,
        gt=0,
        description="Default starting cash for backtests",
    )
    default_leverage: float = Field(
        default=1.0,
        gt=0,
        description="Default leverage",
    )
    parallel_jobs: int = Field(
        default=4,
        ge=1,
        le=16,
        description="Max parallel backtests for parameter sweeps",
    )
    timeout_seconds: int = Field(
        default=300,
        ge=30,
        le=3600,
        description="Timeout per backtest subprocess",
    )
    cleanup_temp: bool = Field(
        default=True,
        description="Clean up temp project directories after backtest",
    )
    default_commission_per_contract: float = Field(
        default=2.50,
        ge=0,
        description="Default commission per contract (futures)",
    )
    default_slippage_ticks: int = Field(
        default=1,
        ge=0,
        description="Default slippage in ticks",
    )

    @field_validator("temp_project_root", "data_root", mode="before")
    @classmethod
    def expand_path(cls, v: str | Path) -> Path:
        return Path(v).expanduser().resolve()


class SymbolLeanConfig(BaseModel):
    """Per-symbol LEAN configuration loaded from instruments.yaml."""

    symbol: str = Field(description="Trishul symbol (e.g., 'GC', 'XAUUSD')")
    lean_symbol: str = Field(description="LEAN symbol (e.g., 'GC', 'ES', '6E')")
    data_source: Literal["dukascopy", "nt8_export"] = Field(
        description="Data source type"
    )
    data_path_template: str = Field(
        description="Path template relative to data_root, e.g., 'dukascopy/{symbol}/*.csv'"
    )
    commission_per_contract: float = Field(
        ge=0, description="Commission per contract in USD"
    )
    slippage_ticks: int = Field(ge=0, description="Slippage in ticks")
    tick_size: float = Field(gt=0, description="Minimum price increment")
    tick_value: float = Field(gt=0, description="Value of one tick in USD")
    trading_hours: str = Field(
        description="Trading hours identifier: 'CME', 'CBOT', 'NYMEX', 'COMEX', '24/5', 'crypto'"
    )
    exchange: str = Field(description="Exchange code: 'CME', 'CBOT', 'NYMEX', 'COMEX', 'CRYPTO'")
    continuous_contract: bool = Field(
        default=False,
        description="Whether NT8 export is continuous (back-adjusted) or individual contracts"
    )

    def get_data_path(self, data_root: Path) -> Path:
        """Resolve data path template to actual directory."""
        path_str = self.data_path_template.format(symbol=self.symbol)
        return (data_root / path_str).parent  # Return directory containing files


# Default symbol configurations (can be overridden by instruments.yaml)
DEFAULT_SYMBOL_CONFIGS: dict[str, SymbolLeanConfig] = {
    # CFD Proxies (Dukascopy)
    "XAUUSD": SymbolLeanConfig(
        symbol="XAUUSD",
        lean_symbol="GC",
        data_source="dukascopy",
        data_path_template="dukascopy/{symbol}/*.csv",
        commission_per_contract=2.50,
        slippage_ticks=1,
        tick_size=0.10,
        tick_value=10.0,
        trading_hours="COMEX",
        exchange="COMEX",
    ),
    "US30": SymbolLeanConfig(
        symbol="US30",
        lean_symbol="YM",
        data_source="dukascopy",
        data_path_template="dukascopy/{symbol}/*.csv",
        commission_per_contract=2.50,
        slippage_ticks=1,
        tick_size=1.0,
        tick_value=5.0,
        trading_hours="CBOT",
        exchange="CBOT",
    ),
    "US100": SymbolLeanConfig(
        symbol="USTEC",
        lean_symbol="NQ",
        data_source="dukascopy",
        data_path_template="dukascopy/{symbol}/*.csv",
        commission_per_contract=2.50,
        slippage_ticks=1,
        tick_size=0.25,
        tick_value=5.0,
        trading_hours="CME",
        exchange="CME",
    ),
    "US500": SymbolLeanConfig(
        symbol="US500",
        lean_symbol="ES",
        data_source="dukascopy",
        data_path_template="dukascopy/{symbol}/*.csv",
        commission_per_contract=2.50,
        slippage_ticks=1,
        tick_size=0.25,
        tick_value=12.50,
        trading_hours="CME",
        exchange="CME",
    ),
    "BTCUSD": SymbolLeanConfig(
        symbol="BTCUSD",
        lean_symbol="BTCUSD",
        data_source="dukascopy",
        data_path_template="dukascopy/{symbol}/*.csv",
        commission_per_contract=0.0,
        slippage_ticks=1,
        tick_size=0.01,
        tick_value=1.0,
        trading_hours="crypto",
        exchange="CRYPTO",
    ),
    "ETHUSD": SymbolLeanConfig(
        symbol="ETHUSD",
        lean_symbol="ETHUSD",
        data_source="dukascopy",
        data_path_template="dukascopy/{symbol}/*.csv",
        commission_per_contract=0.0,
        slippage_ticks=1,
        tick_size=0.01,
        tick_value=1.0,
        trading_hours="crypto",
        exchange="CRYPTO",
    ),
    "EURUSD": SymbolLeanConfig(
        symbol="EURUSD",
        lean_symbol="6E",
        data_source="dukascopy",
        data_path_template="dukascopy/{symbol}/*.csv",
        commission_per_contract=2.50,
        slippage_ticks=1,
        tick_size=0.00005,
        tick_value=6.25,
        trading_hours="CME",
        exchange="CME",
    ),
    "GBPUSD": SymbolLeanConfig(
        symbol="GBPUSD",
        lean_symbol="6B",
        data_source="dukascopy",
        data_path_template="dukascopy/{symbol}/*.csv",
        commission_per_contract=2.50,
        slippage_ticks=1,
        tick_size=0.00005,
        tick_value=6.25,
        trading_hours="CME",
        exchange="CME",
    ),
    "USDJPY": SymbolLeanConfig(
        symbol="USDJPY",
        lean_symbol="6J",
        data_source="dukascopy",
        data_path_template="dukascopy/{symbol}/*.csv",
        commission_per_contract=2.50,
        slippage_ticks=1,
        tick_size=0.000001,
        tick_value=12.50,
        trading_hours="CME",
        exchange="CME",
    ),
    "AUDUSD": SymbolLeanConfig(
        symbol="AUDUSD",
        lean_symbol="6A",
        data_source="dukascopy",
        data_path_template="dukascopy/{symbol}/*.csv",
        commission_per_contract=2.50,
        slippage_ticks=1,
        tick_size=0.00005,
        tick_value=6.25,
        trading_hours="CME",
        exchange="CME",
    ),
    "NZDUSD": SymbolLeanConfig(
        symbol="NZDUSD",
        lean_symbol="6N",
        data_source="dukascopy",
        data_path_template="dukascopy/{symbol}/*.csv",
        commission_per_contract=2.50,
        slippage_ticks=1,
        tick_size=0.00005,
        tick_value=6.25,
        trading_hours="CME",
        exchange="CME",
    ),
    "USDCAD": SymbolLeanConfig(
        symbol="USDCAD",
        lean_symbol="6C",
        data_source="dukascopy",
        data_path_template="dukascopy/{symbol}/*.csv",
        commission_per_contract=2.50,
        slippage_ticks=1,
        tick_size=0.00005,
        tick_value=10.0,
        trading_hours="CME",
        exchange="CME",
    ),
    "USDCHF": SymbolLeanConfig(
        symbol="USDCHF",
        lean_symbol="6S",
        data_source="dukascopy",
        data_path_template="dukascopy/{symbol}/*.csv",
        commission_per_contract=2.50,
        slippage_ticks=1,
        tick_size=0.00005,
        tick_value=12.50,
        trading_hours="CME",
        exchange="CME",
    ),
    # Native Futures (NT8 Export)
    "ES": SymbolLeanConfig(
        symbol="ES",
        lean_symbol="ES",
        data_source="nt8_export",
        data_path_template="nt8_exports/{symbol}/*.csv",
        commission_per_contract=2.50,
        slippage_ticks=1,
        tick_size=0.25,
        tick_value=12.50,
        trading_hours="CME",
        exchange="CME",
        continuous_contract=True,
    ),
    "NQ": SymbolLeanConfig(
        symbol="NQ",
        lean_symbol="NQ",
        data_source="nt8_export",
        data_path_template="nt8_exports/{symbol}/*.csv",
        commission_per_contract=2.50,
        slippage_ticks=1,
        tick_size=0.25,
        tick_value=5.0,
        trading_hours="CME",
        exchange="CME",
        continuous_contract=True,
    ),
    "YM": SymbolLeanConfig(
        symbol="YM",
        lean_symbol="YM",
        data_source="nt8_export",
        data_path_template="nt8_exports/{symbol}/*.csv",
        commission_per_contract=2.50,
        slippage_ticks=1,
        tick_size=1.0,
        tick_value=5.0,
        trading_hours="CBOT",
        exchange="CBOT",
        continuous_contract=True,
    ),
    "RTY": SymbolLeanConfig(
        symbol="RTY",
        lean_symbol="RTY",
        data_source="nt8_export",
        data_path_template="nt8_exports/{symbol}/*.csv",
        commission_per_contract=2.50,
        slippage_ticks=1,
        tick_size=0.10,
        tick_value=5.0,
        trading_hours="CME",
        exchange="CME",
        continuous_contract=True,
    ),
    "GC": SymbolLeanConfig(
        symbol="GC",
        lean_symbol="GC",
        data_source="nt8_export",
        data_path_template="nt8_exports/{symbol}/*.csv",
        commission_per_contract=2.50,
        slippage_ticks=1,
        tick_size=0.10,
        tick_value=10.0,
        trading_hours="COMEX",
        exchange="COMEX",
        continuous_contract=True,
    ),
    "SI": SymbolLeanConfig(
        symbol="SI",
        lean_symbol="SI",
        data_source="nt8_export",
        data_path_template="nt8_exports/{symbol}/*.csv",
        commission_per_contract=2.50,
        slippage_ticks=1,
        tick_size=0.005,
        tick_value=25.0,
        trading_hours="COMEX",
        exchange="COMEX",
        continuous_contract=True,
    ),
    "CL": SymbolLeanConfig(
        symbol="CL",
        lean_symbol="CL",
        data_source="nt8_export",
        data_path_template="nt8_exports/{symbol}/*.csv",
        commission_per_contract=2.50,
        slippage_ticks=1,
        tick_size=0.01,
        tick_value=10.0,
        trading_hours="NYMEX",
        exchange="NYMEX",
        continuous_contract=True,
    ),
    "ZB": SymbolLeanConfig(
        symbol="ZB",
        lean_symbol="ZB",
        data_source="nt8_export",
        data_path_template="nt8_exports/{symbol}/*.csv",
        commission_per_contract=2.50,
        slippage_ticks=1,
        tick_size=0.03125,
        tick_value=31.25,
        trading_hours="CBOT",
        exchange="CBOT",
        continuous_contract=True,
    ),
    "ZN": SymbolLeanConfig(
        symbol="ZN",
        lean_symbol="ZN",
        data_source="nt8_export",
        data_path_template="nt8_exports/{symbol}/*.csv",
        commission_per_contract=2.50,
        slippage_ticks=1,
        tick_size=0.015625,
        tick_value=15.625,
        trading_hours="CBOT",
        exchange="CBOT",
        continuous_contract=True,
    ),
    "6E": SymbolLeanConfig(
        symbol="6E",
        lean_symbol="6E",
        data_source="nt8_export",
        data_path_template="nt8_exports/{symbol}/*.csv",
        commission_per_contract=2.50,
        slippage_ticks=1,
        tick_size=0.00005,
        tick_value=6.25,
        trading_hours="CME",
        exchange="CME",
        continuous_contract=True,
    ),
    "6J": SymbolLeanConfig(
        symbol="6J",
        lean_symbol="6J",
        data_source="nt8_export",
        data_path_template="nt8_exports/{symbol}/*.csv",
        commission_per_contract=2.50,
        slippage_ticks=1,
        tick_size=0.000001,
        tick_value=12.50,
        trading_hours="CME",
        exchange="CME",
        continuous_contract=True,
    ),
    "6A": SymbolLeanConfig(
        symbol="6A",
        lean_symbol="6A",
        data_source="nt8_export",
        data_path_template="nt8_exports/{symbol}/*.csv",
        commission_per_contract=2.50,
        slippage_ticks=1,
        tick_size=0.00005,
        tick_value=6.25,
        trading_hours="CME",
        exchange="CME",
        continuous_contract=True,
    ),
    "6B": SymbolLeanConfig(
        symbol="6B",
        lean_symbol="6B",
        data_source="nt8_export",
        data_path_template="nt8_exports/{symbol}/*.csv",
        commission_per_contract=2.50,
        slippage_ticks=1,
        tick_size=0.00005,
        tick_value=6.25,
        trading_hours="CME",
        exchange="CME",
        continuous_contract=True,
    ),
    "6C": SymbolLeanConfig(
        symbol="6C",
        lean_symbol="6C",
        data_source="nt8_export",
        data_path_template="nt8_exports/{symbol}/*.csv",
        commission_per_contract=2.50,
        slippage_ticks=1,
        tick_size=0.00005,
        tick_value=10.0,
        trading_hours="CME",
        exchange="CME",
        continuous_contract=True,
    ),
}


def load_symbol_configs_from_yaml(yaml_path: Path) -> dict[str, SymbolLeanConfig]:
    """Load symbol configs from instruments.yaml, falling back to defaults."""
    import yaml

    configs = DEFAULT_SYMBOL_CONFIGS.copy()

    if not yaml_path.exists():
        return configs

    with open(yaml_path) as f:
        data = yaml.safe_load(f)

    if not data or "symbols" not in data:
        return configs

    for sym_data in data["symbols"]:
        symbol = sym_data.get("symbol")
        if not symbol:
            continue

        # Only override if lean config section exists
        if "lean" in sym_data:
            lean_data = sym_data["lean"]
            configs[symbol] = SymbolLeanConfig(
                symbol=symbol,
                lean_symbol=lean_data.get("lean_symbol", symbol),
                data_source=lean_data.get("data_source", "dukascopy"),
                data_path_template=lean_data.get(
                    "data_path_template",
                    f"{lean_data.get('data_source', 'dukascopy')}/{{symbol}}/*.csv"
                ),
                commission_per_contract=lean_data.get("commission_per_contract", 2.50),
                slippage_ticks=lean_data.get("slippage_ticks", 1),
                tick_size=lean_data.get("tick_size", 0.25),
                tick_value=lean_data.get("tick_value", 12.50),
                trading_hours=lean_data.get("trading_hours", "CME"),
                exchange=lean_data.get("exchange", "CME"),
                continuous_contract=lean_data.get("continuous_contract", False),
            )

    return configs