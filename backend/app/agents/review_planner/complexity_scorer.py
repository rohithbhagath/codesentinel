"""
Complexity Scorer

Produces a numeric complexity score from 1 (trivial) to 5 (critical)
for a pull request, based on objective diff metrics and risk signals.

Scoring model:
  - Start at baseline score 1.0
  - Accumulate weighted factor contributions (positive = more complex)
  - Deduct for clearly trivial patterns (doc-only, config-only)
  - Clamp final score to [1, 5] and round to nearest integer

The score drives the depth decision (shallow / standard / deep) and
the token budget allocation in the planner.
"""

from __future__ import annotations

from typing import List, Set, Tuple

from app.agents.pr_ingestor.models import PRContext
from app.agents.review_planner.models import (
    ComplexityFactor,
    ComplexityScore,
)

# ---------------------------------------------------------------------------
# Thresholds — these are tunable without changing logic
# ---------------------------------------------------------------------------

# File count thresholds
_FILES_MEDIUM  =  5   # ≥ this → MANY_FILES (+)
_FILES_HIGH    = 20   # ≥ this → extra weight

# Line change thresholds (additions + deletions total)
_LINES_MEDIUM  =  100
_LINES_HIGH    =  500
_LINES_CRITICAL = 2000

# Hunk count thresholds
_HUNKS_MEDIUM  =  10
_HUNKS_HIGH    =  40

# Language count
_LANG_MULTI    =  3   # ≥ this → MULTIPLE_LANGUAGES

# Risk file thresholds
_RISK_FILES_MEDIUM = 1
_RISK_FILES_HIGH   = 3

# Extensions considered "documentation / trivial"
_DOC_EXTENSIONS = {".md", ".rst", ".txt", ".mdx", ".adoc"}
_CONFIG_EXTENSIONS = {".yml", ".yaml", ".json", ".toml", ".ini", ".cfg", ".conf"}

# Patterns indicating a migration is present
_MIGRATION_PATH_TOKENS = {"migration", "migrations", "alembic", "flyway", "liquibase"}


def compute_complexity(
    pr_context: PRContext,
    high_risk_file_count: int,
) -> ComplexityScore:
    """
    Compute a 1–5 complexity score for the PR.

    Args:
        pr_context:           Fully assembled PRContext.
        high_risk_file_count: Number of files already flagged as high-risk
                              by the RiskScorer (avoids duplicating logic here).

    Returns:
        ComplexityScore with score, contributing factors, and raw metrics.
    """
    files   = pr_context.changed_files
    n_files = len(files)
    n_lines = pr_context.total_additions + pr_context.total_deletions
    n_hunks = sum(len(f.hunks) for f in files)
    langs   = pr_context.languages          # already deduplicated

    factors: Set[ComplexityFactor] = set()
    score   = 1.0                           # baseline

    # ── File count ───────────────────────────────────────────────────────────
    if n_files >= _FILES_HIGH:
        factors.add(ComplexityFactor.MANY_FILES)
        score += 1.2
    elif n_files >= _FILES_MEDIUM:
        factors.add(ComplexityFactor.MANY_FILES)
        score += 0.6

    # ── Lines changed ────────────────────────────────────────────────────────
    if n_lines >= _LINES_CRITICAL:
        factors.add(ComplexityFactor.LARGE_DIFF)
        score += 1.5
    elif n_lines >= _LINES_HIGH:
        factors.add(ComplexityFactor.LARGE_DIFF)
        score += 1.0
    elif n_lines >= _LINES_MEDIUM:
        factors.add(ComplexityFactor.LARGE_DIFF)
        score += 0.4

    # ── Churn (deletion-heavy = risky) ───────────────────────────────────────
    deletions = pr_context.total_deletions
    if deletions > 0 and n_lines > 0 and (deletions / n_lines) > 0.5:
        factors.add(ComplexityFactor.HIGH_CHURN)
        score += 0.5

    # ── Hunk count (scattered changes = complex) ─────────────────────────────
    if n_hunks >= _HUNKS_HIGH:
        factors.add(ComplexityFactor.MANY_HUNKS)
        score += 0.8
    elif n_hunks >= _HUNKS_MEDIUM:
        factors.add(ComplexityFactor.MANY_HUNKS)
        score += 0.3

    # ── Multi-language ────────────────────────────────────────────────────────
    if len(langs) >= _LANG_MULTI:
        factors.add(ComplexityFactor.MULTIPLE_LANGUAGES)
        score += 0.4

    # ── Cross-cutting changes (changes span >3 distinct directory trees) ──────
    top_dirs = _distinct_top_dirs(files)
    if len(top_dirs) >= 4:
        factors.add(ComplexityFactor.CROSS_CUTTING_CHANGES)
        score += 0.6

    # ── High-risk files ───────────────────────────────────────────────────────
    if high_risk_file_count >= _RISK_FILES_HIGH:
        factors.add(ComplexityFactor.HIGH_RISK_FILES)
        factors.add(ComplexityFactor.SECURITY_SENSITIVE)
        score += 1.5
    elif high_risk_file_count >= _RISK_FILES_MEDIUM:
        factors.add(ComplexityFactor.HIGH_RISK_FILES)
        score += 0.8

    # ── Migration present ─────────────────────────────────────────────────────
    if _has_migration(files):
        factors.add(ComplexityFactor.MIGRATION_PRESENT)
        score += 0.8

    # ── Deductions for trivial-only changes ───────────────────────────────────
    all_extensions = {
        f".{f.filename.rsplit('.', 1)[-1]}" if "." in f.filename else ""
        for f in files
    }
    if all_extensions and all_extensions.issubset(_DOC_EXTENSIONS):
        factors.add(ComplexityFactor.DOC_ONLY)
        score -= 1.5

    # ── Clamp to [1, 5] and round ─────────────────────────────────────────────
    final = max(1, min(5, round(score)))

    return ComplexityScore(
        score=final,
        factors=sorted(factors, key=lambda f: f.value),
        rationale=_build_rationale(final, factors),
        total_files_changed=n_files,
        total_lines_added=pr_context.total_additions,
        total_lines_removed=pr_context.total_deletions,
        total_hunks=n_hunks,
        languages_detected=langs,
        high_risk_file_count=high_risk_file_count,
    )


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

def _distinct_top_dirs(files) -> Set[str]:
    dirs: Set[str] = set()
    for f in files:
        parts = f.filename.split("/")
        if len(parts) >= 2:
            dirs.add(parts[0])
        else:
            dirs.add(".")
    return dirs


def _has_migration(files) -> bool:
    for f in files:
        parts = set(f.filename.lower().replace("\\", "/").split("/"))
        if parts & _MIGRATION_PATH_TOKENS:
            return True
        if f.filename.lower().endswith(".sql"):
            return True
    return False


def _build_rationale(score: int, factors: Set[ComplexityFactor]) -> str:
    labels = {
        ComplexityFactor.MANY_FILES:            "many changed files",
        ComplexityFactor.LARGE_DIFF:            "large diff size",
        ComplexityFactor.HIGH_CHURN:            "high deletion ratio",
        ComplexityFactor.MULTIPLE_LANGUAGES:    "multiple languages",
        ComplexityFactor.HIGH_RISK_FILES:       "high-risk files present",
        ComplexityFactor.MANY_HUNKS:            "many scattered hunks",
        ComplexityFactor.CROSS_CUTTING_CHANGES: "cross-cutting changes",
        ComplexityFactor.MIGRATION_PRESENT:     "database migration included",
        ComplexityFactor.SECURITY_SENSITIVE:    "security-sensitive code",
        ComplexityFactor.DOC_ONLY:              "documentation-only changes",
    }
    if not factors:
        return f"Complexity {score}/5 — standard change with no notable risk factors."

    pos = [labels[f] for f in factors if f != ComplexityFactor.DOC_ONLY and f in labels]
    neg = [labels[f] for f in factors if f == ComplexityFactor.DOC_ONLY and f in labels]

    parts = []
    if pos:
        parts.append("Drivers: " + ", ".join(pos))
    if neg:
        parts.append("Mitigants: " + ", ".join(neg))

    return f"Complexity {score}/5 — " + ". ".join(parts) + "."
