"""
DocumentationAgent

Specialist agent reviewing documentation, docstrings, type annotations, and README updates.
"""

from __future__ import annotations

from typing import Optional
from app.agents.pr_ingestor.models import PRContext
from app.agents.review_planner.models import ReviewPlan
from app.agents.specialist.base_agent import BaseSpecialistAgent


class DocumentationAgent(BaseSpecialistAgent):
    """
    Scans PR changes for missing, incomplete, or outdated docstrings and documentation.
    """

    @property
    def agent_name(self) -> str:
        return "DocumentationAgent"

    @property
    def agent_key(self) -> str:
        return "documentation_agent"

    @property
    def category_filter(self) -> str:
        return "documentation"

    def _build_prompt(self, pr_context: PRContext, review_plan: Optional[ReviewPlan] = None) -> str:
        diff_text = self._format_pr_diffs(pr_context)
        focus_info = ""
        if review_plan and review_plan.focus_areas:
            focus_info = f"\nFocus Areas for this review:\n" + "\n".join(f"- {a}" for a in review_plan.focus_areas)

        return f"""You are the DocumentationAgent, an expert technical writer and developer documentation specialist.
Your sole mission is to ensure that code changes are well-documented, public interfaces are explained, type annotations are present, and documentation (like READMEs) is updated.

Analyze the following pull request:
Repository: {pr_context.repo_full_name}
Title: {pr_context.title}
Description: {pr_context.description or 'No description provided'}
{focus_info}

Here is the diff:
{diff_text}

Analyze the changes carefully and identify:
1. Missing or incomplete docstrings on public modules, classes, and functions/methods.
2. Incomplete or missing type hints (type annotations) on function parameters and return types.
3. Outdated or misleading code comments that do not match the modified code behavior.
4. Missing updates to documentation files (like README.md, OpenAPI specs, or markdown guides) when APIs or behaviors are altered.
5. Typographical errors in documentation, docstrings, or print statements.

Focus strictly on documentation, comments, and type hints. Do not report performance or security concerns unless they arise from incorrect documentation.

For each finding, provide:
- The target file path and line number (be precise).
- A severity rating (warning, info).
- A clear explanation of what is missing or wrong in the documentation.
- The offending code snippet.
- An actionable code suggestion or fix (e.g. proposed docstring).
- A confidence level between 0.0 and 1.0.
"""
