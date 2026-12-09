"""
Trishul Loops — Three Automated Loops

Loop 1: AUDIT AGENT
- Nightly live trade pull from Meta EA
- Compare vs backtest expectations
- Flag regime divergence
- Report only (no modify)

Loop 2: RULES WATCHER
- 6hr firm rule scrape
- Diff detection
- Auto-resimulate affected strategies
- Rank firms by ROI

Loop 3: RESEARCH PIPELINE
- Idea → Code → Backtest → Validate → Deploy
- All 10 gates must pass
- Kill conditions defined before deploy
"""

from loops.research.pipeline import (
    ResearchPipeline,
    Hypothesis,
    PipelineResult,
    GateResult,
    GateStatus,
)

__all__ = [
    'ResearchPipeline',
    'Hypothesis',
    'PipelineResult',
    'GateResult',
    'GateStatus',
]

__version__ = '1.0.0'