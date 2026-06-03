"""
Agent Selector

Given complexity, review depth, file risk assessments, and language
information, selects and orders the downstream reviewer agents.

Selection rules (deterministic, no randomness):
  1. LOGIC agent is always included (baseline code review)
  2. SECURITY is added when any high-risk file carries a SECURITY hint
     or the complexity score is ≥ 4
  3. SQL is added when migration/SQL files are detected
  4. INFRASTRUCTURE is added when IaC/Dockerfile files are detected
  5. TEST_COVERAGE is added when test files are absent for changed src files
  6. STYLE is added for shallow/standard depth reviews on smaller PRs
  7. DEPENDENCY is added when manifest files changed
  8. DOCUMENTATION is added for doc-only or when description is missing

Agents are returned in recommended execution order (security-first for
critical PRs, logic-first for normal ones).
"""

from __future__ import annotations

from typing import List, Set

from app.agents.review_planner.models import (
    FileRiskAssessment,
    ReviewAgent,
    ReviewDepth,
    RiskReason,
)

# ---------------------------------------------------------------------------
# Language groups
# ---------------------------------------------------------------------------

_SECURITY_SENSITIVE_LANGS: Set[str] = {
    "python", "javascript", "typescript", "tsx", "php", "ruby",
    "go", "java", "kotlin", "swift", "c", "cpp", "rust",
}

_TEST_FILE_PATTERNS = (
    "test_", "_test.", ".test.", ".spec.", "/tests/", "/test/",
    "/spec/", "/__tests__/",
)

_SOURCE_FILE_EXTENSIONS = {
    ".py", ".js", ".ts", ".tsx", ".go", ".java", ".kt", ".rb",
    ".php", ".rs", ".cs", ".swift", ".c", ".cpp", ".scala",
}


def select_agents(
    depth:            ReviewDepth,
    complexity_score: int,
    file_assessments: List[FileRiskAssessment],
    languages:        List[str],
    has_description:  bool,
    changed_filenames: List[str],
) -> List[ReviewAgent]:
    """
    Select and order agents for this review.

    Args:
        depth:              Determined review depth.
        complexity_score:   1–5 complexity score.
        file_assessments:   Per-file risk assessments.
        languages:          Languages detected across the PR.
        has_description:    Whether the PR has a non-empty description.
        changed_filenames:  All changed file paths.

    Returns:
        Ordered list of ReviewAgent values to execute.
    """
    selected: Set[ReviewAgent] = set()

    # ── Aggregate all agent hints from file assessments ──────────────────────
    hint_agents: Set[ReviewAgent] = set()
    risk_reasons: Set[RiskReason] = set()
    for fa in file_assessments:
        if fa.is_high_risk:
            hint_agents.update(fa.agent_hints)
            risk_reasons.update(fa.reasons)

    has_security_risk = (
        RiskReason.AUTH_CODE     in risk_reasons
        or RiskReason.CRYPTO_CODE   in risk_reasons
        or RiskReason.SECRET_EXPOSURE in risk_reasons
        or RiskReason.PAYMENT_CODE  in risk_reasons
        or RiskReason.SECURITY_CONFIG in risk_reasons
    )
    has_sql_risk   = RiskReason.DATABASE_MIGRATION in risk_reasons
    has_infra_risk = RiskReason.INFRASTRUCTURE     in risk_reasons
    has_dep_change = RiskReason.DEPENDENCY_CHANGE  in risk_reasons

    # ── Always include LOGIC ─────────────────────────────────────────────────
    selected.add(ReviewAgent.LOGIC)

    # ── SECURITY ──────────────────────────────────────────────────────────────
    if has_security_risk or complexity_score >= 4 or ReviewAgent.SECURITY in hint_agents:
        selected.add(ReviewAgent.SECURITY)

    # ── SQL / migrations ──────────────────────────────────────────────────────
    if has_sql_risk or ReviewAgent.SQL in hint_agents:
        selected.add(ReviewAgent.SQL)

    # ── Infrastructure ────────────────────────────────────────────────────────
    if has_infra_risk or ReviewAgent.INFRASTRUCTURE in hint_agents:
        selected.add(ReviewAgent.INFRASTRUCTURE)

    # ── Dependencies ──────────────────────────────────────────────────────────
    if has_dep_change or ReviewAgent.DEPENDENCY in hint_agents:
        selected.add(ReviewAgent.DEPENDENCY)

    # ── Test coverage (include if there are source files but no test files) ───
    has_test_files   = any(_is_test_file(f) for f in changed_filenames)
    has_source_files = any(_is_source_file(f) for f in changed_filenames)
    if has_source_files and not has_test_files and depth != ReviewDepth.SHALLOW:
        selected.add(ReviewAgent.TEST_COVERAGE)

    # ── Style (only for shallow/standard; skip for ultra-deep security reviews) ──
    if depth in (ReviewDepth.SHALLOW, ReviewDepth.STANDARD):
        selected.add(ReviewAgent.STYLE)

    # ── Documentation (for deep reviews or PRs missing descriptions) ──────────
    lang_set = set(languages)
    all_doc_langs = {"markdown", "rst", "latex"}
    is_doc_pr = bool(lang_set and lang_set.issubset(all_doc_langs))

    if depth == ReviewDepth.DEEP or not has_description or is_doc_pr:
        selected.add(ReviewAgent.DOCUMENTATION)

    # ── Order agents by execution priority ───────────────────────────────────
    return _order_agents(selected, complexity_score)


def _order_agents(agents: Set[ReviewAgent], complexity: int) -> List[ReviewAgent]:
    """
    Return agents in recommended execution order.
    For critical PRs (score ≥ 4): security first.
    For normal PRs: logic-first, then correctness, then style.
    """
    priority = [
        ReviewAgent.SECURITY,        # always first if present
        ReviewAgent.SQL,             # data safety early
        ReviewAgent.INFRASTRUCTURE,  # infra safety
        ReviewAgent.DEPENDENCY,      # dependency safety
        ReviewAgent.LOGIC,           # core logic
        ReviewAgent.TEST_COVERAGE,   # test quality
        ReviewAgent.STYLE,           # style last (lowest urgency)
        ReviewAgent.DOCUMENTATION,   # docs last
    ]

    if complexity < 4:
        # Logic-first ordering for normal PRs
        priority = [
            ReviewAgent.LOGIC,
            ReviewAgent.TEST_COVERAGE,
            ReviewAgent.SECURITY,
            ReviewAgent.SQL,
            ReviewAgent.INFRASTRUCTURE,
            ReviewAgent.DEPENDENCY,
            ReviewAgent.STYLE,
            ReviewAgent.DOCUMENTATION,
        ]

    return [a for a in priority if a in agents]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _is_test_file(filename: str) -> bool:
    lower = filename.lower()
    return any(pat in lower for pat in _TEST_FILE_PATTERNS)


def _is_source_file(filename: str) -> bool:
    from pathlib import Path
    return Path(filename).suffix.lower() in _SOURCE_FILE_EXTENSIONS
