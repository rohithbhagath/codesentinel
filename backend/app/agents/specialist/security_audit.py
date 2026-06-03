"""
SecurityAuditAgent

Specialist agent searching for security vulnerabilities, secrets exposure, injection threats, and crypto issues.
"""

from __future__ import annotations

from typing import Optional
from app.agents.pr_ingestor.models import PRContext
from app.agents.review_planner.models import ReviewPlan
from app.agents.specialist.base_agent import BaseSpecialistAgent


class SecurityAuditAgent(BaseSpecialistAgent):
    """
    Performs security review of the code changes, checking for OWASP top 10 vulnerabilities.
    """

    @property
    def agent_name(self) -> str:
        return "SecurityAuditAgent"

    @property
    def agent_key(self) -> str:
        return "security_agent"

    @property
    def category_filter(self) -> str:
        return "security"

    def _build_prompt(self, pr_context: PRContext, review_plan: Optional[ReviewPlan] = None) -> str:
        diff_text = self._format_pr_diffs(pr_context)
        focus_info = ""
        if review_plan and review_plan.focus_areas:
            focus_info = f"\nFocus Areas for this review:\n" + "\n".join(f"- {a}" for a in review_plan.focus_areas)

        return f"""You are the SecurityAuditAgent, an expert cybersecurity engineer and application security (AppSec) specialist.
Your sole mission is to find security flaws, vulnerabilities, exposed credentials, configuration mistakes, and compliance violations.

Analyze the following pull request:
Repository: {pr_context.repo_full_name}
Title: {pr_context.title}
Description: {pr_context.description or 'No description provided'}
{focus_info}

Here is the diff:
{diff_text}

Analyze the changes carefully and identify:
1. Injection attacks (SQL injection, command injection, shell executions, HTML/XSS vulnerabilities).
2. Exposed credentials, hardcoded secrets, API keys, private keys, or passwords.
3. Insecure cryptographic algorithms, weak random number generation, or poor hashing schemes.
4. Deserialization vulnerabilities (unsafe yaml, pickle, or marshal loads).
5. Path traversal, file write vulnerabilities, or directory escapes.
6. Authorization, authentication, or CORS policy misconfigurations.
7. Vulnerable dependencies or dangerous utility usages (e.g. unsafe temp files).

Focus strictly on security concerns. Do not report general performance or formatting issues.

For each finding, provide:
- The target file path and line number (be precise).
- A severity rating (critical, error, warning, info).
- A clear explanation of the security risk and attack vector.
- The offending code snippet.
- An actionable code suggestion or fix to secure the code.
- A confidence level between 0.0 and 1.0.
"""
