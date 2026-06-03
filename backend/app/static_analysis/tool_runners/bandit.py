"""
Bandit Tool Runner

Configures and parses Bandit static security checks for Python code.
"""

from __future__ import annotations

import json
import logging
from typing import List
from app.static_analysis.models import ToolFinding
from app.static_analysis.tool_runners.base_runner import BaseToolRunner

logger = logging.getLogger(__name__)


class BanditToolRunner(BaseToolRunner):
    """
    Runner for Bandit security checks.
    """

    @property
    def tool_name(self) -> str:
        return "bandit"

    @property
    def docker_image(self) -> str:
        return "pycqa/bandit:latest"

    def get_command(self) -> List[str]:
        # -r: recursive search
        # -f json: JSON output format
        # .: current directory
        # -q: quiet execution
        return ["bandit", "-r", "-f", "json", "-q", "."]

    def parse_output(self, stdout: str, stderr: str) -> List[ToolFinding]:
        findings: List[ToolFinding] = []
        if not stdout.strip():
            return findings

        try:
            data = json.loads(stdout)
            results = data.get("results", [])
            for item in results:
                path = item.get("filename", "")
                # Strip leading './' if present
                if path.startswith("./"):
                    path = path[2:]

                line = item.get("line_number")
                message = item.get("issue_text", "Bandit vulnerability")
                code = item.get("code", "")
                rule_id = item.get("test_id", "bandit-rule")
                
                # Severity mapping
                raw_sev = item.get("issue_severity", "LOW").upper()
                if raw_sev == "HIGH":
                    severity = "error"
                elif raw_sev == "MEDIUM":
                    severity = "warning"
                else:
                    severity = "info"
                
                more_info = item.get("more_info", "")
                suggestion = f"Read more at: {more_info}" if more_info else None
                
                findings.append(
                    ToolFinding(
                        tool_name=self.tool_name,
                        file_path=path,
                        line_number=line,
                        severity=severity,
                        category="security",  # Bandit is always security category
                        message=message,
                        code_snippet=code,
                        suggestion=suggestion,
                        rule_id=rule_id,
                    )
                )
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse Bandit JSON output: {e}. Output was: {stdout[:500]}")

        return findings
