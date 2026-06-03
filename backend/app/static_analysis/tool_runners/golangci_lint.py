"""
golangci-lint Tool Runner

Configures and parses golangci-lint static analysis checks for Go code.
"""

from __future__ import annotations

import json
import logging
from typing import List
from app.static_analysis.models import ToolFinding
from app.static_analysis.tool_runners.base_runner import BaseToolRunner

logger = logging.getLogger(__name__)


class GolangciLintToolRunner(BaseToolRunner):
    """
    Runner for golangci-lint checking suite.
    """

    @property
    def tool_name(self) -> str:
        return "golangci-lint"

    @property
    def docker_image(self) -> str:
        return "golangci/golangci-lint:v1.55-alpine"

    def get_command(self) -> List[str]:
        # run: executes analysis
        # --out-format json: output report in JSON
        # --issues-exit-code 0: prevent command from failing (so exit_code represents execution status)
        return ["golangci-lint", "run", "--out-format", "json", "--issues-exit-code", "0"]

    def parse_output(self, stdout: str, stderr: str) -> List[ToolFinding]:
        findings: List[ToolFinding] = []
        if not stdout.strip():
            return findings

        try:
            data = json.loads(stdout)
            issues = data.get("Issues", [])
            for item in issues:
                pos = item.get("Pos", {})
                path = pos.get("Filename", "")
                
                # Make relative if it contains absolute /src/ prefix
                if path.startswith("/src/"):
                    path = path[5:]
                elif path.startswith("/src"):
                    path = path[4:]

                line = pos.get("Line")
                message = item.get("Text", "Go lint finding")
                rule_id = item.get("FromLinter", "golangci-lint-rule")
                
                source_lines = item.get("SourceLines", [])
                code = "\n".join(source_lines) if isinstance(source_lines, list) else str(source_lines)
                
                # Severity and Category heuristics
                severity = "warning"
                category = "style"
                
                rule_lower = rule_id.lower()
                
                # Category heuristic mapping based on linter name
                if "gosec" in rule_lower:
                    category = "security"
                    severity = "error"
                elif "gocyclo" in rule_lower or "cyclop" in rule_lower or "funlen" in rule_lower:
                    category = "complexity"
                elif rule_lower in ("govet", "errcheck", "staticcheck", "ineffassign", "typecheck"):
                    category = "bug"
                    severity = "error"
                
                findings.append(
                    ToolFinding(
                        tool_name=self.tool_name,
                        file_path=path,
                        line_number=line,
                        severity=severity,
                        category=category,
                        message=message,
                        code_snippet=code if code else None,
                        suggestion=f"Resolve issues flagged by linter '{rule_id}'",
                        rule_id=rule_id,
                    )
                )
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse golangci-lint JSON output: {e}. Output was: {stdout[:500]}")

        return findings
