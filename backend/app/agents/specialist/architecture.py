"""
ArchitectureAgent

Specialist agent reviewing structural design, SOLID principles, circular dependencies,
and abstraction coupling.
"""

from __future__ import annotations

from typing import Optional
from app.agents.pr_ingestor.models import PRContext
from app.agents.review_planner.models import ReviewPlan
from app.agents.specialist.base_agent import BaseSpecialistAgent


class ArchitectureAgent(BaseSpecialistAgent):
    """
    Scans PR changes for structural code flaws, design pattern issues, coupling, and SOLID violations.
    """

    @property
    def agent_name(self) -> str:
        return "ArchitectureAgent"

    @property
    def agent_key(self) -> str:
        return "architecture_agent"

    @property
    def category_filter(self) -> str:
        return "architecture"

    def _is_selected(self, review_plan: ReviewPlan) -> bool:
        """
        Runs if logic_agent or architecture_agent is selected.
        """
        selected_values = [a.value for a in review_plan.selected_agents]
        return (
            "logic_agent" in selected_values
            or "architecture_agent" in selected_values
            or self.agent_name.lower() in selected_values
        )

    def _build_prompt(self, pr_context: PRContext, review_plan: Optional[ReviewPlan] = None) -> str:
        diff_text = self._format_pr_diffs(pr_context)
        focus_info = ""
        if review_plan and review_plan.focus_areas:
            focus_info = f"\nFocus Areas for this review:\n" + "\n".join(f"- {a}" for a in review_plan.focus_areas)

        return f"""You are the ArchitectureAgent, an expert software architect and systems design specialist.
Your sole mission is to analyze codebase structure, module relationships, layering consistency, and object-oriented or functional design principles (like SOLID).

Analyze the following pull request:
Repository: {pr_context.repo_full_name}
Title: {pr_context.title}
Description: {pr_context.description or 'No description provided'}
{focus_info}

Here is the diff:
{diff_text}

Analyze the changes carefully and identify:
1. Violation of SOLID principles (e.g. classes with multiple responsibilities, closed-to-extension, tight subclass coupling).
2. Tight coupling or circular dependencies between packages, modules, or layers (e.g. database logic leaking into controllers).
3. Abstraction leaks (exposing database implementation details or internal schemas in external APIs).
4. Misuse of design patterns or use of anti-patterns (e.g. global state variables, singleton misconfigurations).
5. Violations of standard project layout or dependency rules.

Focus strictly on architecture, module boundaries, decoupling, and high-level design. Do not report general syntax lint findings.

For each finding, provide:
- The target file path and line number (be precise).
- A severity rating (warning, error, critical).
- A clear explanation of the architectural issue and its impact on codebase maintenance.
- The offending code snippet.
- An actionable design/code suggestion or fix.
- A confidence level between 0.0 and 1.0.
"""
