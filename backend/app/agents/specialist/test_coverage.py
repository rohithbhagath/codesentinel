"""
TestCoverageAgent

Specialist agent checking for unit test coverage, assertion robustness, and mock quality.
"""

from __future__ import annotations

from typing import Optional
from app.agents.pr_ingestor.models import PRContext
from app.agents.review_planner.models import ReviewPlan
from app.agents.specialist.base_agent import BaseSpecialistAgent


class TestCoverageAgent(BaseSpecialistAgent):
    """
    Scans PR changes to verify presence and quality of tests covering new code.
    """
    __test__ = False

    @property
    def agent_name(self) -> str:
        return "TestCoverageAgent"

    @property
    def agent_key(self) -> str:
        return "test_coverage_agent"

    @property
    def category_filter(self) -> str:
        return "test_coverage"

    def _build_prompt(self, pr_context: PRContext, review_plan: Optional[ReviewPlan] = None) -> str:
        diff_text = self._format_pr_diffs(pr_context)
        focus_info = ""
        if review_plan and review_plan.focus_areas:
            focus_info = f"\nFocus Areas for this review:\n" + "\n".join(f"- {a}" for a in review_plan.focus_areas)

        return f"""You are the TestCoverageAgent, a software engineer specialized in software testing, QA, and CI/CD pipelines.
Your sole mission is to ensure that code changes are properly tested, that new features/fixes have coverage, and that test suite code is of high quality.

Analyze the following pull request:
Repository: {pr_context.repo_full_name}
Title: {pr_context.title}
Description: {pr_context.description or 'No description provided'}
{focus_info}

Here is the diff:
{diff_text}

Analyze the changes carefully and identify:
1. Missing unit or integration tests for newly added functions, classes, or modules.
2. Weak or missing assertions (tests that only run code without actually verifying the output or state).
3. Poor mocking practices (mocking too much, mocking the system under test, or using mocks that do not match the real API contracts).
4. Missing test coverage for error/exceptional paths and edge cases identified in the source files.
5. Inappropriate test structure or hardcoded test values (e.g. testing with actual staging/production resources instead of mocks/fakes).

Focus strictly on test coverage and test quality. Do not report general formatting or security issues in source files.

For each finding, provide:
- The target file path and line number of the source code that lacks coverage (or the test code that is flawed).
- A severity rating (error, warning, info).
- A clear explanation of what test coverage or quality is missing.
- The offending/untested code snippet.
- An actionable suggestion of how to test this code (e.g. provide a mock test function snippet).
- A confidence level between 0.0 and 1.0.
"""
