"""
Semgrep Tool Runner

Configures and parses Semgrep static analysis checks.
"""

from __future__ import annotations

import json
import logging
from typing import List
from app.static_analysis.models import ToolFinding
from app.static_analysis.tool_runners.base_runner import BaseToolRunner

logger = logging.getLogger(__name__)


class SemgrepToolRunner(BaseToolRunner):
    """
    Runner for Semgrep SAST scans.
    """

    @property
    def tool_name(self) -> str:
        return "semgrep"

    @property
    def docker_image(self) -> str:
        return "semgrep/semgrep:latest"

    def get_command(self) -> List[str]:
        # Scan current working directory (.) inside container (/src)
        return ["semgrep", "scan", "--json", "--config", "auto", "--quiet", "."]

    def parse_output(self, stdout: str, stderr: str) -> List[ToolFinding]:
        findings: List[ToolFinding] = []
        if not stdout.strip():
            return findings

        try:
            data = json.loads(stdout)
            results = data.get("results", [])
            for item in results:
                path = item.get("path", "")
                
                # Normalize line number
                start = item.get("start", {})
                line = start.get("line") if start else None
                
                extra = item.get("extra", {})
                message = extra.get("message", "Semgrep finding")
                code = extra.get("lines", "")
                rule_id = item.get("check_id", "semgrep-rule")
                
                # Severity mapping
                raw_sev = extra.get("severity", "WARNING").upper()
                if raw_sev == "ERROR":
                    severity = "error"
                elif raw_sev == "INFO":
                    severity = "info"
                else:
                    severity = "warning"
                
                # Category mapping from metadata
                metadata = extra.get("metadata", {})
                raw_cat = metadata.get("category", "security").lower()
                if raw_cat in ("security", "style", "bug", "complexity"):
                    category = raw_cat
                else:
                    # heuristic categorization
                    if "security" in rule_id.lower() or "owasp" in str(metadata).lower():
                        category = "security"
                    elif "style" in rule_id.lower() or "format" in rule_id.lower():
                        category = "style"
                    else:
                        category = "bug"
                
                suggestion = extra.get("metadata", {}).get("suggested_fix")
                
                findings.append(
                    ToolFinding(
                        tool_name=self.tool_name,
                        file_path=path,
                        line_number=line,
                        severity=severity,
                        category=category,
                        message=message,
                        code_snippet=code,
                        suggestion=suggestion,
                        rule_id=rule_id,
                    )
                )
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse Semgrep JSON output: {e}. Output was: {stdout[:500]}")
            
        return findings
