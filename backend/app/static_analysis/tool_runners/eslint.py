"""
ESLint Tool Runner

Configures and parses ESLint static checks for JavaScript and TypeScript code.
"""

from __future__ import annotations

import json
import logging
from typing import List
from app.static_analysis.models import ToolFinding
from app.static_analysis.tool_runners.base_runner import BaseToolRunner

logger = logging.getLogger(__name__)


class EslintToolRunner(BaseToolRunner):
    """
    Runner for ESLint static checks.
    """

    @property
    def tool_name(self) -> str:
        return "eslint"

    @property
    def docker_image(self) -> str:
        return "pipelinecomponents/eslint:latest"

    def get_command(self) -> List[str]:
        # -f json: JSON output format
        # .: current directory
        # --no-eslintrc: optional (or default configuration usage)
        # We target files in the current folder.
        return ["eslint", "-f", "json", "."]

    def parse_output(self, stdout: str, stderr: str) -> List[ToolFinding]:
        findings: List[ToolFinding] = []
        if not stdout.strip():
            return findings

        # ESLint sometimes returns warning banners/non-JSON text on stdout before the JSON array.
        # We try to find the start of the JSON array '['.
        json_start = stdout.find("[")
        if json_start == -1:
            logger.error(f"No JSON array start found in ESLint output: {stdout[:500]}")
            return findings
        
        stdout_json = stdout[json_start:]

        try:
            files_data = json.loads(stdout_json)
            for file_item in files_data:
                abs_path = file_item.get("filePath", "")
                
                # Make path relative to container's /src root directory
                # e.g., '/src/app/index.js' -> 'app/index.js'
                path = abs_path
                if abs_path.startswith("/src/"):
                    path = abs_path[5:]
                elif abs_path.startswith("/src"):
                    path = abs_path[4:]

                messages = file_item.get("messages", [])
                for msg in messages:
                    line = msg.get("line")
                    message = msg.get("message", "ESLint warning")
                    rule_id = msg.get("ruleId", "eslint-rule")
                    code = msg.get("source")
                    
                    # ESLint severity: 1 = warning, 2 = error
                    raw_sev = msg.get("severity", 1)
                    severity = "error" if raw_sev == 2 else "warning"
                    
                    # ESLint ruleIds often suggest categories
                    # e.g. security-rules, security/detect-eval-with-expression
                    if rule_id and ("security" in rule_id.lower() or "eval" in rule_id.lower()):
                        category = "security"
                    elif rule_id and rule_id.startswith("complexity") or "complexity" in message.lower():
                        category = "complexity"
                    else:
                        category = "style"

                    findings.append(
                        ToolFinding(
                            tool_name=self.tool_name,
                            file_path=path,
                            line_number=line,
                            severity=severity,
                            category=category,
                            message=message,
                            code_snippet=code,
                            suggestion=f"Fix ESLint rule '{rule_id}'",
                            rule_id=rule_id,
                        )
                    )
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse ESLint JSON output: {e}. Output was: {stdout[:500]}")

        return findings
