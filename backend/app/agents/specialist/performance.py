"""
PerformanceAgent

Specialist agent searching for performance bottlenecks, resource leaks, N+1 query issues,
and synchronous blocking calls in asynchronous code.
"""

from __future__ import annotations

from typing import Optional
from app.agents.pr_ingestor.models import PRContext
from app.agents.review_planner.models import ReviewPlan
from app.agents.specialist.base_agent import BaseSpecialistAgent


class PerformanceAgent(BaseSpecialistAgent):
    """
    Scans code changes for resource leaks, N+1 database queries, and async-blocking code.
    """

    @property
    def agent_name(self) -> str:
        return "PerformanceAgent"

    @property
    def agent_key(self) -> str:
        return "performance_agent"

    @property
    def category_filter(self) -> str:
        return "performance"

    def _is_selected(self, review_plan: ReviewPlan) -> bool:
        """
        Runs if logic_agent, sql_agent, or performance_agent is in the selected agents list.
        """
        selected_values = [a.value for a in review_plan.selected_agents]
        return (
            "logic_agent" in selected_values
            or "sql_agent" in selected_values
            or "performance_agent" in selected_values
            or self.agent_name.lower() in selected_values
        )

    def _build_prompt(self, pr_context: PRContext, review_plan: Optional[ReviewPlan] = None) -> str:
        diff_text = self._format_pr_diffs(pr_context)
        focus_info = ""
        if review_plan and review_plan.focus_areas:
            focus_info = f"\nFocus Areas for this review:\n" + "\n".join(f"- {a}" for a in review_plan.focus_areas)

        return f"""You are the PerformanceAgent, an expert systems engineer and performance optimization specialist.
Your sole mission is to identify code efficiency issues, resource leaks, blocking IO, and database scaling bottlenecks.

Analyze the following pull request:
Repository: {pr_context.repo_full_name}
Title: {pr_context.title}
Description: {pr_context.description or 'No description provided'}
{focus_info}

Here is the diff:
{diff_text}

Analyze the changes carefully and identify:
1. Blocking I/O or cpu-bound computations in async handlers (blocking event loop, lack of run_in_executor/to_thread).
2. Database performance bugs (N+1 query loading patterns, missing indexes on query filters, lack of limit constraints).
3. Resource leaks (unclosed sockets, unclosed files, DB connections or HTTP sessions not used inside context managers).
4. Sub-optimal loop logic or algorithmic complexity (O(N^2) loops, redundant calculations, needless object deep-copying).
5. Cache misses or lack of caching/memoization in critical hotpaths.

Focus strictly on performance and resource optimization. Do not report general formatting or security issues.

For each finding, provide:
- The target file path and line number (be precise).
- A severity rating (critical, error, warning, info).
- A clear explanation of the performance impact and why it is a bottleneck.
- The offending code snippet.
- An actionable code suggestion or fix.
- A confidence level between 0.0 and 1.0.
"""
