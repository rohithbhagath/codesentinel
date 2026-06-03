"""
BugDetectorAgent

Specialist agent searching for logic bugs, null pointer dereferences, incorrect exception handling,
off-by-one errors, and general correctness issues.
"""

from __future__ import annotations

from typing import Optional
from app.agents.pr_ingestor.models import PRContext
from app.agents.review_planner.models import ReviewPlan
from app.agents.specialist.base_agent import BaseSpecialistAgent


class BugDetectorAgent(BaseSpecialistAgent):
    """
    Scans PR changes for logical errors, correctness, edge cases, and runtime bugs.
    """

    @property
    def agent_name(self) -> str:
        return "BugDetectorAgent"

    @property
    def agent_key(self) -> str:
        return "logic_agent"

    @property
    def category_filter(self) -> str:
        return "bug"

    def _build_prompt(self, pr_context: PRContext, review_plan: Optional[ReviewPlan] = None) -> str:
        diff_text = self._format_pr_diffs(pr_context)
        focus_info = ""
        if review_plan and review_plan.focus_areas:
            focus_info = f"\nFocus Areas for this review:\n" + "\n".join(f"- {a}" for a in review_plan.focus_areas)

        return f"""You are the BugDetectorAgent, an expert senior software engineer and static analysis specialist.
Your sole mission is to find functional bugs, correctness issues, runtime failures, and logic errors in the code changes.

Analyze the following pull request:
Repository: {pr_context.repo_full_name}
Title: {pr_context.title}
Description: {pr_context.description or 'No description provided'}
{focus_info}

Here is the diff:
{diff_text}

Analyze the changes carefully and identify:
1. Logic errors (off-by-one errors, incorrect boolean algebra, variables bound to wrong scopes).
2. Null pointer/None reference issues (calling methods on variables that could be None without safety checks).
3. Exception handling bugs (swallowing critical exceptions, empty try-except blocks, missing cleanup in finally clauses).
4. Edge cases (empty arrays, negative integers, overflow/underflow, missing validations for API/method arguments).
5. Unreachable or redundant code blocks.

Focus strictly on bugs and correctness. Do not report general formatting or documentation issues unless they cause functional bugs.

For each finding, provide:
- The target file path and line number (be precise).
- A severity rating (critical, error, warning, info).
- A clear explanation of what the bug is and why it happens.
- The offending code snippet.
- An actionable code suggestion or fix.
- A confidence level between 0.0 and 1.0.
"""
