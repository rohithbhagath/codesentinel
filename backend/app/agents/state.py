"""
LangGraph Review State

Defines the TypedDict schema used to carry context, planner decisions, specialist findings,
and static analysis outcomes throughout the CodeSentinel review workflow.
"""

from __future__ import annotations

import operator
from typing import Annotated, Any, Dict, List, Optional
from typing_extensions import TypedDict
from app.agents.pr_ingestor.models import PRContext
from app.agents.review_planner.models import ReviewPlan
from app.agents.specialist.models import AgentFinding, AgentResult
from app.static_analysis.models import StaticAnalysisResult


class ReviewState(TypedDict):
    """
    State definition for the CodeSentinel LangGraph workflow.
    """
    # ── Job / Input Metadata ──────────────────────────────────────────────────
    provider: str
    repo_full_name: str
    number: int
    installation_id: Optional[int]
    review_job_id: Optional[str]

    # ── Aggregated PR Data and Review Plan ──────────────────────────────────
    pr_context: Optional[PRContext]
    review_plan: Optional[ReviewPlan]

    # ── Specialist Agent Findings (Parallel Branches) ─────────────────────────
    # We use operator.add to combine findings from concurrent agent nodes
    specialist_findings: Annotated[List[AgentFinding], operator.add]
    specialist_results: Annotated[List[AgentResult], operator.add]

    # ── Static Analysis tool runs ─────────────────────────────────────────────
    # Maps tool name to run results
    static_analysis_results: Dict[str, StaticAnalysisResult]

    # ── Final Synthesized Output ──────────────────────────────────────────────
    final_findings: List[AgentFinding]
    summary: str
    verdict: str  # 'approved', 'request_changes', 'comment'
