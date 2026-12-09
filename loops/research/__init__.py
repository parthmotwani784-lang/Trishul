"""
Loop 3: Research Pipeline — Idea → Code → Backtest → Gate → Deploy
"""

from .pipeline import ResearchPipeline, Hypothesis, PipelineResult, GateResult, GateStatus

__all__ = [
    "ResearchPipeline",
    "Hypothesis",
    "PipelineResult",
    "GateResult",
    "GateStatus",
]