"""Registry for data adapters - maps symbols to adapter factories."""

from pathlib import Path
from typing import Iterator
from .base import LeanCustomData
from .dukascopy_adapter import DukascopyCustomData, create_dukascopy_adapter
from .nt8_export_adapter import NT8ExportCustomData, create_nt8_export_adapter
from ..config import SymbolLeanConfig, LeanEngineConfig


class DataAdapterRegistry:
    """Registry that creates appropriate data adapters for symbols."""

    def __init__(self, engine_config: LeanEngineConfig):
        self.engine_config = engine_config
        self._symbol_configs: dict[str, SymbolLeanConfig] = {}

    def register_symbol_config(self, config: SymbolLeanConfig) -> None:
        """Register a symbol configuration."""
        self._symbol_configs[config.symbol] = config

    def register_symbol_configs(self, configs: dict[str, SymbolLeanConfig]) -> None:
        """Register multiple symbol configurations."""
        self._symbol_configs.update(configs)

    def get_adapter(
        self,
        symbol: str,
        timeframe: str = "tick",
    ) -> LeanCustomData:
        """
        Get a data adapter instance for the symbol.

        Args:
            symbol: Trishul symbol (e.g., "GC", "XAUUSD")
            timeframe: Target timeframe ("tick", "1S", "1T", "5T", "1H", "1D")

        Returns:
            Configured LeanCustomData instance
        """
        if symbol not in self._symbol_configs:
            raise KeyError(
                f"No configuration for symbol '{symbol}'. "
                f"Available: {list(self._symbol_configs.keys())}"
            )

        config = self._symbol_configs[symbol]

        if config.data_source == "dukascopy":
            return create_dukascopy_adapter(
                symbol=config.symbol,
                data_root=self.engine_config.data_root,
                data_path_template=config.data_path_template,
                timeframe=timeframe,
            )
        elif config.data_source == "nt8_export":
            return create_nt8_export_adapter(
                symbol=config.symbol,
                data_root=self.engine_config.data_root,
                data_path_template=config.data_path_template,
                timeframe=timeframe,
                continuous=config.continuous_contract,
            )
        else:
            raise ValueError(f"Unknown data source: {config.data_source}")

    def get_lean_symbol(self, symbol: str) -> str:
        """Get the LEAN symbol for a Trishul symbol."""
        if symbol not in self._symbol_configs:
            return symbol  # Fallback
        return self._symbol_configs[symbol].lean_symbol

    def get_symbol_config(self, symbol: str) -> SymbolLeanConfig:
        """Get full symbol configuration."""
        if symbol not in self._symbol_configs:
            raise KeyError(f"No configuration for symbol '{symbol}'")
        return self._symbol_configs[symbol]

    def list_symbols(self) -> list[str]:
        """List all registered symbols."""
        return list(self._symbol_configs.keys())

    def validate_data_exists(self, symbol: str) -> bool:
        """Check if data files exist for the symbol."""
        if symbol not in self._symbol_configs:
            return False

        config = self._symbol_configs[symbol]
        data_path = self.engine_config.data_root / config.data_path_template.format(symbol=config.symbol)
        data_path = data_path.parent

        if not data_path.exists():
            return False

        # Check for at least one CSV file
        csv_files = list(data_path.glob("*.csv"))
        return len(csv_files) > 0


def create_registry_from_yaml(
    engine_config: LeanEngineConfig,
    yaml_path: Path,
) -> DataAdapterRegistry:
    """Create registry with configs loaded from instruments.yaml."""
    from ..config import load_symbol_configs_from_yaml

    configs = load_symbol_configs_from_yaml(yaml_path)
    registry = DataAdapterRegistry(engine_config)
    registry.register_symbol_configs(configs)
    return registry