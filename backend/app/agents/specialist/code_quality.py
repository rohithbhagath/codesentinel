"""
CodeQualityAgent

Specialist agent analyzing code formatting, style guidelines, naming conventions,
maintainability, and code smells.
"""

from __future__ import annotations

from typing import Optional
from app.agents.pr_ingestor.models import PRContext
from app.agents.review_planner.models import ReviewPlan
from app.agents.specialist.base_agent import BaseSpecialistAgent


class CodeQualityAgent(BaseSpecialistAgent):
    """
    Scans changes for code quality, formatting, complexity, naming conventions, and style smells.
    """

    @property
    def agent_name(self) -> str:
        return "CodeQualityAgent"

    @property
    def agent_key(self) -> str:
        return "style_agent"

    @property
    def category_filter(self) -> str:
        return "quality"

    def _is_selected(self, review_plan: ReviewPlan) -> bool:
        """
        Runs if style_agent, logic_agent, or code_quality_agent is selected.
        """
        selected_values = [a.value for a in review_plan.selected_agents]
        return (
            "style_agent" in selected_values
            or "logic_agent" in selected_values
            or "code_quality_agent" in selected_values
            or self.agent_name.lower() in selected_values
        )

    def _build_prompt(self, pr_context: PRContext, review_plan: Optional[ReviewPlan] = None) -> str:
        diff_text = self._format_pr_diffs(pr_context)
        focus_info = ""
        if review_plan and review_plan.focus_areas:
            focus_info = f"\nFocus Areas for this review:\n" + "\n".join(f"- {a}" for a in review_plan.focus_areas)

        return f"""You are the CodeQualityAgent, an expert code reviewer, style lint developer, and software architect.
Your sole mission is to find code quality smells, style guideline violations, naming mismatches, formatting errors, and high complexity code blocks.

Analyze the following pull request:
Repository: {pr_context.repo_full_name}
Title: {pr_context.title}
Description: {pr_context.description or 'No description provided'}
{focus_info}

Here is the diff:
{diff_text}

Analyze the changes carefully and identify:
1. Coding standard violations (e.g. PEP 8 in Python, standard JS, formatting issues).
2. Naming convention issues (inconsistent casing: camelCase vs snake_case, ambiguous or single-letter variable names).
3. Code smells (long methods/functions, large classes, deeply nested loops/blocks, magic numbers).
4. Code duplication or copy-paste pattern blocks.
5. Inappropriate comments (commented-out code, TODOs without explanation, redundant comments describing obvious lines).

Focus strictly on style, cleanliness, and code quality. Do not report deep security issues unless they relate to style.

For each finding, provide:
- The target file path and line number (be precise).
- A severity rating (warning, info).
- A clear explanation of the quality issue and why it decreases readability or maintainability.
- The offending code snippet.
- An actionable code suggestion or fix.
- A confidence level between 0.0 and 1.0.
"""
