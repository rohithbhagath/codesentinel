"""
Specialist Agents Module

Exposes all specialist reviewers and findings models.
"""

from __future__ import annotations

from app.agents.specialist.models import AgentFinding, AgentResult, Severity
from app.agents.specialist.base_agent import BaseSpecialistAgent
from app.agents.specialist.bug_detector import BugDetectorAgent
from app.agents.specialist.security_audit import SecurityAuditAgent
from app.agents.specialist.performance import PerformanceAgent
from app.agents.specialist.code_quality import CodeQualityAgent
from app.agents.specialist.test_coverage import TestCoverageAgent
from app.agents.specialist.architecture import ArchitectureAgent
from app.agents.specialist.documentation import DocumentationAgent

__all__ = [
    "AgentFinding",
    "AgentResult",
    "Severity",
    "BaseSpecialistAgent",
    "BugDetectorAgent",
    "SecurityAuditAgent",
    "PerformanceAgent",
    "CodeQualityAgent",
    "TestCoverageAgent",
    "ArchitectureAgent",
    "DocumentationAgent",
]
