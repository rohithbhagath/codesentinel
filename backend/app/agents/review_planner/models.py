"""
ReviewPlanner Agent — Models

All data structures produced by the ReviewPlanner:

  ReviewDepth        — shallow / standard / deep
  ReviewAgent        — enumeration of available downstream agents
  FileRiskAssessment — per-file risk scoring + reason codes
  ComplexityScore    — numeric score (1–5) with contributing factors
  TokenEstimate      — token budget breakdown for the review
  ReviewPlan         — top-level output consumed by the orchestrator
"""

from __future__ import annotations

from enum import Enum
from typing import Dict, List, Optional, Set
from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class ReviewDepth(str, Enum):
    """How thorough the review should be."""
    SHALLOW  = "shallow"   # Fast scan: docs, trivial style changes
    STANDARD = "standard"  # Normal review: logic, tests, patterns
    DEEP     = "deep"      # Thorough: security, architecture, migrations


class ReviewAgent(str, Enum):
    """
    Downstream specialist agents that can be selected for a review.
    The planner selects a subset based on the PR contents.
    """
    SECURITY      = "security_agent"       # SAST, injection, secrets, auth
    SQL           = "sql_agent"            # SQL injection, migrations, query perf
    INFRASTRUCTURE= "infra_agent"          # Kubernetes, Terraform, Dockerfile
    LOGIC         = "logic_agent"          # Business logic, complexity, bugs
    STYLE         = "style_agent"          # Formatting, naming, conventions
    TEST_COVERAGE = "test_coverage_agent"  # Missing tests, test quality
    DEPENDENCY    = "dependency_agent"     # Package upgrades, vulnerability scan
    DOCUMENTATION = "documentation_agent" # Docstrings, changelog, READMEs


class RiskReason(str, Enum):
    """Reason codes explaining why a file was flagged as high risk."""
    AUTH_CODE         = "auth_code"
    CRYPTO_CODE       = "crypto_code"
    SECRET_EXPOSURE   = "secret_exposure"
    DATABASE_MIGRATION= "database_migration"
    PAYMENT_CODE      = "payment_code"
    INFRASTRUCTURE    = "infrastructure"
    PUBLIC_API        = "public_api"
    SECURITY_CONFIG   = "security_config"
    LARGE_DIFF        = "large_diff"
    MANY_HUNKS        = "many_hunks"
    NOVEL_FILE        = "novel_file"       # Newly added file (no history)
    DELETED_FILE      = "deleted_file"     # Deletes may break callers
    DEPENDENCY_CHANGE = "dependency_change"


class ComplexityFactor(str, Enum):
    """Individual factors that contribute to the overall complexity score."""
    MANY_FILES            = "many_files"
    LARGE_DIFF            = "large_diff"
    HIGH_CHURN            = "high_churn"
    MULTIPLE_LANGUAGES    = "multiple_languages"
    HIGH_RISK_FILES       = "high_risk_files"
    MANY_HUNKS            = "many_hunks"
    CROSS_CUTTING_CHANGES = "cross_cutting_changes"
    MIGRATION_PRESENT     = "migration_present"
    SECURITY_SENSITIVE    = "security_sensitive"
    TRIVIAL_CHANGES       = "trivial_changes"    # Reduces score
    DOC_ONLY              = "doc_only"           # Reduces score


# ---------------------------------------------------------------------------
# Sub-models
# ---------------------------------------------------------------------------

class FileRiskAssessment(BaseModel):
    """Risk assessment for a single changed file."""
    filename:   str
    risk_score: float = Field(ge=0.0, le=1.0, description="Normalised 0–1 risk score")
    is_high_risk: bool = False
    reasons:    List[RiskReason] = Field(default_factory=list)
    agent_hints: List[ReviewAgent] = Field(
        default_factory=list,
        description="Agents specifically recommended for this file"
    )


class ComplexityScore(BaseModel):
    """Complexity analysis of the overall PR."""
    score: int = Field(ge=1, le=5, description="Complexity from 1 (trivial) to 5 (critical)")
    factors: List[ComplexityFactor] = Field(
        default_factory=list,
        description="Factors that drove the score up or down"
    )
    rationale: str = Field(description="Human-readable explanation of the score")

    # Raw signals used for scoring
    total_files_changed: int = 0
    total_lines_added:   int = 0
    total_lines_removed: int = 0
    total_hunks:         int = 0
    languages_detected:  List[str] = Field(default_factory=list)
    high_risk_file_count: int = 0


class TokenEstimate(BaseModel):
    """
    Token budget estimation for running the review.
    Used to choose the right model tier and chunking strategy.
    """
    diff_tokens:      int = Field(description="Estimated tokens consumed by raw diffs")
    context_tokens:   int = Field(description="Tokens for PR metadata, title, description, commits")
    prompt_tokens:    int = Field(description="System prompt + instructions overhead")
    total_estimate:   int = Field(description="Total estimated tokens (sum)")
    fits_32k:         bool = Field(description="True if fits in a 32k context window")
    fits_128k:        bool = Field(description="True if fits in a 128k context window")
    recommended_model: str = Field(description="Suggested model tier based on token budget")
    chunking_required: bool = Field(description="True if diffs must be split across multiple calls")
    estimated_chunks:  int = Field(1, description="Number of chunks if chunking is required")

    # Cost projection (rough estimate at $0.003/1k input tokens for GPT-4o tier)
    estimated_cost_usd: float = Field(0.0, description="Rough cost estimate in USD")


# ---------------------------------------------------------------------------
# ReviewPlan — top-level output
# ---------------------------------------------------------------------------

class ReviewPlan(BaseModel):
    """
    The complete plan produced by the ReviewPlanner for a single PR/MR.
    Consumed by the LangGraph orchestrator to dispatch review agents.
    """
    # Identity
    repo_full_name: str
    pr_number:      int
    head_sha:       str
    provider:       str

    # Depth decision
    depth: ReviewDepth = Field(description="Review thoroughness level")

    # Complexity analysis
    complexity: ComplexityScore

    # Selected agents (ordered by priority)
    selected_agents: List[ReviewAgent] = Field(
        description="Agents to run, in recommended execution order"
    )

    # File-level risk map
    file_assessments: List[FileRiskAssessment] = Field(default_factory=list)
    high_risk_files:  List[str] = Field(
        default_factory=list,
        description="Filenames deemed high-risk (convenience list)"
    )

    # Token budget
    token_estimate: TokenEstimate

    # Focus areas for agents
    focus_areas: List[str] = Field(
        default_factory=list,
        description="Human-readable areas the review should focus on"
    )

    # Planner metadata
    planner_version: str = "1.0.0"
    notes: Optional[str] = None

    @property
    def is_security_review(self) -> bool:
        return ReviewAgent.SECURITY in self.selected_agents

    @property
    def agent_names(self) -> List[str]:
        return [a.value for a in self.selected_agents]
