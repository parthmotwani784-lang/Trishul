# Trishul Repo Hygiene Maintenance

## Overview
Automated tooling to enforce CLAUDE.md structure conventions and keep the repo clean.

## Files Created

### 1. `repo_hygiene.py` — Core Maintenance Script
```bash
# Daily cleanup (cache, logs, binaries, test artifacts)
python scripts/maintenance/repo_hygiene.py --daily

# Weekly validation (structure, strategy counts)
python scripts/maintenance/repo_hygiene.py --weekly

# Monthly audit (repo size, large files, full check)
python scripts/maintenance/repo_hygiene.py --monthly
```

**Daily cleanup removes:**
- `__pycache__/` directories
- `.pytest_cache/`, `.mypy_cache/`
- `*.log` files
- Compiled binaries (`.ex5`, `.dll`, `.exe`)
- `test_output/`, `test_data/`

**Weekly validation checks:**
- Required directories exist
- No forbidden root files
- `data/tick/` is external
- `data/backtests/` organized by strategy
- Strategy counts by phase

### 2. `reorganize_backtests.py` — Backtest Organization
```bash
# Dry run to see plan
python scripts/maintenance/reorganize_backtests.py --dry-run

# Execute reorganization
python scripts/maintenance/reorganize_backtests.py
```
Organizes flat `data/backtests/*.json` files into `data/backtests/{strategy}/*.json`

### 3. `install_scheduled_tasks.ps1` — Windows Task Scheduler
```powershell
# Run as Administrator
.\scripts\maintenance\install_scheduled_tasks.ps1
```
Creates 3 scheduled tasks:
- **Daily 2:00 AM** — Cleanup
- **Weekly Sunday 3:00 AM** — Validation
- **Monthly 1st 4:00 AM** — Full audit

### 4. `.pre-commit-config.yaml` — Git Hooks
```bash
# Install once
pre-commit install

# Run manually
pre-commit run --all-files
```
**Hooks:**
- Ruff lint + format (fast, replaces flake8/black/isort)
- Block files >10MB (except `data/tick/`)
- Block compiled binaries (`.ex5`, `.dll`, `.exe`)
- Block Python cache (`__pycache__`, `.pyc`)
- Validate repo structure
- Check forbidden root files

### 5. `.github/workflows/repo-hygiene.yml` — CI Pipeline
Runs on push, PR, and schedule:
- **Hygiene job** — pre-commit hooks + structure validation
- **Structure job** — Required dirs, forbidden root files, data/tick external, backtests organized
- **Lint job** — Ruff check + format
- **Test job** — pytest

## Quick Start

### 1. Install pre-commit hooks
```bash
pip install pre-commit
pre-commit install
```

### 2. Run daily cleanup manually
```bash
python scripts/maintenance/repo_hygiene.py --daily
```

### 3. Reorganize backtests
```bash
python scripts/maintenance/reorganize_backtests.py --dry-run
python scripts/maintenance/reorganize_backtests.py
```

### 4. Install Windows scheduled tasks (run as Admin)
```powershell
.\scripts\maintenance\install_scheduled_tasks.ps1
```

## CLAUDE.md Rules Enforced

| Rule | Enforcement |
|------|-------------|
| No build artifacts in repo | `.gitignore` + pre-commit + CI |
| No temp/debug scripts at root | Pre-commit + CI structure check |
| Data/tick external | `.gitignore` + CI check |
| Backtests per-strategy subdirs | `reorganize_backtests.py` + CI check |
| Strategy lifecycle (20-50 validated) | `repo_hygiene.py --weekly` reports counts |
| Config-driven (no hardcoded paths) | Structure validation |

## Manual Cleanup (run once)
```powershell
# Remove empty folders (classifier blocked)
Remove-Item .claude, voice, vault/obsidian/02_Backtests, vault/obsidian/03_Patterns, vault/obsidian/04_Regimes, vault/obsidian/05_Firms, vault/obsidian/06_Books, vault/obsidian/07_Sessions, vault/obsidian/08_Kill_Conditions -Force -Recurse

# Move tick data external
Move-Item data/tick D:/Trishul_Data/tick -Force

# Update config/instruments.yaml with new tick data path
```