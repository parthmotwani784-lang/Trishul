"""LEAN CLI wrapper for running backtests via subprocess."""

import asyncio
import json
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path
from dataclasses import dataclass
from typing import Any

import structlog

from .config import LeanEngineConfig

logger = structlog.get_logger(__name__)


@dataclass
class LeanCLIResult:
    """Result of a LEAN backtest CLI execution."""

    success: bool
    project_dir: Path
    results_dir: Path | None = None
    trades: list[dict[str, Any]] | None = None
    metrics: dict[str, Any] | None = None
    equity_curve: list[float] | None = None
    error: str | None = None
    stdout: str = ""
    stderr: str = ""


class LeanCLIWrapper:
    """Wrapper around `lean backtest` CLI command."""

    def __init__(self, config: LeanEngineConfig):
        self.config = config
        # Try configured path first, then fall back to `python -m lean`
        self._lean_path = shutil.which(config.lean_cli_path)
        self._use_python_module = False
        if not self._lean_path:
            # Try python -m lean
            try:
                import subprocess
                result = subprocess.run(
                    ["python", "-m", "lean", "--version"],
                    capture_output=True,
                    text=True,
                    timeout=10
                )
                if result.returncode == 0:
                    self._use_python_module = True
                    self._lean_path = "python"
                    logger.info("lean_cli_found_via_python_module")
                else:
                    raise RuntimeError(
                        f"lean CLI not found at '{config.lean_cli_path}' and 'python -m lean' failed. "
                        "Install with: pip install lean"
                    )
            except (subprocess.SubprocessError, FileNotFoundError) as e:
                raise RuntimeError(
                    f"lean CLI not found at '{config.lean_cli_path}' and 'python -m lean' not available: {e}. "
                    "Install with: pip install lean"
                )
        else:
            logger.info("lean_cli_found", path=self._lean_path)

    async def backtest(
        self,
        project_dir: Path,
        output_dir: Path | None = None,
    ) -> LeanCLIResult:
        """
        Run `lean backtest` on a project directory.

        Args:
            project_dir: Path to LEAN project directory (contains main.py, config.json)
            output_dir: Optional custom output directory

        Returns:
            LeanCLIResult with parsed results or error
        """
        project_dir = project_dir.resolve()
        if not project_dir.exists():
            return LeanCLIResult(
                success=False,
                project_dir=project_dir,
                error=f"Project directory does not exist: {project_dir}",
            )

        # Determine output directory
        if output_dir is None:
            output_dir = project_dir / "backtests" / f"backtest_{uuid.uuid4().hex[:8]}"
        output_dir = output_dir.resolve()

        # Build lean backtest command - use absolute path for project
        project_path = str(project_dir)
        if self._use_python_module:
            cmd = [
                self._lean_path,
                "-m",
                "lean",
                "backtest",
                project_path,
                "--output",
                str(output_dir),
                "--verbose",
            ]
        else:
            cmd = [
                self._lean_path,
                "backtest",
                project_path,
                "--output",
                str(output_dir),
                "--verbose",
            ]

        logger.info("lean_backtest_start", project_dir=str(project_dir), cmd=" ".join(cmd))

        # Debug: check project directory exists and has required files
        logger.debug("lean_project_check",
                    project_exists=project_dir.exists(),
                    main_py_exists=(project_dir / "main.py").exists(),
                    config_json_exists=(project_dir / "config.json").exists(),
                    files=[f.name for f in project_dir.iterdir()])

        try:
            # Run with timeout
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            try:
                stdout, stderr = await asyncio.wait_for(
                    process.communicate(),
                    timeout=self.config.timeout_seconds,
                )
            except asyncio.TimeoutError:
                process.kill()
                await process.wait()
                return LeanCLIResult(
                    success=False,
                    project_dir=project_dir,
                    error=f"Backtest timed out after {self.config.timeout_seconds}s",
                    stdout=stdout.decode() if stdout else "",
                    stderr=stderr.decode() if stderr else "",
                )

            stdout_str = stdout.decode() if stdout else ""
            stderr_str = stderr.decode() if stderr else ""

            if process.returncode != 0:
                logger.error(
                    "lean_backtest_failed",
                    returncode=process.returncode,
                    stderr=stderr_str[:500],
                )
                return LeanCLIResult(
                    success=False,
                    project_dir=project_dir,
                    error=f"lean backtest failed (exit {process.returncode}): {stderr_str[:500]}",
                    stdout=stdout_str,
                    stderr=stderr_str,
                )

            # Parse results
            result = await self._parse_results(output_dir)
            result.project_dir = project_dir
            result.stdout = stdout_str
            result.stderr = stderr_str

            logger.info(
                "lean_backtest_complete",
                success=result.success,
                trades_count=len(result.trades) if result.trades else 0,
            )
            return result

        except Exception as e:
            logger.exception("lean_backtest_exception", error=str(e))
            return LeanCLIResult(
                success=False,
                project_dir=project_dir,
                error=f"Exception during backtest: {e}",
            )

    async def _parse_results(self, output_dir: Path) -> LeanCLIResult:
        """Parse LEAN backtest output directory for trades.json and results.json."""
        # Find the most recent backtest subdirectory
        backtest_dirs = list(output_dir.glob("*/"))
        if not backtest_dirs:
            return LeanCLIResult(
                success=False,
                project_dir=Path(),
                results_dir=output_dir,
                error="No backtest output directory found",
            )

        latest_dir = max(backtest_dirs, key=lambda d: d.stat().st_mtime)
        trades_file = latest_dir / "trades.json"
        results_file = latest_dir / "results.json"

        trades = None
        metrics = None
        equity_curve = None

        # Parse trades.json
        if trades_file.exists():
            try:
                with open(trades_file) as f:
                    trades = json.load(f)
            except json.JSONDecodeError as e:
                logger.warning("trades_json_parse_failed", error=str(e))

        # Parse results.json for metrics and equity curve
        if results_file.exists():
            try:
                with open(results_file) as f:
                    results_data = json.load(f)

                # Extract statistics
                stats = results_data.get("Statistics", {})
                if stats:
                    metrics = {
                        "total_trades": stats.get("Total Trades", 0),
                        "win_rate": stats.get("Win Rate", 0.0),
                        "profit_loss_ratio": stats.get("Profit-Loss Ratio", 0.0),
                        "sharpe_ratio": stats.get("Sharpe Ratio", 0.0),
                        "sortino_ratio": stats.get("Sortino Ratio", 0.0),
                        "max_drawdown": stats.get("Maximum Drawdown", 0.0),
                        "total_profit": stats.get("Total Profit", 0.0),
                        "total_fees": stats.get("Total Fees", 0.0),
                        "average_win": stats.get("Average Win", 0.0),
                        "average_loss": stats.get("Average Loss", 0.0),
                    }

                # Extract equity curve
                charts = results_data.get("Charts", {})
                equity_chart = charts.get("Strategy Equity", {})
                series = equity_chart.get("Series", {})
                equity_series = series.get("Equity", {})
                values = equity_series.get("Values", [])
                if values:
                    equity_curve = [float(v["y"]) for v in values if "y" in v]

            except (json.JSONDecodeError, KeyError, TypeError) as e:
                logger.warning("results_json_parse_failed", error=str(e))

        return LeanCLIResult(
            success=True,
            project_dir=Path(),
            results_dir=latest_dir,
            trades=trades,
            metrics=metrics,
            equity_curve=equity_curve,
        )

    def create_temp_project(self, project_name: str | None = None) -> Path:
        """Create a temporary LEAN project directory structure."""
        if project_name is None:
            project_name = f"trishul_backtest_{uuid.uuid4().hex[:8]}"

        project_dir = self.config.temp_project_root / project_name
        project_dir.mkdir(parents=True, exist_ok=True)

        # Create basic project structure
        (project_dir / "main.py").touch()
        (project_dir / "config.json").write_text(json.dumps({
            "algorithm-language": "Python",
            "algorithm-location": "main.py",
            "data-folder": str(self.config.data_root.resolve()),
        }, indent=2))

        return project_dir

    def cleanup_project(self, project_dir: Path) -> bool:
        """Clean up a temporary project directory."""
        if not self.config.cleanup_temp:
            return False

        try:
            if project_dir.exists() and project_dir.is_relative_to(self.config.temp_project_root):
                shutil.rmtree(project_dir)
                return True
        except Exception as e:
            logger.warning("cleanup_failed", project_dir=str(project_dir), error=str(e))
        return False


async def run_lean_backtest(
    config: LeanEngineConfig,
    project_dir: Path,
    output_dir: Path | None = None,
) -> LeanCLIResult:
    """Convenience function to run a single backtest."""
    wrapper = LeanCLIWrapper(config)
    return await wrapper.backtest(project_dir, output_dir)