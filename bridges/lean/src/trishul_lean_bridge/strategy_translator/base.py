"""Base classes for strategy translators."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any
from pathlib import Path


@dataclass
class StrategyTemplate:
    """Container for a LEAN algorithm template."""

    name: str
    python_code: str
    required_params: list[str]
    custom_data_class: str


class StrategyTranslator(ABC):
    """Base class for translating Trishul strategies to LEAN algorithms."""

    def __init__(self, lean_symbol: str, data_class_name: str):
        self.lean_symbol = lean_symbol
        self.data_class_name = data_class_name

    @abstractmethod
    def get_template(self) -> StrategyTemplate:
        """Return the strategy template with required parameters."""
        pass

    @abstractmethod
    def validate_params(self, params: dict[str, Any]) -> dict[str, Any]:
        """Validate and normalize parameters, applying defaults."""
        pass

    def generate_algorithm(self, params: dict[str, Any]) -> str:
        """
        Generate complete LEAN algorithm Python code.

        Args:
            params: Strategy parameters (validated by validate_params)

        Returns:
            Complete Python algorithm code ready for LEAN
        """
        validated = self.validate_params(params)
        template = self.get_template()

        # Inject parameters into template
        code = template.python_code
        for key, value in validated.items():
            placeholder = f"{{{key}}}"
            if placeholder in code:
                if isinstance(value, str):
                    code = code.replace(placeholder, f'"{value}"')
                else:
                    code = code.replace(placeholder, str(value))

        # Inject common values
        code = code.replace("{lean_symbol}", self.lean_symbol)
        code = code.replace("{data_class}", self.data_class_name)

        return code

    def write_algorithm_file(self, params: dict[str, Any], output_path: Path) -> Path:
        """Write algorithm to file."""
        code = self.generate_algorithm(params)
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(code)
        return output_path


class ParameterSpec:
    """Specification for a strategy parameter."""

    def __init__(
        self,
        name: str,
        param_type: type,
        default: Any,
        description: str = "",
        min_val: Any = None,
        max_val: Any = None,
    ):
        self.name = name
        self.param_type = param_type
        self.default = default
        self.description = description
        self.min_val = min_val
        self.max_val = max_val

    def validate(self, value: Any) -> Any:
        """Validate and coerce value."""
        if value is None:
            return self.default

        try:
            coerced = self.param_type(value)
        except (ValueError, TypeError) as e:
            raise ValueError(f"Parameter '{self.name}': cannot convert {value} to {self.param_type.__name__}") from e

        if self.min_val is not None and coerced < self.min_val:
            raise ValueError(f"Parameter '{self.name}': {coerced} < min {self.min_val}")
        if self.max_val is not None and coerced > self.max_val:
            raise ValueError(f"Parameter '{self.name}': {coerced} > max {self.max_val}")

        return coerced


class ParameterRegistry:
    """Registry of parameter specifications for a strategy type."""

    def __init__(self):
        self._params: dict[str, ParameterSpec] = {}

    def add(self, spec: ParameterSpec) -> "ParameterRegistry":
        self._params[spec.name] = spec
        return self

    def validate_all(self, params: dict[str, Any]) -> dict[str, Any]:
        """Validate all parameters, applying defaults."""
        result = {}
        for name, spec in self._params.items():
            value = params.get(name, spec.default)
            result[name] = spec.validate(value)
        return result

    def get_required(self) -> list[str]:
        """Get list of required parameter names (no default or default is required)."""
        return [name for name, spec in self._params.items() if spec.default is None]

    def get_all_names(self) -> list[str]:
        return list(self._params.keys())