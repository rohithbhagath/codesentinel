"""
Claude Sonnet Review Engine

Exposes the ClaudeReviewEngine for performing structured code reviews,
and formatting utilities for review comments.
"""

from app.llm.client import ClaudeReviewEngine
from app.llm.formatter import (
    format_severity_badge,
    format_fix_suggestion,
    format_comment_body,
    enforce_approval_logic,
)

__all__ = [
    "ClaudeReviewEngine",
    "format_severity_badge",
    "format_fix_suggestion",
    "format_comment_body",
    "enforce_approval_logic",
]
