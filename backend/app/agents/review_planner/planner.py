"""
ReviewPlanner Agent

Orchestrates all planning sub-steps and produces the final ReviewPlan:

  1. Risk Scoring  — assess every file, identify high-risk set
  2. Complexity Scoring — score PR 1–5, gather contributing factors
  3. Depth Decision — shallow / standard / deep based on score + risk
  4. Agent Selection — pick and order downstream reviewer agents
  5. Token Estimation — budget tokens, recommend model tier
  6. Focus Areas — derive human-readable review priorities

The ReviewPlan is the primary input consumed by the LangGraph orchestrator
to dispatch and coordinate the specialist reviewer agents.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from app.agents.pr_ingestor.models import PRContext
from app.agents.review_planner.agent_selector import select_agents
from app.agents.review_planner.complexity_scorer import compute_complexity
from app.agents.review_planner.models import (
    ComplexityFactor,
    ReviewAgent,
    ReviewDepth,
    ReviewPlan,
    RiskReason,
)
from app.agents.review_planner.risk_scorer import assess_files
from app.agents.review_planner.token_estimator import estimate_tokens

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Depth decision matrix
#
#  Complexity  | High-risk files | Depth
#  ----------- | --------------- | --------
#  1           | 0               | shallow
#  1–2         | 0               | standard  (if draft or many comments)
#  2–3         | any             | standard
#  4           | any             | deep
#  5           | any             | deep
#  any         | security file   | deep (override)
# ---------------------------------------------------------------------------

_DEPTH_MAP: Dict[int, ReviewDepth] = {
    1: ReviewDepth.SHALLOW,
    2: ReviewDepth.STANDARD,
    3: ReviewDepth.STANDARD,
    4: ReviewDepth.DEEP,
    5: ReviewDepth.DEEP,
}

_SECURITY_REASONS = {
    RiskReason.AUTH_CODE,
    RiskReason.CRYPTO_CODE,
    RiskReason.SECRET_EXPOSURE,
    RiskReason.PAYMENT_CODE,
    RiskReason.SECURITY_CONFIG,
}


class ReviewPlanner:
    """
    Stateless planning agent.

    Usage (standalone):
        planner = ReviewPlanner()
        plan = planner.plan(pr_context)

    Usage (LangGraph node):
        node_fn = ReviewPlanner().as_node()
        # Add to graph: graph.add_node("review_planner", node_fn)
    """

    PLANNER_VERSION = "1.0.0"

    # ── Public API ────────────────────────────────────────────────────────────

    def plan(self, pr_context: PRContext) -> ReviewPlan:
        """
        Produce a ReviewPlan from a fully assembled PRContext.

        Args:
            pr_context: Output of PRIngestorAgent.

        Returns:
            ReviewPlan ready for the LangGraph orchestrator.
        """
        logger.info(
            "[ReviewPlanner] Planning review for %s PR#%d head=%s",
            pr_context.repo_full_name,
            pr_context.number,
            pr_context.head_sha[:8],
        )

        # ── Step 1: Risk scoring ──────────────────────────────────────────────
        file_assessments = assess_files(pr_context)
        high_risk = [fa for fa in file_assessments if fa.is_high_risk]
        high_risk_files = [fa.filename for fa in high_risk]
        high_risk_count = len(high_risk)

        logger.info("[ReviewPlanner] High-risk files: %d/%d", high_risk_count, len(file_assessments))

        # ── Step 2: Complexity scoring ────────────────────────────────────────
        complexity = compute_complexity(pr_context, high_risk_count)
        logger.info("[ReviewPlanner] Complexity: %d/5 — %s", complexity.score, complexity.rationale)

        # ── Step 3: Review depth ──────────────────────────────────────────────
        depth = self._decide_depth(complexity.score, high_risk, pr_context)
        logger.info("[ReviewPlanner] Review depth: %s", depth.value)

        # ── Step 4: Agent selection ───────────────────────────────────────────
        selected_agents = select_agents(
            depth=depth,
            complexity_score=complexity.score,
            file_assessments=file_assessments,
            languages=pr_context.languages,
            has_description=bool(pr_context.description and pr_context.description.strip()),
            changed_filenames=[f.filename for f in pr_context.changed_files],
        )
        logger.info("[ReviewPlanner] Selected agents: %s", [a.value for a in selected_agents])

        # ── Step 5: Token estimation ──────────────────────────────────────────
        token_estimate = estimate_tokens(pr_context)
        logger.info(
            "[ReviewPlanner] Token estimate: %d total, model=%s, chunks=%d",
            token_estimate.total_estimate,
            token_estimate.recommended_model,
            token_estimate.estimated_chunks,
        )

        # ── Step 6: Focus areas (human-readable priorities) ───────────────────
        focus_areas = self._derive_focus_areas(
            complexity, high_risk, selected_agents, pr_context
        )

        return ReviewPlan(
            repo_full_name=pr_context.repo_full_name,
            pr_number=pr_context.number,
            head_sha=pr_context.head_sha,
            provider=pr_context.provider.value,
            depth=depth,
            complexity=complexity,
            selected_agents=selected_agents,
            file_assessments=file_assessments,
            high_risk_files=high_risk_files,
            token_estimate=token_estimate,
            focus_areas=focus_areas,
            planner_version=self.PLANNER_VERSION,
        )

    def as_node(self):
        """
        Return a LangGraph-compatible synchronous node function.

        Expected state keys (in):
          - pr_context (PRContext)

        Injected state keys (out):
          - review_plan (ReviewPlan)
        """
        def _node(state: Dict[str, Any]) -> Dict[str, Any]:
            pr_context: PRContext = state["pr_context"]
            review_plan = self.plan(pr_context)
            return {**state, "review_plan": review_plan}

        return _node

    # ── Private helpers ───────────────────────────────────────────────────────

    @staticmethod
    def _decide_depth(
        score: int,
        high_risk: list,
        pr_context: PRContext,
    ) -> ReviewDepth:
        """
        Apply the depth decision matrix with override rules.
        """
        # Override: any security-critical file → always deep
        all_risk_reasons = {r for fa in high_risk for r in fa.reasons}
        if all_risk_reasons & _SECURITY_REASONS:
            return ReviewDepth.DEEP

        # Override: draft PRs → shallow unless already critical
        if pr_context.is_draft and score <= 2:
            return ReviewDepth.SHALLOW

        return _DEPTH_MAP.get(score, ReviewDepth.STANDARD)

    @staticmethod
    def _derive_focus_areas(
        complexity,
        high_risk,
        selected_agents: List[ReviewAgent],
        pr_context: PRContext,
    ) -> List[str]:
        """
        Build a human-readable list of what the review should focus on.
        """
        areas: List[str] = []

        factor_messages = {
            ComplexityFactor.SECURITY_SENSITIVE:    "Security: audit auth, crypto, and secret handling",
            ComplexityFactor.MIGRATION_PRESENT:     "Database: verify migration is reversible and non-destructive",
            ComplexityFactor.HIGH_CHURN:            "Churn: validate that deletions don't break callers",
            ComplexityFactor.CROSS_CUTTING_CHANGES: "Architecture: ensure changes are cohesive across modules",
            ComplexityFactor.MULTIPLE_LANGUAGES:    "Polyglot: check consistency of contracts across language boundaries",
            ComplexityFactor.LARGE_DIFF:            "Size: focus on the highest-impact changed areas",
            ComplexityFactor.HIGH_RISK_FILES:       "Risk files: give extra scrutiny to flagged files",
        }
        for factor, message in factor_messages.items():
            if factor in complexity.factors:
                areas.append(message)

        # Agent-driven focus hints
        if ReviewAgent.TEST_COVERAGE in selected_agents:
            areas.append("Tests: identify missing unit/integration test coverage")
        if ReviewAgent.DEPENDENCY in selected_agents:
            areas.append("Dependencies: check for vulnerable or unnecessary package changes")
        if ReviewAgent.INFRASTRUCTURE in selected_agents:
            areas.append("Infrastructure: review IaC changes for resource safety and blast radius")
        if ReviewAgent.DOCUMENTATION in selected_agents:
            if not (pr_context.description and pr_context.description.strip()):
                areas.append("Documentation: PR description is missing — request explanation of intent")

        # Generic fallback
        if not areas:
            areas.append("Standard review: logic correctness, error handling, code style")

        return areas
