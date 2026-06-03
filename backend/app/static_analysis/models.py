"""
Static Analysis — Models

Defines the Pydantic models for structured findings outputted by static analysis tool runners.
"""

from __future__ import annotations

from typing import List, Optional
from pydantic import BaseModel, Field


class ToolFinding(BaseModel):
    """
    Unified finding structure produced by static analysis tools.
    Maps directly to the backend database 'findings' table.
    """
    tool_name: str = Field(description="Name of the tool that produced this finding (e.g. bandit, semgrep)")
    file_path: str = Field(description="The path to the scanned file (relative to mount root)")
    line_number: Optional[int] = Field(None, description="The 1-based line number (None if file-level)")
    severity: str = Field(description="Severity: info, warning, error, critical")
    category: str = Field(description="Category: security, style, bug, complexity")
    message: str = Field(description="Clear explanation of the static analysis finding")
    code_snippet: Optional[str] = Field(None, description="Offending code snippet")
    suggestion: Optional[str] = Field(None, description="Actionable suggestion to resolve the issue")
    rule_id: Optional[str] = Field(None, description="Specific tool rule ID (e.g. B303 for bandit MD5 use)")


class StaticAnalysisResult(BaseModel):
    """
    Structured outcome of running a static analysis tool.
    Maps directly to the backend database 'static_tool_runs' table.
    """
    tool_name: str = Field(description="Name of the tool executed")
    findings: List[ToolFinding] = Field(default_factory=list, description="Findings found by the tool")
    exit_code: Optional[int] = Field(None, description="Process exit code")
    status: str = Field("success", description="Status of the execution: success, failed")
    stdout: Optional[str] = Field(None, description="Raw tool stdout")
    stderr: Optional[str] = Field(None, description="Raw tool stderr")
